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
import copy
from types import SimpleNamespace

from django.utils.translation import gettext as _

from geonode.base.models import ResourceBase
from geonode.indexing.manager import index_manager
from geonode.metadata.handlers.abstract import MetadataHandler
from geonode.metadata.exceptions import UnsetFieldException
from geonode.metadata.tracking.operation import CONTEXT_PRE_INSTANCE
from geonode.base.i18n import i18nCache
from geonode.metadata.settings import MODEL_SCHEMA

logger = logging.getLogger(__name__)

CACHE_KEY_SCHEMA = "schema"

# Handlers are called in order: the lower the value, the earlier the handler runs
HANDLER_ORDER_INITIAL = 0
HANDLER_ORDER_DEFAULT = 100
HANDLER_ORDER_FINAL = 1000


class MetadataManager:
    """
    The metadata manager is the bridge between the API and the geonode model.
    The metadata manager will loop over all the registered metadata handlers,
    calling their update_schema(jsonschema) which will add the subschemas of the
    fields handled by each handler. At the end of the loop, the schema will be ready
    to be delivered to the caller.
    """

    def __init__(self):
        self.root_schema = MODEL_SCHEMA
        self.handlers = {}
        self.handler_orders = {}
        self.initialized = False

    def add_handler(self, handler_id, handler, order=HANDLER_ORDER_DEFAULT):
        """
        Register a handler. Handlers are expected to be added while the apps are being loaded.
        `order` puts the handler in its group, the registration sequence orders it within the group
        """
        self.handler_orders[handler_id] = order
        instance = handler()
        self.handlers[handler_id] = instance

        # sorted() is stable: same order means the registration sequence is preserved.
        # Handlers put in place without add_handler() have no order of their own: they sit in the middle
        self.handlers = {
            hid: self.handlers[hid]
            for hid in sorted(self.handlers, key=lambda hid: self.handler_orders.get(hid, HANDLER_ORDER_DEFAULT))
        }

        if self.initialized:
            # registered after the app setup: it missed post_init(), and the schemas built so far
            # know nothing about the fields it adds
            logger.info(f"Metadata handler '{handler_id}' registered after the setup")
            instance.post_init()
            i18nCache.clear()

    def post_init(self):
        """
        To be called once all the handlers have been added to the MetadataManager
        """
        for handler in self.handlers.values():
            handler.post_init()
        self.initialized = True

    def _init_schema_context(self, lang):
        return {"lang": lang} if lang else {}

    def build_schema(self, lang=None):
        logger.debug(f"build_schema {lang}")

        schema = copy.deepcopy(self.root_schema)
        schema["title"] = _(schema["title"])

        context = self._init_schema_context(lang)

        for key, handler in self.handlers.items():
            schema = handler.update_schema(schema, context, lang)

        # Set required fields.
        required = []
        for fieldname, field in schema["properties"].items():
            if field.get("geonode:required", False):
                required.append(fieldname)

        if required:
            schema["required"] = required
        return schema

    def get_schema(self, lang=None):
        lang = str(lang)
        thesaurus_date, schema = i18nCache.get_entry(lang, CACHE_KEY_SCHEMA)
        if schema is None:
            logger.info(f"Building schema for {lang}")
            schema = self.build_schema(lang)
            logger.debug("Schema built")
            i18nCache.set(lang, CACHE_KEY_SCHEMA, schema, thesaurus_date)
        return schema

    def build_schema_instance(self, resource, lang=None):
        schema = self.get_schema(lang)

        context = self._init_schema_context(lang)

        for handler in self.handlers.values():
            handler.load_serialization_context(resource, schema, context)

        instance = {}
        errors = {}
        for fieldname, subschema in schema["properties"].items():
            # logger.debug(f"build_schema_instance: getting handler for property {fieldname}")
            handler_id = subschema.get("geonode:handler", None)
            if not handler_id:
                logger.warning(f"Missing geonode:handler for schema property {fieldname}. Skipping")
                continue
            handler = self.handlers[handler_id]
            try:
                content = handler.get_jsonschema_instance(resource, fieldname, context, errors, lang)
                instance[fieldname] = content
            except UnsetFieldException:
                pass

        for handler in self.handlers.values():
            handler.post_serialization(resource, schema, instance, context)

        # TESTING ONLY
        if resource and "error" in resource.title.lower():
            for fieldname in schema["properties"]:
                MetadataHandler._set_error(
                    errors, [fieldname], f"TEST: test msg for field '{fieldname}' in GET request"
                )
            instance["extraErrors"] = errors

        return instance

    def update_schema_instance(self, resource, request_obj, lang=None, partial=None, context=None) -> dict:
        # Definition of the json instance
        json_instance = request_obj.data

        logger.debug(f"RECEIVED INSTANCE {json_instance}")
        resource = resource.get_real_instance()
        schema = self.get_schema()
        # whatever the caller already knows and the handlers may make use of
        context = self._init_schema_context(lang) | (context or {})

        # We pass the request.user to the context, since it is used by the GroupHandler
        context["user"] = request_obj.user

        for handler in self.handlers.values():
            handler.load_deserialization_context(resource, schema, context)

        errors = {}
        context["errors"] = errors

        for handler in self.handlers.values():
            handler.pre_deserialization(resource, schema, json_instance, partial, context)

        for fieldname, subschema in schema["properties"].items():
            if partial:
                if fieldname not in partial:
                    continue
                logger.debug(f"Storing partial field {fieldname}")
            handler = self.handlers[subschema["geonode:handler"]]
            try:
                handler.update_resource(resource, fieldname, json_instance, context, errors)
            except Exception as e:
                MetadataHandler._set_error(
                    errors,
                    [],
                    MetadataHandler.localize_message(
                        context,
                        "metadata_error_update",
                        {"fieldname": fieldname, "handler": handler.__class__.__name__, "exc": e},
                    ),
                )
        for handler in self.handlers.values():
            try:
                handler.pre_save(resource, json_instance, context, errors)
            except Exception as e:
                logger.error(f"Error in pre_save: handler {handler.__class__.__name__}", exc_info=e)
                MetadataHandler._set_error(
                    errors,
                    [],
                    MetadataHandler.localize_message(
                        context, "metadata_error_pre_save", {"handler": handler.__class__.__name__, "exc": e}
                    ),
                )
        try:
            if basefields := context.get("base", None):
                ResourceBase.objects.filter(id=resource.id).update(**basefields)
                resource.get_real_concrete_instance_class().objects.filter(id=resource.id).update(**basefields)
                resource.refresh_from_db()
        except Exception as e:
            logger.warning(f"Error while updating schema instance: {e}", exc_info=e)
            MetadataHandler._set_error(
                errors, [], MetadataHandler.localize_message(context, "metadata_error_save", {"exc": e})
            )

        for handler in self.handlers.values():
            try:
                handler.post_save(resource, json_instance, context, errors)
            except Exception as e:
                logger.error(f"Error in post_save: handler {handler.__class__.__name__}", exc_info=e)
                MetadataHandler._set_error(
                    errors,
                    [],
                    MetadataHandler.localize_message(
                        context, "metadata_error_post_save", {"handler": handler.__class__.__name__, "exc": e}
                    ),
                )

        try:
            index_manager.update_index(resource.id, json_instance)
        except Exception as e:
            logger.error("Error while indexing", exc_info=e)
            MetadataHandler._set_error(
                errors,
                [],
                MetadataHandler.localize_message(context, "metadata_error_indexing", {"exc": e}),
            )

        # TESTING ONLY
        if "_error_" in resource.title.lower():
            _create_test_errors(schema, errors, [], "TEST: field <{schema_type}>'{path}' PUT request")

        return errors

    def update_schema_instance_partial(self, resource, json_instance, user, lang=None) -> dict:
        if not json_instance:
            return {}
        # We can't loop on the payload's field, since post_ or pre_ methods may rely on the whole instance
        # Let's create a full instance by using the old one, merged with the payload
        old_instance = self.build_schema_instance(resource, lang)

        # The handlers edit the payload in place, so it has to be a copy of its own: the old
        # instance is handed over as the state preceding the change, and has to stay untouched
        payload = copy.deepcopy(old_instance)
        payload.update(json_instance)

        fake_req = SimpleNamespace(data=payload, user=user)
        return self.update_schema_instance(
            resource,
            fake_req,
            lang,
            partial=set(json_instance.keys()),
            context={CONTEXT_PRE_INSTANCE: old_instance},
        )

    def copy_schema_instance(self, source, clone, user) -> dict:
        """Give the clone the metadata of its source, as the handlers read and store it"""
        instance = self.build_schema_instance(source)
        failed = self._call_copy_hook("pre_copy", source, clone, instance, user)
        errors = self.update_schema_instance_partial(clone, instance, user)
        failed += self._call_copy_hook("post_copy", source, clone, user)
        for msg in failed:
            MetadataHandler._set_error(errors, [], msg)
        return errors

    def _call_copy_hook(self, hook, *args) -> list:
        failed = []
        for handler in self.handlers.values():
            try:
                getattr(handler, hook)(*args)
            except Exception as e:
                logger.error(f"Error in {hook}: handler {handler.__class__.__name__}", exc_info=e)
                failed.append(f"{hook}: {handler.__class__.__name__}: {e}")
        return failed


def _create_test_errors(schema, errors, path, msg_template, create_message=True):
    if create_message:
        stringpath = "/".join(path) if path else "ROOT"
        MetadataHandler._set_error(errors, path, msg_template.format(path=stringpath, schema_type=schema["type"]))

    if schema["type"] == "object":
        for field, subschema in schema["properties"].items():
            _create_test_errors(subschema, errors, path + [field], msg_template)
    elif schema["type"] == "array":
        _create_test_errors(schema["items"], errors, path, msg_template, create_message=False)


metadata_manager = MetadataManager()
