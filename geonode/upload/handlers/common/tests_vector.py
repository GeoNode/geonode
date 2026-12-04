#########################################################################
#
# Copyright (C) 2024 OSGeo
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.
#
#########################################################################
import os
import shutil
import uuid
from celery.canvas import Signature
from celery import group
from django.conf import settings
from django.db import connections
from django.test import TestCase
from django.urls import reverse
from mock import MagicMock, patch
from geonode.upload.api.exceptions import ImportException, UpsertException
from geonode.upload.handlers.common.vector import BaseVectorFileHandler, import_with_ogr2ogr
from geonode.upload.handlers.utils import create_alternate
from django.contrib.auth import get_user_model
from geonode.upload import project_dir
from geonode.upload.handlers.geojson.handler import GeoJsonFileHandler
from geonode.upload.handlers.gpkg.handler import GPKGFileHandler
from geonode.upload.handlers.shapefile.handler import ShapeFileHandler
from geonode.upload.orchestrator import orchestrator
from geonode.base.populate_test_data import create_single_dataset
from geonode.resource.models import ExecutionRequest
from dynamic_models.models import ModelSchema
from osgeo import ogr
from django.test.utils import override_settings
from geonode.upload.utils import ImporterRequestAction as ira
from geoserver.catalog import Catalog
from geonode.upload.tests.utils import TransactionImporterBaseTestSupport
from geonode.utils import OGC_Servers_Handler
from geonode.upload.utils import create_vrt_file, has_incompatible_field_names
from geonode.resource.enumerator import ExecutionRequestAction as exa
from geonode.resource.registry import dataset_manager
from geonode.security.registry import permissions_registry
from geonode.groups.models import GroupProfile
from geonode.base.models import ResourceBase, Region, Thesaurus, ThesaurusKeyword
from geonode.layers.models import Attribute, Dataset


