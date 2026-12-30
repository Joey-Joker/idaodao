"""争竹、让竹 binding 与直接 material 共用原冷却投影。"""
import copy
import hashlib
import unittest

import fashion_multi_interact as multi
from cooldown_protocol import CooldownRow, decode_cooldown
from literal_skill_books import material as book_material
from native_equipment_effects import resources as equipment_resources
from native_skill_cooldowns import _bindings, binding, build_skill_cooldown
from static.mall.fashion_resources.parse_skill_logical_source import (
    Reader, SOURCE, SOURCE_SHA, schema,
)


SPELLS = (20182624, 20182646)
GROUPS = [dict(id=0, duration_ms=1000., factor=1.),
          dict(id=53, duration_ms=300000., factor=1.)]


class TeeterboardCooldownBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rooms = multi.teeterboard_source()

    def test_direct_material_groups_match_original_records(self):
        raw = SOURCE.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), SOURCE_SHA)
        fields = schema()
        for spell in SPELLS:
            with self.subTest(spell=spell):
                retained = self.rooms[spell]
                record = Reader(raw, retained['record']['offset']).record(fields)
                self.assertEqual(record['sha256'], retained['record']['sha256'])
                self.assertEqual(record['length'], retained['record']['length'])
                original = record['fields']
                self.assertEqual(original['m_nSkillID'], spell)
                groups = [dict(id=gid, duration_ms=duration, factor=factor)
                          for gid, duration, factor in zip(
                              original['m_nGCDGroupIDArray'], original['m_fGCDLengthArray'],
                              original['m_fGCDFactorArray'], strict=True)]
                self.assertEqual(groups, GROUPS)
                self.assertEqual(retained['cooldown'], dict(
                    id=spell, cd_id=spell, native_cd_ms=int(original['m_fCDLength']), groups=groups))

    def test_binding_matches_the_direct_consumer_projection(self):
        for spell in SPELLS:
            with self.subTest(spell=spell):
                expected = dict(id=spell, cd_id=spell, native_cd_ms=300000, groups=GROUPS)
                self.assertEqual(binding(spell), expected)
                self.assertEqual(binding(spell), self.rooms[spell]['cooldown'])

    def test_binding_mutation_does_not_change_cached_material(self):
        for spell in SPELLS:
            with self.subTest(spell=spell):
                cached = self.rooms[spell]['cooldown']
                before = copy.deepcopy(cached)
                detached = binding(spell)
                self.assertIsInstance(detached, dict)
                self.assertIsNot(detached, cached)
                self.assertIsNot(detached['groups'], cached['groups'])
                self.assertIsNot(detached['groups'][0], cached['groups'][0])
                detached['native_cd_ms'] = 7
                detached['groups'][0]['duration_ms'] = 9
                detached['groups'].append(dict(id=99, duration_ms=8, factor=1))
                self.assertEqual(cached, before)
                self.assertEqual(binding(spell), before)

    def test_existing_caches_retain_identity_and_parameters(self):
        caches = (_bindings, book_material, multi.teeterboard_source)
        objects = [cache() for cache in caches]
        before = [cache.cache_info() for cache in caches]
        for spell in SPELLS:
            self.assertIsInstance(binding(spell), dict)
        for cache, expected, info in zip(caches, objects, before, strict=True):
            self.assertIs(cache(), expected)
            self.assertEqual(cache.cache_parameters(), dict(maxsize=1, typed=False))
            self.assertEqual(cache.cache_info().misses, info.misses)
            self.assertEqual(cache.cache_info().currsize, info.currsize)
        for spell in SPELLS:
            self.assertNotIn(spell, _bindings())
            self.assertNotIn(str(spell), equipment_resources()['cooldowns'])
            self.assertNotIn(spell, book_material()['cooldowns'])

    def test_unrelated_lookup_precedence_and_unknown_ids(self):
        catalog = _bindings()
        equipment = equipment_resources()['cooldowns']
        books = book_material()['cooldowns']
        primary = next(iter(catalog))
        equipment_only = next(int(sid) for sid in equipment if int(sid) not in catalog)
        book_only = next(sid for sid in books if sid not in catalog and str(sid) not in equipment)
        for spell, expected in ((primary, catalog[primary]),
                                (equipment_only, equipment[str(equipment_only)]),
                                (book_only, books[book_only])):
            with self.subTest(spell=spell):
                self.assertEqual(binding(spell), expected)
                self.assertIsNot(binding(spell), expected)
        for spell in (20182623, 20182625, 20182645, 20182647, 2147483647):
            with self.subTest(unknown=spell):
                self.assertIsNone(binding(spell))
        for invalid in (True, 0, -1, 2 ** 31, '20182624', 20182624.):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                binding(invalid)

    def test_own_cd_packet_stays_type_one_and_300_seconds(self):
        for spell in SPELLS:
            with self.subTest(spell=spell):
                row = binding(spell)
                self.assertIsInstance(row, dict)
                self.assertEqual(decode_cooldown(build_skill_cooldown(row)),
                                 (None, [CooldownRow(1, spell, 300000, 300000)]))
                self.assertEqual(decode_cooldown(build_skill_cooldown(row, remaining_ms=0)),
                                 (None, [CooldownRow(1, spell, 0, 300000)]))


if __name__ == '__main__':
    unittest.main()
