"""笑红尘原玩家输入、同源地形、受方饮血及存档重试。"""
import copy
import unittest
from unittest.mock import patch

from native_shendao_mechanics import XIAO as ROOT, FENGHUO
from skill_support import build_cast_failure
from static.skill_semantics import test_player_combat_session as session
from static.skill_semantics import test_player_combat_weiming as weiming
from static.world_mobs.test_world_mob_runtime import request


class XiaoPlayerTests(unittest.TestCase):
    def ready(self, *, group=None, health=800000, distance=600, hongchen=False, accurate=True, duel=True):
        x = session.PlayerCombatSessionTests()
        x.setUp(careers=(8, 0), resource9=(13, None))
        self.addCleanup(x.doCleanups)
        a, b = x.a, x.b

        def source():
            from native_career_enhancements import enhance_profile
            from native_knack_effects import expand_groups
            profile = copy.deepcopy(a.c.profile)
            old = expand_groups(profile['_knack_deco_groups'])
            profile['_knack_deco_groups'] = [group] if group else []
            profile['deco_ids'] = sorted(set(profile['deco_ids']) - set(old)
                                        | set(expand_groups(profile['_knack_deco_groups'])))
            if '_shenbing_entry' in profile:
                profile['_shenbing_entry']['union'] = list(profile['deco_ids'])
            profile['fight'][37] = 100000 if accurate else 0
            profile = enhance_profile(profile)
            a.c.profile = profile
            a.c.active[0].update_profile(profile)
            a.effect.powers[9] = (13, 100)

        a.call(source)
        if duel:
            x.duel()
        else:
            x.declare_public_war()

        def target():
            profile = copy.deepcopy(b.c.profile)
            profile['fight'][0] = profile['powers'][0] = 1000000
            packets = b.c.sync_shenbing_profile(profile)
            draft = copy.deepcopy(b.store.state)
            draft.powers[0] = (health, 1000000)
            b.store._commit(draft)
            b.effect.powers.update({0: (health, 1000000), 3: (100000, 100000)})
            return packets

        for packet in b.call(target):
            b.send(packet)
        b.x, b.y = a.x + distance, a.y
        b.call(b.sample)
        if hongchen:
            def arm():
                a.e.state['career_semantics']['8']['statuses']['hongchen'] = dict(until=x.now + 3, source=19106001)
            a.call(arm)
        x.flush(3)
        return x

    def cast(self, x, flow=6301):
        raw = request(ROOT, flow, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        packets = x.a.dispatch(raw)
        self.assertNotIn(build_cast_failure(ROOT, flow), packets, x.a.events[-12:])
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']), x.a.events[-12:])
        return raw

    def submit(self, x, flow=6301):
        raw = self.cast(x, flow)
        for _ in range(20):
            weiming.PlayerWeimingTests.ground(x)
            x.a.pump()
            jobs = self.jobs(x, flow)
            if jobs:
                return raw, jobs[0]
            x.now += .1
            x.a.call(x.a.sample)
            x.b.call(x.b.sample)
        self.fail(('笑红尘未提交', x.a.events[-12:]))

    def jobs(self, x, flow):
        return [job for job in x.service.transfers.jobs.values()
                if job.request.key.startswith(f'player:{ROOT}:{flow}:')]

    def settle(self, x, flow=6301):
        for _ in range(20):
            weiming.PlayerWeimingTests.ground(x)
            x.flush(3)
            jobs = self.jobs(x, flow)
            if jobs and jobs[0].status == 'settled':
                self.assertTrue(jobs[0].target_committed and jobs[0].ack.accepted, jobs[0].ack)
                return jobs[0]
            x.advance(.1)
        self.fail(('笑红尘未完成', [(j.status, j.error, j.ack) for j in self.jobs(x, flow)],
                   x.a.events[-12:], x.b.events[-12:]))

    def test_original_player_input_waits_for_ground_and_hits_once(self):
        x = self.ready()
        before = x.b.state()['hp']
        raw = self.cast(x)
        x.advance(.7)
        self.assertFalse(self.jobs(x, 6301))
        self.assertEqual(x.b.state()['hp'], before)
        job = self.settle(x)
        plan = job.ack.value['plan']
        self.assertTrue(plan['hits'][0]['hit'])
        self.assertEqual(x.b.state()['hp'][0], before[0] - plan['damage'])
        self.assertEqual(x.a.state()['powers'][9], (13, 100))
        motion = x.a.state()['entry']['status']['career_motion_issued']
        self.assertEqual(motion['root'], ROOT)
        self.assertFalse(motion['arrival_verified'])
        after = x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.b.state()['hp'], after)

    def test_qisha_player_keeps_daoyi_and_original_damage(self):
        results = []
        for group in (None, 19107200):
            x = self.ready(group=group)
            self.cast(x)
            job = self.settle(x)
            self.assertEqual(x.a.state()['powers'][9], (13, 100))
            self.assertEqual(job.ack.value['source_modifiers']['damage_factor'], 1)
            results.append(job.ack.value['plan']['damage'])
            self.doCleanups()
        self.assertGreater(results[0], 0)
        self.assertEqual(results[0], results[1])

    def test_drinking_threshold_and_pojun_reset_windfire_once(self):
        for health, factor in ((200001, 1), (200000, 2)):
            x = self.ready(group=19107300, health=health)
            x.a.call(lambda: x.a.c.world_mobs.cooldowns.update({FENGHUO: x.now + 30}))
            raw = self.cast(x)
            job = self.settle(x)
            result = job.ack.value
            self.assertEqual(result['source_modifiers']['damage_factor'], factor)
            self.assertEqual(x.a.state()['powers'][9], (13, 100))
            if factor == 2:
                self.assertTrue(result['plan']['hits'][0]['critical'])
                self.assertLessEqual(x.a.state()['cooldowns'].get(FENGHUO, 0), x.now)
                x.a.call(lambda: x.a.c.world_mobs.cooldowns.update({FENGHUO: x.now + 30}))
                cooldown = x.a.state()['cooldowns'][FENGHUO]
                x.a.dispatch(raw)
                x.flush(3)
                self.assertEqual(x.a.state()['cooldowns'][FENGHUO], cooldown)
            else:
                self.assertGreater(x.a.state()['cooldowns'][FENGHUO], x.now)
                self.assertLess(result['plan']['hits'][0]['crit_chance'], 1)
            self.doCleanups()

    def test_wuqu_range_dingli_and_hongchen_suppression(self):
        x = self.ready(group=19107100, distance=1300, hongchen=True)
        self.cast(x)
        job = self.settle(x)
        result = job.ack.value
        self.assertEqual(result['source_modifiers']['dingli_factor'], 1.55)
        row = x.b.state()['entry']['status']['career_controls'][str(x.b.e.actor)]
        self.assertEqual(row['control'], 'suppression')
        self.assertAlmostEqual(row['until'], result['plan']['quoted_at'] + 2)
        self.assertEqual(job.request.payload['source']['caster']['skill_catalog']['nodes'][str(ROOT)]['selection']['distanceMax'], 1300)
        x.advance(2.01)
        from native_player_combat_control import controlled
        self.assertFalse(x.b.call(lambda: controlled(x.b.e, state=x.b.e.state, scope=x.b.e.scope, now=x.now)))

    def test_range_rejection_precedes_payment(self):
        for group, hongchen, maximum in ((None, False, 600), (19107100, False, 800), (19107100, True, 1300)):
            x = self.ready(group=group, hongchen=hongchen, distance=maximum + 1)
            powers = x.a.state()['powers']
            cooldowns = x.a.state()['cooldowns']
            packets = x.a.dispatch(request(ROOT, 6312, x.b.e.actor, actor=x.a.e.actor))
            self.assertIn(build_cast_failure(ROOT, 6312), packets)
            self.assertEqual(x.a.state()['powers'], powers)
            self.assertEqual(x.a.state()['cooldowns'], cooldowns)
            self.assertFalse(self.jobs(x, 6312))
            self.doCleanups()

    def test_miss_has_no_hongchen_control_or_pojun_reset(self):
        x = self.ready(group=19107300, health=200000, hongchen=True, accurate=False)
        x.a.call(lambda: x.a.c.world_mobs.cooldowns.update({FENGHUO: x.now + 30}))
        before = x.b.state()['hp']
        self.cast(x)
        job = self.settle(x)
        self.assertFalse(job.ack.value['plan']['hits'][0]['hit'])
        self.assertEqual(x.b.state()['hp'], before)
        self.assertGreater(x.a.state()['cooldowns'][FENGHUO], x.now)
        self.assertNotIn(str(x.b.e.actor), x.b.state()['entry']['status'].get('career_controls', {}))

    def test_superarmor_resists_hongchen_but_keeps_damage(self):
        x = self.ready(hongchen=True)
        def armor():
            x.b.e.state['status'].setdefault('career_effect_leases', {})['xiao_test_armor'] = dict(
                target=x.b.e.actor, until=x.now + 30, scope=x.b.e.scope, kind='superarmor', modifiers={})
        x.b.call(armor)
        x.flush(2)
        before = x.b.state()['hp'][0]
        self.cast(x)
        job = self.settle(x)
        self.assertTrue(job.ack.value['hit'])
        self.assertLess(x.b.state()['hp'][0], before)
        self.assertNotIn(str(x.b.e.actor), x.b.state()['entry']['status'].get('career_controls', {}))

    def test_cast_save_failure_can_retry_original_input(self):
        x = self.ready(group=19107200)
        before = x.a.state()
        health = x.b.state()['hp']
        raw = request(ROOT, 6320, x.b.e.actor, actor=x.a.e.actor)
        with patch.object(x.a.store, '_commit', side_effect=OSError('笑红尘起手写盘失败')) as save:
            x.a.dispatch(raw)
            save.assert_called_once()
            self.assertEqual(x.a.state()['powers'][9], before['powers'][9])
            self.assertEqual(x.a.state()['cooldowns'], before['cooldowns'])
            self.assertEqual(x.b.state()['hp'], health)
        self.cast(x, 6320)
        self.settle(x, 6320)
        self.assertEqual(x.a.state()['powers'][9], (13, 100))

    def test_receiver_save_failure_retries_one_damage_and_control(self):
        x = self.ready(group=19107300, health=200000, hongchen=True)
        x.a.call(lambda: x.a.c.world_mobs.cooldowns.update({FENGHUO: x.now + 30}))
        before = x.b.state()['hp']
        raw = self.cast(x)
        with patch.object(x.b.store, '_commit', side_effect=OSError('笑红尘受方写盘失败')) as save:
            for _ in range(10):
                weiming.PlayerWeimingTests.ground(x)
                x.flush(3)
                if save.called:
                    break
                x.advance(.1)
            save.assert_called()
            self.assertEqual(x.b.state()['hp'], before)
            self.assertNotIn(str(x.b.e.actor), x.b.state()['entry']['status'].get('career_controls', {}))
            self.assertGreater(x.a.state()['cooldowns'][FENGHUO], x.now)
        x.advance(.3)
        job = self.settle(x)
        self.assertEqual(x.b.state()['hp'][0], before[0] - job.ack.value['plan']['damage'])
        self.assertLessEqual(x.a.state()['cooldowns'].get(FENGHUO, 0), x.now)
        state = x.b.state()
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.b.state()['hp'], state['hp'])
        self.assertEqual(x.b.state()['entry']['status']['career_controls'], state['entry']['status']['career_controls'])

    def test_source_ack_preparation_failure_keeps_target_and_retries_reset(self):
        x = self.ready(group=19107300, health=200000, hongchen=True)
        x.a.call(lambda: x.a.c.world_mobs.cooldowns.update({FENGHUO: x.now + 30}))
        before = x.b.state()['hp'][0]
        raw, job = self.submit(x)
        x.b.pump()
        self.assertTrue(job.target_committed and job.ack.accepted)
        tx = x.a.c.player_combat.tx
        with patch.object(tx, 'prepare_source', side_effect=OSError('笑红尘源回执准备失败')) as prepare:
            with self.assertRaisesRegex(OSError, '源回执准备失败'):
                x.a.call(tx.poll)
            prepare.assert_called_once()
            self.assertEqual(job.status, 'acknowledged')
            self.assertEqual(x.b.state()['hp'][0], before - job.ack.value['plan']['damage'])
            self.assertGreater(x.a.state()['cooldowns'][FENGHUO], x.now)
        committed = x.b.state()
        self.settle(x)
        self.assertLessEqual(x.a.state()['cooldowns'].get(FENGHUO, 0), x.now)
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.b.state()['hp'], committed['hp'])
        self.assertEqual(x.b.state()['entry']['status']['career_controls'], committed['entry']['status']['career_controls'])

    def test_receiver_requotes_drinking_from_current_health(self):
        for initial, current, factor in ((200001, 200000, 2), (200000, 200001, 1)):
            x = self.ready(group=19107300, health=initial)
            x.a.call(lambda: x.a.c.world_mobs.cooldowns.update({FENGHUO: x.now + 30}))
            _, job = self.submit(x)
            self.assertFalse(job.target_committed)
            def change_health():
                draft = copy.deepcopy(x.b.store.state)
                draft.powers[0] = (current, 1000000)
                x.b.store._commit(draft)
                x.b.effect.powers[0] = draft.powers[0]
            x.b.call(change_health)
            result = self.settle(x).ack.value
            self.assertEqual(result['plan']['expected_hp'], (current, 1000000))
            self.assertEqual(result['source_modifiers']['damage_factor'], factor)
            self.assertEqual(x.a.state()['cooldowns'].get(FENGHUO, 0) <= x.now, factor == 2)
            self.doCleanups()

    def test_duel_defeat_has_no_elite_rewards_or_self_cooldown_reset(self):
        x = self.ready(group=19107200, health=1)
        before = x.a.state()['hp']
        self.cast(x)
        job = self.settle(x)
        self.assertTrue(job.ack.value['plan']['duel_defeat'])
        self.assertEqual(x.b.state()['hp'][0], 1)
        self.assertEqual(x.a.state()['hp'], before)
        self.assertEqual(x.a.state()['powers'][9], (13, 100))
        self.assertGreater(x.a.state()['cooldowns'][ROOT], x.now)

    def test_public_war_player_uses_qisha_exclusion_and_single_hit(self):
        x = self.ready(group=19107200, duel=False)
        before = x.b.state()['hp'][0]
        self.cast(x)
        job = self.settle(x)
        self.assertFalse(job.ack.value['plan']['duel_defeat'])
        self.assertEqual(job.ack.value['source_modifiers']['damage_factor'], 1)
        self.assertEqual(x.a.state()['powers'][9], (13, 100))
        self.assertEqual(x.b.state()['hp'][0], before - job.ack.value['plan']['damage'])


if __name__ == '__main__':
    unittest.main()
