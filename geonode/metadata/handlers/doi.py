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

from django.utils.translation import gettext as _

from geonode.metadata.handlers.abstract import CONTEXT_COPY_SOURCE, MetadataHandler

logger = logging.getLogger(__name__)


class DOIHandler(MetadataHandler):

    def update_schema(self, jsonschema, context, lang=None):
        doi_schema = {
            "type": ["string", "null"],
            "title": "DOI",
            "description": _("a DOI will be added by Admin before publication."),
            "maxLength": 255,
            "geonode:handler": "doi",
        }

        self._localize_subschema_labels(context, doi_schema, lang, "doi")
        # add DOI after edition
        self._add_subschema(jsonschema, "doi", doi_schema, after_what="edition")
        return jsonschema

    def get_jsonschema_instance(self, resource, field_name, context, errors, lang=None):
        return resource.doi

    def pre_deserialization(self, resource, jsonschema, instance, partial, context):
        if context.get(CONTEXT_COPY_SOURCE):
            # a DOI identifies one resource: its clone has none
            instance["doi"] = None

    def update_resource(self, resource, field_name, json_instance, context, errors, **kwargs):
        doi_value = json_instance.get(field_name, None)
        resource.doi = doi_value
        context.setdefault("base", {})[field_name] = doi_value
