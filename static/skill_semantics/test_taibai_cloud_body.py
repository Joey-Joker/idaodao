"""太白四招云体通过实际施放、临时存档和原生腾空样本验证。"""
import copy
from functools import partial
import unittest
from unittest.mock import patch

from native_taibai_mechanics import TIANFENG, CANGLONG, FEIYAN, FENGLEI
from static.skill_semantics import test_taibai_current_description as description
from static.skill_semantics import test_shendao_cloud_body as cloud_fixture
from static.skill_semantics import test_native_air_fact as air_fixture
from static.skill_semantics import test_player_combat_taibai_canglong as canglong_fixture
from static.skill_semantics import test_player_combat_taibai_tianfeng as tianfeng_fixture
from static.skill_semantics import test_player_combat_taibai_feiyan as feiyan_fixture
from static.skill_semantics import test_player_combat_taibai_fenglei as fenglei_fixture
from static.world_mobs.test_world_mob_runtime import request

ROOTS = (TIANFENG, CANGLONG, FEIYAN, FENGLEI)


class TaibaiCloudBodyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        description.CurrentDescriptionTests.setUpClass()
        cls.profiles = description.CurrentDescriptionTests.profiles

    def ready(self):
        return description.CurrentDescriptionTests.ready(self, sword=5)

    fixture = cloud_fixture.ShendaoCloudBodyTests.fixture
    ground = cloud_fixture.ShendaoCloudBodyTests.ground
    prove = cloud_fixture.ShendaoCloudBodyTests.prove
    pump = cloud_fixture.ShendaoCloudBodyTests.pump
    raw = cloud_fixture.ShendaoCloudBodyTests.raw
    dispatch = cloud_fixture.ShendaoCloudBodyTests.dispatch
    saved = cloud_fixture.ShendaoCloudBodyTests.saved
    prove_height = air_fixture.ZhenwuCloudBodyTests.prove_height

    def player(self, root, **kwargs):
        if root == CANGLONG:
            fixture = canglong_fixture.CanglongPlayerTests()
            x = fixture.prepare(**kwargs)
        elif root == TIANFENG:
            fixture = tianfeng_fixture.TianfengPlayerTests()
            x = fixture.prepare(**kwargs)
        elif root == FEIYAN:
            fixture = feiyan_fixture.FeiyanPlayerTests()
            x = fixture.prepare(**kwargs)
        else:
            fixture = fenglei_fixture.FengleiPlayerTests()
            x = fixture.ready(group=None, distance=300, **kwargs)
        self.addCleanup(fixture.doCleanups)
        return fixture, x

    def settle_player(self, root, fixture, x):
        if root == CANGLONG:
            fixture.pump(.5)
        elif root == FEIYAN:
            fixture.pump(4.)
        else:
            x.advance(.9)
            x.flush(6)

    def test_all_four_roots_damage_npc_at_100_and_250_cm(self):
        for root in ROOTS:
            for height in (100, 250):
                with self.subTest(root=root, height=height):
                    f, e, scope = self.fixture(height)
                    self.prove(f, scope, height)
                    hp = f.r.boss['hp'][0]
                    self.dispatch(f, self.raw(f, e, root, 5940))
                    self.assertTrue(e.last_result['accepted'], e.last_result)
                    self.pump(f)
                    self.assertLess(f.r.boss['hp'][0], hp, f.events[-12:])
                    self.doCleanups()

    def test_all_four_roots_reject_over_limit_before_payment(self):
        for root in ROOTS:
            with self.subTest(root=root):
                height = 301 if root == CANGLONG else 251
                f, e, scope = self.fixture(height)
                self.prove(f, scope, height)
                before = self.saved(f, e)
                self.dispatch(f, self.raw(f, e, root, 5941))
                self.assertFalse(e.last_result['accepted'], e.last_result)
                self.assertEqual(e.last_result['reason'], 'taibai_cloud_body_height')
                self.assertEqual(self.saved(f, e), before)
                self.doCleanups()

    def test_canglong_at_low_air_boundary_commits_damage_and_original_motion(self):
        f, e, scope = self.fixture(300)
        self.prove(f, scope, 300)
        hp = f.r.boss['hp'][0]
        raw = self.raw(f, e, CANGLONG, 5950)
        self.dispatch(f, raw)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.pump(f)
        self.assertLess(f.r.boss['hp'][0], hp, f.events[-12:])
        motion = e.state['status'].get('career_motion_issued')
        self.assertIsNotNone(motion, f.events[-12:])
        self.assertEqual((motion['root'], motion['low_airborne_height_cm'], motion['endpoint'][2]),
                         (CANGLONG, 300, 500))
        self.assertFalse(motion['arrival_verified'])

    def test_confirmed_air_with_unknown_height_rejects_direct_entry_before_payment(self):
        for root in ROOTS:
            with self.subTest(root=root):
                f, e, _ = self.fixture(100)
                before = self.saved(f, e)
                self.dispatch(f, self.raw(f, e, root, 5951))
                self.assertFalse(e.last_result['accepted'], e.last_result)
                self.assertEqual(e.last_result['reason'], 'taibai_cloud_body_height_unavailable')
                self.assertEqual(self.saved(f, e), before)
                self.doCleanups()

    def test_all_four_player_inputs_wait_for_height_then_resume_once_at_250_cm(self):
        for root in ROOTS:
            with self.subTest(root=root):
                fixture, x = self.player(root)
                owner = x.a
                owner.sample = partial(type(owner).sample, owner, height=250, air=True)
                owner.call(owner.sample)
                before, hp = owner.state(), x.b.state()['hp'][0]
                raw = request(root, 5960, x.b.e.actor, actor=owner.e.actor, direction=0.)
                self.assertEqual(owner.dispatch(raw), [])
                self.assertEqual(owner.dispatch(raw), [])
                waiting = owner.state()
                for key in ('entry', 'powers', 'cooldowns', 'file'):
                    self.assertEqual(waiting[key], before[key], key)
                self.assertFalse(x.service.transfers.jobs)
                self.prove_height(x, root, 250)
                self.settle_player(root, fixture, x)
                jobs = list(x.service.transfers.jobs.values())
                self.assertEqual(len(jobs), 2 if root == FEIYAN else 1, owner.events[-12:])
                self.assertTrue(all(j.target_committed and j.ack.accepted and j.ack.value['hit'] for j in jobs))
                self.assertLess(x.b.state()['hp'][0], hp)
                if root == CANGLONG:
                    motion = owner.state()['entry']['status']['career_motion_issued']
                    self.assertEqual((motion['root'], motion['low_airborne_height_cm'], motion['endpoint'][2]),
                                     (root, 250, 1500))
                    self.assertFalse(motion['arrival_verified'])
                paid = (owner.state()['powers'], owner.state()['cooldowns'], x.b.state()['hp'])
                owner.dispatch(raw)
                x.flush(4)
                self.assertEqual((owner.state()['powers'], owner.state()['cooldowns'], x.b.state()['hp']), paid)
                self.assertEqual(len(x.service.transfers.jobs), len(jobs))
                self.doCleanups()

    def test_all_four_player_inputs_reject_over_limit_without_payment(self):
        for root in ROOTS:
            with self.subTest(root=root):
                fixture, x = self.player(root)
                self.prove_height(x, root, 301 if root == CANGLONG else 251)
                before, hp = x.a.state(), x.b.state()['hp']
                raw = request(root, 5961, x.b.e.actor, actor=x.a.e.actor, direction=0.)
                x.a.dispatch(raw)
                result = x.a.call(lambda: x.a.e.last_result)
                self.assertFalse(result['accepted'], result)
                self.assertEqual(result['reason'], 'taibai_cloud_body_height')
                after = x.a.state()
                for key in ('entry', 'powers', 'cooldowns', 'file'):
                    self.assertEqual(after[key], before[key], key)
                self.assertEqual(x.b.state()['hp'], hp)
                self.assertFalse(x.service.transfers.jobs)
                self.doCleanups()

    def test_new_height_query_does_not_wait_for_background_cadence(self):
        fixture, x = self.player(FENGLEI)
        owner = x.a
        self.prove_height(x, FENGLEI, 0)
        facts = owner.c.skill_facts
        background_next = owner.call(lambda: facts.next_at)
        self.assertGreater(background_next, x.now)
        self.assertIsNone(owner.call(lambda: facts.pending))

        owner.sample = partial(type(owner).sample, owner, height=250, air=True)
        owner.call(owner.sample)
        before, hp = owner.state(), x.b.state()['hp'][0]
        flow = 5974
        raw = request(FENGLEI, flow, x.b.e.actor, actor=owner.e.actor, direction=0.)
        self.assertEqual(owner.dispatch(raw), [])
        ticket = owner.call(lambda: facts.pending['ticket'])
        self.assertEqual(owner.dispatch(raw), [])
        owner.pump()
        self.assertLess(x.now, background_next)
        self.assertEqual(owner.call(lambda: facts.pending['ticket']), ticket)
        self.assertEqual(owner.state()['powers'][9], before['powers'][9])
        self.assertFalse(x.service.transfers.jobs)

        self.prove_height(x, FENGLEI, 250)
        fixture.settled(x, flow)
        self.assertLess(x.b.state()['hp'][0], hp)
        self.assertEqual(len(x.service.transfers.jobs), 1)

    def test_moving_while_waiting_for_height_keeps_one_fenglei_settlement(self):
        fixture, x = self.player(FENGLEI)
        owner = x.a
        self.prove_height(x, FENGLEI, 0)
        facts = owner.c.skill_facts
        background_next = owner.call(lambda: facts.next_at)
        self.assertGreater(background_next, x.now)
        self.assertIsNone(owner.call(lambda: facts.pending))

        owner.sample = partial(type(owner).sample, owner, height=250, air=True)
        x.advance(background_next - x.now + .001)
        previous = owner.call(lambda: facts.pending)
        self.assertIsNotNone(previous)
        query = owner.call(lambda: owner.terrain.waiting[previous['ticket']][1])
        before, hp = owner.state(), x.b.state()['hp'][0]
        flow = 5975
        raw = request(FENGLEI, flow, x.b.e.actor, actor=owner.e.actor, direction=0.)
        self.assertEqual(owner.dispatch(raw), [])
        self.assertEqual(owner.call(lambda: facts.pending['ticket']), previous['ticket'])

        owner.x += 60
        owner.call(owner.sample)
        owner.pump()
        current = owner.call(lambda: facts.pending)
        self.assertIsNotNone(current)
        self.assertNotEqual(current['ticket'], previous['ticket'])
        self.assertEqual(current['point']['x'], owner.x)
        late = dict(query, kind='npc_height_result', points=[
            dict(p, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for p in query['points']])
        self.assertFalse(owner.call(lambda: owner.terrain.receive(late)))
        self.assertEqual(owner.state()['powers'][9], before['powers'][9])
        self.assertFalse(x.service.transfers.jobs)

        self.prove_height(x, FENGLEI, 250)
        fixture.settled(x, flow)
        self.assertLess(x.b.state()['hp'][0], hp)
        self.assertEqual(len(x.service.transfers.jobs), 1)

    def test_expired_wait_does_not_cast_on_late_height_and_explicit_retry_works(self):
        from native_entry_motion import QUERY_SECONDS
        from skill_support import build_cast_failure
        fixture, x = self.player(FENGLEI)
        owner = x.a
        owner.sample = partial(type(owner).sample, owner, height=250, air=True)
        owner.call(owner.sample)
        before, hp = owner.state(), x.b.state()['hp']
        raw = request(FENGLEI, 5962, x.b.e.actor, actor=owner.e.actor, direction=0.)
        self.assertEqual(owner.dispatch(raw), [])
        x.advance(QUERY_SECONDS + .01)
        self.assertEqual(x.sent[owner.e.actor].count(build_cast_failure(FENGLEI, 5962)), 1)
        self.prove_height(x, FENGLEI, 250)
        after = owner.state()
        self.assertEqual(after['powers'][9], before['powers'][9])
        self.assertEqual(after['cooldowns'], before['cooldowns'])
        self.assertIsNone(owner.call(lambda: owner.e.pending))
        self.assertFalse(x.service.transfers.jobs)
        self.assertEqual(x.b.state()['hp'], hp)
        owner.dispatch(raw)
        fixture.settled(x, 5962)
        self.assertLess(x.b.state()['hp'][0], hp[0])

    def test_late_probe_reply_does_not_preempt_fresh_proof_in_fenglei_wait(self):
        fixture, x = self.player(FENGLEI)
        owner = x.a
        facts = owner.c.skill_facts
        owner.sample = partial(type(owner).sample, owner, height=250, air=True)
        owner.call(owner.sample)
        before, hp = owner.state(), x.b.state()['hp'][0]
        flow = 5976
        raw = request(FENGLEI, flow, x.b.e.actor, actor=owner.e.actor, direction=0.)
        self.assertEqual(owner.dispatch(raw), [])
        owner.pump()
        previous = owner.call(lambda: facts.pending)
        self.assertIsNotNone(previous)

        def reply(job):
            actor, map_id, scene, _ = job['scope']
            return dict(kind='npc_height_result', request_id=job['ticket'], scene=scene, actor=str(actor),
                        map_id=map_id, points=[dict(job['point'], ok=True, physical_z=3000, wire_z=1500, z_factor=2)])

        x.advance(previous['deadline'] - x.now - .05)
        x.now += .06
        owner.call(owner.sample)
        self.assertFalse(owner.call(lambda: owner.terrain.receive(reply(previous))))
        owner.pump()
        current = owner.call(lambda: facts.pending)
        self.assertIsNotNone(current)
        self.assertNotEqual(current['ticket'], previous['ticket'])
        self.assertEqual(owner.state()['powers'][9], before['powers'][9])
        self.assertFalse(x.service.transfers.jobs)

        self.assertTrue(owner.call(lambda: owner.terrain.receive(reply(current))))
        owner.pump()
        fixture.settled(x, flow)
        self.assertLess(x.b.state()['hp'][0], hp)
        self.assertEqual(len(x.service.transfers.jobs), 1)

    def test_new_input_reports_the_expired_height_wait_before_resuming(self):
        from native_entry_motion import QUERY_SECONDS
        from skill_support import build_cast_failure
        fixture, x = self.player(FENGLEI)
        owner = x.a
        owner.sample = partial(type(owner).sample, owner, height=250, air=True)
        owner.call(owner.sample)
        hp = x.b.state()['hp']
        first_flow, next_flow = 5970, 5971
        first, following = [request(FENGLEI, flow, x.b.e.actor, actor=owner.e.actor, direction=0.)
                            for flow in (first_flow, next_flow)]
        self.assertEqual(owner.dispatch(first), [])

        x.advance(QUERY_SECONDS - .05)
        x.now += .06
        owner.call(owner.sample)
        expired = build_cast_failure(FENGLEI, first_flow)
        before = owner.state()
        self.assertEqual(owner.dispatch(following), [expired])
        waiting = owner.state()
        for key in ('powers', 'cooldowns', 'file'):
            self.assertEqual(waiting[key], before[key], key)
        self.assertFalse(x.service.transfers.jobs)

        self.prove_height(x, FENGLEI, 250)
        fixture.settled(x, next_flow)
        self.assertLess(x.b.state()['hp'][0], hp[0])
        self.assertNotIn(expired, x.sent[owner.e.actor])
        self.assertEqual(len(x.service.transfers.jobs), 1)

    def test_already_accepted_height_request_has_no_late_failure(self):
        f, e, scope = self.fixture(250)
        facts = f.c.skill_facts
        flow = 5972
        raw = self.raw(f, e, CANGLONG, flow)
        self.assertEqual(facts.defer_cloud_body(raw), [])
        self.prove(f, scope, 250)

        self.assertIsNone(facts.defer_cloud_body(raw))
        self.dispatch(f, raw)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertIn((CANGLONG, flow), e.seen)
        self.assertEqual(facts.resume_cloud_body(lambda *args: self.fail('重复施放已受理请求')), [])
        self.assertIsNone(facts.cloud_body_request)

    def test_retry_with_same_flow_replaces_expired_wait_without_a_conflicting_failure(self):
        from native_entry_motion import QUERY_SECONDS
        f, e, scope = self.fixture(250)
        facts = f.c.skill_facts
        raw = self.raw(f, e, CANGLONG, 5973)
        self.assertEqual(facts.defer_cloud_body(raw), [])
        deadline = facts.cloud_body_request['deadline']
        self.assertEqual(facts.defer_cloud_body(raw), [])
        self.assertEqual(facts.cloud_body_request['deadline'], deadline)

        f.clock.advance(QUERY_SECONDS + .01)
        self.assertEqual(facts.defer_cloud_body(raw), [])
        self.assertGreater(facts.cloud_body_request['deadline'], deadline)
        self.prove(f, scope, 250)
        facts.resume_cloud_body(lambda mid, packet: self.dispatch(f, packet))
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertIsNone(facts.cloud_body_request)

    def test_changed_scene_discards_wait_without_late_cast(self):
        f, e, scope = self.fixture(250)
        facts = f.c.skill_facts
        before = self.saved(f, e)
        raw = self.raw(f, e, CANGLONG, 5963)
        self.assertEqual(facts.defer_cloud_body(raw), [])
        self.prove(f, scope, 250)
        f.c.power4_scope = lambda: dict(actor=scope[0], map_id=scope[1], scene='b' * 32, instance=scope[3])
        self.assertEqual(facts.resume_cloud_body(lambda *args: self.fail('旧场景请求被恢复')), [])
        self.assertIsNone(facts.cloud_body_request)
        self.assertEqual(self.saved(f, e), before)

    def test_low_air_feiyan_payment_failure_preserves_sword_and_wuhen_then_retry_once(self):
        fixture, x = self.player(FEIYAN, sword=3, empowered=True)
        self.prove_height(x, FEIYAN, 250)
        before = copy.deepcopy((x.a.state()['powers'], x.a.state()['cooldowns'],
                                x.a.state()['entry']['career_semantics'], x.a.state()['file'], x.b.state()['hp']))
        raw = request(FEIYAN, 5964, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        with patch.object(x.a.store, '_commit', side_effect=OSError('低空飞燕付款暂缓')):
            x.a.dispatch(raw)
        self.assertEqual((x.a.state()['powers'], x.a.state()['cooldowns'],
                          x.a.state()['entry']['career_semantics'], x.a.state()['file'], x.b.state()['hp']), before)
        self.assertFalse(x.service.transfers.jobs)
        fixture.input(flow=5965)
        fixture.pump(5.)
        jobs = fixture.jobs(5965)
        self.assertEqual(len(jobs), 4, x.a.events[-12:])
        self.assertTrue(all(j.target_committed and j.ack.accepted for j in jobs))
        self.assertEqual(x.a.state()['powers'][9], (0, 5))
        self.assertNotIn('wuhen', x.a.state()['entry']['career_semantics']['1']['statuses'])

    def test_low_air_canglong_receiver_retry_commits_damage_and_hit_effects_once(self):
        fixture, x = self.player(CANGLONG)
        self.prove_height(x, CANGLONG, 250)
        hp = x.b.state()['hp']
        with patch.object(x.b.store, '_commit', side_effect=OSError('低空苍龙受方暂缓')):
            raw = fixture.cast(flow=5966)
            fixture.pump(.5)
            jobs = fixture.jobs(5966)
            self.assertEqual(len(jobs), 1, x.a.events[-12:])
            self.assertFalse(jobs[0].target_committed)
            self.assertEqual(x.b.state()['hp'], hp)
            self.assertNotIn('canglong_fenglei', x.a.state()['entry']['career_semantics']['1']['statuses'])
        fixture.pump(.5)
        job, = fixture.jobs(5966)
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
        self.assertLess(x.b.state()['hp'][0], hp[0])
        saved = (x.b.state()['hp'], x.a.state()['powers'], x.a.state()['cooldowns'],
                 x.a.state()['entry']['career_semantics']['1']['statuses'])
        self.assertIn('canglong_fenglei', saved[-1])
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual((x.b.state()['hp'], x.a.state()['powers'], x.a.state()['cooldowns'],
                          x.a.state()['entry']['career_semantics']['1']['statuses']), saved)

    def test_low_air_tianfeng_five_inputs_complete_original_sequence_once(self):
        fixture, x = self.player(TIANFENG)
        self.prove_height(x, TIANFENG, 250)
        for index in range(5):
            if index:
                x.advance(.8)
                self.prove_height(x, TIANFENG, 250)
            raw, job = fixture.cast(5970 + index)
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
            self.assertEqual(job.ack.value['plan']['skill_id'], 16101101 + index * 100)
            self.assertEqual(x.a.state()['powers'][9], (int(index == 4), 5))
            hp = x.b.state()['hp']
            x.a.dispatch(raw)
            x.flush(3)
            self.assertEqual(x.b.state()['hp'], hp)


if __name__ == '__main__':
    unittest.main(verbosity=2)
