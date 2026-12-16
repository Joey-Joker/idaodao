"""公共帮战已提交命中撤来源视图后完成安装；仅由主线程串行运行。"""
import copy
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_session as fixture
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_relation import Rejected
from native_player_combat_skills import HEGUANG, WUDU_KUANGFENG
from native_player_combat_wudu import MARKS, KEY as VULNERABILITY
from native_player_combat_wudu_soul import BURST, KEY as SOUL_KEY, READY, SOUL
from native_raid_team import TeamRejected


class PlayerCommittedBattlefieldViewTests(unittest.TestCase):
    def start_public_war(self, career):
        # 与真人化龙公共帮战相同的双 socket/原宣战/临时 Store 夹具。
        self.x = x = fixture.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(role_level=200, target_role_level=200, careers=(career, 0))
        self.a, self.b = x.a, x.b
        if career == 5:
            select_knack(x, 50803, 19004200, owner=self.a)

        def prepare_source():
            profile = copy.deepcopy(self.a.c.profile)
            profile['_description_semantics_enabled'] = True
            profile['fight'][37] = 100000
            packets = self.a.c.sync_shenbing_profile(profile)
            for index in (3, 9):
                maximum = profile['powers'][index]
                self.a.effect.powers[index] = (min(20, maximum), maximum)
            self.a.c.world_mobs.rng.seed(15)
            return packets

        for packet in self.a.call(prepare_source):
            self.a.send(packet)

        def prepare_target():
            profile = copy.deepcopy(self.b.c.profile)
            profile['fight'][0] = profile['powers'][0] = 1000000
            packets = self.b.c.sync_shenbing_profile(profile)
            draft = copy.deepcopy(self.b.store.state)
            draft.powers[0] = (800000, 1000000)
            self.b.store._commit(draft)
            self.b.effect.powers[0] = draft.powers[0]
            return packets

        for packet in self.b.call(prepare_target):
            self.b.send(packet)
        x.flush(2)
        x.declare_public_war()
        self.at(x.now)
        x.flush(2)
        self.assertFalse(x.service.relations.duels)
        self.assertNotEqual(self.a.thread.ident, self.b.thread.ident)

    def at(self, when):
        self.x.now = when
        for owner in (self.a, self.b):
            owner.call(owner.sample)
            self.assertTrue(owner.call(owner.c.fashion_youyu.publish_current))

    def poll(self, owner):
        for packet in owner.call(lambda: owner.c.player_combat.poll()):
            owner.send(packet)

    def powers(self, owner):
        def read():
            powers = copy.deepcopy(owner.effect.powers)
            powers.update(owner.store.state.powers)
            return powers
        return owner.call(read)

    def commit_after_source_view_revocation(self, job, *, root, flow):
        x, a, b = self.x, self.a, self.b
        self.assertEqual(job.status, 'pending')
        self.assertFalse(job.target_committed)
        self.assertIsNone(job.ack)
        grant = x.service.relations.grants[job.request.payload['relation']]
        self.assertIsNone(grant.duel)
        self.assertIsNotNone(grant.battlefield)
        before_hp = b.call(lambda: tuple(b.store.state.powers[0]))
        before_powers = self.powers(a)
        before_source_file = a.call(a.store.path.read_bytes)
        source_token = a.c.player_combat.lease.token
        old_snapshot = x.casts.snapshots[source_token]
        old_view = x.peers.views[source_token]
        original = b.store._commit

        def commit_then_revoke(proposed):
            self.assertEqual(job.status, 'target_committing')
            self.assertFalse(job.target_committed)
            self.assertIsNone(job.ack)
            result = original(proposed)
            self.assertIs(b.store.state, proposed)
            # 真正 Store 成功，尚未执行原受方安装与唯一 ACK。
            with x.registry.lock:
                self.assertIs(x.casts.snapshots.pop(source_token), old_snapshot)
                self.assertIs(x.peers.views.pop(source_token), old_view)
                x.service.transfers._live(job.request.source)
                x.service.transfers._live(job.request.target)
                x.service.relations._prune()
            return result

        with patch.object(b.store, '_commit', side_effect=commit_then_revoke) as writer:
            self.poll(b)
            self.poll(b)
            self.assertEqual(writer.call_count, 1)
        self.assertTrue(job.target_committed)
        self.assertEqual(job.status, 'acknowledged')
        self.assertIsNotNone(job.ack)
        self.assertTrue(job.ack.accepted, job.ack)
        plan = job.ack.value['plan']
        self.assertEqual(plan['receiver_policy'], 'family free war')
        self.assertTrue(plan['hits'][0]['hit'])
        self.assertGreater(plan['damage'], 0)
        self.assertFalse(plan['killed'])
        self.assertEqual(before_hp, tuple(plan['expected_hp']))
        self.assertEqual(b.call(lambda: tuple(b.store.state.powers[0])), tuple(plan['new_hp']))
        self.assertEqual(before_hp[0] - plan['new_hp'][0], plan['damage'])
        self.assertEqual(job.ack.value['quotation']['request'], job.request.token)
        self.assertEqual(self.powers(a), before_powers)
        self.assertEqual(a.call(a.store.path.read_bytes), before_source_file)
        self.assertNotIn(source_token, x.peers.views)
        self.assertNotIn(source_token, x.casts.snapshots)

        # 已提交 Request 的安装资格不能给新流水授权，即使显式递入旧 Snapshot。
        grants = set(x.service.relations.grants)
        jobs = set(x.service.transfers.jobs)
        with self.assertRaises((Rejected, TeamRejected)):
            a.call(lambda: x.service.relations.authorize(
                a.c.player_combat.lease, b.e.actor, root=root, flow=flow,
                published_source_snapshot=old_snapshot))
        self.assertEqual(set(x.service.relations.grants), grants)
        self.assertEqual(set(x.service.transfers.jobs), jobs)
        self.assertEqual(self.powers(a), before_powers)
        return before_powers, before_source_file

    def assert_replay_has_no_effect(self, job):
        a, b, x = self.a, self.b, self.x
        states = (a.state(), b.state())
        powers = self.powers(a)
        jobs = set(x.service.transfers.jobs)
        ack = job.ack

        def replay():
            return a.c.player_combat.tx.submit(
                job.request.key, b.c.player_combat.lease,
                copy.deepcopy(job.request.payload), deadline=x.now + 2.)

        with patch.object(a.store, '_commit', wraps=a.store._commit) as source_writer, \
             patch.object(b.store, '_commit', wraps=b.store._commit) as target_writer:
            self.assertEqual(a.call(replay), job.request.token)
            for _ in range(3):
                self.poll(b)
                self.poll(a)
            self.assertEqual(source_writer.call_count, 0)
            self.assertEqual(target_writer.call_count, 0)
        self.assertEqual(set(x.service.transfers.jobs), jobs)
        self.assertIs(job.ack, ack)
        self.assertEqual(job.status, 'settled')
        self.assertEqual(self.powers(a), powers)
        for owner, state in zip((a, b), states):
            after = owner.state()
            self.assertEqual(after['file'], state['file'])
            self.assertEqual(after['hp'], state['hp'])
            self.assertEqual(after['entry'], state['entry'])
            self.assertEqual(after['powers'], state['powers'])

    def test_public_war_wudu_soul_burst_survives_source_view_and_snapshot_revocation_once(self):
        self.start_public_war(5)
        x, a, b = self.x, self.a, self.b
        a.dispatch(request(WUDU_KUANGFENG, 25251, b.e.actor, actor=a.e.actor, direction=0.))
        self.assertTrue(a.call(lambda: a.e.last_result['accepted']), a.events[-12:])
        x.advance(.8)
        x.flush(4)
        planted, = [job for job in x.service.transfers.jobs.values()
                    if job.request.key.startswith(f'player:{WUDU_KUANGFENG}:25251:')]
        self.assertTrue(planted.target_committed and planted.ack.accepted, planted.ack)
        self.assertEqual(planted.status, 'settled')
        mark = b.call(lambda: copy.deepcopy(b.e.state['status'][MARKS][str(a.e.actor)]))
        self.assertEqual(planted.ack.value['wudu_soul_planted'], mark)
        self.assertIsNone(mark['duel'])
        self.assertIsNotNone(mark['battlefield'])
        self.at(mark['until'])
        self.poll(a)
        job, = [job for job in x.service.transfers.jobs.values()
                if job.request.key.startswith(SOUL_KEY)]
        self.assertEqual(job.request.payload['source']['facts'][BURST]['cause'], 'expiry')
        before, source_file = self.commit_after_source_view_revocation(
            job, root=WUDU_KUANGFENG, flow=25252)
        self.assertEqual(job.ack.value['wudu_soul_consumed']['mark'], mark)
        self.assertTrue(job.ack.value['wudu_soul_consumed']['consumed'])
        self.assertEqual(job.ack.value['plan']['original_numeric_leaf'], SOUL)
        self.assertNotIn(str(a.e.actor), b.call(lambda: dict(b.e.state['status'][MARKS])))
        self.assertNotIn(str(a.e.actor), b.call(lambda: dict(b.e.state['status'][VULNERABILITY])))
        self.assertEqual(b.call(lambda: dict(b.e.state['status'].get(READY, {}))), {})
        with patch.object(a.store, '_commit', wraps=a.store._commit) as source_writer:
            self.poll(a)
            self.assertEqual(source_writer.call_count, 0)
        self.assertEqual(job.status, 'settled')
        current, maximum = before[9]
        self.assertEqual(tuple(job.request.payload['source']['facts']['powers'][9]), (current, maximum))
        self.assertLess(current, maximum)
        self.assertEqual(self.powers(a)[9], (min(maximum, current + int(maximum * .30)), maximum))
        self.assertEqual(a.call(a.store.path.read_bytes), source_file)
        self.assertNotIn(mark['id'], a.call(lambda: dict(a.c.player_combat.wudu_souls)))
        self.assert_replay_has_no_effect(job)

    def test_public_war_heguang_survives_source_view_and_snapshot_revocation_once(self):
        self.start_public_war(0)
        x, a, b = self.x, self.a, self.b
        raw = request(HEGUANG, 25253, b.e.actor, actor=a.e.actor, direction=0.)
        a.dispatch(raw)
        a.pump()
        job, = [job for job in x.service.transfers.jobs.values()
                if job.request.key.startswith(f'player:{HEGUANG}:25253:')]
        self.assertEqual(job.request.payload['source']['facts']['root'], HEGUANG)
        before, source_file = self.commit_after_source_view_revocation(
            job, root=HEGUANG, flow=25254)
        with patch.object(a.store, '_commit', wraps=a.store._commit) as source_writer:
            self.poll(a)
            self.assertEqual(source_writer.call_count, 0)
        self.assertEqual(job.status, 'settled')
        after = self.powers(a)
        for index, gain in ((9, 10), (3, 5)):
            current, maximum = before[index]
            self.assertLess(current, maximum)
            self.assertEqual(after[index], (min(maximum, current + gain), maximum))
        self.assertEqual(a.call(a.store.path.read_bytes), source_file)
        self.assert_replay_has_no_effect(job)


if __name__ == '__main__':
    unittest.main()
