"""真实双 socket／owner、Entry 与封印快照验证切磋授权生命周期。"""
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace as NS
import copy
import socket
import struct
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from career_profiles import load_profiles
from fashion_youyu_effects import capture, permissions, _view_buffs
from fashion_youyu_peers import Peers
from native_entry_skills import EntrySkills
from native_skill_entries import entries_for_skills
from native_raid_team import Registry, TeamRejected
import native_player_combat_relation as relation
from static.learning.test_fashion_youyu_peers import Owner, A, B


def packet(actor, mid, body):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, 123, actor, mid) + body


class PlayerCombatRelationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = load_profiles(130)[0]
        cls.profile['skill_entries'] = [asdict(row) for row in entries_for_skills(
            cls.profile['skills'], career_resources=cls.profile['resources'])]

    def setUp(self):
        self.now = 100.
        self.registry = Registry(clock=lambda: self.now)
        self.peers = Peers(self.registry)
        self.casts = NS(transactions=NS(peers=self.peers), snapshots={})
        self.relations = relation.Relations(self.casts)
        self.a = Owner(self.peers, A)
        self.addCleanup(self.a.close)
        self.b = Owner(self.peers, B)
        self.addCleanup(self.b.close)
        for owner in (self.a, self.b):
            owner.client.settimeout(.05)
            owner.e = owner.call(lambda owner=owner: EntrySkills(
                owner.actor, copy.deepcopy(self.profile), clock=lambda: self.now))
            owner.current = replace(owner.current, generation=id(owner.e), buffs=(),
                                    role=(*owner.current.role[:3], 0, 130))
            self.refresh(owner)

    def context(self, owner):
        view = owner.current
        return dict(scope=view.scope, position=view.physical, wire_position=view.position,
                    powers=dict(view.powers), battle=False, native_status={},
                    original_native_facing_radians=view.direction)

    def refresh(self, owner):
        def read():
            state = owner.e.fresh_state(owner.current.scope)
            return _view_buffs(state, owner.actor), permissions(owner.e, state)
        buffs, learned = owner.call(read)
        owner.publish(replace(owner.current, buffs=buffs, learned=learned))
        self.casts.snapshots[owner.lease.token] = owner.call(
            lambda: capture(self.peers, owner.lease, owner.e, self.context(owner)))

    def advance(self, seconds):
        until = self.now + seconds
        while self.now < until:
            self.now = min(until, self.now + .5)
            self.refresh(self.a)
            self.refresh(self.b)

    def visible(self):
        self.assertEqual([f.kind for f in self.a.flush()], ['enter'])
        self.assertEqual([f.kind for f in self.b.flush()], ['enter'])

    def request(self, owner, action, target):
        raw = packet(owner.actor, 0x4650, struct.pack('>BQ', action, target))
        return owner.call(lambda: self.relations.request(owner.lease, 0x4650, raw))

    def frames(self, owner):
        return owner.call(lambda: self.relations.poll(owner.lease))

    def send(self, owner, raw):
        self.assertTrue(owner.call(lambda: self.relations.send(owner.lease, owner.server, raw)))
        self.assertEqual(owner.receive(), raw)

    def flush(self, owner):
        packets = self.frames(owner)
        for raw in packets:
            self.send(owner, raw)
        return packets

    def authorize(self, owner=None, target=B, root=relation.ROOT, flow=9):
        owner = self.a if owner is None else owner
        return owner.call(lambda: self.relations.authorize(owner.lease, target, root=root, flow=flow))

    def invite(self):
        self.visible()
        self.request(self.a, 0, B)
        source = self.flush(self.a)
        target = self.flush(self.b)
        self.assertTrue(any(p[12:] == struct.pack('>BQ', 0, A) for p in target))
        self.assertTrue(any(p.frame.kind == 'result' for p in source))
        return next(iter(self.relations.duels.values()))

    def prepared(self):
        duel = self.invite()
        self.request(self.b, 2, A)
        for owner in (self.a, self.b):
            delivered = self.flush(owner)
            cancel = [p for p in delivered if p.frame.kind == 'cancel_invite']
            self.assertEqual(len(cancel), 1)
            self.assertEqual(cancel[0][12:], struct.pack('>BiQQ', 1, 0, A, B))
        return duel

    def active(self):
        duel = self.prepared()
        self.advance(5.)
        starts = {}
        for owner in (self.a, self.b):
            starts[owner.actor] = next(p for p in self.flush(owner) if p.frame.kind == 'start')
        self.assertEqual(duel.started, {self.a.lease.token, self.b.lease.token})
        return duel, starts

    def test_both_original579_must_be_sent_before_invitation(self):
        entered = self.a.frames()[0]
        self.assertEqual(entered.kind, 'enter')
        with self.assertRaises((relation.Rejected, TeamRejected)):
            self.request(self.a, 0, B)
        self.a.send(entered)
        self.b.frames()
        with self.assertRaises((relation.Rejected, TeamRejected)):
            self.request(self.a, 0, B)
        self.b.flush()
        self.request(self.a, 0, B)
        self.assertEqual(len(self.relations.duels), 1)

    def test_only_recipient_can_accept_and_duplicate_requests_do_not_create_duel(self):
        duel = self.invite()
        with self.assertRaises(relation.Rejected):
            self.request(self.a, 2, B)
        with self.assertRaises(relation.Rejected):
            self.request(self.a, 0, B)
        self.assertFalse(duel.accepted)
        with self.assertRaises(relation.Rejected):
            self.authorize()
        self.request(self.b, 2, A)
        with self.assertRaises(relation.Rejected):
            self.request(self.b, 2, A)
        self.assertEqual(list(self.relations.duels.values()), [duel])
        self.assertTrue(duel.accepted)
        self.assertEqual(duel.starts, self.now + 5.)

    def test_prepare_five_seconds_then_both_actual_start_sends_authorize(self):
        duel = self.prepared()
        self.advance(4.999)
        self.assertFalse(any(p.frame.kind == 'start' for p in self.frames(self.a)))
        with self.assertRaises(relation.Rejected):
            self.authorize()
        self.advance(.001)
        first = next(p for p in self.frames(self.a) if p.frame.kind == 'start')
        second = next(p for p in self.frames(self.b) if p.frame.kind == 'start')
        self.assertEqual(first[12:], struct.pack('>BQ', 2, B))
        self.assertEqual(second[12:], struct.pack('>BQ', 2, A))
        with self.assertRaises(relation.Rejected):
            self.authorize()
        self.send(self.a, first)
        self.assertEqual(duel.started, {self.a.lease.token})
        with self.assertRaises(relation.Rejected):
            self.authorize()
        self.send(self.b, second)
        grant = self.authorize()
        self.assertIs(grant.source_snapshot, self.casts.snapshots[self.a.lease.token])
        self.assertIs(grant.target_snapshot, self.casts.snapshots[self.b.lease.token])
        self.assertIs(self.a.call(lambda: self.relations.validate(grant, self.a.lease)), grant)
        self.assertEqual(self.authorize(self.b, A).target.actor, A)

    def test_free_mode_sync_alone_does_not_bypass_unproved_protection(self):
        self.visible()
        for owner in (self.a, self.b):
            raw = packet(owner.actor, 0xC78, struct.pack('>i', 3))
            owner.call(lambda owner=owner, raw=raw: self.relations.request(owner.lease, 0xC78, raw))
            self.flush(owner)
        with self.assertRaisesRegex(relation.Rejected, '保护来源'):
            self.authorize()
        self.assertEqual(self.relations.grants, {})

    def test_free_mode_switch_uses_published_character_level(self):
        self.visible()
        lease = self.a.lease

        def publish(level):
            peer = self.registry._peer(lease, owner=True)
            self.registry.publish(lease, dict(peer.member, level=level), scene=peer.scene, ready=peer.ready)

        def switch(mode):
            raw = packet(lease.actor, 0xC78, struct.pack('>i', mode))
            self.a.call(lambda: self.relations.request(lease, 0xC78, raw))
            replies = self.flush(self.a)
            result, = (row for row in replies if row.frame.kind == 'mode')
            return struct.unpack('>ii', result[12:])

        self.flush(self.a)
        self.flush(self.b)
        self.a.call(lambda: publish(39))
        self.assertEqual(switch(3), (-120008, 1))
        self.assertNotIn(lease.token, self.relations.modes)
        self.assertFalse(self.flush(self.b))
        self.assertEqual(switch(1), (0, 1))
        self.a.call(lambda: publish(40))
        self.assertEqual(switch(3), (0, 3))
        update, = self.flush(self.b)
        self.assertEqual((update.frame.kind, update[23]), ('pk', 3))

    def test_pk_mode_is_resent_after_same_actor_leaves_and_reenters_visibility(self):
        self.visible()
        self.flush(self.a)
        self.flush(self.b)

        def switch(mode):
            value = packet(self.a.actor, 0xC78, struct.pack('>i', mode))
            self.a.call(lambda: self.relations.request(self.a.lease, 0xC78, value))
            self.flush(self.a)

        def cycle_visibility():
            initial = self.a.current
            far = (initial.position[0] + 6000, *initial.position[1:])
            self.a.current = replace(initial, position=far, physical=far)
            self.refresh(self.a)
            self.assertEqual([p.kind for p in self.b.flush()], ['leave'])
            self.a.current = initial
            self.refresh(self.a)
            self.assertEqual([p.kind for p in self.b.flush()], ['enter'])

        switch(3)
        update, = self.flush(self.b)
        self.assertEqual(update[23], 3)
        cycle_visibility()
        update, = self.flush(self.b)
        self.assertEqual(update[23], 3)
        self.assertEqual(self.flush(self.b), [])

        switch(1)
        old, = self.frames(self.b)
        cycle_visibility()
        self.assertTrue(self.b.call(lambda: self.relations.send(self.b.lease, self.b.server, old)))
        with self.assertRaises(socket.timeout):
            self.b.client.recv(1)
        current, = self.flush(self.b)
        self.assertEqual(current[23], 1)

    def test_maincity_protection_is_on_original_entry_then_tracks_boundary(self):
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        def move(owner, x, *, layer=0):
            point = (x, 229852, 100, layer)
            owner.current = replace(owner.current, scope=(owner.actor, 10002, owner.current.scope[2], 0),
                                    physical=point, position=point)
            self.refresh(owner)

        def flag(packets, actor):
            row, = (p for p in packets if p.frame.kind == 'pk'
                    and struct.unpack_from('>Q', p, 12)[0] == actor)
            decoder = CPU(row[12:])
            self.assertEqual(decoder.run(0x3ade570), (0, len(row) - 12))
            self.assertEqual(decoder.bytes(OUTPUT + 8, 3), bytes((1, 0, 6)))
            return decoder.read(OUTPUT + 21, 1)

        move(self.a, 301167)
        move(self.b, 301200)
        self.a.flush()
        entered, = self.b.flush()
        self.assertEqual(entered.kind, 'enter')
        cpu = CPU(entered.packet[12:])
        self.assertEqual(cpu.run(0x3ac6c70), (0, len(entered.packet) - 12))
        self.assertEqual(cpu.read(OUTPUT + 0x57aa, 1), 1)
        self.assertEqual(flag(self.flush(self.a), self.a.actor), 1)
        self.assertEqual(flag(self.flush(self.b), self.a.actor), 1)

        move(self.a, 301168)
        self.assertEqual(flag(self.flush(self.a), self.a.actor), 0)
        self.assertEqual(flag(self.flush(self.b), self.a.actor), 0)
        move(self.a, 301169)
        self.assertEqual(self.flush(self.b), [])

        move(self.a, 301167)
        stale, = self.frames(self.b)
        self.assertEqual(flag([stale], self.a.actor), 1)
        move(self.a, 301168)
        self.assertTrue(self.b.call(lambda: self.relations.send(self.b.lease, self.b.server, stale)))
        self.b.client.settimeout(.05)
        with self.assertRaises(socket.timeout):
            self.b.client.recv(1)
        self.assertEqual(self.flush(self.b), [])

        move(self.a, 301167, layer=1)
        self.assertEqual(self.flush(self.a), [])
        move(self.a, 301167)
        self.assertEqual(flag(self.flush(self.a), self.a.actor), 1)

    def test_maincity_rectangle_uses_inclusive_original_boundary(self):
        from native_player_pk_regions import maincity_protection

        scope = (self.a.actor, 10012, 'public', 0)
        self.assertEqual(maincity_protection(scope, (323663, 121891, 3000, 0)), 1)
        self.assertEqual(maincity_protection(scope, (323664, 121891, 3000, 0)), 0)
        self.assertEqual(maincity_protection((*scope[:3], 7), (323663, 121891, 3000, 0)), 0)
        self.assertEqual(maincity_protection(scope, (323663, 121891, 3000, 1)), 0)

    def test_only_reviewed_root_valid_flow_and_real_captured_snapshot(self):
        self.active()
        self.assertEqual(self.authorize(root=relation.DAFA).root, relation.DAFA)
        for root, flow in ((18108101, 9), (18101501, 9), (relation.ROOT, -1),
                           (relation.ROOT, 65536), (relation.ROOT, True)):
            with self.subTest(root=root, flow=flow), self.assertRaises(relation.Rejected):
                self.authorize(root=root, flow=flow)
        saved = self.casts.snapshots.pop(self.b.lease.token)
        with self.assertRaises(relation.Rejected):
            self.authorize()
        self.casts.snapshots[self.b.lease.token] = saved
        self.assertIs(self.authorize().target_snapshot, saved)

    def test_taibai_area_authorization_tracks_published_school_and_learned_skills(self):
        roots = (relation.TAIBAI_YUNTAI, relation.TAIBAI_XP, relation.TAIBAI_FEIYAN,
                 relation.TAIBAI_CANGLONG, relation.TAIBAI_HUIFENG, relation.TAIBAI_YULUO)
        profile = load_profiles(130)[1]
        profile['skill_entries'] = [asdict(row) for row in entries_for_skills(
            profile['skills'], career_resources=profile['resources'])]
        profile['_description_semantics_enabled'] = True
        self.a.e = self.a.call(lambda: EntrySkills(A, profile, clock=lambda: self.now))
        self.a.current = replace(self.a.current, generation=id(self.a.e), role=(*self.a.current.role[:3], 1, 130))
        self.refresh(self.a)
        self.active()
        for root in roots:
            with self.subTest(root=root):
                grant = self.authorize(root=root)
                self.assertEqual(grant.root, root)
                self.assertNotIn('_decoded_profile', vars(grant.source_snapshot))
                self.assertNotIn('_decoded_profile', vars(grant.target_snapshot))

        self.a.call(lambda: profile.update(skills=[s for s in profile['skills'] if s not in roots]))
        self.refresh(self.a)
        self.assertTrue(set(roots).issubset(self.a.current.learned))
        for root in roots:
            with self.subTest(unlearned=root), self.assertRaisesRegex(relation.Rejected, '已习得'):
                self.authorize(root=root)

    def test_finish_revokes_grants_and_replayed_start_cannot_reauthorize(self):
        duel, starts = self.active()
        grant = self.authorize()
        before = set(duel.started)
        self.assertTrue(self.a.call(lambda: self.relations.send(self.a.lease, self.a.server, starts[A])))
        with self.assertRaises(socket.timeout):
            self.a.receive()
        self.assertEqual(duel.started, before)
        self.a.call(lambda: self.relations.finish(self.a.lease))
        with self.assertRaises(relation.Rejected):
            self.a.call(lambda: self.relations.validate(grant, self.a.lease))
        for owner in (self.a, self.b):
            self.assertTrue(owner.call(lambda owner=owner: self.relations.send(owner.lease, owner.server, starts[owner.actor])))
            with self.assertRaises(socket.timeout):
                owner.receive()
            finish = [p for p in self.flush(owner) if p.frame.kind == 'finish']
            self.assertEqual(len(finish), 1)
            self.assertEqual(finish[0][12], 3)
        with self.assertRaises(relation.Rejected):
            self.authorize()
        self.assertEqual(self.relations.duels, {})
        self.assertEqual(self.relations.grants, {})

    def test_close_and_disconnect_revoke_current_relation(self):
        self.active()
        grant = self.authorize()
        self.b.call(lambda: self.relations.close(self.b.lease))
        self.b.call(lambda: self.registry.unregister(self.b.lease))
        with self.assertRaises((relation.Rejected, TeamRejected)):
            self.a.call(lambda: self.relations.validate(grant, self.a.lease))
        with self.assertRaises((relation.Rejected, TeamRejected)):
            self.authorize()
        self.assertEqual(self.relations.duels, {})

    def test_scene_change_and_new579_do_not_revive_old_grant(self):
        self.active()
        grant = self.authorize()
        old = self.b.current
        self.b.current = replace(old, scope=(B, old.scope[1], 'new-scene', 0))
        self.refresh(self.b)
        with self.assertRaises((relation.Rejected, TeamRejected)):
            self.a.call(lambda: self.relations.validate(grant, self.a.lease, check_snapshots=False))
        self.a.flush()
        self.b.flush()
        with self.assertRaises((relation.Rejected, TeamRejected)):
            self.a.call(lambda: self.relations.validate(grant, self.a.lease, check_snapshots=False))
        with self.assertRaises((relation.Rejected, TeamRejected)):
            self.authorize()

    def test_failed_actual_start_send_never_acknowledges_both_players(self):
        duel = self.prepared()
        self.advance(5.)
        first = next(p for p in self.frames(self.a) if p.frame.kind == 'start')
        second = next(p for p in self.frames(self.b) if p.frame.kind == 'start')
        self.send(self.a, first)
        self.b.call(lambda: self.b.server.shutdown(socket.SHUT_WR))
        with self.assertRaises(OSError):
            self.b.call(lambda: self.relations.send(self.b.lease, self.b.server, second))
        self.assertEqual(duel.started, {self.a.lease.token})
        self.assertIn(second.frame, self.relations.pending[self.b.lease.token])
        with self.assertRaises(relation.Rejected):
            self.authorize()

    def test_invite_timeout_clears_both_message_centers_without_authorization(self):
        self.invite()
        self.advance(relation.INVITE_SECONDS)
        for owner in (self.a, self.b):
            finished = [p for p in self.flush(owner) if p.frame.kind == 'finish']
            self.assertEqual(len(finished), 1)
            self.assertEqual(finished[0][12:], struct.pack('>BiQQ', 1, 0, A, B))
        with self.assertRaises(relation.Rejected):
            self.request(self.b, 2, A)
        with self.assertRaises(relation.Rejected):
            self.authorize()
        self.assertEqual(self.relations.grants, {})

    def test_decline_clears_invitation_and_cannot_be_replayed_as_acceptance(self):
        self.invite()
        self.request(self.b, 1, A)
        for owner in (self.a, self.b):
            delivered = self.flush(owner)
            canceled = [p for p in delivered if p.frame.kind == 'finish']
            self.assertEqual(len(canceled), 1)
            self.assertEqual(canceled[0][12:], struct.pack('>BiQQ', 1, 0, A, B))
        with self.assertRaises(relation.Rejected):
            self.request(self.b, 2, A)
        with self.assertRaises(relation.Rejected):
            self.authorize()
        self.assertEqual(self.relations.duels, {})

    def test_owner_thread_socket_and_recipient_cannot_be_substituted(self):
        self.invite()
        raw = self.request(self.b, 2, A)[0]
        with self.assertRaises(TeamRejected):
            self.relations.send(self.b.lease, self.b.server, raw)
        with self.assertRaises(relation.Rejected):
            self.b.call(lambda: self.relations.send(self.b.lease, self.a.server, raw))
        with self.assertRaises(relation.Rejected):
            self.a.call(lambda: self.relations.send(self.a.lease, self.a.server, raw))


if __name__ == '__main__':
    unittest.main()
