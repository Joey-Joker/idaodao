"""真武真实共享命中的减益从受方安装起计时，后续攻击共用原截止。"""
import copy
from dataclasses import replace
import unittest
from unittest.mock import patch

from static.skill_semantics.test_longshou_party_entry import LongshouPartyCase
from static.skill_semantics import test_longshou_party_combat as shared_fixture


class SharedZhenwuDebuffLifetimeTests(shared_fixture.ThreatProtocol, LongshouPartyCase):
    def ready(self, root):
        if root == 18105001:
            self.select_knack(18105100)
        self.enter_pair()
        self.actor = shared_fixture.SharedDriverTests.steady_boss(self)
        self.flush(2)

    def retry_lifetime(self, root, key, seconds):
        self.ready(root)
        raw = self.prepare_skill_hit(root, 6501)
        before = self.a.dungeon_state()
        with patch.object(self.a.store, '_commit', side_effect=OSError('真武减益受方保存失败')) as write:
            self.record(self.a, self.a.pump())
            write.assert_called_once()
        self.assertEqual(self.a.dungeon_state()['boss'], before['boss'])
        self.assertEqual(self.a.dungeon_state()['file'], before['file'])
        self.now += .8
        for owner in (self.a, self.b):
            owner.call(owner.sample)
        committed_at = self.now
        self.record(self.a, self.a.pump())
        self.assertAlmostEqual(self.a.dungeon_state()['boss'][key], committed_at + seconds)
        with patch.object(self.b.store, '_commit', side_effect=OSError('真武减益源方保存失败')) as write:
            self.record(self.b, self.b.pump())
            write.assert_called_once()
        self.flush(4)
        self.advance(.2)
        self.record(self.b, self.b.dispatch(raw))
        self.flush(3)
        self.assertAlmostEqual(self.a.dungeon_state()['boss'][key], committed_at + seconds)

    def slow_lifetime(self, root, key, seconds):
        self.ready(root)
        self.prepare_skill_hit(root, 6502)
        job = self.a.call(lambda: self.a.c.shared_npc.encounter.combat_active)
        commit = self.a.store._commit
        committed = []

        def slow(state):
            if job['status'] == 'target_committing':
                self.assertNotIn(key, self.a.c.dungeon.boss)
                self.now += seconds + .5
                self.assertNotIn(key, self.a.c.dungeon.boss)
                commit(state)
                committed.append(self.now)
            else:
                commit(state)

        with patch.object(self.a.store, '_commit', side_effect=slow):
            self.record(self.a, self.a.pump())
        self.assertEqual(len(committed), 1)
        for owner in (self.a, self.b):
            owner.call(owner.sample)
        self.flush(4)
        self.assertAlmostEqual(self.a.dungeon_state()['boss'][key], committed[0] + seconds)

    def test_daosheng_target_and_source_retries_keep_full_three_seconds_once(self):
        self.retry_lifetime(18105001, 'cannot_block_until', 3)

    def test_daofa_target_and_source_retries_keep_full_six_seconds_once(self):
        self.retry_lifetime(18101001, 'career_longzhu_until', 6)

    def test_slow_daosheng_store_starts_full_three_seconds_after_commit(self):
        self.slow_lifetime(18105001, 'cannot_block_until', 3)

    def test_slow_daofa_store_starts_full_six_seconds_after_commit(self):
        self.slow_lifetime(18101001, 'career_longzhu_until', 6)

    def later_attack(self, root, key, seconds):
        from native_dungeon_damage import quote_attack
        from static.world_mobs.test_world_mob_runtime import request
        self.ready(root)
        base = self.a.call(lambda: self.a.c.dungeon._npc().stats)
        self.prepare_skill_hit(root, 6510)
        self.now += .8
        for owner in (self.a, self.b):
            owner.call(owner.sample)
        self.flush(4)
        until = self.a.dungeon_state()['boss'][key]
        self.assertAlmostEqual(until, self.now + seconds)
        seen = []

        def observe(skill, caster, target, **kwargs):
            result = quote_attack(skill, caster, target, **kwargs)
            if caster.actor_id == self.a.e.actor and target.actor_id == self.actor:
                seen.append((target.stats, result, self.now))
            return result

        def attack(flow):
            self.record(self.a, self.a.dispatch(request(18108001, flow, self.actor,
                actor=self.a.e.actor, direction=3.141592653589793)))
            self.assertTrue(self.a.call(lambda: self.a.e.last_result['accepted']))
            self.advance(.65)
            self.flush(5)

        with patch('native_dungeon_damage.quote_attack', side_effect=observe):
            # 让实际命中位于旧期限之后、新期限之前，验证补回的时间确实可消费。
            self.advance(until - self.now - .7)
            attack(6511)
        self.assertEqual(len(seen), 1)
        stats, result, at = seen[0]
        self.assertLess(at, until)
        self.assertGreater(at, until - .8)
        if root == 18101001:
            self.assertEqual(stats.external_defense, base.external_defense * .91)
            self.assertEqual(stats.internal_defense, base.internal_defense)
        else:
            self.assertEqual(result['hits'][0]['block_chance'], 0)
        self.assertEqual(self.a.dungeon_state()['boss'][key], until)
        self.advance(until - self.now)
        npc = self.a.call(lambda: self.a.c.dungeon._npc())
        self.assertEqual(npc.stats.external_defense, base.external_defense)
        if root == 18105001:
            self.assertFalse(self.now < npc.cannot_block_until)

    def test_delayed_daofa_reduction_is_used_by_teammate_late_attack_then_expires(self):
        self.later_attack(18101001, 'career_longzhu_until', 6)

    def test_delayed_daosheng_disables_block_for_teammate_late_attack_then_expires(self):
        self.later_attack(18105001, 'cannot_block_until', 3)

    def miss(self, root):
        import native_career_phase_bridge as bridge
        self.ready(root)
        quote = bridge.quote_player
        observed = []

        def evade(p, owner, skill, caster, target, **kwargs):
            target = replace(target, stats=replace(target.stats, evasion_rate=1000))
            result = quote(p, owner, skill, caster, target, **kwargs)
            observed.append(result)
            return result

        with patch.object(bridge, 'quote_player', side_effect=evade):
            self.prepare_skill_hit(root, 6520)
            self.flush(4)
        self.assertTrue(observed)
        self.assertTrue(all(not any(hit['hit'] for hit in result['hits']) for result in observed))
        boss = self.a.dungeon_state()['boss']
        self.assertNotIn('career_longzhu_until', boss)
        self.assertNotIn('cannot_block_until', boss)

    def test_missed_daofa_does_not_install_shared_reduction(self):
        self.miss(18101001)

    def test_missed_daosheng_does_not_install_shared_block_denial(self):
        self.miss(18105001)

    def floor(self, root, key, seconds):
        self.ready(root)

        def set_floor():
            r = self.a.c.dungeon
            r.boss['row']['hp_floor'] = r.boss['hp'][0]
            r.shared_npc.publish()

        self.a.call(set_floor)
        self.flush(2)
        hp = self.a.dungeon_state()['boss']['hp']
        self.prepare_skill_hit(root, 6530)
        job = self.a.call(lambda: self.a.c.shared_npc.encounter.combat_active)
        self.assertTrue(job['payload']['quotes'])
        self.assertTrue(all(q['damage_plan']['damage'] == 0 and
            any(hit['hit'] for hit in q['damage_plan']['hits']) for q in job['payload']['quotes']))
        commit = self.a.store._commit

        def armor(state):
            commit(state)
            if job['status'] == 'target_committing':
                self.a.c.dungeon.boss['superarmor'] = True

        with patch.object(self.a.store, '_commit', side_effect=armor):
            self.record(self.a, self.a.pump())
        self.flush(4)
        boss = self.a.dungeon_state()['boss']
        self.assertEqual(boss['hp'], hp)
        self.assertAlmostEqual(boss[key], self.now + seconds)

    def test_floor_daofa_with_new_armor_still_installs_reduction(self):
        self.floor(18101001, 'career_longzhu_until', 6)

    def test_floor_daosheng_with_new_armor_still_installs_block_denial(self):
        self.floor(18105001, 'cannot_block_until', 3)

    def owner_lifetime(self, root, key, seconds):
        from static.world_mobs.test_world_mob_runtime import request
        self.ready(root)
        if root == 18105001:
            self.select_knack(18105100, owner=self.a)
        commit = self.a.store._commit
        installed = []

        def slow(state):
            job = self.a.c.shared_npc.encounter.combat_active
            if job is not None and job['status'] == 'target_committing':
                self.now += .8
                self.a.sample()
                installed.append(self.now)
            commit(state)

        raw = request(root, 6540, self.actor, actor=self.a.e.actor, direction=3.141592653589793)
        with patch.object(self.a.store, '_commit', side_effect=slow):
            self.record(self.a, self.a.dispatch(raw))
            self.assertTrue(self.a.call(lambda: self.a.e.last_result['accepted']))
            self.advance(.7)
            self.flush(5)
        self.assertEqual(len(installed), 1)
        self.assertAlmostEqual(self.a.dungeon_state()['boss'][key], installed[0] + seconds)
        hp = self.a.dungeon_state()['boss']['hp']
        self.record(self.a, self.a.dispatch(raw))
        self.flush(4)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'], hp)
        self.assertAlmostEqual(self.a.dungeon_state()['boss'][key], installed[0] + seconds)

    def test_owner_daofa_slow_store_does_not_double_install_during_source_merge(self):
        self.owner_lifetime(18101001, 'career_longzhu_until', 6)

    def test_owner_daosheng_slow_store_does_not_double_install_during_source_merge(self):
        self.owner_lifetime(18105001, 'cannot_block_until', 3)

    def test_dead_target_does_not_install_new_hit_debuff(self):
        from native_longshou_party_combat import apply_npc_patch
        self.ready(18101001)
        self.prepare_skill_hit(18101001, 6550)
        job = self.a.call(lambda: self.a.c.shared_npc.encounter.combat_active)
        _, proposal = job['payload']['patches'][0]
        dead = copy.deepcopy(job['npc'])
        dead['hp'] = (0, dead['hp'][1])
        after, packet = apply_npc_patch(dead, job['npc'], proposal, self.now + 1)
        self.assertEqual(after['hp'][0], 0)
        self.assertNotIn('career_longzhu_until', after)
        self.assertNotIn('career_zhenwu_debuffs', after)
        self.assertIsNone(packet)
        self.flush(4)

    def test_profile_refresh_keeps_receiver_deadline(self):
        self.ready(18105001)
        self.prepare_skill_hit(18105001, 6560)
        self.flush(4)
        until = self.a.dungeon_state()['boss']['cannot_block_until']
        self.select_knack(18105200)
        self.flush(4)
        self.assertEqual(self.a.dungeon_state()['boss']['cannot_block_until'], until)


