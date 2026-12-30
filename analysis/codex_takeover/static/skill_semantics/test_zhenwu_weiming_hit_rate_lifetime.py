"""微明实际命中提交后，珑铸命中增益应保持完整两秒。"""
import copy
import unittest
from unittest.mock import patch

from native_career_effects import modify_combatant
from native_dungeon_damage import player_from_profile
from static.skill_semantics import test_career_driver_parent as fixture
from static.skill_semantics.test_longshou_party_entry import LongshouPartyCase
from static.skill_semantics.test_longshou_party_combat import ThreatProtocol, skill_request


class WeimingHitRateLifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.DriverParentTests.setUpClass()
        cls.profile = fixture.DriverParentTests.profile

    ready = fixture.DriverParentTests.ready

    def test_actual_body_hit_keeps_two_seconds_after_successful_slow_store(self):
        for delay in (.8, 2.5):
            with self.subTest(save_seconds=delay):
                f, owner, entry = self.ready()
                f.route(18103001, 6801)
                self.assertTrue(entry.last_result['accepted'], entry.last_result)
                f.clock.advance(max(.001, entry.pending['next_at'] - f.clock() + .00001))
                raw = f.skills.poll_replies()
                hp = owner.boss['hp'][0]
                commit = f.store._commit
                installed = []

                def slow_commit(draft):
                    if draft.travel['instance']['hp'][str(owner.boss['actor'])][0] < hp:
                        f.clock.advance(delay)
                        installed.append(f.clock())
                    return commit(draft)

                with patch.object(f.store, '_commit', side_effect=slow_commit):
                    owner.accepted(raw)
                self.assertEqual(len(installed), 1, f.events[-8:])
                self.assertLess(owner.boss['hp'][0], hp)
                tag = f'{entry.actor}:18103001:longzhu.hit_rate'
                lease = entry.state['status']['career_effect_leases'][tag]
                self.assertAlmostEqual(lease['until'], installed[0] + 2,
                                       msg='成功保存耗时扣除了微明命中增益的有效期')
                before = copy.deepcopy((entry.state, owner.boss, f.effect.powers))
                owner.accepted(raw)
                self.assertEqual((entry.state, owner.boss, f.effect.powers), before)
                caster = player_from_profile(entry.profile, entry.actor, position=f.f.terrain.point)
                f.clock.now = installed[0] + 1.999
                self.assertAlmostEqual(modify_combatant(entry, caster).stats.hit_rate,
                                       caster.stats.hit_rate + .09)
                f.clock.now = installed[0] + 2
                self.assertEqual(modify_combatant(entry, caster).stats.hit_rate, caster.stats.hit_rate)
                self.doCleanups()

    def test_failed_refresh_keeps_old_bonus_then_slow_retry_starts_once(self):
        from static.skill_semantics.test_zhenwu_attack_contract import ZhenwuAttackContractTests

        f, owner, entry = self.ready()
        f.route(18103001, 6802)
        ZhenwuAttackContractTests.settle(self, f, owner, entry)
        tag = f'{entry.actor}:18103001:longzhu.hit_rate'
        old = copy.deepcopy(entry.state['status']['career_effect_leases'][tag])
        f.route(18103001, 6803)
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        f.clock.advance(max(.001, entry.pending['next_at'] - f.clock() + .00001))
        raw = f.skills.poll_replies()
        before = copy.deepcopy((entry.state, owner.boss, f.effect.powers))
        disk = f.store.path.read_bytes()
        with patch.object(f.store, '_commit', side_effect=OSError('微明命中增益保存失败')) as writes:
            owner.accepted(raw)
        self.assertEqual(writes.call_count, 1)
        self.assertEqual((entry.state, owner.boss, f.effect.powers), before)
        self.assertEqual(f.store.path.read_bytes(), disk)
        self.assertEqual(entry.state['status']['career_effect_leases'][tag], old)
        hp = owner.boss['hp'][0]
        f.clock.advance(.3)
        commit = f.store._commit
        installed = []

        def slow_commit(draft):
            if draft.travel['instance']['hp'][str(owner.boss['actor'])][0] < hp:
                f.clock.advance(.8)
                installed.append(f.clock())
            return commit(draft)

        with patch.object(f.store, '_commit', side_effect=slow_commit):
            owner.accepted(f.skills.poll_replies())
        self.assertEqual(len(installed), 1, f.events[-8:])
        self.assertLess(owner.boss['hp'][0], hp)
        lease = entry.state['status']['career_effect_leases'][tag]
        self.assertAlmostEqual(lease['until'], installed[0] + 2)
        caster = player_from_profile(entry.profile, entry.actor, position=f.f.terrain.point)
        self.assertAlmostEqual(modify_combatant(entry, caster).stats.hit_rate, caster.stats.hit_rate + .09)
        before = copy.deepcopy((entry.state, owner.boss, f.effect.powers))
        owner.accepted(raw)
        self.assertEqual((entry.state, owner.boss, f.effect.powers), before)


