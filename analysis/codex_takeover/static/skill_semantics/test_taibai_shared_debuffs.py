"""太白真实共享命中后的NPC减益由唯一受方供移动与队友来袭读取。"""
import copy
from dataclasses import replace
import unittest
from unittest.mock import patch

import native_taibai_mechanics as tb
from static.skill_semantics.test_longshou_party_entry import LongshouPartyCase
from static.skill_semantics.test_longshou_party_combat import ThreatProtocol, SharedDriverTests


class SharedTaibaiDebuffTests(ThreatProtocol, LongshouPartyCase):
    career_pair = (0, 1)
    expanded_config = True

    def ready(self):
        self.enter_pair()
        self.actor = SharedDriverTests.steady_boss(self)
        self.flush(2)

    def speed(self, owner):
        from native_career_target_conditions import npc_speed
        return owner.call(lambda: npc_speed(owner.c.dungeon, owner.e, self.actor, 300))

    def test_member_poxue_slows_authoritative_npc_and_expires(self):
        self.ready()
        self.assertEqual(self.speed(self.a), 300)
        self.prepare_skill_hit(tb.POXUE, 6390)
        self.flush(4)
        self.assertEqual(self.speed(self.a), 210)
        self.assertEqual(self.speed(self.b), 210)
        self.advance(3.01)
        self.assertEqual(self.speed(self.a), 300)
        self.assertEqual(self.speed(self.b), 300)

    def test_member_rain_reduces_authoritative_npc_accuracy_and_expires(self):
        self.ready()
        before = self.a.call(lambda: self.a.c.dungeon._npc().stats.hit_rate)
        self.prepare_skill_hit(tb.YULUO, 6391)
        self.flush(4)
        self.assertAlmostEqual(self.a.call(lambda: self.a.c.dungeon._npc().stats.hit_rate), before - .15)
        self.advance(4.01)
        self.assertEqual(self.a.call(lambda: self.a.c.dungeon._npc().stats.hit_rate), before)

    def test_member_poxue_prevents_npc_control_on_another_member(self):
        self.ready()
        self.prepare_skill_hit(tb.POXUE, 6392)
        self.flush(4)
        boss = self.a.dungeon_state()['boss']
        x, y, _, layer = boss['physical']
        chase = int(boss['row']['original_definition']['attributes']['nChaseRange'])
        self.record(self.b, self.b.at(x + max(3000, chase) + 3000, y, layer))
        self.flush(3)
        self.assertEqual(self.a.call(lambda: self.a.c.shared_npc.choose()['actor']), self.a.e.actor)
        self.arm_knee()
        hp = self.a.call(lambda: self.a.store.state.powers[0][0])
        self.advance(1.5)
        self.flush(5)
        hits = [d for e, d in self.a.events if e == 'shared_xiejin_incoming_committed' and d['skill'] == 62805]
        self.assertTrue(hits, self.a.events[-20:])
        self.assertGreater(hits[-1]['damage'], 0)
        self.assertLess(self.a.call(lambda: self.a.store.state.powers[0][0]), hp)
        self.assertFalse(any(e == 'dungeon_control_installed' and d['spell'] == 62805 for e, d in self.a.events))

    def arm_knee(self):
        def ready_knee():
            r = self.a.c.dungeon
            skills = [o['skill_id'] for o in r._phase_attack_choices()]
            r.boss['next_attack'] = self.now
            r.boss['skill_index'] = skills.index(62805)
            r.boss['skill_ready'].update({s: self.now + (0 if s == 62805 else 10) for s in skills})
        self.a.call(ready_knee)

    def test_rain_accuracy_is_consumed_by_actual_shared_npc_attack(self):
        import native_longshou_party_incoming as incoming
        self.ready()
        rate = self.a.call(lambda: self.a.c.dungeon._npc().stats.hit_rate)
        self.prepare_skill_hit(tb.YULUO, 6404)
        self.flush(4)
        self.arm_knee()
        original = incoming._quote
        rates = []
        def capture(member, source):
            rates.append(source.attack['npc_combat']['stats']['hit_rate'])
            return original(member, source)
        with patch.object(incoming, '_quote', side_effect=capture):
            self.advance(1.5)
            self.flush(5)
        self.assertTrue(rates)
        for actual in rates:
            self.assertAlmostEqual(actual, rate - .15)
        self.assertTrue(any(e == 'shared_xiejin_incoming_committed' and d['skill'] == 62805 for e, d in self.b.events))

    def retry_debuff(self, root, flow):
        self.ready()
        key = 'taibai_poxue_until' if root == tb.POXUE else 'taibai_yuluo_until'
        duration = 3 if root == tb.POXUE else 4
        raw = self.prepare_skill_hit(root, flow)
        before = self.a.dungeon_state()
        with patch.object(self.a.store, '_commit', side_effect=OSError('共享减益受方保存失败')) as write:
            self.record(self.a, self.a.pump())
            write.assert_called_once()
        self.assertEqual(self.a.dungeon_state()['boss'], before['boss'])
        self.assertEqual(self.a.dungeon_state()['file'], before['file'])
        self.assertEqual(self.speed(self.a), 300)
        self.now += 1.2
        for owner in (self.a, self.b):
            owner.call(owner.sample)
        committed_at = self.now
        self.record(self.a, self.a.pump())
        self.assertAlmostEqual(self.a.dungeon_state()['boss'][key], committed_at + duration)
        with patch.object(self.b.store, '_commit', side_effect=OSError('共享减益源方保存失败')) as write:
            self.record(self.b, self.b.pump())
            write.assert_called_once()
        self.flush(4)
        self.advance(.2)
        self.record(self.b, self.b.dispatch(raw))
        self.flush(3)
        self.assertAlmostEqual(self.a.dungeon_state()['boss'][key], committed_at + duration)

    def test_poxue_target_and_source_save_retries_start_one_committed_lifetime(self):
        self.retry_debuff(tb.POXUE, 6393)

    def test_rain_target_and_source_save_retries_start_one_committed_lifetime(self):
        self.retry_debuff(tb.YULUO, 6394)

    def miss_debuff(self, root, flow):
        import native_career_phase_bridge as bridge
        self.ready()
        original = bridge.quote_player
        quotes = []
        def evade(p, owner, skill, caster, target, **kwargs):
            target = replace(target, stats=replace(target.stats, evasion_rate=1000))
            result = original(p, owner, skill, caster, target, **kwargs)
            quotes.append(result)
            return result
        with patch.object(bridge, 'quote_player', side_effect=evade):
            self.prepare_skill_hit(root, flow)
            self.flush(4)
        self.assertTrue(quotes)
        self.assertTrue(all(not any(h['hit'] for h in q['hits']) for q in quotes))
        boss = self.a.dungeon_state()['boss']
        self.assertNotIn('taibai_poxue_until', boss)
        self.assertNotIn('taibai_yuluo_until', boss)

    def test_actual_poxue_miss_does_not_install_shared_debuff(self):
        self.miss_debuff(tb.POXUE, 6395)

    def test_actual_rain_miss_does_not_install_shared_debuff(self):
        self.miss_debuff(tb.YULUO, 6396)

    def floor_armored_debuff(self, root, flow):
        self.ready()
        def floor():
            r = self.a.c.dungeon
            r.boss['row']['hp_floor'] = r.boss['hp'][0]
            r.shared_npc.publish()
        self.a.call(floor)
        self.flush(2)
        before = self.a.dungeon_state()['boss']['hp']
        rate = self.a.call(lambda: self.a.c.dungeon._npc().stats.hit_rate)
        self.prepare_skill_hit(root, flow)
        job = self.a.call(lambda: self.a.c.shared_npc.encounter.combat_active)
        self.assertTrue(all(q['damage_plan']['damage'] == 0 and any(h['hit'] for h in q['damage_plan']['hits'])
                            for q in job['payload']['quotes']))
        commit = self.a.store._commit
        def armor(state):
            commit(state)
            if job['status'] == 'target_committing':
                self.a.c.dungeon.boss['superarmor'] = True
        with patch.object(self.a.store, '_commit', side_effect=armor):
            self.record(self.a, self.a.pump())
        self.flush(4)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'], before)
        if root == tb.POXUE:
            self.assertEqual(self.speed(self.a), 210)
        else:
            self.assertAlmostEqual(self.a.call(lambda: self.a.c.dungeon._npc().stats.hit_rate), rate - .15)

    def test_floor_poxue_and_new_superarmor_keep_shared_slow(self):
        self.floor_armored_debuff(tb.POXUE, 6397)

    def test_floor_rain_and_new_superarmor_keep_shared_accuracy_debuff(self):
        self.floor_armored_debuff(tb.YULUO, 6398)

    def test_two_casters_rain_refreshes_one_accuracy_reduction(self):
        from static.world_mobs.test_world_mob_runtime import request
        self.ready()
        self.assertEqual(self.a.e.profile['id'], 1)
        rate = self.a.call(lambda: self.a.c.dungeon._npc().stats.hit_rate)
        self.prepare_skill_hit(tb.YULUO, 6399)
        self.flush(4)
        first = self.a.dungeon_state()['boss']['taibai_yuluo_until']
        self.advance(.2)
        raw = request(tb.YULUO, 6400, self.actor, actor=self.a.e.actor, direction=3.141592653589793)
        self.record(self.a, self.a.dispatch(raw))
        self.assertTrue(self.a.call(lambda: self.a.e.last_result['accepted']))
        self.advance(.4)
        self.flush(5)
        self.assertGreater(self.a.dungeon_state()['boss']['taibai_yuluo_until'], first)
        self.assertAlmostEqual(self.a.call(lambda: self.a.c.dungeon._npc().stats.hit_rate), rate - .15)

    def test_late_poxue_walk_segment_finishes_at_debuff_expiry(self):
        self.ready()
        self.prepare_skill_hit(tb.POXUE, 6401)
        self.flush(4)
        until = self.a.dungeon_state()['boss']['taibai_poxue_until']
        self.advance(until - self.now - .2)
        boss = self.a.dungeon_state()['boss']
        x, y, z, layer = boss['physical']
        def walk():
            r = self.a.c.dungeon
            r._walk(r.boss, (x + 2000, y, z, layer), self.a.e, self.now)
            r._walk(r.boss, (x + 2000, y, z, layer), self.a.e, self.now)
            return copy.deepcopy(r.boss['step'])
        step = self.a.call(walk)
        self.assertIsNotNone(step)
        self.assertLessEqual(step['end_at'], until)

    def test_poxue_expiry_replaces_pending_slow_ground_request(self):
        self.ready()
        self.prepare_skill_hit(tb.POXUE, 6402)
        self.flush(4)
        until = self.a.dungeon_state()['boss']['taibai_poxue_until']
        self.advance(until - self.now - .2)
        self.a.answer_heights = False
        x, y, z, layer = self.a.dungeon_state()['boss']['physical']
        def walk():
            r = self.a.c.dungeon
            r._walk(r.boss, (x + 2000, y, z, layer), self.a.e, self.now)
            return copy.deepcopy(r.pending_height)
        slow = self.a.call(walk)
        self.assertTrue(slow['taibai_poxue'])
        self.now = until
        for owner in (self.a, self.b):
            owner.call(owner.sample)
        normal = self.a.call(walk)
        self.assertNotEqual(normal['id'], slow['id'])
        self.assertNotIn('taibai_poxue', normal)
        self.assertEqual(slow['speed'], int(normal['speed'] * .7))

    def test_poxue_hit_stops_old_normal_speed_segment_without_suppressing_attack(self):
        self.ready()
        x, y, z, layer = self.a.dungeon_state()['boss']['physical']
        def walk():
            r = self.a.c.dungeon
            for _ in range(2):
                r._walk(r.boss, (x + 2000, y, z, layer), self.a.e, self.now)
        self.a.call(walk)
        self.assertIsNotNone(self.a.dungeon_state()['boss']['step'])
        self.prepare_skill_hit(tb.POXUE, 6403)
        self.flush(4)
        boss = self.a.dungeon_state()['boss']
        self.assertIsNone(boss['step'])
        self.assertGreater(boss['physical'][0], x)
        self.assertLess(boss.get('career_control_until', 0), self.now)
        self.assertEqual(self.speed(self.a), 210)

    def setUp(self):
        if self._testMethodName == 'test_two_casters_rain_refreshes_one_accuracy_reduction':
            self.career_pair = (1, 1)
        super().setUp()


if __name__ == '__main__':
    unittest.main(verbosity=2)