class TestBaseVectorFileHandler(TestCase):
    databases = ("default", "datastore")

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.handler = BaseVectorFileHandler()
        cls.valid_gpkg = f"{project_dir}/tests/fixture/valid.gpkg"
        cls.invalid_gpkg = f"{project_dir}/tests/fixture/invalid.gpkg"
        cls.no_crs_gpkg = f"{project_dir}/tests/fixture/noCrsTable.gpkg"
        cls.user, _ = get_user_model().objects.get_or_create(username="admin")
        cls.invalid_files = {"base_file": cls.invalid_gpkg}
        cls.valid_files = {"base_file": "/tmp/valid.gpkg"}
        cls.owner = get_user_model().objects.first()
        cls.layer = create_single_dataset(name="stazioni_metropolitana", owner=cls.owner)

    def setUp(self) -> None:
        shutil.copy(self.valid_gpkg, "/tmp")
        super().setUp()

    def test_copy_geonode_resource_should_copy_metadata_and_permissions(self):
        dataset = create_single_dataset(name="dataset_to_clone_metadata", owner=self.owner)
        region, _ = Region.objects.get_or_create(code="test_vector_copy_region", defaults={"name": "Test Region"})
        dataset = dataset_manager.update(
            dataset.uuid,
            instance=dataset,
            vals={"abstract": "test abstract", "purpose": "test purpose"},
            keywords=["foo", "bar"],
            regions=[region.name],
        )
        thesaurus = Thesaurus.objects.create(identifier="test_thesaurus_vector_copy", title="Test Thesaurus")
        tkeyword = ThesaurusKeyword.objects.create(thesaurus=thesaurus, alt_label="test_tkeyword")
        dataset.tkeywords.add(tkeyword)

        other_user, _ = get_user_model().objects.get_or_create(username="vector_copy_other_user")
        custom_group, _ = GroupProfile.objects.get_or_create(
            slug="vector_copy_group", title="vector_copy_group", access="private"
        )
        custom_perms = {
            "users": {other_user.username: ["view_resourcebase", "change_resourcebase"]},
            "groups": {custom_group.slug: ["view_resourcebase"]},
        }
        dataset_manager.set_permissions(dataset.uuid, instance=dataset, permissions=custom_perms)

        resource = ResourceBase.objects.get(pk=dataset.pk)
        # distinct from self.owner (the dataset's owner) so the owner assertion below actually
        # proves the clone follows the trigger, not just falls back to the source's owner
        trigger_user, _ = get_user_model().objects.get_or_create(username="vector_copy_trigger")
        exec_id = orchestrator.create_execution_request(
            user=trigger_user,
            func_name="start_import",
            step="start_import",
            action=exa.COPY.value,
            input_params={"title": "cloned dataset metadata"},
        )
        _exec = orchestrator.get_execution_object(str(exec_id))

        new_resource = self.handler.copy_geonode_resource(
            alternate=dataset.alternate,
            resource=resource,
            _exec=_exec,
            data_to_update={"title": "cloned dataset metadata"},
            new_alternate="dataset_to_clone_metadata_copy",
            kwargs={"original_dataset_alternate": dataset.alternate},
        )

        try:
            self.assertNotEqual(dataset.pk, new_resource.pk)
            self.assertEqual(trigger_user, new_resource.owner)
            self.assertEqual(dataset.abstract, new_resource.abstract)
            self.assertEqual(dataset.purpose, new_resource.purpose)
            self.assertCountEqual(
                [k.name for k in dataset.keywords.all()], [k.name for k in new_resource.keywords.all()]
            )
            self.assertCountEqual(list(dataset.regions.all()), list(new_resource.regions.all()))
            self.assertCountEqual(list(dataset.tkeywords.all()), list(new_resource.tkeywords.all()))

            # read via the plain ResourceBase, like production does (resource, not the downcast
            # dataset) - get_all_level_info() only merges in the dataset-specific perms when
            # called on a ResourceBase with a '.dataset' accessor, not on an already-downcast Dataset
            source_perms = permissions_registry.get_perms(instance=resource, include_virtual=False)
            copy_perms = permissions_registry.get_perms(instance=new_resource, include_virtual=False)
            for perm_key in ("users", "groups"):
                source_entries = {profile.pk: set(perms) for profile, perms in source_perms.get(perm_key, {}).items()}
                copy_entries = {profile.pk: set(perms) for profile, perms in copy_perms.get(perm_key, {}).items()}
                # trigger_user is the clone's new owner, always granted full owner perms on top
                # of the reapplied source perm_spec, on top of whatever the source spec granted
                copy_entries.pop(trigger_user.pk, None)
                self.assertEqual(source_entries, copy_entries)
            self.assertIn("change_resourcebase_permissions", copy_perms["users"][trigger_user])
        finally:
            new_resource.delete()
            dataset.delete()

    def _copy_with_mocked_backend(self, dataset, new_resource):
        """Run copy_geonode_resource with the copy and style steps mocked."""
        with (
            patch("geonode.upload.handlers.common.vector.dataset_manager") as mock_dataset_manager,
            patch.object(self.handler, "handle_sld_file"),
        ):
            mock_dataset_manager.copy.return_value = new_resource
            return self.handler.copy_geonode_resource(
                alternate=dataset.alternate,
                resource=ResourceBase.objects.get(pk=dataset.pk),
                _exec=MagicMock(),
                data_to_update={},
                new_alternate=f"{dataset.name}_copy",
                kwargs={"original_dataset_alternate": dataset.alternate},
            )

    @patch("geonode.upload.handlers.common.vector.resource_manager_registry")
    @patch("geonode.upload.handlers.common.vector.get_time_info")
    def test_copy_geonode_resource_should_copy_time_configuration(self, mock_get_time_info, mock_registry):
        dataset = create_single_dataset(name="dataset_to_clone_time", owner=self.owner)
        start = Attribute.objects.create(dataset=dataset, attribute="start_date", attribute_type="xsd:dateTime")
        end = Attribute.objects.create(dataset=dataset, attribute="end_date", attribute_type="xsd:dateTime")
        mock_get_time_info.return_value = {
            "enabled": True,
            "attribute": start.pk,
            "end_attribute": end.pk,
            "presentation": "LIST",
        }
        new_resource = MagicMock()

        result = self._copy_with_mocked_backend(dataset, new_resource)

        self.assertEqual(new_resource, result)
        mock_registry.get_for_instance.assert_called_once_with(new_resource)
        exec_mock = mock_registry.get_for_instance.return_value.exec
        exec_mock.assert_called_once()
        time_info = exec_mock.call_args.kwargs["time_info"]
        self.assertTrue(time_info["enabled"])
        self.assertEqual("start_date", time_info["attribute"])
        self.assertEqual("end_date", time_info["end_attribute"])
        self.assertEqual("LIST", time_info["presentation"])

    @patch("geonode.upload.handlers.common.vector.resource_manager_registry")
    @patch("geonode.upload.handlers.common.vector.get_time_info")
    def test_copy_geonode_resource_should_succeed_when_time_configuration_cannot_be_read(
        self, mock_get_time_info, mock_registry
    ):
        dataset = create_single_dataset(name="dataset_to_clone_time_error", owner=self.owner)
        mock_get_time_info.side_effect = Exception("GeoServer unavailable")
        new_resource = MagicMock()

        result = self._copy_with_mocked_backend(dataset, new_resource)

        self.assertEqual(new_resource, result)
        mock_registry.get_for_instance.assert_not_called()

    def test_get_table_crs_reads_the_geometry_column(self):
        with connections["datastore"].cursor() as cursor:
            cursor.execute("CREATE TABLE table_crs_check (id integer, geom geometry(Point, 4269))")
        self.assertEqual("EPSG:4269", self.handler.get_table_crs("table_crs_check"))
        self.assertIsNone(self.handler.get_table_crs("table_crs_missing"))

    def test_extract_resource_to_publish_copy_uses_the_table_crs(self):
        # a metadata handler can store a srid which does not describe the data
        ResourceBase.objects.filter(pk=self.layer.pk).update(srid="4326")
        kwargs = {"original_dataset_alternate": self.layer.alternate}

        with patch.object(BaseVectorFileHandler, "get_table_crs", return_value="EPSG:4269"):
            resources = self.handler.extract_resource_to_publish({}, exa.COPY.value, None, "layer_copy", **kwargs)
        self.assertEqual([{"name": "layer_copy", "crs": "EPSG:4269"}], resources)

        with patch.object(BaseVectorFileHandler, "get_table_crs", return_value=None):
            resources = self.handler.extract_resource_to_publish({}, exa.COPY.value, None, "layer_copy", **kwargs)
        self.assertEqual([{"name": "layer_copy", "crs": "4326"}], resources)

    def test_create_error_log(self):
        """
        Should return the formatted way for the log of the handler
        """
        actual = self.handler.create_error_log(
            Exception("my exception"),
            "foo_task_name",
            *["exec_id", "layer_name", "alternate"],
        )
        expected = "Task: foo_task_name raised an error during actions for layer: alternate: my exception"
        self.assertEqual(expected, actual)

    def test_create_vrt_file_with_special_chars(self):
        """
        Test that create_vrt_file correctly sanitizes layer and field names
        with spaces and special characters, and generates a valid VRT file.
        """
        source_filepath = "source file.shp"

        mock_layer = MagicMock(spec=ogr.Layer)
        mock_layer.GetName.return_value = "Layer With Spaces"
        mock_layer.GetGeomType.return_value = ogr.wkbPolygon

        mock_field_1 = MagicMock()
        mock_field_1.GetName.return_value = "Field 1 (m)"
        mock_field_1.GetTypeName.return_value = "String"

        mock_field_2 = MagicMock()
        mock_field_2.GetName.return_value = "another-field"
        mock_field_2.GetTypeName.return_value = "Real"

        mock_field_3 = MagicMock()
        mock_field_3.GetName.return_value = "field/with/slash"
        mock_field_3.GetTypeName.return_value = "Integer"

        mock_layer_defn = MagicMock()
        mock_layer_defn.GetFieldCount.return_value = 3
        mock_layer_defn.GetFieldDefn.side_effect = [mock_field_1, mock_field_2, mock_field_3].__getitem__

        mock_layer.GetLayerDefn.return_value = mock_layer_defn

        vrt_filename, vrt_layer_name = None, None
        try:
            vrt_filename, vrt_layer_name = create_vrt_file(mock_layer, source_filepath)

            self.assertIsNotNone(vrt_filename)
            self.assertTrue(os.path.exists(vrt_filename))
            self.assertEqual(vrt_layer_name, "layer_with_spaces")

            with open(vrt_filename, "r") as f:
                vrt_content = f.read()

            self.assertIn('<OGRVRTLayer name="layer_with_spaces">', vrt_content)
            self.assertIn(f"<SrcDataSource>{source_filepath}</SrcDataSource>", vrt_content)
            self.assertIn("<SrcLayer>Layer With Spaces</SrcLayer>", vrt_content)

            self.assertIn('<Field name="field_1_m" src="Field 1 (m)" type="String" />', vrt_content)
            self.assertIn('<Field name="another_field" src="another-field" type="Real" />', vrt_content)
            self.assertIn('<Field name="fieldwithslash" src="field/with/slash" type="Integer" />', vrt_content)

        finally:
            if vrt_filename and os.path.exists(vrt_filename):
                os.remove(vrt_filename)

    def test_has_incompatible_field_names(self):
        """
        Test that has_incompatible_field_names correctly identifies layers
        with field names that need sanitization.
        """

        # layer with incompatible field names
        mock_layer_incompatible = MagicMock(spec=ogr.Layer)
        mock_layer_incompatible.GetName.return_value = "Layer With Spaces"

        mock_field_1 = MagicMock()
        mock_field_1.GetName.return_value = "Field 1 (m)"

        mock_field_2 = MagicMock()
        mock_field_2.GetName.return_value = "another-#field"

        mock_layer_defn_incompatible = MagicMock()
        mock_layer_defn_incompatible.GetFieldCount.return_value = 2
        mock_layer_defn_incompatible.GetFieldDefn.side_effect = [mock_field_1, mock_field_2].__getitem__

        mock_layer_incompatible.GetLayerDefn.return_value = mock_layer_defn_incompatible

        self.assertTrue(has_incompatible_field_names(mock_layer_incompatible))

        # layer with compatible field names
        mock_layer_compatible = MagicMock(spec=ogr.Layer)
        mock_layer_compatible.GetName.return_value = "compatible_layer"

        mock_field_3 = MagicMock()
        mock_field_3.GetName.return_value = "field_one"

        mock_field_4 = MagicMock()
        mock_field_4.GetName.return_value = "field_two"

        mock_layer_defn_compatible = MagicMock()
        mock_layer_defn_compatible.GetFieldCount.return_value = 2
        mock_layer_defn_compatible.GetFieldDefn.side_effect = [mock_field_3, mock_field_4].__getitem__

        mock_layer_compatible.GetLayerDefn.return_value = mock_layer_defn_compatible

        self.assertFalse(has_incompatible_field_names(mock_layer_compatible))

    def test_define_dynamic_layer_schema_with_unknown_type(self):
        """
        Test that _define_dynamic_layer_schema correctly handles mixed geometry types.
        """
        handler = BaseVectorFileHandler()
        handler.identify_authority = MagicMock(return_value="EPSG:4326")

        mock_layer = MagicMock(spec=ogr.Layer)
        mock_layer.GetGeomType.return_value = ogr.wkbUnknown
        mock_layer.GetGeometryColumn.return_value = "geom"
        mock_layer.GetFIDColumn.return_value = None
        mock_layer.schema = []
        mock_layer.GetName.return_value = "test_layer"
        schema = handler._define_dynamic_layer_schema(mock_layer)
        self.assertEqual(len(schema), 1)
        geom_field = schema[0]
        self.assertEqual(geom_field["name"], "geom")
        self.assertEqual(
            geom_field["class_name"],
            "django.contrib.gis.db.models.fields.GeometryField",
        )
        self.assertEqual(geom_field["dim"], 2)
        self.assertEqual(geom_field["authority"], "EPSG:4326")

    def test_create_dynamic_model_fields(self):
        try:
            # Prepare the test
            exec_id = orchestrator.create_execution_request(
                user=get_user_model().objects.first(),
                func_name="funct1",
                step="step",
                input_params={"files": self.valid_files, "skip_existing_layer": True},
            )
            schema, _ = ModelSchema.objects.get_or_create(name="test_handler", db_name="datastore")
            layers = ogr.Open(self.valid_gpkg)

            # starting the tests
            dynamic_model, celery_group = self.handler.create_dynamic_model_fields(
                layer=[x for x in layers][0],
                dynamic_model_schema=schema,
                overwrite=False,
                execution_id=str(exec_id),
                layer_name="stazioni_metropolitana",
            )

            self.assertIsNotNone(dynamic_model)
            self.assertIsInstance(celery_group, group)
            self.assertEqual(1, len(celery_group.tasks))
            self.assertEqual("geonode.upload.create_dynamic_structure", celery_group.tasks[0].name)
        finally:
            if schema:
                schema.delete()
            if exec_id:
                ExecutionRequest.objects.filter(exec_id=exec_id).delete()

    def test_setup_dynamic_model_no_dataset_no_modelschema(self):
        self._assert_test_result()

    def test_setup_dynamic_model_no_dataset_no_modelschema_overwrite_true(self):
        self._assert_test_result(overwrite=True)

    def test_setup_dynamic_model_with_dataset_no_modelschema_overwrite_false(self):
        create_single_dataset(name="stazioni_metropolitana", owner=self.user)
        self._assert_test_result(overwrite=False)

    def test_setup_dynamic_model_with_dataset_no_modelschema_overwrite_True(self):
        create_single_dataset(name="stazioni_metropolitana", owner=self.user)
        self._assert_test_result(overwrite=True)

    def test_setup_dynamic_model_no_dataset_with_modelschema_overwrite_false(self):
        ModelSchema.objects.get_or_create(name="stazioni_metropolitana", db_name="datastore")
        self._assert_test_result(overwrite=False)

    def test_setup_dynamic_model_with_dataset_with_modelschema_overwrite_false(self):
        create_single_dataset(name="stazioni_metropolitana", owner=self.user)
        ModelSchema.objects.create(name="stazioni_metropolitana", db_name="datastore", managed=True)
        self._assert_test_result(overwrite=False)

    def _setup_dynamic_model_for_existing_dataset(
        self, dataset_table_name, should_be_overwritten, subtype=None, dataset_name=None, extra_input_params=None
    ):
        """
        Create a dataset with the given table name, then call setup_dynamic_model with resource_pk
        pointing to it and the valid gpkg (layer 'stazioni_metropolitana') as the uploaded file
        """
        exec_id = orchestrator.create_execution_request(
            user=self.user,
            func_name="funct1",
            step="step",
            input_params={"files": self.valid_files, "skip_existing_layer": False},
        )
        self.addCleanup(lambda: ExecutionRequest.objects.filter(exec_id=exec_id).delete())
        resource = self.handler.create_geonode_resource(dataset_table_name, dataset_table_name, str(exec_id))
        if subtype:
            ResourceBase.objects.filter(pk=resource.pk).update(subtype=subtype)
        if dataset_name:
            Dataset.objects.filter(pk=resource.pk).update(name=dataset_name)
        ExecutionRequest.objects.filter(exec_id=exec_id).update(
            input_params={
                "files": self.valid_files,
                "skip_existing_layer": False,
                "resource_pk": resource.pk,
                **(extra_input_params or {}),
            }
        )
        layers = ogr.Open(self.valid_gpkg)
        dynamic_model, layer_name, _ = self.handler.setup_dynamic_model(
            layer=[x for x in layers][0],
            execution_id=str(exec_id),
            should_be_overwritten=should_be_overwritten,
            username=self.user,
        )
        return exec_id, dynamic_model, layer_name

    def test_setup_dynamic_model_replace_dataset_without_modelschema_targets_existing_table(self):
        """
        Replacing a dataset that has no ModelSchema (e.g. legacy dataset, restored backup, updatelayers)
        must target the existing table and create the missing ModelSchema for it,
        instead of publishing a new layer under a generated alternate
        """
        self.assertFalse(ModelSchema.objects.filter(name__iexact="legacy_dataset").exists())

        _, dynamic_model, layer_name = self._setup_dynamic_model_for_existing_dataset(
            "legacy_dataset", should_be_overwritten=True
        )

        self.assertEqual("legacy_dataset", layer_name)
        self.assertEqual("legacy_dataset", dynamic_model.name)
        self.assertEqual("legacy_dataset", dynamic_model.db_table_name)
        self.assertEqual("datastore", dynamic_model.db_name)
        self.assertFalse(ModelSchema.objects.filter(name__startswith="stazioni_metropolitana_").exists())

    def test_setup_dynamic_model_replace_dataset_without_modelschema_creates_unmanaged_schema(self):
        """
        The table of the dataset already exists, so the ModelSchema created for the replace
        must never be managed, even if the execution asks for a managed dynamic model
        """
        _, dynamic_model, _ = self._setup_dynamic_model_for_existing_dataset(
            "legacy_dataset", should_be_overwritten=True, extra_input_params={"is_dynamic_model_managed": True}
        )

        self.assertFalse(dynamic_model.managed)

    def test_setup_dynamic_model_replace_dataset_name_different_from_alternate(self):
        """
        The ModelSchema is looked up by the table name (alternate) of the dataset, not by its name.
        A ModelSchema matching the dataset name belongs to another table and must not be used
        """
        decoy_schema = ModelSchema.objects.create(name="decoy_name", db_name="datastore", db_table_name="decoy_name")

        _, dynamic_model, layer_name = self._setup_dynamic_model_for_existing_dataset(
            "legacy_dataset", should_be_overwritten=True, dataset_name="decoy_name"
        )

        self.assertEqual("legacy_dataset", layer_name)
        self.assertEqual("legacy_dataset", dynamic_model.name)
        self.assertNotEqual(decoy_schema.pk, dynamic_model.pk)
        decoy_schema.refresh_from_db()
        self.assertEqual("decoy_name", decoy_schema.db_table_name)

    def test_setup_dynamic_model_replace_dataset_with_modelschema_reuses_it(self):
        schema = ModelSchema.objects.create(name="legacy_dataset", db_name="datastore", db_table_name="legacy_dataset")

        _, dynamic_model, layer_name = self._setup_dynamic_model_for_existing_dataset(
            "legacy_dataset", should_be_overwritten=True
        )

        self.assertEqual("legacy_dataset", layer_name)
        self.assertEqual(schema.pk, dynamic_model.pk)
        self.assertEqual(1, ModelSchema.objects.filter(name__iexact="legacy_dataset").count())

    def test_setup_dynamic_model_replace_raster_dataset_with_vector_is_rejected(self):
        """
        A vector file cannot replace a raster dataset: the replace must fail before
        any ModelSchema is created or the raster layer is touched
        """
        with self.assertRaises(ImportException):
            self._setup_dynamic_model_for_existing_dataset(
                "raster_dataset", should_be_overwritten=True, subtype="raster"
            )

        self.assertFalse(ModelSchema.objects.filter(name__iexact="raster_dataset").exists())
        self.assertFalse(ModelSchema.objects.filter(name__startswith="stazioni_metropolitana_").exists())

    def test_setup_dynamic_model_existing_dataset_without_modelschema_no_replace_uses_new_alternate(self):
        exec_id, dynamic_model, layer_name = self._setup_dynamic_model_for_existing_dataset(
            "legacy_dataset", should_be_overwritten=False
        )

        expected_alternate = create_alternate("stazioni_metropolitana", str(exec_id))
        self.assertEqual(expected_alternate, layer_name)
        self.assertEqual(expected_alternate, dynamic_model.name)
        self.assertFalse(ModelSchema.objects.filter(name__iexact="legacy_dataset").exists())

    def _assert_test_result(self, overwrite=False):
        try:
            # Prepare the test
            exec_id = orchestrator.create_execution_request(
                user=self.user,
                func_name="funct1",
                step="step",
                input_params={"files": self.valid_files, "skip_existing_layer": True},
            )

            if overwrite:
                resource = self.handler.create_geonode_resource(
                    "layer_name",
                    "layer_alternate",
                    str(exec_id),
                )
                ExecutionRequest.objects.filter(exec_id=exec_id).update(
                    input_params={"files": self.valid_files, "skip_existing_layer": True, "resource_pk": resource.pk}
                )

            layers = ogr.Open(self.valid_gpkg)

            # starting the tests
            dynamic_model, layer_name, celery_group = self.handler.setup_dynamic_model(
                layer=[x for x in layers][0],
                execution_id=str(exec_id),
                should_be_overwritten=overwrite,
                username=self.user,
            )

            self.assertIsNotNone(dynamic_model)

            # check if the uuid has been added to the model name
            self.assertIsNotNone(layer_name)

            self.assertIsInstance(celery_group, group)
            self.assertEqual(1, len(celery_group.tasks))
            self.assertEqual("geonode.upload.create_dynamic_structure", celery_group.tasks[0].name)
        finally:
            if exec_id:
                ExecutionRequest.objects.filter(exec_id=exec_id).delete()

    def _run_failing_import_resource(self, action):
        """
        Run import_resource with a failure happening after setup_dynamic_model
        has selected the dynamic model, and return the mocked drop_dynamic_model_schema
        """
        exec_id = orchestrator.create_execution_request(
            user=self.user,
            func_name="funct1",
            step="step",
            action=action,
            input_params={"files": self.valid_files, "skip_existing_layer": False},
        )
        self.addCleanup(lambda: ExecutionRequest.objects.filter(exec_id=exec_id).delete())
        dynamic_model = MagicMock()
        dynamic_model.name = "existing_table"
        with (
            patch.object(self.handler, "get_ogr2ogr_driver", return_value=ogr.GetDriverByName("GPKG")),
            patch("geonode.upload.handlers.common.vector.should_be_imported", return_value=True),
            patch.object(
                self.handler, "setup_dynamic_model", return_value=(dynamic_model, "existing_table", MagicMock())
            ),
            patch.object(self.handler, "get_ogr2ogr_task_group", side_effect=Exception("celery broker unreachable")),
            patch("geonode.upload.handlers.common.vector.drop_dynamic_model_schema") as drop_schema,
        ):
            with self.assertRaises(Exception):
                self.handler.import_resource(files=self.valid_files, execution_id=str(exec_id))
        return drop_schema, dynamic_model

    def test_import_resource_failed_replace_keeps_existing_table(self):
        """
        In case of replace the dynamic model points to the table of the existing dataset,
        so a failure must not drop it
        """
        drop_schema, _ = self._run_failing_import_resource(action=ira.REPLACE.value)

        drop_schema.assert_not_called()

    def test_import_resource_failed_upload_drops_new_table(self):
        drop_schema, dynamic_model = self._run_failing_import_resource(action=exa.IMPORT.value)

        drop_schema.assert_called_once_with(dynamic_model)

    @patch("geonode.upload.handlers.common.vector.BaseVectorFileHandler.get_ogr2ogr_driver")
    @patch("geonode.upload.handlers.common.vector.chord")
    def test_import_resource_should_not_be_imported(self, celery_chord, ogr2ogr_driver):
        """
        If the resource exists and should be skept, the celery task
        is not going to be called and the layer is skipped
        """
        mocked_obj = MagicMock()
        mocked_obj.ShortName = "DUAIAI"
        ogr2ogr_driver.return_value = mocked_obj
        exec_id = None
        try:
            # create the executionId
            exec_id = orchestrator.create_execution_request(
                user=get_user_model().objects.first(),
                func_name="funct1",
                step="step",
                input_params={"files": self.valid_files, "skip_existing_layer": True},
            )

            with self.assertRaises(Exception) as exception:
                # start the resource import
                self.handler.import_resource(files=self.valid_files, execution_id=str(exec_id))
            self.assertIn(
                "not recognized as being in a supported file format",
                exception.exception.args[0],
                "not recognized as being in a supported file format",
            )

            celery_chord.assert_not_called()
        finally:
            if exec_id:
                ExecutionRequest.objects.filter(exec_id=exec_id).delete()

    @patch("geonode.upload.handlers.common.vector.BaseVectorFileHandler.get_ogr2ogr_driver")
    @patch("geonode.upload.handlers.common.vector.chord")
    def test_import_resource_should_work(self, celery_chord, ogr2ogr_driver):
        try:
            ogr2ogr_driver.return_value = ogr.GetDriverByName("GPKG")
            exec_id = orchestrator.create_execution_request(
                user=get_user_model().objects.first(),
                func_name="funct1",
                step="step",
                input_params={"files": self.valid_files},
            )

            # start the resource import
            self.handler.import_resource(files=self.valid_files, execution_id=str(exec_id))

            celery_chord.assert_called_once()
        finally:
            if exec_id:
                ExecutionRequest.objects.filter(exec_id=exec_id).delete()

    def test_get_ogr2ogr_task_group(self):
        _uuid = uuid.uuid4()

        actual = self.handler.get_ogr2ogr_task_group(
            str(_uuid),
            files=self.valid_files,
            layer="dataset",
            should_be_overwritten=True,
            alternate="abc",
        )
        self.assertIsInstance(actual, (Signature,))
        self.assertEqual("geonode.upload.import_with_ogr2ogr", actual.task)

    @patch("geonode.upload.handlers.common.vector.Popen")
    def test_import_with_ogr2ogr_without_errors_should_call_the_right_command(self, _open):
        _uuid = uuid.uuid4()

        comm = MagicMock()
        comm.communicate.return_value = b"", b""
        _open.return_value = comm

        _task, alternate, execution_id = import_with_ogr2ogr(
            execution_id=str(_uuid),
            files=self.valid_files,
            original_name="dataset",
            handler_module_path=str(self.handler),
            ovverwrite_layer=False,
            alternate="alternate",
        )

        self.assertEqual("ogr2ogr", _task)
        self.assertEqual(alternate, "alternate")
        self.assertEqual(str(_uuid), execution_id)

        _datastore = settings.DATABASES["datastore"]

        # Build the expected list to match the "Actual" output in your trace
        expected_cmd_list = [
            "/usr/bin/ogr2ogr",
            "--config",
            "PG_USE_COPY",
            "YES",
            "-f",
            "PostgreSQL",
            f"PG: dbname='{_datastore['NAME']}' host={os.getenv('DATABASE_HOST', 'localhost')} port=5432 user='{_datastore['USER']}' password='{_datastore['PASSWORD']}' ",
            self.valid_files.get("base_file"),
            "-lco",
            "FID=fid",
            "-nln",
            "alternate",
            "dataset",
        ]

        _open.assert_called_once()
        _open.assert_called_with(expected_cmd_list, stdout=-1, stderr=-1, shell=False)  # Changed from True to False

    @patch("geonode.upload.handlers.common.vector.Popen")
    def test_import_with_ogr2ogr_with_errors_should_raise_exception(self, _open):
        _uuid = uuid.uuid4()

        comm = MagicMock()
        # Mocking the communicate to return an error in stderr
        comm.communicate.return_value = (b"", b"ERROR: some error here")
        _open.return_value = comm

        with self.assertRaises(Exception):
            import_with_ogr2ogr(
                execution_id=str(_uuid),
                files=self.valid_files,
                original_name="dataset",
                handler_module_path=str(self.handler),
                ovverwrite_layer=False,
                alternate="alternate",
            )

        # Verification of the NEW secure call
        _open.assert_called_once()

        # Get the actual call arguments to inspect them
        args, kwargs = _open.call_args
        cmd_list = args[0]

        # Check that it's a list (not a string)
        self.assertIsInstance(cmd_list, list)

        # Check for specific safe flags in the list
        self.assertIn("--config", cmd_list)
        self.assertIn("PG_USE_COPY", cmd_list)
        self.assertIn("alternate", cmd_list)
        self.assertIn("dataset", cmd_list)

        # Verify shell=False is now the standard (either explicitly False or not present)
        self.assertFalse(kwargs.get("shell", False))

    @patch.dict(os.environ, {"OGR2OGR_COPY_WITH_DUMP": "True"})
    @patch("geonode.upload.handlers.common.vector.Popen")
    def test_import_with_ogr2ogr_without_errors_should_call_the_right_command_if_dump_is_enabled(self, _open):
        _uuid = uuid.uuid4()

        # We need the second process (psql) to return the communicate values
        comm = MagicMock()
        comm.communicate.return_value = b"", b""
        _open.return_value = comm

        _task, alternate, execution_id = import_with_ogr2ogr(
            execution_id=str(_uuid),
            files=self.valid_files,
            original_name="dataset",
            handler_module_path=str(self.handler),
            ovverwrite_layer=False,
            alternate="alternate",
        )

        self.assertEqual("ogr2ogr", _task)
        self.assertEqual(alternate, "alternate")
        self.assertEqual(str(_uuid), execution_id)

        # 1. Verify Popen was called twice (once for ogr2ogr, once for psql)
        self.assertEqual(_open.call_count, 2)

        # 2. Check the first call (ogr2ogr)
        # mock_calls[0] = ((args), {kwargs})
        ogr_args = _open.mock_calls[0][1][0]
        self.assertIn("-f", ogr_args)
        self.assertIn("PGDump", ogr_args)
        self.assertIn("/vsistdout/", ogr_args)
        self.assertNotIn("PostgreSQL", ogr_args)

        # 3. Check the second call (psql)
        psql_args = _open.mock_calls[1][1][0]
        psql_kwargs = _open.mock_calls[1][2]

        self.assertIn("psql", psql_args)
        self.assertIn("-d", psql_args)

        # 4. Verify the password is passed securely in 'env', not in the command list
        self.assertIn("PGPASSWORD", psql_kwargs["env"])

        self.assertFalse(any("PGPASSWORD" in str(arg) for arg in psql_args))

    @patch.dict(os.environ, {"OGR2OGR_COPY_WITH_DUMP": "True"})
    @patch("geonode.upload.handlers.common.vector.Popen")
    def test_copy_with_ogr2ogr_without_errors_should_call_the_right_command_if_dump_is_enabled(self, _open):
        # We need the second process (psql) to return the communicate values
        comm = MagicMock()
        comm.communicate.return_value = b"", b""
        _open.return_value = comm

        BaseVectorFileHandler.copy_table_with_ogr2ogr("original_table", "new_table", "datastore")

        self.assertEqual(_open.call_count, 2)

        ogr_args = _open.mock_calls[0][1][0]
        self.assertIn("-f", ogr_args)
        self.assertIn("PGDump", ogr_args)
        self.assertIn("/vsistdout/", ogr_args)
        self.assertNotIn("PostgreSQL", ogr_args)

        psql_args = _open.mock_calls[1][1][0]
        psql_kwargs = _open.mock_calls[1][2]

        self.assertIn("psql", psql_args)
        self.assertIn("-d", psql_args)

        self.assertIn("PGPASSWORD", psql_kwargs["env"])

        self.assertFalse(any("PGPASSWORD" in str(arg) for arg in psql_args))

    def test_select_valid_layers(self):
        """
        The function should return only the datasets with a geometry
        The other one are discarded
        """
        all_layers = GPKGFileHandler().open_source_file({"base_file": self.no_crs_gpkg})

        with self.assertLogs(level="ERROR") as _log:
            valid_layer = GPKGFileHandler()._select_valid_layers(all_layers)

        self.assertIn(
            "The following layer layer_styles does not have a Coordinate Reference System (CRS) and will be skipped.",
            [x.message for x in _log.records],
        )
        self.assertEqual(1, len(valid_layer))
        self.assertEqual("mattia_test", valid_layer[0].GetName())

    @override_settings(MEDIA_ROOT="/tmp")
    def test_perform_last_step(self):
        """
        Output params in perform_last_step should return the detail_url and the ID
        of the resource created
        """
        handler = GPKGFileHandler()
        # creating exec_id for the import
        exec_id = orchestrator.create_execution_request(
            user=get_user_model().objects.first(),
            func_name="funct1",
            step="step",
            input_params={"files": self.valid_files, "store_spatial_file": True},
        )

        # create_geonode_resource
        resource = handler.create_geonode_resource(
            "layer_name",
            "layer_alternate",
            str(exec_id),
        )
        exec_obj = orchestrator.get_execution_object(str(exec_id))
        handler.create_resourcehandlerinfo(str(handler), resource, exec_obj)
        # calling the last_step
        handler.perform_last_step(str(exec_id))
        expected_output = {"resources": [{"id": resource.pk, "detail_url": resource.detail_url}]}
        exec_obj.refresh_from_db()
        self.assertDictEqual(expected_output, exec_obj.output_params)

    @override_settings(IMPORTER_ENABLE_DYN_MODELS=False)
    def test_upsert_validation_should_fail(self):
        """
        The test should fail since the dynamic model generation is not enabled
        """
        handler = ShapeFileHandler()
        with self.assertRaises(Exception) as exept:
            handler.upsert_validation(["files"], 123)

        self.assertIsNotNone(exept)
        self.assertEqual(
            str(exept.exception),
            "The Dynamic model generation must be enabled to perform the upsert IMPORTER_ENABLE_DYN_MODELS=True",
        )

    def test_get_error_file_csv_headers(self):
        handler = BaseVectorFileHandler()
        mock_validator = MagicMock()
        mock_validator.restrictions = {"type": {"restrictions": {"enumeration": ["type1"]}}}
        with patch("geonode.upload.handlers.common.vector.feature_validators_registry.HANDLERS", [mock_validator]):
            headers = handler._BaseVectorFileHandler__get_csv_headers()
            self.assertEqual(headers, ["fid", "type", "error"])

    @patch("geonode.upload.handlers.common.vector.Popen")
    def test_copy_table_with_ogr2ogr(self, mock_popen):
        comm = MagicMock()
        comm.communicate.return_value = b"", b""
        mock_popen.return_value = comm

        BaseVectorFileHandler.copy_table_with_ogr2ogr("original_table", "new_table", "datastore")

        mock_popen.assert_called_once()
        call_args = mock_popen.call_args[0][0]

        self.assertIn("ogr2ogr", call_args[0])
        self.assertIn("-nln", call_args)
        self.assertIn("new_table", call_args)
        self.assertIn("original_table", call_args)

    def test_setup_dynamic_model_non_owner_with_edit_permission_can_replace(self):
        """
        A non-owner user with 'edit' permission should be allowed to replace
        the dataset. The dataset lookup must not be scoped by owner.
        """
        exec_id = None
        try:
            non_owner, _ = get_user_model().objects.get_or_create(username="non_owner_editor")
            exec_id = orchestrator.create_execution_request(
                user=non_owner,
                func_name="funct1",
                step="step",
                input_params={"files": self.valid_files, "skip_existing_layer": False},
            )
            resource = self.handler.create_geonode_resource(
                "stazioni_metropolitana",
                "stazioni_metropolitana",
                str(exec_id),
            )
            ExecutionRequest.objects.filter(exec_id=exec_id).update(
                input_params={"files": self.valid_files, "skip_existing_layer": False, "resource_pk": resource.pk}
            )

            with patch("geonode.upload.handlers.common.vector._to_compact_perms", return_value=["edit"]):
                with patch("geonode.upload.handlers.common.vector.permissions_registry") as mock_registry:
                    mock_registry.get_perms.return_value = MagicMock()
                    layers = ogr.Open(self.valid_gpkg)
                    dynamic_model, layer_name, celery_group = self.handler.setup_dynamic_model(
                        layer=[x for x in layers][0],
                        execution_id=str(exec_id),
                        should_be_overwritten=True,
                        username=non_owner,
                    )
                    self.assertIsNotNone(dynamic_model)
                    self.assertIsNotNone(layer_name)
        finally:
            if exec_id:
                ExecutionRequest.objects.filter(exec_id=exec_id).delete()

    def test_setup_dynamic_model_user_without_permission_cannot_replace(self):
        """
        A user without 'edit' or 'manage' permission should get an ImportException
        when trying to replace a dataset they don't own.
        """
        exec_id = None
        try:
            stranger, _ = get_user_model().objects.get_or_create(username="stranger_user")
            exec_id = orchestrator.create_execution_request(
                user=stranger,
                func_name="funct1",
                step="step",
                input_params={"files": self.valid_files, "skip_existing_layer": False},
            )
            resource = self.handler.create_geonode_resource(
                "stazioni_metropolitana",
                "stazioni_metropolitana",
                str(exec_id),
            )
            ExecutionRequest.objects.filter(exec_id=exec_id).update(
                input_params={"files": self.valid_files, "skip_existing_layer": False, "resource_pk": resource.pk}
            )

            with patch("geonode.upload.handlers.common.vector._to_compact_perms", return_value=["view"]):
                with patch("geonode.upload.handlers.common.vector.permissions_registry") as mock_registry:
                    mock_registry.get_perms.return_value = MagicMock()
                    layers = ogr.Open(self.valid_gpkg)
                    with self.assertRaises(ImportException):
                        self.handler.setup_dynamic_model(
                            layer=[x for x in layers][0],
                            execution_id=str(exec_id),
                            should_be_overwritten=True,
                            username=stranger,
                        )
        finally:
            if exec_id:
                ExecutionRequest.objects.filter(exec_id=exec_id).delete()

    def test_setup_dynamic_model_get_or_create_prevents_unique_constraint_crash(self):
        """
        If a ModelSchema already exists but is not found by the iexact lookup
        (e.g. name normalization mismatch between .shp and .zip), the second
        branch must not crash with a unique constraint violation.
        """
        exec_id = None
        schema = None
        try:
            exec_id = orchestrator.create_execution_request(
                user=self.user,
                func_name="funct1",
                step="step",
                input_params={"files": self.valid_files, "skip_existing_layer": False},
            )
            # Pre-create the schema to simulate a stale/orphaned entry
            schema, _ = ModelSchema.objects.get_or_create(name="stazioni_metropolitana", db_name="datastore")
            layers = ogr.Open(self.valid_gpkg)
            # Should not raise IntegrityError — get_or_create absorbs the collision
            dynamic_model, layer_name, celery_group = self.handler.setup_dynamic_model(
                layer=[x for x in layers][0],
                execution_id=str(exec_id),
                should_be_overwritten=False,
                username=self.user,
            )
            self.assertIsNotNone(dynamic_model)
        finally:
            if exec_id:
                ExecutionRequest.objects.filter(exec_id=exec_id).delete()
            if schema:
                schema.delete()

    def test_overwrite_geonode_resource_non_owner_with_manage_permission_can_overwrite(self):
        """
        A non-owner with 'manage' permission should be able to overwrite
        a dataset via overwrite_geonode_resource.
        """
        exec_id = None
        try:
            non_owner, _ = get_user_model().objects.get_or_create(username="non_owner_manager")
            exec_id = orchestrator.create_execution_request(
                user=non_owner,
                func_name="funct1",
                step="step",
                action=ira.REPLACE.value,
                input_params={
                    "files": self.valid_files,
                    "resource_pk": self.layer.pk,
                },
            )

            with patch("geonode.upload.handlers.common.vector._to_compact_perms", return_value=["manage"]):
                with patch("geonode.upload.handlers.common.vector.permissions_registry") as mock_registry:
                    mock_registry.get_perms.return_value = MagicMock()
                    with patch.object(
                        self.handler, "refresh_geonode_resource", return_value=self.layer
                    ) as mock_refresh:
                        result = self.handler.overwrite_geonode_resource(
                            layer_name="stazioni_metropolitana",
                            alternate="stazioni_metropolitana",
                            execution_id=str(exec_id),
                        )
                        mock_refresh.assert_called_once()
                        self.assertIsNotNone(result)
        finally:
            if exec_id:
                ExecutionRequest.objects.filter(exec_id=exec_id).delete()

    def test_overwrite_geonode_resource_user_without_permission_returns_none(self):
        """
        A user without 'edit' or 'manage' permission should get None returned
        from overwrite_geonode_resource without touching the dataset.
        """
        exec_id = None
        try:
            stranger, _ = get_user_model().objects.get_or_create(username="stranger_overwrite")
            exec_id = orchestrator.create_execution_request(
                user=stranger,
                func_name="funct1",
                step="step",
                action=ira.REPLACE.value,
                input_params={
                    "files": self.valid_files,
                    "resource_pk": self.layer.pk,
                },
            )

            with patch("geonode.upload.handlers.common.vector._to_compact_perms", return_value=["view"]):
                with patch("geonode.upload.handlers.common.vector.permissions_registry") as mock_registry:
                    mock_registry.get_perms.return_value = MagicMock()
                    with patch.object(self.handler, "refresh_geonode_resource"):
                        with self.assertRaises(ImportException):
                            self.handler.overwrite_geonode_resource(
                                layer_name="stazioni_metropolitana",
                                alternate="stazioni_metropolitana",
                                execution_id=str(exec_id),
                            )
        finally:
            if exec_id:
                ExecutionRequest.objects.filter(exec_id=exec_id).delete()


