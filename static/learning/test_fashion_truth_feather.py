"""灵憩·真理之羽学习、放置、入座和退出回归。"""
import copy
import struct
import unittest
from unittest.mock import patch

from cooldown_protocol import CooldownRow, decode_cooldown
import fashion_multi_interact as multi
import fashion_truth_feather as feather
import fashion_truth_feather_guest as visitor
from fashion_truth_feather_recruit import FIND_JINLAN, FIND_TONGXIN
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave
import test_fashion_panda_summons as fixture


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class TruthFeatherTests(unittest.TestCase):
    case = fixture.PandaSummonTests.case
    error = fixture.PandaSummonTests.error
    sample = fixture.PandaSummonTests.sample
    height = fixture.PandaSummonTests.height
    online = fixture.PandaSummonTests.online
    guest = fixture.PandaSummonTests.guest

    @classmethod
    def setUpClass(cls):
        fixture.PandaSummonTests.setUpClass()
        cls.catalog = fixture.PandaSummonTests.catalog
        cls.profiles = fixture.PandaSummonTests.profiles

    def setUp(self):
        fixture.PandaSummonTests.start(self, book=2020143)

    def cast(self, spell=feather.ROOT, flow=1):
        return self.c.handle_request(0x172, fixture.selected_cast(spell, flow))

    def test_tongxin_query_reaches_the_current_characters_save(self):
        from native_tongxin_protocol import QUERY, relationship_snapshot

        actor = self.c.role['actor_id']
        packet = struct.pack('>IIIIQIBi', 33, QUERY, 0, 1, actor, QUERY, 1, 0)
        self.assertEqual(self.c.handle_request(QUERY, packet), [relationship_snapshot(None)])

    def prepare(self, flow=1, *, valid_summon=True, delta=0):
        self.assertEqual(self.cast(flow=flow), [])
        height = self.sent[-1]['payload']['points']
        self.assertEqual([(p['key'], p['x'], p['y'], p['layer']) for p in height],
                         [('carrier', 10000, 20000, 0), ('seat', 10000, 19830, 0)])
        self.height(delta=delta)
        self.assertEqual(self.m.poll(), [])
        query = self.sent[-1]['payload']
        self.assertEqual(query['skill_id'], feather.ROOT)
        self.assertEqual(query['position'], [10000., 20000., 3000.])
        self.assertTrue(self.terrain.receive(dict(self.sample(), placement_sequence=2)))
        self.assertTrue(self.terrain.receive(dict(query, kind='fashion_placement_result', known=True,
            cylinder_ok=True, summon_ok=valid_summon, sample_sequence=2)))

    def test_book_spawns_and_seats_owner_then_clears_all_on_exit(self):
        self.assertEqual(self.c.profile['_literal_book_skills'], [feather.ROOT, 20201482, feather.LEAVE])
        self.prepare()
        out = self.m.poll()
        group = self.m.groups[feather.ROOT]
        room = group['room']
        host, = group['actors']
        actor = fixture.ACTOR
        self.assertEqual((room.kind, room.occupants()[:3], room.expires - room.created),
                         (312, [host, actor, 0], 86400))
        spawn, = [p[12:] for p in out if opcode(p) == 0x58d]
        self.assertEqual(struct.unpack_from('>iiiB', spawn, 0x19), (10000, 20000, 1500, 0))
        spawn_delta = struct.unpack_from('>I', spawn, 0x36)[0] - 7
        self.assertEqual(struct.unpack_from('>i', spawn, 0x41 + spawn_delta)[0], 20186112)
        self.assertIn(build_buff_add(host, 401761, host, 1, 0, run_forever=True), out)
        position = struct.pack('>Q', actor) + bytes.fromhex('002710 004d76 000bb8 00 03 0d')
        correction, = [p for p in out if opcode(p) == 0xf]
        self.assertEqual(correction[12:], position)
        self.assertLess(out.index(room.sync()), out.index(correction))
        buffs = self.e.state['buffs'][str(actor)]
        pose = buffs[str(feather.POSE)]
        self.assertEqual(pose['source'], host)
        self.assertEqual(pose['until'], float('inf'))
        pose_packet = build_buff_add(actor, feather.POSE, host, pose['serial'], 0, run_forever=True,
                                     statuses=((54, 1), (12, 1)))
        self.assertLess(out.index(correction), out.index(pose_packet))
        self.assertEqual(buffs[str(feather.OWNER_MARKER)]['until'], self.now + 5)
        self.assertEqual(decode_cooldown(out[-1])[1], [CooldownRow(1, feather.ROOT, 10000, 10000)])
        self.e.add_buff(self.e.state, actor, 1002, 5000, [])
        stop_serial = buffs['1002']['serial']
        leave = self.cast(feather.LEAVE, 2)
        self.assertIn(room.close(), leave)
        self.assertIn(build_buff_remove(actor, 1002, stop_serial), leave)
        self.assertIn(build_buff_remove(actor, feather.POSE, pose['serial']), leave)
        self.assertEqual(sum(p == build_buff_remove(actor, feather.POSE, pose['serial']) for p in leave), 1)
        self.assertIn(build_buff_remove(host, 401761, 1), leave)
        self.assertIn(build_npc_leave(host), leave)
        self.assertEqual(decode_cooldown(leave[-1])[1], [CooldownRow(1, feather.LEAVE, 1000, 1000)])
        self.assertEqual(self.e.state['buffs'][str(actor)], {})
        self.assertEqual(self.m.groups, {})
        self.assertEqual(self.cast(feather.LEAVE, 2), [])

    def test_requires_legal_space_and_terrain_before_publishing_room(self):
        self.prepare(valid_summon=False)
        self.assertIn(0x17d, list(map(opcode, self.m.poll())))
        self.assertEqual(self.m.groups, {})
        self.assertEqual(self.m.cooldowns, {})
        self.prepare(flow=2, delta=300)
        self.assertIn(0x17d, list(map(opcode, self.m.poll())))
        self.assertEqual(self.m.groups, {})

    def test_commit_failure_preserves_room_and_state_then_retries(self):
        self.prepare()
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            failed = self.m.poll()
        self.assertEqual(self.m.groups, {})
        self.assertIsNone(self.e.state)
        self.assertNotIn(multi.INFO_SYNC, list(map(opcode, failed)))
        self.prepare()
        self.m.poll()
        state = copy.deepcopy(self.e.state)
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            failed = self.cast(feather.LEAVE, 2)
        self.assertEqual(self.e.state, state)
        self.assertIn(feather.ROOT, self.m.groups)
        self.assertNotIn(multi.CLOSE_SYNC, list(map(opcode, failed)))
        self.assertIn(multi.CLOSE_SYNC, list(map(opcode, self.cast(feather.LEAVE, 2))))

    def test_room_tears_down_when_owner_pose_is_gone(self):
        self.prepare()
        self.m.poll()
        group = self.m.groups[feather.ROOT]
        del self.e.state['buffs'][str(fixture.ACTOR)][str(feather.POSE)]
        self.assertIn(group['room'].close(), self.m.poll())
        self.assertEqual(self.e.state['buffs'][str(fixture.ACTOR)], {})
        self.assertEqual(self.m.groups, {})

    def test_nearby_client_sees_owner_pose_and_room_then_clears_both(self):
        from native_raid_team import Registry

        registry = Registry(clock=lambda: self.now)
        owner = fixture.ACTOR
        self.online(registry, self.c, owner, fixture.SCENE)
        viewer, _, _ = self.guest(registry, owner + 1, 'e'*32)
        member = viewer.team_member
        position = [100000, 20000]
        viewer.team_member = lambda: dict(member(), x=position[0], y=position[1])
        viewer.team.refresh_effects()
        self.prepare()
        self.m.poll()
        group = self.m.groups[feather.ROOT]
        room = group['room']
        def request(mid, *ids):
            data = struct.pack('>' + 'Q'*len(ids), *ids)
            actor = viewer.role['actor_id']
            return viewer.handle_request(mid, struct.pack('>IIQQI', 28+len(data), mid, mid, actor, mid) + data)

        self.assertEqual(request(multi.QUERY, room.host), [])
        self.assertEqual(viewer.fashion_summons.poll(), [])
        position[0] = 10000
        viewer.team.refresh_effects()
        visible = viewer.fashion_summons.poll()
        pose = self.e.state['buffs'][str(owner)][str(feather.POSE)]
        add = bytes.fromhex(pose['literal_native_add'])
        self.assertIn(group['room_spawn'], visible)
        self.assertIn(build_buff_add(room.host, 401761, room.host, 1, 0, run_forever=True), visible)
        self.assertLess(visible.index(group['room_spawn']), visible.index(add))
        self.assertIn(room.sync(), visible)
        self.assertEqual(request(multi.QUERY, room.host), [room.query_reply()])
        self.assertEqual(struct.unpack('>i', request(multi.APPLY, room.host)[0][12:]), (-1,))
        self.assertEqual(viewer.fashion_summons.poll(), [])

        expected_cleanup = [room.close(), build_buff_remove(owner, feather.POSE, pose['serial']),
                            build_buff_remove(room.host, 401761, 1), build_npc_leave(room.host)]
        position[0] = 100000
        viewer.team.refresh_effects()
        self.assertEqual(viewer.fashion_summons.poll(), expected_cleanup)
        self.assertEqual(request(multi.QUERY, room.host), [])
        position[0] = 10000
        viewer.team.refresh_effects()
        self.assertEqual(viewer.fashion_summons.poll(), visible)
        self.assertIn(room.close(), self.cast(feather.LEAVE, 2))
        self.assertEqual(viewer.fashion_summons.poll(), expected_cleanup)
        self.assertEqual(request(multi.QUERY, room.host), [])
        self.assertEqual(viewer.fashion_summons.poll(), [])

    def test_find_tongxin_grants_only_reciprocal_resting_partner_and_joins_on_native_delays(self):
        from native_raid_team import Registry

        owner = fixture.ACTOR
        registry = Registry(clock=lambda: self.now)
        self.online(registry, self.c, owner, fixture.SCENE)
        guest, sample, sent = self.guest(registry, owner + 1, 'd'*32)
        receiver = guest.fashion_summons
        entry = guest.active[0].entry_skills
        stores = (self.store, guest.active[2].store)
        pos = [10000, 20000]

        def snapshot(coordinator, store, position):
            old = coordinator.team_member
            def member():
                relation = store.state.social['tongxin']
                return dict(old(), x=position[0], y=position[1],
                            tongxin=(relation['partner'], relation['id']) if relation else None)
            return member

        self.c.team_member = snapshot(self.c, stores[0], (10000, 20000))
        guest.team_member = snapshot(guest, stores[1], pos)

        def link(store, other, relation_id):
            future = copy.deepcopy(store.state)
            future.social['tongxin'] = dict(partner=other, id=relation_id, created_at=1800000000)
            store._commit(future)

        link(stores[0], entry.actor, 41)
        link(stores[1], owner, 42)
        guest.team.refresh_effects()
        self.prepare()
        self.m.poll()
        room = self.m.groups[feather.ROOT]['room']
        self.assertIn(room.sync(), receiver.poll())
        entry.scope = receiver._scope()
        entry.state = entry.fresh_state(entry.scope)
        entry.add_buff(entry.state, entry.actor, 402073, 0, [], lifetime='cosmetic-scene', literal_book=True)
        rest = entry.state['buffs'][str(entry.actor)]['402073']
        rest.update(literal_book_source=20201687, literal_book_anchor=20201687)

        self.assertIn(0x15f, map(opcode, self.cast(FIND_TONGXIN, 2)))
        self.assertEqual(receiver.poll(), [])
        self.assertNotIn(str(visitor.PERMIT), entry.state['buffs'][str(entry.actor)])
        self.assertEqual(self.cast(FIND_TONGXIN, 2), [])
        link(stores[1], owner, 41)
        guest.team.refresh_effects()
        self.now += 4
        pos[0] += 501
        self.assertTrue(sample(x=pos[0]))
        guest.team.refresh_effects()
        self.cast(FIND_TONGXIN, 3)
        self.assertEqual(receiver.poll(), [])
        self.assertNotIn(str(visitor.PERMIT), entry.state['buffs'][str(entry.actor)])
        self.now += 4
        pos[0] = 10000
        self.assertTrue(sample(x=pos[0]))
        guest.team.refresh_effects()
        sent.clear()

        cast = self.cast(FIND_TONGXIN, 4)
        self.assertEqual(decode_cooldown(cast[-1])[1], [CooldownRow(1, FIND_TONGXIN, 4000, 4000)])
        out = receiver.poll()
        permit = entry.state['buffs'][str(entry.actor)][str(visitor.PERMIT)]
        self.assertIn(build_buff_add(entry.actor, visitor.PERMIT, owner, permit['serial'], 0, run_forever=True), out)
        self.assertIsNone(receiver.pending)
        self.now += .999
        self.assertEqual(receiver.poll(), [])
        self.now += .00101
        self.assertTrue(sample(x=pos[0]))
        receiver.poll()
        self.assertIsNotNone(receiver.pending)
        query = next(p['payload'] for p in reversed(sent) if p['type'] == 'npc_height_query')
        self.assertEqual([(p['x'], p['y']) for p in query['points']], [(10000, 20170)])
        heights = [dict(p, ok=True, wire_z=1500, physical_z=3000, z_factor=2) for p in query['points']]
        self.assertTrue(receiver.terrain.receive(dict(query, kind='npc_height_result', points=heights)))
        self.assertIn('402073', entry.state['buffs'][str(entry.actor)])
        self.now += .201
        pending = receiver.pending
        query_count = sum(p['type'] == 'npc_height_query' for p in sent)
        with patch.object(stores[1], '_commit', side_effect=OSError('save unavailable')):
            self.assertEqual(receiver.poll(), [])
        self.assertIs(receiver.pending, pending)
        self.assertEqual(self.m.groups[feather.ROOT]['room'].occupants()[2], 0)
        self.assertEqual(entry.state['buffs'][str(entry.actor)][str(visitor.PERMIT)]['serial'], permit['serial'])
        self.assertIn('402073', entry.state['buffs'][str(entry.actor)])
        self.assertNotIn(0x161, map(opcode, self.m.poll()))

        out = receiver.poll()
        self.assertEqual(sum(p['type'] == 'npc_height_query' for p in sent), query_count)
        self.assertIn(build_buff_remove(entry.actor, 402073, rest['serial']), out)
        self.assertIn(0xf, map(opcode, out))
        self.assertEqual(self.m.groups[feather.ROOT]['room'].occupants()[2], entry.actor)
        self.assertNotIn('402073', entry.state['buffs'][str(entry.actor)])
        self.cast(feather.LEAVE, 5)
        receiver.poll()
        self.assertNotIn(str(visitor.PERMIT), entry.state['buffs'][str(entry.actor)])

    def test_find_jinlan_fallback_requires_exact_roster_on_both_sides(self):
        from native_raid_team import Registry
        from skill_protocol import build_cast_visual_probe

        registry = Registry(clock=lambda: self.now)
        owner = fixture.ACTOR
        self.online(registry, self.c, owner, fixture.SCENE)
        guest, refresh, sent = self.guest(registry, owner+1, 'e'*32)
        receiver = guest.fashion_summons
        entry = guest.active[0].entry_skills
        group = '00000000000000ab'

        def save_members(coordinator, members):
            store = coordinator.active[2].store
            draft = copy.deepcopy(store.state)
            draft.social['jinlan'][group] = dict(name='月下同行', icon=1, level=1, members=members)
            store._commit(draft)

        for coordinator in (self.c, guest):
            old = coordinator.team_member
            store = coordinator.active[2].store
            def snapshot(old=old, store=store):
                return dict(old(), x=10000, y=20000,
                            jinlan=tuple((gid, tuple(g['members'])) for gid,g in store.state.social['jinlan'].items()))
            coordinator.team_member = snapshot
        members = [owner, entry.actor, owner+2]
        save_members(self.c, members)
        save_members(guest, [owner, entry.actor, owner+3])
        guest.team.refresh_effects()
        self.prepare()
        self.m.poll()
        receiver.poll()
        entry.scope = receiver._scope()
        entry.state = entry.fresh_state(entry.scope)
        entry.add_buff(entry.state, entry.actor, 402073, 0, [], lifetime='cosmetic-scene', literal_book=True)
        marker = entry.state['buffs'][str(entry.actor)]['402073']
        marker.update(literal_book_source=20201687, literal_book_anchor=20201687)

        self.cast(FIND_TONGXIN, 2)
        self.now += 1
        visual = build_cast_visual_probe(FIND_JINLAN, owner, 0, routine=1, caster_direction=0.)
        self.assertIn(visual, self.m.poll())
        self.assertEqual(receiver.poll(), [])
        self.assertNotIn(str(visitor.PERMIT), entry.state['buffs'][str(entry.actor)])

        self.now += 4
        save_members(guest, members)
        guest.team.refresh_effects()
        self.cast(FIND_TONGXIN, 3)
        self.assertEqual(receiver.poll(), [])
        self.now += 1
        self.assertIn(visual, self.m.poll())
        self.assertTrue(refresh())
        out = receiver.poll()
        permit = entry.state['buffs'][str(entry.actor)][str(visitor.PERMIT)]
        self.assertIn(build_buff_add(entry.actor, visitor.PERMIT, owner, permit['serial'], 0, run_forever=True), out)

        self.now += 1.001
        self.assertTrue(refresh())
        self.assertEqual(receiver.poll(), [])
        self.assertIsNotNone(receiver.pending)
        query = next(p['payload'] for p in reversed(sent) if p['type'] == 'npc_height_query')

        save_members(guest, [owner, entry.actor, owner+3])
        guest.team.refresh_effects()
        self.assertIn(build_buff_remove(entry.actor, visitor.PERMIT, permit['serial']), receiver.poll())
        self.assertIsNone(receiver.pending)
        ground = [dict(p, ok=True, wire_z=1500, physical_z=3000, z_factor=2) for p in query['points']]
        self.assertFalse(receiver.terrain.receive(dict(query, kind='npc_height_result', points=ground)))
        self.assertEqual(self.m.groups[feather.ROOT]['room'].occupants()[2], 0)

    def test_guest_requires_the_visible_owners_permit_and_seats_after_ground_check(self):
        from native_raid_team import Registry

        owner = fixture.ACTOR
        registry = Registry(clock=lambda: self.now)
        self.online(registry, self.c, owner, fixture.SCENE)
        guest, sample, sent = self.guest(registry, owner+1, 'e'*32)
        member = guest.team_member
        guest.team_member = lambda: dict(member(), x=10000, y=20000)
        guest.team.refresh_effects()
        self.prepare()
        self.m.poll()
        group = self.m.groups[feather.ROOT]
        room = group['room']
        receiver = guest.fashion_summons
        entry = guest.active[0].entry_skills
        self.assertIn(room.sync(), receiver.poll())

        def cast(flow=2):
            packet = fixture.selected_cast(visitor.JOIN, flow, selected=room.host)
            return guest.handle_request(0x172, packet[:16]+struct.pack('>Q', entry.actor)+packet[24:])

        def permit(source):
            entry.scope = receiver._scope()
            entry.state = entry.fresh_state(entry.scope)
            entry.add_buff(entry.state, entry.actor, visitor.PERMIT, 0, [], lifetime='cosmetic-scene', source=source)

        def ground():
            query = next(p['payload'] for p in reversed(sent) if p['type']=='npc_height_query')
            self.assertEqual([(p['x'],p['y']) for p in query['points']], [(10000,20170)])
            heights = [dict(p,ok=True,wire_z=1650,physical_z=3300,z_factor=2) for p in query['points']]
            self.assertTrue(receiver.terrain.receive(dict(query,kind='npc_height_result',points=heights)))

        self.assertIn(0x17d, map(opcode, cast()))
        permit(owner+2)
        self.assertIn(0x17d, map(opcode, cast()))
        permit(owner)
        self.assertEqual(cast(), [])
        ground()
        self.assertEqual(receiver.poll(), [])
        self.assertIs(group['room'], room)
        self.now += .21
        with patch.object(guest.active[2].store, '_commit', side_effect=OSError('store')):
            self.assertIn(0x17d, map(opcode, receiver.poll()))
        self.assertIs(group['room'], room)
        self.assertNotIn(str(visitor.POSE), entry.state['buffs'][str(entry.actor)])

        self.assertEqual(cast(), [])
        ground()
        self.now += .21
        joined = receiver.poll()
        marks = entry.state['buffs'][str(entry.actor)]
        pose = marks[str(visitor.POSE)]
        permit_serial = marks[str(visitor.PERMIT)]['serial']
        expected = build_buff_add(entry.actor,visitor.POSE,room.host,pose['serial'],0,
                                  statuses=((54,1),(12,1)),run_forever=True)
        self.assertIn(expected, joined)
        self.assertIn(group['room'].sync(), joined)
        correction, = [p for p in joined if opcode(p) == 0xf]
        self.assertEqual(correction[12:], struct.pack('>Q', entry.actor)+bytes.fromhex('002710 004eca 000ce4 00 03 0d'))
        self.assertEqual(decode_cooldown(joined[-1])[1], [CooldownRow(1,20201485,1000,1000)])
        self.assertEqual(group['room'].slot_of(entry.actor), 2)
        self.assertEqual(cast(), [])
        self.assertIn(expected, self.m.poll())

        # 当前座位解除时，房主和其他客户端使用同一天平状态。
        removed = receiver.clear()
        self.assertIn(build_buff_remove(entry.actor,visitor.POSE,pose['serial']), removed)
        self.assertIn(build_buff_remove(entry.actor,visitor.PERMIT,permit_serial), removed)
        self.assertEqual(group['room'].slot_of(entry.actor), 0)
        vacant = group['stage']['birth_buffs'][str(visitor.VACATED)]
        self.assertIn(build_buff_add(room.host,visitor.VACATED,room.host,vacant['serial'],0,
                                     run_forever=True), self.m.poll())
        self.assertIn(room.sync(), receiver.poll())
        permit(owner)
        self.assertTrue(sample())
        self.assertIn(0x17d, map(opcode,cast(3)))
        self.now += 1
        self.assertTrue(sample())
        self.assertEqual(cast(3), [])
        ground()
        self.now += .21
        self.assertIn(build_buff_remove(room.host,visitor.VACATED,vacant['serial']),receiver.poll())
        marks = entry.state['buffs'][str(entry.actor)]
        pose = marks[str(visitor.POSE)]
        permit_serial = marks[str(visitor.PERMIT)]['serial']
        exit_packets = self.cast(feather.LEAVE, 3)
        self.assertIn(room.close(), exit_packets)
        self.assertIn(build_buff_remove(entry.actor,visitor.POSE,pose['serial']), exit_packets)
        cleanup = receiver.poll()
        self.assertEqual(cleanup.count(build_buff_remove(entry.actor,visitor.POSE,pose['serial'])), 1)
        self.assertIn(build_buff_remove(entry.actor,visitor.PERMIT,permit_serial), cleanup)
        self.assertEqual(entry.state['buffs'][str(entry.actor)], {})
