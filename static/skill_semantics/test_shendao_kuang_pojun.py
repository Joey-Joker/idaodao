"""狂风刀破军的实际施放、原控制入口与霸体生命周期。"""
import copy
import unittest
from unittest.mock import patch

from native_player_combat_control import superarmor, _immune_lease
from static.skill_semantics import test_shendao_description_contract as description
from static.skill_semantics import test_shendao_flaw_production as original
from static.world_mobs.test_world_mob_runtime import request

ROOT = 19108001


class KuangPojunArmorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        description.ShendaoDescriptionTests.setUpClass()
        cls.profiles = description.ShendaoDescriptionTests.profiles

    ready = description.ShendaoDescriptionTests.ready
    cast = description.ShendaoDescriptionTests.cast
    next_default = original.FlawProductionTests.next_default

    def dispatch(self, f, raw):
        preflight = f.r.preflight(0x172, raw)
        return preflight if preflight is not None else f.r.accepted(f.skills.handle_request(0x172, raw) or [])

    def assert_foreign_control(self, f, e, *, blocked):
        self.assertEqual(_immune_lease(e, e.state, e.scope, f.clock()), blocked)
        self.assertEqual(superarmor(e, e.state, e.scope, f.clock()), blocked)

    def test_only_pojun_blocks_foreign_control_through_all_six_hits(self):
        for group in (None, 19113100, 19113200):
            with self.subTest(group=group):
                f, e = self.ready((group,) if group else ())
                self.cast(f, e, ROOT, 5820)
                self.assert_foreign_control(f, e, blocked=False)

        f, e = self.ready((19113300,))
        self.cast(f, e, ROOT, 5821)
        self.assert_foreign_control(f, e, blocked=True)
        lease, = e.state['status']['career_effect_leases'].values()
        crossed_schedule_end = False
        hits = 0
        while hits < 6:
            raw = self.next_default(f, e)
            phase = e.authorize(raw)
            self.assert_foreign_control(f, e, blocked=True)
            crossed_schedule_end |= f.clock() >= lease['until']
            f.r.accepted([raw])
            self.assertTrue(phase['done'])
            hits = len([event for kind, event in f.events if kind == 'dungeon_player_hit'])
        self.assertTrue(crossed_schedule_end)
        self.assert_foreign_control(f, e, blocked=False)
        self.assertFalse(e.state['status']['career_effect_leases'])

    def test_initial_store_failure_grants_no_armor_and_same_request_can_retry(self):
        f, e = self.ready((19113300,))
        raw = request(ROOT, 5822, f.r.boss['actor'], actor=e.actor, direction=0)
        before = copy.deepcopy((e.state, e.generation, f.store.state, f.effect.powers))
        disk = f.store.path.read_bytes()
        with patch.object(f.store, '_commit', side_effect=OSError('狂风破军起手写盘失败')):
            self.dispatch(f, raw)
        self.assertFalse(e.last_result['accepted'])
        self.assertEqual((e.state, e.generation, f.store.state, f.effect.powers), before)
        self.assertEqual(f.store.path.read_bytes(), disk)
        self.assertIsNone(e.state)
        self.dispatch(f, raw)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assert_foreign_control(f, e, blocked=True)

    def test_final_store_retry_keeps_armor_until_successful_commit_and_no_replay(self):
        f, e = self.ready((19113300,))
        self.cast(f, e, ROOT, 5823)
        while True:
            raw = self.next_default(f, e)
            phase = e.authorize(raw)
            if phase['skill'] == 19108301:
                break
            f.r.accepted([raw])
        self.assertTrue(phase['last'])
        before = copy.deepcopy((e.state, f.store.state, f.r.boss['hp']))
        disk = f.store.path.read_bytes()
        with patch.object(f.store, '_commit', side_effect=OSError('狂风破军末段写盘失败')):
            self.assertEqual(f.r.accepted([raw]), [])
        self.assertEqual((e.state, f.store.state, f.r.boss['hp']), before)
        self.assertEqual(f.store.path.read_bytes(), disk)
        self.assert_foreign_control(f, e, blocked=True)
        f.clock.advance(.5)
        with patch.object(f.store, '_commit', side_effect=OSError('狂风破军末段持续写盘失败')):
            f.r.accepted(f.skills.poll_replies())
        self.assertIs(e.authorize(raw), phase)
        self.assert_foreign_control(f, e, blocked=True)
        self.assertGreater(f.clock(), 102.2)
        f.clock.advance(e._career_phase_retries[raw]['next_at'] - f.clock())
        f.r.accepted([raw])
        self.assertTrue(phase['done'])
        self.assertLess(f.r.boss['hp'][0], before[2][0])
        self.assert_foreign_control(f, e, blocked=False)
        after = copy.deepcopy((f.r.boss['hp'], f.effect.powers, f.store.state))
        self.assertEqual(f.r.accepted([raw]), [])
        self.assertEqual((f.r.boss['hp'], f.effect.powers, f.store.state), after)

    def test_paid_following_skill_cancels_armor_only_after_store_succeeds(self):
        f, e = self.ready((19113300,))
        self.cast(f, e, ROOT, 5824)
        f.clock.advance(1.2)
        raw = request(19170201, 5825, f.r.boss['actor'], actor=e.actor, direction=0)
        before = copy.deepcopy((e.state, e.generation, f.store.state))
        with patch.object(f.store, '_commit', side_effect=OSError('狂风后续招式写盘失败')):
            self.dispatch(f, raw)
        self.assertFalse(e.last_result['accepted'])
        self.assertEqual((e.state, e.generation, f.store.state), before)
        self.assert_foreign_control(f, e, blocked=True)
        self.dispatch(f, raw)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assert_foreign_control(f, e, blocked=False)
        self.assertFalse(e.state['status']['career_effect_leases'])

    def test_real_water_control_respects_pending_final_and_ends_with_cast(self):
        from static.dungeons import test_document_control as fixture
        from static.skill_semantics.test_zhenwu_document_control_contract import ZhenwuDocumentControlContractTests

        fixture.ActualCareerControlTests.setUpClass()
        helper = ZhenwuDocumentControlContractTests()
        self.addCleanup(helper.doCleanups)
        for mode in ('active', 'finished', 'cancelled', 'expired'):
            with self.subTest(mode=mode):
                f = fixture.ActualCareerControlTests.case(self, 8, 3, (19113300,))
                e = f.skills.entry_skills
                point = f.r.boss['physical']
                helper.position(f, (point[0] - 450, *point[1:]))
                self.cast(f, e, ROOT, 5826)
                while True:
                    raw = self.next_default(f, e)
                    phase = e.authorize(raw)
                    if phase['skill'] == 19108301:
                        break
                    f.r.accepted([raw])
                if mode == 'finished':
                    f.r.accepted([raw])
                elif mode == 'cancelled':
                    e.cancel('test_actual_cancellation')
                elif mode == 'expired':
                    f.clock.advance(phase['expires'] - f.clock() + .01)
                result = helper.water(f, f.r)
                self.assertGreater(result.damage_remaining, 0)
                self.assertGreater(f.clock(), 102.2)
                self.assertEqual(f.r.document_control.stagger_until,
                                 0 if mode == 'active' else f.clock() + 1.2)
                self.assertEqual(e.controlled(e.actor), mode != 'active')


if __name__ == '__main__':
    unittest.main()
