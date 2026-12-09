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

import copy
import os
import json
from unittest.mock import patch, MagicMock, ANY
from uuid import uuid4

from django.urls import reverse
from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase, override_settings
from rest_framework import status
from django.utils.translation import gettext as _

from rest_framework.test import APITestCase

from geonode.metadata.handlers.multilang import MultiLangHandler
from geonode.metadata.settings import MODEL_SCHEMA
from geonode.metadata.manager import metadata_manager, CACHE_KEY_SCHEMA
from geonode.metadata.handlers.meta import CleanupHandler
from geonode.metadata.api.views import (
    ProfileAutocomplete,
    MetadataLinkedResourcesAutocomplete,
    MetadataRegionsAutocomplete,
    MetadataHKeywordAutocomplete,
    MetadataGroupAutocomplete,
)
from geonode.metadata.settings import (
    INITIAL_METADATA_HANDLERS,
    METADATA_HANDLERS,
    FINAL_METADATA_HANDLERS,
)
from geonode.base.models import ResourceBase
from geonode.settings import PROJECT_ROOT
from geonode.base.i18n import I18nCache, i18nCache
from geonode.base.models import (
    TopicCategory,
    License,
    Region,
    HierarchicalKeyword,
    ThesaurusKeyword,
    ThesaurusKeywordLabel,
    Thesaurus,
    SpatialRepresentationType,
)
from geonode.groups.models import GroupProfile, GroupMember
from geonode.metadata.models import SparseField