class TestUpsertBaseVectorHandler(TransactionImporterBaseTestSupport):
    """
    Tests for the basic functionality of the upsert methods
    """

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.handler = BaseVectorFileHandler()
        cls.json_handler = GeoJsonFileHandler()
        cls.user = get_user_model().objects.exclude(username="Anonymous").first()
        cls.original = {
            "base_file": f"{project_dir}/tests/fixture/upsert/original.json",
        }
        cls.upsert_geojson = {
            "base_file": f"{project_dir}/tests/fixture/upsert/upsert.json",
        }

        cls.url = reverse("importer_upload")
        ogc_server_settings = OGC_Servers_Handler(settings.OGC_SERVER)["default"]

        _user, _password = ogc_server_settings.credentials

        cls.cat = Catalog(service_url=ogc_server_settings.rest, username=_user, password=_password)

    def setUp(self) -> None:
        self.admin, _ = get_user_model().objects.get_or_create(username="admin")
        self.admin.is_superuser = True
        self.admin.is_staff = True
        self.admin.save()

    def test_upsert_data_without_dynamic_model_schema(self):
        """
        Should raise error if the dynamic model schema is not present
        """
        data = create_single_dataset("example_upsert_dataset")
        exec_id = orchestrator.create_execution_request(
            user=self.user,
            func_name="funct1",
            step="step",
            input_params={"files": self.original, "skip_existing_layer": True, "resource_pk": data.pk},
        )
        with self.assertRaises(UpsertException) as exp:
            self.handler.upsert_data(self.original, exec_id)

        self.assertEqual(
            str(exp.exception),
            "This dataset does't support updates. Please upload the dataset again to have the upsert operations enabled",
        )

    def test_validate_single_feature_raise_error(self):
        """
        Should raise error if the dynamic model schema is not present
        """
        data = create_single_dataset("example_upsert_dataset")
        exec_id = orchestrator.create_execution_request(
            user=self.user,
            func_name="funct1",
            step="step",
            input_params={
                "files": self.original,
                "skip_existing_layer": True,
                "resource_pk": data.pk,
                "upsert_key": "id",
            },
        )
        ModelSchema.objects.create(name="example_upsert_dataset", db_name="datastore", managed=True)

        with self.assertRaises(Exception) as exp:
            self.json_handler.upsert_data(self.original, exec_id)
        self.assertEqual(
            str(exp.exception),
            "Error found during the upsert process. Errors are reported inside a CSV file that can be found inside the assets panel.",
        )
