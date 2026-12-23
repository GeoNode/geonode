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
import importlib
import os
from django.apps import apps
from django.test import override_settings
from dynamic_models.models import ModelSchema, FieldSchema
import mock
from geonode.base.populate_test_data import create_single_dataset, create_single_doc
from geonode.upload.models import ResourceHandlerInfo
from geonode.upload.tests.utils import ImporterBaseTestSupport, TransactionImporterBaseTestSupport
import uuid


class TestModelSchemaSignal(TransactionImporterBaseTestSupport):
    databases = ("default", "datastore")

    def setUp(self):
        self.resource = create_single_dataset(name=f"test_dataset_{uuid.uuid4()}")
        ResourceHandlerInfo.objects.create(
            resource=self.resource,
            handler_module_path="geonode.upload.handlers.shapefile.handler.ShapeFileHandler",
        )
        self.dynamic_model = ModelSchema.objects.create(name=self.resource.name, db_name="datastore")
        self.dynamic_model_field = FieldSchema.objects.create(
            name="field",
            class_name="django.db.models.IntegerField",
            model_schema=self.dynamic_model,
        )

    @mock.patch.dict(os.environ, {"IMPORTER_ENABLE_DYN_MODELS": "True"})
    @override_settings(IMPORTER_ENABLE_DYN_MODELS=True)
    def test_delete_dynamic_model(self):
        """
        Ensure that the dynamic model is deleted
        """
        # create needed resource handler info

        ResourceHandlerInfo.objects.create(
            resource=self.resource,
            handler_module_path="geonode.upload.handlers.gpkg.handler.GPKGFileHandler",
        )
        self.resource.delete()
        self.assertFalse(ModelSchema.objects.filter(name="test_dataset").exists())
        self.assertFalse(FieldSchema.objects.filter(model_schema=self.dynamic_model, name="field").exists())


class TestDocumentHandlerInfoMigration(ImporterBaseTestSupport):
    def test_legacy_documents_get_the_document_handler(self):
        """
        A document created before the importer handled them must be assigned to the document handler
        """
        migration = importlib.import_module("geonode.upload.migrations.0055_document_handler_info")
        legacy = create_single_doc(f"legacy_doc_{uuid.uuid4()}")
        imported = create_single_doc(f"imported_doc_{uuid.uuid4()}")
        ResourceHandlerInfo.objects.create(resource=imported, handler_module_path="custom.DocumentHandler")

        migration.document_migration(apps, None)
        # running it again must not duplicate the info
        migration.document_migration(apps, None)

        info = ResourceHandlerInfo.objects.get(resource=legacy)
        self.assertEqual("geonode.upload.handlers.document.handler.DocumentFileHandler", info.handler_module_path)
        self.assertDictEqual({"is_legacy": True}, info.kwargs)
        self.assertEqual(
            "custom.DocumentHandler", ResourceHandlerInfo.objects.get(resource=imported).handler_module_path
        )