class WorldWeimingHitRateLifetimeTests(unittest.TestCase):
    def test_actual_world_mob_hit_starts_two_seconds_after_store(self):
        import native_career_phase_bridge as phase
        from static.skill_semantics.test_player_combat_weiming import PlayerWeimingTests
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
        from static.world_mobs.test_world_mob_runtime import request

        x = self.x = PlayerWeimingTests()
        x.setUp()
        self.addCleanup(x.doCleanups)
        target = WujiAreaTests.spawn(self, ((x.a.x + 150, 3000),), hp=1000000)['1']
        x.flush(2)
        hp = x.a.state()['mobs']['mobs'][target]['hp'][0]
        x.a.dispatch(request(18103001, 6804, target, actor=x.a.e.actor, direction=0.))
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']), x.a.events[-8:])
        quote = phase.quote_player
        commit = x.a.store._commit
        quoted = []
        installed = []

        def record_quote(*args, **kwargs):
            result = quote(*args, **kwargs)
            quoted.append(result)
            return result

        def slow_commit(draft):
            if quoted and not installed:
                x.now += .8
                installed.append(x.now)
            return commit(draft)

        with patch.object(phase, 'quote_player', side_effect=record_quote), \
                patch.object(x.a.store, '_commit', side_effect=slow_commit):
            for _ in range(12):
                x.ground()
                x.flush(2)
                if installed:
                    break
                x.advance(.1)
        self.assertEqual(len(installed), 1, x.a.events[-10:])
        self.assertEqual(len(quoted), 1)
        self.assertTrue(quoted[0]['hits'][0]['hit'])
        self.assertLess(x.a.state()['mobs']['mobs'][target]['hp'][0], hp)
        tag = f'{x.a.e.actor}:18103001:longzhu.hit_rate'
        lease = x.a.state()['entry']['status']['career_effect_leases'][tag]
        self.assertAlmostEqual(lease['until'], installed[0] + 2)


class SoloWeimingCoattackLifetimeTests(ThreatProtocol, LongshouPartyCase):
    def test_original_empowered_shadow_refreshes_two_seconds_after_slow_store(self):
        from math import pi
        from native_zhenwu_weiming_coattack import KEY
        from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request

        owner = self.a
        self.enter(owner)
        self.flush(4)

        def ready():
            runtime = owner.c.dungeon
            self.assertIsNone(runtime.shared_npc)
            runtime.boss.update(next_move=float('inf'), next_attack=float('inf'))
            owner.effect.powers[10] = (3, 3)
            return runtime.boss['actor'], runtime.boss['physical']

        target, (x, y, _, layer) = owner.call(ready)
        actor = owner.e.actor
        self.record(owner, owner.at(x + 150, y, layer))
        self.flush(3)
        self.record(owner, owner.dispatch(arm_request(6810, target, actor)))
        self.advance(1.1)
        self.flush(3)
        raw = skill_request(18104001, 6811, target, actor=actor, direction=pi)
        self.record(owner, owner.dispatch(raw))
        self.assertTrue(owner.call(lambda: owner.e.last_result['accepted']), owner.events[-8:])
        for _ in range(8):
            self.advance(.1)
            self.flush(3)
            jobs = owner.call(lambda: copy.deepcopy(owner.e.state['status'].get(KEY, {})))
            if jobs:
                break
        self.assertEqual(len(jobs), 1, owner.events[-10:])
        tag = f'{actor}:18103001:longzhu.hit_rate'
        old = owner.call(lambda: copy.deepcopy(owner.e.state['status']['career_effect_leases'][tag]))
        self.now = max(self.now, next(iter(jobs.values()))) + .001
        owner.call(owner.sample)
        hp = owner.dungeon_state()['boss']['hp'][0]
        commit = owner.store._commit
        installed = []

        def slow_commit(draft):
            if draft.travel['instance']['hp'][str(target)][0] < hp:
                self.now += .8
                installed.append(self.now)
            return commit(draft)

        with patch.object(owner.store, '_commit', side_effect=slow_commit):
            self.record(owner, owner.pump())
        self.assertEqual(len(installed), 1, owner.events[-10:])
        self.assertLess(owner.dungeon_state()['boss']['hp'][0], hp)
        current = owner.call(lambda: copy.deepcopy(owner.e.state['status']['career_effect_leases'][tag]))
        self.assertAlmostEqual(current['until'], installed[0] + 2)
        self.assertGreater(current['until'], old['until'])
        self.assertFalse(owner.call(lambda: owner.e.state['status'].get(KEY)))


if __name__ == '__main__':
    unittest.main()
