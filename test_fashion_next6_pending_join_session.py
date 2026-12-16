"""真实双连接的特殊JOIN票据取消、隔离与自动招募存档重试。"""
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
import copy
import json
import struct
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parent
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/learning')]

import test_fashion_youyu_auto_session as session
from test_fashion_panda_summons import request as ground_cast
import fashion_truth_feather as feather
import fashion_truth_feather_guest as visitor
import fashion_truth_feather_recruit as recruit
import fashion_mahjong_table as mahjong
from native_travel_catalog import route


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class PendingJoinSessionTests(unittest.TestCase):
    @contextmanager
    def room(self, kind):
        f = session.YouyuAutoSessionTests()
        f.setUp()
        try:
            book, root = (20200918, mahjong.ROOT) if kind == 'mahjong' else (2020143, feather.ROOT)
            owner, guest, actor, other = f.duet_pair(book, root, invite=False, source_level=130)
            for player in (owner, guest):
                player.c.fashion_summons.clock = lambda: f.now
            self.assertEqual(owner.c.handle_request(0x172, ground_cast(actor=actor, spell=root)), [])
            manager = owner.c.fashion_summons
            self.answer_height(owner, manager.pending['ticket'])
            f.pump(owner)
            query = next(row['payload'] for row in reversed(owner.sent)
                         if row['type'] == 'fashion_placement_query')
            f.sample(owner)
            self.assertTrue(owner.terrain.receive(dict(query, kind='fashion_placement_result',
                known=True, cylinder_ok=True, summon_ok=True if root == feather.ROOT else None,
                sample_sequence=owner.sequence)))
            self.assertIn(0x58d, map(opcode, f.pump(owner)))
            group = manager.groups[root]
            self.assertIn(group['room_spawn'], f.pump(guest))
            ctx = SimpleNamespace(f=f, owner=owner, guest=guest, actor=actor, other=other, group=group,
                receiver=guest.c.fashion_summons, entry=guest.c.active[0].entry_skills, kind=kind)
            if kind == 'automatic':
                for player, partner in ((owner, other), (guest, actor)):
                    store = player.c.active[2].store
                    draft = copy.deepcopy(store.state)
                    draft.social['tongxin'] = dict(partner=partner, id=41, created_at=1800000000)
                    store._commit(draft)
                    player.c.team.refresh_effects()
                entry = ctx.entry
                entry.scope = ctx.receiver._scope()
                entry.state = entry.fresh_state(entry.scope)
                entry.add_buff(entry.state, other, 402073, 0, [], lifetime='cosmetic-scene', literal_book=True)
                entry.state['buffs'][str(other)]['402073'].update(
                    literal_book_source=20201687, literal_book_anchor=20201687)
                self.refresh(ctx)
                out = owner.c.handle_request(0x172, self.cast(f, owner, recruit.FIND_TONGXIN, 40))
                self.assertIn(0x15f, map(opcode, f.pump(owner, out)))
                f.pump(guest)
                invited = f.registry.interaction_invites.feather_recruits[guest.c.team.lease.token]
                self.assertIsNotNone(invited.permit_serial)
                self.assertIsNone(ctx.receiver.pending)
                f.now = invited.due
                self.refresh(ctx)
                f.pump(guest)
                self.assertIs(ctx.receiver.pending['recruitment'], invited)
                ctx.request = None
            else:
                spell = next(iter(mahjong.JOIN)) if kind == 'mahjong' else visitor.JOIN
                if kind == 'manual':
                    entry = ctx.entry
                    entry.scope = ctx.receiver._scope()
                    entry.state = entry.fresh_state(entry.scope)
                    entry.add_buff(entry.state, other, visitor.PERMIT, 0, [],
                                   lifetime='cosmetic-scene', source=actor)
                ctx.request = self.cast(f, guest, spell, 41, group['room'].host)
                self.assertEqual(guest.c.handle_request(0x172, ctx.request), [])
            ctx.job = ctx.receiver.pending
            self.assertIsNotNone(ctx.job)
            self.assertIn(ctx.job['ticket'], guest.terrain.waiting)
            self.assertNotIn(ctx.job['ticket'], guest.terrain.results)
            self.assertNotIn('data', ctx.job)
            self.assertNotIn('space', ctx.job)
            self.assertEqual(ctx.job['spell'], next(iter(mahjong.JOIN)) if kind == 'mahjong' else visitor.JOIN)
            yield ctx
        finally:
            f.doCleanups()

    def cast(self, f, player, spell, flow, target=0):
        body = struct.pack('>IIHBffQB', spell, spell, flow, 3, 0., 0., target, 0)
        return f.owned(player, 0x172, body, flow=flow)

    def refresh(self, ctx):
        ctx.f.sample(ctx.owner)
        ctx.f.sample(ctx.guest, x=10010)
        ctx.f.pump(ctx.owner)

    def height_reply(self, player, ticket):
        query = next(row['payload'] for row in reversed(player.sent)
                     if row['type'] == 'npc_height_query' and row['payload']['request_id'] == ticket)
        points = [dict(p, ok=True, wire_z=1500, physical_z=3000, z_factor=2) for p in query['points']]
        return dict(query, kind='npc_height_result', points=points)

    def answer_height(self, player, ticket):
        self.assertTrue(player.terrain.receive(self.height_reply(player, ticket)))

    def released(self, ctx, job):
        self.assertIsNone(ctx.receiver.pending)
        self.assertNotIn(job['ticket'], ctx.guest.terrain.waiting)
        self.assertNotIn(job['ticket'], ctx.guest.terrain.results)
        self.assertNotIn(job['key'], ctx.receiver.seen)
        self.assertIsNone(ctx.receiver.feather_guest)
        self.assertIsNone(ctx.receiver.mahjong_seat)
        self.assertEqual(ctx.group['room'].slot_of(ctx.other), 0)
        self.assertEqual(ctx.receiver.cooldowns, {})
        self.assertFalse(ctx.guest.terrain.receive(self.height_reply(ctx.guest, job['ticket'])))

    def cancel_matrix(self, kind):
        for phase in ('waiting', 'ready'):
            for event in ('transfer', 'disconnect', 'deadline'):
                with self.subTest(kind=kind, phase=phase, event=event), self.room(kind) as ctx:
                    if phase == 'ready':
                        self.answer_height(ctx.guest, ctx.job['ticket'])
                        self.assertIn(ctx.job['ticket'], ctx.guest.terrain.results)
                    store = ctx.guest.c.active[2].store
                    before = store.path.read_bytes()
                    with patch.object(store, '_commit', wraps=store._commit) as writer:
                        if event == 'transfer':
                            ctx.guest.c.transfer_scene(route(39)['location'], prepare=False)
                        elif event == 'disconnect':
                            ctx.guest.c.close()
                        else:
                            ctx.f.now = ctx.job['deadline']
                            self.refresh(ctx)
                            denied = ctx.f.pump(ctx.guest, ctx.receiver.poll())
                            self.assertIn(0x17d, map(opcode, denied))
                        self.assertFalse(writer.called)
                    self.released(ctx, ctx.job)
                    self.assertEqual(store.path.read_bytes(), before)
                    if event == 'deadline':
                        ctx.f.pump(ctx.guest)
                        self.assertIsNone(ctx.receiver.pending)
                        self.assertEqual(ctx.group['room'].slot_of(ctx.other), 0)
                    print('NEXT6 ' + json.dumps(dict(kind=kind, phase=phase, event=event,
                        ticket=ctx.job['ticket'], released=True, committed=False), ensure_ascii=False), flush=True)

    def test_manual_feather_waiting_ready_cancel_on_transfer_disconnect_and_deadline(self):
        self.cancel_matrix('manual')

    def test_automatic_feather_waiting_ready_cancel_on_transfer_disconnect_and_deadline(self):
        self.cancel_matrix('automatic')

    def test_mahjong_waiting_ready_cancel_on_transfer_disconnect_and_deadline(self):
        self.cancel_matrix('mahjong')

    def other_queries(self, ctx):
        terrain = ctx.guest.terrain
        ctx.placement = terrain.enable_fashion_placement()
        scope = ctx.receiver._scope()
        tickets = []
        for ready in (False, True):
            ticket = terrain.request(scope[2], scope[0], scope[1],
                                     [dict(key='unrelated', x=10000, y=20000, layer=0)], 1500)
            self.assertIsNotNone(ticket)
            if ready:
                self.answer_height(ctx.guest, ticket)
            tickets.append((ticket, ready))
        spaces = []
        for ready in (False, True):
            ticket = ctx.placement.request(scope[2], scope[0], scope[1],
                                                    20200822, [10000., 20000., 3000.])
            self.assertIsNotNone(ticket)
            if ready:
                query = ctx.placement.waiting[ticket]['payload']
                self.assertTrue(terrain.receive(dict(query, kind='fashion_placement_result',
                    known=True, cylinder_ok=True, summon_ok=True)))
            spaces.append((ticket, ready))
        return tickets, spaces

    def test_explicit_clear_isolates_other_queries_and_same_flow_can_join(self):
        for kind in ('manual', 'automatic', 'mahjong'):
            for phase in ('waiting', 'ready'):
                with self.subTest(kind=kind, phase=phase), self.room(kind) as ctx:
                    if phase == 'ready':
                        self.answer_height(ctx.guest, ctx.job['ticket'])
                    heights, spaces = self.other_queries(ctx)
                    other_height_waiting = {key: ctx.guest.terrain.waiting[key] for key, _ in heights}
                    other_height_results = {key: ctx.guest.terrain.results[key] for key, ready in heights if ready}
                    other_space_waiting = {key: ctx.placement.waiting[key] for key, _ in spaces}
                    other_space_results = {key: ctx.placement.results[key] for key, ready in spaces if ready}
                    store = ctx.guest.c.active[2].store
                    with patch.object(store, '_commit', wraps=store._commit) as writer:
                        ctx.f.pump(ctx.guest, ctx.receiver.clear())
                    self.assertFalse(writer.called)
                    self.released(ctx, ctx.job)
                    for key, value in other_height_waiting.items():
                        self.assertEqual(ctx.guest.terrain.waiting[key], value)
                    for key, value in other_height_results.items():
                        self.assertEqual(ctx.guest.terrain.results[key], value)
                    for key, value in other_space_waiting.items():
                        self.assertEqual(ctx.placement.waiting[key], value)
                    for key, value in other_space_results.items():
                        self.assertEqual(ctx.placement.results[key], value)
                    self.assertNotIn(heights[0][0], ctx.guest.terrain.results)
                    self.assertNotIn(spaces[0][0], ctx.placement.results)
                    if kind != 'automatic':
                        visible = ctx.f.pump(ctx.guest, ctx.receiver.poll())
                        self.assertIn(ctx.group['room_spawn'], visible)
                        self.assertEqual(ctx.guest.c.handle_request(0x172, ctx.request), [])
                        retry = ctx.receiver.pending
                        self.assertNotEqual(retry['ticket'], ctx.job['ticket'])
                        self.answer_height(ctx.guest, retry['ticket'])
                        if kind == 'manual':
                            ctx.f.now = retry['settle_at']
                            self.refresh(ctx)
                        with patch.object(store, '_commit', wraps=store._commit) as writer:
                            joined = ctx.f.pump(ctx.guest, ctx.receiver.poll())
                        self.assertEqual(writer.call_count, 1)
                        self.assertIn(ctx.group['room'].sync(), joined)
                        self.assertIn(0xf, map(opcode, joined))
                        self.assertEqual(ctx.group['room'].slot_of(ctx.other), 2 if kind == 'manual' else 1)
                        self.assertTrue(ctx.receiver.seen[retry['key']])
                        self.assertIsNone(ctx.receiver.pending)
                        self.assertNotIn(retry['ticket'], ctx.guest.terrain.waiting)
                        self.assertNotIn(retry['ticket'], ctx.guest.terrain.results)
                        self.assertEqual(ctx.guest.c.handle_request(0x172, ctx.request), [])
                    print('NEXT6 ' + json.dumps(dict(kind=kind, phase=phase, event='clear',
                        unrelated_height_preserved=2, unrelated_placement_preserved=2,
                        same_flow_joined=kind != 'automatic'), ensure_ascii=False), flush=True)

    def test_automatic_recruit_store_failure_keeps_job_ground_and_retries_once(self):
        with self.room('automatic') as ctx:
            job = ctx.job
            self.answer_height(ctx.guest, job['ticket'])
            ctx.f.now = job['settle_at']
            self.refresh(ctx)
            store = ctx.guest.c.active[2].store
            before = store.path.read_bytes()
            before_entry = copy.deepcopy(ctx.entry.state)
            room = ctx.group['room']
            queries = sum(row['type'] == 'npc_height_query' for row in ctx.guest.sent)
            with patch.object(store, '_commit', side_effect=OSError('next6 actual Store boundary')) as writer:
                failed = ctx.f.pump(ctx.guest)
            self.assertEqual(writer.call_count, 1)
            self.assertIs(ctx.receiver.pending, job)
            self.assertIn('ground', job)
            self.assertNotIn(job['ticket'], ctx.guest.terrain.waiting)
            self.assertNotIn(job['ticket'], ctx.guest.terrain.results)
            self.assertEqual(store.path.read_bytes(), before)
            self.assertEqual(ctx.entry.state, before_entry)
            self.assertIs(ctx.group['room'], room)
            self.assertNotIn(job['key'], ctx.receiver.seen)
            self.assertEqual(ctx.receiver.cooldowns, {})
            self.assertFalse(any(opcode(p) in (0x15f, 0xf, 0x17d) for p in failed))
            self.assertIn('402073', ctx.entry.state['buffs'][str(ctx.other)])
            with patch.object(store, '_commit', wraps=store._commit) as writer:
                joined = ctx.f.pump(ctx.guest)
                repeated = ctx.f.pump(ctx.guest)
            self.assertEqual(writer.call_count, 1)
            self.assertEqual(sum(row['type'] == 'npc_height_query' for row in ctx.guest.sent), queries)
            self.assertEqual(ctx.group['room'].slot_of(ctx.other), 2)
            self.assertIn(ctx.group['room'].sync(), joined)
            self.assertIn(0xf, map(opcode, joined))
            self.assertIn(0x15f, map(opcode, joined))
            self.assertFalse(any(opcode(p) in (0x15f, 0xf) for p in repeated))
            self.assertIsNone(ctx.receiver.pending)
            self.assertIsNotNone(ctx.receiver.feather_guest)
            self.assertNotIn('402073', ctx.entry.state['buffs'][str(ctx.other)])
            self.assertTrue(ctx.receiver.seen[job['key']])
            self.assertIn((ctx.other, 20201485), ctx.receiver.cooldowns)
            self.assertNotIn(ctx.guest.c.team.lease.token, ctx.f.registry.interaction_invites.feather_recruits)
            print('NEXT6 ' + json.dumps(dict(kind='automatic', event='Store_failure_then_retry',
                same_job=True, cached_ground=True, new_height_queries=0, successful_commits=1),
                ensure_ascii=False), flush=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
