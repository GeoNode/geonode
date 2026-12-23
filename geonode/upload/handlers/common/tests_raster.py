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
import tempfile
from unittest.mock import MagicMock
from django.test import TestCase, override_settings
from mock import patch
from geonode.upload.handlers.common.raster import BaseRasterFileHandler
from django.contrib.auth import get_user_model
from geonode.upload import project_dir
from geonode.upload.orchestrator import orchestrator
from geonode.base.populate_test_data import create_single_dataset
from geonode.resource.models import ExecutionRequest


class TestBaseRasterFileHandler(TestCase):
    databases = ("default",)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.handler = BaseRasterFileHandler()
        cls.valid_raster = f"{project_dir}/tests/fixture/test_raster.tif"
        cls.user, _ = get_user_model().objects.get_or_create(username="admin")
        cls.valid_files = {"base_file": cls.valid_raster}
        cls.owner = get_user_model().objects.first()
        cls.layer = create_single_dataset(name="test_grid", owner=cls.owner)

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

    @patch("geonode.upload.handlers.common.vector.BaseVectorFileHandler.get_ogr2ogr_driver")
    @patch("geonode.upload.handlers.common.vector.chord")
    def test_import_resource_should_not_be_imported(self, celery_chord, ogr2ogr_driver):
        """
        If the resource exists and should be skept, the celery task
        is not going to be called and the layer is skipped
        """
        exec_id = None
        try:
            # create the executionId
            exec_id = orchestrator.create_execution_request(
                user=get_user_model().objects.first(),
                func_name="funct1",
                step="step",
                input_params={"files": self.valid_files, "skip_existing_layer": True},
            )

            # start the resource import
            self.handler.import_resource(files=self.valid_files, execution_id=str(exec_id))

            celery_chord.assert_not_called()
        finally:
            if exec_id:
                ExecutionRequest.objects.filter(exec_id=exec_id).delete()

    @patch("geonode.upload.handlers.common.raster.import_orchestrator.apply_async")
    def test_import_resource_should_work(self, import_orchestrator):
        try:
            exec_id = orchestrator.create_execution_request(
                user=get_user_model().objects.first(),
                func_name="funct1",
                step="step",
                input_params={"files": self.valid_files},
            )

            # start the resource import
            self.handler.import_resource(files=self.valid_files, execution_id=str(exec_id))

            import_orchestrator.assert_called_once()
        finally:
            if exec_id:
                ExecutionRequest.objects.filter(exec_id=exec_id).delete()

    def test_overwrite_geoserver_resource_delete_resource_failure_is_non_fatal(self):
        """
        If _delete_resource raises during a replace, overwrite_geoserver_resource
        must log a warning and continue to publish_resources rather than failing.
        """
        mock_catalog = MagicMock()
        mock_store = MagicMock()
        mock_workspace = MagicMock()
        resource = {"name": "test_raster"}

        with patch.object(self.handler, "_delete_resource", side_effect=Exception("GeoServer 500")):
            with patch.object(self.handler, "_delete_store") as mock_delete_store:
                with patch.object(self.handler, "publish_resources", return_value=True) as mock_publish:
                    result = self.handler.overwrite_geoserver_resource(
                        resource, mock_catalog, mock_store, mock_workspace
                    )
                    # _delete_store must still be attempted even if _delete_resource failed
                    mock_delete_store.assert_called_once()
                    mock_publish.assert_called_once()
                    self.assertTrue(result)

    def test_overwrite_geoserver_resource_delete_store_failure_is_non_fatal(self):
        """
        If _delete_store raises during a replace, overwrite_geoserver_resource
        must log a warning and continue to publish_resources rather than failing.
        """
        mock_catalog = MagicMock()
        mock_store = MagicMock()
        mock_workspace = MagicMock()
        resource = {"name": "test_raster"}

        with patch.object(self.handler, "_delete_resource"):
            with patch.object(self.handler, "_delete_store", side_effect=Exception("GeoServer 500")):
                with patch.object(self.handler, "publish_resources", return_value=True) as mock_publish:
                    result = self.handler.overwrite_geoserver_resource(
                        resource, mock_catalog, mock_store, mock_workspace
                    )
                    mock_publish.assert_called_once()
                    self.assertTrue(result)

    def test_overwrite_geoserver_resource_both_deletes_fail_still_publishes(self):
        """
        If both _delete_resource and _delete_store raise, publish_resources
        must still be called — the store will be overwritten by publish.
        """
        mock_catalog = MagicMock()
        mock_store = MagicMock()
        mock_workspace = MagicMock()
        resource = {"name": "test_raster"}

        with patch.object(self.handler, "_delete_resource", side_effect=Exception("GeoServer 500")):
            with patch.object(self.handler, "_delete_store", side_effect=Exception("GeoServer 500")):
                with patch.object(self.handler, "publish_resources", return_value=True) as mock_publish:
                    result = self.handler.overwrite_geoserver_resource(
                        resource, mock_catalog, mock_store, mock_workspace
                    )
                    mock_publish.assert_called_once()
                    self.assertTrue(result)

    def test_overwrite_geoserver_resource_success_calls_all_steps(self):
        """
        When everything works, all three steps must be called in order.
        """
        mock_catalog = MagicMock()
        mock_store = MagicMock()
        mock_workspace = MagicMock()
        resource = {"name": "test_raster"}

        with patch.object(self.handler, "_delete_resource") as mock_delete_resource:
            with patch.object(self.handler, "_delete_store") as mock_delete_store:
                with patch.object(self.handler, "publish_resources", return_value=True) as mock_publish:
                    result = self.handler.overwrite_geoserver_resource(
                        resource, mock_catalog, mock_store, mock_workspace
                    )
                    mock_delete_resource.assert_called_once_with(resource, mock_catalog, mock_workspace)
                    mock_delete_store.assert_called_once_with(resource, mock_catalog, mock_workspace)
                    mock_publish.assert_called_once_with([resource], mock_catalog, mock_store, mock_workspace)
                    self.assertTrue(result)

    def _create_staging_folder(self, base_dir=None):
        """Create a fake upload staging folder with a raster inside"""
        folder = tempfile.mkdtemp(dir=base_dir)
        base_file = os.path.join(folder, "sample.tif")
        shutil.copy(self.valid_raster, base_file)
        return folder, base_file

    def _create_exec(self, base_file):
        return orchestrator.create_execution_request(
            user=self.user,
            func_name="funct1",
            step="step",
            input_params={"files": {"base_file": base_file}, "temporary_files": {"base_file": base_file}},
        )

    def test_perform_last_step_removes_temporary_files(self):
        """
        After a successful upload the staging folder must be removed
        """
        folder, base_file = self._create_staging_folder()
        exec_id = self._create_exec(base_file)
        try:
            self.handler.perform_last_step(str(exec_id))
            self.assertFalse(os.path.exists(folder))
        finally:
            shutil.rmtree(folder, ignore_errors=True)
            ExecutionRequest.objects.filter(exec_id=exec_id).delete()

    def test_perform_last_step_keeps_files_in_assets_root(self):
        """
        Files already stored in the ASSETS_ROOT must never be removed
        """
        assets_root = tempfile.mkdtemp()
        _, base_file = self._create_staging_folder(base_dir=assets_root)
        exec_id = self._create_exec(base_file)
        try:
            with override_settings(ASSETS_ROOT=assets_root):
                self.handler.perform_last_step(str(exec_id))
            self.assertTrue(os.path.exists(base_file))
        finally:
            shutil.rmtree(assets_root, ignore_errors=True)
            ExecutionRequest.objects.filter(exec_id=exec_id).delete()

    def test_import_resource_rollback_removes_temporary_files(self):
        """
        If the upload fails, the rollback must remove the staging folder
        """
        folder, base_file = self._create_staging_folder()
        exec_id = self._create_exec(base_file)
        try:
            self.handler._import_resource_rollback(str(exec_id))
            self.assertFalse(os.path.exists(folder))
        finally:
            shutil.rmtree(folder, ignore_errors=True)
            ExecutionRequest.objects.filter(exec_id=exec_id).delete()

    @patch("geonode.upload.publisher.DataPublisher")
    @patch("geonode.upload.handlers.common.raster.BaseHandler.create_asset_and_link")
    def test_create_asset_and_link_points_store_to_raster(self, create_asset, publisher):
        """
        The coverage store must point to the raster even if a sidecar file comes first in the asset
        """
        create_asset.return_value = MagicMock(location=["/assets/x/sample.sld", "/assets/x/sample.tif"])
        http_request = publisher.return_value.cat.http_request
        files = {"base_file": "/tmp/upload/sample.tif", "sld_file": "/tmp/upload/sample.sld"}

        self.handler.create_asset_and_link(self.layer, files)

        payload = http_request.call_args_list[0].kwargs["data"]
        self.assertEqual("<coverageStore><url>/assets/x/sample.tif</url></coverageStore>", payload)
