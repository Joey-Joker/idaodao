"""金刚碎反向命中等待受方保存时，后撤只使用仍有效的原地形路径。"""
import concurrent.futures
import copy
import struct
import threading
import unittest
from unittest.mock import patch

from native_dungeon_packets import _cast_layout
from native_player_combat_skills import DAFA, SHANGSHAN
from static.skill_semantics.test_player_combat_shangshan import ShangshanTests
from static.world_mobs.test_world_mob_runtime import request


class RetreatSettlementTests(unittest.TestCase):
    setUp = ShangshanTests.setUp

    def pump(self, owner):
        self.x.sent[owner.e.actor].extend(owner.pump())

    def pending_counter(self, *, prior_motion=None):
        x = self.x

        if prior_motion is not None:
            def retain_prior_motion():
                entry = x.b.e
                scope = x.b.c.player_combat.tx.binding.scope
                state = entry.fresh_state(scope)
                state['status']['career_counter_motion_issued'] = copy.deepcopy(prior_motion)
                entry.scope, entry.state = scope, state
            x.b.call(retain_prior_motion)

        def armor():
            entry = x.a.e
            scope = x.a.c.player_combat.tx.binding.scope
            state = entry.fresh_state(scope)
            state['status'].setdefault('career_effect_leases', {})['retreat-test-armor'] = dict(
                target=entry.actor, scope=scope, source=18150001, kind='superarmor',
                until=x.now + 6, modifiers={'immune_control': 1})
            entry.scope, entry.state = scope, state

        x.a.call(armor)
        x.flush(2)
        x.b.dispatch(request(SHANGSHAN, 1610, 0, actor=x.b.e.actor, direction=0.))
        x.flush(2)
        x.a.dispatch(request(DAFA, 1611, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.flush(5)

        def answer():
            job = x.b.c.player_combat.counter_ground
            self.assertIsNotNone(job)
            self.assertEqual(len(job.points), 4)
            self.assertTrue(x.b.terrain.receive(dict(kind='npc_height_result', request_id=job.ticket,
                scene=job.scope[2], actor=str(job.scope[0]), map_id=job.scope[1], points=[
                    dict(point, ok=True, physical_z=3000, wire_z=1500, z_factor=2)
                    for point in job.points])))

        x.b.call(answer)
        self.pump(x.b)
        incoming, counter = x.service.transfers.jobs.values()
        self.assertEqual(incoming.status, 'settled')
        self.assertEqual(counter.status, 'pending')
        self.assertEqual(x.b.state()['entry']['status'].get('career_counter_motion_issued'), prior_motion)
        return counter

    def assert_settled_once(self, counter, hp_before, *, moves, prior_motion=None):
        x = self.x
        x.flush(2)
        self.assertEqual(counter.status, 'settled')
        self.assertTrue(counter.ack.accepted, counter.ack.error)
        self.assertGreater(counter.ack.value['plan']['damage'], 0)
        self.assertEqual(counter.ack.value['source_modifiers']['damage_factor'], 2.)
        hp = x.a.state()['hp']
        self.assertEqual(hp_before - hp[0], counter.ack.value['plan']['damage'])
        for actor in (x.a, x.b):
            packets = [p for p in x.sent[actor.e.actor] if p[8:16] == struct.pack('>II', 0x15f, SHANGSHAN)]
            self.assertEqual(sum(31 in _cast_layout(p)[3] for p in packets), moves,
                dict(actor=actor.e.actor, tags=[_cast_layout(p)[3] for p in packets],
                     receipt=x.b.state()['entry']['status'].get('career_counter_motion_issued')))
        receipt = x.b.state()['entry']['status'].get('career_counter_motion_issued')
        if moves:
            self.assertEqual(receipt['source_event'], counter.request.token)
        else:
            self.assertEqual(receipt, prior_motion)
        before = {actor.e.actor: len(x.sent[actor.e.actor]) for actor in (x.a, x.b)}
        for actor in (x.a, x.b):
            for packet in actor.call(lambda actor=actor: actor.c.player_combat.poll()):
                sent = actor.send(packet)
                if sent is not None:
                    x.sent[actor.e.actor].append(sent)
        self.assertEqual(x.a.state()['hp'], hp)
        self.assertEqual({actor.e.actor: len(x.sent[actor.e.actor]) for actor in (x.a, x.b)}, before)

    def test_committed_counter_keeps_damage_but_drops_retreat_after_horizontal_drift(self):
        x = self.x
        counter = self.pending_counter()
        hp = x.a.state()['hp'][0]
        self.pump(x.a)
        self.assertEqual(counter.status, 'acknowledged')
        x.b.x += 120
        x.b.call(x.b.sample)
        self.pump(x.b)
        self.assert_settled_once(counter, hp, moves=0)

    def test_committed_counter_keeps_damage_but_drops_retreat_after_vertical_drift(self):
        x = self.x
        counter = self.pending_counter()
        hp = x.a.state()['hp'][0]
        self.pump(x.a)
        self.assertEqual(counter.status, 'acknowledged')
        x.b.call(lambda: x.b.sample(height=200))
        self.pump(x.b)
        self.assert_settled_once(counter, hp, moves=0)

    def test_old_npc_motion_record_does_not_break_current_player_counter_delivery(self):
        x = self.x
        prior = dict(root=SHANGSHAN, flow=1600, generation=x.b.e.generation,
                     scope=x.b.c.player_combat.tx.binding.scope, endpoint=(10100, 19700, 1500, 0),
                     arrival_verified=False, policy='LOCAL prior NPC counter retreat')
        counter = self.pending_counter(prior_motion=prior)
        hp = x.a.state()['hp'][0]
        self.pump(x.a)
        x.b.x += 120
        x.b.call(x.b.sample)
        self.pump(x.b)
        self.assert_settled_once(counter, hp, moves=0, prior_motion=prior)

    def test_grounded_counter_store_failure_retries_with_one_retreat(self):
        x = self.x
        counter = self.pending_counter()
        hp = x.a.state()['hp'][0]
        before = x.a.state()
        commit = x.a.store._commit
        attempts = []

        def fail(draft):
            if counter.status == 'target_committing':
                attempts.append(counter.request.token)
                raise OSError('金刚碎受方保存失败')
            return commit(draft)

        with patch.object(x.a.store, '_commit', side_effect=fail):
            self.assertFalse(x.a.call(lambda: x.a.c.player_combat.poll()))
        self.assertEqual(attempts, [counter.request.token])
        self.assertEqual(counter.status, 'pending')
        self.assertEqual(x.a.state(), before)
        self.assertNotIn('career_counter_motion_issued', x.b.state()['entry']['status'])
        x.now += .26
        for actor in (x.a, x.b):
            actor.call(actor.sample)
        self.pump(x.a)
        self.pump(x.b)
        self.assert_settled_once(counter, hp, moves=1)

    def test_retreat_rebases_small_drift_in_wire_coordinates(self):
        x = self.x
        counter = self.pending_counter()
        hp = x.a.state()['hp'][0]
        self.pump(x.a)
        x.b.x += 60
        x.b.call(lambda: x.b.sample(height=80))
        self.pump(x.b)
        self.assert_settled_once(counter, hp, moves=1)
        for actor in (x.a, x.b):
            packet, = [p for p in x.sent[actor.e.actor]
                       if p[8:16] == struct.pack('>II', 0x15f, SHANGSHAN)
                       and 31 in _cast_layout(p)[3]]
            offset = _cast_layout(packet)[1] + 1
            self.assertEqual(packet[offset:offset + 2], bytes((31, 0)))
            points = [tuple(int.from_bytes(packet[n:n + 3], 'big') for n in range(start, start + 9, 3))
                      + (packet[start + 9],)
                      for start in range(offset + 5, offset + 5 + 10 * packet[offset + 4], 10)]
            self.assertEqual(points[0], (x.b.x, x.b.y, 1540, 0))
            self.assertEqual(points[-1], (10100, 19700, 1500, 0))

    def test_committed_counter_drops_retreat_when_sample_expires(self):
        x = self.x
        counter = self.pending_counter()
        hp = x.a.state()['hp'][0]
        self.pump(x.a)
        x.now += 1.01
        x.a.call(x.a.sample)
        self.assertIsNone(x.b.call(x.b.c.world_mobs._sample))
        self.pump(x.b)
        self.assert_settled_once(counter, hp, moves=0)

    def test_committed_counter_drops_retreat_after_layer_change(self):
        x = self.x
        counter = self.pending_counter()
        hp = x.a.state()['hp'][0]
        self.pump(x.a)

        def change_layer():
            sample = x.b.c.world_mobs._sample()
            sample['position'][3] = 1
            x.b.sequence += 1
            sample['placement_sequence'] = x.b.sequence
            self.assertTrue(x.b.terrain.receive(sample))

        x.b.call(change_layer)
        self.pump(x.b)
        self.assert_settled_once(counter, hp, moves=0)

    def test_slow_target_save_with_fresh_pose_keeps_one_retreat(self):
        x = self.x
        counter = self.pending_counter()
        hp = x.a.state()['hp'][0]
        entered, release = threading.Event(), threading.Event()
        commit = x.a.store._commit

        def slow(draft):
            if counter.status == 'target_committing':
                entered.set()
                if not release.wait(30):
                    raise AssertionError('金刚碎测试释放受方存档超时')
            return commit(draft)

        with patch.object(x.a.store, '_commit', side_effect=slow), concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            receiver = pool.submit(self.pump, x.a)
            try:
                self.assertTrue(entered.wait(15))
                x.now += 1.2
                x.b.call(x.b.sample)
                # 地形桥独立接收采样；受方socket线程此时仍在保存。
                x.a.sample()
                self.pump(x.b)
                self.assertEqual(counter.status, 'target_committing')
                self.assertNotIn('career_counter_motion_issued', x.b.state()['entry']['status'])
            finally:
                release.set()
            receiver.result(timeout=30)
        for actor in (x.a, x.b):
            actor.call(actor.sample)
        self.pump(x.b)
        self.assert_settled_once(counter, hp, moves=1)

    def test_closed_duel_before_counter_commit_issues_no_retreat(self):
        x = self.x
        counter = self.pending_counter()
        hp = x.a.state()['hp']
        x.b.call(lambda: x.service.relations.finish(x.b.c.player_combat.lease))
        x.flush(4)
        self.assertEqual(counter.status, 'settled')
        self.assertFalse(counter.ack.accepted)
        self.assertFalse(counter.target_committed)
        self.assertEqual(x.a.state()['hp'], hp)
        self.assertNotIn('career_counter_motion_issued', x.b.state()['entry']['status'])
        for packets in x.sent.values():
            self.assertFalse(any(31 in _cast_layout(p)[3] for p in packets
                                if p[8:16] == struct.pack('>II', 0x15f, SHANGSHAN)))

    def test_prepare_is_read_only_and_replayed_send_does_not_repeat_peer_retreat(self):
        from native_player_combat_counter import settle

        x = self.x
        counter = self.pending_counter()
        hp = x.a.state()['hp'][0]
        self.pump(x.a)

        def prepare_twice():
            owner = x.b.c.player_combat
            before = copy.deepcopy(owner.counter_sources)
            for _ in range(2):
                draft = settle(owner, counter.request, counter.ack)
                draft.validate()
                self.assertEqual(owner.counter_sources, before)
                self.assertNotIn('career_counter_motion_issued', x.b.e.state['status'])
            return owner.poll()

        packets = x.b.call(prepare_twice)
        visual = next(p for p in packets if p[8:16] == struct.pack('>II', 0x15f, SHANGSHAN))
        # 源方已结算但还没写socket，其他连接不能先看到后撤。
        self.pump(x.a)
        self.assertFalse(any(31 in _cast_layout(p)[3] for p in x.sent[x.a.e.actor]
                            if p[8:16] == struct.pack('>II', 0x15f, SHANGSHAN)))
        for packet in packets:
            sent = x.b.send(packet)
            if sent is not None:
                x.sent[x.b.e.actor].append(sent)
        self.assertIsNone(x.b.send(visual))
        self.assert_settled_once(counter, hp, moves=1)
