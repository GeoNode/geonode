#########################################################################
#
# Copyright (C) 2016 OSGeo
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
from unittest import mock
import tempfile

from django.core.management import call_command
from django.core.management.base import CommandError

from geonode.tests.base import GeoNodeBaseTestSupport
from geonode.base.models import Configuration
from django.conf import settings

from geonode.br.management.commands.backup import Command as BackupCommand
from geonode.br.management.commands.utils.utils import Config


class BackupCommandTests(GeoNodeBaseTestSupport):
    def setUp(self):
        super().setUp()
        # make sure Configuration exists in the database for Read Only mode tests
        Configuration.load()

    # force backup interruption before starting the procedure itself
    @mock.patch("geonode.br.management.commands.utils.utils.confirm", return_value=False)
    # mock geonode.base.models.Configuration save() method
    @mock.patch("geonode.base.models.Configuration.save", return_value=None)
    def test_with_read_only_mode(self, mock_configuration_save, fake_confirm):
        with tempfile.TemporaryDirectory() as tmp_dir:
            args = []
            kwargs = {
                "backup_dir": tmp_dir,
                "config": os.path.join(
                    os.path.dirname(os.path.abspath(__file__)), "..", "management/commands/settings_sample.ini"
                ),
            }

            call_command("backup", *args, **kwargs)

            # make sure Configuration was saved twice (Read-Only set, and revert)
            self.assertEqual(mock_configuration_save.call_count, 2)

    # force backup interruption before starting the procedure itself
    @mock.patch("geonode.br.management.commands.utils.utils.confirm", return_value=False)
    # mock geonode.base.models.Configuration save() method
    @mock.patch("geonode.base.models.Configuration.save", return_value=None)
    def test_without_read_only_mode(self, mock_configuration_save, fake_confirm):
        with tempfile.TemporaryDirectory() as tmp_dir:
            args = ["--skip-read-only"]
            kwargs = {
                "backup_dir": tmp_dir,
                "config": os.path.join(
                    os.path.dirname(os.path.abspath(__file__)), "..", "management/commands/settings_sample.ini"
                ),
            }

            call_command("backup", *args, **kwargs)

            # make sure Configuration wasn't called at all
            self.assertEqual(mock_configuration_save.call_count, 0)

    # force backup interruption before starting the procedure itself
    @mock.patch("geonode.br.management.commands.utils.utils.confirm", return_value=False)
    # mock geonode.base.models.Configuration save() method
    @mock.patch("geonode.base.models.Configuration.save", return_value=None)
    def test_config_file_not_provided(self, mock_configuration_save, fake_confirm):
        with tempfile.TemporaryDirectory() as tmp_dir:
            args = ["--skip-read-only"]
            kwargs = {"backup_dir": tmp_dir}

            with self.assertRaises(CommandError) as exc:
                call_command("backup", *args, **kwargs)

            self.assertIn(
                "andatory option (-c / --config)",
                exc.exception.args[0],
                'Can not match message about mandatory option (-c / --config)" exception',
            )

    # force backup interruption before starting the procedure itself
    @mock.patch("geonode.br.management.commands.utils.utils.confirm", return_value=False)
    # mock geonode.base.models.Configuration save() method
    @mock.patch("geonode.base.models.Configuration.save", return_value=None)
    def test_config_file_does_not_exist(self, mock_configuration_save, fake_confirm):
        with tempfile.TemporaryDirectory() as tmp_dir:
            args = ["--skip-read-only"]
            kwargs = {"backup_dir": tmp_dir, "config": "/some/random/path"}

            with self.assertRaises(CommandError) as exc:
                call_command("backup", *args, **kwargs)

            self.assertIn("file does not exist", exc.exception.args[0], '"file does not exist" exception expected.')

    @mock.patch("geonode.br.management.commands.utils.utils.subprocess.call", return_value=0)
    @mock.patch("geonode.br.management.commands.utils.utils.get_tables", return_value=["roads"])
    def test_vector_dump_does_not_remove_raster_dump(self, mock_get_tables, mock_pg_dump):
        with tempfile.TemporaryDirectory() as datadir, tempfile.TemporaryDirectory() as target:
            os.makedirs(os.path.join(datadir, "geonode"))
            open(os.path.join(datadir, "geonode", "raster.tif"), "w").close()
            config = Config({"config": "settings_sample.ini", "gs_data_dir": datadir})

            BackupCommand().dump_geoserver_raster_data(config, settings, target)
            BackupCommand().dump_geoserver_vector_data(config, settings, target)

            # raster dump is not wiped by the vector dump
            self.assertTrue(os.path.isfile(os.path.join(target, "gs_data_dir", "geonode", "raster.tif")))
            # vector dump is written to its own folder
            self.assertIn(os.path.join(target, "geonode_backup", "vector"), mock_pg_dump.call_args[0][0])
