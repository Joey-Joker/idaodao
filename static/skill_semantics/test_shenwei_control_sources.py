"""神威真实话本来袭与已付款解控，不合成控制或破定来源。"""
import copy
import unittest
from unittest.mock import patch

from static.dungeons import test_document_control as document
from static.skill_semantics import test_career_current_conditional_closure as fixture
from native_entry_runtime import _snapshot
import native_career_self_conditions as self_status


class ShenweiControlSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        document.ActualCareerControlTests.setUpClass()
        fixture.ConditionalClosureTests.setUpClass()

    def document_case(self, boss=1):
        helper = document.ActualCareerControlTests()
        self.addCleanup(helper.doCleanups)
        return helper.case(2, boss)

    def hit(self, x, root):
        r = x.r
        option = next(o for o in r._phase_attack_choices() if o['skill_id'] == root)
        job = dict(root=root, index=0, open=False, cooldown_ms=option['cooldown_ms'],
                   next_skill_index=0, stages=option['stages'])
        r.boss['battle_sequence'] = job
        r._open_boss_stage(r.boss, job, x.f.terrain.point, x.clock())
        x.clock.advance(option['stages'][0]['cast_ms'] / 1000 + .001)
        packets = r._attack(x.f.terrain.point)
        if root == 66610:
            self.assertEqual(packets, [])
            q = x.f.terrain.calls[-1]
            x.f.terrain.results[q['id']] = dict(scene=q['scene'], points=[
                dict(**p, ok=True, wire_z=10, physical_z=1000) for p in q['points']])
            packets = r._attack(x.f.terrain.point)
        self.assertTrue(packets)

    def test_backwater_paid_after_actual_water_stagger_and_store_retry(self):
        x = self.document_case(3)
        r = x.r
        e = x.skills.entry_skills
        self.hit(x, 66610)
        until = r.document_control.stagger_until
        self.assertGreater(until, x.clock())
        self.assertIsNotNone(r.document_control.reject_cast(15308001))
        before = copy.deepcopy((e.state, x.effect.powers, r.cooldowns, e.generation, e.serial))
        disk = x.store.path.read_bytes()
        with patch.object(x.store, '_commit', side_effect=OSError('backwater actual stagger Store')) as save:
            x.route(15311001, 7801)
            save.assert_called_once()
        self.assertFalse(e.last_result['accepted'], e.last_result)
        self.assertEqual((e.state, x.effect.powers, r.cooldowns, e.generation, e.serial), before)
        self.assertEqual(x.store.path.read_bytes(), disk)
        self.assertEqual(r.document_control.stagger_until, until)
        with patch.object(x.store, '_commit', wraps=x.store._commit) as save:
            x.route(15311001, 7802)
            save.assert_called_once()
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertTrue(r.casts[(15311001, 7802)]['charged'])
        self.assertEqual(r.document_control.stagger_until, 0)
        committed = copy.deepcopy((e.state, x.effect.powers, r.cooldowns, x.store.state))
        x.route(15311001, 7802)
        self.assertEqual((e.state, x.effect.powers, r.cooldowns, x.store.state), committed)

    def test_backwater_cast_after_actual_knee_keeps_distinct_jump_lock(self):
        x = self.document_case()
        r = x.r
        e = x.skills.entry_skills
        self.hit(x, 62805)
        until = r.document_control.no_jump_until
        self.assertGreater(until, x.clock())
        x.route(15311001, 7803)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertTrue(r.casts[(15311001, 7803)]['charged'])
        self.assertEqual(r.document_control.no_jump_until, until)
        self.assertIsNotNone(r.document_control.reject_cast(1101091))

    def broken_case(self):
        helper = fixture.ConditionalClosureTests()
        self.addCleanup(helper.doCleanups)
        f, r, e = helper.ready(career=2, power=0)
        r.rng.seed(1)
        f.effect.powers[3] = (1, f.effect.powers[3][1])
        self.assertTrue(r._attack(f.f.terrain.point))
        self.assertEqual(f.effect.powers[3][0], 0)
        self.assertTrue(self.broken(r, e))
        self.assertFalse(e.controlled(e.actor))
        return f, r, e

    def broken(self, r, e):
        context = _snapshot(r, dict(spell=0, flow=0, target=0, observe_only=True))
        return self_status.facts(e, context)['source_dingli_broken']

    def test_wudi_actual_break_store_retry_clears_source_without_refilling_dp_or_replay(self):
        f, r, e = self.broken_case()
        old = copy.deepcopy(e.state['status'][self_status.KEY])
        dp = f.effect.powers[3]
        before = copy.deepcopy((e.state, f.effect.powers, r.cooldowns, e.generation, e.serial))
        disk = f.store.path.read_bytes()
        with patch.object(f.store, '_commit', side_effect=OSError('wudi actual break Store')) as save:
            f.route(15310001, 7804)
            save.assert_called_once()
        self.assertFalse(e.last_result['accepted'], e.last_result)
        self.assertEqual((e.state, f.effect.powers, r.cooldowns, e.generation, e.serial), before)
        self.assertEqual(f.store.path.read_bytes(), disk)
        self.assertTrue(self.broken(r, e))
        with patch.object(f.store, '_commit', wraps=f.store._commit) as save:
            f.route(15310001, 7805)
            save.assert_called_once()
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertFalse(self.broken(r, e))
        row = e.state['status'][self_status.KEY]
        self.assertEqual(row['cap'], old['cap'])
        self.assertTrue(row['cleared'])
        self.assertEqual(row['cleared_by']['root'], 15310001)
        self.assertEqual(f.effect.powers[3], dp)
        committed = copy.deepcopy((e.state, f.effect.powers, r.cooldowns, f.store.state))
        f.route(15310001, 7805)
        self.assertEqual((e.state, f.effect.powers, r.cooldowns, f.store.state), committed)

    def test_backwater_does_not_claim_source_qualified_break_cleanse(self):
        f, r, e = self.broken_case()
        dp = f.effect.powers[3]
        f.route(15311001, 7806)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertTrue(self.broken(r, e))
        self.assertEqual(f.effect.powers[3], dp)


if __name__ == '__main__':
    unittest.main(verbosity=2)
