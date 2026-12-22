#########################################################################
#
# Copyright (C) 2021 OSGeo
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
import io
import os

from uuid import uuid4
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, override_settings

from geonode.base import enumerations
from geonode.resource.utils import get_alternate_name
from geonode.groups.models import GroupProfile
from geonode.base.i18n import i18nCache
from geonode.base.populate_test_data import create_models
from geonode.tests.base import GeoNodeBaseTestSupport
from geonode.resource.manager import BaseResourceManager
from geonode.base.models import LinkedResource, ResourceBase, Region, Thesaurus, ThesaurusKeyword
from geonode.layers.models import Dataset, Style
from geonode.services.models import Service
from geonode.documents.models import Document
from geonode.maps.models import Map, MapLayer
from geonode.metadata.handlers.sparse import sparse_field_registry
from geonode.metadata.handlers.abstract import CONTEXT_COPY_SOURCE
from geonode.metadata.manager import metadata_manager
from geonode.metadata.models import SparseField
from geonode.geoapps.models import GeoApp
from geonode.resource import settings as rm_settings
from geonode.layers.populate_datasets_data import create_dataset_data
from geonode.base.populate_test_data import create_single_doc, create_single_map, create_single_dataset
from geonode.thumbs.utils import ThumbnailAlgorithms
from geonode.security.registry import permissions_registry
from geonode.resource.registry import (
    resource_manager_registry,
    document_manager,
    dataset_manager,
    map_manager,
    geoapp_manager,
)
from geonode.layers.manager import DatasetResourceManager
from geonode.geoapps.manager import GeoAppResourceManager
from geonode.maps.manager import MapResourceManager
from geonode.documents.manager import DocumentResourceManager
from geonode.resource.registry import ResourceManagerRegistry

from gisdata import GOOD_DATA


class ResourceManagerClassTest:
    pass


class GetAlternateNameTestCase(SimpleTestCase):
    """get_alternate_name must key off is_remote_resource(), not a bespoke sourcetype check (#14524)."""

    def _make_dataset(self, **attrs):
        instance = MagicMock(spec=Dataset)
        instance.remote_service = None
        instance.remote_service_id = None
        instance.sourcetype = enumerations.SOURCE_TYPE_LOCAL
        instance.workspace = None
        instance.name = "layer"
        for key, value in attrs.items():
            setattr(instance, key, value)
        return instance

    def test_local_dataset_falls_back_to_default_workspace(self):
        instance = self._make_dataset()
        self.assertEqual(get_alternate_name(instance), "geonode:layer")

    def test_remote_dataset_without_remote_service_uses_workspace_as_is(self):
        # WMS/ArcGIS-harvested datasets have no remote_service.method to key off of, so
        # detection falls through to this branch and must still recognize them as remote.
        instance = self._make_dataset(sourcetype=enumerations.SOURCE_TYPE_REMOTE, workspace="remoteWorkspace")
        self.assertEqual(get_alternate_name(instance), "remoteWorkspace:layer")

    def test_leftover_remote_service_without_sourcetype_is_still_remote(self):
        # A row with remote_service set but sourcetype not yet REMOTE (pre-#14524 data, or any
        # code path that only set one of the two) must still be treated as remote.
        instance = self._make_dataset(remote_service_id=7, workspace="remoteWorkspace")
        self.assertEqual(get_alternate_name(instance), "remoteWorkspace:layer")


