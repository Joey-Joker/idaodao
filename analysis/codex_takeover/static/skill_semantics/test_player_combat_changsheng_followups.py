"""栖梧追击与格挡反击的真实双连接受方结算。"""
import unittest
from unittest.mock import patch

from native_player_combat_skills import CHANGSHENG_RUSH as RUSH, CHANGSHENG_GUARD as GUARD
from static.skill_semantics import test_player_combat_session as fixture
from static.world_mobs.test_world_mob_runtime import request


class ChangshengFollowupPlayerTests(unittest.TestCase):
    def setUp(self):
        self.x = fixture.PlayerCombatSessionTests()
        self.addCleanup(self.x.doCleanups)
        self.x.setUp(role_level=200, careers=(12, 12))

        def enable():
            self.x.a.e.profile['_description_semantics_enabled'] = True
            self.x.a.effect.powers[9] = (0, 100)
            self.x.a.c.fashion_youyu.publish_current()

        self.x.a.call(enable)
        self.x.duel()

    def activate_fengling(self):
        def activate():
            entry = self.x.a.e
            scope = self.x.a.c.fashion_youyu.tx.context()['scope']
            state = entry.fresh_state(scope)
            own = state.setdefault('career_semantics', {}).setdefault(
                '12', dict(statuses={}, once=[], counters={}))
            from native_career_mechanic_state import profile_fingerprint
            own.update(scope=list(scope), profile=profile_fingerprint(entry.profile))
            own['statuses']['fengling'] = dict(
                until=entry.clock() + 30, started=entry.clock(), source=11151101)
            entry.scope, entry.state = scope, state
            self.x.a.c.fashion_youyu.publish_current()

        self.x.a.call(activate)

    def cast(self, owner, root, flow, target_owner, extra=()):
        raw = request(root, flow, target_owner.e.actor, actor=owner.e.actor, direction=0.)
        owner.dispatch(raw)
        result = owner.call(lambda: dict(owner.e.last_result))
        self.assertTrue(result.get('accepted'), (result, self.x.a.events[-12:], self.x.b.events[-12:]))
        for _ in range(30):
            self.x.advance(.2, extra=extra)
            cast = owner.call(lambda: owner.c.world_mobs.casts.get((root, flow)))
            if cast and cast.get('hit'):
                break
        self.assertTrue(cast and cast.get('hit'),
                        (self.x.a.events[-20:], self.x.b.events[-20:]))
        service = owner.call(lambda: owner.c.player_combat)
        jobs = [service.manager.transfers.jobs[token]
                for key, (_, token) in service.tx.history.items()
                if key.startswith(f'player:{root}:{flow}:')]
        return raw, jobs

    def test_qiwu_paid_second_input_applies_once_to_receiver(self):
        before = self.x.b.state()['hp'][0]
        _, first_jobs = self.cast(self.x.a, RUSH, 1961, self.x.b)
        self.assertEqual(len(first_jobs), 1)
        self.assertTrue(first_jobs[0].status == 'settled' and first_jobs[0].ack.accepted)
        self.assertLess(self.x.b.state()['hp'][0], before)

        before = self.x.b.state()['hp'][0]
        raw, jobs = self.cast(self.x.a, RUSH, 1962, self.x.b)
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertTrue(job.status == 'settled' and job.ack.accepted)
        self.assertTrue(job.ack.value['hit'])
        self.assertGreater(job.ack.value['plan']['damage'], 0)
        self.assertEqual(job.request.payload['source']['facts']['effect_owners']['missing_damage'], 'existing')
        self.assertIn('LOCAL', job.request.payload['source']['facts']['fact_origins'][
            'effect_owners.missing_damage'])
        after = self.x.b.state()['hp'][0]
        self.assertLess(after, before)

        self.x.a.dispatch(raw)
        self.x.flush(3)
        self.assertEqual(self.x.b.state()['hp'][0], after)
        self.assertEqual(len(jobs), 1)

    def prepare_guard_counter(self):
        self.activate_fengling()
        # 格挡起手是自身架势，native cast target selector 3 的无目标
        # 编码使用 selected_target_id=0；把施法者 RID 填作目标会被入口
        # 当成敌方选中目标并拒绝。
        raw = request(GUARD, 1963, 0, actor=self.x.a.e.actor, direction=0.)
        self.x.a.dispatch(raw)
        self.assertTrue(self.x.a.call(lambda: self.x.a.e.last_result.get('accepted')),
                        self.x.a.events[-12:])
        self.x.advance(.2)

        _, incoming_jobs = self.cast(self.x.b, RUSH, 1964, self.x.a)
        self.assertEqual(len(incoming_jobs), 1)
        self.assertTrue(incoming_jobs[0].status == 'settled' and incoming_jobs[0].ack.accepted)
        statuses = self.x.a.e.state['career_semantics']['12']['statuses']
        self.assertIn('guard_retreat', statuses)

        # 按描述，成功格挡后由长生再次按格挡键执行闪身后撤；凤灵下
        # 这一步才开放三秒反击窗口。
        retreat = request(GUARD, 1965, 0, actor=self.x.a.e.actor, direction=0.)
        self.x.a.dispatch(retreat)
        self.assertEqual(self.x.a.call(lambda: self.x.a.e.last_result.get('flow')), 1965)
        self.assertTrue(self.x.a.call(lambda:
            'guard_counter' in self.x.a.e.state['career_semantics']['12']['statuses']))

    def test_guard_counter_reuses_learned_qiwu_source_on_receiver(self):
        self.prepare_guard_counter()
        before = self.x.b.state()['hp'][0]
        raw, jobs = self.cast(self.x.a, GUARD, 1966, self.x.b)
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertTrue(job.status == 'settled' and job.ack.accepted)
        self.assertTrue(job.ack.value['hit'])
        self.assertGreater(job.ack.value['plan']['damage'], 0)
        self.assertEqual(job.request.payload['source']['facts']['effect_owners']['missing_damage'], 'existing')
        self.assertIn('LOCAL', job.request.payload['source']['facts']['fact_origins'][
            'effect_owners.missing_damage'])
        source = job.request.payload['source']['facts']
        statuses = self.x.a.e.state['career_semantics']['12']['statuses']
        self.assertNotIn('guard_counter', statuses)
        self.assertEqual(statuses[f'cast:{GUARD}:1966:{source["generation"]}']['branch'], 'counter')
        after = self.x.b.state()['hp'][0]
        self.assertLess(after, before)

        self.x.a.dispatch(raw)
        self.x.flush(3)
        self.assertEqual(self.x.b.state()['hp'][0], after)

    def test_guard_counter_receiver_store_failure_retries_consumed_window_once(self):
        self.prepare_guard_counter()
        before = self.x.b.state()
        raw = request(GUARD, 1967, self.x.b.e.actor, actor=self.x.a.e.actor, direction=0.)

        def poll_receiver():
            for packet in self.x.b.call(lambda: self.x.b.c.player_combat.poll()):
                self.x.b.send(packet)

        with patch.object(self.x.b.store, '_commit', side_effect=OSError('temporary guard receiver write failure')) as writer:
            self.x.a.dispatch(raw)
            for _ in range(15):
                if self.x.a.call(lambda: self.x.a.c.player_combat.tx.active is not None):
                    break
                self.x.now += .05
                for owner in (self.x.a, self.x.b):
                    owner.call(owner.sample)
                self.x.a.pump()
            self.assertIsNotNone(self.x.a.call(lambda: self.x.a.c.player_combat.tx.active),
                                 self.x.a.events[-12:])
            poll_receiver()
            self.assertEqual(writer.call_count, 1)
        failed = self.x.b.state()
        self.assertEqual((failed['file'], failed['hp']), (before['file'], before['hp']))
        self.assertNotIn('guard_counter', self.x.a.e.state['career_semantics']['12']['statuses'])

        self.x.now += .26
        for owner in (self.x.a, self.x.b):
            owner.call(owner.sample)
        with patch.object(self.x.b.store, '_commit', wraps=self.x.b.store._commit) as writer:
            poll_receiver()
            self.assertEqual(writer.call_count, 1)
        self.x.flush(4)
        service = self.x.a.c.player_combat
        jobs = [service.manager.transfers.jobs[token]
                for key, (_, token) in service.tx.history.items()
                if key.startswith(f'player:{GUARD}:1967:')]
        self.assertEqual(len(jobs), 1)
        self.assertTrue(jobs[0].status == 'settled' and jobs[0].ack.accepted)
        self.assertTrue(jobs[0].ack.value['hit'])
        after = self.x.b.state()
        self.assertLess(after['hp'][0], before['hp'][0])

        self.x.a.dispatch(raw)
        self.x.flush(3)
        replayed = self.x.b.state()
        self.assertEqual((replayed['file'], replayed['hp']), (after['file'], after['hp']))


if __name__ == '__main__':
    unittest.main()
