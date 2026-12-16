from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cultivation_state as schema
from achievement_catalog import catalog
from achievement_progress import Conditions
from achievement_protocol import COMPLETE_REQ
from achievement_state import initial as achievement_initial
from jingmai_catalog import initial, node_tables
from native_achievements import handle_completion
from native_purchase_store import PurchaseStore, State, VERSION


ACTOR = 73
ROLE = dict(career=5, level=150)


class JingmaiLegacyAchievementTests(unittest.TestCase):
    @staticmethod
    def _gem_slot(channel):
        return next(
            position
            for (row_channel, position), row in node_tables()[1].items()
            if row_channel == channel and row['m_eTopologyType'] == 'AcupointTopology_Gem'
        )

    @classmethod
    def _legacy_jingmai(cls, *, page=0):
        channel3_position = cls._gem_slot(3)
        channel10_position = cls._gem_slot(10)
        first_attachments = [[0, 0] for _ in range(10)]
        first_attachments[0] = [3, channel3_position]
        second_attachments = [[0, 0] for _ in range(10)]
        second_attachments[1] = [10, channel10_position]
        bag_only_attachments = [[0, 0] for _ in range(10)]
        return dict(
            page=page,
            pages=['经脉一', '经脉二'],
            gems=[
                dict(position=0, group=10101, level=1, exp=600, trade_forbid=0,
                     attachments=first_attachments),
                dict(position=4, group=36101, level=1, exp=0, trade_forbid=0,
                     attachments=second_attachments),
                dict(position=8, group=10101, level=1, exp=600, trade_forbid=0,
                     attachments=bag_only_attachments),
            ],
        )

    @staticmethod
    def _progress(jingmai):
        progress = schema.default_progress()
        progress['jingmai'] = jingmai
        return progress

    @staticmethod
    def _state(jingmai):
        state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        state.cultivation['jingmai'] = jingmai
        return state

    @staticmethod
    def _requirement():
        return catalog()['requirements']['6812']

    def test_migrate_progress_restores_missing_selections_before_type335_conditions(self):
        progress = self._progress(self._legacy_jingmai(page=0))
        migrated = schema.migrate_progress(progress, VERSION)
        conditions = Conditions(self._state(migrated['jingmai']), ROLE)

        self.assertEqual(conditions.value(self._requirement()), 1)
        self.assertTrue(conditions.eligible(catalog()['definitions']['701'], 0))

    def test_current_page_other_page_and_bag_only_scope(self):
        migrated = schema.migrate_progress(self._progress(self._legacy_jingmai(page=0)), VERSION)
        jingmai = migrated['jingmai']
        channel3_position = self._gem_slot(3)
        channel10_position = self._gem_slot(10)

        self.assertEqual(
            jingmai['selections'],
            [
                [dict(channel=3, position=channel3_position, group=10101)],
                [dict(channel=10, position=channel10_position, group=36101)],
            ],
        )
        self.assertEqual(Conditions(self._state(jingmai), ROLE).value(self._requirement()), 1)

        jingmai['page'] = 1
        self.assertEqual(Conditions(self._state(jingmai), ROLE).value(self._requirement()), 0)

        bag_only = self._legacy_jingmai(page=0)
        bag_only['gems'] = [bag_only['gems'][-1]]
        migrated_bag_only = schema.migrate_progress(self._progress(bag_only), VERSION)
        self.assertEqual(Conditions(self._state(migrated_bag_only['jingmai']), ROLE).value(self._requirement()), 0)

    def test_existing_selections_are_preserved_without_rebuilding(self):
        jingmai = self._legacy_jingmai(page=0)
        expected = [
            [dict(channel=3, position=self._gem_slot(3), group=10101)],
            [dict(channel=10, position=self._gem_slot(10), group=36101)],
        ]
        jingmai['selections'] = deepcopy(expected)
        progress = self._progress(jingmai)
        before = deepcopy(progress)

        migrated = schema.migrate_progress(progress, VERSION)

        self.assertEqual(migrated, before)
        self.assertEqual(migrated['jingmai']['selections'], expected)

    def test_migration_is_readonly_and_idempotent(self):
        progress = self._progress(self._legacy_jingmai())
        before = deepcopy(progress)
        migrated = schema.migrate_progress(progress, VERSION)

        self.assertEqual(progress, before)
        self.assertEqual(schema.migrate_progress(migrated, VERSION), migrated)
        self.assertEqual(migrated['jingmai']['gems'], before['jingmai']['gems'])

    def test_existing_empty_selections_are_preserved(self):
        jingmai = self._legacy_jingmai()
        jingmai['selections'] = [[], []]
        migrated = schema.migrate_progress(self._progress(jingmai), VERSION)
        self.assertEqual(migrated['jingmai']['selections'], [[], []])

    def test_invalid_page_layout_is_rejected(self):
        for pages, page in (([], 0), (['x'] * 11, 0), ('xx', 0), (['x'], -1),
                            (['x'], 1), (['x'], True)):
            with self.subTest(pages=pages, page=page):
                jingmai = self._legacy_jingmai()
                jingmai.update(pages=pages, page=page)
                with self.assertRaises(ValueError):
                    schema.migrate_progress(self._progress(jingmai), VERSION)

    def test_invalid_attachment_shape_or_values_are_rejected(self):
        for attachments in (None, [], [[0, 0]] * 9, [[0, 0]] * 11,
                            [[0]] * 10, [[True, 1]] + [[0, 0]] * 9,
                            [['3', 1]] + [[0, 0]] * 9,
                            [[3, -1]] + [[0, 0]] * 9, [[3, 256]] + [[0, 0]] * 9):
            with self.subTest(attachments=attachments):
                jingmai = self._legacy_jingmai()
                jingmai['gems'][0]['attachments'] = attachments
                with self.assertRaises(ValueError):
                    schema.migrate_progress(self._progress(jingmai), VERSION)

    def test_unopened_page_attachment_is_rejected_without_losing_state(self):
        progress = self._progress(self._legacy_jingmai())
        progress['jingmai']['gems'][0]['attachments'][2] = [3, self._gem_slot(3)]
        before = deepcopy(progress)
        with self.assertRaisesRegex(ValueError, 'attachment page'):
            schema.migrate_progress(progress, VERSION)
        self.assertEqual(progress, before)

    def test_duplicate_position_is_per_page(self):
        jingmai = self._legacy_jingmai()
        gem = jingmai['gems'][0]
        gem['attachments'][1] = gem['attachments'][0][:]
        migrated = schema.migrate_progress(self._progress(jingmai), VERSION)
        self.assertEqual(len(migrated['jingmai']['selections'][0]), 1)
        self.assertEqual(len(migrated['jingmai']['selections'][1]), 2)

        duplicate = deepcopy(gem)
        duplicate['position'] = 12
        jingmai['gems'].append(duplicate)
        with self.assertRaisesRegex(ValueError, 'Duplicate saved gem attachment'):
            schema.migrate_progress(self._progress(jingmai), VERSION)

    def test_unknown_and_non_gem_coordinates_are_rejected(self):
        normal = next(key for key, row in node_tables()[1].items()
                      if key != (0, 0) and row['m_eTopologyType'] != 'AcupointTopology_Gem')
        for coordinate in ((255, 255), normal):
            with self.subTest(coordinate=coordinate):
                jingmai = self._legacy_jingmai()
                jingmai['gems'][0]['attachments'][0] = list(coordinate)
                with self.assertRaisesRegex(ValueError, 'attachment position'):
                    schema.migrate_progress(self._progress(jingmai), VERSION)

    def test_empty_legacy_gem_bag_generates_only_open_pages(self):
        jingmai = dict(page=9, pages=[str(i) for i in range(10)], gems=[])
        migrated = schema.migrate_progress(self._progress(jingmai), VERSION)
        self.assertEqual(migrated['jingmai']['selections'], [[] for _ in range(10)])

    def test_omitted_empty_attachments_keep_existing_protocol_default(self):
        jingmai = self._legacy_jingmai()
        jingmai['gems'] = [jingmai['gems'][-1]]
        del jingmai['gems'][0]['attachments']
        migrated = schema.migrate_progress(self._progress(jingmai), VERSION)
        self.assertEqual(migrated['jingmai']['selections'], [[], []])

    def test_native_info_contains_rebuilt_page_selections(self):
        migrated = schema.migrate_progress(self._progress(self._legacy_jingmai(page=1)), VERSION)
        info, refresh = initial(ACTOR, migrated['jingmai'])
        channel3_position = self._gem_slot(3)
        channel10_position = self._gem_slot(10)

        self.assertEqual(info[4:8], struct.pack('>I', 0x4589))
        self.assertEqual(refresh[4:8], struct.pack('>I', 0x1D79))
        self.assertIn(struct.pack('>BBH', 3, channel3_position, 10101), info)
        self.assertIn(struct.pack('>BBH', 10, channel10_position, 36101), info)

    def test_purchase_store_cold_load_and_claim_respect_current_page(self):
        with TemporaryDirectory() as root:
            store = PurchaseStore(Path(root) / 'role.json', ACTOR, {})
            draft = deepcopy(store.state)
            draft.achievements = achievement_initial()
            draft.cultivation['jingmai'] = self._legacy_jingmai(page=1)
            store._commit(draft)

            cold = PurchaseStore(store.path, ACTOR, {})
            jingmai = cold.state.cultivation['jingmai']
            self.assertIn('selections', jingmai)
            self.assertEqual(Conditions(cold.state, ROLE).value(self._requirement()), 0)

            mall = SimpleNamespace(
                store=cold,
                actor=ACTOR,
                _restore=lambda: None,
                snapshot_packets=lambda: [],
                money=lambda: b'',
            )
            inner = struct.pack('>IIQQI', 32, COMPLETE_REQ, 1, ACTOR, COMPLETE_REQ) + struct.pack('>I', 701)
            rejected = handle_completion(mall, ROLE, lambda *args, **kwargs: None, COMPLETE_REQ, inner)
            self.assertEqual(struct.unpack_from('>i', rejected[0], 16)[0], -120008)
            self.assertNotIn('701', cold.state.achievements['completed'])

            proposed = deepcopy(cold.state)
            proposed.cultivation['jingmai']['page'] = 0
            cold._commit(proposed)
            accepted = handle_completion(mall, ROLE, lambda *args, **kwargs: None, COMPLETE_REQ, inner)
            self.assertEqual(struct.unpack_from('>i', accepted[0], 16)[0], 0)
            self.assertIn('701', cold.state.achievements['completed'])

            reloaded = PurchaseStore(cold.path, ACTOR, {})
            self.assertIn('701', reloaded.state.achievements['completed'])
            self.assertEqual(Conditions(reloaded.state, ROLE).value(self._requirement()), 1)


if __name__ == '__main__':
    unittest.main()