class TestResourceManager(GeoNodeBaseTestSupport):
    """
    Tests for the GeoNode ResourceManager.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        create_models(b"dataset")
        create_models(b"map")
        create_models(b"document")

        cls.User = get_user_model()

    def setUp(self):
        super().setUp()
        self.user = self.User.objects.create_user(
            username="test",
            email="test@test.com",
        )

        self.rm = BaseResourceManager()

    def test_get_concrete_manager(self):
        original_r_m_c_c = rm_settings.RESOURCE_MANAGER_CONCRETE_CLASS
        # mock class
        rm_settings.RESOURCE_MANAGER_CONCRETE_CLASS = "geonode.resource.tests.ResourceManagerClassTest"
        rm = BaseResourceManager()
        self.assertEqual(rm._concrete_resource_manager.__class__.__name__, "ResourceManagerClassTest")
        # re assign class to original
        rm_settings.RESOURCE_MANAGER_CONCRETE_CLASS = original_r_m_c_c

    def test__get_instance(self):
        # test with invalid object
        self.assertIsNone(self.rm._get_instance("invalid_uuid"))
        # Test with valid object
        self.assertIsNotNone(self.rm._get_instance(ResourceBase.objects.first().uuid))

    def test_search(self):
        # test with no specific resource_type provided
        result = self.rm.search({"title__icontains": "ipsum", "abstract__icontains": "ipsum"}, resource_type=None)
        self.assertEqual(result.count(), 3)
        # test with specific resource_type
        result = self.rm.search({"title__icontains": "ipsum", "abstract__icontains": "ipsum"}, resource_type=Document)
        self.assertEqual(result.count(), 2)

    def test_exists(self):
        dt = Dataset.objects.filter(uuid__isnull=False).exclude(uuid="").first()
        self.assertFalse(self.rm.exists("invalid_uuid"))
        self.assertTrue(self.rm.exists(dt.uuid))
        self.assertTrue(self.rm.exists("invalid_id", instance=dt))

    def test_delete(self):
        doc = create_single_doc("test_delete_doc")
        dt = create_single_dataset("test_delete_dataset")
        map = create_single_map("test_delete_dataset")
        Service.objects.create(base_url="http://fake_test", owner=self.user)

        # Add dataset to a map
        MapLayer.objects.create(map=map, name=dt.alternate).save()
        # Create the rating for dataset
        create_dataset_data(dt.resourcebase_ptr_id)
        res = self.rm.delete(doc.uuid, instance=doc)
        self.assertTrue(res)
        res = self.rm.delete(dt.uuid, instance=dt)
        self.assertTrue(res)
        # After dataset delete
        self.assertEqual(MapLayer.objects.filter(name="geonode:test_delete_dataset").count(), 0)

    def _create_dataset_with_styles(self, name, default_style, styles):
        dataset = create_single_dataset(name)
        dataset.default_style = default_style
        dataset.save()
        dataset.styles.set(styles)
        return dataset

    def test_delete_dataset_removes_exclusive_styles(self):
        default_style = Style.objects.create(name="exclusive_default")
        associated_style = Style.objects.create(name="exclusive_associated")
        unrelated_style = Style.objects.create(name="unrelated")
        # the default style is also one of the associated styles
        dataset = self._create_dataset_with_styles(
            "dataset_exclusive_styles", default_style, [default_style, associated_style]
        )

        self.assertTrue(self.rm.delete(dataset.uuid, instance=dataset))

        self.assertFalse(Dataset.objects.filter(pk=dataset.pk).exists())
        self.assertFalse(Style.objects.filter(pk__in=[default_style.pk, associated_style.pk]).exists())
        self.assertTrue(Style.objects.filter(pk=unrelated_style.pk).exists())

    def test_delete_dataset_removes_default_style_not_in_associated_styles(self):
        default_style = Style.objects.create(name="default_only")
        dataset = self._create_dataset_with_styles("dataset_default_only", default_style, [])

        self.assertTrue(self.rm.delete(dataset.uuid, instance=dataset))

        self.assertFalse(Style.objects.filter(pk=default_style.pk).exists())

    def test_delete_dataset_preserves_shared_styles(self):
        style_a = Style.objects.create(name="shared_a")
        style_b = Style.objects.create(name="shared_b")
        # each style is the default of one dataset and only associated to the other one
        first = self._create_dataset_with_styles("dataset_shared_first", style_a, [style_b])
        second = self._create_dataset_with_styles("dataset_shared_second", style_b, [style_a])

        self.assertTrue(self.rm.delete(first.uuid, instance=first))

        second.refresh_from_db()
        self.assertEqual(second.default_style, style_b)
        self.assertEqual(list(second.styles.all()), [style_a])

        # once the last dataset using them is gone, the styles are removed too
        self.assertTrue(self.rm.delete(second.uuid, instance=second))
        self.assertFalse(Style.objects.filter(pk__in=[style_a.pk, style_b.pk]).exists())

        # deleting again is a no-op
        self.assertFalse(self.rm.delete(second.uuid, instance=second))

    def test_create(self):
        dt = Dataset.objects.filter(uuid__isnull=False).exclude(uuid="").first()
        dataset_defaults = {"owner": self.user, "title": "test_create_dataset"}
        res = self.rm.create(dt.uuid, resource_type=Dataset)
        new_uuid = str(uuid4())
        res = self.rm.create(new_uuid, resource_type=Dataset, defaults=dataset_defaults)
        self.assertEqual(res, Dataset.objects.get(uuid=new_uuid))

    @override_settings(
        AUTO_ASSIGN_RESOURCE_OWNERSHIP_TO_ADMIN=False,
        RESOURCE_OWNERSHIP_ADMIN_USERNAME="admin",
    )
    def test_create_keeps_uploader_as_owner_when_auto_assign_disabled(self):
        new_uuid = str(uuid4())
        dataset_defaults = {"owner": self.user, "title": "create_owner_parity_feature_off"}
        resource = self.rm.create(new_uuid, resource_type=Dataset, defaults=dataset_defaults)
        self.assertEqual(resource.owner, self.user)

    @override_settings(
        AUTO_ASSIGN_RESOURCE_OWNERSHIP_TO_ADMIN=True,
        RESOURCE_OWNERSHIP_ADMIN_USERNAME="admin",
    )
    def test_create_assigns_admin_owner_and_grants_uploader_manage(self):
        admin = get_user_model().objects.get(username="admin")
        new_uuid = str(uuid4())
        dataset_defaults = {"owner": self.user, "title": "create_owner_auto_assign_admin"}
        resource = self.rm.create(new_uuid, resource_type=Dataset, defaults=dataset_defaults)
        self.assertEqual(resource.owner, admin)
        self.assertTrue(
            permissions_registry.user_has_perm(
                self.user,
                resource.get_self_resource(),
                "change_resourcebase_permissions",
                include_virtual=True,
            )
        )
        self.assertTrue(
            permissions_registry.user_has_perm(
                self.user,
                resource.get_self_resource(),
                "delete_resourcebase",
                include_virtual=True,
            )
        )

    @override_settings(
        AUTO_ASSIGN_RESOURCE_OWNERSHIP_TO_ADMIN=True,
        RESOURCE_OWNERSHIP_ADMIN_USERNAME="resource_owner_not_admin",
    )
    def test_create_fallbacks_to_first_superuser_when_configured_owner_not_superuser(self):
        non_admin = get_user_model().objects.create_user(
            username="resource_owner_not_admin",
            email="resource_owner_not_admin@test.com",
        )
        new_uuid = str(uuid4())
        map_defaults = {"owner": self.user, "title": "create_owner_fallback_not_admin"}
        resource = self.rm.create(new_uuid, resource_type=Map, defaults=map_defaults)
        self.assertNotEqual(resource.owner, non_admin)
        self.assertTrue(resource.owner.is_superuser)

    @override_settings(
        AUTO_ASSIGN_RESOURCE_OWNERSHIP_TO_ADMIN=True,
        RESOURCE_OWNERSHIP_ADMIN_USERNAME="   ",
    )
    def test_create_fallbacks_to_admin_when_username_setting_blank(self):
        admin = get_user_model().objects.get(username="admin")
        new_uuid = str(uuid4())
        dataset_defaults = {"owner": self.user, "title": "create_owner_blank_username"}
        resource = self.rm.create(new_uuid, resource_type=Dataset, defaults=dataset_defaults)
        self.assertEqual(resource.owner, admin)

    @override_settings(
        AUTO_ASSIGN_RESOURCE_OWNERSHIP_TO_ADMIN=True,
        RESOURCE_OWNERSHIP_ADMIN_USERNAME="admin",
    )
    def test_handler_applies_only_on_creation_flag(self):
        new_uuid = str(uuid4())
        dataset_defaults = {"owner": self.user, "title": "create_owner_creation_only_handler"}
        resource = self.rm.create(new_uuid, resource_type=Dataset, defaults=dataset_defaults)
        self.assertEqual(resource.owner.username, "admin")
        self.assertNotEqual(resource.owner, self.user)

        # On non-creation updates, uploader perms should follow the explicit payload and not be auto-forced to manage.
        perm_spec = {"users": {self.user.username: ["view_resourcebase"]}, "groups": {}}
        self.assertTrue(self.rm.set_permissions(resource.uuid, instance=resource, permissions=perm_spec, created=False))
        self.assertFalse(
            permissions_registry.user_has_perm(
                self.user,
                resource.get_self_resource(),
                "change_resourcebase_permissions",
                include_virtual=True,
            )
        )
        self.assertFalse(
            permissions_registry.user_has_perm(
                self.user,
                resource.get_self_resource(),
                "delete_resourcebase",
                include_virtual=True,
            )
        )

    def test_update(self):
        dt = create_single_dataset("test_update_dataset")
        vals = {"name": "new_name_test_update_dataset"}
        res = self.rm.update(dt.uuid, vals=vals, keywords=["testing"], regions=["not_known", "Africa"])
        self.assertIn("Africa", res.regions.values_list("name", flat=True))
        self.assertTrue(all(x in res.keywords.values_list("name", flat=True) for x in ["testing", "not_known"]))
        self.assertEqual(res.name, vals["name"])
        # TODO test metadatauploaded and xml file

    def test_ingest(self):
        dt_files = [os.path.join(GOOD_DATA, "raster", "relief_san_andres.tif")]
        # raises an exception if resource_type is not provided

        res = self.rm.create(
            None,
            resource_type=Document,
            defaults=dict(owner=self.user, files=dt_files),
        )
        # ingest with documents
        self.assertTrue(isinstance(res, Document))
        res.delete()
        # ingest with datasets
        res = self.rm.create(
            None,
            resource_type=Dataset,
            defaults=dict(owner=self.user, files=dt_files),
        )
        self.assertTrue(isinstance(res, Dataset))
        res.delete()

    def test_dataset_copy(self):
        trigger_user = self.User.objects.create_user(username="test_dataset_copy_trigger", email="trigger@test.com")

        def _copy_assert_resource(res, title):
            dataset_copy = None
            try:
                dataset_copy = self.rm.copy(res, owner=trigger_user, defaults=dict(title=title))
                self.assertIsNotNone(dataset_copy)
                self.assertEqual(dataset_copy.title, title)
                self.assertEqual(dataset_copy.owner, trigger_user)
            finally:
                if dataset_copy:
                    dataset_copy.delete()
                self.assertIsNotNone(res)
                res.delete()

        self.client.login(username="admin", password="admin")
        dt_files = [os.path.join(GOOD_DATA, "raster", "relief_san_andres.tif")]

        # copy with documents
        res = self.rm.create(
            None,
            resource_type=Document,
            defaults={
                "title": "relief_san_andres",
                "owner": self.user,
                "extension": "tif",
                "data_title": "relief_san_andres",
                "data_type": "tif",
                "files": dt_files,
            },
        )

        self.assertTrue(isinstance(res, Document))
        _copy_assert_resource(res, "Testing Document 2")

        # copy with datasets
        # copy with documents
        res = self.rm.create(
            None,
            resource_type=Dataset,
            defaults={
                "owner": self.user,
                "title": "Testing Dataset",
                "data_title": "relief_san_andres",
                "data_type": "tif",
                "files": dt_files,
            },
        )
        self.assertTrue(isinstance(res, Dataset))
        _copy_assert_resource(res, "Testing Dataset 2")

        # copy with maps
        res = create_single_map("A Test Map")
        self.assertTrue(isinstance(res, Map))
        _copy_assert_resource(res, "A Test Map 2")

    def test_resource_copy_with_linked_resources(self):
        def _copy_assert_resource(res, title):
            dataset_copy = None
            try:
                dataset_copy = self.rm.copy(res, owner=self.user, defaults=dict(title=title))
                self.assertIsNotNone(dataset_copy)
                self.assertEqual(dataset_copy.title, title)
            finally:
                if dataset_copy:
                    dataset_copy.delete()
                self.assertIsNotNone(res)
                res.delete()

        # copy with maps
        res = create_single_map("A Test Map")
        target = ResourceBase.objects.first()
        LinkedResource.objects.get_or_create(source_id=res.id, target_id=target.id)
        self.assertTrue(isinstance(res, Map))
        _copy_assert_resource(res, "A Test Map 2")

    def test_resource_copy_tracks_clone_relation(self):
        clone_of = LinkedResource.CLONE_OF
        related = LinkedResource.RELATED
        res = create_single_map("A Test Map")
        target = create_single_doc("A Test Doc")
        LinkedResource.objects.create(source=res, target=target)
        LinkedResource.objects.create(source=res, target=target, relation_type="custom")
        LinkedResource.objects.create(source=res, target=target, relation_type=LinkedResource.METADATA_SCHEMA)
        LinkedResource.objects.create(source=target, target=res)
        LinkedResource.objects.create(source=target, target=res, relation_type=LinkedResource.METADATA_SCHEMA)
        clone = clone_2 = None
        try:
            clone = self.rm.copy(res, owner=self.user, defaults=dict(title="A Test Map 2"))
            self.assertIsNotNone(clone)
            self.assertEqual([res.pk], list(LinkedResource.get_target_ids(clone, clone_of)))
            self.assertEqual([target.pk], list(LinkedResource.get_target_ids(clone, related)))
            self.assertEqual([target.pk], list(LinkedResource.get_target_ids(clone, "custom")))
            # cloned with the metadata, by its handler
            self.assertEqual([target.pk], list(LinkedResource.get_target_ids(clone, LinkedResource.METADATA_SCHEMA)))
            # the resources related to the source are not related to its clone as well
            self.assertEqual([res.pk], list(LinkedResource.get_target_ids(target, related)))
            self.assertEqual([res.pk], list(LinkedResource.get_target_ids(target, LinkedResource.METADATA_SCHEMA)))

            # the lineage is not inherited by a clone of the clone
            clone_2 = self.rm.copy(clone, owner=self.user, defaults=dict(title="A Test Map 3"))
            self.assertIsNotNone(clone_2)
            self.assertEqual([clone.pk], list(LinkedResource.get_target_ids(clone_2, clone_of)))
            self.assertEqual([target.pk], list(LinkedResource.get_target_ids(clone_2, related)))
        finally:
            for r in (clone_2, clone, target, res):
                if r:
                    r.delete()

    def test_copy_links_leaves_the_metadata_links_to_their_handler(self):
        res = create_single_map("A Test Map")
        clone = create_single_map("A Test Map 2")
        target = create_single_doc("A Test Doc")
        try:
            LinkedResource.objects.create(source=res, target=target, relation_type=LinkedResource.METADATA_SCHEMA)
            LinkedResource.copy_links(res, clone)
            self.assertEqual([], list(LinkedResource.get_target_ids(clone, LinkedResource.METADATA_SCHEMA)))
        finally:
            for r in (clone, target, res):
                r.delete()

    @override_settings(RESOURCE_CLONE_INCOMING_LINKS=True)
    def test_resource_copy_clones_the_incoming_links_the_user_can_edit(self):
        related = LinkedResource.RELATED
        res = create_single_map("A Test Map")
        editable = create_single_doc("A Test Doc Of The User", owner=self.user)
        not_editable = create_single_doc("A Test Doc Of Someone Else")
        metadata = LinkedResource.METADATA_SCHEMA
        for doc in (editable, not_editable):
            doc.set_default_permissions(owner=doc.owner)
            LinkedResource.objects.create(source=doc, target=res)
            LinkedResource.objects.create(source=doc, target=res, relation_type=metadata)
        clone = clone_2 = None
        try:
            clone = self.rm.copy(res, owner=self.user, defaults=dict(title="A Test Map 2"))
            self.assertIsNotNone(clone)
            self.assertCountEqual([res.pk, clone.pk], LinkedResource.get_target_ids(editable, related))
            self.assertEqual([res.pk], list(LinkedResource.get_target_ids(not_editable, related)))
            # the links of the metadata editor follow the same rule, through their handler
            self.assertCountEqual([res.pk, clone.pk], LinkedResource.get_target_ids(editable, metadata))
            self.assertEqual([res.pk], list(LinkedResource.get_target_ids(not_editable, metadata)))

            # nobody to check the permissions of
            clone_2 = create_single_map("A Test Map 3")
            LinkedResource.copy_links(res, clone_2)
            metadata_manager.update_schema_instance_partial(
                clone_2, metadata_manager.build_schema_instance(res), None, context={CONTEXT_COPY_SOURCE: res}
            )
            self.assertCountEqual([res.pk, clone.pk], LinkedResource.get_target_ids(editable, related))
            self.assertCountEqual([res.pk, clone.pk], LinkedResource.get_target_ids(editable, metadata))
        finally:
            for r in (clone_2, clone, editable, not_editable, res):
                if r:
                    r.delete()

    def test_resource_copy_carries_over_the_sparse_fields_in_the_schema(self):
        res = create_single_map("A Test Map With Sparse Fields")
        clone = None
        # the schema is cached: it has to be built again with the test field, and without it afterwards
        self.addCleanup(i18nCache.clear)
        try:
            with patch.dict(sparse_field_registry.sparse_fields):
                sparse_field_registry.register("test_sparse_in_schema", {"type": "string"})
                i18nCache.clear()
                SparseField.objects.create(resource=res, name="test_sparse_in_schema", value="a value")
                # no handler knows about it: it is not metadata of the schema
                SparseField.objects.create(resource=res, name="test_sparse_not_in_schema", value='["a", "b"]')

                clone = self.rm.copy(res, owner=self.user, defaults=dict(title="A Test Map With Sparse Fields 2"))
                self.assertIsNotNone(clone)
                self.assertCountEqual(
                    SparseField.objects.filter(resource_id=res.pk)
                    .exclude(name="test_sparse_not_in_schema")
                    .values_list("name", "value"),
                    SparseField.objects.filter(resource_id=clone.pk).values_list("name", "value"),
                )
        finally:
            for r in (clone, res):
                if r:
                    r.delete()

    def test_resource_copy_carries_over_metadata_and_permissions(self):
        res = create_single_map("A Test Map With Metadata")
        try:
            region = Region.objects.first()
            vals = {
                "abstract": "test abstract",
                "purpose": "test purpose",
                "supplemental_information": "test supplemental information",
                "data_quality_statement": "test data quality statement",
            }
            res = self.rm.update(res.uuid, instance=res, vals=vals, keywords=["foo", "bar"], regions=[region.name])

            thesaurus = Thesaurus.objects.create(identifier="test_thesaurus_copy", title="Test Thesaurus")
            tkeyword = ThesaurusKeyword.objects.create(thesaurus=thesaurus, alt_label="test_tkeyword")
            res.tkeywords.add(tkeyword)

            custom_group, _ = GroupProfile.objects.get_or_create(
                slug="test_copy_group", title="test_copy_group", access="private"
            )
            custom_perms = {
                "users": {self.user.username: ["view_resourcebase", "change_resourcebase"]},
                "groups": {custom_group.slug: ["view_resourcebase"]},
            }
            self.rm.set_permissions(res.uuid, instance=res, permissions=custom_perms)
            res.custodian = self.user

            # owner must be whoever triggers the clone (self.user), not res's own owner
            self.assertNotEqual(res.owner, self.user)
            dataset_copy = self.rm.copy(res, owner=self.user, defaults=dict(title="A Test Map With Metadata Copy"))
            try:
                self.assertIsNotNone(dataset_copy)
                self.assertEqual(dataset_copy.owner, self.user)
                self.assertNotEqual(res.uuid, dataset_copy.uuid)
                self.assertEqual([self.user], dataset_copy.custodian)
                self.assertEqual(res.abstract, dataset_copy.abstract)
                self.assertEqual(res.purpose, dataset_copy.purpose)
                self.assertEqual(res.supplemental_information, dataset_copy.supplemental_information)
                self.assertEqual(res.data_quality_statement, dataset_copy.data_quality_statement)
                self.assertCountEqual(
                    [k.name for k in res.keywords.all()], [k.name for k in dataset_copy.keywords.all()]
                )
                self.assertCountEqual(list(res.regions.all()), list(dataset_copy.regions.all()))
                self.assertCountEqual(list(res.tkeywords.all()), list(dataset_copy.tkeywords.all()))

                source_perms = permissions_registry.get_perms(instance=res, include_virtual=False)
                copy_perms = permissions_registry.get_perms(instance=dataset_copy, include_virtual=False)
                # self.user is the copy's new owner, so the permission engine promotes it to full
                # owner perms on top of whatever custom perms it already had (AdvancedSecurityWorkflowManager
                # always grants the owner admin+view perms) - it's the one entry expected to differ.
                for perm_key in ("users", "groups"):
                    source_entries = {
                        profile.pk: set(perms) for profile, perms in source_perms.get(perm_key, {}).items()
                    }
                    copy_entries = {profile.pk: set(perms) for profile, perms in copy_perms.get(perm_key, {}).items()}
                    if perm_key == "users":
                        source_entries.pop(self.user.pk, None)
                        copy_entries.pop(self.user.pk, None)
                    self.assertEqual(source_entries, copy_entries)
                # sanity: our own custom entries actually landed (owner promotion is a superset, not a replacement)
                copy_user_perms = {profile.username: set(perms) for profile, perms in copy_perms["users"].items()}
                self.assertTrue(
                    set(custom_perms["users"][self.user.username]).issubset(copy_user_perms[self.user.username])
                )
                copy_group_perms = {group.name: perms for group, perms in copy_perms["groups"].items()}
                self.assertCountEqual(copy_group_perms[custom_group.slug], custom_perms["groups"][custom_group.slug])
            finally:
                if dataset_copy:
                    dataset_copy.delete()
        finally:
            res.delete()

    def test_exec(self):
        map = create_single_map("test_exec_map")
        self.assertIsNone(self.rm.exec("set_style", None, instance=None))
        self.assertEqual(self.rm.exec("set_style", map.uuid, instance=map), map)

    def test_transfer_ownership(self):
        previous_owner = get_user_model().objects.create(username="previous_owner")
        new_owner = get_user_model().objects.create(username="new_owner")
        doc = create_single_doc("test_transfer_ownership_doc", owner=previous_owner)

        self.assertEqual(doc.owner, previous_owner)
        self.assertTrue(
            permissions_registry.user_has_perm(
                previous_owner, doc.get_self_resource(), "change_resourcebase", include_virtual=True
            )
        )
        self.assertFalse(
            permissions_registry.user_has_perm(
                new_owner, doc.get_self_resource(), "change_resourcebase", include_virtual=True
            )
        )

        self.rm.transfer_ownership(doc, new_owner, previous_owner)

        doc.refresh_from_db()
        self.assertEqual(doc.owner, new_owner)

        self.assertTrue(
            permissions_registry.user_has_perm(
                new_owner, doc.get_self_resource(), "change_resourcebase", include_virtual=True
            )
        )
        self.assertTrue(
            permissions_registry.user_has_perm(
                new_owner, doc.get_self_resource(), "delete_resourcebase", include_virtual=True
            )
        )

        self.assertFalse(
            permissions_registry.user_has_perm(
                previous_owner, doc.get_self_resource(), "change_resourcebase", include_virtual=True
            )
        )
        self.assertFalse(
            permissions_registry.user_has_perm(
                previous_owner, doc.get_self_resource(), "delete_resourcebase", include_virtual=True
            )
        )

    def test_remove_permissions(self):
        with self.settings(DEFAULT_ANONYMOUS_PERMISSIONS="view"):
            dt = create_single_dataset("test_dataset")
            map = create_single_map("test_exec_map")
            self.assertFalse(self.rm.remove_permissions("invalid", instance=None))
            self.assertTrue(self.rm.remove_permissions(map.uuid, instance=map))
            self.assertTrue(self.rm.remove_permissions(dt.uuid, instance=dt))

    def test_set_permissions(self):
        norman = get_user_model().objects.get(username="norman")
        anonymous = get_user_model().objects.get(username="AnonymousUser")
        doc = create_single_doc("test_delete_doc")
        map = create_single_map("test_delete_dataset")
        dt = create_single_dataset("test_delete_dataset")
        public_group, _public_created = GroupProfile.objects.get_or_create(
            slug="public_group", title="public_group", access="public"
        )
        private_group, _private_created = GroupProfile.objects.get_or_create(
            slug="private_group", title="private_group", access="private"
        )

        perm_spec = {
            "users": {
                "AnonymousUser": ["change_dataset_style", "view_resourcebase"],
                "norman": ["view_resourcebase", "change_dataset_style"],
            },
            "groups": {
                "public_group": ["view_resourcebase"],
                "private_group": ["view_resourcebase", "change_resourcebase"],
            },
        }
        self.assertTrue(self.rm.set_permissions(dt.uuid, instance=dt, permissions=perm_spec))
        self.assertFalse(self.rm.set_permissions("invalid_uuid", instance=None, permissions=perm_spec))
        # Test permissions assigned
        self.assertTrue(norman.has_perm("change_dataset_style", dt))
        self.assertFalse(norman.has_perm("change_resourcebase", dt.get_self_resource()))
        # Test with no specified permissions
        with patch("geonode.security.utils.skip_registered_members_common_group") as mock_v:
            mock_v.return_value = True
            with self.settings(DEFAULT_ANONYMOUS_PERMISSIONS="none"):
                self.assertTrue(self.rm.remove_permissions(dt.uuid, instance=dt))
                self.assertFalse(anonymous.has_perm("view_resourcebase", dt.get_self_resource()))
                self.assertFalse(anonymous.has_perm("download_resourcebase", dt.get_self_resource()))
        # Test "download" permissions retention policy
        perm_spec = {
            "users": {
                "AnonymousUser": ["view_resourcebase", "download_resourcebase"],
                "norman": ["view_resourcebase", "download_resourcebase"],
            },
            "groups": {
                "public_group": ["view_resourcebase", "download_resourcebase"],
                "private_group": ["view_resourcebase", "download_resourcebase", "change_resourcebase"],
            },
        }
        # 1. "download" permissions are allowed on "Datasets"
        self.assertTrue(self.rm.set_permissions(dt.uuid, instance=dt, permissions=perm_spec))
        self.assertTrue(norman.has_perm("download_resourcebase", dt.get_self_resource()))
        # 2. "download" permissions are allowed on "Documents"
        self.assertTrue(self.rm.set_permissions(doc.uuid, instance=doc, permissions=perm_spec))
        self.assertTrue(norman.has_perm("download_resourcebase", doc.get_self_resource()))
        # 3. "download" permissions are NOT allowed on "Maps"
        self.assertTrue(self.rm.set_permissions(map.uuid, instance=map, permissions=perm_spec))
        self.assertFalse(norman.has_perm("download_resourcebase", map.get_self_resource()))

    def test_set_thumbnail(self):
        doc = create_single_doc("test_thumb_doc")
        dt = create_single_dataset("test_thumb_dataset")
        self.assertFalse(self.rm.set_thumbnail("invalid_uuid"))
        self.assertTrue(self.rm.set_thumbnail(dt.uuid, instance=dt))
        self.assertTrue(self.rm.set_thumbnail(doc.uuid, instance=doc))

    @patch("geonode.documents.tasks.create_document_thumbnail.apply")
    def test_set_thumbnail_skips_remote_document(self, create_thumb):
        doc = create_single_doc("test_remote_thumb_doc")
        doc.doc_url = "http://example.com/test.pdf"
        doc.save()

        self.assertFalse(self.rm.set_thumbnail(doc.uuid, instance=doc))
        create_thumb.assert_not_called()

    def test_set_thumbnail_algo(self):
        thumb_path = os.path.join(os.path.dirname(__file__), "../tests/data/thumb_sample.png")
        image = io.open(thumb_path, "rb").read()
        doc = create_single_doc("test_thumb_doc")

        self.assertTrue(self.rm.set_thumbnail(doc.uuid, instance=doc), "Error in using default image algo")
        self.assertTrue(
            self.rm.set_thumbnail(doc.uuid, instance=doc, thumbnail=image, thumbnail_algorithm=ThumbnailAlgorithms.fit),
            "Error in using FIT image algo",
        )
        self.assertTrue(
            self.rm.set_thumbnail(
                doc.uuid, instance=doc, thumbnail=image, thumbnail_algorithm=ThumbnailAlgorithms.scale
            ),
            "Error in using SCALE image algo",
        )


class DummyDocumentManager(BaseResourceManager):
    handled_model = Document


class TestResourceManagerRegistry(GeoNodeBaseTestSupport):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        create_models(b"dataset")
        create_models(b"map")
        create_models(b"document")

    def setUp(self):
        super().setUp()
        self.registry = ResourceManagerRegistry()
        self.registry.reset()
        resource_manager_registry.init_registry()

    def tearDown(self):
        self.registry.reset()
        super().tearDown()

    def test_get_for_model_real_managers(self):
        self.assertIsInstance(resource_manager_registry.get_for_model(Document), DocumentResourceManager)
        self.assertIsInstance(resource_manager_registry.get_for_model(Map), MapResourceManager)
        self.assertIsInstance(resource_manager_registry.get_for_model(Dataset), DatasetResourceManager)
        self.assertIsInstance(resource_manager_registry.get_for_model(GeoApp), GeoAppResourceManager)

    def test_lazy_loader_real_managers(self):
        self.assertIsInstance(document_manager.get_instance(), DocumentResourceManager)
        self.assertIsInstance(map_manager.get_instance(), MapResourceManager)
        self.assertIsInstance(dataset_manager.get_instance(), DatasetResourceManager)
        self.assertIsInstance(geoapp_manager.get_instance(), GeoAppResourceManager)

    def test_get_for_instance_from_objects(self):
        doc = Document.objects.first()
        map_obj = Map.objects.first()
        ds = Dataset.objects.first()
        self.assertIsInstance(resource_manager_registry.get_for_instance(doc), DocumentResourceManager)
        self.assertIsInstance(resource_manager_registry.get_for_instance(map_obj), MapResourceManager)
        self.assertIsInstance(resource_manager_registry.get_for_instance(ds), DatasetResourceManager)

    def test_add_and_get_for_instance(self):
        mgr = DummyDocumentManager()
        self.registry.add(mgr)
        self.assertIs(self.registry.get_for_model(Document), mgr)
        doc = Document.objects.first()
        self.assertIs(self.registry.get_for_instance(doc), mgr)

    def test_remove_missing_manager_raises(self):
        mgr = DummyDocumentManager()
        self.registry.add(mgr)
        self.registry.remove(Document)
        with self.assertRaises(ValueError):
            self.registry.get_for_model(Document)

    def test_get_for_type_and_uuid(self):
        mgr = DummyDocumentManager()
        self.registry.add(mgr)
        self.assertIs(self.registry.get_for_type("document"), mgr)
        doc = Document.objects.first()
        self.assertIs(self.registry.get_for_uuid(doc.uuid), mgr)

    def test_get_for_instance_none_raises(self):
        with self.assertRaises(ValueError):
            self.registry.get_for_instance(None)
