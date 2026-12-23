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

from geonode.tests.base import GeoNodeBaseTestSupport

from geonode.metadata.handlers.sparse import SparseHandler, SparseFieldRegistry
from geonode.metadata.manager import MetadataManager

from geonode.base.i18n import I18N_THESAURUS_IDENTIFIER, i18nCache, labelResolver
from geonode.base.models import (
    ThesaurusKeyword,
    ThesaurusKeywordLabel,
    Thesaurus,
)

logger = logging.getLogger(__name__)


class MetadataI18NTests(GeoNodeBaseTestSupport):

    def setUp(self):
        i18nCache.clear()

        # set a single handler to speed up things
        self.sparse_registry = SparseFieldRegistry()

        self.mm = MetadataManager()
        self.mm.handlers = {
            "sparse": SparseHandler(registry=self.sparse_registry),
        }

        self.tid = Thesaurus.objects.create(title="Spatial scope thesaurus", identifier=I18N_THESAURUS_IDENTIFIER).id

    def _add_label(self, about, lang, label):
        logger.debug(f"ADDING LABEL {lang}:{label}")
        tk, created = ThesaurusKeyword.objects.get_or_create(
            about=about, thesaurus_id=self.tid, defaults={"alt_label": f"alt_{about}"}
        )
        if lang and label:
            ThesaurusKeywordLabel.objects.create(keyword=tk, label=label, lang=lang)
        # this is needed to bypass invalidation optimization
        i18nCache.force_check()

    def tearDown(self):
        super().tearDown()

    def test_schema_i18n_title_not_defined(self):
        """
        Ensure the title is set according to the Thesaurus entries, when annotation is not in the schema
        """

        self.sparse_registry.register("field1", {"type": "number"})
        schema = self.mm.build_schema(lang="en")

        # print(f"TEST SCHEMA:  {schema}")
        # print(f"TEST I18NCACHE:  {metadata_manager._i18n_cache.get_entry('en', I18nCache.DATA_KEY_LABELS)}")

        # plain schema, no labels
        self.assertIn("field1", schema["properties"])
        self.assertNotIn("title", schema["properties"]["field1"])

        # label from property name
        self._add_label("field1", "en", "f1_en")
        schema = self.mm.build_schema(lang="en")
        self.assertIn("title", schema["properties"]["field1"])
        self.assertEqual("f1_en", schema["properties"]["field1"]["title"])

        # label from overridden label
        self._add_label("field1__ovr", "en", "f1_ovr_en")
        schema = self.mm.build_schema(lang="en")
        self.assertIn("title", schema["properties"]["field1"])
        self.assertEqual("f1_ovr_en", schema["properties"]["field1"]["title"])

        # ovr should not affect other languages
        schema_it = self.mm.build_schema(lang="it")
        self.assertIn("title", schema_it["properties"]["field1"])
        self.assertEqual("alt_field1", schema_it["properties"]["field1"]["title"])

    def test_schema_i18n_description_not_defined(self):
        """
        Ensure the description is set according to the Thesaurus entries, when annotation is not in the schema
        """

        self.sparse_registry.register("field1", {"type": "number"})
        schema = self.mm.build_schema(lang="en")

        # print(f"TEST SCHEMA:  {schema}")
        # print(f"TEST I18NCACHE:  {metadata_manager._i18n_cache.get_entry('en', I18nCache.DATA_KEY_LABELS)}")

        # plain schema, no labels
        self.assertIn("field1", schema["properties"])
        self.assertNotIn("description", schema["properties"]["field1"])

        # label from property name
        self._add_label("field1__descr", "en", "f1_en_descr")
        schema = self.mm.build_schema(lang="en")
        self.assertIn("description", schema["properties"]["field1"])
        self.assertEqual("f1_en_descr", schema["properties"]["field1"]["description"])

        # label from overridden label
        self._add_label("field1__descr__ovr", "en", "f1_ovr_en__descr")
        schema = self.mm.build_schema(lang="en")
        self.assertIn("description", schema["properties"]["field1"])
        self.assertEqual("f1_ovr_en__descr", schema["properties"]["field1"]["description"])

    def test_schema_i18n_title_defined(self):
        """
        Ensure the title is set according to the Thesaurus entries, when annotation is in the schema
        """

        self.sparse_registry.register("field1", {"type": "number", "title": "t1"})
        schema = self.mm.build_schema(lang="en")

        # declared label, no thesaurus entry
        self.assertIn("field1", schema["properties"])
        self.assertIn("title", schema["properties"]["field1"])
        self.assertEqual("t1", schema["properties"]["field1"]["title"])

        # label defined with key=propertyname should not be used
        self._add_label("field1", "en", "f1_en")
        schema = self.mm.build_schema(lang="en")
        self.assertEqual("t1", schema["properties"]["field1"]["title"])

        # label from explicit title annotation
        self._add_label("t1", "en", "t1_en")
        schema = self.mm.build_schema(lang="en")
        self.assertEqual("t1_en", schema["properties"]["field1"]["title"])

        # label from overridden label -- key is the property name
        self._add_label("field1__ovr", "en", "f1_ovr_en")
        schema = self.mm.build_schema(lang="en")
        self.assertEqual("f1_ovr_en", schema["properties"]["field1"]["title"])

    def test_stale_cache_invalidated_on_thesaurus_update(self):
        """
        Ensure that all language caches (en and it) are invalidated when the Thesaurus date
        changes, so that stale values are never served after a thesaurus update.
        """
        # Populate labels for two languages and warm up the cache
        self._add_label("key1", "en", "key1_en_v1")
        self._add_label("key1", "it", "key1_it_v1")

        labels_en = labelResolver.get_labels("en")
        labels_it = labelResolver.get_labels("it")

        self.assertEqual("key1_en_v1", labels_en.get("key1"))
        self.assertEqual("key1_it_v1", labels_it.get("key1"))

        # Update label values in the DB to simulate a thesaurus edit
        ThesaurusKeywordLabel.objects.filter(keyword__thesaurus_id=self.tid, keyword__about="key1", lang="en").update(
            label="key1_en_v2"
        )
        ThesaurusKeywordLabel.objects.filter(keyword__thesaurus_id=self.tid, keyword__about="key1", lang="it").update(
            label="key1_it_v2"
        )

        # Simulate a thesaurus date bump (what happens when the thesaurus is updated)
        Thesaurus.objects.filter(id=self.tid).update(date="2024-01-01")

        # Force cache freshness check to bypass CHECK_INTERVAL
        i18nCache.force_check()

        # Both language caches must be rebuilt with the new values
        labels_en = labelResolver.get_labels("en")
        labels_it = labelResolver.get_labels("it")

        self.assertEqual("key1_en_v2", labels_en.get("key1"))
        self.assertEqual("key1_it_v2", labels_it.get("key1"))


