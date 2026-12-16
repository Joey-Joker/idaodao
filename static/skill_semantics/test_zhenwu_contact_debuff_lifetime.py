"""离渊真实控制与玩家真实受击的珑铸安装时点。"""
import copy
import unittest
from unittest.mock import patch

from static.skill_semantics import test_zhenwu_control_channel as controls
from static.skill_semantics import test_player_combat_dafa as dafa
from static.skill_semantics import test_zhenwu_attack_contract as attacks
from static.skill_semantics import test_player_combat_guixuan as guixuan
from static.world_mobs.test_world_mob_runtime import request


class LocalLiyuanDebuffLifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        controls.ControlChannelTests.setUpClass()
        cls.profiles = controls.ControlChannelTests.profiles

    ready = controls.ControlChannelTests.ready
    cast = controls.ControlChannelTests.cast

    def delayed_control(self, private, delay):
        f, w, e = self.ready(private=private)
        if private:
            actor = w.boss['actor']
        else:
            actor = sorted(w.state['mobs'])[0]
            origin = tuple(f.f.terrain.pos)
            for node in w.state['mobs'].values():
                node['physical_position'] = (origin[0] + 100, *origin[1:])
        commit = w.store._commit
        committed = []

        def slow(draft):
            if not committed:
                if private:
                    f.clock.advance(delay)
                else:
                    f.f.clock.now += delay
                commit(draft)
                committed.append(e.clock())
            else:
                commit(draft)

        with patch.object(w.store, '_commit', side_effect=slow):
            self.cast(f, w, e, 18106001, 6630)
        self.assertEqual(len(committed), 1)
        area = e.state['career_semantics']['0']['statuses']['liyuan_area']
        lease = e.state['status']['career_effect_leases'].get(str(actor) + ':zhenwu.longzhu.external_defense')
        if delay < 4:
            self.assertIsNotNone(lease)
            self.assertAlmostEqual(lease['until'], committed[0] + 6)
            self.assertEqual(e.state['status']['career_controls'][str(actor)]['until'], area['until'])
        else:
            self.assertGreater(committed[0], area['until'])
            self.assertFalse(e.controlled(actor))
            self.assertIsNone(lease)

    def test_private_slow_control_preserves_full_six_second_reduction(self):
        self.delayed_control(True, .8)

    def test_world_slow_control_preserves_full_six_second_reduction(self):
        self.delayed_control(False, .8)

    def test_private_expired_control_does_not_install_new_reduction(self):
        self.delayed_control(True, 5)

    def test_world_expired_control_does_not_install_new_reduction(self):
        self.delayed_control(False, 5)

    def test_expired_liyuan_preserves_prior_committed_daofa_reduction(self):
        f, w, e = self.ready(private=True)
        f.route(18101001, 6631)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        attacks.ZhenwuAttackContractTests.settle(self, f, w, e)
        tag = str(w.boss['actor']) + ':zhenwu.longzhu.external_defense'
        previous = copy.deepcopy(e.state['status']['career_effect_leases'][tag])
        commit = w.store._commit
        committed = []

        def slow(draft):
            if not committed:
                f.clock.advance(5)
                committed.append(f.clock())
            commit(draft)

        with patch.object(w.store, '_commit', side_effect=slow):
            self.cast(f, w, e, 18106001, 6632)
        self.assertLess(f.clock(), previous['until'])
        self.assertEqual(e.state['status']['career_effect_leases'][tag], previous)