class SharedLiyuanDebuffLifetimeTests(unittest.TestCase):
    def commit_control(self, delay, *, immune=False):
        h = shared_fixture.SharedLiyuanTests()
        h.setUp()
        self.addCleanup(h.doCleanups)
        h.cast_liyuan(6570)
        area = h.b.call(lambda: copy.deepcopy(h.b.e.state['career_semantics']['0']['statuses']['liyuan_area']))
        commit = h.a.store._commit
        installed = []

        def slow(state):
            job = h.a.c.shared_npc.encounter.combat_active
            if job is not None and job['status'] == 'target_committing':
                self.assertNotIn('career_longzhu_until', h.a.c.dungeon.boss)
                h.now += delay
                h.a.sample()
                commit(state)
                if immune:
                    h.a.c.dungeon.boss['control_immune'] = True
                installed.append(h.now)
            else:
                commit(state)

        with patch.object(h.a.store, '_commit', side_effect=slow):
            h.record(h.a, h.a.pump())
        h.b.call(h.b.sample)
        self.assertEqual(len(installed), 1)
        return h, area, installed[0]

    def test_delayed_control_keeps_original_array_deadline_and_full_reduction(self):
        h, area, installed = self.commit_control(.8)
        boss = h.a.dungeon_state()['boss']
        self.assertEqual(boss['career_control_until'], area['until'])
        self.assertAlmostEqual(boss['career_longzhu_until'], installed + 6)
        self.assertEqual(h.a.call(lambda: h.a.c.dungeon._npc().stats.external_defense), 728.)
        h.flush(4)
        self.assertEqual(h.a.dungeon_state()['boss']['career_longzhu_until'], installed + 6)

    def test_control_expired_during_store_does_not_grant_reduction(self):
        h, area, installed = self.commit_control(5)
        self.assertGreater(installed, area['until'])
        boss = h.a.dungeon_state()['boss']
        self.assertNotIn('career_control_until', boss)
        self.assertNotIn('career_longzhu_until', boss)
        self.assertEqual(h.a.call(lambda: h.a.c.dungeon._npc().stats.external_defense), 800.)
        h.flush(4)

    def test_immunity_gained_during_store_rejects_control_and_reduction(self):
        h, _, _ = self.commit_control(.8, immune=True)
        boss = h.a.dungeon_state()['boss']
        self.assertNotIn('career_control_until', boss)
        self.assertNotIn('career_longzhu_until', boss)
        h.flush(4)


