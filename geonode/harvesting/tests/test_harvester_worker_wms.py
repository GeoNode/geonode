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
from unittest import mock

import requests
from django.test import TestCase

from geonode.base.models import Link
from geonode.base.populate_test_data import create_single_dataset
from geonode.harvesting.harvesters import wms
from geonode.tests.base import GeoNodeBaseSimpleTestSupport


class WmsModuleTestCase(GeoNodeBaseSimpleTestSupport):
    def test_get_nsmap(self):
        fixtures = [
            ({None: "ns1uri", "ns2": "ns2uri"}, {"wms": "ns1uri", "ns2": "ns2uri"}),
            ({"ns1": "ns1uri", "ns2": "ns2uri"}, {"ns1": "ns1uri", "ns2": "ns2uri"}),
        ]
        for original, expected in fixtures:
            result = wms._get_nsmap(original)
            self.assertEqual(result, expected)

    def test_harvested_resource_has_no_store(self):
        # store is a GeoServer grouping, so harvested datasets must not claim one (#14381)
        data = {
            "contact": {"role": "", "name": "someone"},
            "layers": [
                {
                    "name": "bahra",
                    "title": "Bahra",
                    "abstract": "",
                    "keywords": [],
                    "spatial_extent": None,
                    "crs": "EPSG:4326",
                    "wms_url": "https://wms.example.org/geoserver/wms?layers=bahra",
                }
            ],
        }
        worker = wms.OgcWmsHarvester("https://wms.example.org/geoserver/wms", 1)
        harvestable_resource = mock.MagicMock(unique_identifier="bahra", geonode_resource=None)
        with mock.patch.object(worker, "_get_data", return_value=data):
            harvested = worker.get_resource(harvestable_resource)
        self.assertIsNone(harvested.resource_descriptor.additional_parameters["store"])

    @mock.patch("geonode.services.models.Service")
    def test_check_availability_times_out(self, mock_service):
        mock_service.objects.filter.return_value.select_related.return_value.first.return_value = None
        worker = wms.OgcWmsHarvester("https://example.com/wms", 1)
        with mock.patch.object(worker.http_session, "get", side_effect=requests.ReadTimeout) as mock_get:
            self.assertFalse(worker.check_availability(timeout_seconds=3))
        self.assertEqual(mock_get.call_args.kwargs["timeout"], 3)


class WmsWfsLinkTestCase(TestCase):
    old_wfs_url = "https://wms.example.org/geoserver/old/wfs"
    new_wfs_url = "https://wms.example.org/geoserver/wfs"

    def setUp(self):
        self.dataset = create_single_dataset("bahra", workspace="remoteWorkspace")
        self.worker = wms.OgcWmsHarvester("https://wms.example.org/geoserver/wms", 1)

    def _describe_layer(self, attrs, ok=True):
        attributes = " ".join(f'{k}="{v}"' for k, v in attrs.items())
        content = f'<WMS_DescribeLayerResponse version="1.1.1"><LayerDescription name="bahra" {attributes}/></WMS_DescribeLayerResponse>'
        response = mock.MagicMock(content=content.encode())
        response.__bool__.return_value = ok
        return mock.patch.object(self.worker, "wms_call", return_value=response)

    def _wfs_urls(self):
        return list(Link.objects.filter(resource=self.dataset, link_type="OGC:WFS").values_list("url", flat=True))

    def _add_wfs_link(self):
        Link.objects.create(
            resource=self.dataset,
            link_type="OGC:WFS",
            name="OGC WFS: remoteWorkspace Service",
            url=self.old_wfs_url,
            extension="html",
            mime="text/html",
        )

    def test_creates_wfs_link(self):
        with self._describe_layer({"owsType": "WFS", "owsURL": self.new_wfs_url}):
            self.worker._update_wfs_link(self.dataset)
        self.assertEqual(self._wfs_urls(), [self.new_wfs_url])

    def test_updates_existing_wfs_link(self):
        self._add_wfs_link()
        with self._describe_layer({"owsType": "WFS", "wfs": self.new_wfs_url}):
            self.worker._update_wfs_link(self.dataset)
        self.assertEqual(self._wfs_urls(), [self.new_wfs_url])

    def test_removes_wfs_link_when_not_reported(self):
        self._add_wfs_link()
        with self._describe_layer({"owsType": "WCS", "owsURL": "https://wms.example.org/geoserver/wcs"}):
            self.worker._update_wfs_link(self.dataset)
        self.assertEqual(self._wfs_urls(), [])

    def test_keeps_wfs_link_when_describe_layer_fails(self):
        self._add_wfs_link()
        with self._describe_layer({"owsType": "WCS"}, ok=False):
            self.worker._update_wfs_link(self.dataset)
        self.assertEqual(self._wfs_urls(), [self.old_wfs_url])
