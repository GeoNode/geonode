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
import logging

from dal import autocomplete
from rest_framework.permissions import IsAuthenticatedOrReadOnly
from rest_framework.viewsets import ViewSet
from rest_framework.decorators import action
from rest_framework.response import Response

from django.contrib.auth import get_user_model
from django.core.handlers.wsgi import WSGIRequest
from django.http import JsonResponse
from django.utils.translation.trans_real import get_language_from_request
from django.utils.translation import get_language, gettext as _
from django.db.models import Q

from geonode.base.api.permissions import UserHasPerms
from geonode.base.models import (
    ResourceBase,
    ThesaurusKeyword,
    ThesaurusKeywordLabel,
    TopicCategory,
    License,
    SpatialRepresentationType,
)
from geonode.base.utils import remove_country_from_languagecode
from geonode.base.views import LinkedResourcesAutocomplete, RegionAutocomplete, HierarchicalKeywordAutocomplete
from geonode.catalogue.models import update_csw_metadata
from geonode.groups.models import GroupProfile
from geonode.metadata.handlers.abstract import MetadataHandler
from geonode.base.i18n import get_localized_label
from geonode.metadata.manager import metadata_manager
from geonode.metadata.models import SparseField
from geonode.metadata.tracking.operation import metadata_tracker
from geonode.metadata.multilang import utils as multi
from geonode.people.utils import get_available_users
from geonode.security.registry import permissions_registry

logger = logging.getLogger(__name__)