class PlayerLongzhuLifetimeTests(unittest.TestCase):
    def delayed_hit(self, delay):
        h = dafa.DafaTests()
        h.setUp()
        self.addCleanup(h.doCleanups)
        x = h.x
        hp = x.b.state()['hp'][0]
        commit = x.b.store._commit
        committed = []

        def slow(draft):
            if draft.powers[0][0] < hp and not committed:
                x.now += delay
                commit(draft)
                committed.append(x.now)
            else:
                commit(draft)

        with patch.object(x.b.store, '_commit', side_effect=slow):
            x.a.dispatch(request(18101001, 6640, x.b.e.actor, actor=x.a.e.actor, direction=0.))
            x.advance(.81)
            x.flush(3)
        self.assertEqual(len(committed), 1)
        job, = x.service.transfers.jobs.values()
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
        lease = x.b.state()['entry']['status']['career_effect_leases'][str(x.b.e.actor) + ':zhenwu.longzhu.external_defense']
        self.assertAlmostEqual(lease['until'], committed[0] + 6)
        return h, x, lease

    def test_player_slow_receiver_store_preserves_six_seconds(self):
        self.delayed_hit(.8)

    def test_player_store_longer_than_debuff_preserves_six_seconds(self):
        self.delayed_hit(6.5)

    def test_player_late_attack_uses_reduction_then_expires_without_replay_refresh(self):
        import native_player_combat_damage as damage
        h, x, lease = self.delayed_hit(.8)
        tag = str(x.b.e.actor) + ':zhenwu.longzhu.external_defense'
        base, _ = h.defense()
        x.advance(.2)
        x.a.dispatch(request(18101001, 6640, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(3)
        self.assertEqual(x.b.state()['entry']['status']['career_effect_leases'][tag], lease)
        x.advance(lease['until'] - x.now - 1)
        x.flush(2)
        observed = []
        quote = damage.quote

        def record(*args, **kwargs):
            result = quote(*args, **kwargs)
            observed.append((args[4].stats.external_defense, result, x.now))
            return result

        with patch.object(damage, 'quote', side_effect=record):
            x.cast(6641)
            accepted = x.a.call(lambda: x.a.e.last_result)
            self.assertTrue(accepted['accepted'], x.a.events[-8:])
            self.assertEqual((accepted['spell'], accepted['flow']), (18108001, 6641))
            x.advance(.9)
            x.flush(3)
        self.assertEqual(len(observed), 1, (x.a.events[-8:], x.b.events[-8:]))
        defense, result, at = observed[0]
        self.assertGreater(at, lease['until'] - .8)
        self.assertLess(x.now, lease['until'])
        # 实际受击还包含受方已有阳层数的执象外防，减防应与其共同生效。
        yang = x.b.state()['powers'][10][0]
        self.assertAlmostEqual(defense, base * .91 * (1 + .05 * yang))
        self.assertAlmostEqual(h.defense()[1], base * .91)
        self.assertGreater(result['damage'], 0)
        self.assertEqual(x.b.state()['entry']['status']['career_effect_leases'][tag], lease)
        x.now = lease['until']
        self.assertEqual(h.defense(), (base, base))

    def test_guixuan_player_waves_refresh_single_six_second_reduction(self):
        h = guixuan.GuixuanTests()
        h.setUp()
        self.addCleanup(h.doCleanups)
        x = h.x
        hp = [x.b.state()['hp'][0]]
        commit = x.b.store._commit
        committed = []

        def slow(draft):
            hit = draft.powers[0][0] < hp[0]
            if hit and not committed:
                x.now += .8
            commit(draft)
            if hit:
                hp[0] = draft.powers[0][0]
                committed.append(x.now)

        with patch.object(x.b.store, '_commit', side_effect=slow):
            jobs = h.cast()
        self.assertEqual(len(jobs), 4)
        self.assertEqual(len(committed), 4)
        self.assertTrue(all(job.target_committed and job.ack.accepted and job.ack.value['hit'] for job in jobs))
        tag = str(x.b.e.actor) + ':zhenwu.longzhu.external_defense'
        lease = x.b.state()['entry']['status']['career_effect_leases'][tag]
        self.assertAlmostEqual(lease['until'], committed[-1] + 6)
        self.assertEqual(lease['modifiers'], {'external_defense_multiplier': .91})


if __name__ == '__main__':
    unittest.main()