class SharedGuixuanDebuffLifetimeTests(unittest.TestCase):
    def test_delayed_actual_waves_refresh_one_six_second_reduction(self):
        h = shared_fixture.SharedGuixuanTests()
        h.setUp()
        self.addCleanup(h.doCleanups)
        h.guixuan(6580)
        commit = h.a.store._commit
        installed = []

        def slow(state):
            job = h.a.c.shared_npc.encounter.combat_active
            affected = (job is not None and job['status'] == 'target_committing' and
                any(node.get('career_zhenwu_debuffs', {}).get('longzhu') == 6
                    for _, node in job['payload']['patches']))
            if affected and not installed:
                h.now += .8
                h.a.sample()
            commit(state)
            if affected:
                installed.append(h.now)

        with patch.object(h.a.store, '_commit', side_effect=slow):
            h.advance(5.5)
            h.flush(5)
        self.assertEqual(len(installed), 4)
        h.waves(6580)
        boss = h.a.dungeon_state()['boss']
        self.assertAlmostEqual(boss['career_longzhu_until'], installed[-1] + 6)
        self.assertEqual(h.a.call(lambda: h.a.c.dungeon._npc().stats.external_defense), 728.)
        h.advance(boss['career_longzhu_until'] - h.now)
        self.assertEqual(h.a.call(lambda: h.a.c.dungeon._npc().stats.external_defense), 800.)


if __name__ == '__main__':
    unittest.main(verbosity=2)
