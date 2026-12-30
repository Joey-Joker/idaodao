"""醉饮真人格反边界：原双 Coordinator、临时 Store 和真实 socket 线程。"""
import copy
import math
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_session as session
from static.world_mobs.test_world_mob_runtime import request as skill_request

ROOT = 13110001


class GaibangPlayerBoundaryTests(unittest.TestCase):
    flush = session.PlayerCombatSessionTests.flush
    advance = session.PlayerCombatSessionTests.advance
    duel = session.PlayerCombatSessionTests.duel
    cast = session.PlayerCombatSessionTests.cast

    def setUp(self):
        session.PlayerCombatSessionTests.setUp(self, careers=(0, 3))
        self.duel()

    def drink(self, direction=math.pi):
        self.b.dispatch(skill_request(ROOT, 9231, 0, actor=self.b.role['actor_id'], direction=direction))
        self.flush(2)
        self.assertTrue(self.b.call(lambda: self.b.e.last_result['accepted']), self.b.events[-12:])
        self.assertIn('drinking_parry', self.b.state()['entry']['career_semantics']['3']['statuses'])

    def test_evaded_attack_preserves_hp_and_dingli_for_both_players(self):
        self.drink()
        attacker, defender = self.a.state(), self.b.state()
        self.cast(9232)
        self.flush(5)
        after_a, after_b = self.a.state(), self.b.state()
        self.assertEqual(after_b['hp'], defender['hp'])
        self.assertEqual(after_b['powers'][3], defender['powers'][3])
        self.assertEqual(after_a['hp'], attacker['hp'])
        self.assertEqual(after_a['entry']['status']['player_control_layers']['knockup']['source'], ROOT)

    def test_store_failure_keeps_parry_then_retry_controls_once(self):
        self.drink()
        before = self.b.state()
        cd = self.b.call(lambda: self.b.c.world_mobs.cooldowns[ROOT])
        self.cast(9233)
        self.a.pump()
        with patch.object(self.b.store, '_commit', side_effect=OSError('controlled Gaibang receiver Store failure')):
            self.b.pump()
        failed = self.b.state()
        self.assertEqual(failed['file'], before['file'])
        self.assertEqual(failed['entry'], before['entry'])
        self.assertEqual(failed['powers'], before['powers'])
        self.assertFalse(self.service.relations.gaibang_counters)
        self.advance(.26)
        self.flush(5)
        self.assertNotIn('drinking_parry', self.b.state()['entry']['career_semantics']['3']['statuses'])
        layer = copy.deepcopy(self.a.state()['entry']['status']['player_control_layers']['knockup'])
        self.assertEqual(self.b.call(lambda: self.b.c.world_mobs.cooldowns[ROOT]), cd - 8)
        self.flush(3)
        self.assertEqual(self.a.state()['entry']['status']['player_control_layers']['knockup'], layer)
        self.assertEqual(self.b.call(lambda: self.b.c.world_mobs.cooldowns[ROOT]), cd - 8)

    def test_attacker_behind_still_evades_but_does_not_launch_or_reduce_cooldown(self):
        self.drink(direction=0.)
        before = self.b.state()
        cd = self.b.call(lambda: self.b.c.world_mobs.cooldowns[ROOT])
        self.cast(9234)
        self.flush(5)
        self.assertEqual(self.b.state()['hp'], before['hp'])
        self.assertNotIn('knockup', self.a.state()['entry'].get('status', {}).get('player_control_layers', {}))
        self.assertEqual(self.b.call(lambda: self.b.c.world_mobs.cooldowns[ROOT]), cd)

    def test_real_control_immunity_evades_without_counter_credit(self):
        self.drink()
        self.a.dispatch(skill_request(18106001, 9235, 0, actor=self.a.role['actor_id'], direction=0.))
        self.flush(2)
        self.assertTrue(self.a.call(lambda: self.a.e.last_result['accepted']))
        before = self.b.state()
        cd = self.b.call(lambda: self.b.c.world_mobs.cooldowns[ROOT])
        self.cast(9236)
        self.flush(5)
        self.assertEqual(self.b.state()['hp'], before['hp'])
        self.assertNotIn('knockup', self.a.state()['entry'].get('status', {}).get('player_control_layers', {}))
        self.assertEqual(self.b.call(lambda: self.b.c.world_mobs.cooldowns[ROOT]), cd)
        self.assertFalse(self.service.relations.gaibang_counters)

    def test_defender_disconnect_removes_unapplied_counter_pulse(self):
        self.drink()
        self.cast(9237)
        self.a.pump()
        self.b.pump()
        self.assertTrue(self.service.relations.gaibang_counters)
        self.b.close()
        self.assertFalse(self.service.relations.gaibang_counters)
        self.a.pump()
        self.assertNotIn('knockup', self.a.state()['entry'].get('status', {}).get('player_control_layers', {}))


class GaibangPoxueBoundaryTests(unittest.TestCase):
    flush = session.PlayerCombatSessionTests.flush
    advance = session.PlayerCombatSessionTests.advance
    duel = session.PlayerCombatSessionTests.duel

    def setUp(self):
        session.PlayerCombatSessionTests.setUp(self, careers=(1, 3))
        self.duel()

    def test_poxue_debuff_suppresses_parry_control_output(self):
        from native_taibai_player_poxue_effects import tag
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        select_knack(self, 36304, 16113300)
        profile = copy.deepcopy(self.a.c.profile)
        profile['fight'][37] = 100000
        for packet in self.a.call(lambda: self.a.c.sync_shenbing_profile(profile)):
            self.a.send(packet)
        self.flush(2)
        self.a.dispatch(skill_request(16109001, 9238, self.b.role['actor_id'],
                                     actor=self.a.role['actor_id'], direction=0.))
        self.advance(.9)
        self.flush(3)
        lease = self.b.state()['entry']['status']['career_effect_leases'][tag(self.b.role['actor_id'])]
        self.assertTrue(lease['disable_control_output'])
        self.b.dispatch(skill_request(ROOT, 9231, 0, actor=self.b.role['actor_id'], direction=math.pi))
        self.flush(2)
        before = self.b.state()
        self.assertIn('drinking_parry', before['entry']['career_semantics']['3']['statuses'])
        cd = self.b.call(lambda: self.b.c.world_mobs.cooldowns[13110001])
        self.a.dispatch(skill_request(16113001, 9239, self.b.role['actor_id'],
                                     actor=self.a.role['actor_id'], direction=0.))
        result = self.a.call(lambda: self.a.e.last_result)
        self.assertEqual((result['accepted'], result['spell'], result['flow']), (True, 16113001, 9239))
        self.advance(.5)
        self.flush(5)
        jobs = [job for job in self.service.transfers.jobs.values()
                if job.request.key.startswith('taibai-yuluo:9239:')]
        self.assertEqual(len(jobs), 1, self.a.events[-12:]+self.b.events[-12:])
        self.assertTrue(jobs[0].target_committed and jobs[0].ack.accepted and jobs[0].ack.value['hit'])
        self.assertNotIn('drinking_parry', self.b.state()['entry']['career_semantics']['3']['statuses'])
        self.assertEqual(self.b.state()['hp'], before['hp'])
        self.assertNotIn('knockup', self.a.state()['entry'].get('status', {}).get('player_control_layers', {}))
        self.assertEqual(self.b.call(lambda: self.b.c.world_mobs.cooldowns[13110001]), cd)
        self.assertFalse(self.service.relations.gaibang_counters)


if __name__ == '__main__':
    unittest.main()
