"""侗锦舞原动作书：真实学习、公共冷却、原姿态时长与重复请求。"""
from pathlib import Path
import copy
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/learning')]
import test_fashion_spatial_cast as fixture
from cooldown_protocol import CooldownRow, decode_cooldown
from literal_skill_books import material
from native_buff_protocol import build_buff_add, build_buff_remove

ROOT = 20201537
POSE = 401858
BONFIRE = 20200743


class DongjinDanceTests(unittest.TestCase):
    start = fixture.SpatialTests.start
    sample = fixture.SpatialTests.sample

    def test_book_root_waits_for_other_group0_and_preserves_original_pose_lifetime(self):
        self.start(ROOT, additional_spells=(BONFIRE,))
        self.m = self.c.fashion_summons
        self.m.clock = lambda: self.now
        self.assertIn(ROOT, self.c.profile['_literal_book_skills'])
        self.assertFalse(any(item.template_id == 2020288 for item in self.store.state.items))
        original = material()['rows'][ROOT]
        self.assertEqual((original['behaviorID'], original['cdLength']), (ROOT, 10000))
        operation, = original['functions']['LogicFunc']['frames'][0]['operations']
        self.assertEqual((operation['operation_name'], [a['value'] for a in operation['arguments']]),
                         ('AddBuff', ['EventSource', 'EventSource', str(POSE), '67800', '1', '0', '1', 'None']))

        bonfire = fixture.request(BONFIRE, 70, actor=self.owner)
        self.assertEqual(self.c.handle_request(0x172, bonfire), [])
        query = self.sent[-1]['payload']
        self.assertEqual(query['skill_id'], BONFIRE)
        self.assertTrue(self.terrain.receive(dict(query, kind='fashion_placement_result',
            known=True, cylinder_ok=True, summon_ok=True, sample_sequence=self.sequence)))
        self.m.poll()
        self.assertIn(BONFIRE, self.m.groups)
        self.assertEqual(self.m.cooldowns[self.owner, 0], 101)

        self.now = 100.25
        self.sample()
        request = fixture.request(ROOT, 91, actor=self.owner)
        before = copy.deepcopy((self.e.state, self.e.serial, self.e.generation,
                                self.m.cooldowns, self.m.performance_gcd,
                                self.m.shared_group_records, self.m.shared_group_sources))
        disk = self.store.path.read_bytes()
        with patch.object(self.store, '_commit', wraps=self.store._commit) as commits:
            denied = self.c.handle_request(0x172, request)
        self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in denied])
        self.assertFalse(self.e.last_result['accepted'])
        self.assertEqual(commits.call_count, 0)
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual((self.e.state, self.e.serial, self.e.generation,
                          self.m.cooldowns, self.m.performance_gcd,
                          self.m.shared_group_records, self.m.shared_group_sources), before)

        self.now = 101
        self.sample()
        accepted = self.c.handle_request(0x172, request)
        accepted += self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        pose = self.e.state['buffs'][str(self.owner)][str(POSE)]
        self.assertEqual((pose['source'], pose['literal_book_anchor']), (self.owner, ROOT))
        self.assertAlmostEqual(pose['until'] - self.now, 67.8)
        self.assertIn(build_buff_add(self.owner, POSE, self.owner, pose['serial'], 67800), accepted)
        cooldowns = [r for p in accepted if int.from_bytes(p[4:8], 'big') == 0x4269
                     for r in decode_cooldown(p)[1]]
        self.assertIn(CooldownRow(1, ROOT, 10000, 10000), cooldowns)
        self.assertIn(CooldownRow(0, 0, 1000, 1000), cooldowns)
        committed = copy.deepcopy((self.e.state, self.e.serial, self.e.generation,
                                   self.m.cooldowns, self.c.world_mobs.cooldowns))
        with patch.object(self.store, '_commit', wraps=self.store._commit) as commits:
            self.assertEqual(self.c.handle_request(0x172, request), [])
        self.assertEqual(commits.call_count, 0)
        self.assertEqual((self.e.state, self.e.serial, self.e.generation,
                          self.m.cooldowns, self.c.world_mobs.cooldowns), committed)

        self.now = pose['until']
        self.sample()
        expired = self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertIn(build_buff_remove(self.owner, POSE, pose['serial']), expired)
        self.assertNotIn(str(POSE), self.e.state['buffs'].get(str(self.owner), {}))
        self.assertTrue(self.e.handles(ROOT))
        self.assertEqual(self.c.handle_request(0x172, request), [])
        self.c.handle_request(0x172, fixture.request(ROOT, 92, actor=self.owner))
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)


if __name__ == '__main__':
    unittest.main()
