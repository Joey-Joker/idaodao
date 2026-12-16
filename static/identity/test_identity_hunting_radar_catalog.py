"""Original retained-source validation only; no native process or save access."""
import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import identity_hunting_radar_catalog as catalog


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = json.loads(catalog.CATALOG.read_text(encoding='utf8'))
        cls.sources = {p: (catalog.HERE / p).read_bytes() for p in catalog.SOURCES}

    def test_actual_radar_chain_all_sources(self):
        result = catalog.validate_catalog(self.original, self.sources)
        self.assertTrue(result['can_authorize_910033_behavior'])
        self.assertEqual(result['behavior']['cases'][0]['persist']['state'], 'Radar')
        self.assertFalse(result['behavior']['cases'][0]['persist']['radar_all'])
        self.assertEqual(result['buff']['param'], 5000)
        self.assertEqual(result['skill']['buff_lifetime_ms'], 600000)
        self.assertEqual(result['skill']['cooldown_ms'], 3600000)
        self.assertFalse(result['capability_index']['c63_override'])
        result['buff']['param'] = 1
        self.assertEqual(self.original['buff']['param'], 5000)

    def test_every_source_is_SHA_pinned_including_history(self):
        for path in catalog.SOURCES:
            with self.subTest(path=path):
                sources = dict(self.sources)
                sources[path] += b' '
                with self.assertRaisesRegex(ValueError, 'source SHA'):
                    catalog.validate_catalog(self.original, sources)

    def test_rejects_unproved_or_wrong_phase_or_all_state(self):
        for path, value in (
            (('native_radar_state_verified',), False),
            (('source', 'reader_schema'), 'original-hunter-radar-behavior-v1'),
            (('behavior', 'element_index'), 1113),
            (('behavior', 'cases', 0, 'persist', 'state'), 'Radar_All'),
            (('behavior', 'cases', 0, 'persist', 'radar_all'), True),
            (('behavior', 'cases', 0, 'persist', 'pointer_count'), 2),
            (('behavior', 'cases', 0, 'size_large'), False),
            (('behavior', 'cases', 0, 'sex'), 1),
        ):
            with self.subTest(path=path):
                mutated = copy.deepcopy(self.original)
                parent = mutated
                for key in path[:-1]:
                    parent = parent[key]
                parent[path[-1]] = value
                with self.assertRaises(ValueError):
                    catalog.validate_catalog(mutated, self.sources)

    def test_buff_skill_and_learned_talent_joins_cannot_be_relaxed(self):
        for section, key, value in (
            ('buff', 'param', 50000), ('buff', 'behavior_id', 1114),
            ('skill', 'buff_lifetime_ms', 600001), ('skill', 'cooldown_ms', 0),
            ('skill', 'cost_mp', False), ('capability_index', 'c63_override', True),
        ):
            with self.subTest(section=section, key=key):
                mutated = copy.deepcopy(self.original)
                mutated[section][key] = value
                with self.assertRaises(ValueError):
                    catalog.validate_catalog(mutated, self.sources)
        mutated = copy.deepcopy(self.original)
        mutated['capability_index']['42']['talent_id'] = 30
        with self.assertRaisesRegex(ValueError, 'capability join'):
            catalog.validate_catalog(mutated, self.sources)

    def test_default_sex_case_covers_each_native_role_size(self):
        for sex in (0, 1, 2, 3):
            for size in (0, 1, 2):
                self.assertTrue(catalog.case_applies(sex, size))
        for sex, size in ((True, 0), (0.0, 0), (-1, 0), (2**32, 0),
                          (0, True), (0, 3), (0, -1), (0, 1.0)):
            with self.assertRaises(ValueError):
                catalog.case_applies(sex, size)


if __name__ == '__main__':
    unittest.main()