class MetadataApiTests(APITestCase):

    def setUp(self):
        i18nCache.clear()

        # set Json schemas
        self.model_schema = copy.deepcopy(MODEL_SCHEMA)
        self.lang = None

        self.test_user_1 = get_user_model().objects.create_user(
            "user_1", "user_1@fakemail.com", "user_1_password", is_active=True
        )
        self.test_user_2 = get_user_model().objects.create_user(
            "user_2", "user_2@fakemail.com", "user_2_password", is_active=True
        )
        self.resource = ResourceBase.objects.create(title="Test Resource", uuid=str(uuid4()), owner=self.test_user_1)
        self.other_resource = ResourceBase.objects.create(
            title="Test other Resource", uuid=str(uuid4()), owner=self.test_user_1
        )
        self.factory = RequestFactory()

        # Setup of the Manager
        with open(os.path.join(PROJECT_ROOT, "metadata/tests/data/fake_schema.json")) as f:
            self.fake_schema = json.load(f)

        self.handler1 = MagicMock()
        self.handler2 = MagicMock()
        self.handler3 = MagicMock()

        self.fake_handlers = {
            "fake_handler1": self.handler1,
            "fake_handler2": self.handler2,
            "fake_handler3": self.handler3,
        }

        # Setup the database
        TopicCategory.objects.create(identifier="cat1", gn_description="fake category 1")
        TopicCategory.objects.create(identifier="cat2", gn_description="fake category 2")
        self.license1 = License.objects.create(identifier="license1", name="fake license 1")
        self.license2 = License.objects.create(identifier="license2", name="fake license 2")
        SpatialRepresentationType.objects.create(identifier="spatial1", gn_description="fake spatial type 1")
        SpatialRepresentationType.objects.create(identifier="spatial2", gn_description="fake spatial type 2")
        Region.objects.create(code="fake_code_1", name="fake name 1")
        Region.objects.create(code="fake_code_2", name="fake name 2")
        HierarchicalKeyword.objects.create(name="fake_keyword_1", slug="fake keyword 1")
        HierarchicalKeyword.objects.create(name="fake_keyword_2", slug="fake keyword 2")

        # Create groups for the metadata group autocomplete
        self.group1 = GroupProfile.objects.create(title="Group A", slug="group_a")
        self.group2 = GroupProfile.objects.create(title="Group B", slug="group_b")

        # Create Thesaurus keywords for the Thesaurus autocomplete
        self.thesaurus = Thesaurus.objects.create(title="Spatial scope thesaurus", identifier="3-2-4-3-spatialscope")
        self.thesaurus_id = self.thesaurus.id
        # Create keywords for the thesaurus
        self.keyword1 = ThesaurusKeyword.objects.create(
            about="keyword1", alt_label="Alternative Label 1", thesaurus=self.thesaurus
        )
        self.keyword2 = ThesaurusKeyword.objects.create(
            about="keyword2", alt_label="Alternative Label 2", thesaurus=self.thesaurus
        )
        self.keyword3 = ThesaurusKeyword.objects.create(
            about="keyword3", alt_label="Alternative Label 3", thesaurus=self.thesaurus
        )

        ThesaurusKeywordLabel.objects.create(keyword=self.keyword1, label="Label 1", lang="en")
        ThesaurusKeywordLabel.objects.create(keyword=self.keyword2, label="Label 2", lang="en")
        ThesaurusKeywordLabel.objects.create(keyword=self.keyword3, label="Italiano etichetta", lang="it")

    def tearDown(self):
        super().tearDown()

    # tests for the encpoint metadata/schema
    def test_schema_valid_structure(self):
        """
        Ensure the returned basic structure of the schema
        """

        url = reverse("metadata-schema")

        # Make a GET request to the action
        response = self.client.get(url, format="json")

        # Assert that the response is in JSON format
        self.assertEqual(response["Content-Type"], "application/json")

        # Check that the response status code is 200
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Check the structure of the schema
        response_data = response.json()
        for field in self.model_schema.keys():
            self.assertIn(field, response_data)

    @patch("geonode.metadata.manager.metadata_manager.get_schema")
    def test_schema_not_found(self, mock_get_schema):
        """
        Test the behaviour of the schema endpoint
        if the schema is not found
        """
        mock_get_schema.return_value = None

        url = reverse("metadata-schema")
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, {"Message": "Schema not found"})

    @patch("geonode.metadata.manager.metadata_manager.get_schema")
    def test_schema_with_lang(self, mock_get_schema):
        """
        Test that the view recieves the lang parameter
        """
        mock_get_schema.return_value = {"fake_schema": "schema"}

        url = reverse("metadata-schema")
        response = self.client.get(url, {"lang": "it"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, {"fake_schema": "schema"})

        # Verify that get_schema was called with the correct lang
        mock_get_schema.assert_called_once_with("it")

    @patch("geonode.metadata.manager.metadata_manager.build_schema_instance")
    @patch("geonode.base.api.permissions.UserHasPerms.has_permission", return_value=True)
    def test_get_schema_instance_with_default_lang(self, mock_has_permission, mock_build_schema_instance):
        """
        Test schema_instance endpoint with the default lang parameter
        """

        mock_build_schema_instance.return_value = {"fake_schema_instance": "schema_instance"}

        url = reverse("metadata-schema_instance", kwargs={"pk": self.resource.pk})
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertJSONEqual(response.content, {"fake_schema_instance": "schema_instance"})

        # Ensure the mocked method was called
        mock_build_schema_instance.assert_called()

    @patch("geonode.metadata.manager.metadata_manager.build_schema_instance")
    @patch("geonode.base.api.permissions.UserHasPerms.has_permission", return_value=True)
    def test_get_schema_instance_with_lang(self, mock_has_permission, mock_build_schema_instance):
        """
        Test schema_instance endpoint with specific lang parameter
        """

        mock_build_schema_instance.return_value = {"fake_schema_instance": "schema_instance"}

        url = reverse("metadata-schema_instance", kwargs={"pk": self.resource.pk})
        response = self.client.get(url, {"lang": "it"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertJSONEqual(response.content, {"fake_schema_instance": "schema_instance"})

        # Ensure the mocked method was called with the correct arguments
        mock_build_schema_instance.assert_called_once_with(self.resource, "it")

    @patch("geonode.metadata.manager.metadata_manager.update_schema_instance")
    @patch("geonode.base.api.permissions.UserHasPerms.has_permission", return_value=True)
    def test_put_patch_schema_instance_with_no_errors(self, mock_has_permission, mock_update_schema_instance):
        """
        Test the success case of PATCH and PUT methods of the schema_instance
        """

        url = reverse("metadata-schema_instance", kwargs={"pk": self.resource.pk})
        fake_payload = {"field": "value"}
        lang = "en"

        # set the returned value of the mocked update_schema_instance with an empty dict
        errors = {}
        mock_update_schema_instance.return_value = errors

        response = self.client.put(url, data=fake_payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertJSONEqual(
            response.content, {"message": "The resource was updated successfully", "extraErrors": errors}
        )
        mock_update_schema_instance.assert_called_with(self.resource, ANY, lang)

    @patch("geonode.metadata.manager.metadata_manager.update_schema_instance")
    @patch("geonode.base.api.permissions.UserHasPerms.has_permission", return_value=True)
    def test_put_patch_schema_instance_with_errors(self, mock_has_permission, mock_update_schema_instance):
        """
        Test the PATCH and PUT methods of the schema_instance in case of errors
        """

        url = reverse("metadata-schema_instance", kwargs={"pk": self.resource.pk})
        fake_payload = {"field": "value"}
        lang = "en"

        # Set fake errors
        errors = {"fake_error_1": "Field 'title' is required", "fake_error_2": "Invalid value for 'type'"}
        mock_update_schema_instance.return_value = errors

        response = self.client.put(url, data=fake_payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_422_UNPROCESSABLE_ENTITY)
        self.assertJSONEqual(
            response.content,
            {"message": "Some errors were found while updating the resource", "extraErrors": errors},
        )
        mock_update_schema_instance.assert_called_with(self.resource, ANY, lang)

    @patch("geonode.base.api.permissions.UserHasPerms.has_permission", return_value=True)
    def test_put_patch_schema_instance_with_bad_payload(self, mock_has_permission):
        """
        Test the PUT method with an invalid json payload
        """

        url = reverse("metadata-schema_instance", kwargs={"pk": self.resource.pk})
        fake_payload = "I_AM_BAD"

        response = self.client.put(url, data=fake_payload, content_type="application/json")
        self.assertEqual(response.status_code, 400)

    @patch("geonode.base.api.permissions.UserHasPerms.has_permission", return_value=True)
    def test_resource_not_found(self, mock_has_permission):
        """
        Test case that the resource does not exist
        """
        # Define a fake primary key
        fake_pk = 1000

        # Construct the URL for the action
        url = reverse("metadata-schema_instance", kwargs={"pk": fake_pk})

        # Perform a GET request
        response = self.client.get(url)

        # Verify the response
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertJSONEqual(response.content, {"message": "The dataset was not found"})

    # Tests for categories autocomplete
    def test_categories_autocomplete_no_query(self):
        """
        Test the response when no query parameter is provided
        """

        self.url = reverse("metadata_autocomplete_categories")
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(len(results), 2)
        self.assertIn({"id": "cat1", "label": _("fake category 1")}, results)
        self.assertIn({"id": "cat2", "label": _("fake category 2")}, results)

    def test_categories_autocomplete_with_query(self):
        """
        Test the response when a query parameter is provided
        """

        self.url = reverse("metadata_autocomplete_categories")
        response = self.client.get(self.url, {"q": "fake cat"})

        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(len(results), 2)
        self.assertIn({"id": "cat1", "label": _("fake category 1")}, results)
        self.assertIn({"id": "cat2", "label": _("fake category 2")}, results)

    def test_categories_autocomplete_with_query_one_match(self):
        """
        Test partial matches for the query parameter
        """

        self.url = reverse("metadata_autocomplete_categories")
        response = self.client.get(self.url, {"q": "fake category 2"})

        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(len(results), 1)
        self.assertIn({"id": "cat2", "label": _("fake category 2")}, results)

    def test_categories_autocomplete_with_query_no_match(self):
        """
        Test when no results match the query parameter
        """

        self.url = reverse("metadata_autocomplete_categories")
        response = self.client.get(self.url, {"q": "A missing category"})

        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(len(results), 0)

    # Tests for spatial representation types autocomplete
    def test_spatial_representation_types_autocomplete_no_query(self):
        """
        Test the response when no query parameter is provided
        """

        self.url = reverse("metadata_autocomplete_spatial_representation_types")
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(len(results), 2)
        self.assertIn({"id": "spatial1", "label": _("fake spatial type 1")}, results)
        self.assertIn({"id": "spatial2", "label": _("fake spatial type 2")}, results)

    def test_spatial_representation_types_autocomplete_with_query_one_match(self):
        """
        Test partial matches for the query parameter
        """

        self.url = reverse("metadata_autocomplete_spatial_representation_types")
        response = self.client.get(self.url, {"q": "fake spatial type 2"})

        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(len(results), 1)
        self.assertIn({"id": "spatial2", "label": _("fake spatial type 2")}, results)

    def test_spatial_representation_types_autocomplete_with_query_no_match(self):
        """
        Test when no results match the query parameter
        """

        self.url = reverse("metadata_autocomplete_spatial_representation_types")
        response = self.client.get(self.url, {"q": "A missing spatial type"})

        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(len(results), 0)

    # Tests for License autocomplete
    def test_license_autocomplete_no_query(self):
        """
        Test the response when no query parameter is provided
        """

        self.url = reverse("metadata_autocomplete_licenses")
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(len(results), 2)
        self.assertIn({"id": self.license1.id, "label": _("fake license 1")}, results)
        self.assertIn({"id": self.license2.id, "label": _("fake license 2")}, results)

    def test_license_autocomplete_with_query(self):
        """
        Test the response when a query parameter is provided
        """

        self.url = reverse("metadata_autocomplete_licenses")
        response = self.client.get(self.url, {"q": "fake lic"})

        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(len(results), 2)
        self.assertIn({"id": self.license1.id, "label": _("fake license 1")}, results)
        self.assertIn({"id": self.license2.id, "label": _("fake license 2")}, results)

    def test_license_autocomplete_with_query_one_match(self):
        """
        Test partial matches for the query parameter
        """

        self.url = reverse("metadata_autocomplete_licenses")
        response = self.client.get(self.url, {"q": "fake license 2"})

        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(len(results), 1)
        self.assertIn({"id": self.license2.id, "label": _("fake license 2")}, results)

    def test_license_autocomplete_with_query_no_match(self):
        """
        Test when no results match the query parameter
        """

        self.url = reverse("metadata_autocomplete_licenses")
        response = self.client.get(self.url, {"q": "A missing category"})

        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(len(results), 0)

    # Tests for Profile autocomplete

    @patch("geonode.people.utils.get_available_users")
    def test_profile_autocomplete_no_query(self, mock_get_available_users):
        """
        Test that the queryset is restricted to available users
        """

        mocked_available_users = [self.test_user_1, self.test_user_2]

        mock_get_available_users.return_value = get_user_model().objects.filter(
            pk__in=[u.pk for u in mocked_available_users]
        )

        request = self.factory.get(reverse("metadata_autocomplete_users"))
        request.user = self.test_user_1

        view = ProfileAutocomplete.as_view()
        response = view(request)

        self.assertEqual(response.status_code, 200)
        results = json.loads(response.content)["results"]
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["label"], "user_1")
        self.assertEqual(results[1]["label"], "user_2")

    @patch("geonode.people.utils.get_available_users")
    def test_profile_autocomplete_with_query(self, mock_get_available_users):
        """
        Test that the queryset is restricted to one user
        """

        mocked_available_users = [self.test_user_1, self.test_user_2]

        mock_get_available_users.return_value = get_user_model().objects.filter(
            pk__in=[u.pk for u in mocked_available_users]
        )

        request = self.factory.get(reverse("metadata_autocomplete_users"), {"q": "user_2"})
        request.user = self.test_user_1

        view = ProfileAutocomplete.as_view()
        response = view(request)

        self.assertEqual(response.status_code, 200)
        results = json.loads(response.content)["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["label"], "user_2")

    @patch("geonode.people.utils.get_available_users")
    def test_profile_autocomplete_no_match(self, mock_get_available_users):
        """
        Test when there is no match of available users
        """

        mocked_available_users = [self.test_user_1, self.test_user_2]

        mock_get_available_users.return_value = get_user_model().objects.filter(
            pk__in=[u.pk for u in mocked_available_users]
        )

        request = self.factory.get(reverse("metadata_autocomplete_users"), {"q": "missing_user"})
        request.user = self.test_user_1

        view = ProfileAutocomplete.as_view()
        response = view(request)

        self.assertEqual(response.status_code, 200)
        results = json.loads(response.content)["results"]
        self.assertEqual(len(results), 0)

    # Tests for MetadataLinkedResourcesAutocomplete view
    @patch("geonode.base.views.get_visible_resources")
    def test_linked_resources_autocomplete_with_query(self, mock_get_visible_resources):

        request = self.factory.get("/metadata/autocomplete/resources", {"q": "Test other Resource"})
        request.user = self.test_user_1

        # Mock the return value of get_visible_resources
        mock_get_visible_resources.return_value = [self.other_resource]

        view = MetadataLinkedResourcesAutocomplete.as_view()
        response = view(request)

        # Ensure the queryset was filtered by the query parameter
        self.assertEqual(response.status_code, 200)
        results = json.loads(response.content)["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["label"], "Test other Resource [resourcebase]")

    @patch("geonode.base.views.get_visible_resources")
    def test_linked_resources_autocomplete_without_query(self, mock_get_visible_resources):

        request = self.factory.get("/metadata/autocomplete/resources")
        request.user = self.test_user_1

        # Mock the return value of get_visible_resources
        mock_get_visible_resources.return_value = [self.resource, self.other_resource]

        view = MetadataLinkedResourcesAutocomplete.as_view()
        response = view(request)

        # Ensure the queryset was filtered by the query parameter
        self.assertEqual(response.status_code, 200)
        results = json.loads(response.content)["results"]
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["label"], "Test Resource [resourcebase]")
        self.assertEqual(results[1]["label"], "Test other Resource [resourcebase]")

    @patch("geonode.base.views.get_visible_resources")
    def test_linked_resources_autocomplete_no_match(self, mock_get_visible_resources):

        request = self.factory.get("/metadata/autocomplete/resources")
        request.user = self.test_user_1

        # Mock the return value of get_visible_resources
        mock_get_visible_resources.return_value = []

        view = MetadataLinkedResourcesAutocomplete.as_view()
        response = view(request)

        # Ensure the queryset was filtered by the query parameter
        self.assertEqual(response.status_code, 200)
        results = json.loads(response.content)["results"]
        self.assertEqual(len(results), 0)

    # Tests for the Region autocomplete view

    def test_regions_autocomplete_without_query(self):
        """
        Test filtering the queryset with the 'q' parameter
        """
        # Simulate a request with a query parameter
        request = self.factory.get("/metadata/autocomplete/regions")

        view = MetadataRegionsAutocomplete.as_view()
        response = view(request)

        self.assertEqual(response.status_code, 200)
        results = json.loads(response.content)["results"]

        # Assert the results match the query
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["label"], "fake name 1")
        self.assertEqual(results[1]["label"], "fake name 2")

    def test_regions_autocomplete_with_general_query(self):
        """
        Test filtering the queryset with the 'q' parameter
        """
        # Simulate a request with a query parameter
        request = self.factory.get("/metadata/autocomplete/regions", {"q": "fake name"})

        view = MetadataRegionsAutocomplete.as_view()
        response = view(request)

        self.assertEqual(response.status_code, 200)
        results = json.loads(response.content)["results"]

        # Assert the results match the query
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["label"], "fake name 1")
        self.assertEqual(results[1]["label"], "fake name 2")

    def test_regions_autocomplete_one_match(self):
        """
        Test filtering the queryset with the 'q' parameter
        """
        # Simulate a request with a query parameter
        request = self.factory.get("/metadata/autocomplete/regions", {"q": "fake name 2"})

        view = MetadataRegionsAutocomplete.as_view()
        response = view(request)

        self.assertEqual(response.status_code, 200)
        results = json.loads(response.content)["results"]

        # Assert the results match the query
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["label"], "fake name 2")

    def test_regions_autocomplete_no_match(self):
        """
        Test filtering the queryset with the 'q' parameter
        """
        # Simulate a request with a query parameter
        request = self.factory.get("/metadata/autocomplete/regions", {"q": "missing region"})

        view = MetadataRegionsAutocomplete.as_view()
        response = view(request)

        self.assertEqual(response.status_code, 200)
        results = json.loads(response.content)["results"]

        # Assert the results match the query
        self.assertEqual(len(results), 0)

    # Tests for hkeyword_autocomplete view
    def test_hkeyword_autocomplete_without_query(self):

        request = self.factory.get("/metadata/autocomplete/hkeywords")

        view = MetadataHKeywordAutocomplete.as_view()
        response = view(request)

        self.assertEqual(response.status_code, 200)

        results = json.loads(response.content)["results"]

        # Assert all keywords are returned
        self.assertEqual(len(results), 2)
        self.assertIn("fake_keyword_1", results)
        self.assertIn("fake_keyword_2", results)

    def test_hkeyword_autocomplete_with_query(self):

        request = self.factory.get("/metadata/autocomplete/hkeywords", {"q": "fake keyword"})

        view = MetadataHKeywordAutocomplete.as_view()
        response = view(request)

        self.assertEqual(response.status_code, 200)

        results = json.loads(response.content)["results"]

        # Assert all keywords are returned
        self.assertEqual(len(results), 2)
        self.assertIn("fake_keyword_1", results)
        self.assertIn("fake_keyword_2", results)

    def test_hkeyword_autocomplete_one_match(self):

        request = self.factory.get("/metadata/autocomplete/hkeywords", {"q": "fake keyword 2"})

        view = MetadataHKeywordAutocomplete.as_view()
        response = view(request)

        self.assertEqual(response.status_code, 200)

        results = json.loads(response.content)["results"]

        # Assert all keywords are returned
        self.assertEqual(len(results), 1)
        self.assertIn("fake_keyword_2", results)

    def test_hkeyword_autocomplete_no_match(self):

        request = self.factory.get("/metadata/autocomplete/hkeywords", {"q": "missing keyword"})

        view = MetadataHKeywordAutocomplete.as_view()
        response = view(request)

        self.assertEqual(response.status_code, 200)

        results = json.loads(response.content)["results"]

        # Assert all keywords are returned
        self.assertEqual(len(results), 0)

    # Tests for the Metadata GroupProfile autocomplete
    def test_metadata_group_autocomplete_no_user(self):
        """
        Test group autocomplete when the user is None
        """
        request = self.factory.get("/metadata/autocomplete/groups")
        request.user = None
        view = MetadataGroupAutocomplete.as_view()
        response = view(request)

        self.assertEqual(response.status_code, 200)

        results = json.loads(response.content)["results"]

        self.assertEqual(len(results), 0)
        self.assertEqual(results, [])

    def test_metadata_group_autocomplete_superuser(self):
        """
        Test group autocomplete when the user is SuperUser
        """

        # Create a superuser
        superuser = get_user_model().objects.create_superuser(
            username="superuser", email="superuser@example.com", password="password"
        )

        request = self.factory.get("/metadata/autocomplete/groups")
        request.user = superuser
        view = MetadataGroupAutocomplete.as_view()
        response = view(request)

        self.assertEqual(response.status_code, 200)

        results = json.loads(response.content)["results"]

        # Assert the results match the query
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["label"], "Group A")
        self.assertEqual(results[1]["label"], "Group B")

    def test_metadata_group_autocomplete_staff_user(self):
        """
        Test group autocomplete when the user is staff user
        """

        # Create a staff user
        staff_user = get_user_model().objects.create_user(
            username="staff", email="staff@example.com", password="password", is_staff=True
        )

        request = self.factory.get("/metadata/autocomplete/groups")
        request.user = staff_user
        view = MetadataGroupAutocomplete.as_view()
        response = view(request)

        self.assertEqual(response.status_code, 200)

        results = json.loads(response.content)["results"]

        # Assert the results match the query
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["label"], "Group A")
        self.assertEqual(results[1]["label"], "Group B")

    def test_metadata_group_autocomplete_simple_user(self):
        """
        Test group autocomplete when the user is a simple user
        with an associated group (Group B)
        """

        # Associate Group B with test_user_1
        GroupMember.objects.create(user=self.test_user_1, group=self.group2)

        request = self.factory.get("/metadata/autocomplete/groups")
        request.user = self.test_user_1
        view = MetadataGroupAutocomplete.as_view()
        response = view(request)

        self.assertEqual(response.status_code, 200)

        results = json.loads(response.content)["results"]

        # Assert the results match the query
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["label"], "Group B")

    def test_metadata_group_autocomplete_superuser_with_query(self):
        """
        Test group autocomplete when the user is SuperUser
        and creates a specific query
        """
        superuser = get_user_model().objects.create_superuser(
            username="superuser", email="superuser@example.com", password="password"
        )

        request = self.factory.get("/metadata/autocomplete/groups", {"q": "Group A"})
        request.user = superuser
        view = MetadataGroupAutocomplete.as_view()
        response = view(request)

        self.assertEqual(response.status_code, 200)

        results = json.loads(response.content)["results"]

        # Assert the results match the query
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["label"], "Group A")

    # Tests for Thesaurus autocomplete

    def test_tkeywords_autocomplete_no_query(self):

        url = reverse("metadata_autocomplete_tkeywords", kwargs={"thesaurusid": self.thesaurus_id})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

        results = response.json()["results"]
        self.assertEqual(len(results), 3)

        self.assertIn({"id": "keyword1", "label": "Label 1"}, results)
        self.assertIn({"id": "keyword2", "label": "Label 2"}, results)

        # Check that untranslated keywords are prefixed with "!"
        self.assertIn({"id": "keyword3", "label": "! Alternative Label 3"}, results)

    def test_tkeywords_autocomplete_with_query(self):
        """
        Test of the tkeywords autocomplete view using a specific query.
        Keep in mind that the non-translated keywords will be included
        in the result
        """

        url = reverse("metadata_autocomplete_tkeywords", kwargs={"thesaurusid": self.thesaurus_id})
        response = self.client.get(url, {"q": "Label 1"})
        self.assertEqual(response.status_code, 200)

        results = response.json()["results"]

        # Ensure that the Label 2 is not included in the result
        self.assertEqual(len(results), 2)
        self.assertIn({"id": "keyword1", "label": "Label 1"}, results)
        self.assertIn({"id": "keyword3", "label": "! Alternative Label 3"}, results)

    # Manager tests

    def test_registry_and_add_handler(self):

        # no equality check: an external module may have registered its own handlers on top
        for declared in (INITIAL_METADATA_HANDLERS, METADATA_HANDLERS, FINAL_METADATA_HANDLERS):
            for handler_id in declared:
                self.assertIn(handler_id, metadata_manager.handlers)

    @patch(
        "geonode.metadata.manager.metadata_manager.root_schema",
        new_callable=lambda: {
            "title": "Test Schema",
            "properties": {
                "field1": {"type": "string"},
                "field2": {"type": "integer", "geonode:required": True},
            },
        },
    )
    @patch("geonode.metadata.manager.metadata_manager._init_schema_context")
    def test_build_schema(self, mock_init_schema_context, mock_root_schema):

        mock_init_schema_context.return_value = {}

        with patch.dict(metadata_manager.handlers, self.fake_handlers, clear=True):

            self.handler1.update_schema.side_effect = lambda schema, context, lang: schema
            self.handler2.update_schema.side_effect = lambda schema, context, lang: schema
            self.handler3.update_schema.side_effect = lambda schema, context, lang: schema

            # Call build_schema
            schema = metadata_manager.build_schema(lang="en")

            self.assertEqual(schema["title"], "Test Schema")
            self.assertIn("field1", schema["properties"])
            self.assertIn("field2", schema["properties"])
            self.assertIn("required", schema)
            self.assertIn("field2", schema["required"])
            self.handler1.update_schema.assert_called()
            self.handler2.update_schema.assert_called()
            self.handler3.update_schema.assert_called()

    @patch("geonode.metadata.manager.metadata_manager.build_schema")
    @patch.object(I18nCache, "set")
    @patch.object(I18nCache, "get_entry")
    def test_get_schema(self, mock_get_entry, mock_set, mock_build_schema):

        lang = "en"
        expected_schema = self.fake_schema
        thesaurus_date = "some_date_value"

        # Schema is already cached
        mock_get_entry.return_value = (thesaurus_date, expected_schema)
        result = metadata_manager.get_schema(lang)

        mock_get_entry.assert_called_once_with(str(lang), CACHE_KEY_SCHEMA)
        mock_build_schema.assert_not_called()
        mock_set.assert_not_called()
        self.assertEqual(result, expected_schema)

        # Reset mock calls
        mock_get_entry.reset_mock()
        mock_build_schema.reset_mock()
        mock_set.reset_mock()

        # Case when the schema is not in cache
        mock_get_entry.return_value = (thesaurus_date, None)
        mock_build_schema.return_value = expected_schema

        result = metadata_manager.get_schema(lang)

        mock_get_entry.assert_called_once_with(str(lang), CACHE_KEY_SCHEMA)
        mock_build_schema.assert_called_once_with(lang)
        mock_set.assert_called_once_with(str(lang), CACHE_KEY_SCHEMA, expected_schema, thesaurus_date)
        self.assertEqual(result, expected_schema)

    @patch("geonode.metadata.manager.metadata_manager.get_schema")
    @patch("geonode.metadata.manager.metadata_manager._init_schema_context")
    def test_build_schema_instance_no_errors(self, mock_init_schema_context, mock_get_schema):

        self.lang = "en"
        mock_get_schema.return_value = self.fake_schema

        # Create and return a fake context from the mocked method
        fake_context = {"some": "context"}
        mock_init_schema_context.return_value = fake_context

        with patch.dict(metadata_manager.handlers, self.fake_handlers, clear=True):

            self.handler1.get_jsonschema_instance.return_value = {"data from fake handler 1"}
            self.handler2.get_jsonschema_instance.return_value = {"data from fake handler 2"}
            self.handler3.get_jsonschema_instance.return_value = {"data from fake handler 3"}

            # Call the method
            instance = metadata_manager.build_schema_instance(self.resource, self.lang)

            # Assert that the handlers were called and instance was built correctly
            self.handler1.get_jsonschema_instance.assert_called_once_with(
                self.resource, "field1", fake_context, {}, self.lang
            )
            self.handler2.get_jsonschema_instance.assert_called_once_with(
                self.resource, "field2", fake_context, {}, self.lang
            )
            self.handler3.get_jsonschema_instance.assert_called_once_with(
                self.resource, "field3", fake_context, {}, self.lang
            )

            self.assertEqual(instance["field1"], {"data from fake handler 1"})
            self.assertEqual(instance["field2"], {"data from fake handler 2"})
            self.assertEqual(instance["field3"], {"data from fake handler 3"})
            self.assertNotIn("extraErrors", instance)

    @patch("geonode.metadata.manager.metadata_manager.get_schema")
    def test_update_schema_instance_no_errors(self, mock_get_schema):

        # Fake request with data and user
        mock_request = MagicMock()
        mock_request.data = {"field1": "new_value1", "new_field2": "new_value2"}
        mock_request.user = self.test_user_1

        expected_context = {"user": self.test_user_1, "errors": {}}

        mock_get_schema.return_value = self.fake_schema

        with patch.dict(metadata_manager.handlers, self.fake_handlers, clear=True):

            # Simulate successful handler behavior
            self.handler1.update_resource.return_value = None
            self.handler2.update_resource.return_value = None
            self.handler3.update_resource.return_value = None

            # Call the update_schema_instance method
            errors = metadata_manager.update_schema_instance(self.resource, mock_request)

            # Assert that handlers were called to update the resource with the correct data
            self.handler1.update_resource.assert_called_once_with(
                self.resource, "field1", mock_request.data, expected_context, {}
            )
            self.handler2.update_resource.assert_called_once_with(
                self.resource, "field2", mock_request.data, expected_context, {}
            )
            self.handler3.update_resource.assert_called_once_with(
                self.resource, "field3", mock_request.data, expected_context, {}
            )

            # Assert no errors were raised
            self.assertEqual(errors, {})

    @patch("geonode.metadata.manager.metadata_manager.get_schema")
    @patch("geonode.metadata.manager.MetadataHandler.localize_message")
    def test_update_schema_instance_with_handler_error(self, mock_localize_message, mock_get_schema):

        # Fake request with data and user
        mock_request = MagicMock()
        mock_request.data = {"field1": "new_value1", "new_field2": "new_value2"}
        mock_request.user = self.test_user_1

        mock_get_schema.return_value = self.fake_schema

        # Mock localize_message to return a custom error message
        mock_localize_message.side_effect = lambda context, msg_id, data: f"Error in handler: {data['exc']}"

        with patch.dict(metadata_manager.handlers, self.fake_handlers, clear=True):

            # Simulate an error in update_resource for handler2
            self.handler1.update_resource.side_effect = None
            self.handler2.update_resource.side_effect = Exception("Error in handler2")
            self.handler3.update_resource.side_effect = None

            # Call the method under test
            errors = metadata_manager.update_schema_instance(self.resource, mock_request)

            # Ensure errors contain the expected error message for field2
            self.assertIn("__errors", errors)
            # Check if the specific error related to "field2" is in the error message
            self.assertIn("Error in handler: Error in handler2", errors["__errors"][0])

            # Assert that update_resource was called for each handler
            self.handler1.update_resource.assert_called()
            self.handler2.update_resource.assert_called()
            self.handler3.update_resource.assert_called()


