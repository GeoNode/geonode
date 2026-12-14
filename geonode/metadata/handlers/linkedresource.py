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
from rest_framework.reverse import reverse

from django.utils.translation import gettext as _

from geonode.base.models import ResourceBase, LinkedResource
from geonode.metadata.handlers.abstract import CONTEXT_COPY_SOURCE, MetadataHandler

logger = logging.getLogger(__name__)


class LinkedResourceHandler(MetadataHandler):

    def update_schema(self, jsonschema, context, lang=None):
        linked = {
            "type": "array",
            "title": _("Related resources"),
            "description": _("Resources related to this one"),
            "items": {
                "type": "object",
                "properties": {
                    "id": {
                        "type": "string",
                    },
                    "label": {"type": "string", "title": _("title")},
                },
            },
            "geonode:handler": "linkedresource",
            "ui:options": {"geonode-ui:autocomplete": reverse("metadata_autocomplete_resources")},
        }

        jsonschema["properties"]["linkedresources"] = linked
        return jsonschema

    @staticmethod
    def _links(resource):
        return LinkedResource.get_linked_resources(source=resource, relation_type=LinkedResource.METADATA_SCHEMA)

    def get_jsonschema_instance(self, resource, field_name, context, errors, lang=None):
        return [{"id": str(lr.target.id), "label": lr.target.title} for lr in self._links(resource)]

    def update_resource(self, resource, field_name, json_instance, context, errors, **kwargs):
        data = json_instance[field_name]
        new_ids = {item["id"] for item in data}

        # add requested links
        for res_id in new_ids:
            target = ResourceBase.objects.get(pk=res_id)
            LinkedResource.objects.get_or_create(
                source=resource, target=target, relation_type=LinkedResource.METADATA_SCHEMA
            )

        # delete remaining links
        self._links(resource).exclude(target_id__in=new_ids).delete()

    def post_save(self, resource, json_instance, context, errors, **kwargs):
        if source := context.get(CONTEXT_COPY_SOURCE):
            # the links set from other resources are not in the instance of the clone
            links = LinkedResource.get_linked_resources(target=source, relation_type=LinkedResource.METADATA_SCHEMA)
            LinkedResource.copy_incoming_links(links, resource, context["user"])