class I18nCacheLangValidationTests(GeoNodeBaseTestSupport):

    def setUp(self):
        i18nCache.clear()
        self.tid = Thesaurus.objects.create(
            title="Lang validation thesaurus",
            identifier=I18N_THESAURUS_IDENTIFIER,
        ).id

    def tearDown(self):
        super().tearDown()

    def _thesaurus_date(self):
        return Thesaurus.objects.filter(id=self.tid).values_list("date", flat=True).first()

    def test_set_valid_lang_accepted(self):
        date = self._thesaurus_date()
        result = i18nCache.set("en", "test_key", {"data": 1}, date)
        self.assertTrue(result)
        _, cached = i18nCache.get_entry("en", "test_key")
        self.assertEqual({"data": 1}, cached)

    def test_set_invalid_lang_rejected(self):
        date = self._thesaurus_date()
        result = i18nCache.set("xx-invalid", "test_key", {"data": 1}, date)
        self.assertFalse(result)
        _, cached = i18nCache.get_entry("xx-invalid", "test_key")
        self.assertIsNone(cached)

    def test_set_empty_string_lang_rejected(self):
        date = self._thesaurus_date()
        result = i18nCache.set("", "test_key", {"data": 1}, date)
        self.assertFalse(result)
        _, cached = i18nCache.get_entry("", "test_key")
        self.assertIsNone(cached)

    def test_set_none_string_rejected(self):
        # metadata_manager.get_schema() calls str(lang), so None becomes "None"
        date = self._thesaurus_date()
        result = i18nCache.set("None", "test_key", {"data": 1}, date)
        self.assertFalse(result)
        _, cached = i18nCache.get_entry("None", "test_key")
        self.assertIsNone(cached)

    def test_set_invalid_lang_does_not_pollute_cache(self):
        date = self._thesaurus_date()
        i18nCache.set("en", "test_key", {"en_data": True}, date)
        i18nCache.set("zz-bogus", "test_key", {"bogus_data": True}, date)
        _, cached_en = i18nCache.get_entry("en", "test_key")
        _, cached_bogus = i18nCache.get_entry("zz-bogus", "test_key")
        self.assertEqual({"en_data": True}, cached_en)
        self.assertIsNone(cached_bogus)
