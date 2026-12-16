"""原羽林宫技能冷却与实际施放准入回归，仅使用临时角色。"""
import copy
import json
from pathlib import Path
import unittest

from native_dungeon_damage import skill_metadata
from skill_protocol import build_cast_visual_probe
from skill_support import build_cast_failure
from static.dungeons.test_dungeon_runtime import request
from static.yulingong import test_yulingong_deadline as deadline_fixtures
from static.tianbofu.test_tianbofu import ACTOR


class WoodSkillCooldownTests(unittest.TestCase):
    setUp = deadline_fixtures.WoodDeadlineTests.setUp

    def capture_runtime(self):
        self.now = 10.
        runtime = deadline_fixtures.WoodDeadlineTests.real_runtime(self)
        proposed = copy.deepcopy(self.mall.store.state)
        challenge = proposed.travel['instance']['yulingong']
        challenge['wave'] = 0
        challenge['wood'].update(phase='capture', rings=5, score=0)
        runtime._commit(proposed)
        runtime.dungeon_units = {}
        runtime.boss = None
        runtime._wood_event_sync = lambda: []
        runtime._poll_yulingong = lambda: []
        return runtime

    def test_metadata_preserves_original_cd_and_mp_for_all_wood_roots(self):
        contract = json.loads(Path(__file__).with_name('wood_skill_source_20261126')
                              .joinpath('wood_skill_contract.json').read_text('utf8'))
        rows = {row['fields']['m_nSkillID']: row['fields']
                for row in contract['selected_rows']}
        for spell in (341009, 341015, 341017, 341019):
            with self.subTest(spell=spell):
                meta = skill_metadata(spell)
                self.assertTrue(meta['available'])
                self.assertTrue(meta['cooldown_known'])
                self.assertTrue(meta['mp_cost_known'])
                self.assertEqual(meta['cooldown_ms'], int(rows[spell]['m_fCDLength']))
                self.assertEqual(meta['mp_cost'], rows[spell]['m_nCostMP'])

    def test_unrecovered_skill_metadata_remains_unavailable(self):
        meta = skill_metadata(2147483647)
        self.assertFalse(meta['available'])
        self.assertFalse(meta['cooldown_known'])
        self.assertFalse(meta['mp_cost_known'])

    def test_ring_cannot_spend_again_until_original_three_second_cd_expires(self):
        runtime = self.capture_runtime()
        raw = request(341015, 80, ACTOR, actor=ACTOR)
        self.assertIsNone(runtime.preflight(0x172, raw))
        packet = build_cast_visual_probe(341015, ACTOR, 80, routine=0x101)
        runtime.accepted([packet])
        self.assertEqual(runtime.context['yulingong']['wood']['rings'], 4)
        self.assertEqual(runtime.cooldowns[341015], 13.)
        before = copy.deepcopy(self.mall.store.state)
        self.now = 12.999
        self.assertEqual(runtime.preflight(0x172, request(341015, 81, ACTOR, actor=ACTOR)),
                         [build_cast_failure(341015, 81)])
        self.assertNotIn((341015, 81), runtime.casts)
        self.assertEqual(self.mall.store.state, before)
        self.now = 13.
        self.assertIsNone(runtime.preflight(0x172, request(341015, 82, ACTOR, actor=ACTOR)))
        runtime.accepted([build_cast_visual_probe(341015, ACTOR, 82, routine=0x101)])
        self.assertEqual(runtime.context['yulingong']['wood']['rings'], 3)
        self.assertEqual(runtime.cooldowns[341015], 16.)

    def test_replayed_feedback_does_not_extend_cd_or_spend_another_ring(self):
        runtime = self.capture_runtime()
        self.assertIsNone(runtime.preflight(0x172, request(341015, 83, ACTOR, actor=ACTOR)))
        packet = build_cast_visual_probe(341015, ACTOR, 83, routine=0x101)
        runtime.accepted([packet])
        before = copy.deepcopy(self.mall.store.state)
        self.now = 11.
        runtime.accepted([packet])
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(runtime.cooldowns[341015], 13.)

    def test_face_battle_uses_original_thirty_second_cd(self):
        runtime = self.capture_runtime()
        self.assertIsNone(runtime.preflight(0x172, request(341009, 84, ACTOR, actor=ACTOR)))
        runtime.accepted([build_cast_visual_probe(341009, ACTOR, 84, routine=0x101)])
        self.assertEqual(runtime.cooldowns[341009], 40.)
        self.assertEqual(runtime.context['yulingong']['wood']['phase'], 'boss')
        self.assertEqual(runtime.context['yulingong']['wood']['rings'], 5)


if __name__ == '__main__':
    unittest.main()
