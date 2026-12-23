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
from io import BytesIO
import logging
from unittest.mock import patch

from django.contrib.auth import get_user_model
from urllib.parse import urljoin

from django.conf import settings
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from guardian.shortcuts import assign_perm, get_anonymous_user

from geonode.base.enumerations import SOURCE_TYPE_REMOTE
from geonode.base.models import Link
from geonode.base.populate_test_data import create_models, create_single_dataset
from geonode.layers.models import Attribute, Dataset
from geonode.maps.models import Map, MapLayer
from geonode.metadata.models import SparseField

logger = logging.getLogger(__name__)


class DatasetsApiTests(APITestCase):
    fixtures = ["initial_data.json", "group_test_data.json", "default_oauth_apps.json"]

    @classmethod
    def setUpTestData(cls):
        create_models(b"document")
        create_models(b"map")
        create_models(b"dataset")

    def setUp(self):
        self.exml_path = f"{settings.PROJECT_ROOT}/base/fixtures/test_xml.xml"

    def test_datasets(self):
        """
        Ensure we can access the Layers list.
        """
        url = reverse("datasets-list")
        # Anonymous
        response = self.client.get(url, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 5)
        self.assertEqual(response.data["total"], 8)

        # Pagination
        self.assertEqual(len(response.data["datasets"]), 8)
        logger.debug(response.data)

        for _l in response.data["datasets"]:
            self.assertTrue(_l["resource_type"], "dataset")
        # Test list response doesn't have attribute_set
        self.assertIsNotNone(response.data["datasets"][0].get("ptype"))
        self.assertIsNone(response.data["datasets"][0].get("attribute_set"))
        self.assertIsNone(response.data["datasets"][0].get("featureinfo_custom_template"))

        _dataset = Dataset.objects.first()
        assign_perm("base.view_resourcebase", get_anonymous_user(), _dataset.get_self_resource())

        # Test detail response has attribute_set
        url = urljoin(f"{reverse('datasets-list')}/", f"{_dataset.pk}")
        response = self.client.get(url, format="json")
        self.assertIsNotNone(response.data["dataset"].get("ptype"))
        self.assertIsNotNone(response.data["dataset"].get("subtype"))
        self.assertIsNotNone(response.data["dataset"].get("attribute_set"))

        # Test "featureinfo_custom_template"
        _attribute, _ = Attribute.objects.get_or_create(dataset=_dataset, attribute="name")
        try:
            _attribute.visible = True
            _attribute.attribute_type = Attribute.TYPE_PROPERTY
            _attribute.description = "The Name"
            _attribute.attribute_label = "Name"
            _attribute.display_order = 1
            _attribute.save()

            url = urljoin(f"{reverse('datasets-list')}/", f"{_dataset.pk}")
            response = self.client.get(url, format="json")
            self.assertIsNotNone(response.data["dataset"].get("featureinfo_custom_template"))
            self.assertEqual(
                response.data["dataset"].get("featureinfo_custom_template"),
                '<div style="overflow-x:hidden"><div class="row"><div class="col-xs-6" style="font-weight: bold; word-wrap: break-word;">Name:</div>\
                             <div class="col-xs-6" style="word-wrap: break-word;">${properties[\'name\']}</div></div></div>',
            )
        finally:
            _attribute.delete()

    @override_settings(REST_API_DEFAULT_PAGE_SIZE=100)
    def test_filter_dirty_state(self):
        """
        ensure that a dirty_state dataset will be returned
        """

        # ensure that there is atleast one resource with dirty_state
        dirty_dataset = Dataset.objects.first()
        dirty_dataset.dirty_state = True
        dirty_dataset.save()

        url = reverse("datasets-list")

        response = self.client.get(url, format="json")
        self.assertEqual(response.status_code, 200)
        dataset_list = response.data["datasets"]

        # dirty resource is now included in count; the listing excludes metadata-only datasets
        resource_count_clean = Dataset.objects.filter(metadata_only=False).count()
        self.assertEqual(len(dataset_list), resource_count_clean)
        # ensure that the updated dirty dataset is included in the response
        self.assertTrue(dirty_dataset.pk in [int(dataset["pk"]) for dataset in dataset_list])

    @override_settings(REST_API_DEFAULT_PAGE_SIZE=100)
    def test_filter_dirty_state_include_dirty(self):
        """
        ensure that all resources are returned when dirty_state is true
        """
        # ensure that there is atleast one resource with dirty_state
        dirty_dataset = Dataset.objects.first()
        dirty_dataset.dirty_state = True
        dirty_dataset.save()

        # the listing excludes metadata-only datasets
        # clean resources
        resource_count_clean = Dataset.objects.filter(dirty_state=False, metadata_only=False).count()
        # dirty resources
        resource_count_dirty = Dataset.objects.filter(dirty_state=True, metadata_only=False).count()

        resource_count_all = resource_count_clean + resource_count_dirty

        url = f'{reverse("datasets-list")}?include_dirty=true'

        response = self.client.get(url, format="json")
        self.assertEqual(response.status_code, 200)
        dataset_list = response.data["datasets"]

        # ensure that list count is equal to that of all data
        self.assertEqual(len(dataset_list), resource_count_all)

        # ensure that the updated dirty dataset is in the response
        self.assertTrue(dirty_dataset.pk in [int(dataset["pk"]) for dataset in dataset_list])

    def test_dataset_listing_advertised(self):
        app = Dataset.objects.first()
        app.advertised = False
        app.save()

        url = reverse("datasets-list")

        payload = self.client.get(url)

        prev_count = payload.json().get("total")
        # the user can see only the advertised resources
        self.assertEqual(Dataset.objects.filter(advertised=True, metadata_only=False).count(), prev_count)

        payload = self.client.get(f"{url}?advertised=True")
        # so if advertised is True, we dont see the advertised=False resource
        new_count = payload.json().get("total")
        # recheck the count
        self.assertEqual(new_count, prev_count)

        payload = self.client.get(f"{url}?advertised=False")
        # so if advertised is False, we see only the resource with advertised==False
        new_count = payload.json().get("total")
        # recheck the count
        self.assertEqual(new_count, 1)

        # if all is requested, we will see all the resources
        payload = self.client.get(f"{url}?advertised=all")
        new_count = payload.json().get("total")
        # recheck the count
        self.assertEqual(new_count, prev_count + 1)

        Dataset.objects.update(advertised=True)

    def test_get_dataset_related_maps_and_maplayers(self):
        dataset = Dataset.objects.first()
        assign_perm("base.view_resourcebase", get_anonymous_user(), dataset.get_self_resource())

        url = reverse("datasets-detail", kwargs={"pk": dataset.pk})
        response = self.client.get(f"{url}/maplayers", format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 0)

        response = self.client.get(f"{url}/maplayers", format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 0)

        response = self.client.get(f"{url}/maps", format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 0)
        map = Map.objects.first()
        map_layer = MapLayer.objects.create(
            map=map,
            extra_params={},
            name=dataset.alternate,
            store=None,
            current_style=None,
            ows_url=None,
            local=True,
            dataset=dataset,
        )
        response = self.client.get(f"{url}/maplayers", format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)
        self.assertEqual(response.json()[0]["pk"], map_layer.pk)

        response = self.client.get(f"{url}/maps", format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)
        self.assertEqual(response.json()[0]["pk"], map.pk)

    def test_dataset_subresources_respect_request_user_visibility(self):
        dataset = Dataset.objects.first()
        map_obj = Map.objects.first()

        assign_perm("base.view_resourcebase", get_anonymous_user(), dataset.get_self_resource())
        map_obj.set_permissions({"users": {}, "groups": {}})

        maplayer = MapLayer.objects.create(
            map=map_obj,
            dataset=dataset,
            name=dataset.alternate,
            store=dataset.store,
            local=True,
        )

        maps_url = f"{reverse('datasets-detail', kwargs={'pk': dataset.pk})}/maps/"
        maplayers_url = f"{reverse('datasets-detail', kwargs={'pk': dataset.pk})}/maplayers/"

        response = self.client.get(maps_url, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(map_obj.pk, [item["pk"] for item in response.json()])

        response = self.client.get(maplayers_url, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(maplayer.pk, [item["pk"] for item in response.json()])

        assign_perm("base.view_resourcebase", get_anonymous_user(), map_obj.get_self_resource())

        response = self.client.get(maps_url, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIn(map_obj.pk, [item["pk"] for item in response.json()])

        response = self.client.get(maplayers_url, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIn(maplayer.pk, [item["pk"] for item in response.json()])

    def test_raw_HTML_stripped_properties(self):
        """
        Ensure "raw_*" properties returns no HTML or carriage-return tag
        """
        dataset = Dataset.objects.first()
        dataset.abstract = (
            '<p><em>No abstract provided</em>.</p>\r\n<p><img src="data:image/jpeg;base64,/9j/4AAQSkZJR/>'
        )
        dataset.constraints_other = '<p><span style="text-decoration: underline;">None</span></p>'
        dataset.supplemental_information = "<p>No information provided &iacute;</p> <p>&pound;682m</p>"
        dataset.data_quality_statement = '<p><strong>OK</strong></p>\r\n<table style="border-collapse: collapse; width:\
            85.2071%;" border="1">\r\n<tbody>\r\n<tr>\r\n<td style="width: 49.6528%;">1</td>\r\n<td style="width:\
            50%;">2</td>\r\n</tr>\r\n<tr>\r\n<td style="width: 49.6528%;">a</td>\r\n<td style="width: 50%;">b</td>\
            \r\n</tr>\r\n</tbody>\r\n</table>'
        dataset.save()

        # Admin
        self.assertTrue(self.client.login(username="admin", password="admin"))

        url = reverse("datasets-detail", kwargs={"pk": dataset.pk})
        response = self.client.get(url, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(int(response.data["dataset"]["pk"]), int(dataset.pk))
        self.assertEqual(response.data["dataset"]["raw_abstract"], "No abstract provided.")
        self.assertEqual(response.data["dataset"]["raw_constraints_other"], "None")
        self.assertEqual(response.data["dataset"]["raw_supplemental_information"], "No information provided í £682m")
        self.assertEqual(response.data["dataset"]["raw_data_quality_statement"], "OK    1 2   a b")

    def test_patch_point_of_contact(self):
        layer = Dataset.objects.first()
        url = urljoin(f"{reverse('datasets-list')}/", f"{layer.id}")
        self.client.login(username="admin", password="admin")
        get_user_model().objects.get_or_create(username="ninja")
        get_user_model().objects.get_or_create(username="turtle")
        users = get_user_model().objects.exclude(pk=-1)
        user_ids = [user.pk for user in users]
        patch_data = {"poc": [{"pk": uid} for uid in user_ids]}
        response = self.client.patch(url, data=patch_data, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(user_id in [poc.get("pk") for poc in response.json().get("dataset").get("poc")] for user_id in user_ids)
        )
        # Resetting all point of contact
        response = self.client.patch(url, data={"poc": []}, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id not in [poc.get("pk") for poc in response.json().get("dataset").get("poc")]
                for user_id in user_ids
            )
        )

    def test_patch_metadata_author(self):
        layer = Dataset.objects.first()
        url = urljoin(f"{reverse('datasets-list')}/", f"{layer.id}")
        self.client.login(username="admin", password="admin")
        get_user_model().objects.get_or_create(username="ninja")
        get_user_model().objects.get_or_create(username="turtle")
        users = get_user_model().objects.exclude(pk=-1)
        user_ids = [user.pk for user in users]
        patch_data = {"metadata_author": [{"pk": uid} for uid in user_ids]}
        response = self.client.patch(url, data=patch_data, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id
                in [
                    metadata_author.get("pk")
                    for metadata_author in response.json().get("dataset").get("metadata_author")
                ]
                for user_id in user_ids
            )
        )
        # Resetting all metadata authors
        response = self.client.patch(url, data={"metadata_author": []}, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id
                not in [
                    metadata_author.get("pk")
                    for metadata_author in response.json().get("dataset").get("metadata_author")
                ]
                for user_id in user_ids
            )
        )

    def test_patch_processor(self):
        layer = Dataset.objects.first()
        url = urljoin(f"{reverse('datasets-list')}/", f"{layer.id}")
        self.client.login(username="admin", password="admin")
        get_user_model().objects.get_or_create(username="ninja")
        get_user_model().objects.get_or_create(username="turtle")
        users = get_user_model().objects.exclude(pk=-1)
        user_ids = [user.pk for user in users]
        patch_data = {"processor": [{"pk": uid} for uid in user_ids]}
        response = self.client.patch(url, data=patch_data, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id in [processor.get("pk") for processor in response.json().get("dataset").get("processor")]
                for user_id in user_ids
            )
        )
        # Resetting all processors
        response = self.client.patch(url, data={"processor": []}, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id not in [processor.get("pk") for processor in response.json().get("dataset").get("processor")]
                for user_id in user_ids
            )
        )

    def test_patch_publisher(self):
        layer = Dataset.objects.first()
        url = urljoin(f"{reverse('datasets-list')}/", f"{layer.id}")
        self.client.login(username="admin", password="admin")
        get_user_model().objects.get_or_create(username="ninja")
        get_user_model().objects.get_or_create(username="turtle")
        users = get_user_model().objects.exclude(pk=-1)
        user_ids = [user.pk for user in users]
        patch_data = {"publisher": [{"pk": uid} for uid in user_ids]}
        response = self.client.patch(url, data=patch_data, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id in [publisher.get("pk") for publisher in response.json().get("dataset").get("publisher")]
                for user_id in user_ids
            )
        )
        # Resetting all publishers
        response = self.client.patch(url, data={"publisher": []}, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id not in [publisher.get("pk") for publisher in response.json().get("dataset").get("publisher")]
                for user_id in user_ids
            )
        )

    def test_patch_custodian(self):
        layer = Dataset.objects.first()
        url = urljoin(f"{reverse('datasets-list')}/", f"{layer.id}")
        self.client.login(username="admin", password="admin")
        get_user_model().objects.get_or_create(username="ninja")
        get_user_model().objects.get_or_create(username="turtle")
        users = get_user_model().objects.exclude(pk=-1)
        user_ids = [user.pk for user in users]
        patch_data = {"custodian": [{"pk": uid} for uid in user_ids]}
        response = self.client.patch(url, data=patch_data, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id in [custodian.get("pk") for custodian in response.json().get("dataset").get("custodian")]
                for user_id in user_ids
            )
        )
        # Resetting all custodians
        response = self.client.patch(url, data={"custodian": []}, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id not in [custodian.get("pk") for custodian in response.json().get("dataset").get("custodian")]
                for user_id in user_ids
            )
        )

    def test_patch_distributor(self):
        layer = Dataset.objects.first()
        url = urljoin(f"{reverse('datasets-list')}/", f"{layer.id}")
        self.client.login(username="admin", password="admin")
        get_user_model().objects.get_or_create(username="ninja")
        get_user_model().objects.get_or_create(username="turtle")
        users = get_user_model().objects.exclude(pk=-1)
        user_ids = [user.pk for user in users]
        patch_data = {"distributor": [{"pk": uid} for uid in user_ids]}
        response = self.client.patch(url, data=patch_data, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id in [distributor.get("pk") for distributor in response.json().get("dataset").get("distributor")]
                for user_id in user_ids
            )
        )
        # Resetting all distributers
        response = self.client.patch(url, data={"distributor": []}, format="json")

        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id
                not in [distributor.get("pk") for distributor in response.json().get("dataset").get("distributor")]
                for user_id in user_ids
            )
        )

    def test_patch_resource_user(self):
        layer = Dataset.objects.first()
        url = urljoin(f"{reverse('datasets-list')}/", f"{layer.id}")
        self.client.login(username="admin", password="admin")
        get_user_model().objects.get_or_create(username="ninja")
        get_user_model().objects.get_or_create(username="turtle")
        users = get_user_model().objects.exclude(pk=-1)
        user_ids = [user.pk for user in users]
        patch_data = {"resource_user": [{"pk": uid} for uid in user_ids]}
        response = self.client.patch(url, data=patch_data, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id
                in [resource_user.get("pk") for resource_user in response.json().get("dataset").get("resource_user")]
                for user_id in user_ids
            )
        )
        # Resetting all resource users
        response = self.client.patch(url, data={"resource_user": []}, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id
                not in [
                    resource_user.get("pk") for resource_user in response.json().get("dataset").get("resource_user")
                ]
                for user_id in user_ids
            )
        )

    def test_patch_resource_provider(self):
        layer = Dataset.objects.first()
        url = urljoin(f"{reverse('datasets-list')}/", f"{layer.id}")
        self.client.login(username="admin", password="admin")
        get_user_model().objects.get_or_create(username="ninja")
        get_user_model().objects.get_or_create(username="turtle")
        users = get_user_model().objects.exclude(pk=-1)
        user_ids = [user.pk for user in users]
        patch_data = {"resource_provider": [{"pk": uid} for uid in user_ids]}
        response = self.client.patch(url, data=patch_data, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id
                in [
                    resource_provider.get("pk")
                    for resource_provider in response.json().get("dataset").get("resource_provider")
                ]
                for user_id in user_ids
            )
        )
        # Resetting all principal investigator
        response = self.client.patch(url, data={"resource_provider": []}, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id
                not in [
                    resource_provider.get("pk")
                    for resource_provider in response.json().get("dataset").get("resource_provider")
                ]
                for user_id in user_ids
            )
        )

    def test_patch_originator(self):
        layer = Dataset.objects.first()
        url = urljoin(f"{reverse('datasets-list')}/", f"{layer.id}")
        self.client.login(username="admin", password="admin")

        get_user_model().objects.get_or_create(username="ninja")
        get_user_model().objects.get_or_create(username="turtle")
        users = get_user_model().objects.exclude(pk=-1)
        user_ids = [user.pk for user in users]
        patch_data = {"originator": [{"pk": uid} for uid in user_ids]}
        response = self.client.patch(url, data=patch_data, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id in [originator.get("pk") for originator in response.json().get("dataset").get("originator")]
                for user_id in user_ids
            )
        )
        # Resetting all originators
        response = self.client.patch(url, data={"originator": []}, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id not in [originator.get("pk") for originator in response.json().get("dataset").get("originator")]
                for user_id in user_ids
            )
        )

    def test_patch_principal_investigator(self):
        layer = Dataset.objects.first()
        url = urljoin(f"{reverse('datasets-list')}/", f"{layer.id}")
        self.client.login(username="admin", password="admin")
        get_user_model().objects.get_or_create(username="ninja")
        get_user_model().objects.get_or_create(username="turtle")
        users = get_user_model().objects.exclude(pk=-1)
        user_ids = [user.pk for user in users]
        patch_data = {"principal_investigator": [{"pk": uid} for uid in user_ids]}
        response = self.client.patch(url, data=patch_data, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id
                in [
                    principal_investigator.get("pk")
                    for principal_investigator in response.json().get("dataset").get("principal_investigator")
                ]
                for user_id in user_ids
            )
        )
        # Resetting all principal investigator
        response = self.client.patch(url, data={"principal_investigator": []}, format="json")
        self.assertEqual(200, response.status_code)
        self.assertTrue(
            all(
                user_id
                not in [
                    principal_investigator.get("pk")
                    for principal_investigator in response.json().get("dataset").get("principal_investigator")
                ]
                for user_id in user_ids
            )
        )

    def test_metadata_update_for_not_supported_method(self):
        layer = Dataset.objects.first()
        url = reverse("datasets-replace-metadata", args=(layer.id,))
        self.client.login(username="admin", password="admin")

        response = self.client.post(url)
        self.assertEqual(405, response.status_code)

        response = self.client.get(url)
        self.assertEqual(405, response.status_code)

    def test_metadata_update_for_not_authorized_user(self):
        layer = Dataset.objects.first()
        url = reverse("datasets-replace-metadata", args=(layer.id,))

        response = self.client.put(url)
        self.assertEqual(401, response.status_code)

    def test_unsupported_file_throws_error(self):
        layer = Dataset.objects.first()
        url = reverse("datasets-replace-metadata", args=(layer.id,))
        self.client.login(username="admin", password="admin")

        data = '<?xml version="1.0" encoding="UTF-8"?><invalid></invalid>'
        f = BytesIO(bytes(data, encoding="utf-8"))
        f.name = "metadata.xml"
        put_data = {"metadata_file": f}
        response = self.client.put(url, data=put_data)
        self.assertEqual(500, response.status_code)

    def test_valid_metadata_file_with_different_uuid(self):
        layer = Dataset.objects.first()
        url = reverse("datasets-replace-metadata", args=(layer.id,))
        self.client.login(username="admin", password="admin")

        f = open(self.exml_path, "r")
        put_data = {"metadata_file": f}
        response = self.client.put(url, data=put_data)
        self.assertEqual(500, response.status_code)

    def test_permissions_for_not_permitted_user(self):
        get_user_model().objects.create_user(
            username="some_user",
            password="some_password",
            email="some_user@geonode.org",
        )
        layer = Dataset.objects.first()
        url = reverse("datasets-replace-metadata", args=(layer.id,))
        self.client.login(username="some_user", password="some_password")

        uuid = layer.uuid
        data = open(self.exml_path).read()
        data = data.replace("7cfbc42c-efa7-431c-8daa-1399dff4cd19", uuid)
        f = BytesIO(bytes(data, encoding="utf-8"))
        f.name = "metadata.xml"
        put_data = {"metadata_file": f}
        response = self.client.put(url, data=put_data)
        self.assertEqual(403, response.status_code)

    def test_permissions_for_permitted_user(self):
        another_non_admin_user = get_user_model().objects.create_user(
            username="some_other_user",
            password="some_other_password",
            email="some_other_user@geonode.org",
        )
        layer = Dataset.objects.first()
        assign_perm("base.change_resourcebase_metadata", another_non_admin_user, layer.get_self_resource())
        url = reverse("datasets-replace-metadata", args=(layer.id,))
        self.client.login(username="some_other_user", password="some_other_password")

        uuid = layer.uuid
        data = open(self.exml_path).read()
        data = data.replace("7cfbc42c-efa7-431c-8daa-1399dff4cd19", uuid)
        f = BytesIO(bytes(data, encoding="utf-8"))
        f.name = "metadata.xml"
        put_data = {"metadata_file": f}
        response = self.client.put(url, data=put_data)
        self.assertEqual(200, response.status_code)

    def test_timeseries_update_blocked_for_view_only_user(self):
        """A user with only view rights must not be able to edit the time configuration."""
        view_only_user = get_user_model().objects.create_user(
            username="timeseries_viewer",
            password="timeseries_viewer_password",
        )
        layer = Dataset.objects.first()
        assign_perm("view_resourcebase", view_only_user, layer.get_self_resource())
        url = reverse("datasets-timeseries", args=(layer.id,))
        self.client.login(username="timeseries_viewer", password="timeseries_viewer_password")

        response = self.client.put(url, data={"enabled": False}, format="json")
        self.assertEqual(403, response.status_code)

    def _create_time_dataset(self, name, with_date_attribute=True):
        """Create a vector dataset, optionally with a date attribute."""
        dataset = create_single_dataset(name)
        date_attribute = None
        if with_date_attribute:
            date_attribute = Attribute.objects.create(
                dataset=dataset, attribute="event_date", attribute_type="xsd:dateTime"
            )
        return dataset, date_attribute

    def test_timeseries_get_not_supported(self):
        dataset, _ = self._create_time_dataset("ts_get_not_supported", with_date_attribute=False)
        self.client.login(username="admin", password="admin")

        response = self.client.get(reverse("datasets-timeseries", args=(dataset.id,)))

        self.assertEqual(200, response.status_code)
        self.assertEqual({"supports_time": False}, response.json())

    def test_timeseries_get_remote_not_supported(self):
        dataset, _ = self._create_time_dataset("ts_get_remote")
        Dataset.objects.filter(pk=dataset.pk).update(sourcetype=SOURCE_TYPE_REMOTE)
        self.client.login(username="admin", password="admin")

        response = self.client.get(reverse("datasets-timeseries", args=(dataset.id,)))

        self.assertEqual(200, response.status_code)
        self.assertEqual({"supports_time": False}, response.json())

    @patch("geonode.layers.api.views.resource_manager_registry")
    def test_timeseries_put_remote_not_supported(self, mock_registry):
        dataset, date_attribute = self._create_time_dataset("ts_put_remote")
        Dataset.objects.filter(pk=dataset.pk).update(sourcetype=SOURCE_TYPE_REMOTE)
        manager = mock_registry.get_for_instance.return_value
        self.client.login(username="admin", password="admin")

        response = self.client.put(
            reverse("datasets-timeseries", args=(dataset.id,)),
            data={"enabled": True, "attribute": date_attribute.pk},
            format="json",
        )

        self.assertEqual(400, response.status_code)
        manager.exec.assert_not_called()

    @patch("geonode.layers.api.views.get_time_info")
    def test_timeseries_get_disabled(self, mock_get_time_info):
        dataset, _ = self._create_time_dataset("ts_get_disabled")
        mock_get_time_info.return_value = {"enabled": False}
        self.client.login(username="admin", password="admin")

        response = self.client.get(reverse("datasets-timeseries", args=(dataset.id,)))

        self.assertEqual(200, response.status_code)
        self.assertTrue(response.json()["supports_time"])
        self.assertFalse(response.json()["enabled"])

    @patch("geonode.layers.api.views.get_time_info")
    def test_timeseries_get_enabled(self, mock_get_time_info):
        dataset, date_attribute = self._create_time_dataset("ts_get_enabled")
        mock_get_time_info.return_value = {"enabled": True, "attribute": date_attribute.pk, "presentation": "LIST"}
        self.client.login(username="admin", password="admin")

        response = self.client.get(reverse("datasets-timeseries", args=(dataset.id,)))

        self.assertEqual(200, response.status_code)
        self.assertTrue(response.json()["supports_time"])
        self.assertTrue(response.json()["enabled"])
        self.assertEqual(date_attribute.pk, response.json()["attribute"])
        self.assertEqual("LIST", response.json()["presentation"])

    @patch("geonode.layers.api.views.get_time_info")
    def test_timeseries_get_layer_missing_in_geoserver(self, mock_get_time_info):
        dataset, _ = self._create_time_dataset("ts_get_missing")
        mock_get_time_info.return_value = None
        self.client.login(username="admin", password="admin")

        response = self.client.get(reverse("datasets-timeseries", args=(dataset.id,)))

        self.assertEqual(404, response.status_code)

    @patch("geonode.layers.api.views.resource_manager_registry")
    def test_timeseries_put_enable(self, mock_registry):
        dataset, date_attribute = self._create_time_dataset("ts_put_enable")
        manager = mock_registry.get_for_instance.return_value
        self.client.login(username="admin", password="admin")

        response = self.client.put(
            reverse("datasets-timeseries", args=(dataset.id,)),
            data={"enabled": True, "attribute": date_attribute.pk, "presentation": "LIST"},
            format="json",
        )

        self.assertEqual(200, response.status_code)
        time_info = manager.exec.call_args.kwargs["time_info"]
        self.assertTrue(time_info["enabled"])
        self.assertEqual("event_date", time_info["attribute"])
        manager.update.assert_called_once()

    @patch("geonode.layers.api.views.resource_manager_registry")
    def test_timeseries_put_disable(self, mock_registry):
        dataset, _ = self._create_time_dataset("ts_put_disable")
        manager = mock_registry.get_for_instance.return_value
        self.client.login(username="admin", password="admin")

        response = self.client.put(
            reverse("datasets-timeseries", args=(dataset.id,)), data={"enabled": False}, format="json"
        )

        self.assertEqual(200, response.status_code)
        self.assertFalse(manager.exec.call_args.kwargs["time_info"]["enabled"])
        manager.update.assert_called_once()

    @patch("geonode.layers.api.views.resource_manager_registry")
    def test_timeseries_put_enable_without_attribute(self, mock_registry):
        dataset, _ = self._create_time_dataset("ts_put_no_attribute")
        manager = mock_registry.get_for_instance.return_value
        self.client.login(username="admin", password="admin")

        response = self.client.put(
            reverse("datasets-timeseries", args=(dataset.id,)), data={"enabled": True}, format="json"
        )

        self.assertEqual(400, response.status_code)
        manager.exec.assert_not_called()

    @patch("geonode.layers.api.views.resource_manager_registry")
    def test_timeseries_put_geoserver_error(self, mock_registry):
        dataset, date_attribute = self._create_time_dataset("ts_put_error")
        manager = mock_registry.get_for_instance.return_value
        manager.exec.side_effect = Exception("GeoServer unavailable")
        self.client.login(username="admin", password="admin")

        response = self.client.put(
            reverse("datasets-timeseries", args=(dataset.id,)),
            data={"enabled": True, "attribute": date_attribute.pk},
            format="json",
        )

        self.assertEqual(500, response.status_code)
        manager.update.assert_not_called()

    @patch("geonode.layers.api.views.resource_manager_registry")
    def test_timeseries_put_without_enabled(self, mock_registry):
        dataset, date_attribute = self._create_time_dataset("ts_put_no_enabled")
        manager = mock_registry.get_for_instance.return_value
        self.client.login(username="admin", password="admin")

        response = self.client.put(
            reverse("datasets-timeseries", args=(dataset.id,)),
            data={"has_time": True, "attribute": date_attribute.pk},
            format="json",
        )

        self.assertEqual(400, response.status_code)
        manager.exec.assert_not_called()

    def test_timeseries_put_not_supported(self):
        dataset, _ = self._create_time_dataset("ts_put_not_supported", with_date_attribute=False)
        self.client.login(username="admin", password="admin")

        response = self.client.put(
            reverse("datasets-timeseries", args=(dataset.id,)), data={"enabled": False}, format="json"
        )

        self.assertEqual(400, response.status_code)

    def test_valid_metadata_file(self):
        layer = Dataset.objects.first()
        url = reverse("datasets-replace-metadata", args=(layer.id,))
        self.client.login(username="admin", password="admin")

        uuid = layer.uuid
        data = open(self.exml_path).read()
        data = data.replace("7cfbc42c-efa7-431c-8daa-1399dff4cd19", uuid)
        f = BytesIO(bytes(data, encoding="utf-8"))
        f.name = "metadata.xml"
        put_data = {"metadata_file": f}
        response = self.client.put(url, data=put_data)
        self.assertEqual(200, response.status_code)

    def test_download_api(self):
        dataset = create_single_dataset("test_dataset")
        url = reverse("datasets-detail", kwargs={"pk": dataset.pk})
        response = self.client.get(url)
        self.assertTrue(response.status_code == 200)
        data = response.json()["dataset"]
        self.assertEqual(data["download_urls"], [])

        link = Link(link_type="original", url="https://myoriginal.org", resource=dataset)
        link.save()

        response = self.client.get(url)
        data = response.json()["dataset"]
        download_url_data = data["download_urls"][0]
        self.assertEqual(download_url_data["default"], True)
        self.assertEqual(download_url_data["ajax_safe"], False)
        self.assertEqual(download_url_data["url"], "https://myoriginal.org")

    def test_datasets_api_include_i18n(self):
        """
        Ensure that the ?include_i18n parameter returns all localized fields in the API response.
        """

        _dataset = Dataset.objects.first()

        # Manually create the sparse fields required for the test
        SparseField.objects.create(resource=_dataset, name="title_multilang_en", value="English Title")
        SparseField.objects.create(resource=_dataset, name="title_multilang_it", value="Titolo Italiano")

        url = reverse("datasets-detail", kwargs={"pk": _dataset.pk})

        with override_settings(
            LANGUAGES=[("en", "English"), ("it", "Italiano")],
            MULTILANG_FIELDS=["title"],
        ):
            query_params = "include_i18n=true&lang=it"
            response = self.client.get(f"{url}?{query_params}", format="json")

            self.assertEqual(response.status_code, 200)
            data = response.data["dataset"]

            self.assertEqual(data["title"], "Titolo Italiano")

            self.assertIn("title_en", data)
            self.assertEqual(data["title_en"], "English Title")
            self.assertIn("title_it", data)
            self.assertEqual(data["title_it"], "Titolo Italiano")
