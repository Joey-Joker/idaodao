"""享榻公共视图的独立真实 socket 检查，不启动客户端。"""
from pathlib import Path
from types import SimpleNamespace
import select
import socket
import struct
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from fashion_couch_views import CouchCue, ROOT
from fashion_youyu_peers import Buff, Peers, View
from native_buff_protocol import build_buff_add, build_buff_remove
from native_local_server import LocalServer
from native_raid_team import Registry, RaidTeam
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe

A = (1 << 48) | 70001
B = A + 1


class CouchViewTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.
        self.registry = Registry(clock=lambda: self.now)
        self.peers = Peers(self.registry)
        self.beds = self.registry.couch_views
        self.dancers = self.registry.couch_dancers
        self.clients = {}
        self.owner = self.online(A)
        self.guest = self.online(B)
        self.scope = self.scope_of(self.owner)
        self.entry = SimpleNamespace(actor=A, profile={}, scope=self.scope, cancellation_serial=1,
                                     clock=lambda: self.now, state={'buffs': {str(A): {}}})
        self.bed = (2 << 48) | 70010
        self.group = dict(actors=(self.bed,), scope=self.scope, until=400., owned_buffs=(),
                          couch=dict(entry=self.entry, store=object(), sender=object(), layer=0,
                                     point=(1200, 2000, 100), position=(1200, 2000, 100),
                                     spawn=self.spawn(self.bed, 20161042), marks={}))
        self.beds.register(self.owner, self.group, lambda: self.now)
        self.publish(self.owner)
        self.publish(self.guest)

    def member(self, actor):
        return dict(actor=actor, name='享榻临时' + str(actor), map_id=10004, instance=0, x=1000, y=2000,
                    hp=100, max_hp=100, mp=100, max_mp=100, dingli=10, max_dingli=10, career=5,
                    level=130, gender=0, gongli=100, zhanli=100)

    def online(self, actor):
        server, client = socket.socketpair()
        client.settimeout(1)
        self.addCleanup(server.close)
        self.addCleanup(client.close)
        lease = self.registry.register(actor, 'couch-view-' + str(actor), server, self.member(actor),
                                       scene='scene:' + str(actor), ready=True)
        self.clients[lease.token] = client
        return lease

    def scope_of(self, lease):
        peer = self.registry.peers[lease.token]
        return lease.actor, peer.member['map_id'], peer.scene, peer.member['instance']

    def publish(self, lease, **overrides):
        role = dict(actor_id=lease.actor, name=self.member(lease.actor)['name'], career=5,
                    level=130, model=bytes(264))
        fields = dict(scope=self.scope_of(lease), generation=id(self.entry) if lease is self.owner else B,
                      physical=(1000, 2000, 100, 0), position=(1000, 2000, 100, 0), direction=1.,
                      speed_info=(500, 300, 1000, 1000, 0), powers={0: (100, 100), 1: (100, 100)},
                      equipment=(0,) * 51, learned=(), buffs=())
        fields.update(overrides)
        current = View.create(role, **fields)
        member = self.member(lease.actor)
        member.update(map_id=current.scope[1], instance=current.scope[3])
        self.registry.publish(lease, member, scene=current.scope[2], ready=True)
        self.peers.publish(lease, current)
        return current

    def spawn(self, actor, template, *, x=1200):
        return build_npc_spawn(NpcSpawn(actor, template, x, 2000, -12345, layer=0, name='临时享榻',
                                        level=90, hp=(1000, 1000), camp=14, nature=3, lord_rid=A))

    def received(self, lease):
        client = self.clients[lease.token]
        def take(size):
            data = b''
            while len(data) < size:
                part = client.recv(size - len(data))
                self.assertTrue(part)
                data += part
            return data
        out = []
        while select.select([client], [], [], .001)[0]:
            out.append(take(struct.unpack('<I', take(4))[0]))
        return out

    def poll(self, service=None, *, sample=True):
        current = self.peers._view(self.guest)
        terrain = (dict(position=current.position, physical_position=current.physical[:3])
                   if sample else None)
        return (self.beds if service is None else service).poll(self.guest, current.scope, terrain)

    def deliver(self, packets, *, coordinator=None):
        connection = self.registry.peers[self.guest.token].connection
        for packet in packets:
            if coordinator is None:
                packet.delivery.send(self.guest, connection, packet)
            else:
                LocalServer._send_response(None, connection, packet, coordinator)
        return self.received(self.guest)

    def show_bed(self):
        packets = self.poll()
        self.assertEqual([p.action for p in packets], ['spawn', 'birth'])
        self.assertEqual(self.deliver(packets), list(map(bytes, packets)))
        return packets[0].view

    def show_player(self):
        connection = self.registry.peers[self.guest.token].connection
        for frame in self.peers.poll(self.guest):
            self.peers.send(self.guest, connection, frame)
        self.assertTrue(self.received(self.guest))

    def install_show(self, *, offset=0, until=143., female_x=1200):
        actors = ((2 << 48) | (70020 + offset), (2 << 48) | (70021 + offset))
        records = [dict(actor=actor, spawn=self.spawn(actor, 20161043 + index, x=1200 if index == 0 else female_x),
                        position=(1200 if index == 0 else female_x, 2000, 100), layer=0,
                        birth_packet=None if index == 0 else build_buff_add(actor, 400265, actor, 1, 0, run_forever=True))
                   for index, actor in enumerate(actors)]
        show = (actors, until)
        self.group['couch']['show'] = show
        self.dancers.register_show(self.owner, self.group, records, lambda: self.now)
        return show, records

    def cue(self, spell=20164131):
        return CouchCue(build_cast_visual_probe(spell, A, 81, routine=0x101, target=self.bed),
                        self.entry, self.scope, self.group)

    def action(self):
        cue = self.cue()
        self.beds.publish_action(self.owner, self.entry, cue)
        return cue, [p for p in self.poll() if p.action == 'cue']

    def far(self):
        self.publish(self.guest, physical=(8000, 2000, 100, 0), position=(8000, 2000, -12345, 0))

    def test_registry_coordinator_routes_bed_and_dancers_and_recomputes_remaining(self):
        from career_session import create_career_handlers
        peer = self.registry.peers[self.guest.token]
        c = create_career_handlers(CORE / 'player_speed_candidate.dat', lambda *a, **k: None)[0]
        c.connection, c.session_nonce = peer.connection, peer.nonce
        c.role, c.scene_ready = dict(actor_id=B), True
        c.npcs = SimpleNamespace(map_id=10004, scene=peer.scene)
        c.active = [None, None, None]
        c.team_member = lambda: peer.member
        c.team = RaidTeam(self.registry, c, lambda *a, **k: None)
        packets = self.poll()
        self.now += .5
        self.assertEqual(self.deliver(packets, coordinator=c),
                         [bytes(packets[0]), build_buff_add(self.bed, 400261, self.bed, 1, 299500)])
        show, records = self.install_show()
        self.assertEqual(self.deliver(self.poll(self.dancers), coordinator=c),
                         [records[0]['spawn'], records[1]['spawn'], records[1]['birth_packet']])
        self.assertEqual(self.deliver(packets, coordinator=c), [])

    def test_birth_requires_spawn_and_failed_socket_never_advances_receipts(self):
        packets = self.poll()
        view = packets[0].view
        self.assertEqual(self.deliver(packets[1:]), [])
        for packet in packets:
            before = view.spawned, view.birth
            with patch.object(socket.socket, 'sendall', side_effect=OSError('test write failed')):
                with self.assertRaisesRegex(OSError, 'test write failed'):
                    self.deliver([packet])
            self.assertEqual((view.spawned, view.birth), before)
            self.assertEqual(self.deliver([packet]), [bytes(packet)])
        self.assertEqual((view.spawned, view.birth), (True, True))

    def test_no_owner_receipt_is_invented(self):
        self.assertNotIn(self.owner.token, self.beds.views)
        current = self.peers._view(self.owner)
        self.assertEqual(self.beds.poll(self.owner, self.scope, dict(
            position=current.position, physical_position=current.physical[:3])), [])
        self.install_show()
        self.assertEqual(self.dancers.poll(self.owner, self.scope, dict(
            position=current.position, physical_position=current.physical[:3])), [])

    def test_pending_birth_and_spawn_are_suppressed_at_deadline(self):
        queued = self.poll()
        self.now = self.group['until']
        self.assertEqual(self.deliver(queued), [])
        self.publish(self.guest)
        self.assertEqual(self.poll(), [])

    def test_spawn_without_birth_only_leaves_after_expiry(self):
        packets = self.poll()
        self.deliver(packets[:1])
        self.now = self.group['until']
        self.publish(self.guest)
        cleanup = self.poll()
        self.assertEqual([p.action for p in cleanup], ['leave'])
        self.assertEqual(self.deliver(cleanup), [build_npc_leave(self.bed)])

    def test_reenter_cancels_queued_cleanup_without_duplicate_birth(self):
        self.show_bed()
        self.far()
        old = self.poll()
        self.assertEqual([p.action for p in old], ['clear_birth', 'leave'])
        self.publish(self.guest)
        self.assertEqual(self.poll(), [])
        self.assertEqual(self.deliver(old), [])

    def test_partial_cleanup_reenter_readds_current_birth_and_suppresses_old_leave(self):
        self.show_bed()
        self.far()
        old = self.poll()
        self.assertEqual(self.deliver(old[:1]), [build_buff_remove(self.bed, 400261, 1)])
        self.now += .25
        self.publish(self.guest)
        current = self.poll()
        self.assertEqual([p.action for p in current], ['birth'])
        self.assertEqual(self.deliver(old[1:]), [])
        self.assertEqual(self.deliver(current), [build_buff_add(self.bed, 400261, self.bed, 1, 299750)])

    def test_completed_leave_reentry_replaces_view_and_old_queue_stays_inert(self):
        previous = self.show_bed()
        self.far()
        cleanup = self.poll()
        self.deliver(cleanup)
        self.publish(self.guest)
        packets = self.poll()
        self.assertIsNot(packets[0].view, previous)
        self.assertEqual(self.deliver(cleanup), [])
        self.assertEqual(self.deliver(packets), list(map(bytes, packets)))

    def test_changed_recipient_scope_suppresses_even_old_cleanup_before_poll(self):
        self.show_bed()
        self.far()
        cleanup = self.poll()
        self.publish(self.guest, scope=(B, 10004, 'new-scene', 0))
        self.assertEqual(self.deliver(cleanup), [])
        replacement = self.poll()
        self.assertEqual([p.action for p in replacement], ['spawn', 'birth'])
        self.assertEqual(replacement[0].view.scope, (B, 10004, 'new-scene', 0))
        self.assertIsNot(replacement[0].view, cleanup[0].view)

    def test_visibility_uses_physical_height_layer_and_instance(self):
        for overrides in (dict(physical=(1000, 2000, 6001, 0)),
                          dict(position=(1000, 2000, 100, 1), physical=(1000, 2000, 100, 1)),
                          dict(scope=(B, 10004, 'other-instance', 1))):
            with self.subTest(overrides=overrides):
                self.publish(self.guest, **overrides)
                self.assertEqual(self.poll(), [])
        self.publish(self.guest, scope=(B, 10004, 'scene:' + str(B), 0),
                     position=(1000, 2000, -99999, 0))
        self.assertEqual([p.action for p in self.poll()], ['spawn', 'birth'])

    def test_wrong_owner_or_equal_group_cannot_retract_current_bed(self):
        self.assertIsNone(self.beds.retract(self.guest, self.group))
        self.assertIsNone(self.beds.retract(self.owner, dict(self.group)))
        self.assertIs(self.beds.live(self.bed)[1], self.group)
        self.beds.retract(self.owner, self.group)
        self.assertIsNone(self.beds.live(self.bed))

    def test_replaced_placement_or_mutated_scope_invalidates_pending_spawn(self):
        packets = self.poll()
        original = self.group['couch']
        self.group['couch'] = dict(original)
        self.assertEqual(self.deliver(packets), [])
        self.group['couch'] = original
        self.entry.scope = (A, 10004, 'changed-source', 0)
        self.group['scope'] = self.entry.scope
        self.assertEqual(self.deliver(packets), [])

    def test_wrong_socket_is_rejected(self):
        packet = self.poll()[0]
        with self.assertRaisesRegex(ValueError, '当前连接'):
            self.beds.send(self.guest, self.registry.peers[self.owner.token].connection, packet)
        self.assertEqual(self.received(self.guest), [])

    def test_dancers_are_singletons_and_male_has_no_birth(self):
        show, records = self.install_show()
        self.assertEqual([self.dancers.groups[a][1]['actors'] for a in show[0]], [(show[0][0],), (show[0][1],)])
        packets = self.poll(self.dancers)
        self.assertEqual([(p.actor, p.action) for p in packets],
                         [(show[0][0], 'spawn'), (show[0][1], 'spawn'), (show[0][1], 'birth')])
        self.assertEqual(self.deliver(packets), [r['spawn'] for r in records] + [records[1]['birth_packet']])
        self.assertFalse(self.dancers.views[self.guest.token][show[0][0]].birth)
        self.assertTrue(self.dancers.views[self.guest.token][show[0][1]].birth)

    def test_dancer_cleanup_preserves_female_birth_leave_then_male_and_blocks_early_male(self):
        show, _ = self.install_show()
        self.deliver(self.poll(self.dancers))
        self.dancers.retract_show(self.owner, self.group, show)
        cleanup = self.poll(self.dancers)
        self.assertEqual([(p.actor, p.action) for p in cleanup],
                         [(show[0][1], 'clear_birth'), (show[0][1], 'leave'), (show[0][0], 'leave')])
        self.assertEqual(self.deliver(cleanup[-1:]), [])
        for packet in cleanup:
            with patch.object(socket.socket, 'sendall', side_effect=OSError('cleanup failed')):
                with self.assertRaisesRegex(OSError, 'cleanup failed'):
                    self.deliver([packet])
            self.assertEqual(self.deliver([packet]), [bytes(packet)])
        self.assertEqual(self.deliver(cleanup), [])

    def test_male_alone_leaves_while_female_stays_visible_and_reenters_without_old_cleanup(self):
        show, records = self.install_show(female_x=800)
        male, female = show[0]
        self.assertEqual(self.deliver(self.poll(self.dancers)),
                         [records[0]['spawn'], records[1]['spawn'], records[1]['birth_packet']])
        female_view = self.dancers.views[self.guest.token][female]
        self.publish(self.guest, physical=(-3900, 2000, 100, 0), position=(-3900, 2000, 100, 0))
        cleanup = self.poll(self.dancers)
        self.assertEqual([(packet.actor, packet.action) for packet in cleanup], [(male, 'leave')])
        self.assertTrue(female_view.visible and female_view.spawned and female_view.birth)
        self.assertEqual(self.deliver(cleanup), [build_npc_leave(male)])
        self.assertNotIn(male, self.dancers.views[self.guest.token])
        self.assertIs(self.dancers.views[self.guest.token][female], female_view)
        self.assertEqual(self.poll(self.dancers), [])
        self.publish(self.guest)
        reenter = self.poll(self.dancers)
        self.assertEqual([(packet.actor, packet.action) for packet in reenter], [(male, 'spawn')])
        self.assertEqual(self.deliver(cleanup), [])
        self.assertEqual(self.deliver(reenter), [records[0]['spawn']])
        self.assertTrue(female_view.visible and female_view.spawned and female_view.birth)

    def test_failed_female_birth_never_generates_female_remove(self):
        show, _ = self.install_show()
        packets = self.poll(self.dancers)
        self.deliver(packets[:2])
        with patch.object(socket.socket, 'sendall', side_effect=OSError('birth failed')):
            with self.assertRaisesRegex(OSError, 'birth failed'):
                self.deliver(packets[2:])
        self.now = show[1]
        self.publish(self.guest)
        cleanup = self.poll(self.dancers)
        self.assertEqual(self.deliver(cleanup), [build_npc_leave(show[0][1]), build_npc_leave(show[0][0])])

    def test_partial_dancer_delivery_only_cleans_acknowledged_actor(self):
        show, _ = self.install_show()
        self.deliver(self.poll(self.dancers)[:1])
        self.now = show[1]
        self.publish(self.guest)
        self.assertEqual(self.deliver(self.poll(self.dancers)), [build_npc_leave(show[0][0])])

    def test_equal_but_different_show_is_invalid_and_stale_retract_keeps_new_show(self):
        show, _ = self.install_show()
        pending = self.poll(self.dancers)
        self.group['couch']['show'] = (show[0], show[1])
        self.assertIsNot(self.group['couch']['show'], show)
        self.assertEqual(self.deliver(pending), [])
        new_show, _ = self.install_show(offset=100)
        self.dancers.retract_show(self.guest, self.group, new_show)
        self.dancers.retract_show(self.owner, dict(self.group), new_show)
        self.dancers.retract_show(self.owner, self.group, show)
        self.assertTrue(all(self.dancers.live(actor) is not None for actor in new_show[0]))
        self.assertTrue(all(actor not in self.dancers.groups for actor in show[0]))

    def test_parent_retract_or_earlier_cutoff_invalidates_dancers(self):
        show, _ = self.install_show()
        pending = self.poll(self.dancers)
        self.group['until'] = self.now
        self.assertEqual(self.deliver(pending), [])
        self.group['until'] = 400.
        self.beds.retract(self.owner, self.group)
        self.assertEqual(self.deliver(pending), [])

    def test_dancer_reentry_suppresses_old_cleanup(self):
        self.install_show()
        self.deliver(self.poll(self.dancers))
        self.far()
        cleanup = self.poll(self.dancers)
        self.publish(self.guest)
        self.assertEqual(self.poll(self.dancers), [])
        self.assertEqual(self.deliver(cleanup), [])

    def test_viewer_depart_uses_original_dancer_cleanup_order_and_owner_depart_retracts(self):
        show, _ = self.install_show()
        self.deliver(self.poll(self.dancers))
        self.assertEqual(self.dancers.depart(self.guest, self.scope_of(self.guest)),
                         [build_buff_remove(show[0][1], 400265, 1),
                          build_npc_leave(show[0][1]), build_npc_leave(show[0][0])])
        self.dancers.depart(self.owner, self.scope)
        self.beds.depart(self.owner, self.scope)
        self.assertEqual(self.dancers.groups, {})
        self.assertEqual(self.beds.groups, {})

    def test_action_capture_requires_bed_birth_and_source_enter_and_does_not_replay_late(self):
        self.show_bed()
        cue, packets = self.action()
        self.assertEqual(packets, [])
        self.show_player()
        self.beds.publish_action(self.owner, self.entry, cue)
        self.assertEqual([p for p in self.poll() if p.action == 'cue'], [])
        cue, packets = self.action()
        self.assertEqual(self.deliver(packets), [bytes(cue)])
        self.assertEqual(self.deliver(packets), [])

    def test_action_before_birth_receipt_is_never_backfilled(self):
        self.show_player()
        packets = self.poll()
        self.deliver(packets[:1])
        cue, queued = self.action()
        self.assertEqual(queued, [])
        self.deliver(packets[1:])
        self.assertEqual([p for p in self.poll() if p.action == 'cue'], [])

    def test_owner_real_socket_hook_publishes_only_after_success(self):
        from fashion_youyu_cast import Casts, Owner
        self.show_bed()
        self.show_player()
        host = SimpleNamespace(c=SimpleNamespace(active=[SimpleNamespace(entry_skills=self.entry)],
                                                profile=self.entry.profile), mall=SimpleNamespace(actor=A))
        owner = Owner(Casts(self.peers), self.owner, self.entry, lambda: None, host)
        cue = self.cue()
        owner._reply_packets.append(cue)
        session = SimpleNamespace(send_owned_response=lambda connection, packet: False,
                                  response_sent=owner.response_sent)
        connection = self.registry.peers[self.owner.token].connection
        with patch.object(owner, 'publish_current', return_value=True):
            with patch.object(socket.socket, 'sendall', side_effect=OSError('owner write failed')):
                with self.assertRaisesRegex(OSError, 'owner write failed'):
                    LocalServer._send_response(None, connection, cue, session)
            self.assertFalse(cue.published)
            self.assertEqual(self.beds.actions, {})
            LocalServer._send_response(None, connection, cue, session)
        self.assertEqual(self.received(self.owner), [bytes(cue)])
        self.assertTrue(cue.published)
        packets = [p for p in self.poll() if p.action == 'cue']
        self.assertEqual(self.deliver(packets), [bytes(cue)])

    def test_action_failed_socket_does_not_ack_and_deadline_is_one_second(self):
        self.show_bed()
        self.show_player()
        cue, packets = self.action()
        self.assertEqual(len(packets), 1)
        with patch.object(socket.socket, 'sendall', side_effect=OSError('cue failed')):
            with self.assertRaisesRegex(OSError, 'cue failed'):
                self.deliver(packets)
        self.assertNotIn(packets[0].mark, packets[0].view.cues)
        self.now += 1.
        self.publish(self.owner)
        self.publish(self.guest)
        self.assertEqual(self.deliver(packets), [])

    def test_action_cancel_or_source_generation_change_suppresses_queued_visual(self):
        self.show_bed()
        self.show_player()
        _, packets = self.action()
        self.entry.cancellation_serial += 1
        self.assertEqual(self.deliver(packets), [])
        _, packets = self.action()
        self.publish(self.owner, generation=id(self.entry) + 1)
        self.assertEqual(self.deliver(packets), [])

    def test_action_out_of_bed_view_drops_even_if_player_remains_visible(self):
        self.show_bed()
        self.show_player()
        _, packets = self.action()
        self.publish(self.guest, physical=(-3900, 2000, 100, 0), position=(-3900, 2000, 100, 0))
        self.assertTrue(self.peers._visible(self.peers._view(self.owner), self.peers._view(self.guest)))
        self.poll()
        self.publish(self.guest)
        self.poll()
        self.assertEqual(self.deliver(packets), [])

    def test_action_enter_receipt_replacement_and_new_view_suppress_queued_visual(self):
        self.show_bed()
        self.show_player()
        _, packets = self.action()
        key = self.peers._view(self.owner).key(self.owner)
        self.peers.shown_entries[self.guest.token][key] = 'different-actual-enter'
        self.assertEqual(self.deliver(packets), [])
        _, packets = self.action()
        self.far()
        self.deliver(self.poll())
        self.publish(self.guest)
        self.show_bed()
        self.assertEqual(self.deliver(packets), [])

    def test_pose_serial_scope_generation_and_player_source_interlock(self):
        self.show_bed()
        viewer = self.peers._view(self.guest)
        subject = self.peers._view(self.owner)
        for bid in (400263, 400264):
            with self.subTest(buff=bid):
                row = dict(id=bid, serial=7, until=200.)
                self.entry.state['buffs'][str(A)][str(bid)] = row
                self.group['owned_buffs'] = ((self.entry, bid, 7),)
                pose = Buff(bid, A, 7, ROOT, 200., build_buff_add(A, bid, A, 7, 0, run_forever=True))
                self.assertTrue(self.beds.pose_visible(self.guest, viewer, subject, pose))
                self.group['owned_buffs'] = ((self.entry, bid, 8),)
                self.assertFalse(self.beds.pose_visible(self.guest, viewer, subject, pose))
                self.group['owned_buffs'] = ((self.entry, bid, 7),)
                self.assertFalse(self.beds.pose_visible(self.guest, viewer, self.publish(self.owner, generation=777), pose))
                subject = self.publish(self.owner)
                self.peers.shown_buffs[self.guest.token] = {subject.key(self.owner): {bid: pose}}
                self.far()
                cleanup = self.poll()
                self.assertFalse(self.beds.birth_releasable(self.guest, self.bed))
                self.assertEqual(self.deliver(cleanup), [])
                self.peers.shown_buffs[self.guest.token].clear()
                self.assertTrue(self.beds.birth_releasable(self.guest, self.bed))
                self.deliver(cleanup)
                self.publish(self.guest)
                self.show_bed()
                viewer = self.peers._view(self.guest)

    def test_dance_clear_show_suppresses_queued_visual_on_real_socket(self):
        from fashion_couch import clear_show
        self.show_bed()
        self.show_player()
        show, _ = self.install_show()
        cue = self.cue(20164134)
        self.assertIs(cue.show, show)
        self.beds.publish_action(self.owner, self.entry, cue)
        pending = [packet for packet in self.poll() if packet.action == 'cue']
        self.assertEqual(len(pending), 1)
        team = SimpleNamespace(registry=self.registry, lease=self.owner)
        manager = SimpleNamespace(_online_team=lambda: team)
        clear_show(manager, self.group)
        self.assertNotIn('show', self.group['couch'])
        self.assertEqual(self.deliver(pending), [])
        self.assertEqual([packet for packet in self.poll() if packet.action == 'cue'], [])

    def test_dance_without_show_is_not_backfilled_by_later_show(self):
        self.show_bed()
        self.show_player()
        cue = self.cue(20164134)
        self.assertIsNone(cue.show)
        self.install_show()
        self.beds.publish_action(self.owner, self.entry, cue)
        self.assertEqual([packet for packet in self.poll() if packet.action == 'cue'], [])

    def test_dance_requires_exact_show_identity_but_sit_and_stand_do_not(self):
        self.show_bed()
        self.show_player()
        show, _ = self.install_show()
        cue = self.cue(20164134)
        self.beds.publish_action(self.owner, self.entry, cue)
        pending = [packet for packet in self.poll() if packet.action == 'cue']
        self.assertEqual(len(pending), 1)
        self.group['couch']['show'] = (show[0], show[1])
        self.assertIsNot(self.group['couch']['show'], show)
        self.assertEqual(self.deliver(pending), [])
        del self.group['couch']['show']
        for spell in (20164131, 20164135):
            with self.subTest(spell=spell):
                cue = self.cue(spell)
                self.assertIsNone(cue.show)
                self.beds.publish_action(self.owner, self.entry, cue)
                packets = [packet for packet in self.poll() if packet.action == 'cue']
                self.assertEqual(self.deliver(packets), [bytes(cue)])


if __name__ == '__main__':
    unittest.main(verbosity=2)
