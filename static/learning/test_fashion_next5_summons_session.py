from pathlib import Path
import copy
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static/learning'), str(CORE / 'static/combat')]

import test_fashion_panda_summons as fixture
from cooldown_protocol import CooldownRow, decode_cooldown
from fashion_lotus_aircraft import ROOT as LOTUS, AIR_ENTER


class RemainingSummonSessionTests(unittest.TestCase):
    case = fixture.PandaSummonTests.case
    error = fixture.PandaSummonTests.error
    sample = fixture.PandaSummonTests.sample
    height = fixture.PandaSummonTests.height
    space = fixture.PandaSummonTests.space

    @classmethod
    def setUpClass(cls):
        fixture.PandaSummonTests.setUpClass()
        cls.catalog = fixture.PandaSummonTests.catalog
        cls.profiles = fixture.PandaSummonTests.profiles

    def rows(self, packets):
        return [row for packet in packets
                if int.from_bytes(packet[4:8], 'big') == 0x4269
                for row in decode_cooldown(packet)[1]]

    def test_real_pinganye_learning_guard_commit_and_sync(self):
        spell = 20182667
        fixture.PandaSummonTests.start(self, 0, book=spell)
        self.assertIn(spell, self.c.profile['_literal_book_skills'])
        self.m.cooldowns[(fixture.ACTOR, 0)] = 101.
        self.now = 100.999
        self.sample()
        disk = self.store.path.read_bytes()
        sent = len(self.sent)
        rejected = self.c.handle_request(0x172, fixture.request(spell=spell))
        self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in rejected])
        self.assertIsNone(self.m.pending)
        self.assertEqual(len(self.sent), sent)
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.now = 101.
        self.sample()
        self.assertEqual(self.c.handle_request(0x172, fixture.request(spell=spell)), [])
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            packets = self.m.poll()
        writer.assert_called_once()
        self.assertIn(spell, self.m.groups)
        self.assertEqual(self.rows(packets), [
            CooldownRow(1, spell, 30000, 30000), CooldownRow(0, 0, 1000, 1000)])
        self.assertEqual(self.m.cooldowns[(fixture.ACTOR, 0)], 102.)
        self.assertEqual(self.m.cooldowns[(fixture.ACTOR, spell)], 131.)
        self.assertIn(CooldownRow(0, 0, 1000, 1000), self.rows(self.m.sync_cooldown()))
        before = copy.deepcopy(self.m.cooldowns)
        self.assertEqual(self.c.handle_request(0x172, fixture.request(spell=spell)), [])
        self.assertEqual(self.m.cooldowns, before)

    def test_real_lotus_learning_store_failure_then_success(self):
        fixture.PandaSummonTests.start(self, 1, book=2020004)
        self.assertIn(LOTUS, self.c.profile['_literal_book_skills'])
        request = fixture.selected_cast(LOTUS, flow=1)
        self.assertEqual(self.c.handle_request(0x172, request), [])
        query = self.sent[-1]['payload']
        self.assertTrue(self.terrain.receive(dict(
            self.sample(), placement_sequence=1)))
        self.assertTrue(self.terrain.receive(dict(
            query, kind='fashion_placement_result', known=True,
            cylinder_ok=True, summon_ok=None, sample_sequence=1)))
        disk = self.store.path.read_bytes()
        with patch.object(self.store, '_commit', side_effect=OSError('next5 disk refused')) as writer:
            rejected = self.m.poll()
        writer.assert_called_once()
        self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in rejected])
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(self.m.cooldowns, {})
        self.assertNotIn(LOTUS, self.m.groups)
        self.assertEqual(self.c.handle_request(0x172, request), [])
        query = self.sent[-1]['payload']
        self.assertTrue(self.terrain.receive(dict(
            query, kind='fashion_placement_result', known=True,
            cylinder_ok=True, summon_ok=None, sample_sequence=1)))
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            packets = self.m.poll()
        writer.assert_called_once()
        self.assertIn(AIR_ENTER, [int.from_bytes(p[4:8], 'big') for p in packets])
        self.assertEqual(self.rows(packets), [
            CooldownRow(1, LOTUS, 1000, 1000), CooldownRow(0, 0, 1000, 1000)])
        self.assertIn(LOTUS, self.m.groups)
        self.assertEqual(self.m.cooldowns[(fixture.ACTOR, 0)], 101.)


if __name__ == '__main__':
    unittest.main()
