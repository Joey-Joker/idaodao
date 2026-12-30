"""鱼乐公共投递的独立真实 socket 检查，不启动客户端。"""
from pathlib import Path
from types import SimpleNamespace
import select
import socket
import struct
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static/learning')]

from test_fashion_youyu_peers import A, B, member, view
from fashion_fish_views import FishCue
from fashion_youyu_peers import Peers
from native_buff_protocol import build_buff_add, build_buff_remove
from native_local_server import LocalServer
from native_raid_team import Registry, RaidTeam
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from skill_protocol import build_cast_visual_probe


class FishViewDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.
        self.registry = Registry(clock=lambda: self.now)
        self.peers = Peers(self.registry)
        self.fish = self.registry.fish_views
        self.clients = {}
        self.owner = self.online(A)
        self.guest = self.online(B)
        self.scope = (A, 10004, 'scene:' + str(A), 0)
        self.entry = SimpleNamespace(actor=A, profile={}, scope=self.scope, cancellation_serial=1,
                                     clock=lambda: self.now, state={'buffs': {str(A): {
                                         '400402': dict(serial=7, until=400.)}}})
        self.actor = (2 << 48) | 70003
        spawn = build_npc_spawn(NpcSpawn(self.actor, 20161011, 1200, 2000, 100,
                                        name='泡泡鱼', level=90, hp=(1000, 1000),
                                        camp=14, nature=3, lord_rid=A))
        self.group = dict(actors=(self.actor,), scope=self.scope, until=399.7,
                          fish=dict(entry=self.entry, buff=400402, serial=7,
                                    layer=0, position=(1200, 2000, 100), spawn=spawn))
        self.fish.register(self.owner, self.group, lambda: self.now)
        self.publish(self.owner, generation=id(self.entry))
        self.publish(self.guest)

    def online(self, actor):
        server, client = socket.socketpair()
        client.settimeout(1)
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        lease = self.registry.register(actor, 'fish-view-' + str(actor), server, member(actor),
                                       scene='scene:' + str(actor), ready=True)
        self.clients[lease.token] = client
        return lease

    def publish(self, lease, **kwargs):
        current = view(lease.actor, buffs=(), **kwargs)
        self.registry.publish(lease, member(lease.actor), scene=current.scope[2], ready=True)
        self.peers.publish(lease, current)
        return current

    def received(self, lease):
        client = self.clients[lease.token]
        packets = []
        def take(size):
            data = b''
            while len(data) < size:
                part = client.recv(size - len(data))
                self.assertTrue(part, 'temporary socket closed')
                data += part
            return data
        while select.select([client], [], [], .001)[0]:
            packets.append(take(struct.unpack('<I', take(4))[0]))
        return packets

    def poll(self):
        current = self.peers._view(self.guest)
        return self.fish.poll(self.guest, current.scope,
                              dict(position=current.position, physical_position=current.physical[:3]))

    def deliver(self, packets, *, coordinator=None):
        connection = self.registry.peers[self.guest.token].connection
        for packet in packets:
            if coordinator is None:
                self.fish.send(self.guest, connection, packet)
            else:
                LocalServer._send_response(None, connection, packet, coordinator)
        return self.received(self.guest)

    def show_player(self):
        connection = self.registry.peers[self.guest.token].connection
        for frame in self.peers.poll(self.guest):
            self.peers.send(self.guest, connection, frame)
        return self.received(self.guest)

    def visible(self):
        self.assertTrue(self.show_player())
        packets = self.poll()
        self.assertEqual([p.action for p in packets], ['spawn', 'birth'])
        self.assertEqual(self.deliver(packets), list(map(bytes, packets)))

    def cue(self):
        player = build_cast_visual_probe(20182603, A, 81, routine=0x101, target=self.actor)
        npc = build_cast_visual_probe(20182606, self.actor, 81, routine=0x101)
        return FishCue(npc, self.entry, self.scope, self.group, player)

    def action(self):
        cue = self.cue()
        self.fish.publish_action(self.owner, self.entry, cue)
        return cue, [p for p in self.poll() if p.action == 'cue']

    def test_real_coordinator_whitelist_reencodes_birth_remaining_time_and_receipts(self):
        from career_session import create_career_handlers

        peer = self.registry.peers[self.guest.token]
        coordinator = create_career_handlers(CORE / 'player_speed_candidate.dat',
                                            lambda *args, **kwargs: None)[0]
        coordinator.connection = peer.connection
        coordinator.session_nonce = peer.nonce
        coordinator.role = dict(actor_id=B)
        coordinator.scene_ready = True
        coordinator.npcs = SimpleNamespace(map_id=10004, scene=peer.scene)
        coordinator.active = [None, None, None]
        coordinator.team_member = lambda: peer.member
        coordinator.team = RaidTeam(self.registry, coordinator, lambda *args, **kwargs: None)
        self.assertIs(coordinator.team.lease, self.guest)
        packets = self.poll()
        observed = packets[0].view
        self.assertEqual((observed.spawned, observed.birth), (False, False))
        self.now += .5
        self.assertEqual(self.deliver(packets, coordinator=coordinator), [
            bytes(packets[0]), build_buff_add(self.actor, 400401, A, 1, 299200)])
        self.assertEqual((observed.spawned, observed.birth), (True, True))
        self.assertEqual(self.deliver(packets, coordinator=coordinator), [])

    def test_birth_needs_actual_spawn_and_failed_writes_never_ack_any_phase(self):
        packets = self.poll()
        observed = packets[0].view
        self.assertEqual(self.deliver([packets[1]]), [])
        self.assertFalse(observed.birth)
        for packet in packets:
            before = observed.spawned, observed.birth
            with patch.object(socket.socket, 'sendall', side_effect=OSError('test write failed')):
                with self.assertRaisesRegex(OSError, 'test write failed'):
                    self.deliver([packet])
            self.assertEqual((observed.spawned, observed.birth), before)
            self.assertEqual(self.deliver([packet]), [bytes(packet)])
        self.publish(self.guest, physical=(7000, 2000, 100, 0), position=(7000, 2000, 100, 0))
        cleanup = self.poll()
        self.assertEqual([p.action for p in cleanup], ['clear_birth', 'leave'])
        self.assertEqual(self.deliver(cleanup[::-1][:1]), [])
        for packet in cleanup:
            before = observed.spawned, observed.birth, self.actor in self.fish.views[self.guest.token]
            with patch.object(socket.socket, 'sendall', side_effect=OSError('test write failed')):
                with self.assertRaisesRegex(OSError, 'test write failed'):
                    self.deliver([packet])
            self.assertEqual((observed.spawned, observed.birth,
                              self.actor in self.fish.views[self.guest.token]), before)
            self.assertEqual(self.deliver([packet]), [bytes(packet)])
        self.assertEqual(self.deliver(cleanup), [])

    def test_owner_response_hook_requires_actual_npc_write_then_sends_player_before_fish(self):
        from fashion_youyu_cast import Casts, Owner

        self.visible()
        host = SimpleNamespace(c=SimpleNamespace(active=[SimpleNamespace(entry_skills=self.entry)],
                                                profile=self.entry.profile), mall=SimpleNamespace(actor=A))
        owner = Owner(Casts(self.peers), self.owner, self.entry, lambda: None, host)
        cue = self.cue()
        owner._reply_packets.extend((cue.player_visual, cue))
        session = SimpleNamespace(send_owned_response=lambda connection, packet: False,
                                  response_sent=owner.response_sent)
        connection = self.registry.peers[self.owner.token].connection
        with patch.object(owner, 'publish_current', return_value=True) as publication:
            LocalServer._send_response(None, connection, cue.player_visual, session)
            self.assertEqual(self.received(self.owner), [cue.player_visual])
            self.assertFalse(cue.published)
            self.assertEqual(self.fish.actions, {})
            with patch.object(socket.socket, 'sendall', side_effect=OSError('test write failed')):
                with self.assertRaisesRegex(OSError, 'test write failed'):
                    LocalServer._send_response(None, connection, cue, session)
            self.assertFalse(cue.published)
            self.assertIs(owner._reply_packets[0], cue)
            publication.assert_not_called()
            LocalServer._send_response(None, connection, cue, session)
            self.assertEqual(self.received(self.owner), [bytes(cue)])
            publication.assert_called_once()
            self.assertTrue(cue.published)
        paired = [p for p in self.poll() if p.action == 'cue']
        self.assertEqual([p.mark[1] for p in paired], [0, 1])
        self.assertEqual(self.deliver([paired[1]]), [])
        for packet in paired:
            before = packet.view.cues.copy()
            with patch.object(socket.socket, 'sendall', side_effect=OSError('test write failed')):
                with self.assertRaisesRegex(OSError, 'test write failed'):
                    self.deliver([packet])
            self.assertEqual(packet.view.cues, before)
            self.assertEqual(self.deliver([packet]), [bytes(packet)])
        self.assertEqual(self.deliver(paired), [])
        self.assertEqual(list(map(bytes, paired)), [cue.player_visual, bytes(cue)])

    def test_polled_or_failed_player_enter_cannot_authorize_action(self):
        self.deliver(self.poll())
        frame, = self.peers.poll(self.guest)
        with patch.object(socket.socket, 'sendall', side_effect=OSError('test enter failed')):
            with self.assertRaisesRegex(OSError, 'test enter failed'):
                self.peers.send(self.guest, self.registry.peers[self.guest.token].connection, frame)
        cue, paired = self.action()
        self.assertEqual(paired, [])
        self.assertEqual(self.fish.actions, {})
        self.show_player()
        self.assertEqual([p for p in self.poll() if p.action == 'cue'], [])
        self.assertTrue(cue.published)
        self.assertEqual(len(self.action()[1]), 2)

    def test_polled_fish_birth_cannot_authorize_action(self):
        self.show_player()
        packets = self.poll()
        self.deliver(packets[:1])
        self.assertFalse(packets[0].view.birth)
        self.assertEqual(self.action()[1], [])
        self.deliver(packets[1:])
        self.assertEqual(len(self.action()[1]), 2)

    def test_fish_out_of_view_with_visible_player_revokes_queued_cue_before_reentry(self):
        self.visible()
        _, paired = self.action()
        # 距角色 4900、距鱼 5100，角色仍可见而鱼已经出视野。
        self.publish(self.guest, physical=(-3900, 2000, 100, 0), position=(-3900, 2000, 100, 0))
        self.assertTrue(self.peers._visible(self.peers._view(self.owner), self.peers._view(self.guest)))
        cleanup = self.poll()
        self.assertEqual([p.action for p in cleanup], ['clear_birth', 'leave'])
        self.assertEqual(self.fish.actions, {})
        self.assertEqual(self.deliver(paired), [])
        self.publish(self.guest)
        self.assertEqual(self.poll(), [])
        self.assertEqual(self.deliver(cleanup + paired), [])
        self.assertEqual(len(self.action()[1]), 2)

    def test_fish_send_checks_current_distance_even_before_next_fish_poll(self):
        self.visible()
        _, paired = self.action()
        self.publish(self.guest, physical=(-3900, 2000, 100, 0), position=(-3900, 2000, 100, 0))
        self.assertEqual(self.deliver(paired), [])
        self.publish(self.guest)
        self.assertEqual(self.deliver(paired), [])
        self.assertEqual([p for p in self.poll() if p.action == 'cue'], [])

    def test_completed_fish_leave_creates_new_view_and_never_replays_old_packets(self):
        self.visible()
        _, paired = self.action()
        old_view = paired[0].view
        self.publish(self.guest, physical=(-3900, 2000, 100, 0), position=(-3900, 2000, 100, 0))
        cleanup = self.poll()
        self.assertEqual(self.deliver(cleanup), [build_buff_remove(self.actor, 400401, 1),
                                                 build_npc_leave(self.actor)])
        self.publish(self.guest)
        reentry = self.poll()
        self.assertIsNot(reentry[0].view, old_view)
        self.assertEqual(self.deliver(reentry), list(map(bytes, reentry)))
        self.assertEqual(self.deliver(cleanup + paired), [])

    def test_player_leave_and_reentry_changes_actual_enter_receipt(self):
        self.visible()
        _, paired = self.action()
        key = self.peers._view(self.owner).key(self.owner)
        original = self.peers.shown_entries[self.guest.token][key]
        # 距鱼 4900、距源角色 5100，保持鱼可见，仅角色真正退场再重入。
        self.publish(self.guest, physical=(6100, 2000, 100, 0), position=(6100, 2000, 100, 0))
        self.show_player()
        self.assertNotIn(key, self.peers.shown_entries[self.guest.token])
        self.publish(self.guest)
        self.show_player()
        self.assertNotEqual(original, self.peers.shown_entries[self.guest.token][key])
        self.assertEqual(self.deliver(paired), [])

    def test_viewer_generation_change_rejects_old_pair(self):
        self.visible()
        _, paired = self.action()
        self.publish(self.guest, generation=B + 9)
        self.assertEqual(self.deliver(paired), [])
        self.assertEqual(self.fish.actions, {})

    def test_source_generation_change_rejects_old_pair(self):
        self.visible()
        _, paired = self.action()
        self.publish(self.owner, generation=id(self.entry) + 9)
        self.assertEqual(self.deliver(paired), [])
        self.assertEqual(self.fish.actions, {})

    def test_action_deadline_rejects_pair_with_fresh_player_snapshots(self):
        self.visible()
        _, paired = self.action()
        self.now += 1.01
        self.publish(self.owner, generation=id(self.entry))
        self.publish(self.guest)
        self.assertEqual(self.deliver(paired), [])
        self.assertEqual(self.fish.actions, {})

    def test_source_buff_serial_change_revokes_pair(self):
        self.visible()
        _, paired = self.action()
        self.entry.state['buffs'][str(A)]['400402']['serial'] += 1
        self.assertEqual(self.deliver(paired), [])
        self.assertEqual(self.fish.actions, {})

    def test_missing_source_buff_revokes_pair(self):
        self.visible()
        _, paired = self.action()
        del self.entry.state['buffs'][str(A)]['400402']
        self.assertEqual(self.deliver(paired), [])
        self.assertEqual(self.fish.actions, {})

    def test_expired_source_buff_revokes_pair(self):
        self.visible()
        _, paired = self.action()
        self.entry.state['buffs'][str(A)]['400402']['until'] = self.now
        self.assertEqual(self.deliver(paired), [])
        self.assertEqual(self.fish.actions, {})

    def test_viewer_scene_change_revokes_old_npc_and_action_packets(self):
        self.visible()
        _, paired = self.action()
        self.publish(self.guest, scope=(B, 10004, 'replacement-scene', 0))
        self.assertEqual(self.deliver(paired), [])
        replacement = self.poll()
        self.assertEqual([p.action for p in replacement], ['spawn', 'birth'])
        self.assertEqual(self.deliver(replacement), list(map(bytes, replacement)))
        self.assertEqual(self.deliver(paired), [])

    def test_source_scene_change_retires_fish_and_revokes_pair(self):
        self.visible()
        _, paired = self.action()
        self.publish(self.owner, generation=id(self.entry), scope=(A, 10004, 'replacement-scene', 0))
        self.assertEqual(self.deliver(paired), [])
        cleanup = self.poll()
        self.assertEqual([p.action for p in cleanup], ['clear_birth', 'leave'])
        self.assertEqual(self.deliver(cleanup), list(map(bytes, cleanup)))

    def test_source_reset_revokes_pair_before_dereferencing_removed_state(self):
        self.visible()
        _, paired = self.action()
        # Entry.reset 的真实顺序为 cancel、state=None、scope=None。
        self.entry.cancellation_serial += 1
        self.entry.state = None
        self.entry.scope = None
        self.assertEqual(self.deliver(paired), [])
        self.assertEqual(self.fish.actions, {})

    def test_owner_unregister_retracts_group_actions_and_old_role_does_not_revive(self):
        self.visible()
        _, paired = self.action()
        self.registry.unregister(self.owner)
        self.assertNotIn(self.actor, self.fish.groups)
        self.assertNotIn(self.actor, self.fish.actions)
        self.assertEqual(self.deliver(paired), [])
        cleanup = self.poll()
        self.assertEqual(self.deliver(cleanup), [build_buff_remove(self.actor, 400401, 1),
                                                 build_npc_leave(self.actor)])
        replacement = self.online(A)
        self.assertIsNot(replacement, self.owner)
        self.assertEqual(self.poll(), [])
        self.assertEqual(self.deliver(paired + cleanup), [])

    def test_expiry_suppresses_pending_spawn(self):
        queued = self.poll()
        self.now = self.group['until']
        self.publish(self.owner, generation=id(self.entry))
        self.publish(self.guest)
        self.assertEqual(self.deliver(queued), [])
        self.assertFalse(queued[0].view.spawned)
        self.assertEqual(self.poll(), [])
        self.assertNotIn(self.actor, self.fish.views.get(self.guest.token, {}))

    def test_expiry_retires_only_delivered_fish(self):
        self.visible()
        self.now = self.group['until']
        self.publish(self.owner, generation=id(self.entry))
        self.publish(self.guest)
        cleanup = self.poll()
        self.assertEqual([p.action for p in cleanup], ['clear_birth', 'leave'])
        self.assertEqual(self.deliver(cleanup), list(map(bytes, cleanup)))
        self.assertEqual(self.poll(), [])