class SparseFieldApiTests(APITestCase):
    """Tests for the sparse field GET/PUT endpoints"""

    def setUp(self):
        i18nCache.clear()

        self.owner = get_user_model().objects.create_user(
            "sparse_owner", "sparse_owner@fakemail.com", "sparse_owner_password", is_active=True
        )
        self.other_user = get_user_model().objects.create_user(
            "sparse_other", "sparse_other@fakemail.com", "sparse_other_password", is_active=True
        )
        self.resource = ResourceBase.objects.create(title="Sparse Test Resource", uuid=str(uuid4()), owner=self.owner)

    def tearDown(self):
        SparseField.objects.filter(resource=self.resource).delete()
        self.resource.delete()
        self.owner.delete()
        self.other_user.delete()

    def _url(self, pk, sparsekey):
        return reverse("metadata-sparse_field", kwargs={"pk": pk, "sparsekey": sparsekey})

    # --- GET tests ---

    @patch("geonode.security.registry.PermissionsHandlerRegistry.user_has_perm", return_value=True)
    def test_get_existing_sparse_field(self, mock_perm):
        SparseField.objects.create(resource=self.resource, name="my_key", value="my_value")
        url = self._url(self.resource.pk, "my_key")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()["value"], "my_value")

    @patch("geonode.security.registry.PermissionsHandlerRegistry.user_has_perm", return_value=True)
    def test_get_missing_sparse_field_returns_404(self, mock_perm):
        url = self._url(self.resource.pk, "nonexistent_key")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    @patch("geonode.security.registry.PermissionsHandlerRegistry.user_has_perm", return_value=False)
    def test_get_no_read_permission_returns_404(self, mock_perm):
        SparseField.objects.create(resource=self.resource, name="my_key", value="my_value")
        url = self._url(self.resource.pk, "my_key")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_get_nonexistent_resource_returns_404(self):
        url = self._url(99999, "some_key")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    # --- PUT tests ---

    @patch("geonode.security.registry.PermissionsHandlerRegistry.user_has_perm", return_value=True)
    @patch("geonode.metadata.manager.metadata_manager.get_schema")
    def test_put_creates_new_sparse_field(self, mock_get_schema, mock_perm):
        mock_get_schema.return_value = {"properties": {"title": {}, "abstract": {}}}
        url = self._url(self.resource.pk, "custom_key")
        response = self.client.put(url, data={"value": "custom_value"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        field = SparseField.objects.get(resource=self.resource, name="custom_key")
        self.assertEqual(field.value, "custom_value")

    @patch("geonode.security.registry.PermissionsHandlerRegistry.user_has_perm", return_value=True)
    @patch("geonode.metadata.manager.metadata_manager.get_schema")
    def test_put_updates_existing_sparse_field(self, mock_get_schema, mock_perm):
        mock_get_schema.return_value = {"properties": {"title": {}}}
        SparseField.objects.create(resource=self.resource, name="existing_key", value="old_value")
        url = self._url(self.resource.pk, "existing_key")
        response = self.client.put(url, data={"value": "new_value"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        field = SparseField.objects.get(resource=self.resource, name="existing_key")
        self.assertEqual(field.value, "new_value")

    @patch("geonode.security.registry.PermissionsHandlerRegistry.user_has_perm", return_value=False)
    def test_put_no_read_permission_returns_404(self, mock_perm):
        url = self._url(self.resource.pk, "custom_key")
        response = self.client.put(url, data={"value": "val"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_put_nonexistent_resource_returns_404(self):
        url = self._url(99999, "some_key")
        response = self.client.put(url, data={"value": "val"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    @patch("geonode.metadata.manager.metadata_manager.get_schema")
    def test_put_schema_conflict_returns_409(self, mock_get_schema):
        mock_get_schema.return_value = {"properties": {"title": {}, "abstract": {}}}
        with patch("geonode.security.registry.PermissionsHandlerRegistry.user_has_perm", return_value=True):
            url = self._url(self.resource.pk, "title")
            response = self.client.put(url, data={"value": "some_title"}, format="json")
            self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_put_no_write_permission_returns_403(self):
        def has_view_only_perm(user, resource, perm):
            return perm == "view_resourcebase"

        with patch(
            "geonode.security.registry.PermissionsHandlerRegistry.user_has_perm", side_effect=has_view_only_perm
        ):
            with patch(
                "geonode.metadata.manager.metadata_manager.get_schema",
                return_value={"properties": {"title": {}}},
            ):
                url = self._url(self.resource.pk, "custom_key")
                response = self.client.put(url, data={"value": "val"}, format="json")
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    @patch("geonode.security.registry.PermissionsHandlerRegistry.user_has_perm", return_value=True)
    def test_put_sparse_key_too_long_returns_400(self, mock_perm):
        long_key = "k" * 65
        url = self._url(self.resource.pk, long_key)
        response = self.client.put(url, data={"value": "val"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch("geonode.security.registry.PermissionsHandlerRegistry.user_has_perm", return_value=True)
    def test_put_value_too_long_returns_400(self, mock_perm):
        long_value = "v" * 1025
        url = self._url(self.resource.pk, "custom_key")
        response = self.client.put(url, data={"value": long_value}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # --- DELETE tests ---

    @patch("geonode.security.registry.PermissionsHandlerRegistry.user_has_perm", return_value=True)
    def test_delete_existing_sparse_field(self, mock_perm):
        SparseField.objects.create(resource=self.resource, name="del_key", value="del_value")
        url = self._url(self.resource.pk, "del_key")
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(SparseField.objects.filter(resource=self.resource, name="del_key").exists())

    @patch("geonode.security.registry.PermissionsHandlerRegistry.user_has_perm", return_value=True)
    def test_delete_missing_sparse_field_returns_404(self, mock_perm):
        url = self._url(self.resource.pk, "nonexistent_key")
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    @patch("geonode.security.registry.PermissionsHandlerRegistry.user_has_perm", return_value=False)
    def test_delete_no_read_permission_returns_404(self, mock_perm):
        SparseField.objects.create(resource=self.resource, name="del_key", value="del_value")
        url = self._url(self.resource.pk, "del_key")
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_nonexistent_resource_returns_404(self):
        url = self._url(99999, "some_key")
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_no_write_permission_returns_403(self):
        def has_view_only_perm(user, resource, perm):
            return perm == "view_resourcebase"

        SparseField.objects.create(resource=self.resource, name="del_key", value="del_value")
        with patch(
            "geonode.security.registry.PermissionsHandlerRegistry.user_has_perm", side_effect=has_view_only_perm
        ):
            url = self._url(self.resource.pk, "del_key")
            response = self.client.delete(url)
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    @patch("geonode.metadata.manager.metadata_manager.get_schema")
    def test_delete_schema_conflict_returns_409(self, mock_get_schema):
        mock_get_schema.return_value = {"properties": {"title": {}, "abstract": {}}}
        with patch("geonode.security.registry.PermissionsHandlerRegistry.user_has_perm", return_value=True):
            url = self._url(self.resource.pk, "title")
            response = self.client.delete(url)
            self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)


class CleanupHandlerTests(TestCase):
    def setUp(self):
        self.handler = CleanupHandler()
        self.owner = get_user_model().objects.create_user(
            "cleanup_owner", "cleanup_owner@fakemail.com", "cleanup_owner_password", is_active=True
        )
        self.resource = ResourceBase.objects.create(title="Cleanup Test Resource", uuid=str(uuid4()), owner=self.owner)

    @override_settings(LANGUAGE_CODE="en")
    def test_pre_deserialization_sanitizes_nested_values_and_logs_warnings(self):
        instance = {
            "title": "<i>xss</i><img src=/ onerror=\"alert('XSS');\" />",
            "details": {
                "summary": "plain text",
                "body": "<script>alert(1)</script>safe",
            },
            "items": ["ok", "<b>bad</b>"],
            "count": 3,
        }

        with self.assertLogs("geonode.metadata.handlers.meta", level="WARNING") as cm:
            context = {"errors": {}}
            self.handler.pre_deserialization(self.resource, {}, instance, partial=set(), context=context)

        self.assertEqual(instance["title"], "xss")
        self.assertEqual(instance["details"]["body"], "safe")
        self.assertEqual(instance["items"][1], "bad")
        self.assertEqual(instance["count"], 3)

        logs = "\n".join(cm.output)
        self.assertIn("Sanitized potentially unsafe metadata field 'title'", logs)
        self.assertIn("Sanitized potentially unsafe metadata field 'details.body'", logs)
        self.assertIn("Sanitized potentially unsafe metadata field 'items.[1]'", logs)

        self.assertIn("title", context["errors"])
        self.assertIn("__errors", context["errors"]["title"])
        self.assertIn("metadata_error_sanitized", context["errors"]["title"]["__errors"])

    @override_settings(LANGUAGE_CODE="en", MULTILANG_FIELDS=["title"])
    def test_pre_deserialization_copies_sanitized_default_lang_value(self):
        instance = {
            "title_multilang_en": '<span>Hello</span><img src=x onerror="alert(1)" />',
        }
        context = {"errors": {}}

        ml_handler = MultiLangHandler()
        with self.assertLogs("geonode.metadata.handlers.meta", level="WARNING") as cm:
            self.handler.pre_deserialization(self.resource, {}, instance, partial=set(), context=context)
            ml_handler.pre_deserialization(self.resource, {}, instance, partial=set(), context=context)

        self.assertEqual(instance["title_multilang_en"], "Hello")
        self.assertEqual(instance["title"], "Hello")
        self.assertIn("Sanitized potentially unsafe metadata field 'title_multilang_en'", "\n".join(cm.output))


class CopySchemaInstanceTests(TestCase):
    def setUp(self):
        i18nCache.clear()
        self.owner = get_user_model().objects.create_user("copy_owner", "copy_owner@fakemail.com", "copy_owner_pwd")
        self.user = get_user_model().objects.create_user("copy_user", "copy_user@fakemail.com", "copy_user_pwd")
        self.source = ResourceBase.objects.create(
            title="Source", abstract="An abstract", uuid=str(uuid4()), owner=self.owner
        )
        self.clone = ResourceBase.objects.create(title="Clone", uuid=str(uuid4()), owner=self.user)

    def test_the_clone_keeps_its_uuid_and_its_owner(self):
        uuid = self.clone.uuid
        errors = metadata_manager.copy_schema_instance(self.source, self.clone, self.user)
        self.assertEqual({}, errors)
        self.clone.refresh_from_db()
        self.assertEqual("An abstract", self.clone.abstract)
        self.assertEqual(uuid, self.clone.uuid)
        self.assertEqual(self.user, self.clone.owner)

    def test_a_failing_copy_hook_is_reported_and_does_not_stop_the_others(self):
        first, *_, last = metadata_manager.handlers.values()
        with (
            patch.object(first, "pre_copy", side_effect=Exception("can not prepare")),
            patch.object(first, "post_copy", side_effect=Exception("can not copy")),
            patch.object(last, "pre_copy") as last_pre_copy,
            patch.object(last, "post_copy") as last_post_copy,
        ):
            errors = metadata_manager.copy_schema_instance(self.source, self.clone, self.user)
        self.assertEqual(2, len(errors["__errors"]))
        self.assertIn("can not prepare", errors["__errors"][0])
        self.assertIn("can not copy", errors["__errors"][1])
        last_pre_copy.assert_called_once_with(self.source, self.clone, ANY, self.user)
        last_post_copy.assert_called_once_with(self.source, self.clone, self.user)
