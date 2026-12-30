"""享乐请求生命周期；真实技能/召唤/地形桥，Store 仅记录提交。"""
from pathlib import Path
from types import SimpleNamespace as N
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fashion_couch as couch
from native_entry_skills import EntrySkills
from native_fashion_summons import FashionSummons, FUZHAO
from npc_terrain import TerrainBridge


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class CouchFixture:
    def __init__(self):
        self.now = 100.
        self.actor = (1 << 48) | 70008
        self.scene = 'a' * 32
        profile = dict(id=10, career=5, _role_gender=0,
                       _literal_book_skills=[couch.ROOT, FUZHAO], skill_entries=[])
        self.entry = EntrySkills(self.actor, profile, clock=lambda: self.now)
        self.commits, self.sent = [], []
        self.store = N(state=N(powers=[(100, 100), (100, 100)], travel=dict(pending=None)),
                       _commit=self.commits.append)
        self.c = N(profile=profile, active=[N(entry_skills=self.entry), None, N(store=self.store)],
                   session_nonce=self.scene, scene_ready=True, role=dict(actor_id=self.actor),
                   npcs=N(map_id=10001, scene=self.scene), instance_id=0, team=None, connection=None)
        self.terrain = TerrainBridge(clock=lambda: self.now)
        self.terrain.bind(self.sent.append)
        self.terrain.activate(self.scene, self.actor, 10001)
        self.manager = FashionSummons(self.c, self.terrain, lambda *a, **k: None, clock=lambda: self.now)
        self.sample()
        assert self.manager.handle(0x172, self.request(couch.ROOT, 1, ground=True)) == []
        self.answer(self.manager.pending['ticket'])
        assert self.manager.poll() == []
        query = next(e['payload'] for e in reversed(self.sent) if e['type'] == 'fashion_placement_query')
        self.sample()
        assert self.terrain.receive(dict(query, kind='fashion_placement_result', known=True,
                                         cylinder_ok=True, summon_ok=True))
        assert any(opcode(p) == 0x58d for p in self.manager.poll())
        self.group = self.manager.groups[couch.ROOT]
        bed, = self.group['actors']
        assert any(opcode(p) == 0x15f for p in self.manager.handle(0x172, self.request(couch.SIT[0], 2, selected=bed)))
        self.now += 10
        self.sample()

    def sample(self, x=10000):
        assert self.terrain.receive(dict(kind='npc_player_sample', scene=self.scene, actor=str(self.actor), map_id=10001,
            position=[x, 20000, 1500, 0], physical_position=[x, 20000, 3000], z_factor=2,
            native_status=dict(water=dict(known=True, value=False, status_enum=24, nodes=0, bytes=10, reason='dry fixture'),
                               battle=dict(known=True, value=False, actor_state=0, bytes=298, reason='scoped fixture'))))

    def request(self, spell, flow, selected=0, ground=False):
        if ground:
            body = struct.pack('>IIHB4iffQB', spell, spell, flow, 2, 0, 10020, 20000, 2100000000, 0., 0., selected, 0)
        else:
            body = struct.pack('>IIHBffQB', spell, spell, flow, 3, 0., 0., selected, 0)
        return struct.pack('>IIQQI', 28 + len(body), 0x172, 0x172, self.actor, 0x172) + body

    def reply(self, ticket):
        query = next(e['payload'] for e in reversed(self.sent)
                     if e['type'] == 'npc_height_query' and e['payload']['request_id'] == ticket)
        return dict(query, kind='npc_height_result', points=[dict(p, ok=True, wire_z=1500, physical_z=3000, z_factor=2)
                                                           for p in query['points']])

    def answer(self, ticket):
        assert self.terrain.receive(self.reply(ticket))

    def dance(self, ready=False, flow=3):
        self.sample()
        assert self.manager.handle(0x172, self.request(couch.DANCE, flow)) == []
        job = self.manager.pending
        assert job['spell'] == couch.DANCE
        assert job['ticket'] in self.terrain.waiting
        if ready:
            self.answer(job['ticket'])
        return job