class MetadataViewSet(ViewSet):
    permission_classes = [IsAuthenticatedOrReadOnly, UserHasPerms]

    """
    Simple viewset that return the metadata JSON schema
    """

    queryset = ResourceBase.objects.all()

    def list(self, request, *args, **kwargs):
        base = request.build_absolute_uri("").rstrip("/")
        return Response(
            {
                "schema": f"{base}/schema/",
                "instance": f"{base}/instance/<pk>/",
            }
        )

    # Get the JSON schema
    # A pk argument is set for futured multiple schemas
    @action(detail=False, methods=["get"], url_path=r"schema(?:/(?P<pk>\d+))?", url_name="schema")
    def schema(self, request, pk=None):
        lang = multi.get_language(request)
        schema = metadata_manager.get_schema(lang)

        if schema:
            return Response(schema)

        else:
            response = {"Message": "Schema not found"}
            return Response(response)

    # Handle the JSON schema instance
    @action(
        detail=False,
        methods=["get", "put", "patch"],
        url_path=r"instance/(?P<pk>\d+)",
        url_name="schema_instance",
        permission_classes=[
            UserHasPerms(
                perms_dict={
                    "default": {
                        "GET": ["base.view_resourcebase"],
                        "PUT": ["change_resourcebase_metadata"],
                        "PATCH": ["change_resourcebase_metadata"],
                    }
                }
            )
        ],
    )
    def schema_instance(self, request, pk=None):
        try:
            resource = ResourceBase.objects.get(pk=pk)
            lang = request.query_params.get("lang", get_language_from_request(request)[:2])

            if request.method == "GET":
                schema_instance = metadata_manager.build_schema_instance(resource, lang)
                return JsonResponse(
                    schema_instance, content_type="application/schema-instance+json", json_dumps_params={"indent": 3}
                )

            elif request.method in ("PUT", "PATCH"):
                logger.debug(f"handling request {request.method}")
                # try:
                #     logger.debug(f"handling content {json.dumps(request.data, indent=3)}")
                # except Exception as e:
                #     logger.warning(f"Can't parse JSON {request.data}: {e}")
                errors = {}
                # One request is one change, performed by whoever sent it. The block encloses the
                # try, so that what did get through is recorded even when some of it did not
                with metadata_tracker(request.user):
                    try:
                        errors = (
                            metadata_manager.update_schema_instance(resource, request, lang)
                            if request.method == "PUT"
                            else metadata_manager.update_schema_instance_partial(
                                resource, request.data, request.user, lang
                            )
                        )
                        resource.refresh_from_db()
                        resource.save()  # this is a ResourceBase and won't trigger the catalogue post_save
                        update_csw_metadata(resource)

                    except Exception as e:
                        logger.warning(f"Error while updating schema instance: {e}")
                        MetadataHandler._set_error(
                            errors, [], MetadataHandler.localize_message({}, "metadata_error_save", {"exc": e})
                        )

                msg_t = (
                    ("m_metadata_update_error", "Some errors were found while updating the resource")
                    if errors
                    else ("m_metadata_update_ok", "The resource was updated successfully")
                )
                msg = get_localized_label(lang, msg_t[0]) or msg_t[1]

                response = {
                    "message": msg,
                    "extraErrors": errors,
                }

                return Response(response, status=422 if errors else 200)

        except ResourceBase.DoesNotExist:
            result = {"message": "The dataset was not found"}
            return Response(result, status=404)

    @action(
        detail=False,
        methods=["get", "put", "delete"],
        url_path=r"sparse/(?P<pk>\d+)/(?P<sparsekey>[A-Za-z0-9_\-]+)",
        url_name="sparse_field",
        permission_classes=[],
    )
    def sparse_field(self, request, pk=None, sparsekey=None):
        # Validate sparsekey length against SparseField.name max_length=64
        if len(sparsekey) > 64:
            return JsonResponse({"message": "The sparse key must not exceed 64 characters."}, status=400)

        try:
            resource = ResourceBase.objects.get(pk=pk)
        except ResourceBase.DoesNotExist:
            return JsonResponse({"message": "The resource was not found"}, status=404)

        # Check read permission; return 404 to avoid revealing whether the resource exists
        if not permissions_registry.user_has_perm(request.user, resource, "view_resourcebase"):
            return JsonResponse({"message": "The resource was not found"}, status=404)

        if request.method == "GET":
            try:
                field = SparseField.objects.get(resource=resource, name=sparsekey)
                return JsonResponse({"value": field.value})
            except SparseField.DoesNotExist:
                return JsonResponse({"message": f"Sparse field '{sparsekey}' not found"}, status=404)

        elif request.method == "PUT":
            # Check write permission
            if not permissions_registry.user_has_perm(request.user, resource, "change_resourcebase_metadata"):
                return JsonResponse({"message": "You don't have permission to edit this resource"}, status=403)

            # Check if the key conflicts with a declared schema field
            schema = metadata_manager.get_schema()
            if sparsekey in schema.get("properties", {}):
                return JsonResponse(
                    {"message": f"Key '{sparsekey}' conflicts with a declared metadata field"}, status=409
                )

            # Upsert the sparse field
            value = request.data.get("value", None)
            # Validate value type and length to match SparseField.value (CharField(max_length=1024))
            if value is not None and not isinstance(value, str):
                return JsonResponse(
                    {"message": "The 'value' field must be a string or null."},
                    status=400,
                )
            if isinstance(value, str) and len(value) > 1024:
                return JsonResponse(
                    {"message": "The 'value' field must not exceed 1024 characters."},
                    status=400,
                )
            SparseField.objects.update_or_create(
                resource=resource,
                name=sparsekey,
                defaults={"value": value},
            )
            return JsonResponse({"message": f"Sparse field '{sparsekey}' updated successfully"})

        elif request.method == "DELETE":
            # Check write permission
            if not permissions_registry.user_has_perm(request.user, resource, "change_resourcebase_metadata"):
                return JsonResponse({"message": "You don't have permission to edit this resource"}, status=403)

            # Check if the key conflicts with a declared schema field
            schema = metadata_manager.get_schema()
            if sparsekey in schema.get("properties", {}):
                return JsonResponse(
                    {"message": f"Key '{sparsekey}' conflicts with a declared metadata field"}, status=409
                )

            deleted, _ = SparseField.objects.filter(resource=resource, name=sparsekey).delete()
            if not deleted:
                return JsonResponse({"message": f"Sparse field '{sparsekey}' not found"}, status=404)
            return JsonResponse({"message": f"Sparse field '{sparsekey}' deleted successfully"})


