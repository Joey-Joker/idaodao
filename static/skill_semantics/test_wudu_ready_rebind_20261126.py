"""真实READY爆裂写盘中断后的双方重绑；仅由主线程串行运行。"""
import copy
import unittest
from unittest.mock import patch

from static.skill_semantics import test_wudu_player_soul as soul_fixture
from static.skill_semantics import test_wudu_public_war_soul_lifetime_20261125 as war_fixture
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_skills import WUDU_KUANGFENG
from native_player_combat_transfer import TransferRejected
from native_player_combat_wudu import MARKS
from native_player_combat_wudu_soul import BURST, READY


class WuduReadyRebindTests(unittest.TestCase):
    setUp = war_fixture.WuduPublicWarSoulLifetimeTests.setUp
    join_source_family = war_fixture.WuduPublicWarSoulLifetimeTests.join_source_family
    current_source_sides = war_fixture.WuduPublicWarSoulLifetimeTests.current_source_sides
    projected_factor = war_fixture.WuduPublicWarSoulLifetimeTests.projected_factor
    at = soul_fixture.WuduPlayerSoulTests.at
    poll = soul_fixture.WuduPlayerSoulTests.poll
    souls = soul_fixture.WuduPlayerSoulTests.souls
    source9 = soul_fixture.WuduPlayerSoulTests.source9

    def read_mark(self):
        return self.b.call(lambda: copy.deepcopy(
            self.b.e.state['status'][MARKS][str(self.a.e.actor)]))

    def read_ready(self):
        return self.b.call(lambda: copy.deepcopy(self.b.e.state['status'].get(READY, {})))

    def submit_main(self, flow):
        hold = self.a.call(lambda: None if self.a.e.pending is None else self.a.e.pending['next_at'])
        if hold is not None:
            self.at(max(self.x.now, hold) + .001)
        self.a.call(self.a.c.world_mobs.cooldowns.clear)
        self.a.dispatch(request(WUDU_KUANGFENG, flow, self.b.e.actor,
                                actor=self.a.e.actor, direction=0.))
        self.assertTrue(self.a.call(lambda: self.a.e.last_result['accepted']), self.a.events[-12:])
        for _ in range(2):
            phase_at = self.a.call(lambda: self.a.e.pending['next_at'])
            self.at(max(self.x.now, phase_at) + .001)
            self.a.pump()
            jobs = [job for job in self.x.service.transfers.jobs.values()
                    if job.request.key.startswith(f'player:{WUDU_KUANGFENG}:{flow}:')]
            if jobs:
                break
        job, = jobs
        self.assertEqual(job.status, 'pending')
        self.assertFalse(job.target_committed)
        self.assertIsNone(job.ack)
        return job

    def pause_ready_burst(self, flow):
        old = copy.deepcopy(self.mark)
        paid = self.submit_main(flow)
        with patch.object(self.b.store, '_commit', wraps=self.b.store._commit) as writer:
            self.poll(self.b)
            self.assertEqual(writer.call_count, 1)
        self.assertTrue(paid.target_committed and paid.ack.accepted and paid.ack.value['hit'], paid.ack)
        self.assertGreater(paid.ack.value['plan']['damage'], 0)
        self.assertEqual(paid.status, 'acknowledged')
        self.assertEqual(self.a.call(lambda: self.a.c.player_combat.tx.active), paid.request.token)
        middle = self.read_mark()
        self.assertNotEqual(middle['id'], old['id'])
        queued = self.read_ready()
        self.assertEqual(set(queued), {old['id']})
        self.assertEqual(queued[old['id']], paid.ack.value['wudu_soul_ready'])
        self.assertEqual(queued[old['id']]['mark'], old)
        self.assertEqual(queued[old['id']]['cause'], 'reimplant')
        self.assertLess(queued[old['id']]['due'], old['until'])
        self.poll(self.a)
        self.poll(self.a)
        self.assertEqual(paid.status, 'settled')
        burst, = self.souls()
        self.assertEqual(burst.request.payload['source']['facts'][BURST]['mark'], old)
        self.assertEqual(burst.request.payload['source']['facts'][BURST]['cause'], 'reimplant')
        self.assertEqual(burst.status, 'pending')
        self.assertFalse(burst.target_committed)
        self.assertIsNone(burst.ack)
        before = self.b.state()
        power = self.source9()
        with patch.object(self.b.store, '_commit',
                          side_effect=OSError('temporary READY explosion write failure')) as writer:
            self.poll(self.b)
            self.assertEqual(writer.call_count, 1)
        self.assertFalse(burst.target_committed)
        self.assertIsNone(burst.ack)
        self.assertEqual(burst.status, 'pending')
        self.assertEqual(self.b.state(), before)
        self.assertEqual(self.read_ready(), queued)
        self.assertEqual(self.read_mark(), middle)
        self.assertEqual(self.source9(), power)
        self.assertGreater(self.b.call(lambda: self.b.c.player_combat.retry_at), self.x.now)
        return old, middle, queued, burst

    def rebind_player(self, owner):
        def rebind():
            previous = owner.c.player_combat
            retired = previous.tx.binding
            connection = owner.c.connection
            previous.close('wudu_ready_binding_rebind_test')
            self.assertTrue(previous.closed)
            self.assertEqual(previous.wudu_souls, {})
            current = self.x.service.bind_session(owner.c)
            self.assertIsNotNone(current)
            self.assertIsNot(current, previous)
            self.assertIs(current.entry, previous.entry)
            self.assertIs(current.lease, previous.lease)
            self.assertIs(owner.c.connection, connection)
            self.assertFalse(owner.closed)
            binding = current.tx.binding
            self.assertEqual((binding.entry_id, binding.scope, binding.nonce),
                             (retired.entry_id, retired.scope, retired.nonce))
            self.assertNotEqual(binding.token, retired.token)
            with self.x.registry.lock:
                self.x.service.transfers._live(binding)
                with self.assertRaises(TransferRejected):
                    self.x.service.transfers._live(retired)
            return retired, binding
        return owner.call(rebind)

    def check_ready_rebind(self, owner, flow):
        old, middle, queued, burst = self.pause_ready_burst(flow)
        sides, wall = self.current_source_sides(), self.wall[0]
        self.assertEqual(sides, self.original_sides)
        counterpart = self.b if owner is self.a else self.a
        unchanged = counterpart.call(lambda: counterpart.c.player_combat.tx.binding)
        before = self.b.state()
        source_file = self.a.store.path.read_bytes()
        power = self.source9()
        retired, current = self.rebind_player(owner)
        self.assertIs(retired, burst.request.source if owner is self.a else burst.request.target)
        self.assertIs(counterpart.call(lambda: counterpart.c.player_combat.tx.binding), unchanged)
        self.assertEqual(self.b.state(), before)
        self.assertEqual(self.a.store.path.read_bytes(), source_file)
        self.assertEqual(self.source9(), power)
        if owner is self.a:
            self.assertEqual(burst.status, 'closed')
            self.assertIsNone(burst.ack)
            self.assertNotIn(burst.request.token, self.x.service.transfers.jobs)
        else:
            self.assertEqual(burst.status, 'acknowledged')
            self.assertFalse(burst.ack.accepted)
        with (
            patch.object(self.a.store, '_commit', wraps=self.a.store._commit) as source_writer,
            patch.object(self.b.store, '_commit', wraps=self.b.store._commit) as target_writer,
        ):
            self.poll(self.a)
            self.at(self.x.now + .26)
            for _ in range(3):
                self.poll(self.b)
                self.poll(self.a)
            self.assertEqual(source_writer.call_count, 0)
            self.assertEqual(target_writer.call_count, 0)
        self.assertFalse(burst.target_committed)
        self.assertEqual(self.b.state(), before)
        self.assertEqual(self.source9(), power)
        self.assertEqual(self.read_ready(), queued)
        self.assertEqual(self.read_mark(), middle)
        self.assertAlmostEqual(self.projected_factor(), 1.)
        self.assertNotIn(old['id'], self.a.call(lambda: dict(self.a.c.player_combat.wudu_souls)))
        self.assertTrue(all(job is burst for job in self.souls()))
        if owner is self.b:
            self.assertEqual(burst.status, 'settled')
        self.assertEqual(self.current_source_sides(), sides)
        self.assertEqual(self.wall[0], wall)
        self.assertFalse(self.x.service.relations.duels)

        fresh = self.submit_main(flow + 1)
        self.poll(self.b)
        self.assertTrue(fresh.target_committed and fresh.ack.accepted and fresh.ack.value['hit'], fresh.ack)
        self.assertIs(fresh.request.source if owner is self.a else fresh.request.target, current)
        self.assertIsNone(fresh.ack.value['wudu_soul_ready'])
        self.assertEqual(self.read_ready(), {})
        self.poll(self.a)
        self.assertEqual(fresh.status, 'settled')
        new = self.read_mark()
        self.assertEqual(fresh.ack.value['wudu_soul_planted'], new)
        self.assertEqual(new['battlefield'], old['battlefield'])
        self.assertEqual(self.source9(), power)
        self.assertAlmostEqual(self.projected_factor(), 1.05)
        hp = self.b.state()['hp']
        self.assertLess(self.x.now, middle['until'])
        self.assertLess(middle['until'], new['until'])
        self.at(middle['until'])
        with (
            patch.object(self.a.store, '_commit', wraps=self.a.store._commit) as source_writer,
            patch.object(self.b.store, '_commit', wraps=self.b.store._commit) as target_writer,
        ):
            for _ in range(3):
                self.poll(self.a)
                self.poll(self.b)
            self.assertEqual(source_writer.call_count, 0)
            self.assertEqual(target_writer.call_count, 0)
        self.assertFalse(burst.target_committed)
        self.assertEqual(self.b.state()['hp'], hp)
        self.assertEqual(self.source9(), power)
        self.assertEqual(self.read_mark(), new)
        self.assertEqual(self.read_ready(), {})
        self.assertEqual(self.a.call(lambda: set(self.a.c.player_combat.wudu_souls)), {new['id']})
        self.assertTrue(all(job is burst for job in self.souls()))
        self.assertAlmostEqual(self.projected_factor(), 1.05)
        self.assertEqual(self.current_source_sides(), sides)
        self.assertEqual(self.wall[0], wall)

    def test_ready_retry_source_same_entry_rebind_cannot_damage_or_reward(self):
        self.check_ready_rebind(self.a, 25611)

    def test_ready_retry_target_same_entry_rebind_cannot_damage_or_reward(self):
        self.check_ready_rebind(self.b, 25613)


if __name__ == '__main__':
    unittest.main()