class CouchLifecycleTests(unittest.TestCase):
    def assert_retired(self, f, job, commits):
        self.assertIsNone(f.manager.pending)
        self.assertNotIn(job['ticket'], f.terrain.waiting)
        self.assertNotIn(job['ticket'], f.terrain.results)
        self.assertNotIn('height_ticket', f.group['couch'])
        self.assertFalse(f.terrain.receive(f.reply(job['ticket'])), '已撤销票据仍接受晚回包')
        self.assertEqual(len(f.commits), commits)
        self.assertNotIn('show', f.group['couch'])
        self.assertNotIn((f.actor, couch.DANCE), f.manager.cooldowns)
        self.assertNotIn(job['key'], f.manager.seen)
        self.assertEqual(f.manager.poll(), [])

    def test_deadline_cancels_waiting_and_ready_tickets(self):
        for ready in (False, True):
            with self.subTest(ready=ready):
                f = CouchFixture()
                job = f.dance(ready)
                f.now = job['deadline']
                f.sample()
                replies = f.manager.poll()
                self.assertEqual(sum(opcode(p) == 0x17d for p in replies), 1)
                self.assert_retired(f, job, 2)

    def test_stand_supersedes_before_context_validation(self):
        for ready in (False, True):
            with self.subTest(ready=ready):
                f = CouchFixture()
                job = f.dance(ready)
                replies = f.manager.handle(0x172, f.request(couch.STAND, 4))
                self.assertTrue(any(opcode(p) == 0x15f for p in replies))
                self.assertTrue(any(opcode(p) == 0x17d for p in f.manager.poll()))
                self.assert_retired(f, job, 3)

    def test_scope_change_poll_cancels_group_ticket(self):
        for ready in (False, True):
            with self.subTest(ready=ready):
                f = CouchFixture()
                job = f.dance(ready)
                f.c.npcs.scene = 'b' * 32
                self.assertEqual(f.manager.poll(), [])
                self.assertNotIn(couch.ROOT, f.manager.groups)
                self.assert_retired(f, job, 2)

    def test_scope_change_request_cancels_group_ticket(self):
        for ready in (False, True):
            with self.subTest(ready=ready):
                f = CouchFixture()
                job = f.dance(ready)
                f.c.npcs.scene = 'b' * 32
                self.assertTrue(any(opcode(p) == 0x17d for p in f.manager.handle(0x172, f.request(couch.STAND, 4))))
                self.assertNotIn(couch.ROOT, f.manager.groups)
                self.assert_retired(f, job, 2)

    def test_clear_retains_ticket_ownership_after_pending_is_reset(self):
        for ready in (False, True):
            with self.subTest(ready=ready):
                f = CouchFixture()
                job = f.dance(ready)
                f.manager.clear()
                self.assertNotIn(couch.ROOT, f.manager.groups)
                self.assert_retired(f, job, 2)

    def test_group_expiry_cancels_group_ticket(self):
        for ready in (False, True):
            with self.subTest(ready=ready):
                f = CouchFixture()
                f.now = f.group['until'] - 1
                job = f.dance(ready)
                f.now += 1
                f.sample()
                f.manager.poll()
                self.assertNotIn(couch.ROOT, f.manager.groups)
                self.assert_retired(f, job, 2)

    def test_sender_disconnect_cancels_waiting_and_ready_tickets(self):
        for ready in (False, True):
            with self.subTest(ready=ready):
                f = CouchFixture()
                job = f.dance(ready)
                f.terrain.bind(None)
                self.assertTrue(any(opcode(p) == 0x17d for p in f.manager.poll()))
                self.assert_retired(f, job, 2)

    def test_movement_rejects_without_old_commit(self):
        for ready in (False, True):
            with self.subTest(ready=ready):
                f = CouchFixture()
                job = f.dance(ready)
                f.sample(x=10001)
                self.assertTrue(any(opcode(p) == 0x17d for p in f.manager.poll()))
                self.assert_retired(f, job, 2)

    def test_fuzhao_cancellation_still_cleans_ticket(self):
        for ready in (False, True):
            with self.subTest(ready=ready):
                f = CouchFixture()
                job = f.dance(ready)
                self.assertTrue(any(opcode(p) == 0x15f for p in f.manager.handle(0x172, f.request(FUZHAO, 4))))
                self.assertTrue(any(opcode(p) == 0x17d for p in f.manager.poll()))
                self.assert_retired(f, job, 3)

    def test_second_request_is_rejected_without_cancelling_first(self):
        f = CouchFixture()
        job = f.dance()
        self.assertEqual(f.manager.poll(), [])
        self.assertIs(f.manager.pending, job)
        self.assertEqual(f.manager.handle(0x172, f.request(couch.DANCE, 3)), [])
        self.assertTrue(any(opcode(p) == 0x17d for p in f.manager.handle(0x172, f.request(couch.DANCE, 4))))
        self.assertIs(f.manager.pending, job)
        f.answer(job['ticket'])
        replies = f.manager.poll()
        self.assertEqual(sum(opcode(p) == 0x58d for p in replies), 2)
        self.assertEqual(len(f.commits), 3)
        self.assertIsNone(f.manager.pending)
        self.assertNotIn(job['ticket'], f.terrain.waiting)
        self.assertNotIn(job['ticket'], f.terrain.results)
        self.assertNotIn('height_ticket', f.group['couch'])
        self.assertIn('show', f.group['couch'])
        self.assertEqual(f.manager.cooldowns[(f.actor, couch.DANCE)], f.now + 45)
        self.assertTrue(f.manager.seen[job['key']])
        self.assertEqual(f.manager.poll(), [])

    def test_expired_previous_show_does_not_cancel_new_request(self):
        f = CouchFixture()
        f.dance(ready=True)
        f.manager.poll()
        old_actors, _ = f.group['couch']['show']
        f.now += 45
        job = f.dance(flow=4)
        replies = f.manager.poll()
        self.assertEqual(sum(opcode(p) == 0x597 for p in replies), 2)
        self.assertIs(f.manager.pending, job)
        self.assertIn(job['ticket'], f.terrain.waiting)
        self.assertEqual(f.group['couch']['height_ticket'], job['ticket'])
        self.assertNotIn('show', f.group['couch'])
        f.answer(job['ticket'])
        self.assertEqual(sum(opcode(p) == 0x58d for p in f.manager.poll()), 2)
        self.assertNotEqual(f.group['couch']['show'][0], old_actors)
        self.assertNotIn('height_ticket', f.group['couch'])
        self.assertEqual(len(f.commits), 4)

    def test_timeout_allows_retry_with_same_flow(self):
        f = CouchFixture()
        job = f.dance()
        f.now = job['deadline']
        f.sample()
        f.manager.poll()
        self.assert_retired(f, job, 2)
        retry = f.dance(ready=True)
        self.assertNotEqual(job['ticket'], retry['ticket'])
        self.assertEqual(sum(opcode(p) == 0x58d for p in f.manager.poll()), 2)
        self.assertEqual(len(f.commits), 3)
        self.assertTrue(f.manager.seen[job['key']])

    def test_group_removal_preserves_unrelated_height_ticket(self):
        f = CouchFixture()
        job = f.dance(ready=True)
        unrelated = f.terrain.request(f.scene, f.actor, 10001, [dict(key='other', x=10000, y=20000, layer=0)], 1500)
        self.assertIsNotNone(unrelated)
        f.manager.clear_group(couch.ROOT)
        self.assert_retired(f, job, 2)
        self.assertIn(unrelated, f.terrain.waiting)

    def test_bad_ground_consumes_ticket_without_commit(self):
        f = CouchFixture()
        job = f.dance()
        reply = f.reply(job['ticket'])
        reply['points'][0]['ok'] = False
        self.assertTrue(f.terrain.receive(reply))
        self.assertTrue(any(opcode(p) == 0x17d for p in f.manager.poll()))
        self.assert_retired(f, job, 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