def tkeywords_autocomplete(request: WSGIRequest, thesaurusid):

    lang = remove_country_from_languagecode(get_language())

    try:
        all_keywords_qs = ThesaurusKeyword.objects.filter(thesaurus_id=thesaurusid)
    except ValueError:
        all_keywords_qs = ThesaurusKeyword.objects.filter(thesaurus__identifier=thesaurusid)

    # try find results found for given language e.g. (en-us) if no results found remove country code from language to (en) and try again
    localized_k_ids_qs = ThesaurusKeywordLabel.objects.filter(lang=lang, keyword_id__in=all_keywords_qs).values(
        "keyword_id"
    )

    # consider all the keywords that do not have a translation in the requested language
    keywords_not_translated_qs = (
        all_keywords_qs.exclude(id__in=localized_k_ids_qs).order_by("id").distinct("id").values("id")
    )

    qs = ThesaurusKeywordLabel.objects.filter(lang=lang, keyword_id__in=all_keywords_qs).order_by("label")
    # if q := request.query_params.get("q", None):
    if q := request.GET.get("q", None):
        qs = qs.filter(label__icontains=q)

    ret = []
    for tkl in qs.all():
        ret.append(
            {
                "id": tkl.keyword.about,
                "label": tkl.label,
            }
        )
    for tk in all_keywords_qs.filter(id__in=keywords_not_translated_qs).order_by("alt_label").all():
        ret.append(
            {
                "id": tk.about,
                "label": f"! {tk.alt_label}",
            }
        )

    return JsonResponse({"results": ret})


def categories_autocomplete(request: WSGIRequest):
    qs = TopicCategory.objects.order_by("gn_description")

    if q := request.GET.get("q", None):
        qs = qs.filter(gn_description__icontains=q)

    ret = []
    for record in qs.all():
        ret.append(
            {
                "id": record.identifier,
                "label": _(record.gn_description),
            }
        )

    return JsonResponse({"results": ret})


def spatial_representation_types_autocomplete(request: WSGIRequest):
    qs = SpatialRepresentationType.objects.order_by("identifier")

    if q := request.GET.get("q", None):
        qs = qs.filter(gn_description__icontains=q)

    ret = []
    for record in qs.all():
        ret.append(
            {
                "id": record.identifier,
                "label": _(record.gn_description),
            }
        )

    return JsonResponse({"results": ret})


def licenses_autocomplete(request: WSGIRequest):
    qs = License.objects.order_by("name")

    if q := request.GET.get("q", None):
        qs = qs.filter(name__icontains=q)

    ret = []
    for record in qs.all():
        ret.append(
            {
                "id": record.id,
                "label": _(record.name),
            }
        )

    return JsonResponse({"results": ret})


class ProfileAutocomplete(autocomplete.Select2QuerySetView):
    def get_queryset(self):
        if self.request and self.request.user:
            qs = get_available_users(self.request.user)
        else:
            qs = get_user_model().objects.none()

        if self.q:
            qs = qs.filter(
                Q(username__icontains=self.q)
                | Q(email__icontains=self.q)
                | Q(first_name__icontains=self.q)
                | Q(last_name__icontains=self.q)
            )

        return qs

    def get_results(self, context):
        def get_label(user):
            names = [n for n in (user.first_name, user.last_name) if n]
            postfix = f" ({' '.join(names)})" if names else ""
            return f"{user.username}{postfix}"

        """Return data for the 'results' key of the response."""
        return [{"id": self.get_result_value(result), "label": get_label(result)} for result in context["object_list"]]


class MetadataLinkedResourcesAutocomplete(LinkedResourcesAutocomplete):
    def get_results(self, context):
        return [
            {"id": self.get_result_value(result), "label": self.get_result_label(result)}
            for result in context["object_list"]
        ]


class MetadataRegionsAutocomplete(RegionAutocomplete):
    def get_results(self, context):
        return [
            {"id": self.get_result_value(result), "label": self.get_result_label(result)}
            for result in context["object_list"]
        ]


class MetadataHKeywordAutocomplete(HierarchicalKeywordAutocomplete):
    def get_results(self, context):
        return [self.get_result_label(result) for result in context["object_list"]]


class MetadataGroupAutocomplete(autocomplete.Select2QuerySetView):
    def get_queryset(self):
        user = self.request.user if self.request else None

        if not user:
            qs = GroupProfile.objects.none()
        elif user.is_superuser or user.is_staff:
            qs = GroupProfile.objects.all()
        else:
            qs = GroupProfile.objects.filter(groupmember__user=user)

        qs = qs.order_by("title")
        if self.q:
            qs = qs.filter(title__icontains=self.q)

        return qs

    def get_results(self, context):
        return [{"id": self.get_result_value(result), "label": result.title} for result in context["object_list"]]