class FishPublicRouteTests(unittest.TestCase):
    def test_actual_summon_and_action_reach_observer_after_owner_response(self):
        import test_fashion_youyu_auto_session as auto
        import fashion_fish_skills as fish
        from test_fashion_panda_summons import request as placement_cast
        from test_fashion_youyu_cast import request as action_cast

        # 仅调用现成夹具的这一条路径，不继承或执行其大型测试类。
        base = auto.YouyuAutoSessionTests
        for name in ('fresh', 'owned', 'ready', 'sample', 'pump', 'duet_pair', 'answer_sheyue_height'):
            setattr(self, name, getattr(base, name).__get__(self))
        base.setUp(self)
        a, b, actor, _ = self.duet_pair(2490635, fish.ROOT, models=(0, 1), invite=False)
        manager = a.c.fashion_summons
        manager.clock = b.c.fashion_summons.clock = lambda: self.now
        self.pump(a, a.c.handle_request(0x172, placement_cast(actor=actor, spell=fish.ROOT)))
        self.answer_sheyue_height(a, manager.pending['ticket'])
        self.pump(a)
        query = next(job['payload'] for job in reversed(a.sent) if job['type'] == 'fashion_placement_query')
        self.sample(a)
        self.assertTrue(a.terrain.receive(dict(query, kind='fashion_placement_result', known=True,
                                             cylinder_ok=True, summon_ok=True, sample_sequence=a.sequence)))
        original = self.pump(a)
        group = manager.groups[fish.ROOT]
        target, = group['actors']
        spawn, = [p for p in original if int.from_bytes(p[4:8], 'big') == 0x58d]
        observed = self.pump(b)
        birth = build_buff_add(target, 400401, actor, 1, fish.LEASE_MS)
        self.assertIn(spawn, observed)
        self.assertIn(birth, observed)
        self.assertLess(observed.index(spawn), observed.index(birth))
        self.sample(a)
        replies = a.c.handle_request(0x172, action_cast(actor, target, sid=20182603, flow=81))
        player, cue = [p for p in replies if int.from_bytes(p[4:8], 'big') == 0x15f]
        self.assertIs(type(cue), FishCue)
        self.assertEqual(self.registry.fish_views.actions, {})
        self.assertNotIn(player, self.pump(b))
        self.pump(a, replies)
        self.assertTrue(cue.published)
        observed = self.pump(b)
        self.assertEqual([p for p in observed if p in (player, cue)], [bytes(player), bytes(cue)])
        self.assertFalse(any(p in (player, cue) for p in self.pump(b)))


if __name__ == '__main__':
    unittest.main()
