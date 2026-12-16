"""公共地图真实多目标命中：气血下限不遗漏效果，也不重复阶段奖励。"""
import copy
import unittest
from unittest.mock import patch

import native_career_primary_batch as batch
import native_taibai_mechanics as tb
from native_skill_cooldowns import binding
from static.skill_semantics import test_taibai_current_area as area
from static.world_mobs.test_world_mob_runtime import request
from world_mob_combat import _context, _mob


class PublicTaibaiContactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        area.CurrentAreaTests.setUpClass()

    pump = area.CurrentAreaTests.pump
    cast = area.CurrentAreaTests.cast

    def ready(self, group=None, *, mixed=False):
        f, w, e, _ = area.CurrentAreaTests.ready(self, group)
        actors = sorted(w.state['mobs'])
        for actor in actors[:1] if mixed else actors:
            w.state['mobs'][actor]['hp_floor'] = w.state['mobs'][actor]['hp'][0]
        self.quotes = []
        original = batch.quote
        def capture(*args, **kwargs):
            result = original(*args, **kwargs)
            if result is not None:
                self.quotes.extend(result.quotes)
            return result
        self.enterContext(patch.object(batch, 'quote', side_effect=capture))
        return f, w, e, actors

    def test_two_floor_targets_reduce_canglong_cd_once_and_keep_both_hp(self):
        f, w, e, actors = self.ready(16103100)
        before = {a: w.state['mobs'][a]['hp'] for a in actors}
        self.cast(f, w, e, tb.CANGLONG, 6330)
        key = binding(tb.CANGLONG)['cd_id']
        deadline = w.cooldowns[key]
        self.pump(f, w, .5)
        self.assertEqual({q['target'] for q in self.quotes}, set(actors))
        self.assertTrue(all(q['damage_plan']['damage'] == 0 and any(h['hit'] for h in q['damage_plan']['hits']) for q in self.quotes))
        self.assertEqual({a: w.state['mobs'][a]['hp'] for a in actors}, before)
        self.assertEqual(w.cooldowns[key], deadline - 2)
        self.assertEqual(e.state['career_semantics']['1']['statuses']['canglong_fenglei']['range_add_cm'], 500)
        effects = copy.deepcopy((e.state, w.cooldowns, f.effect.powers))
        raw = request(tb.CANGLONG, 6330, f.f.target(), direction=0.)
        preflight = w.preflight(0x172, raw)
        if preflight is None:
            w.accepted(f.skills.handle_request(0x172, raw) or [])
        self.assertEqual((e.state, w.cooldowns, f.effect.powers), effects)

    def test_mixed_floor_and_damaged_targets_share_yuntai_three_input_rewards(self):
        f, w, e, actors = self.ready(mixed=True)
        before = {a: w.state['mobs'][a]['hp'] for a in actors}
        w.cooldowns[tb.HUIFENG] = f.f.clock.now + 60
        deadline = w.cooldowns[tb.HUIFENG]
        for ordinal, reduction in enumerate((1, 2, 4), 1):
            self.cast(f, w, e, tb.YUNTAI, 6340 + ordinal)
            self.pump(f, w, .9)
            self.assertEqual(w.cooldowns[tb.HUIFENG], deadline - reduction)
            self.assertEqual(f.effect.powers[9], (int(ordinal == 3), 5))
        self.assertEqual(w.state['mobs'][actors[0]]['hp'], before[actors[0]])
        self.assertLess(w.state['mobs'][actors[1]]['hp'][0], before[actors[1]][0])
        self.assertEqual(len(self.quotes), 6)
        self.assertTrue(all(any(h['hit'] for h in q['damage_plan']['hits']) for q in self.quotes))

    def test_yuluo_two_floor_targets_both_receive_hit_rate_debuff(self):
        f, w, e, actors = self.ready()
        def rate(actor):
            npc = _mob(w.state['mobs'][actor], _context(w.state),
                       generation=w.state['mobs'][actor]['generation'], service_actor_ids=w.c.npcs.by_actor)
            return e.modify_combatant(npc).stats.hit_rate
        before = {a: rate(a) for a in actors}
        self.cast(f, w, e, tb.YULUO, 6350)
        self.pump(f, w, .9)
        self.assertEqual(len(self.quotes), 2)
        self.assertTrue(all(q['damage_plan']['damage'] == 0 for q in self.quotes))
        for actor in actors:
            self.assertAlmostEqual(rate(actor), before[actor] - .15)


if __name__ == '__main__':
    unittest.main(verbosity=2)
