"""正常角色会话中的帮派、盟会入口；只使用临时存档。"""
import copy
import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'static'), str(ROOT / 'static/world_mobs')]
from static.world_mobs import test_world_mob_session as fixtures
from build_create_role_probe import cs
import family_protocol as family
import alliance_protocol as alliance
from native_purchase_store import Offer, PurchaseStore
from native_role_protocol import decode_login_response


def request(mid, actor, body):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, 87, actor, mid) + body


class SocialSessionTests(unittest.TestCase):
    def test_personal_friend_acceptance_updates_both_roles_and_resyncs_on_login(self):
        from socket import socketpair

        from career_session import create_career_handlers
        from achievement_protocol import build_requirement_value
        import native_personal_friends as wire
        import native_purchase_store as purchases
        from native_raid_team import Registry
        from native_role_store import save_roles
        from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        now = [100.]
        registry = Registry(clock=lambda: now[0])
        source = base.session.roles.roles[0]
        roles = [dict(source, actor_id=source['actor_id'] + i, career=5, level=130, name=name)
                 for i, name in enumerate(('雪夜故人', '竹影听风', '戏外旁观'))]
        save_roles(base.root / 'offline_roles.json', roles)

        def login(role):
            session, *_ = create_career_handlers(fixtures.CANDIDATE, lambda *a, **kw: None, team_registry=registry)
            connection, peer = socketpair()
            self.addCleanup(connection.close)
            self.addCleanup(peer.close)
            session.bind_connection(connection)
            base.login(session)
            base.select(session, role)
            packets = session.handle_request(0xd47, request(0xd47, role['actor_id'], struct.pack('>III', role['map_id'], 0, 0)))
            return session, packets

        sender, recipient, observer = [login(role)[0] for role in roles]
        a, b, c = (role['actor_id'] for role in roles)
        invite_body = struct.pack('>iQ', 1, b)
        accept_body = struct.pack('>iQ', 0, a)
        decline_body = struct.pack('>iQ', -1, a)
        invitation = request(wire.INVITE, a, invite_body)
        notice = wire.invited(a, roles[0]['name'])
        stores = [session.active[2].store for session in (sender, recipient, observer)]

        def answer(body=accept_body):
            return recipient.handle_request(wire.ANSWER, request(wire.ANSWER, b, body))

        self.assertEqual(sender.handle_request(wire.INVITE, request(wire.INVITE, c, invite_body)), [])
        self.assertEqual(sender.handle_request(wire.INVITE, invitation), [wire.invite_result(b)])
        self.assertEqual(sender.handle_request(wire.INVITE, invitation), [wire.invite_result(b)])
        self.assertEqual(recipient.team.poll_replies().count(notice), 1)
        self.assertEqual(observer.handle_request(wire.ANSWER, request(wire.ANSWER, c, accept_body)), [])
        self.assertEqual(answer(decline_body), [])
        self.assertEqual(answer(), [])
        self.assertEqual(sender.handle_request(wire.INVITE, invitation), [wire.invite_result(b)])
        now[0] += 120
        self.assertEqual(answer(), [])
        self.assertTrue(all(not store.state.social['personal_friends'] for store in stores))
        self.assertEqual(sender.handle_request(wire.INVITE, invitation), [wire.invite_result(b)])

        with patch.object(purchases, '_replace_purchase_bytes', side_effect=OSError('test journal failure')):
            self.assertEqual(answer(), [wire.answer_result(a, wire.REJECTED)])
        self.assertTrue(all(not store.state.social['personal_friends'] for store in stores))
        self.assertTrue(registry.personal_friends.pending)
        original_replace = purchases._replace_purchase_bytes

        def fail_second_store(path, data):
            if path == stores[1].path:
                raise OSError('test recipient write failed after journal')
            return original_replace(path, data)

        sender_list = wire.list_update([(b, roles[1]['name'], 0, True)])
        recipient_list = wire.list_update([(a, roles[0]['name'], 0, True)])
        with patch.object(purchases, '_replace_purchase_bytes', side_effect=fail_second_store):
            self.assertEqual(answer(), [recipient_list, wire.answer_result(a)])
        self.assertIn(sender_list, sender.team.poll_replies())
        self.assertEqual(answer(), [])
        self.assertFalse(registry.personal_friends.pending)
        self.assertEqual(stores[0].state.social['personal_friends'], {f'{b:016x}': 0})
        self.assertEqual(stores[1].state.social['personal_friends'], {f'{a:016x}': 0})
        self.assertEqual(stores[2].state.social['personal_friends'], {})
        for session in (sender, recipient):
            self.assertIn(build_requirement_value(11, 1), session.achievements.sync(force=True))
        self.assertTrue((base.root / purchases._FAMILY_JOURNAL).exists())

        sender.team.detach()
        recipient.team.detach()
        reopened, packets = login(roles[1])
        self.assertIn(wire.list_update([(a, roles[0]['name'], 0, False)]), packets)
        self.assertIn(build_requirement_value(11, 1), reopened.achievements.sync(force=True))
        login(roles[0])
        self.assertIn(wire.list_update([(a, roles[0]['name'], 0, True)], changed=True), reopened.poll_replies())
        self.assertFalse((base.root / purchases._FAMILY_JOURNAL).exists())

        scored_list = wire.list_update([(a, roles[0]['name'], 1000, True)], changed=True)
        messages = ((wire.INVITE, invite_body), (wire.ANSWER, accept_body), (wire.ANSWER, decline_body),
                    *((int.from_bytes(packet[4:8], 'big'), packet[12:])
                      for packet in (wire.invite_result(b), notice, wire.answer_result(a), scored_list)))
        for mid, body in messages:
            cpu = CPU(body)
            cpu.reg.update(rdx=mid, r8=STREAM)
            self.assertEqual(cpu.run(0x3A0DBC0), (0, len(body)), hex(mid))
            if mid == wire.LIST_UPDATE:
                self.assertEqual(cpu.read(OUTPUT + 0x10, 8), a)
                self.assertEqual(cpu.read(OUTPUT + 0x75, 4), 1000)
                self.assertEqual(cpu.read(OUTPUT + 0x33D, 4), 1)

    def test_native_jinlan_creation_requires_three_mutual_friendships_and_commits_all_members(self):
        from socket import socketpair

        from career_session import create_career_handlers
        from native_flower_gifts import SEND as SEND_FLOWER, SENT as FLOWER_SENT
        import native_jinlan_creation as creation
        import native_jinlan_protocol as wire
        import native_personal_friends as friends
        import native_purchase_store as purchases
        from native_raid_team import Registry
        from native_role_store import save_roles
        from static.mall.emulate_empty_actor import CPU, STREAM

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        now = [100.]
        registry = Registry(clock=lambda: now[0])
        source = base.session.roles.roles[0]
        roles = [dict(source, actor_id=source['actor_id'] + i, career=5, level=130, name=f'缔结金兰{i}') for i in range(3)]
        save_roles(base.root / 'offline_roles.json', roles)
        sessions = []
        for role in roles:
            session, *_ = create_career_handlers(fixtures.CANDIDATE, lambda *a, **kw: None, team_registry=registry)
            connection, peer = socketpair()
            self.addCleanup(connection.close)
            self.addCleanup(peer.close)
            session.bind_connection(connection)
            base.login(session)
            base.select(session, role)
            session.handle_request(0xd47, request(0xd47, role['actor_id'], struct.pack('>III', role['map_id'], 0, 0)))
            sessions.append(session)
        leader, first, second = sessions
        stores = [session.active[2].store for session in sessions]
        a, b, c = (store.actor for store in stores)
        actors = a,b,c
        name, icon = '月下金兰', 7

        def set_scores(score):
            for store in stores:
                draft = copy.deepcopy(store.state)
                draft.social['personal_friends'] = {f'{peer:016x}': score if a not in (store.actor, peer) else 1000
                                                     for peer in actors if peer != store.actor}
                store._commit(draft)

        name_bytes = name.encode() + b'\0'
        create_body = struct.pack('>QQiI', b, c, icon, len(name_bytes)) + name_bytes
        create = request(wire.CREATE, a, create_body)
        query_body = struct.pack('>QiQQQ', b, 3, c, b, a)

        def ask():
            return leader.handle_request(wire.QUERY_FRIENDS, request(wire.QUERY_FRIENDS, a, query_body))

        def answer(session, accept):
            return session.handle_request(wire.ANSWER, request(wire.ANSWER, session.role['actor_id'], struct.pack('>QB', a, accept)))

        set_scores(999)
        self.assertEqual(ask(), [wire.query_result(b, ())])
        failed = wire.create_result(a, b, c, icon, name, error=creation.LOW_FRIENDLINESS)
        self.assertEqual(leader.handle_request(wire.CREATE, create), [failed])
        self.assertEqual(registry.jinlan.pending, {})
        set_scores(990)
        first.poll_replies()
        second.poll_replies()
        gift = Offer('jinlan.fixture.40103033', 40103033, 1, 'points', 0, 1)
        draft = copy.deepcopy(stores[1].state)
        stores[1]._deliver(draft, gift, 1)
        stores[1]._commit(draft)
        gift_body = struct.pack('>BQiII', 1, c, 1, 40103033, 1)
        gift_result = first.handle_request(SEND_FLOWER, request(SEND_FLOWER, b, gift_body))
        self.assertIn(struct.pack('>IIIBiQ', 25, FLOWER_SENT, FLOWER_SENT, 1, 0, c), gift_result)
        first_update = friends.list_update([(c, roles[2]['name'], 1000, True)], changed=True)
        second_update = friends.list_update([(b, roles[1]['name'], 1000, True)], changed=True)
        self.assertIn(first_update, first.poll_replies())
        self.assertIn(second_update, second.poll_replies())
        self.assertNotIn(second_update, second.poll_replies())
        self.assertEqual(ask(), [wire.query_result(b, (c,))])
        self.assertEqual(leader.handle_request(wire.CREATE, request(wire.CREATE, b, create_body)), [])
        self.assertEqual(leader.handle_request(wire.CREATE, create), [])
        self.assertEqual(leader.handle_request(wire.CREATE, create), [])
        invitation = wire.invited(a, b, c, icon, name)
        for session in (first, second):
            self.assertEqual(session.team.poll_replies().count(invitation), 1)

        self.assertEqual(answer(first, 0), [wire.answer_result(a, 0)])
        self.assertIn(wire.answered(a, name, b, 0), leader.team.poll_replies())
        self.assertEqual(registry.jinlan.pending, {})
        self.assertTrue(all(not store.state.social['jinlan'] for store in stores))
        self.assertEqual(leader.handle_request(wire.CREATE, create), [])
        now[0] += 60
        self.assertIn(wire.create_result(a, b, c, icon, name, error=creation.EXPIRED), leader.team.poll_replies())
        self.assertEqual(answer(second, 1), [wire.answer_result(a, 1, error=creation.NOT_INVITED)])

        self.assertEqual(leader.handle_request(wire.CREATE, create), [])
        self.assertEqual(answer(first, 1), [wire.answer_result(a, 1)])
        self.assertEqual(answer(first, 1), [wire.answer_result(a, 1)])
        self.assertTrue(all(not store.state.social['jinlan'] for store in stores))
        saved = [store.path.read_bytes() for store in stores]
        with patch.object(purchases, '_replace_purchase_bytes', side_effect=OSError('test journal failure')):
            self.assertEqual(answer(second, 1), [wire.answer_result(a, 1, error=creation.RETRY)])
        self.assertEqual([store.path.read_bytes() for store in stores], saved)

        original_replace = purchases._replace_purchase_bytes
        def fail_member(path, data):
            if path == stores[2].path:
                raise OSError('test third member unavailable after journal')
            return original_replace(path, data)

        with patch.object(purchases, '_replace_purchase_bytes', side_effect=fail_member):
            accepted, created = answer(second, 1)
        self.assertEqual(accepted, wire.answer_result(a, 1))
        self.assertTrue((base.root / purchases._FAMILY_JOURNAL).exists())
        gid, = stores[0].state.social['jinlan']
        group = dict(name=name, icon=icon, level=1, members=list(actors))
        self.assertEqual(created, wire.created(gid, group))
        for session in (leader, first):
            received = session.team.poll_replies()
            self.assertIn(wire.answered(a, name, c, 1), received)
            self.assertIn(created, received)
        for store in stores:
            cold = PurchaseStore(store.path, store.actor, store.policies)
            self.assertEqual(cold.state.social['jinlan'], {gid: group})
        self.assertFalse((base.root / purchases._FAMILY_JOURNAL).exists())
        self.assertEqual(leader.handle_request(wire.CREATE, create), [wire.create_result(a, b, c, icon, name)])
        self.assertEqual(registry.jinlan.pending, {})

        from fashion_relation_targets import select_jinlan

        for session in sessions:
            session.team.refresh_effects()
        scope = a, leader.npcs.map_id, leader.npcs.scene, leader.instance_id
        with registry.lock:
            selected = select_jinlan(leader.team, scope, stores[0])
        self.assertEqual([(peer.lease.actor, book) for peer, _, book in selected], [(b, gid), (c, gid)])

        outbound = (wire.query_result(b, (c,)), invitation, accepted, wire.answered(a, name, c, 1),
                    wire.create_result(a, b, c, icon, name), created)
        messages = ((wire.QUERY_FRIENDS, query_body), (wire.CREATE, create_body), (wire.ANSWER, struct.pack('>QB', a, 1)),
                    *((int.from_bytes(packet[4:8], 'big'), packet[12:]) for packet in outbound))
        for mid, body in messages:
            cpu = CPU(body)
            cpu.reg.update(rdx=mid, r8=STREAM, r9=1)
            self.assertEqual(cpu.run(0x3C6EC10), (0, len(body)), hex(mid))

    def test_tongxin_ceremony_routes_through_two_selected_sessions_and_native_scene_loads(self):
        from socket import socketpair

        from achievement_protocol import build_requirement_value
        from build_scene_probe import decode_scene
        from career_session import create_career_handlers
        from native_jinlan_protocol import data_sync as jinlan_sync
        from native_raid_team import Registry
        from native_role_store import save_roles
        from native_tongxin_ceremony import CARVE_MENU, CARVE_NPC, GUIDE_HELP, GUIDE_MAP, GUIDE_NPC, GUIDE_OPEN, GUIDE_UNAVAILABLE, PLANE
        import native_purchase_store as purchases
        import native_tongxin_protocol as tongxin
        from native_world_npcs import npc_actor_id
        from npc_protocol import build_npc_talk_response
        from static.dungeons.designer_event_protocol import actor_membership

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        now = [100.]
        registry = Registry(clock=lambda: now[0], wall_clock=lambda: 1800000000 + int(now[0]))
        original = base.session.roles.roles[0]
        roles = [dict(original, actor_id=original['actor_id'] + index, career=5, level=130,
                      name=f'同心{index}', map_id=GUIDE_MAP, map_x=49852 + index, map_y=47387)
                 for index in range(2)]
        save_roles(base.root / 'offline_roles.json', roles)

        def load(session, mid):
            return session.handle_request(0xd47, request(0xd47, session.role['actor_id'], struct.pack('>III', mid, 0, 0)))

        def send(session, mid, body):
            return session.handle_request(mid, request(mid, session.role['actor_id'], body))

        def scene_packets(packets):
            return [decode_scene(packet) for packet in packets if struct.unpack_from('>I', packet, 4)[0] == 0x3fd]

        def talk(session, mid, template, menus):
            terrain = session.npcs.terrain
            terrain.pos = (49852, 47387, 1000, 0)
            session.npcs.poll_replies()
            token = session.npcs.pending
            if token is not None:
                _, scene, points = next(call for call in terrain.calls if call[0] == token)
                terrain.results[token] = dict(scene=scene, points=[dict(point, ok=True, wire_z=500, physical_z=1000, z_factor=2)
                                                                    for point in points])
                session.npcs.poll_replies()
            npc = npc_actor_id(mid, 4)
            self.assertIn(npc, session.npcs.visible)
            self.assertEqual(session.npcs.by_actor[npc]['template_id'], template)
            dialogue = send(session, 0xcdc, struct.pack('>Q', npc))
            self.assertIn(build_npc_talk_response(npc, menus, npc_type=1), dialogue)

        sessions = []
        for role in roles:
            terrain = type(base.terrain)()
            terrain.deactivate = lambda: None
            terrain.pos = (role['map_x'], role['map_y'], 1000, 0)
            session, *_ = create_career_handlers(fixtures.CANDIDATE, lambda *a, **kw: base.events.append((a, kw)),
                                                   terrain=terrain, team_registry=registry)
            connection, peer = socketpair()
            self.addCleanup(connection.close)
            self.addCleanup(peer.close)
            session.bind_connection(connection)
            base.login(session)
            base.select(session, role)
            session.travel.clock = lambda: now[0]
            store = session.active[2].store
            draft = copy.deepcopy(store.state)
            roster = [entry['actor_id'] for entry in roles] + [roles[-1]['actor_id'] + 1]
            draft.social['jinlan']['00000000000000ab'] = dict(name='月下同行', icon=1, level=1, members=roster)
            store._commit(draft)
            self.assertIn(jinlan_sync(draft.social['jinlan']), load(session, role['map_id']))
            sessions.append(session)

        left, right = sessions
        talk(left, GUIDE_MAP, GUIDE_NPC, [GUIDE_UNAVAILABLE, GUIDE_HELP])
        registry.create(left.team.lease)
        token = left.team.invite(right.role['actor_id'])
        self.assertTrue(right.team.answer(token, True))
        talk(left, GUIDE_MAP, GUIDE_NPC, [GUIDE_OPEN, GUIDE_HELP])
        for session, role in zip(sessions, roles, strict=True):
            session.npcs.terrain.pos = (role['map_x'], role['map_y'], 1000, 0)
        self.assertEqual(send(left, tongxin.ENTER_CEREMONY, b'\0'), [])
        self.assertEqual(scene_packets(left.poll_replies()), [])
        from_right, = scene_packets(right.poll_replies())
        packets = left.poll_replies()
        from_left, = scene_packets(packets)
        acknowledgements = [packet[12:] for packet in packets if struct.unpack_from('>I', packet, 4)[0] == tongxin.ENTER_RESULT]
        self.assertEqual(acknowledgements, [bytes(4)])
        for view in (from_left, from_right):
            self.assertEqual((view['map_id'], view['x'], view['y'], view['instance']),
                             (PLANE, 49330, 47606, left.instance_id))
        self.assertEqual(left.instance_id, right.instance_id)
        self.assertNotEqual(left.instance_id, 0)
        for session in sessions:
            scene_data = load(session, PLANE)
            self.assertEqual(session.instances.context['phase'], 'active')
            self.assertIn(actor_membership(session.role['actor_id'], tongxin.EVENT), scene_data)
            talk(session, PLANE, CARVE_NPC, [CARVE_MENU])

        def carve(session, name, color):
            raw = name.encode('utf-8') + b'\0'
            return send(session, tongxin.CARVE, struct.pack('>I', len(raw)) + raw + struct.pack('>Q', color))

        stores = [session.active[2].store for session in sessions]
        before = [store.path.read_bytes() for store in stores]
        actors = tuple(store.actor for store in stores)
        inscriptions = {actors[0]: ('春风', 3), actors[1]: ('秋月', 6)}
        self.assertEqual(send(left, tongxin.CONFIRM, tongxin.CONFIRM_BODY), [])
        left.npcs.terrain.pos = (49330, 47606, 1000, 0)
        self.assertEqual(carve(left, *inscriptions[actors[0]]), [tongxin.carve_result()])
        left.npcs.terrain.pos = (49852, 47387, 1000, 0)
        first = tongxin.carve_notice(actors, {actors[0]: inscriptions[actors[0]]})
        self.assertEqual(carve(left, *inscriptions[actors[0]]), [tongxin.carve_result(inscriptions[actors[0]]), first])
        self.assertIn(first, right.team.poll_replies())
        both = tongxin.carve_notice(actors, inscriptions)
        self.assertEqual(carve(right, *inscriptions[actors[1]]), [tongxin.carve_result(inscriptions[actors[1]]), both])
        self.assertIn(both, left.team.poll_replies())
        self.assertEqual(carve(right, *inscriptions[actors[1]]), [tongxin.carve_result(inscriptions[actors[1]])])
        self.assertEqual(send(right, tongxin.CONFIRM, tongxin.CONFIRM_BODY), [])
        self.assertTrue(all(store.state.social['tongxin'] is None for store in stores))

        now[0] += 3
        self.assertEqual(send(left, tongxin.CONFIRM, tongxin.CONFIRM_BODY), [])
        self.assertEqual(send(left, tongxin.CONFIRM, tongxin.CONFIRM_BODY), [])
        with patch.object(purchases, '_replace_purchase_bytes', side_effect=OSError('test journal unavailable')):
            self.assertEqual(send(right, tongxin.CONFIRM, tongxin.CONFIRM_BODY), [tongxin.create_result(accepted=False)])
        self.assertEqual([store.path.read_bytes() for store in stores], before)
        self.assertTrue(all(store.state.social['tongxin'] is None for store in stores))
        self.assertTrue(all('6709' not in store.state.achievements.get('counters', {}) for store in stores))

        replace_bytes = purchases._replace_purchase_bytes

        def fail_right_save(path, data):
            if path == stores[1].path:
                raise OSError('test second save unavailable after journal')
            return replace_bytes(path, data)

        success = tongxin.create_result(accepted=True)
        with patch.object(purchases, '_replace_purchase_bytes', side_effect=fail_right_save):
            self.assertEqual(send(right, tongxin.CONFIRM, tongxin.CONFIRM_BODY), [success])
        self.assertTrue((base.root / purchases._FAMILY_JOURNAL).exists())
        relation_id = left.instance_id
        self.assertIn(success, left.poll_replies())
        for session, store, partner in zip(sessions, stores, reversed(stores), strict=True):
            name, color = inscriptions[store.actor]
            relation = dict(partner=partner.actor, id=relation_id, created_at=1800000103,
                            inscription=dict(name=name, color=color))
            self.assertEqual(store.state.social['tongxin'], relation)
            self.assertEqual(store.state.achievements['counters']['6709'], 1)
            self.assertNotIn('6574', store.state.achievements['counters'])
            self.assertNotIn('21843', store.state.achievements['counters'])
            cold = PurchaseStore(store.path, store.actor, store.policies)
            self.assertEqual(cold.state.social['tongxin'], relation)
            self.assertEqual(cold.state.achievements['counters']['6709'], 1)
            updates = session.achievements.sync(force=True)
            self.assertEqual(session.achievements.values.get(6709), 1)
            self.assertIn(6709, session.achievements.ready)
            if session is right:
                self.assertIn(build_requirement_value(6709,1), updates)
                refreshed = set()
                for packet in updates:
                    if struct.unpack_from('>I',packet,4)[0] == 0x1d79:
                        count, = struct.unpack_from('>i',packet,12)
                        refreshed.update(struct.unpack_from(f'>{count}I',packet,16))
                self.assertIn(6709,refreshed)
            self.assertEqual(send(session, tongxin.QUERY, bytes.fromhex('0100000000')),
                             [tongxin.relationship_snapshot(relation)])
            self.assertEqual(send(session, tongxin.CONFIRM, tongxin.CONFIRM_BODY), [])
        self.assertFalse((base.root / purchases._FAMILY_JOURNAL).exists())

        now[0] = 400
        for session, role in zip(sessions, roles, strict=True):
            session.npcs.terrain.pos = (role['map_x'], role['map_y'], 1000, 0)
            returned, = scene_packets(session.poll_replies())
            self.assertEqual((returned['map_id'], returned['x'], returned['y']),
                             (role['map_id'], role['map_x'], role['map_y']))
            self.assertIsNone(session.instances.context)

    def test_mall_monkey_gift_jade_credits_the_guild(self):
        import family_resource_donation as resources
        from native_purchase_store import PurchaseStore
        from native_role_store import save_roles
        from static.mall.emulate_empty_actor import CPU
        from static.test_native_gifts import error as use_error, request as use
        from static.test_native_mall import request as buy

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role = dict(base.session.roles.roles[0], level=130)
        save_roles(base.root/'offline_roles.json', [role])
        session = base.fresh()
        base.login(session)
        base.select(session, role)
        actor = role['actor_id']
        store = session.active[2].store
        points = store.state.wallets['bound_points']
        silver = store.state.wallets['bound_silver']

        def stock(template):
            return sum(item.count for item in store.state.items if item.template_id==template)

        def acknowledgement(packets, opcode):
            return next(p for p in packets if int.from_bytes(p[4:8],'big')==opcode)

        checkout = buy([(541,1,25800,1)],tick=800,actor=actor)
        reply = acknowledgement(session.handle_request(0x3a6b,checkout),0x3a6c)
        self.assertEqual(struct.unpack_from('>i',reply,12)[0],0)
        self.assertEqual((stock(2490059),store.state.wallets['bound_points']),(1,points-25800))
        gift = next(i for i in store.state.items if i.template_id==2490059)
        packet = use(801,gift.position,actor)
        session.gifts.randbelow = lambda _: 0
        self.assertEqual(use_error(session.handle_request(0x3e80,packet)),0)
        self.assertEqual((stock(2490059),stock(3000007),store.state.wallets['bound_silver']),
                         (0,500,silver+8_000_000))
        saved = store.path.read_bytes()
        self.assertEqual(use_error(session.handle_request(0x3e80,packet)),0)
        self.assertEqual(store.path.read_bytes(),saved)

        jade, = [i for i in store.state.items if i.template_id==3000007]
        self.assertEqual(jade.flags,1)
        submit = request(resources.REQUEST,actor,struct.pack('>BQi',resources.BAG,0,jade.position))
        self.assertEqual(CPU(submit[28:]).run(0x39d42f0),(0,13))

        def donate(error):
            packets = session.handle_request(resources.REQUEST,submit)
            reply = acknowledgement(packets,resources.RESULT)
            self.assertEqual(CPU(reply[12:]).run(0x3915840),(0,16))
            self.assertEqual(struct.unpack_from('>Qii',reply,12),(actor,resources.BAG,error))

        donate(family.LOCAL_REJECT)
        self.assertEqual(store.path.read_bytes(),saved)
        charter = buy([(2855,1,3000,0)],tick=802,actor=actor)
        reply = acknowledgement(session.handle_request(0x3a6b,charter),0x3a6c)
        self.assertEqual(struct.unpack_from('>i',reply,12)[0],0)
        self.assertEqual(stock(2002063),1)
        session.social.join_alliance(actor,5)
        guild = session.social.create_family(actor,dict(name='MallJade',word='',logo=0,npc=0),
                                             request_key='e'*64)['family']
        saved = store.path.read_bytes()
        with patch.object(store,'_commit',side_effect=OSError('isolated jade write failure')):
            donate(family.LOCAL_REJECT)
        self.assertEqual(store.path.read_bytes(),saved)
        self.assertEqual(stock(3000007),500)

        donate(0)
        updated = session.social.family_for(actor)
        self.assertEqual(updated['jade']-guild['jade'],2500)
        self.assertEqual(updated['members'][0]['contribution'],500)
        self.assertEqual((stock(3000007),store.state.wallets['bound_silver']),(0,silver+10_350_000))
        saved = store.path.read_bytes()
        donate(0)
        self.assertEqual(store.path.read_bytes(),saved)
        reopened = PurchaseStore(store.path,actor,store.policies,wall_clock=store.wall_clock)
        self.assertEqual(reopened.state.social,store.state.social)
        self.assertEqual(reopened.state.items,store.state.items)
        self.assertEqual(reopened.state.wallets,store.state.wallets)

    def test_mall_rally_tokens_are_guarded_and_old_receipts_preserved(self):
        from native_mall_catalog import RALLY_PURCHASE_NOTICE, RALLY_USE_NOTICE
        from native_role_store import save_roles
        from native_system_chat import SYSTEM_NOTICE, build_system_chat
        from static.test_native_gifts import request as use
        from static.test_native_mall import request as buy

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role = dict(base.session.roles.roles[0],level=130)
        save_roles(base.root/'offline_roles.json',[role])
        actor = role['actor_id']
        session = base.fresh()
        base.login(session)
        base.select(session,role)
        store = session.active[2].store
        now = int(store.wall_clock())
        store.wall_clock = lambda: now

        def only(packets, opcode):
            packet, = [p for p in packets if int.from_bytes(p[4:8],'big')==opcode]
            return packet

        def submit(lines,tick):
            packet = buy(lines,tick=tick,actor=actor)
            return packet,session.handle_request(0x3a6b,packet)

        shop = ((16,1,1280,0),(130,1,1280,1),(1324,1,4800,0),(1325,1,4800,1))
        # Reproduce two already-paid carts using the exact original checkout path.
        receipts = []
        with patch('native_mall_catalog.RALLY_ITEMS',frozenset()):
            for index,line in enumerate((shop[0],shop[2]),700):
                packet,replies = submit([line],index)
                self.assertEqual(struct.unpack_from('>i',only(replies,0x3a6c),12)[0],0)
                receipts.append(packet)
        expected = copy.deepcopy(store.state)
        saved = store.path.read_bytes()
        for index,line in enumerate(shop,720):
            for tick,lines in ((index,[line]),(index+10,[(124,1,50,1),line])):
                _, replies = submit(lines,tick)
                self.assertLess(struct.unpack_from('>i',only(replies,0x3a6c),12)[0],0)
                self.assertEqual(only(replies,SYSTEM_NOTICE),build_system_chat(RALLY_PURCHASE_NOTICE,server_time=now))
                self.assertEqual(store.state,expected)
                self.assertEqual(store.path.read_bytes(),saved)
        for packet in receipts:
            replies = session.handle_request(0x3a6b,packet)
            self.assertEqual(struct.unpack_from('>i',only(replies,0x3a6c),12)[0],0)
            self.assertEqual(store.path.read_bytes(),saved)
        for tick, template in enumerate((9554041,2490081),750):
            item = next(i for i in store.state.items if i.template_id==template)
            replies = session.handle_request(0x3e80,use(tick,item.position,actor))
            self.assertEqual(struct.unpack_from('>i',only(replies,0x3e81),13)[0],-120008)
            self.assertEqual(only(replies,SYSTEM_NOTICE),build_system_chat(RALLY_USE_NOTICE,server_time=now))
            self.assertEqual(store.state,expected)
            self.assertEqual(store.path.read_bytes(),saved)


    def test_submit_guild_resources_from_bag_and_near_original_npc(self):
        from actor_activity_state import DAY
        import family_dkp
        import family_resource_donation as resources
        from native_role_store import save_roles
        from native_world_npcs import npc_actor_id
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from weekly_calendar_state import week_start

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        base.terrain.deactivate = lambda: None
        role = dict(base.session.roles.roles[0], level=130, map_id=10010, map_x=223504, map_y=106287)
        save_roles(base.root / 'offline_roles.json', [role])
        base.terrain.pos = (223504, 106287, 1000, 0)
        session, actor = base.fresh(), role['actor_id']
        base.login(session)
        base.select(session, role)
        mall = session.active[2]
        store = mall.store
        now = [week_start(store.wall_clock()) + 500]
        store.wall_clock = lambda: now[0]
        draft = copy.deepcopy(store.state)
        draft.wallets['bound_silver'] = 150000
        for template, count in ((2002063, 1), (3000006, 10), (2002054, 1010), (3000007, 1002), (2002055, 2)):
            store._deliver(draft, Offer(f'test.resource.{template}', template, count, 'points', 0, 1), 1)
        store._commit(draft)
        mall._restore()

        def stock(template):
            return sum(item.count for item in store.state.items if item.template_id == template)

        def use(template, seq=87, owner=actor):
            position = next(item.position for item in store.state.items if item.template_id == template)
            payload = struct.pack('>BQi', resources.BAG, 0, position)
            return struct.pack('>IIIIQI', 28 + len(payload), resources.REQUEST, 0, seq, owner, resources.REQUEST) + payload

        def submit(packet, error):
            wire = packet[28:]
            self.assertEqual(CPU(wire).run(0x39D42F0), (0, len(wire)))
            packets = session.handle_request(resources.REQUEST, packet)
            body = next(p[12:] for p in packets if int.from_bytes(p[4:8], 'big') == resources.RESULT)
            decoder = CPU(body)
            self.assertEqual(decoder.run(0x3915840), (0, len(body)))
            self.assertEqual(decoder.read(OUTPUT, 8), actor)
            self.assertEqual(struct.unpack('>Qii', body), (actor, wire[0], error))
            return {int.from_bytes(p[4:8], 'big') for p in packets}

        def load_at_resource_npc(map_id, x, y):
            base.terrain.pos = (x, y, 1000, 0)
            session.handle_request(0xd47, request(0xd47, actor, struct.pack('>III', map_id, 0, 0)))
            session.npcs.poll_replies()
            key = session.npcs.pending
            _, scene, points = next(call for call in base.terrain.calls if call[0] == key)
            base.terrain.results[key] = dict(scene=scene, points=[dict(p, ok=True, wire_z=500, physical_z=1000,
                                                                    z_factor=2) for p in points])
            session.npcs.poll_replies()

        def resource_ranks(money, jade):
            replies = session.handle_request(family.MEMBER_REQ, request(family.MEMBER_REQ, actor, bytes(4)))
            body = next(p[12:] for p in replies if int.from_bytes(p[4:8], 'big') == family.MEMBER_RSP)
            self.assertEqual(struct.unpack_from('>Qi', body), (0, 1))
            member = CPU(body[12:])
            self.assertEqual(member.run(0x39C6920), (0, 723))
            self.assertEqual(tuple(member.read(OUTPUT + 0xaa + i * 8, 8) for i in range(3)), money)
            self.assertEqual(tuple(member.read(OUTPUT + 0xc2 + i * 8, 8) for i in range(3)), jade)

        money = use(3000006)
        submit(money, family.LOCAL_REJECT)
        self.assertEqual(stock(3000006), 10)
        session.social.join_alliance(actor, 5)
        guild = session.social.create_family(actor, dict(name='资源验证', word='玉', logo=0, npc=0),
                                             request_key='e' * 64)['family']
        initial_silver = store.state.wallets['bound_silver']
        before = store.path.read_bytes()
        with patch.object(store, '_commit', side_effect=OSError('write failed')):
            submit(money, family.LOCAL_REJECT)
        self.assertEqual(store.path.read_bytes(), before)
        self.assertEqual(stock(3000006), 10)
        self.assertEqual(session.handle_request(resources.REQUEST, use(3000006, owner=actor + 1)), [])
        self.assertTrue({0x3E82, family.INFO_NFY, family.MEMBER_RSP, family.SELF_CONT_NFY} <= submit(money, 0))
        self.assertEqual(stock(3000006), 0)
        self.assertEqual(store.state.wallets['bound_silver'], initial_silver + 50000)
        before = store.path.read_bytes()
        submit(money, 0)
        self.assertEqual(store.path.read_bytes(), before)
        submit(use(3000007), 0)
        self.assertEqual(stock(3000007), 2)
        self.assertEqual(stock(2002055), 2)
        submit(use(2002055), family.LOCAL_REJECT)

        rid = npc_actor_id(10010, 12195)
        bulk = request(resources.REQUEST, actor, struct.pack('>BQi', resources.NPC_PUBLIC, rid, 0))
        submit(bulk, family.LOCAL_REJECT)
        load_at_resource_npc(10010, 223504, 106287)
        self.assertTrue(session.npcs.family_resource_npc(rid))
        base.terrain.pos = (223805, 106287, 1000, 0)
        submit(bulk, family.LOCAL_REJECT)
        base.terrain.pos = (223504, 106287, 1000, 0)
        submit(bulk, 0)
        self.assertEqual(stock(2002054), 20)
        submit(use(2002054), family.LOCAL_REJECT)
        family_row = session.social.family_for(actor)
        self.assertEqual(family_row['money'] - guild['money'], 10000000)
        self.assertEqual(family_row['jade'] - guild['jade'], 5000)
        self.assertEqual(family_row['members'][0]['contribution'], 1010)
        self.assertEqual(store.state.wallets['bound_silver'], initial_silver + 5050000)
        self.assertEqual(session.social.health_data()[1].get('6'), 10000000)
        self.assertEqual([r[1:3] for r in family_dkp.pve_records(store.state.social, guild['id'], now[0])],
                         [(family_dkp.MONEY, 1), (family_dkp.JADE, 500), (family_dkp.MONEY, 99)])
        cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock)
        self.assertEqual(cold.state.social['resource_donation']['spent'], [1000, 1000])
        now[0] += DAY
        submit(use(2002055, seq=88), 0)
        self.assertEqual(store.state.social['resource_donation']['spent'], [0, 2])
        self.assertEqual(session.social.family_for(actor)['jade'] - guild['jade'], 5010)
        self.assertEqual(store.state.wallets['bound_silver'], initial_silver + 5050000)

        draft = copy.deepcopy(store.state)
        store._deliver(draft, Offer('test.resource.home', 3000006, 1, 'points', 0, 1), 1)
        store._commit(draft)
        mall._restore()
        entered = session.handle_request(family.ENTER_HOME_REQ, request(family.ENTER_HOME_REQ, actor, b'\0'))
        self.assertEqual(entered[0][12:], bytes(4))
        load_at_resource_npc(250014, 75765, 148789)
        rid = npc_actor_id(250014, 491)
        self.assertTrue(session.npcs.family_resource_npc(rid))
        before = session.social.family_for(actor)
        submit(request(resources.REQUEST, actor, struct.pack('>BQi', resources.NPC_PERSONAL, rid, 0)), 0)
        after = session.social.family_for(actor)
        self.assertEqual((after['money'] - before['money'], after['jade'] - before['jade']), (10000, 10))
        self.assertEqual((stock(3000006), stock(3000007), stock(2002054)), (0, 0, 20))
        resource_ranks((10010000, 10010000, 0), (5020, 5020, 0))
        now[0] += 7 * DAY
        resource_ranks((10010000, 0, 10010000), (5020, 0, 5020))

        capacity = resources.rules()[resources.MONEY][1]
        draft = copy.deepcopy(store.state)
        draft.social['owned_family'].update(tech={'2': [1, 0, 0]}, money=capacity-20_100)
        store._commit(draft)
        submitted = use(2002054, seq=89)
        submit(submitted, 0)
        self.assertEqual(stock(2002054), 19)
        self.assertEqual(session.social.family_for(actor)['money'], capacity-10_000)
        resource_ranks((10020000, 10000, 10010000), (5020, 0, 5020))
        self.assertEqual(session.social.health_data()[1]['6'], 10_100)
        before = store.path.read_bytes()
        submit(submitted, 0)
        submit(use(2002054, seq=90), family.LOCAL_REJECT)
        self.assertEqual(store.path.read_bytes(), before)

    def test_guild_rebate_counts_committed_mall_spending_and_claims_once_after_transfer(self):
        import family_rebate as rebate
        from native_role_protocol import SERVER_ID_INFO
        from native_role_store import save_roles
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from static.test_native_mall import request as mall_order

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        leader = base.session
        peer = dict(role, actor_id=role['actor_id'] + 1, name='里程碑成员')
        save_roles(base.root / 'offline_roles.json', [role, peer])
        now = [rebate.START - 1]

        def load(profile):
            session = base.fresh()
            base.login(session)
            packets = base.select(session, profile)
            body = next(p[8:] for p in packets if int.from_bytes(p[4:8], 'big') == SERVER_ID_INFO)
            native = CPU(body)
            native.reg['r8'] = 0x358
            self.assertEqual(native.run(0x3BE0FF0), (0, len(body)))
            self.assertEqual((native.read(OUTPUT + 4, 4), native.read(OUTPUT + 9, 4),
                              native.read(OUTPUT + 13, 4), native.read(OUTPUT + 17, 4)), (28, 1, 28, 1))
            session.active[2].store.wall_clock = lambda: now[0]
            return session

        def request_family(session, mid, body):
            return session.handle_request(mid, request(mid, session.role['actor_id'], body))

        def packet_body(packets, opcode):
            return next(p[12:] for p in packets if int.from_bytes(p[4:8], 'big') == opcode)

        def query(session, total, *claimed):
            body = packet_body(request_family(session, rebate.QUERY, b'\0'), rebate.QUERY_RSP)
            native = CPU(body)
            self.assertEqual(native.run(0x39F85E0), (0, len(body)))
            self.assertEqual(native.read(OUTPUT, 8), total)
            self.assertEqual(native.read(OUTPUT + 8, 4), len(claimed))
            self.assertEqual(tuple(native.read(OUTPUT + 12 + 4 * i, 4) for i in range(len(claimed))), claimed)

        def claim(session, tier, error):
            packets = request_family(session, rebate.CLAIM, struct.pack('>i', tier))
            body = packet_body(packets, rebate.CLAIM_RSP)
            native = CPU(body)
            self.assertEqual(native.run(0x38F3320), (0, len(body)))
            self.assertEqual(struct.unpack('>ii', body), (error, tier))
            return packets

        def buy(session, count, tick):
            order = mall_order([(9809, count, count * 800, 0)], tick=tick, actor=session.role['actor_id'])
            self.assertEqual(packet_body(session.handle_request(0x3A6B, order), 0x3A6C)[:4], bytes(4))

        store = leader.active[2].store
        store.wall_clock = lambda: now[0]
        junior = load(peer)
        actor, member = role['actor_id'], peer['actor_id']
        leader.social.join_alliance(actor, 5)
        junior.social.join_alliance(member, 5)
        draft = copy.deepcopy(store.state)
        draft.wallets['bound_silver'] = 150000
        store._deliver(draft, Offer('test.rebate.papers', 2002063, 1, 'points', 0, 1), 1)
        store._commit(draft)
        guild = leader.social.create_family(actor, dict(name='返利验证', word='缘', logo=1, npc=0),
                                             request_key='a' * 64)['family']['id']
        junior.social.join_family(member, guild, '')
        leader.social.join_list(actor, applicant_ids=[member], agree=True, request_key='b' * 64)
        junior.social.receive_reviews()
        buy(leader, 1, 10)
        query(leader, 0)
        now[0] = rebate.START
        buy(leader, 625, 11)
        buy(junior, 625, 12)
        buy(junior, 625, 12)
        query(leader, 1000000)
        query(junior, 1000000)
        body = packet_body(request_family(leader, family.MEMBER_REQ, bytes(4)), family.MEMBER_RSP)
        self.assertEqual(struct.unpack_from('>Qi', body), (0, 2))
        member_scores = {}
        for offset in (12, 735):
            decoder = CPU(body[offset:offset + 723])
            self.assertEqual(decoder.run(0x39C6920), (0, 723))
            member_scores[decoder.read(OUTPUT, 8)] = decoder.read(OUTPUT + 714, 4)
        self.assertEqual(member_scores, {actor: 500000, member: 500000})
        self.assertEqual(leader.handle_request(rebate.QUERY, request(rebate.QUERY, member, b'\0')), [])
        claim(junior, 1, family.LOCAL_REJECT)
        claim(leader, 2, family.LOCAL_REJECT)

        before = store.path.read_bytes()
        with patch.object(store, '_commit', side_effect=OSError('write failed')):
            claim(leader, 1, family.LOCAL_REJECT)
        self.assertEqual(store.path.read_bytes(), before)
        query(leader, 1000000)
        self.assertTrue(packet_body(claim(leader, 1, 0), 0x3E82))
        for template, count, flags in rebate.packages()[1908180]:
            self.assertEqual(sum(item.count for item in store.state.items
                                 if (item.template_id, item.flags) == (template, flags)), count)
        before = store.path.read_bytes()
        claim(leader, 1, family.LOCAL_REJECT)
        self.assertEqual(store.path.read_bytes(), before)

        leader.social.transfer_family_leadership(member, 'c' * 64)
        successor = load(peer)
        query(successor, 1000000, 1)
        claim(successor, 1, family.LOCAL_REJECT)
        now[0] = rebate.END
        query(successor, 0)
        claim(successor, 1, family.LOCAL_REJECT)

    def test_league_opponents_load_one_battle_and_return_at_close(self):
        from actor_activity_state import DAY
        from build_scene_probe import decode_scene
        import family_league as league
        from native_role_store import save_roles
        from native_world_npcs import npc_actor_id
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        base.terrain.deactivate = lambda: None
        role, _, _ = base.enter_world()
        leader, leader_terrain = base.session, base.terrain
        rival = dict(role, actor_id=role['actor_id'] + 1, name='天火对手', level=129)
        recruit = dict(role, actor_id=role['actor_id'] + 2, name='天火新成员')
        save_roles(base.root / 'offline_roles.json', [role, rival, recruit])
        week = league.SEASONS['8'].starts
        now = [week - 7 * DAY]

        def send(session, mid, body, seq=87):
            actor = session.role['actor_id']
            return session.handle_request(mid, struct.pack('>IIIIQI', 28 + len(body), mid, 0, seq, actor, mid) + body)

        def load(session, map_id):
            return send(session, 0xd47, struct.pack('>III', map_id, 0, 0))

        def start_session(profile):
            terrain = base.terrain = type(leader_terrain)()
            terrain.deactivate = lambda: None
            terrain.pos = (profile['map_x'], profile['map_y'], 1000, 0)
            session = base.fresh()
            base.login(session)
            base.select(session, profile)
            session.active[2].store.wall_clock = lambda: now[0]
            load(session, profile['map_id'])
            return session, terrain

        def packets_of(packets, opcode):
            return [p for p in packets if int.from_bytes(p[4:8], 'big') == opcode]

        def transport(packets):
            body = packets_of(packets, league.ENTER_RSP)[0][12:]
            decoded = CPU(body)
            self.assertEqual(decoded.run(0x39e98f0), (0, len(body)))
            return decoded

        def scene(packets):
            decoded = decode_scene(packets_of(packets, 0x3fd)[0])
            return decoded['map_id'], decoded['x'], decoded['y']

        def event_slots(packets, actor):
            body = packets_of(packets, 0x138b)[0][12:]
            decoded = CPU(body)
            self.assertEqual(decoded.run(0x3a2bdb0), (0, len(body)))
            self.assertEqual(struct.unpack_from('>iiI', body), (0, league.EVENT, week + league.EARLY_ENTRY))
            slots = struct.unpack_from('>32i', body, 12)
            table = 12 + 32 * 4 + 32 * 8 + 205 * 40
            count, = struct.unpack_from('>I', body, table)
            rows = dict((rid, values) for rid, *values in
                        struct.iter_unpack('>Q40i', body[table + 4:table + 4 + count * 168]))
            self.assertEqual(len(rows), count)
            return slots, rows[actor]

        store = leader.active[2].store
        store.wall_clock = lambda: now[0]
        opponent, rival_terrain = start_session(rival)
        clubs, origins = [], []
        for index, session in enumerate((leader, opponent)):
            actor = session.role['actor_id']
            owner = session.active[2].store
            session.social.join_alliance(actor, 5)
            proposal = copy.deepcopy(owner.state)
            owner._deliver(proposal, Offer('test.league.entry', 2002063, 1, 'points', 0, 1), 1)
            proposal.wallets['bound_silver'] = 250_000
            owner._commit(proposal)
            guild = session.social.create_family(actor, dict(name=f'天火分舵{index}', word=chr(0x4e00+index), logo=index, npc=0),
                                                 request_key='a' * 64)['family']['id']
            proposal = copy.deepcopy(owner.state)
            proposal.social['owned_family'].update(level=6, health=8000)
            owner._commit(proposal)
            clubs.append(guild)
            origins.append(session.travel.current_location())
        now[0] = week + DAY
        for session in (leader, opponent):
            ready = send(session, league.APPLY_REQ, b'\0')
            self.assertEqual(packets_of(ready, league.APPLY_RSP)[0][12:], bytes(4))
        junior, _ = start_session(recruit)
        rid = recruit['actor_id']
        junior.social.join_alliance(rid, 5)
        junior.social.join_family(rid, clubs[0], '')
        leader.social.join_list(role['actor_id'], applicant_ids=[rid], agree=True, request_key='b' * 64)
        junior.social.receive_reviews()

        now[0] = week + league.EARLY_ENTRY - 1
        self.assertNotEqual(transport(send(leader, league.ENTER_REQ, b'\0')).read(OUTPUT, 4), 0)
        self.assertEqual(send(leader, league.ENTER_REQ, b''), [])
        self.assertFalse(leader.instances.context)
        self.assertEqual(leader.social.league_draw()[0], week)
        now[0] += 1
        with patch.dict(leader.role, level=104):
            self.assertNotEqual(transport(send(leader, league.ENTER_REQ, b'\0')).read(OUTPUT, 4), 0)
        before = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertNotEqual(transport(send(leader, league.ENTER_REQ, b'\0')).read(OUTPUT, 4), 0)
        self.assertEqual(store.path.read_bytes(), before)
        self.assertIsNone(leader.instances.context)
        for index, (session, terrain) in enumerate(((leader, leader_terrain), (opponent, rival_terrain))):
            opened = league.EARLY_ENTRY if index == 0 else league.NORMAL_ENTRY
            now[0] = week + opened
            entered = send(session, league.ENTER_REQ, b'\0')
            check = transport(entered)
            self.assertEqual((check.read(OUTPUT, 4), check.read(OUTPUT + 8, 8)), (0, clubs[1 - index]))
            context = session.instances.context
            side = context['league_match']['side']
            self.assertEqual(context['league_match']['pair'][side - 1], clubs[index])
            self.assertEqual(scene(entered), (league.MAP, *league.START_POINTS[side - 1]))
            self.assertEqual(send(session, league.ENTER_REQ, b'\0'), [])
            self.assertFalse(packets_of(entered, 0x1391))
            terrain.pos = (*league.START_POINTS[side - 1], 1000, 0)
            loaded = load(session, league.MAP)
            slots, personal = event_slots(loaded, session.role['actor_id'])
            self.assertEqual((slots[2], slots[22], personal[9], personal[14]),
                             (1, league.FIRST_START - opened, side, side))
            self.assertEqual(len(packets_of(loaded, 0x1391)), 1)
            snapshot = PurchaseStore(session.active[2].store.path, session.role['actor_id'], store.policies)
            self.assertEqual(snapshot.state.travel['instance'], session.instances.context)
        self.assertEqual(leader.instances.context['id'], opponent.instances.context['id'])
        self.assertNotEqual(leader.instances.context['league_match']['side'], opponent.instances.context['league_match']['side'])
        gongli = {}
        for session in (leader, opponent):
            context = session.instances.context
            entry = session.active[2].store.state.social['league_hits'][str(context['id'])]
            self.assertEqual(entry['gongli'], session.profile['_ratings']['gongli'])
            gongli[entry['side']] = entry['gongli']
        self.assertNotEqual(transport(send(junior, league.ENTER_REQ, b'\0')).read(OUTPUT, 4), 0)

        now[0] = week + league.FIRST_START
        active = list(leader.poll_replies())
        slots, _ = event_slots(active, role['actor_id'])
        self.assertEqual((slots[2], slots[15], slots[22]), (2, 0, 0))
        self.assertIn(league.START_NOTICE, [struct.unpack_from('>i', p, 20)[0] for p in packets_of(active, 0x138d)])
        self.assertEqual(packets_of(list(leader.poll_replies()), 0x138b), [])
        self.assertNotEqual(transport(send(junior, league.ENTER_REQ, b'\0')).read(OUTPUT, 4), 0)

        side = leader.instances.context['league_match']['side']
        point, x, y = league.COACH_POINTS[3 if side == 1 else 2]
        coach = npc_actor_id(league.MAP, point)
        service = struct.pack('>QiI', coach, league.COACH_RETURN, 0)
        refused = send(leader, 0x151a, service)
        self.assertEqual(struct.unpack_from('>i', packets_of(refused, 0x1519)[0], 12), (-1,))
        leader_terrain.pos = (x, y, 1000, 0)
        leader.npcs.retry_at = 0
        leader.npcs.poll_replies()
        if leader.npcs.pending is not None:
            key, token, points = next(call for call in leader_terrain.calls if call[0] == leader.npcs.pending)
            leader_terrain.results[key] = dict(scene=token, points=[
                dict(**p, ok=True, wire_z=500, physical_z=1000, z_factor=2) for p in points])
            leader.npcs.poll_replies()
        self.assertIsNotNone(leader.npcs.interaction_point(coach), (leader.npcs.position, leader.npcs.visible, base.events[-8:]))
        dialogue = send(leader, 0xcdc, struct.pack('>Q', coach))
        self.assertEqual(struct.unpack_from('>QiBi', packets_of(dialogue, 0xce5)[0], 12),
                         (coach, 0, 1, league.COACH_RETURN))
        manual = send(leader, 0x151a, service)
        self.assertEqual(struct.unpack('>iQiI', packets_of(manual, 0x1519)[0][12:]), (0, coach, league.COACH_RETURN, 0))
        self.assertEqual(scene(manual), tuple(origins[0][key] for key in ('map_id', 'x', 'y')))
        self.assertEqual(len(packets_of(manual, 0x1392)), 1)
        leader_terrain.pos = (origins[0]['x'], origins[0]['y'], 1000, origins[0]['layer'])
        load(leader, role['map_id'])
        self.assertIsNone(leader.instances.context)
        now[0] = week + league.FIRST_END
        result_time = list(opponent.poll_replies())
        slots, _ = event_slots(result_time, rival['actor_id'])
        winning_side = 3 if gongli[1] == gongli[2] else max(gongli, key=gongli.get)
        self.assertEqual((slots[2], slots[10], slots[15], slots[22]), (3, winning_side, 1500, 420))
        self.assertFalse(packets_of(result_time, 0x3fd))
        now[0] = week + league.FIRST_CLOSE
        finished = list(opponent.poll_replies())
        self.assertEqual(scene(finished), tuple(origins[1][key] for key in ('map_id', 'x', 'y')))
        self.assertEqual(len(packets_of(finished, 0x1392)), 1)
        self.assertIn(league.CLOSE_NOTICE, [struct.unpack_from('>i', p, 20)[0] for p in packets_of(finished, 0x138d)])
        rival_terrain.pos = (origins[1]['x'], origins[1]['y'], 1000, origins[1]['layer'])
        load(opponent, rival['map_id'])
        self.assertIsNone(opponent.instances.context)

        now[0] = week + 7 * DAY + league.NORMAL_ENTRY
        pending = send(leader, league.ENTER_REQ, b'\0')
        self.assertEqual(transport(pending).read(OUTPUT, 4), 0)
        now[0] = week + 7 * DAY + league.FIRST_END
        late = load(leader, league.MAP)
        self.assertEqual(scene(late), tuple(origins[0][key] for key in ('map_id', 'x', 'y')))
        self.assertFalse(packets_of(late, 0x1391))
        self.assertIsNone(leader.instances.context)
        self.assertIsNone(store.state.travel['pending'])
        self.assertFalse(any(row['week'] == now[0] - league.FIRST_END for row in store.state.social['league_hits'].values()))

    def test_league_draw_settles_both_rounds_and_opens_the_shared_second_battles(self):
        import json
        from types import SimpleNamespace
        from actor_activity_state import DAY
        import family_league as league
        import family_league_schedule as schedule
        from family_league_towers import BASES
        from native_family import FamilyService
        from native_mall import INITIAL_WALLETS
        from native_role_store import save_roles
        from native_social import NativeSocial
        from role_appearance_store import store_path
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        session = base.session
        store = session.active[2].store
        season = league.SEASONS['8']
        draw = season.starts + league.DRAW_OFFSET
        now = [season.starts - 7 * DAY]
        store.wall_clock = lambda: now[0]
        peers = [dict(role, actor_id=role['actor_id'] + i, name=f'联赛角色{i}', level=level)
                 for i, level in enumerate(range(129, 121, -1), 1)]
        save_roles(base.root / 'offline_roles.json', [role, *peers])
        stores = [store, *(PurchaseStore(store_path(base.root, peer['actor_id']), peer['actor_id'], store.policies,
                                         initial_wallets=INITIAL_WALLETS, wall_clock=store.wall_clock) for peer in peers)]
        services = [session.social, *(NativeSocial(SimpleNamespace(store=other, nonce=f'league-draw-{i}'), peer,
                                                   session.social.emit)
                                      for i, (other, peer) in enumerate(zip(stores[1:], peers, strict=True)))]
        guilds = []
        handlers = [session.handle_request]
        for i, (social, account) in enumerate(zip(services, stores, strict=True)):
            social.join_alliance(social.actor, 5 if i % 2 == 0 else 6)
            proposed = copy.deepcopy(account.state)
            account._deliver(proposed, Offer('test.league.family', 2002063, 1, 'points', 0, 1), 1)
            proposed.wallets['bound_silver'] = 250_000
            account._commit(proposed)
            guild = social.create_family(social.actor, dict(name=f'联赛帮派{i}', word=chr(0x4e00+i), logo=i, npc=0),
                                         request_key='a' * 64)['family']['id']
            proposed = copy.deepcopy(account.state)
            proposed.social['owned_family'].update(level=6, health=8000)
            account._commit(proposed)
            guilds.append(guild)
            if i:
                handlers.append(FamilyService(social.actor, social.emit, social).handle_request)
        now[0] = season.starts + DAY
        for i, social in enumerate(services):
            if i == 4:
                continue
            packets = handlers[i](league.APPLY_REQ, request(league.APPLY_REQ, social.actor, b'\0'))
            self.assertIn(bytes(4), [p[12:] for p in packets if p[4:8] == struct.pack('>I', league.APPLY_RSP)])

        def panel(i):
            packets = handlers[i](league.INFO_REQ, request(league.INFO_REQ, services[i].actor, b'\0'))
            body = next(p[12:] for p in packets if p[4:8] == struct.pack('>I', league.INFO_RSP))
            decoder = CPU(body)
            self.assertEqual(decoder.run(0x39eb8e0), (0, len(body)))
            return body, decoder

        def standings(decoder):
            members = OUTPUT + 0x60d5f
            return [(decoder.read(members + 0x40 * i + 4, 8),
                     *struct.unpack('<iBi', decoder.bytes(members + 0x40 * i + 0x37, 9)))
                    for i in range(4)]

        path = schedule.path_for(base.root, season.starts)
        now[0] = draw - 1
        self.assertEqual(panel(0)[1].read(OUTPUT + 0x60cc6, 1), 0)
        self.assertFalse(path.exists())
        now[0] = draw
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(panel(0)[1].read(OUTPUT, 4), 2**32 + family.LOCAL_REJECT)
        self.assertFalse(path.exists())
        visitor = dict(peers[-1], actor_id=role['actor_id'] + 9, name='联赛访客')
        save_roles(base.root / 'offline_roles.json', [role, *peers, visitor])
        rid = visitor['actor_id']
        visitor_store = PurchaseStore(store_path(base.root, rid), rid, store.policies, wall_clock=store.wall_clock)
        visitor_social = NativeSocial(SimpleNamespace(store=visitor_store, nonce='draw-visitor'), visitor, session.social.emit)
        visitor_service = FamilyService(rid, visitor_social.emit, visitor_social)
        visitor_service.poll_replies()
        self.assertTrue(path.exists())
        self.assertIsNone(visitor_social.league_draw()[2])
        first, decoder = panel(0)
        self.assertEqual(decoder.read(OUTPUT + 0x60cbc, 4), season.starts)
        self.assertEqual(decoder.read(OUTPUT + 0x60cc6, 1), 1)
        self.assertEqual(decoder.read(OUTPUT + 0x60e5f, 1), 1)
        groups = schedule.load(path, season.id, season.starts)
        self.assertEqual([row['id'] for row in groups[0]['guilds']], guilds[:4])
        self.assertEqual([row['id'] for row in groups[1]['guilds']], guilds[5:])
        self.assertGreater(groups[0]['guilds'][0]['top_power'], groups[0]['guilds'][3]['top_power'])
        self.assertEqual(struct.unpack('<iiQQBQQB', decoder.bytes(OUTPUT + 0x60ccf, 42)),
                         (0, 1, guilds[0], guilds[3], 0, guilds[1], guilds[2], 0))
        for i in (1, 2, 3):
            self.assertEqual(panel(i)[0], first)
        self.assertEqual(panel(4)[1].read(OUTPUT + 0x60cc6, 1), 0)
        sealed = path.read_bytes()

        week = season.starts
        first_enter = request(league.ENTER_REQ, role['actor_id'], b'\0')
        origin = session.travel.current_location()
        leader_terrain = base.terrain
        leader_terrain.deactivate = lambda: None
        now[0] = week + league.EARLY_ENTRY
        session.handle_request(league.ENTER_REQ, first_enter)
        first_instance = session.instances.context['id']
        self.assertEqual(first_instance, league.first_round_id(week, (guilds[0], guilds[3])))
        base.terrain.pos = (*league.START_POINTS[0], 1000, 0)
        session.handle_request(0xd47, request(0xd47, role['actor_id'], struct.pack('>III', league.MAP, 0, 0)))

        def record_result(round_no, blue, red, margin=0):
            pair = guilds[blue], guilds[red]
            match = league.round_id(week, pair, round_no)
            for index, side, gongli in ((blue, 1, 2000), (red, 2, 1000)):
                account = stores[index]
                proposed = copy.deepcopy(account.state)
                league.participant(proposed.social, league.CombatSide(match, week, pair, side, 5, round_no), gongli=gongli)
                if (side == 1 and margin > 0) or (side == 2 and margin < 0):
                    proposed.social['league_towers'][str(match)] = {BASES[2-side]: [abs(margin), 0, 0]}
                account._commit(proposed)

        record_result(1, 0, 3, -100000)
        record_result(1, 1, 2)
        record_result(1, 5, 8, 55000)
        record_result(1, 6, 7, 20000)
        first_results = schedule.results_path(base.root, week, 1)
        now[0] = week + league.FIRST_END - 1
        self.assertEqual(panel(0)[0], first)
        self.assertFalse(first_results.exists())
        now[0] += 1
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(panel(0)[1].read(OUTPUT, 4), 2**32 + family.LOCAL_REJECT)
        self.assertFalse(first_results.exists())
        first_results.write_text(json.dumps(dict(schema=schedule.SCHEMA + '-results', version=1, week=week,
                                                 round=1, scores=[[6, 4], [3, 4]])), encoding='utf-8')
        visitor_service.next_review_poll = 0
        visitor_service.poll_replies()
        self.assertEqual(json.loads(first_results.read_text(encoding='utf-8'))['version'], 2)
        bracket, decoder = panel(0)
        self.assertEqual(struct.unpack('<iiQQBQQBQQBQQB', decoder.bytes(OUTPUT + 0x60ccf, 76)),
                         (0, 2, guilds[0], guilds[3], 6, guilds[1], guilds[2], 4,
                          guilds[3], guilds[1], 0, guilds[0], guilds[2], 0))
        for i in (1, 2, 3):
            self.assertEqual(panel(i)[0], bracket)
        self.assertEqual(standings(decoder), [(guilds[i], points, 0, margin) for i, points, margin in
                                             ((3, 3, 100000), (1, 3, 0), (2, 0, 0), (0, 0, -100000))])
        frozen_results = first_results.read_bytes()

        now[0] = week + league.FIRST_CLOSE
        returned = list(session.poll_replies())
        self.assertIn(struct.pack('>I', 0x1392), [p[4:8] for p in returned])
        base.terrain.pos = (origin['x'], origin['y'], 1000, origin['layer'])
        session.handle_request(0xd47, request(0xd47, role['actor_id'], struct.pack('>III', origin['map_id'], 0, 0)))
        self.assertIsNone(session.instances.context)

        now[0] = week + league.SECOND_EARLY_ENTRY
        plane_ids = {}
        for i, profile in enumerate((role, *peers[:3])):
            if i == 0:
                entrant, terrain = session, base.terrain
            else:
                terrain = base.terrain = type(base.terrain)()
                terrain.deactivate = lambda: None
                terrain.pos = (profile['map_x'], profile['map_y'], 1000, 0)
                entrant = base.fresh()
                base.login(entrant)
                base.select(entrant, profile)
                entrant.active[2].store.wall_clock = lambda: now[0]
                entrant.handle_request(0xd47, request(0xd47, profile['actor_id'], struct.pack('>III', profile['map_id'], 0, 0)))
            entered = entrant.handle_request(league.ENTER_REQ, request(league.ENTER_REQ, profile['actor_id'], b'\0'))
            ack = next(p[12:] for p in entered if int.from_bytes(p[4:8], 'big') == league.ENTER_RSP)
            decoder = CPU(ack)
            self.assertEqual(decoder.run(0x39e98f0), (0, len(ack)))
            opponent = (2, 3, 0, 1)[i]
            self.assertEqual((decoder.read(OUTPUT, 4), decoder.read(OUTPUT + 8, 8)), (0, guilds[opponent]))
            context = entrant.instances.context
            pair = (guilds[0], guilds[2]) if i in (0, 2) else (guilds[3], guilds[1])
            side = pair.index(guilds[i]) + 1
            self.assertEqual(context['league_match'], dict(pair=list(pair), side=side, round=2))
            self.assertEqual(context['id'], league.round_id(week, pair, 2))
            self.assertNotEqual(context['id'], first_instance)
            plane_ids[i] = context['id']
            terrain.pos = (*league.START_POINTS[side - 1], 1000, 0)
            loaded = entrant.handle_request(0xd47, request(0xd47, profile['actor_id'], struct.pack('>III', league.MAP, 0, 0)))
            event = next(p[12:] for p in loaded if int.from_bytes(p[4:8], 'big') == 0x138b)
            self.assertEqual(CPU(event).run(0x3a2bdb0), (0, len(event)))
            self.assertEqual(struct.unpack_from('>iiI', event), (0, league.EVENT, now[0]))
            self.assertEqual(struct.unpack_from('>i', event, 20), (1,))
            cold = PurchaseStore(entrant.active[2].store.path, profile['actor_id'], store.policies)
            stores[i] = entrant.active[2].store
            saved = cold.state.social['league_hits'][str(context['id'])]
            self.assertEqual((saved['round'], saved['gongli']), (2, entrant.profile['_ratings']['gongli']))
        self.assertEqual((plane_ids[0], plane_ids[1]), (plane_ids[2], plane_ids[3]))
        self.assertNotEqual(plane_ids[0], plane_ids[1])
        self.assertIsNone(league.pvp_identity(entrant.world_mobs))

        now[0] = week + league.ROUND_WINDOWS[1][2]
        active = list(entrant.poll_replies())
        event = next(p[12:] for p in active if int.from_bytes(p[4:8], 'big') == 0x138b)
        self.assertEqual(struct.unpack_from('>i', event, 20), (2,))
        self.assertEqual(league.pvp_identity(entrant.world_mobs).round_no, 2)
        record_result(2, 3, 1, 60000)
        record_result(2, 0, 2, -25000)
        record_result(2, 5, 6, 75000)
        record_result(2, 8, 7, -18000)
        now[0] = week + league.SECOND_END
        entrant.family.next_review_poll = 0
        finished = list(entrant.poll_replies())
        event = next(p[12:] for p in finished if int.from_bytes(p[4:8], 'big') == 0x138b)
        self.assertEqual(struct.unpack_from('>i', event, 20), (3,))
        self.assertIsNone(league.pvp_identity(entrant.world_mobs))
        self.assertTrue(schedule.results_path(base.root, week, 2).exists())

        # Profile changes and reconnects preserve both released rounds.
        save_roles(base.root / 'offline_roles.json', [role, *peers[:-2], dict(peers[-2], level=150), peers[-1], visitor])
        cold = PurchaseStore(store.path, session.social.actor, store.policies, wall_clock=store.wall_clock)
        reopened = NativeSocial(SimpleNamespace(store=cold, nonce='draw-reopen'), role, session.social.emit)
        handlers[0] = FamilyService(reopened.actor, reopened.emit, reopened).handle_request
        now[0] = draw + 2 * DAY
        result, decoder = panel(0)
        self.assertEqual(result, panel(2)[0])
        matches = struct.unpack('<iiQQBQQBQQBQQB', decoder.bytes(OUTPUT + 0x60ccf, 76))
        self.assertEqual(matches[:10], (0, 2, guilds[0], guilds[3], 6, guilds[1], guilds[2], 4, guilds[3], guilds[1]))
        self.assertEqual(matches[11:13], (guilds[0], guilds[2]))
        self.assertEqual((matches[10], matches[13]), (3, 8))
        self.assertEqual(standings(decoder), [(guilds[i], points, movement, margin) for i, points, movement, margin in
                                             ((3, 6, 0, 160000), (2, 3, 0, 25000), (1, 3, 0, -60000),
                                              (0, 0, 3, -125000))])
        self.assertEqual(standings(panel(5)[1])[0], (guilds[5], 6, 2, 130000))
        self.assertEqual(path.read_bytes(), sealed)
        self.assertEqual(first_results.read_bytes(), frozen_results)

        next_week = week + 7 * DAY
        next_draw = schedule.path_for(base.root, next_week)
        now[0] = next_week + league.DRAW_OFFSET - 1
        self.assertEqual(panel(0)[0], result)
        self.assertFalse(next_draw.exists())
        now[0] += 1
        self.assertEqual(panel(0)[1].read(OUTPUT + 0x60cc7, 4), 1)
        self.assertEqual(panel(5)[1].read(OUTPUT + 0x60cc7, 4), 0)
        refreshed = schedule.load(next_draw, season.id, next_week)
        self.assertEqual([{row['id'] for row in group['guilds']} for group in refreshed],
                         [{guilds[i] for i in (1, 2, 3, 5)}, {guilds[i] for i in (0, 6, 7)}, {guilds[8]}])
        self.assertEqual(standings(panel(0)[1])[-1], (0, 0, 0, 0))
        self.assertTrue(all(points == margin == movement == 0 for _, points, movement, margin in standings(panel(0)[1])))

        returned = list(session.poll_replies())
        self.assertIn(struct.pack('>I', 0x1392), [p[4:8] for p in returned])
        leader_terrain.pos = (origin['x'], origin['y'], 1000, origin['layer'])
        session.handle_request(0xd47, request(0xd47, role['actor_id'], struct.pack('>III', origin['map_id'], 0, 0)))
        now[0] = next_week + league.NORMAL_ENTRY
        entered = session.handle_request(league.ENTER_REQ, first_enter)
        ack = next(p[12:] for p in entered if int.from_bytes(p[4:8], 'big') == league.ENTER_RSP)
        decoder = CPU(ack)
        self.assertEqual(decoder.run(0x39e98f0), (0, len(ack)))
        pair = next(pair for pair in schedule.first_pairs(refreshed[1]['guilds']) if guilds[0] in pair)
        self.assertEqual((decoder.read(OUTPUT, 4), decoder.read(OUTPUT + 8, 8)), (0, next(g for g in pair if g != guilds[0])))
        self.assertEqual((session.instances.context['created'], session.instances.context['id']),
                         (next_week, league.first_round_id(next_week, pair)))

    def test_playoff_and_regular_guilds_enter_separate_battles_after_qualification(self):
        from types import SimpleNamespace
        from actor_activity_state import DAY
        import family_drunk_mail_protocol as mail
        import family_league as league
        import family_league_playoffs as playoffs
        import family_league_rewards as rewards
        import family_league_schedule as schedule
        from family_league_towers import BASES, TARGETS
        from native_mall import INITIAL_WALLETS
        from native_role_store import save_roles
        from native_social import NativeSocial
        from role_appearance_store import store_path
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        session, leader_terrain = base.session, base.terrain
        leader_terrain.deactivate = lambda: None
        roles = [role, *(dict(role, actor_id=role['actor_id'] + i, name=f'天阶角色{i}') for i in range(1, 6))]
        save_roles(base.root / 'offline_roles.json', roles)
        season = league.SEASONS['8']
        finalized_week = league.week_start(season.regular_ends)
        now = [finalized_week - 7 * DAY]
        store = session.active[2].store
        store.wall_clock = lambda: now[0]
        accounts = [store, *(PurchaseStore(store_path(base.root, peer['actor_id']), peer['actor_id'], store.policies,
                                           initial_wallets=INITIAL_WALLETS, wall_clock=store.wall_clock) for peer in roles[1:])]
        socials = [session.social, *(NativeSocial(SimpleNamespace(store=account, nonce=f'playoff-{i}'), peer,
                                                  session.social.emit) for i, (account, peer) in
                                    enumerate(zip(accounts[1:], roles[1:], strict=True), 1))]
        guilds = []
        for i, (social, account) in enumerate(zip(socials, accounts, strict=True)):
            social.join_alliance(social.actor, 5)
            draft = copy.deepcopy(account.state)
            account._deliver(draft, Offer('test.playoff', 2002063, 1, 'points', 0, 1), 1)
            draft.wallets['bound_silver'] = 250_000
            account._commit(draft)
            gid = social.create_family(social.actor, dict(name=f'风云{i}', word=chr(0x4e00+i), logo=i, npc=0),
                                       request_key='a' * 64)['family']['id']
            draft = copy.deepcopy(account.state)
            draft.social['owned_family'].update(level=6, health=8000)
            account._commit(draft)
            guilds.append(dict(id=gid, name=f'风云{i}', word='天', logo=i, tendency=1 if i < 4 else 2,
                               top_power=1000-i, total_power=1000-i, members=1))
        now[0] = finalized_week + DAY
        for social in socials[:-1]:
            social.enter_league_registration()
        old_signup = league.LEGACY_SEASONS['8'].starts + DAY
        self.assertIsNone(league.season_at(old_signup))
        draft = copy.deepcopy(accounts[-1].state)
        draft.social['family_league']['8'] = dict(tendency=2, applied_at=old_signup)
        accounts[-1]._commit(draft)
        cold = PurchaseStore(accounts[-1].path, roles[-1]['actor_id'], store.policies)
        self.assertEqual(cold.state.social['family_league']['8']['applied_at'], old_signup)
        final_draw = schedule.path_for(base.root, finalized_week)
        schedule.save(final_draw, season.id, finalized_week,
                      [dict(zone=1, stage=0, team=0, guilds=guilds[:4]), dict(zone=2, stage=0, team=0, guilds=guilds[4:])])
        final_bytes = final_draw.read_bytes()

        def send(client, mid, payload):
            return client.handle_request(mid, request(mid, client.role['actor_id'], payload))

        def decode(packets, mid, entry):
            wire = next(p[12:] for p in packets if int.from_bytes(p[4:8], 'big') == mid)
            cpu = CPU(wire)
            self.assertEqual(cpu.run(entry), (0, len(wire)))
            return cpu

        now[0] = finalized_week + league.NORMAL_ENTRY
        self.assertNotEqual(decode(send(session, league.ENTER_REQ, b'\1'), league.ENTER_RSP, 0x39e98f0).read(OUTPUT, 4), 0)
        week = season.playoff_starts
        now[0] = week
        opened = send(session, league.INFO_REQ, b'\0')
        info = decode(opened, league.INFO_RSP, 0x39eb8e0)
        self.assertEqual(info.read(OUTPUT, 4), 0, base.events[-4:])
        self.assertEqual(info.bytes(OUTPUT + 0x60cc4, 3), b'\1\1\0')
        sync = decode(opened, playoffs.SYNC, 0x39ed440)
        self.assertEqual(sync.read(OUTPUT + 4, 4), 2)
        self.assertEqual(sync.bytes(OUTPUT + 0x1cba, 10), struct.pack('<BiiB', 1, 1, week, 1))
        for team, members in enumerate(((0, 2), (1, 3))):
            group = OUTPUT + 8 + team * 0xe59
            self.assertEqual(sync.read(group, 4), 2)
            self.assertEqual([sync.read(group + 8 + seed * 0x3f, 8) for seed in range(2)],
                             [guilds[i]['id'] for i in members])

        now[0] = week + league.NORMAL_ENTRY
        instances = []
        for i, opponent in ((0, 2), (2, 0), (4, 5)):
            if i == 0:
                entrant, terrain = session, leader_terrain
            else:
                peer = roles[i]
                terrain = base.terrain = type(leader_terrain)()
                terrain.deactivate = lambda: None
                terrain.pos = (peer['map_x'], peer['map_y'], 1000, 0)
                entrant = base.fresh()
                base.login(entrant)
                base.select(entrant, peer)
                entrant.active[2].store.wall_clock = store.wall_clock
                send(entrant, 0xd47, struct.pack('>III', peer['map_id'], 0, 0))
            playoff = i != 4
            if not playoff:
                panel = send(entrant, league.INFO_REQ, b'\0')
                self.assertEqual(decode(panel, league.INFO_RSP, 0x39eb8e0).bytes(OUTPUT + 0x60cc4, 3), b'\1\0\1')
                self.assertEqual(decode(panel, playoffs.SYNC, 0x39ed440).read(OUTPUT + 0x1cba, 1), 0)
            rejected = decode(send(entrant, league.ENTER_REQ, bytes((not playoff,))), league.ENTER_RSP, 0x39e98f0)
            self.assertNotEqual(rejected.read(OUTPUT, 4), 0)
            ready = decode(send(entrant, league.ENTER_REQ, bytes((playoff,))), league.ENTER_RSP, 0x39e98f0)
            self.assertEqual((ready.read(OUTPUT, 4), ready.read(OUTPUT + 8, 8)), (0, guilds[opponent]['id']))
            context = entrant.instances.context
            instances.append(context['id'])
            side = context['league_match']['side']
            terrain.pos = (*league.START_POINTS[side - 1], 1000, 0)
            loaded = send(entrant, 0xd47, struct.pack('>III', league.MAP, 0, 0))
            self.assertEqual(decode(loaded, 0x138b, 0x3a2bdb0).read(OUTPUT + 4, 4), league.EVENT)
            cold = PurchaseStore(entrant.active[2].store.path, roles[i]['actor_id'], store.policies)
            self.assertEqual(cold.state.social['league_hits'][str(context['id'])].get('playoff', False), playoff)
        self.assertEqual(instances[0], instances[1])
        self.assertNotEqual(instances[0], instances[2])
        self.assertEqual(instances[0], league.round_id(week, (guilds[0]['id'], guilds[2]['id']), 1, playoff=True))
        self.assertEqual(final_draw.read_bytes(), final_bytes)

        now[0] = week + league.FIRST_START
        self.assertTrue(league.pvp_identity(session.world_mobs).playoff)
        draft = copy.deepcopy(store.state)
        towers = draft.social['league_towers'][str(instances[0])] = {BASES[1]: [60000, 0, 0]}
        defeated = [target for target in TARGETS.values() if target.side == 2 and target.kind == 'outer'][:2]
        towers.update((target.point, [target.hp, 0, now[0]]) for target in defeated)
        store._commit(draft)
        now[0] = week + league.FIRST_END
        sync = decode(send(session, league.INFO_REQ, b'\0'), playoffs.SYNC, 0x39ed440)
        self.assertEqual((sync.read(OUTPUT + 12 + 0x37, 4), sync.read(OUTPUT + 12 + 0x3b, 4)), (3, 60000))
        self.assertEqual(sync.read(OUTPUT + 8 + 0x3b5 + 4 + 12 + 4 + 16, 4), 3)
        self.assertTrue(schedule.results_path(base.root, week, 1, playoff=True).exists())
        self.assertTrue(schedule.results_path(base.root, week, 1).exists())
        listed = send(session, mail.LIST_REQ, bytes(20))
        record = store.state.social['league_rewards'][str(instances[0])]
        self.assertEqual((record['stage'], record['code'], record['sent']), (0, 3, now[0]))
        row, = rewards.incoming(store.state.social['league_rewards'], store.state.social['league_hits'], role['actor_id'], now[0])
        self.assertIn(struct.pack('>Q', row['id']), next(p for p in listed if p[4:8] == struct.pack('>I', mail.LIST_RSP)))
        self.assertEqual(row['bound_silver'], 4_200_000)

    def test_league_registration_and_tendency_use_the_real_family_session(self):
        from types import SimpleNamespace
        import family_league as league
        from native_family import FamilyService
        from native_role_store import save_roles
        from native_social import NativeSocial
        from role_appearance_store import store_path
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        session, actor = base.session, role['actor_id']
        store = session.active[2].store
        season = league.SEASONS['8']
        monday_noon = season.starts + 12 * 3600
        now = [monday_noon - 1]
        store.wall_clock = lambda: now[0]
        decoders = {league.APPLY_RSP: 0x38f24d0, league.QUERY_RSP: 0x39ea020,
                    league.INFO_RSP: 0x39eb8e0, league.TEND_RSP: 0x38f4dd0}

        def read(handler, rid, mid, option=b'\0'):
            packets = handler(mid, request(mid, rid, option))
            result = {}
            for packet in packets:
                opcode = struct.unpack_from('>I', packet, 4)[0]
                if opcode in decoders:
                    payload = packet[12:]
                    cpu = CPU(payload)
                    self.assertEqual(cpu.run(decoders[opcode]), (0, len(payload)))
                    result[opcode] = cpu
            return result

        def send(mid, option=b'\0'):
            return read(session.handle_request, actor, mid, option)

        session.social.join_alliance(actor, 5)
        proposed = copy.deepcopy(store.state)
        store._deliver(proposed, Offer('test.league.family', 2002063, 1, 'points', 0, 1), 1)
        proposed.wallets['bound_silver'] = 250_000
        store._commit(proposed)
        guild = session.social.create_family(actor, dict(name='联赛验收', word='战', logo=0, npc=0),
                                             request_key='a' * 64)['family']['id']
        proposed = copy.deepcopy(store.state)
        proposed.social['owned_family'].update(level=6, health=7999)
        store._commit(proposed)
        self.assertEqual(send(league.APPLY_REQ)[league.APPLY_RSP].read(OUTPUT, 4), 2**32 + family.LOCAL_REJECT)
        now[0] = monday_noon
        before = store.path.read_bytes()
        self.assertEqual(send(league.APPLY_REQ)[league.APPLY_RSP].read(OUTPUT, 4), 2**32 + family.LOCAL_REJECT)
        self.assertEqual(store.path.read_bytes(), before)
        proposed = copy.deepcopy(store.state)
        proposed.social['owned_family']['health'] = 8000
        store._commit(proposed)
        with patch.dict(session.social.role, level=104):
            self.assertEqual(send(league.APPLY_REQ)[league.APPLY_RSP].read(OUTPUT, 4), 2**32 + family.LOCAL_REJECT)
        self.assertFalse(send(league.TEND_REQ, b''))
        self.assertFalse(read(session.handle_request, actor + 99, league.TEND_REQ, b'\1'))
        self.assertEqual(send(league.TEND_REQ, b'\1')[league.TEND_RSP].read(OUTPUT + 4, 1), 1)
        self.assertEqual(send(league.TEND_REQ)[league.TEND_RSP].read(OUTPUT + 4, 1), 0)
        self.assertEqual(store.state.social['family_league'], {})
        self.assertEqual(send(league.TEND_REQ, b'\2')[league.TEND_RSP].read(OUTPUT + 4, 1), 2)
        before = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            refused = send(league.APPLY_REQ)
        self.assertEqual(refused[league.APPLY_RSP].read(OUTPUT, 4), 2**32 + family.LOCAL_REJECT)
        self.assertEqual(store.path.read_bytes(), before)
        self.assertEqual(send(league.QUERY_REQ)[league.QUERY_RSP].read(OUTPUT + 4, 1), 0)
        accepted = send(league.APPLY_REQ)
        self.assertEqual(accepted[league.APPLY_RSP].read(OUTPUT, 4), 0)
        self.assertEqual(accepted[league.QUERY_RSP].bytes(OUTPUT + 4, 4), b'\1\0\0\0')
        self.assertEqual(store.state.social['family_league'], {'8': dict(tendency=2, applied_at=now[0])})
        before = store.path.read_bytes()
        self.assertEqual(send(league.APPLY_REQ)[league.APPLY_RSP].read(OUTPUT, 4), 0)
        self.assertEqual(store.path.read_bytes(), before)

        member = dict(role, actor_id=actor + 1, name='联赛帮众')
        save_roles(base.root / 'offline_roles.json', [role, member])
        member_store = PurchaseStore(store_path(base.root, member['actor_id']), member['actor_id'],
                                     store.policies, wall_clock=store.wall_clock)
        other = NativeSocial(SimpleNamespace(store=member_store, nonce='league-member'), member, session.social.emit)
        pages = FamilyService(other.actor, other.emit, other)
        foreign = read(pages.handle_request, other.actor, league.QUERY_REQ)
        self.assertEqual(foreign[league.QUERY_RSP].read(OUTPUT + 4, 1), 0)
        other.join_alliance(other.actor, 5)
        other.join_family(other.actor, guild, '')
        session.social.join_list(actor, applicant_ids=[other.actor], agree=True, request_key='b' * 64)
        other.receive_reviews()
        readback = read(pages.handle_request, other.actor, league.INFO_REQ)
        self.assertEqual(readback[league.TEND_RSP].read(OUTPUT + 4, 1), 2)
        self.assertEqual(readback[league.INFO_RSP].read(OUTPUT, 4), 0)
        refusal = read(pages.handle_request, other.actor, league.TEND_REQ, b'\1')
        self.assertEqual(refusal[league.TEND_RSP].read(OUTPUT, 4), 2**32 + family.LOCAL_REJECT)

        now[0] = season.tend_ends
        self.assertEqual(send(league.TEND_REQ, b'\1')[league.TEND_RSP].read(OUTPUT, 4), 2**32 + family.LOCAL_REJECT)
        cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock)
        self.assertEqual(cold.state.social['family_league'], store.state.social['family_league'])
        reopened = NativeSocial(SimpleNamespace(store=cold, nonce='league-reopen'), role, session.social.emit)
        self.assertEqual(reopened.league_status(), (True, False, False, 2))
        now[0] = season.playoff_starts
        self.assertEqual(reopened.league_status(), (True, False, True, 2))
        now[0] = season.ends + 1
        self.assertEqual(reopened.league_status(), (False, False, False, 0))

    def test_xiaoye_prior_opening_is_shared_and_expires_on_schedule(self):
        from socket import socketpair

        from actor_activity_state import DAY
        from build_scene_probe import decode_scene
        from career_session import create_career_handlers
        import family_auction as auction
        import family_drunk_mail_protocol as mail
        import family_gift_depot as gifts
        import family_xiaoye as xiaoye
        import family_xiaoye_mail as xiaoye_mail
        from native_dungeon_damage import npc_from_content
        from native_raid_team import Registry
        from native_role_store import save_roles
        from role_appearance_store import store_path
        from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
        from test_world_mob_runtime import request as cast_request
        from weekly_calendar_state import week_start

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        registry = Registry()

        def fresh():
            session, *_ = create_career_handlers(fixtures.CANDIDATE, lambda *a, **kw: base.events.append((a, kw)),
                                                  terrain=base.terrain, team_registry=registry)
            connection, peer = socketpair()
            self.addCleanup(connection.close)
            self.addCleanup(peer.close)
            session.bind_connection(connection)
            return session

        base.fresh = fresh
        base.terrain.deactivate = lambda: None
        role, _, _ = base.enter_world()
        leader_terrain = base.terrain
        leader, actor = base.session, role['actor_id']
        store = leader.active[2].store
        wednesday = week_start(1800000000) + 2 * DAY
        preparation = wednesday + 20 * 3600 + 25 * 60
        clock = [preparation - 8 * DAY]
        store.wall_clock = lambda: clock[0]
        leader.social.join_alliance(actor, 5)
        proposed = copy.deepcopy(store.state)
        store._deliver(proposed, Offer('test.family', 2002063, 1, 'points', 0, 1), 1)
        proposed.wallets['bound_silver'] = 150000
        store._commit(proposed)
        guild = leader.social.create_family(actor, dict(name='枭野验收', word='枭', logo=1, npc=0),
                                             request_key='a' * 64)['family']['id']

        peer = dict(role, actor_id=actor + 1, name='枭野帮众')
        save_roles(base.root / 'offline_roles.json', [role, peer])
        peer_store = PurchaseStore(store_path(base.root, actor + 1), actor + 1, store.policies,
                                   initial_wallets=store.state.wallets, initial_powers=store.state.powers,
                                   wall_clock=store.wall_clock)
        joined = copy.deepcopy(peer_store.state)
        joined.social.update(alliance_id=5, family_id=guild, joined_at=clock[0])
        peer_store._commit(joined)
        base.terrain = type(base.terrain)()
        base.terrain.deactivate = lambda: None
        member = base.fresh()
        base.login(member)
        base.select(member, peer)
        member.active[2].store.wall_clock = store.wall_clock
        combat_clock = [100.0]
        registry.clock = lambda: combat_clock[0]
        for session in (leader, member):
            session.travel.clock = lambda: combat_clock[0]

        def send(session, mid, *params, seq=87):
            body = struct.pack('>' + 'i' * len(params), *params)
            return session.handle_request(mid, struct.pack('>IIIIQI', 28 + len(body), mid, 0, seq,
                                                           session.role['actor_id'], mid) + body)

        def load(session, map_id):
            return send(session, 0xd47, map_id, 0, 0)

        def scene(packets):
            decoded = decode_scene(next(p for p in packets if struct.unpack_from('>I', p, 4)[0] == 0x3fd))
            return decoded['map_id'], decoded['x'], decoded['y']

        def reply(packets, mid):
            packet = next(p for p in packets if struct.unpack_from('>I', p, 4)[0] == mid)
            cpu = CPU(packet[4:8] + packet[12:])
            self.assertEqual(cpu.run(0x3bbf3b0), (0, len(packet) - 8))
            return cpu

        def designer_callbacks(packets, event):
            callbacks = []
            for packet in packets:
                if packet[4:8] != struct.pack('>I', 0x138d) or struct.unpack_from('>i', packet, 16)[0] != event:
                    continue
                body = packet[12:]
                cpu = CPU(body)
                self.assertEqual(cpu.run(0x3a2c290), (0, len(body)))
                self.assertEqual(struct.unpack_from('>ii4x4Q', body), (1, event, 0, 0, 0, 0))
                callbacks.append(cpu.read(OUTPUT + 8, 4))
            return callbacks

        def designer_entry(session, packets, event, opened, callbacks):
            ops = [struct.unpack_from('>I', p, 4)[0] for p in packets]
            full = packets[ops.index(0x138b)][12:]
            cpu = CPU(full)
            self.assertEqual(cpu.run(0x3a2bdb0), (0, len(full)))
            self.assertEqual((cpu.read(OUTPUT + 4, 4), cpu.read(OUTPUT + 8, 4)), (event, opened))
            self.assertEqual(struct.unpack_from('>Qi', packets[ops.index(0x1391)], 12),
                             (session.role['actor_id'], event))
            self.assertLess(ops.index(0x138b), ops.index(0x1391))
            self.assertLess(ops.index(0x1391), ops.index(0x138d))
            self.assertEqual(designer_callbacks(packets, event), callbacks)

        def designer_departure(packets, event, callbacks):
            ops = [struct.unpack_from('>I', p, 4)[0] for p in packets]
            self.assertEqual(designer_callbacks(packets, event), callbacks)
            self.assertTrue(all(i < ops.index(0x1392) for i, mid in enumerate(ops) if mid == 0x138d))
            self.assertLess(ops.index(0x1392), ops.index(0x3fd))

        def weather_updates(packets):
            updates = []
            for packet in packets:
                if packet[4:8] != struct.pack('>I', 0x4813):
                    continue
                cpu = CPU(packet[12:])
                self.assertEqual(cpu.run(0x3b0d290), (0, len(packet) - 12))
                weather, transition, effect, count, forecast = (cpu.read(OUTPUT + 4 * i, 4) for i in range(5))
                self.assertEqual((effect, count, forecast), (0, 1, weather))
                updates.append((weather, transition))
            return updates

        def dkp_reply(session, mid, payload, decoder):
            packets = session.handle_request(mid, request(mid, session.role['actor_id'], payload))
            packet = next(p for p in packets if struct.unpack_from('>I', p, 4)[0] == mid + 1)
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(decoder), (0, len(packet) - 12))
            return cpu

        def dkp_current(session):
            rid = session.role['actor_id']
            cpu = dkp_reply(session, family.DKP_CURRENT_REQ, struct.pack('>Q', rid), 0x3942020)
            self.assertEqual((cpu.read(OUTPUT, 8), cpu.read(OUTPUT + 8, 8)), (rid, 0))
            return cpu.read(OUTPUT + 16, 8)

        def occupations(packets):
            return [p for p in packets if struct.unpack_from('>I', p, 4)[0] == xiaoye.OCCUPY_NTF]

        def query(session, battle):
            cpu = reply(send(session, xiaoye.QUERY_REQ, battle), xiaoye.QUERY_RSP)
            self.assertEqual(cpu.read(OUTPUT + 8, 4), battle)
            return (cpu.read(OUTPUT + 20, 1), cpu.read(OUTPUT + 21, 4), cpu.read(OUTPUT + 0x5541, 1))

        def population(session, map_id, battle=xiaoye.PRIOR):
            cpu = reply(send(session, xiaoye.MAP_REQ, battle, map_id), xiaoye.MAP_RSP)
            self.assertEqual((cpu.read(OUTPUT + 8, 4), cpu.read(OUTPUT + 12, 4)), (battle, map_id))
            return (cpu.read(OUTPUT + 4, 4), cpu.read(OUTPUT + 16, 8), cpu.read(OUTPUT + 0x38, 4))

        def open_prior(session):
            cpu = reply(send(session, xiaoye.JOIN_REQ, xiaoye.PRIOR), xiaoye.JOIN_RSP)
            self.assertEqual(cpu.read(OUTPUT + 8, 4), xiaoye.PRIOR)
            return cpu.read(OUTPUT + 4, 4)

        def enter(session, mode, param, *, seq=90, battle=xiaoye.PRIOR):
            packets = send(session, xiaoye.ENTER_REQ, battle, mode, param, seq=seq)
            cpu = reply(packets, xiaoye.ENTER_RSP)
            self.assertEqual(cpu.read(OUTPUT + 8, 4), battle)
            return cpu.read(OUTPUT + 4, 4), packets

        def gather(session, battle):
            cpu = reply(send(session, xiaoye.GATHER_REQ, battle), xiaoye.GATHER_RSP)
            self.assertEqual(cpu.read(OUTPUT + 8, 4), battle)
            return cpu.read(OUTPUT + 4, 4)

        def summons(session):
            return [p for p in session.poll_replies() if struct.unpack_from('>I', p, 4)[0] == xiaoye.FAMILY_BC]

        def focus_slots(cpu, offset):
            return tuple(cpu.read(OUTPUT + offset + 4 * slot, 4) for slot in range(3))

        def mark(session, battle, slots):
            cpu = reply(send(session, xiaoye.FOCUS_REQ, battle, *slots), xiaoye.FOCUS_RSP)
            self.assertEqual(cpu.read(OUTPUT + 8, 4), battle)
            return cpu.read(OUTPUT + 4, 4), focus_slots(cpu, 12)

        def focus_notices(session):
            session.family.next_review_poll = 0
            return [focus_slots(reply([packet], xiaoye.FAMILY_BC), 8) for packet in summons(session)
                    if struct.unpack_from('>i', packet, 12)[0] == 3]

        def query_focus(session, battle):
            return focus_slots(reply(send(session, xiaoye.QUERY_REQ, battle), xiaoye.QUERY_RSP), 0x5542)

        def gift_stock(session):
            packets = send(session, gifts.LIST_REQ, 0)
            body = next(p[12:] for p in packets if struct.unpack_from('>I', p, 4)[0] == gifts.LIST_RSP)
            cpu = CPU(body)
            self.assertEqual(cpu.run(0x39c58e0), (0, len(body)))
            size = cpu.read(OUTPUT, 4)
            return dict(struct.iter_unpack('<ii', cpu.bytes(OUTPUT + 4, 8 * size)))

        def ranked_auction(session, family_id, template):
            filters = struct.pack('>QQiiBIB', 1 << 29, 0, 1, 200, 7, 0x80000000, 0)
            page = struct.pack('>BQQQBBiiiBQ', 1, 0, family_id, 0, 0, 0, 0, 50, 1, 0, 0)
            body = bytes(1) + cs(auction.ITEM_NAMES[template].encode()) + filters + page
            result = session.handle_request(auction.QUERY_REQ, request(auction.QUERY_REQ, session.role['actor_id'], body))
            raw = next(packet[12:] for packet in result if packet[4:8] == struct.pack('>I', auction.QUERY_RSP))
            cpu = CPU(raw)
            self.assertEqual(cpu.run(0x3ca5fb0), (0, len(raw)))
            self.assertEqual(cpu.read(OUTPUT, 4), 0)
            return cpu.read(OUTPUT + 4, 4)

        def moon_fields(cpu):
            self.assertEqual(cpu.read(OUTPUT + 29, 4), 402001)
            return cpu.read(OUTPUT + 45, 1), cpu.read(OUTPUT + 46, 4)

        def mail_reply(session, opcode, reply, body):
            packets = session.handle_request(opcode, request(opcode, session.role['actor_id'], body))
            raw = next(p for p in packets if struct.unpack_from('>I', p, 4)[0] == reply)
            source = raw[4:8] + raw[12:]
            cpu = CPU(source)
            cpu.reg.update(rdx=STREAM)
            self.assertEqual(cpu.run(0x3be7a00), (0, len(source)))
            return cpu, packets

        def remind(session):
            cpu = reply(send(session, xiaoye.REMIND_REQ, xiaoye.PRIOR), xiaoye.REMIND_RSP)
            self.assertEqual(cpu.read(OUTPUT + 4, 4), xiaoye.PRIOR)
            return cpu.read(OUTPUT + 8, 4)

        def reminders(session):
            return [p for p in session.poll_replies() if struct.unpack_from('>I', p, 4)[0] == xiaoye.REMIND_NTF]

        def invitation(session, battle, *, source=actor):
            packets = summons(session)
            self.assertEqual(len(packets), 1)
            cpu = reply(packets, xiaoye.FAMILY_BC)
            self.assertEqual((cpu.read(OUTPUT + 4, 4), cpu.read(OUTPUT + 8, 4)), (1, battle))
            self.assertEqual(cpu.read(OUTPUT + 12, 8), source)
            return cpu.read(OUTPUT + 20, 4)

        load(member, peer['map_id'])
        origins = {session: session.travel.current_location() for session in (leader, member)}
        prior_markers = tuple(xiaoye.routes()[0][402001]['areas'][:3])
        empty_marks = (0, 0, 0)
        self.assertEqual(mark(leader, xiaoye.PRIOR, prior_markers), (0, prior_markers))
        self.assertEqual(focus_notices(leader), [])
        self.assertEqual(focus_notices(member), [prior_markers])
        self.assertEqual(focus_notices(member), [])
        self.assertEqual(query_focus(member, xiaoye.PRIOR), prior_markers)
        self.assertEqual(query_focus(member, xiaoye.FINAL), prior_markers)
        before = store.path.read_bytes()
        self.assertEqual(mark(leader, xiaoye.PRIOR, prior_markers), (0, prior_markers))
        self.assertNotEqual(mark(member, xiaoye.PRIOR, empty_marks)[0], 0)
        self.assertEqual(focus_notices(member), [prior_markers])
        other_alliance = next(row['areas'][0] for row in xiaoye.routes()[0].values() if row['alliance'] == 6)
        for battle, invalid in ((xiaoye.PRIOR, (other_alliance, 0, 0)),
                                (xiaoye.PRIOR, (prior_markers[0], prior_markers[0], 0)),
                                (xiaoye.FINAL, prior_markers)):
            self.assertNotEqual(mark(leader, battle, invalid)[0], 0)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertNotEqual(mark(leader, xiaoye.PRIOR, empty_marks)[0], 0)
        self.assertEqual(store.path.read_bytes(), before)
        self.assertEqual(focus_notices(member), [])
        self.assertEqual(focus_notices(leader), [prior_markers])
        remaining = (*prior_markers[1:], 0)
        self.assertEqual(mark(leader, xiaoye.PRIOR, remaining), (0, remaining))
        self.assertEqual(focus_notices(member), [remaining])
        reopened = PurchaseStore(store.path, actor, store.policies)
        self.assertEqual(reopened.state.social['xiaoye_focus'], list(remaining[:2]))
        self.assertEqual(mark(leader, xiaoye.FINAL, empty_marks), (0, empty_marks))
        self.assertEqual(focus_notices(member), [empty_marks])
        self.assertEqual(query_focus(member, xiaoye.PRIOR), empty_marks)
        clock[0] = preparation - 1
        self.assertNotEqual(open_prior(leader), 0)
        self.assertNotEqual(remind(member), 0)
        self.assertNotEqual(enter(member, 1, 402001)[0], 0)
        self.assertEqual(query(member, xiaoye.PRIOR), (0, 0, 0))
        clock[0] = preparation
        self.assertEqual(query(leader, xiaoye.PRIOR), (1, 3, 0))
        self.assertNotEqual(open_prior(member), 0)
        self.assertNotEqual(remind(leader), 0)
        self.assertEqual(send(member, xiaoye.REMIND_REQ, xiaoye.FINAL), [])
        leader.team.clear_effects()
        self.assertNotEqual(remind(member), 0)
        leader.team.refresh_effects()
        self.assertEqual(remind(member), 0)
        self.assertEqual(remind(member), 0)
        notices = reminders(leader)
        self.assertEqual(len(notices), 1)
        notice = reply(notices, xiaoye.REMIND_NTF)
        self.assertEqual(notice.read(OUTPUT + 4, 4), xiaoye.PRIOR)
        self.assertEqual(reminders(member), [])
        self.assertEqual(query(member, xiaoye.PRIOR), (1, 3, 0))
        before = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertNotEqual(open_prior(leader), 0)
        self.assertEqual(store.path.read_bytes(), before)
        self.assertEqual(query(member, xiaoye.PRIOR), (1, 3, 0))
        self.assertEqual(open_prior(leader), 0)
        self.assertEqual(query(member, xiaoye.PRIOR), (1, 3, 1))
        self.assertNotEqual(remind(member), 0)
        self.assertEqual(reminders(leader), [])
        info = reply(send(member, xiaoye.QUERY_REQ, xiaoye.PRIOR), xiaoye.QUERY_RSP)
        self.assertEqual(info.read(OUTPUT + 25, 4), 5)
        self.assertEqual([info.read(OUTPUT + 29 + slot * 0x717, 4) for slot in range(5)],
                         [402001, 403001, 405001, 406001, 411001])
        self.assertEqual(info.read(OUTPUT + 55, 4), 4)
        self.assertEqual(info.read(OUTPUT + 59, 4), 80100112)
        cold = PurchaseStore(store.path, actor, store.policies)
        self.assertEqual(cold.state.social['xiaoye_prior_open'], preparation)
        before = store.path.read_bytes()
        self.assertEqual(open_prior(leader), 0)
        self.assertEqual(store.path.read_bytes(), before)
        self.assertEqual(send(leader, xiaoye.JOIN_REQ, xiaoye.FINAL), [])
        self.assertEqual(leader.handle_request(xiaoye.JOIN_REQ, request(xiaoye.JOIN_REQ, actor + 1, bytes(4))), [])

        self.assertNotEqual(enter(member, 0, 7)[0], 0)
        self.assertNotEqual(enter(member, 1, 801001)[0], 0)
        self.assertIsNone(member.instances.context)
        self.assertNotEqual(gather(leader, xiaoye.PRIOR), 0)
        result, entry = enter(leader, 1, 402001)
        self.assertEqual(result, 0)
        self.assertEqual(scene(entry), (402001, *xiaoye.routes()[1][27][1:]))
        instance = leader.instances.context['id']
        self.assertEqual(info.read(OUTPUT + 33, 8), instance)
        self.assertEqual(leader.instances.context['phase'], 'loading')
        self.assertEqual(designer_callbacks(entry, 92002), [])
        self.assertNotEqual(gather(leader, xiaoye.PRIOR), 0)
        self.assertEqual(summons(member), [])
        self.assertEqual(send(leader, xiaoye.ENTER_REQ, xiaoye.PRIOR, 1, 402001, seq=90), [])
        self.assertEqual(load(leader, 411001), [])
        loaded = load(leader, 402001)
        designer_entry(leader, loaded, 92002, preparation, [687678, 687681, 658081])
        self.assertEqual(weather_updates(loaded), [])
        self.assertEqual(designer_callbacks(load(leader, 402001), 92002), [])
        self.assertEqual(leader.instances.context['phase'], 'active')

        _, gather_x, gather_y = xiaoye.routes()[1][28]
        leader_terrain.pos = (gather_x, gather_y, 1000, 0)
        self.assertEqual(gather(leader, xiaoye.PRIOR), 0)
        self.assertEqual(invitation(member, xiaoye.PRIOR), 28)
        self.assertIsNone(member.instances.context)
        self.assertEqual(summons(leader), [])
        self.assertNotEqual(gather(leader, xiaoye.PRIOR), 0)
        combat_clock[0] += 14
        self.assertNotEqual(gather(leader, xiaoye.PRIOR), 0)
        self.assertEqual(summons(member), [])
        combat_clock[0] += 1
        self.assertEqual(gather(leader, xiaoye.PRIOR), 0)
        transfer = invitation(member, xiaoye.PRIOR)
        self.assertEqual(transfer, 28)
        result, entry = enter(member, 0, transfer)
        self.assertEqual(result, 0)
        self.assertEqual(scene(entry), (402001, *xiaoye.routes()[1][28][1:]))
        self.assertEqual(population(leader, 402001), (0, guild, 1))
        load(member, 402001)
        self.assertEqual(member.instances.context['id'], instance)
        self.assertNotEqual(gather(member, xiaoye.PRIOR), 0)
        combat_clock[0] += 15
        self.assertNotEqual(gather(leader, xiaoye.PRIOR), 0)
        self.assertEqual(summons(member), [])
        self.assertEqual(leader.handle_request(xiaoye.GATHER_REQ, request(xiaoye.GATHER_REQ, actor + 1, bytes(4))), [])
        left = send(leader, xiaoye.LEAVE_REQ, xiaoye.PRIOR)
        self.assertEqual(reply(left, xiaoye.LEAVE_RSP).read(OUTPUT + 8, 4), 0)
        leader_terrain.pos = tuple(origins[leader][key] for key in ('x', 'y', 'z', 'layer'))
        load(leader, role['map_id'])
        self.assertIsNone(leader.instances.context)
        self.assertNotEqual(gather(member, xiaoye.PRIOR), 0)
        appoint = request(family.SET_CHANCELLORS_REQ, actor, struct.pack('>iQ', 1, peer['actor_id']))
        self.assertIn(family.build_set_chancellors_result(), leader.handle_request(family.SET_CHANCELLORS_REQ, appoint))
        self.assertNotEqual(gather(member, xiaoye.PRIOR), 0)
        self.assertEqual(summons(leader), [])
        revoke = request(family.SET_CHANCELLORS_REQ, actor, bytes(4))
        self.assertIn(family.build_set_chancellors_result(), leader.handle_request(family.SET_CHANCELLORS_REQ, revoke))

        def set_duty(duty, seq):
            mid = family.SET_DUTY_REQ
            inner = struct.pack('>IIIIQIBiQ', 41, mid, 0, seq, actor, mid, duty, 1, peer['actor_id'])
            self.assertIn(family.build_set_duty_result(), leader.handle_request(mid, inner))

        for seq, duty in ((104, 12), (106, 2)):
            set_duty(duty, seq)
            self.assertEqual(gather(member, xiaoye.PRIOR), 0)
            invitation(leader, xiaoye.PRIOR, source=peer['actor_id'])
            set_duty(family.DUTY_MEMBER, seq+1)
            combat_clock[0] += 15
            self.assertNotEqual(gather(member, xiaoye.PRIOR), 0)
            self.assertEqual(summons(leader), [])
        self.assertEqual(enter(leader, 1, 402001, seq=103)[0], 0)
        load(leader, 402001)
        self.assertEqual(population(member, 402001), (0, guild, 2))
        self.assertEqual(population(member, 411001), (0, 0, 0))
        unavailable = next(mid for mid, row in xiaoye.routes()[0].items() if row['alliance'] == 6)
        self.assertEqual(population(member, unavailable), (0xffffffff, 0, 0))
        self.assertEqual(population(member, 402002, xiaoye.FINAL), (0, 0, 0))
        self.assertEqual(send(leader, xiaoye.MAP_REQ, xiaoye.PRIOR), [])

        point = next(p for p in xiaoye.scene(402001)['points'] if p['template_id'] == 24905012)
        key, area = str(point['point_id']), point['area_id']
        self.assertEqual((key, area, point['z']), ('9', '80100112', 1095))
        health, dingli = xiaoye.damage_limits()[area]
        for session, terrain in ((leader, leader_terrain), (member, base.terrain)):
            session.world_mobs.clock = session.active[0].clock = lambda: combat_clock[0]
            session.active[0].entry_skills.clock = lambda: combat_clock[0]
            terrain.pos = (point['x'] - 100, point['y'], 1000, point['layer'])

        def mobs(session, terrain):
            world = session.world_mobs
            world.poll_replies()
            if world.pending:
                terrain.complete()
                world.poll_replies()
            return {world.state['mobs'][rid]['point_id'] for rid in world.visible if world.state['mobs'][rid]['alive']}

        combat_packets = []

        def hit(session, seq):
            world = session.world_mobs
            target = world.entries[key]['actor']
            session.handle_request(0x172, cast_request(17100001, seq, target, actor=session.role['actor_id']))
            combat_clock[0] += 2
            combat_packets[:] = session.poll_replies() + session.poll_replies()
            self.assertEqual(occupations(combat_packets), [])
            return world.entries[key]['hp'][0]

        def boss_attacks(packets, npc):
            return [struct.unpack_from('>I', p, 12)[0] for p in packets
                    if p[4:8] == struct.pack('>I', 0x15f) and struct.unpack_from('>Q', p, 16)[0] == npc]

        self.assertEqual(mobs(leader, leader_terrain), set())
        self.assertEqual(mobs(member, base.terrain), set())
        clock[0] += 5 * 60
        self.assertEqual(query(member, xiaoye.PRIOR), (1, 4, 1))
        self.assertIn(key, mobs(leader, leader_terrain))
        self.assertIn(key, mobs(member, base.terrain))
        target = leader.world_mobs.entries[key]['actor']
        self.assertEqual(member.world_mobs.entries[key]['actor'], target)
        visitor_world = member.world_mobs
        visitor_store = member.active[2].store
        boss_stats = npc_from_content(visitor_world.state['mobs'][target], target).stats
        self.assertEqual((boss_stats.external_defense, boss_stats.internal_defense), (70000, 70000))
        self.assertEqual(boss_attacks(visitor_world.poll_replies(), target), [])
        visitor_world.xiaoye_attack_rng = lambda: .05
        before = visitor_store.state.powers[0][0]
        hp = hit(member, 1110)
        self.assertEqual(boss_attacks(combat_packets, target), [62105])
        self.assertLess(visitor_store.state.powers[0][0], before)
        self.assertEqual(visitor_world.xiaoye_attack_ready[target], combat_clock[0] + 1.5)
        self.assertEqual(boss_attacks(visitor_world.poll_replies(), target), [])
        from native_dungeon_packets import _cast_layout
        npc = visitor_world.state['mobs'][target]
        old_hp = visitor_store.state.powers[0]
        flow = visitor_world.xiaoye_attack_flow
        sample = dict(physical_position=base.terrain.pos[:3], position=base.terrain.pos)
        # Exercise the original 62105 through the live prior-round actor and ledger.
        with (patch.dict(npc, shangshan_bound_until=combat_clock[0]+1.5),
              patch.object(visitor_world, 'xiaoye_attack_ready', {target:combat_clock[0]}),
              patch.object(visitor_world, 'xiaoye_attack_flow', flow)):
            controlled = visitor_world._xiaoye_counterattack(sample,combat_clock[0])
            visual, = [p for p in controlled if boss_attacks([p],target)==[62105]]
            self.assertEqual((_cast_layout(visual)[0],_cast_layout(visual)[3]),([],[36]))
            self.assertEqual(visitor_world.xiaoye_attack_ready[target],combat_clock[0]+1.5)
            self.assertEqual(visitor_world.xiaoye_attack_flow,flow+1)
            self.assertEqual(visitor_store.state.powers[0],old_hp)
        self.assertLess(hp, health, base.events[-9:])
        self.assertGreater(hp * 100, health * 70)
        self.assertEqual(moon_fields(reply(send(member, xiaoye.QUERY_REQ, xiaoye.PRIOR), xiaoye.QUERY_RSP)), (0, 0))
        mobs(leader, leader_terrain)
        self.assertEqual(leader.world_mobs.entries[key]['hp'], (hp, health))
        board = reply(send(member, xiaoye.DAMAGE_REQ, xiaoye.PRIOR), xiaoye.DAMAGE_RSP)
        self.assertEqual((board.read(OUTPUT + 8, 4), board.read(OUTPUT + 12, 4)), (int(area), 1))
        self.assertEqual((board.read(OUTPUT + 16, 8), board.read(OUTPUT + 0x38, 8)), (guild, health - hp))
        self.assertEqual(board.read(OUTPUT + 0x40, 8), peer['actor_id'])
        self.assertEqual(board.read(OUTPUT + 0x290, 8), guild)
        self.assertEqual(board.read(OUTPUT + 0x318, 8), 0)
        self.assertEqual((board.read(OUTPUT + 0x3a4, 4), board.read(OUTPUT + 0x3a8, 4)), (hp, health))
        current = reply(send(leader, xiaoye.QUERY_REQ, xiaoye.PRIOR), xiaoye.QUERY_RSP)
        self.assertEqual((current.read(OUTPUT + 63, 1), current.read(OUTPUT + 64, 8)), (1, 0))

        weakened = copy.deepcopy(visitor_store.state)
        weakened.powers[0] = (1, weakened.powers[0][1])
        visitor_store._commit(weakened)
        member.active[2]._restore()
        combat_clock[0] = visitor_world.xiaoye_attack_ready[target]
        base.terrain.pos = (point['x'] - 321, point['y'], 1000, point['layer'])
        self.assertEqual(boss_attacks(visitor_world.poll_replies(), target), [])
        self.assertEqual(visitor_store.state.powers[0][0], 1)
        base.terrain.pos = (point['x'] - 320, point['y'], 1000, point['layer'])
        saved = visitor_store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('xiaoye NPC hit disk full')):
            self.assertEqual(boss_attacks(visitor_world.poll_replies(), target), [])
        self.assertEqual(visitor_store.path.read_bytes(), saved)
        self.assertEqual(visitor_world.xiaoye_attack_flow, 1)
        attacks = visitor_world.poll_replies()
        self.assertEqual(boss_attacks(attacks, target), [62105])
        self.assertIn(0x533, {struct.unpack_from('>I', p, 4)[0] for p in attacks})
        revive_at = clock[0] + 5
        closed = PurchaseStore(visitor_store.path, peer['actor_id'], visitor_store.policies).state
        self.assertEqual((closed.powers[0][0], closed.social['xiaoye_revive_at']), (0, revive_at))
        self.assertNotIn(0x53d, {struct.unpack_from('>I', p, 4)[0] for p in member.poll_replies()})
        clock[0] = revive_at
        self.assertIn(0x53d, {struct.unpack_from('>I', p, 4)[0] for p in member.poll_replies()})
        self.assertEqual(visitor_store.state.powers[0][0], weakened.powers[0][1])
        base.terrain.pos = (point['x'] - 100, point['y'], 1000, point['layer'])

        fight = list(leader.profile['fight'])
        for index in (2, 3, 7, 8):
            fight[index] = 100 * health
        leader.profile['fight'] = fight
        before = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(hit(leader, 1111), hp)
        self.assertEqual(store.path.read_bytes(), before)
        self.assertEqual(member.world_mobs.entries[key]['hp'], (hp, health))
        self.assertEqual(dkp_current(member), 0)
        self.assertEqual(moon_fields(reply(send(member, xiaoye.QUERY_REQ, xiaoye.PRIOR), xiaoye.QUERY_RSP)), (0, 0))
        unchanged = reply(send(member, xiaoye.DAMAGE_REQ, xiaoye.PRIOR), xiaoye.DAMAGE_RSP)
        self.assertEqual((unchanged.read(OUTPUT + 0x310, 8), unchanged.read(OUTPUT + 0x318, 8)), (health - hp, 0))
        combat_clock[0] += .26
        list(leader.poll_replies())
        self.assertEqual(leader.world_mobs.entries[key]['hp'][0], 0, base.events[-9:])
        moon_at = clock[0]
        self.assertEqual(moon_fields(reply(send(member, xiaoye.QUERY_REQ, xiaoye.PRIOR), xiaoye.QUERY_RSP)), (1, moon_at))
        cold = PurchaseStore(store.path, actor, store.policies)
        self.assertEqual(cold.state.social['xiaoye_moon'], {str(week_start(moon_at)): {'402001': [int(area), moon_at]}})
        self.assertEqual(cold.state.social['xiaoye_dkp'][str(week_start(moon_at))], {
            area: [moon_at, {f'{guild:016x}': sorted((actor, peer['actor_id']))}]})
        self.assertEqual((dkp_current(leader), dkp_current(member)), (4, 4))
        observer = member.world_mobs.poll_replies()
        dead = next(p for p in observer if struct.unpack_from('>I', p, 4)[0] == 0x533)
        self.assertEqual(struct.unpack_from('>Q', dead, 16), (target,))
        combat_clock[0] += 1
        for session in (leader, member):
            updates = session.poll_replies()
            moon_updates = [p for p in updates if p[4:8] == struct.pack('>I', xiaoye.QUERY_RSP)]
            self.assertEqual(moon_fields(reply(moon_updates, xiaoye.QUERY_RSP)), (1, moon_at))
            self.assertEqual(designer_callbacks(updates, 92002), [660294])
            self.assertEqual(weather_updates(updates), [(34, 20)])
            notices = occupations(updates)
            self.assertEqual(len(notices), 1, session.role['actor_id'])
            notice = reply(notices, xiaoye.OCCUPY_NTF)
            self.assertEqual((notice.read(OUTPUT + 4, 4), notice.read(OUTPUT + 8, 1)), (int(area), 2))
            self.assertEqual((notice.read(OUTPUT + 9, 8), notice.read(OUTPUT + 53, 8)), (guild, actor))
            self.assertEqual((notice.read(OUTPUT + 61, 4), notice.read(OUTPUT + 65, 8)), (2, actor))
        combat_clock[0] += 1
        for session in (leader, member):
            updates = session.poll_replies()
            self.assertEqual(occupations(updates), [])
            self.assertEqual(designer_callbacks(updates, 92002), [])
            self.assertEqual(weather_updates(updates), [])
            self.assertFalse(any(p[4:8] == struct.pack('>I', xiaoye.QUERY_RSP) for p in updates))
        week_key, guild_key = str(week_start(clock[0])), f'{guild:016x}'
        saved = [PurchaseStore(session.active[2].store.path, session.role['actor_id'], store.policies)
                 .state.social['xiaoye_damage'][week_key][guild_key][area] for session in (leader, member)]
        self.assertEqual([row[0] for row in saved], [hp, health - hp])
        self.assertLessEqual(sum(row[1] for row in saved), dingli)
        board = reply(send(member, xiaoye.DAMAGE_REQ, xiaoye.PRIOR), xiaoye.DAMAGE_RSP)
        self.assertEqual(board.read(OUTPUT + 0x310, 8), health)
        self.assertEqual((board.read(OUTPUT + 0x40, 8), board.read(OUTPUT + 0x318, 8)), (actor, guild))
        self.assertEqual(board.read(OUTPUT + 0x3a4, 4), 0)
        occupied = reply(send(member, xiaoye.QUERY_REQ, xiaoye.PRIOR), xiaoye.QUERY_RSP)
        self.assertEqual((occupied.read(OUTPUT + 63, 1), occupied.read(OUTPUT + 64, 8)), (2, guild))
        self.assertEqual(occupied.read(OUTPUT + 108, 8), actor)
        self.assertEqual((occupied.read(OUTPUT + 116, 4), occupied.read(OUTPUT + 120, 8)), (2, actor))
        full = reply(send(member, xiaoye.FULL_AREA_REQ, xiaoye.PRIOR), xiaoye.FULL_AREA_RSP)
        area_ids = sorted(a for route in xiaoye.routes()[0].values() if route['alliance'] == 5 for a in route['areas'])
        self.assertEqual(full.read(OUTPUT + 4, 4), len(area_ids))
        address = OUTPUT + 8 + 0x181 * area_ids.index(int(area))
        self.assertEqual((full.read(address, 4), full.read(address + 4, 1), full.read(address + 5, 8)), (int(area), 2, guild))
        base.terrain.pos = (0, 0, 1000, 0)
        outside = reply(send(member, xiaoye.DAMAGE_REQ, xiaoye.PRIOR), xiaoye.DAMAGE_RSP)
        self.assertEqual((outside.read(OUTPUT + 8, 4), outside.read(OUTPUT + 12, 4)), (0, 0))
        base.terrain.pos = (point['x'] - 100, point['y'], 1000, point['layer'])

        sent = send(member, xiaoye.LEAVE_REQ, xiaoye.PRIOR)
        designer_departure(sent, 92002, [660384, 658100])
        self.assertEqual(weather_updates(sent), [(1, 0)])
        cpu = reply(sent, xiaoye.LEAVE_RSP)
        self.assertEqual((cpu.read(OUTPUT + 4, 4), cpu.read(OUTPUT + 8, 4)), (xiaoye.PRIOR, 0))
        self.assertEqual(scene(sent), tuple(origins[member][key] for key in ('map_id', 'x', 'y')))
        base.terrain.pos = tuple(origins[member][key] for key in ('x', 'y', 'z', 'layer'))
        load(member, peer['map_id'])
        self.assertIsNone(member.instances.context)
        self.assertEqual(send(member, xiaoye.LEAVE_REQ, xiaoye.PRIOR), [])
        self.assertEqual(enter(member, 0, 28, seq=91)[0], 0)
        self.assertEqual(weather_updates(load(member, 402001)), [(34, 0)])
        base.terrain.pos = (point['x'] - 100, point['y'], 1000, point['layer'])
        self.assertNotIn(key, mobs(member, base.terrain))
        self.assertFalse(member.world_mobs.entries[key]['alive'])

        # 另一名首领带着已有伤害存活到结算。
        surviving_area = str(next(a for a in xiaoye.routes()[0][402001]['areas'] if a != int(area)))
        partial = copy.deepcopy(store.state)
        partial.social['xiaoye_damage'][week_key][guild_key][surviving_area] = [100, 0]
        store._commit(partial)
        surviving_point = next(row for row in xiaoye.scene(402001)['points'] if row['area_id'] == surviving_area)
        leader_terrain.pos = (surviving_point['x'] - 500, surviving_point['y'], 1000, surviving_point['layer'])
        survivor = str(surviving_point['point_id'])
        self.assertIn(survivor, mobs(leader, leader_terrain))
        live_npc = leader.world_mobs.entries[survivor]['actor']
        self.assertEqual(leader.world_mobs.xiaoye_attack_flow, 0)
        leader_terrain.pos = (surviving_point['x'] - 100, surviving_point['y'], 1000, surviving_point['layer'])
        clock[0] = wednesday + 20 * 3600 + 50 * 60
        before_hp = store.state.powers[0]
        self.assertEqual(boss_attacks(leader.world_mobs.poll_replies(), live_npc), [])
        self.assertTrue(leader.world_mobs.entries[survivor]['alive'])
        self.assertEqual(store.state.powers[0], before_hp)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('xiaoye transfer disk full')):
            unsuccessful, failed = enter(leader, 1, 411001, seq=91)
        self.assertNotEqual(unsuccessful, 0)
        self.assertEqual(designer_callbacks(failed, 92002), [])
        self.assertEqual(weather_updates(failed), [])
        self.assertEqual(leader.instances.designer_logic, 92002)
        result, switching = enter(leader, 1, 411001, seq=91)
        self.assertEqual(result, 0)
        designer_departure(switching, 92002, [660384, 658100])
        self.assertEqual(weather_updates(switching), [(1, 0)])
        self.assertEqual(scene(switching), (411001, *xiaoye.routes()[1][33][1:]))
        self.assertEqual(population(member, 402001), (0, guild, 1))
        self.assertEqual(population(member, 411001), (0, 0, 0))
        self.assertEqual(store.state.travel['pending']['previous_instance']['id'], instance)
        cold = PurchaseStore(store.path, actor, store.policies)
        self.assertEqual(cold.state.travel['instance']['map_id'], 411001)
        clock[0] = wednesday + 20 * 3600 + 50 * 60
        self.assertEqual(mobs(member, base.terrain), set())
        self.assertFalse(member.world_mobs.xiaoye_combat)
        self.assertEqual(member.instances.context['phase'], 'active')
        combat_clock[0] += 2
        self.assertEqual(occupations(leader.poll_replies()), [])
        notices = occupations(member.poll_replies())
        self.assertEqual(len(notices), 1)
        notice = reply(notices, xiaoye.OCCUPY_NTF)
        self.assertEqual((notice.read(OUTPUT + 4, 4), notice.read(OUTPUT + 9, 8)), (int(surviving_area), guild))
        self.assertEqual(gift_stock(member), {})
        self.assertEqual(ranked_auction(member, guild, 180962), 0)
        self.assertEqual(mail_reply(member, mail.LIST_REQ, mail.LIST_RSP, bytes(20))[0].read(OUTPUT + 12, 4), 0)
        clock[0] = wednesday + 20 * 3600 + 51 * 60
        member_store = member.active[2].store
        owner_before, member_before = store.path.read_bytes(), member_store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(gift_stock(member), {})
        self.assertEqual(store.path.read_bytes(), owner_before)
        self.assertEqual(member_store.path.read_bytes(), member_before)
        award = {2002046: 21, 2500062: 42}
        self.assertEqual(gift_stock(member), award)
        saved = member_store.path.read_bytes()
        self.assertEqual(gift_stock(leader), award)
        self.assertEqual(gift_stock(member), award)
        self.assertEqual(member_store.path.read_bytes(), saved)
        self.assertEqual(ranked_auction(member, guild, 180962), 9)
        sales = member_store.state.social['xiaoye_sales'][f'p.{guild_key}.{week_key}']
        self.assertEqual([(area, reward) for area, reward, _ in sales if reward == 1901208],
                         [(a, 1901208) for a in sorted((int(area), int(surviving_area)))])
        cold = PurchaseStore(member_store.path, peer['actor_id'], store.policies)
        self.assertEqual(cold.state.social['xiaoye_gifts'], {
            f'{guild_key}.{week_key}': {str(tid): count for tid, count in award.items()}})
        self.assertEqual(cold.state.social['xiaoye_sales'][f'p.{guild_key}.{week_key}'], sales)
        saved = member_store.path.read_bytes()
        self.assertEqual(ranked_auction(leader, guild, 180962), 9)
        self.assertEqual(member_store.path.read_bytes(), saved)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('xiaoye mail disk full')):
            mail_reply(member, mail.LIST_REQ, mail.LIST_RSP, bytes(20))
        self.assertEqual(member_store.path.read_bytes(), saved)
        listed, listing_packets = mail_reply(member, mail.LIST_REQ, mail.LIST_RSP, bytes(20))
        self.assertEqual(listed.read(OUTPUT + 12, 4), 1,
                         (member_store.state.social['xiaoye_rewards'], member.social.xiaoye_mail_checked,
                          [packet[12:].decode('utf-8', errors='replace') for packet in listing_packets]))
        message = listed.read(OUTPUT + 16, 8)
        prior, = xiaoye_mail.incoming(member_store.state.social['xiaoye_rewards'], peer['actor_id'], clock[0])
        self.assertEqual(prior['id'], message)
        self.assertEqual(prior['bound_silver'], 7_500_000)
        self.assertEqual(member_store.state.social['xiaoye_rewards'][f'p.{week_key}']['packages'][1], 1901101)
        read, _ = mail_reply(member, mail.READ_REQ, mail.READ_RSP, struct.pack('>iQQ', 0, 0, message))
        self.assertEqual(read.read(OUTPUT + 8, 8), message)
        self.assertEqual(read.read(OUTPUT + 0x503, 1), len(prior['attachments']))
        self.assertEqual(read.read(OUTPUT + 0x5ae, 4), 150021)
        incoming = lambda tid: sum(item.count for item in member_store.state.items if item.template_id == tid and item.flags == 1)
        baseline = {tid: incoming(tid) for tid, _ in prior['attachments']}
        silver = member_store.state.wallets.get('bound_silver', 0)
        claim_body = struct.pack('>iQQi', 2, 0, message, 2)
        saved = member_store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('xiaoye claim disk full')):
            denied, _ = mail_reply(member, mail.CLAIM_REQ, mail.CLAIM_RSP, claim_body)
            self.assertNotEqual(denied.read(OUTPUT + 12, 4), 0)
        self.assertEqual(member_store.path.read_bytes(), saved)
        claimed, refresh = mail_reply(member, mail.CLAIM_REQ, mail.CLAIM_RSP, claim_body)
        self.assertEqual(claimed.read(OUTPUT + 12, 4), 0)
        money = next(packet for packet in refresh if packet[4:8] == struct.pack('>I', 0x6cd))
        self.assertEqual(struct.unpack_from('>Q', money, 28)[0], silver + 7_500_000)
        self.assertEqual({tid: incoming(tid) - before for tid, before in baseline.items()}, dict(prior['attachments']))
        saved = member_store.path.read_bytes()
        mail_reply(member, mail.CLAIM_REQ, mail.CLAIM_RSP, claim_body)
        self.assertEqual(member_store.path.read_bytes(), saved)
        gift_rows = {2002046: 8, 2500062: 20}
        gift_body = struct.pack('>I', len(gift_rows)) + b''.join(
            struct.pack('>QIi', peer['actor_id'], tid, count) + cs(b'')
            for tid, count in gift_rows.items())
        packets = leader.handle_request(gifts.DISTRIBUTE_REQ, request(gifts.DISTRIBUTE_REQ, actor, gift_body))
        self.assertIn(gifts.DISTRIBUTE_RSP, {struct.unpack_from('>I', packet, 4)[0] for packet in packets})
        self.assertEqual(gift_stock(member), {tid: count - gift_rows[tid] for tid, count in award.items()})
        self.assertEqual(dict(pair for mail in member.social.gift_inbox(clock[0]) for pair in mail['attachments']),
                         gift_rows)
        before = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(load(leader, 411001), [])
        self.assertEqual(store.path.read_bytes(), before)
        canceled = load(leader, 411001)
        self.assertEqual(scene(canceled), tuple(origins[leader][key] for key in ('map_id', 'x', 'y')))
        self.assertIsNone(leader.instances.context)
        self.assertIsNone(store.state.travel['pending'])
        self.assertEqual(designer_callbacks(canceled, 92002), [])
        self.assertEqual(load(leader, 411001), [])
        leader_terrain.pos = tuple(origins[leader][key] for key in ('x', 'y', 'z', 'layer'))
        load(leader, role['map_id'])
        returned = list(member.poll_replies())
        self.assertEqual(occupations(returned), [])
        self.assertEqual(scene(returned), tuple(origins[member][key] for key in ('map_id', 'x', 'y')))
        base.terrain.pos = tuple(origins[member][key] for key in ('x', 'y', 'z', 'layer'))
        load(member, peer['map_id'])
        self.assertIsNone(member.instances.context)
        self.assertEqual(query(member, xiaoye.PRIOR), (0, 0, 0))
        self.assertEqual(population(member, 402001), (0, 0, 0))
        history = reply(send(member, xiaoye.QUERY_REQ, xiaoye.PRIOR), xiaoye.QUERY_RSP)
        self.assertEqual((history.read(OUTPUT + 63, 1), history.read(OUTPUT + 64, 8)), (2, guild))
        rejected = reply(send(member, xiaoye.DAMAGE_REQ, xiaoye.PRIOR), xiaoye.DAMAGE_RSP)
        self.assertNotEqual(rejected.read(OUTPUT + 4, 4), 0)
        self.assertNotEqual(open_prior(leader), 0)

        rival_role = dict(role, actor_id=actor + 2, name='青龙会精英')
        save_roles(base.root / 'offline_roles.json', [role, peer, rival_role])
        member_terrain = base.terrain
        rival_terrain = base.terrain = type(base.terrain)()
        rival_terrain.deactivate = lambda: None
        rival_terrain.pos = (rival_role['map_x'], rival_role['map_y'], 1000, 0)
        rival = base.fresh()
        base.terrain = member_terrain
        base.login(rival)
        base.select(rival, rival_role)
        rival_store = rival.active[2].store
        rival_store.wall_clock = lambda: preparation - 8 * DAY
        rival.social.join_alliance(rival_role['actor_id'], 6)
        proposal = copy.deepcopy(rival_store.state)
        rival_store._deliver(proposal, Offer('test.family', 2002063, 1, 'points', 0, 1), 1)
        proposal.wallets['bound_silver'] = 150000
        rival_store._commit(proposal)
        rival_guild = rival.social.create_family(rival_role['actor_id'], dict(name='青龙验收', word='龙', logo=1, npc=0),
                                                 request_key='a' * 64)['family']['id']
        rival_store.wall_clock = store.wall_clock
        rival.travel.clock = lambda: combat_clock[0]
        load(rival, rival_role['map_id'])
        origins[rival] = rival.travel.current_location()
        self.assertEqual(gift_stock(rival), {})

        clock[0] = wednesday + 20 * 3600 + 55 * 60
        self.assertEqual(query(member, xiaoye.FINAL), (1, 6, 0))
        self.assertNotEqual(enter(member, 1, 402002, battle=xiaoye.FINAL)[0], 0)
        results, _ = leader.social.edit_family_elites([actor], grant=True, request_key='e' * 64)
        self.assertEqual(results, [[actor, 0]])
        final_map = 402002
        unstarted_map = 407002
        unstarted_transfer = next(tid for tid, row in xiaoye.routes(xiaoye.FINAL)[1].items() if row[0] == unstarted_map)
        available = reply(send(leader, xiaoye.QUERY_REQ, xiaoye.FINAL), xiaoye.QUERY_RSP)
        self.assertEqual((available.read(OUTPUT + 25, 4), available.read(OUTPUT + 29, 4)), (1, final_map))
        self.assertEqual((available.read(OUTPUT + 45, 1), available.read(OUTPUT + 46, 4)), (1, moon_at))
        before = store.path.read_bytes()
        self.assertNotEqual(enter(leader, 1, unstarted_map, battle=xiaoye.FINAL)[0], 0)
        self.assertNotEqual(enter(leader, 0, unstarted_transfer, battle=xiaoye.FINAL)[0], 0)
        self.assertEqual(population(leader, unstarted_map, xiaoye.FINAL), (0xffffffff, 0, 0))
        self.assertEqual(store.path.read_bytes(), before)
        final_markers = (*xiaoye.routes(xiaoye.FINAL)[0][final_map]['areas'], 0)
        self.assertEqual(mark(leader, xiaoye.FINAL, final_markers), (0, final_markers))
        self.assertEqual(focus_notices(member), [final_markers])
        self.assertEqual(focus_notices(rival), [])
        self.assertEqual(query_focus(rival, xiaoye.FINAL), empty_marks)
        final_transfer = max(tid for tid, row in xiaoye.routes(xiaoye.FINAL)[1].items() if row[0] == final_map)
        rival_id = rival_role['actor_id']
        results, _ = rival.social.edit_family_elites([rival_id], grant=True, request_key='e' * 64)
        self.assertEqual(results, [[rival_id, 0]])
        self.assertNotEqual(enter(rival, 1, final_map, battle=xiaoye.FINAL)[0], 0)
        # 青龙会该帮派在本周另一幅争锋地图取得第一。
        proposal = copy.deepcopy(rival_store.state)
        rival_area = str(xiaoye.routes()[0][unavailable]['areas'][0])
        rival_key = f'{rival_guild:016x}'
        proposal.social['xiaoye_damage'][week_key] = {rival_key: {rival_area: [100, 0]}}
        rival_store._commit(proposal)
        self.assertEqual(enter(leader, 1, final_map, battle=xiaoye.FINAL)[0], 0)
        final_opened = clock[0]
        designer_entry(leader, load(leader, final_map), 92004, final_opened,
                       [687737, 687741, 660382, 660389, 659313])
        _, gather_x, gather_y = xiaoye.routes(xiaoye.FINAL)[1][final_transfer]
        leader_terrain.pos = (gather_x, gather_y, 1000, 0)
        self.assertNotEqual(gather(leader, xiaoye.FINAL), 0)
        self.assertEqual(summons(member), [])
        results, _ = leader.social.edit_family_elites([peer['actor_id']], grant=True, request_key='f' * 64)
        self.assertEqual(results, [[peer['actor_id'], 0]])
        self.assertEqual(query(member, xiaoye.FINAL), (1, 6, 1))
        self.assertNotEqual(enter(member, 0, 28, battle=xiaoye.FINAL)[0], 0)
        self.assertNotEqual(gather(leader, xiaoye.PRIOR), 0)
        self.assertEqual(gather(leader, xiaoye.FINAL), 0)
        self.assertEqual(summons(rival), [])
        self.assertIsNone(member.instances.context)
        transfer = invitation(member, xiaoye.FINAL)
        self.assertEqual(transfer, final_transfer)
        final_result, final_packets = enter(member, 0, transfer, battle=xiaoye.FINAL)
        self.assertEqual(final_result, 0)
        self.assertEqual(scene(final_packets), tuple(xiaoye.routes(xiaoye.FINAL)[1][final_transfer]))
        self.assertNotEqual(leader.instances.context['id'], instance)
        self.assertEqual(leader.instances.context['id'], member.instances.context['id'])
        load(member, final_map)
        self.assertEqual(enter(rival, 1, final_map, battle=xiaoye.FINAL)[0], 0)
        self.assertEqual(rival.instances.context['id'], member.instances.context['id'])
        load(rival, final_map)
        self.assertEqual(population(member, final_map, xiaoye.FINAL), (0, guild, 2))
        census = reply(send(rival, xiaoye.MAP_REQ, xiaoye.FINAL, final_map), xiaoye.MAP_RSP)
        self.assertEqual((census.read(OUTPUT + 0x40, 8), census.read(OUTPUT + 0x68, 4)), (rival_guild, 1))
        point = xiaoye.scene(final_map)['points'][0]
        key, final_area = str(point['point_id']), point['area_id']
        final_health = xiaoye.damage_limits()[final_area][0]
        final_sessions = ((leader, leader_terrain), (member, base.terrain), (rival, rival_terrain))
        rival.world_mobs.clock = rival.active[0].clock = rival.active[0].entry_skills.clock = lambda: combat_clock[0]
        for _, terrain in final_sessions:
            terrain.pos = (point['x'] - 100, point['y'], 1000, point['layer'])
        self.assertEqual(mobs(member, base.terrain), set())
        clock[0] = wednesday + 21 * 3600
        self.assertEqual(query(member, xiaoye.FINAL), (1, 7, 1))
        self.assertIsNone(leader.social.xiaoye_damage_snapshot((unstarted_map, int(week_key), guild)))
        for session, terrain in final_sessions:
            self.assertIn(key, mobs(session, terrain))
        self.assertEqual(leader.world_mobs.entries[key]['actor'], member.world_mobs.entries[key]['actor'])
        final_npc = member.world_mobs.entries[key]['actor']
        member.world_mobs.xiaoye_attack_rng = lambda: .05
        final_hp = hit(member, 1114)
        self.assertEqual(boss_attacks(combat_packets, final_npc), [62105])
        self.assertLess(final_hp, final_health, base.events[-9:])
        mobs(leader, leader_terrain)
        self.assertEqual(leader.world_mobs.entries[key]['hp'], (final_hp, final_health))
        board = reply(send(member, xiaoye.DAMAGE_REQ, xiaoye.FINAL), xiaoye.DAMAGE_RSP)
        self.assertEqual((board.read(OUTPUT + 8, 4), board.read(OUTPUT + 0x38, 8)), (int(final_area), final_health - final_hp))
        cold = PurchaseStore(member.active[2].store.path, peer['actor_id'], store.policies)
        self.assertEqual(cold.state.social['xiaoye_damage'][week_key][guild_key][final_area][0], final_health - final_hp)
        self.assertEqual(rival.world_mobs.entries[key]['actor'], member.world_mobs.entries[key]['actor'])
        new_hp = hit(rival, 1115)
        self.assertLess(new_hp, final_hp)
        mobs(member, base.terrain)
        self.assertEqual(member.world_mobs.entries[key]['hp'][0], new_hp)
        board = reply(send(rival, xiaoye.DAMAGE_REQ, xiaoye.FINAL), xiaoye.DAMAGE_RSP)
        self.assertEqual((board.read(OUTPUT + 12, 4), board.read(OUTPUT + 0x290, 8)), (2, rival_guild))
        self.assertEqual(board.read(OUTPUT + 0x310, 8), final_health - new_hp)
        wrong_exit = reply(send(rival, xiaoye.LEAVE_REQ, xiaoye.PRIOR), xiaoye.LEAVE_RSP)
        self.assertNotEqual(wrong_exit.read(OUTPUT + 8, 4), 0)
        leaving = send(rival, xiaoye.LEAVE_REQ, xiaoye.FINAL)
        designer_departure(leaving, 92004, [660384, 687734, 658100])
        outcome = reply(leaving, xiaoye.LEAVE_RSP)
        self.assertEqual((outcome.read(OUTPUT + 4, 4), outcome.read(OUTPUT + 8, 4)), (xiaoye.FINAL, 0))
        self.assertEqual(scene(leaving), tuple(origins[rival][key] for key in ('map_id', 'x', 'y')))
        rival_terrain.pos = tuple(origins[rival][key] for key in ('x', 'y', 'z', 'layer'))
        load(rival, origins[rival]['map_id'])
        self.assertEqual(enter(rival, 1, final_map, seq=92, battle=xiaoye.FINAL)[0], 0)
        designer_entry(rival, load(rival, final_map), 92004, final_opened,
                       [687737, 687741, 660382, 660389, 659313])
        rival_terrain.pos = (point['x'] - 100, point['y'], 1000, point['layer'])
        self.assertIn(key, mobs(rival, rival_terrain))
        self.assertEqual(rival.world_mobs.entries[key]['hp'][0], new_hp)

        hold, minimum = xiaoye.final_occupy_rules()[final_area]
        self.assertEqual((hold, minimum), (10, 834))
        fight = list(leader.profile['fight'])
        for index in (2, 3, 7, 8):
            fight[index] = 100 * final_health
        leader.profile['fight'] = fight
        clock[0] += 4
        before = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(hit(leader, 1116), new_hp)
        self.assertEqual(store.path.read_bytes(), before)
        self.assertEqual((dkp_current(leader), dkp_current(member), dkp_current(rival)), (4, 4, 0))
        combat_clock[0] += .26
        self.assertEqual(occupations(leader.poll_replies()), [])
        self.assertEqual(leader.world_mobs.entries[key]['hp'][0], 0)
        cold = PurchaseStore(store.path, actor, store.policies)
        claim = cold.state.social['xiaoye_final_claims'][week_key][final_area]
        self.assertEqual((claim[0], claim[1], claim[3]), (final_health, guild, clock[0]))
        self.assertEqual(cold.state.social['xiaoye_dkp'][week_key][final_area], [
            clock[0], {guild_key: sorted((actor, peer['actor_id'])), rival_key: [rival_id]}])
        self.assertEqual((dkp_current(leader), dkp_current(member), dkp_current(rival)), (8, 8, 4))
        detail = dkp_reply(member, family.DKP_RECORD_REQ, struct.pack('>Q', peer['actor_id']), 0x39e6720)
        self.assertEqual((detail.read(OUTPUT, 8), detail.read(OUTPUT + 8, 8), detail.read(OUTPUT + 16, 4)),
                         (peer['actor_id'], guild, 2))
        self.assertEqual(tuple(detail.read(OUTPUT + loc, size) for loc, size in ((20, 4), (24, 4), (28, 8))),
                         (clock[0], 11, 4))
        self.assertEqual(tuple(detail.read(OUTPUT + loc, size) for loc, size in ((75, 4), (79, 4), (83, 8))),
                         (moon_at, 10, 4))
        self.assertEqual([detail.read(OUTPUT + 0x15b8 + 8 * i, 8) for i in range(5)], [8, 8, 0, 8, 0])
        roster = dkp_reply(leader, family.DKP_MEMBERS_REQ, struct.pack('>BQ', 1, guild), 0x39e47d0)
        self.assertEqual((roster.read(OUTPUT, 1), roster.read(OUTPUT + 1, 4)), (1, 2))
        self.assertEqual([roster.read(OUTPUT + 5 + 72 * i + 16, 8) for i in range(2)], [8, 8])
        foreign = dkp_reply(rival, family.DKP_MEMBERS_REQ, struct.pack('>BQ', 1, guild), 0x39e47d0)
        self.assertEqual(foreign.read(OUTPUT + 1, 4), 0)
        foreign = dkp_reply(rival, family.DKP_RECORD_REQ, struct.pack('>Q', peer['actor_id']), 0x39e6720)
        self.assertEqual((foreign.read(OUTPUT + 8, 8), foreign.read(OUTPUT + 16, 4)), (0, 0))
        pending = reply(send(member, xiaoye.DAMAGE_REQ, xiaoye.FINAL), xiaoye.DAMAGE_RSP)
        self.assertEqual((pending.read(OUTPUT + 0x318, 8), pending.read(OUTPUT + 0x398, 4)), (guild, claim[2]))
        clock[0] = claim[2] + hold - 1
        combat_clock[0] += 1
        for session, _ in final_sessions:
            self.assertEqual(occupations(session.poll_replies()), [])
        self.assertIsNone(member.social.xiaoye_report(xiaoye.FINAL).areas[int(final_area)].owner)
        clock[0] += 1
        combat_clock[0] += 1
        for session, _ in final_sessions:
            notices = occupations(session.poll_replies())
            self.assertEqual(len(notices), 1)
            captured = reply(notices, xiaoye.OCCUPY_NTF)
            self.assertEqual((captured.read(OUTPUT + 4, 4), captured.read(OUTPUT + 8, 1)), (int(final_area), 2))
            self.assertEqual(captured.read(OUTPUT + 9, 8), guild)
        combat_clock[0] += 1
        for session, _ in final_sessions:
            self.assertEqual(occupations(session.poll_replies()), [])

        rival_damage = final_hp - new_hp
        before = rival_store.path.read_bytes()
        ranking_packets = send(rival, xiaoye.FINAL_RANK_REQ, 0)
        self.assertEqual(rival_store.path.read_bytes(), before)
        main = reply(ranking_packets, xiaoye.FINAL_RANK_RSP)
        self.assertEqual([main.read(OUTPUT + offset, 8) for offset in (4, 12, 20)],
                         [(final_health + 9) // 10, final_health - rival_damage, rival_damage])
        self.assertEqual(main.read(OUTPUT + 0x20, 8), guild)
        self.assertEqual(main.read(OUTPUT + 0xa24, 8), actor)
        mini = reply(ranking_packets, xiaoye.FINAL_RANK_MINI)
        self.assertEqual(mini.read(OUTPUT + 4, 4), 3)
        self.assertEqual(mini.read(OUTPUT + 8, 8), actor)
        self.assertEqual(send(rival, xiaoye.FINAL_RANK_REQ, 1), [])

        clock[0] = wednesday + 21 * 3600 + 30 * 60
        self.assertEqual(mobs(member, base.terrain), set())
        self.assertEqual(ranked_auction(member, guild, 1001803), 0)
        mail_reply(rival, mail.LIST_REQ, mail.LIST_RSP, bytes(20))
        self.assertNotIn(f'f.{week_key}', rival_store.state.social['xiaoye_rewards'])
        clock[0] = wednesday + 21 * 3600 + 31 * 60
        for session, terrain in final_sessions:
            packets = session._scene_control_replies() if session is member else list(session.poll_replies())
            designer_departure(packets, 92004, [660384, 687734, 658100])
            self.assertEqual(scene(packets), tuple(origins[session][key] for key in ('map_id', 'x', 'y')))
            terrain.pos = tuple(origins[session][key] for key in ('x', 'y', 'z', 'layer'))
            load(session, origins[session]['map_id'])
        mail_reply(rival, mail.LIST_REQ, mail.LIST_RSP, bytes(20))
        final, = [row for row in xiaoye_mail.incoming(rival_store.state.social['xiaoye_rewards'], rival_id, clock[0])
                  if row['xiaoye_reward'] == f'f.{week_key}']
        self.assertEqual((dict(final['attachments']), final['bound_silver']), ({150021: 10, 1082011: 100}, 3_000_000))
        claimed, _ = mail_reply(rival, mail.CLAIM_REQ, mail.CLAIM_RSP, struct.pack('>iQQi', 2, 0, final['id'], 2))
        self.assertEqual(claimed.read(OUTPUT + 12, 4), 0)
        reopened = PurchaseStore(rival_store.path, rival_id, rival_store.policies)
        self.assertEqual(reopened.state.social['xiaoye_rewards'][f'f.{week_key}']['claimed'], True)
        self.assertEqual(ranked_auction(member, guild, 1001803), 20)
        self.assertEqual(ranked_auction(rival, rival_guild, 1001803), 4)
        self.assertEqual(query(member, xiaoye.FINAL), (0, 0, 0))
        self.assertEqual(member.social.xiaoye_report(xiaoye.FINAL).areas[int(final_area)].owner.guild, guild)
        self.assertEqual(send(rival, xiaoye.FINAL_RANK_REQ, 0), ranking_packets)
        clock[0] = preparation + 7 * DAY
        self.assertEqual(query(member, xiaoye.PRIOR), (1, 3, 0))
        self.assertEqual(open_prior(leader), 0)
        self.assertEqual(query(member, xiaoye.PRIOR), (1, 3, 1))
        clock[0] = wednesday + 7 * DAY + 20 * 3600 + 51 * 60 - 1
        self.assertEqual(enter(leader, 0, 29, seq=92)[0], 0)
        self.assertIsNone(store.state.travel['pending']['previous_instance'])
        clock[0] += 1
        canceled = list(leader.poll_replies())
        self.assertEqual(scene(canceled), tuple(origins[leader][key] for key in ('map_id', 'x', 'y')))
        self.assertIsNone(leader.instances.context)
        self.assertIsNone(store.state.travel['pending'])
        self.assertEqual(designer_callbacks(canceled, 92002), [])

        load(leader, origins[leader]['map_id'])
        clock[0] = preparation + 14 * DAY
        self.assertEqual(open_prior(leader), 0)
        self.assertEqual(enter(leader, 1, 402001, seq=93)[0], 0)
        load(leader, 402001)
        logout = request(0x2dd, actor, struct.pack('>II', leader.uid, 2) + bytes(8))
        left = leader.handle_request(0x2dd, logout)
        self.assertEqual(designer_callbacks(left, 92002), [660384, 658100])
        self.assertEqual([struct.unpack_from('>I', p, 4)[0] for p in left[:3]], [0x138d, 0x138d, 0x1392])
        self.assertIsNone(leader.role)

    def test_feitian_original_guides_shared_raid_and_pause_during_load(self):
        from random import Random
        from socket import socketpair

        from build_scene_probe import decode_scene
        from career_session import create_career_handlers
        import family_auction as auction
        import family_drunk_mail_protocol as mail
        import family_feitian as feitian
        from native_raid_team import Registry
        from native_role_store import save_roles
        from native_world_npcs import npc_actor_id
        from static.dungeons.designer_event_protocol import ACTOR_JOIN, ACTOR_LEAVE, FULL_SYNC, NOTIFY_SECTION
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from static.world_mobs.world_mob_packets import accepted_identity
        from test_world_mob_runtime import request as cast_request
        from weekly_calendar_state import week_start

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        original = base.session.roles.roles[0]
        roles = []
        for index, (map_id, (_, x, y, _)) in enumerate(feitian.ENTRANCES.items()):
            roles.append(dict(original, actor_id=original['actor_id'] + index, career=5, level=130 if not index else 80,
                              name=f'非天{index}', map_id=map_id, map_x=x, map_y=y))
        save_roles(base.root / 'offline_roles.json', roles)
        week = week_start(1800000000)
        clock = [week - 8 * 86400]
        registry = Registry()
        sessions, terrains = [], []

        def send(c, mid, body, seq=87):
            raw = struct.pack('>IIIIQI', 28 + len(body), mid, 0, seq, c.role['actor_id'], mid) + body
            return c.handle_request(mid, raw)

        def load(c, map_id):
            return send(c, 0xd47, struct.pack('>III', map_id, 0, 0))

        def packet(out, mid):
            return next(p for p in out if struct.unpack_from('>I', p, 4)[0] == mid)

        def scene(out):
            view = decode_scene(packet(out, 0x3fd))
            return view['map_id'], view['x'], view['y']

        for role in roles:
            terrain = type(base.terrain)()
            terrain.deactivate = lambda: None
            terrain.pos = (role['map_x'], role['map_y'], 1000, 0)
            c, *_ = create_career_handlers(fixtures.CANDIDATE, lambda *a, **kw: base.events.append((a, kw)),
                                             terrain=terrain, team_registry=registry)
            connection, peer = socketpair()
            self.addCleanup(connection.close)
            self.addCleanup(peer.close)
            c.bind_connection(connection)
            base.login(c)
            base.select(c, role)
            c.active[2].store.wall_clock = lambda: clock[0]
            c.family.clock = lambda: clock[0]
            load(c, role['map_id'])
            c.social.join_alliance(role['actor_id'], 5)
            sessions.append(c)
            terrains.append(terrain)
        leader, member = sessions
        store, actor = leader.active[2].store, leader.role['actor_id']
        proposal = copy.deepcopy(store.state)
        store._deliver(proposal, Offer('test.family', 2002063, 1, 'points', 0, 1), 1)
        proposal.wallets['bound_silver'] = 150_000
        store._commit(proposal)
        guild = leader.social.create_family(actor, dict(name='非天报名测试', word='境', logo=0, npc=0),
                                            request_key='a' * 64)['family']['id']
        member_id = member.role['actor_id']
        member.social.join_family(member_id, guild, '报名')
        leader.social.join_list(actor, applicant_ids=[member_id], agree=True, request_key='b' * 64)
        member.social.receive_reviews()

        def talk(index):
            c, terrain, role = sessions[index], terrains[index], roles[index]
            terrain.pos = (role['map_x'], role['map_y'], 1000, 0)
            c.npcs.poll_replies()
            if c.npcs.pending:
                terrain.complete()
                c.npcs.poll_replies()
            npc = npc_actor_id(role['map_id'], feitian.ENTRANCES[role['map_id']][0])
            out = packet(send(c, 0xcdc, struct.pack('>Q', npc)), 0xce5)
            self.assertEqual(struct.unpack_from('>QiBi', out, 12), (npc, 0, 1, feitian.GUIDE_MENU))
            return struct.pack('>QiI', npc, feitian.ENTRY_FUNCTION, 0)

        def use(c, raw, seq=87, error=0):
            out = send(c, 0x151a, raw, seq)
            reply = packet(out, 0x1519)[12:]
            native = CPU(reply)
            self.assertEqual(native.run(0x3bf36a0), (0, len(reply)))
            self.assertEqual(native.read(OUTPUT, 4), error & 0xffffffff)
            return out

        leader_enter, member_enter = (talk(i) for i in range(2))
        clock[0] = week
        send(leader, 0x23bd, b'\x01')
        use(leader, leader_enter, error=-1)
        send(leader, 0x235f, struct.pack('>i', 2))
        member.team.answer(leader.team.invite(member_id), True)
        self.assertEqual(member.team.team_id, leader.team.team_id)
        use(leader, leader_enter, error=-1)
        send(leader, family.XIULUOCHENG_SET_REQ, b'\x01')
        proposal = copy.deepcopy(store.state)
        proposal.social['owned_family']['health'] = 17000
        proposal.wallets['points'] = 25000
        store._commit(proposal)
        member_store = member.active[2].store
        proposal = copy.deepcopy(member_store.state)
        proposal.wallets.update(points=25000, family_points=5000)
        member_store._commit(proposal)
        denied = send(leader, 0x3f4, struct.pack('>i', feitian.PLANE))
        self.assertEqual(struct.unpack_from('>i', packet(denied, 0x3f5), 12), (-1,))
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            use(leader, leader_enter, error=-1)
        self.assertIsNone(store.state.travel['pending'])
        self.assertEqual(scene(use(leader, leader_enter)), (feitian.MAP, 84100, 301108))
        instance = leader.instances.context['id']
        self.assertEqual(send(leader, 0x151a, leader_enter), [])
        with patch.object(feitian, 'CAPACITY', 1):
            use(member, member_enter, error=-1)
        joined = load(leader, feitian.MAP)
        self.assertEqual(struct.unpack_from('>i', packet(joined, FULL_SYNC), 16), (feitian.EVENT,))
        self.assertEqual(struct.unpack_from('>Qi', packet(joined, ACTOR_JOIN), 12), (actor, feitian.EVENT))
        self.assertEqual(leader.instances.context['phase'], 'active')
        self.assertEqual(scene(use(member, member_enter)), (feitian.MAP, 84100, 301108))
        self.assertEqual(member.instances.context['id'], instance)
        self.assertEqual(struct.unpack_from('>Qi', packet(load(member, feitian.MAP), ACTOR_JOIN), 12),
                         (member_id, feitian.EVENT))
        self.assertEqual(member.instances.context['phase'], 'active')

        class FixedRoll(Random):
            def random(self):
                return .1

        combat_clock = [100.0]
        for c, terrain in zip(sessions, terrains, strict=True):
            c.world_mobs.clock = c.active[0].clock = c.travel.clock = lambda: combat_clock[0]
            c.world_mobs.rng = FixedRoll()
            c.world_mobs.feitian_attack_rng = FixedRoll()
            terrain.pos = (74744, 292963, 1000, 0)

        def mobs(c, terrain, replies=None):
            packets = c.world_mobs.poll_replies()
            if c.world_mobs.pending:
                terrain.complete()
                packets.extend(c.world_mobs.poll_replies())
            if replies is not None:
                replies.extend(packets)
            return {c.world_mobs.state['mobs'][actor]['point_id'] for actor in c.world_mobs.visible
                    if c.world_mobs.state['mobs'][actor]['alive']}

        def hit(c, point, seq):
            target = c.world_mobs.entries[point]['actor']
            who = c.role['actor_id']
            c.handle_request(0x172, cast_request(17100001, seq, target, actor=who))
            combat_clock[0] += 2
            list(c.poll_replies())
            list(c.poll_replies())
            return c.world_mobs.entries[point]['hp'][0]

        def listing(c, name='琅纹定数之钥'):
            body = bytes(1) + cs(name.encode()) + struct.pack('>QQiiBIBBQQQBBiiiBQ',
                (1 << 29) | (1 << 60), 0, 80, 200, 7, 0x80000000, 0,
                1, 0, guild, 0, 0, 0, 0, 20, 1, 0, 0)
            answer = packet(send(c, auction.QUERY_REQ, body), auction.QUERY_RSP)[12:]
            native = CPU(answer)
            self.assertEqual(native.run(0x3ca5fb0), (0, len(answer)))
            return native

        def bid(c, lot, amount, seq=87):
            body = struct.pack('>QiBQB', lot, amount, 0, 0, 1)
            return packet(send(c, auction.BID_REQ, body, seq), auction.BID_RSP)[12:]

        self.assertEqual(listing(leader).read(OUTPUT + 0xc, 4), 0)
        king = feitian.KING_POINT
        for terrain in terrains:
            terrain.pos = (96564, 308525, 1000, 0)
        self.assertEqual(mobs(leader, terrains[0]), set())
        self.assertEqual(mobs(member, terrains[1]), set())
        key = f'{instance:016x}'
        elite = struct.pack('>Q', member_id)
        grant = send(leader, family.SET_ONE_ELITE_REQ, elite)
        self.assertEqual(struct.unpack_from('>i', packet(grant, family.SET_ONE_ELITE_RSP), 12), (0,))
        combat_clock[0] += 1
        self.assertEqual(mobs(leader, terrains[0]), set())
        self.assertEqual(mobs(member, terrains[1]), {king})
        king_hp = hit(member, king, 1108)
        self.assertGreater(king_hp, 0)
        self.assertLess(king_hp, feitian.KING_HP, base.events[-8:])
        self.assertEqual(member.world_mobs.feitian_cast[2], 99215)
        original_fight = member.profile['fight']
        defensive = list(original_fight)
        defensive[5] = defensive[10] = 100000
        member.profile['fight'] = defensive
        before = member_store.state.powers[0][0]
        combat_clock[0] += 1.51
        strike = accepted_identity(packet(member.world_mobs.poll_replies(), 0x15f))
        self.assertEqual((strike['skill_id'], strike['routine']), (99215, 0x101))
        self.assertGreater(member_store.state.powers[0][0], 0)
        self.assertLess(member_store.state.powers[0][0], before)
        member.profile['fight'] = original_fight
        combat_clock[0] += 6.01
        windup = accepted_identity(packet(member.world_mobs.poll_replies(), 0x15f))
        self.assertEqual((windup['skill_id'], windup['routine']), (99210, 0x21))
        member_health = member_store.state.powers[0]
        send(leader, family.DEL_ELITES_REQ, struct.pack('>iQ', 1, member_id))
        recorded = member_store.state.social['feitian_damage'][key][king].copy()
        self.assertEqual(hit(member, king, 1110), king_hp)
        self.assertEqual(member_store.state.social['feitian_damage'][key][king], recorded)
        self.assertEqual(mobs(member, terrains[1]), set())
        self.assertIsNone(member.world_mobs.feitian_cast)
        self.assertEqual(member_store.state.powers[0], member_health)
        send(leader, family.SET_ONE_ELITE_REQ, elite, 88)
        combat_clock[0] += 1
        self.assertEqual(mobs(member, terrains[1]), {king})
        original_fight = member.profile['fight']
        fight = list(original_fight)
        for index in (2, 3, 7, 8):
            fight[index] = 8 * feitian.KING_HP
        member.profile['fight'] = fight
        self.assertEqual(hit(member, king, 1112), 0, base.events[-8:])
        member.profile['fight'] = original_fight
        self.assertEqual(PurchaseStore(member_store.path, member_id, member_store.policies)
                         .state.social['feitian_damage'][key][king][2], clock[0])
        participants = sorted((actor, member_id))
        king_reward = member_store.state.social['feitian_sales'][key]['bosses'][king]
        self.assertEqual(king_reward[1:], [participants, [member_id]])
        notices = leader.world_mobs.poll_replies()
        sync = next(p for p in notices if struct.unpack_from('>I', p, 4)[0] == FULL_SYNC)
        self.assertEqual(struct.unpack_from('>i', sync, 24 + (feitian.KING_SLOT - 1) * 4), (1,))
        self.assertEqual(struct.unpack_from('>iii', packet(notices, 0x138d), 12), (1, feitian.EVENT, feitian.KING_DEATH))
        self.assertFalse(leader.social.activity_statuses()[3])
        for terrain in terrains:
            terrain.pos = (74744, 292963, 1000, 0)
        self.assertEqual(mobs(leader, terrains[0]), {'5365'})
        self.assertEqual(mobs(member, terrains[1]), {'5365'})
        target = leader.world_mobs.entries['5365']['actor']
        self.assertEqual(member.world_mobs.entries['5365']['actor'], target)
        listed = listing(leader)
        self.assertEqual(listed.read(OUTPUT + 0xc, 4), 2)
        row = OUTPUT + 0x10
        lot = listed.read(row, 8)
        self.assertEqual(listed.read(row + 0x12, 4), feitian.AUCTION_ITEM)
        self.assertEqual(listed.read(row + 0x39f, 4), 5000)
        self.assertEqual(listed.read(row + 0x3ab, 4), clock[0] + 86400)
        self.assertEqual(listing(leader, '威如天狱').read(OUTPUT + 0xc, 4), 0)
        self.assertEqual(struct.unpack_from('>i', bid(leader, lot, 4999)), (auction.LOCAL_REJECT,))
        self.assertEqual(struct.unpack_from('>iQ', bid(leader, lot, 5000, 88)), (0, lot))
        before = member_store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(struct.unpack_from('>i', bid(member, lot, 15000)), (auction.LOCAL_REJECT,))
        self.assertEqual(member_store.path.read_bytes(), before)
        sold = bid(member, lot, 15000)
        self.assertEqual(struct.unpack_from('>iQ', sold), (0, lot))
        self.assertEqual((member_store.state.wallets['points'], member_store.state.wallets['family_points']), (15160, 80))
        lot_key = f'{lot:016x}'
        self.assertEqual(member_store.state.social['gift_depot']['auction']['payouts'][lot_key], [clock[0], 0, 80, 160, 0])
        before = member_store.path.read_bytes()
        self.assertEqual(bid(member, lot, 15000), sold)
        self.assertEqual(member_store.path.read_bytes(), before)
        before = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(leader.family.auction.poll_replies(), [])
        self.assertEqual(store.path.read_bytes(), before)
        refunded = packet(leader.family.auction.poll_replies(), auction.PRICE_EXCEEDED)
        self.assertEqual(struct.unpack_from('>QI', refunded, 12), (lot, feitian.AUCTION_ITEM))
        self.assertEqual(store.state.wallets['points'], 25000)
        self.assertEqual(store.state.social['gift_depot']['auction']['payouts'][lot_key], [clock[0], 100, 50, 0, 0])
        dividend = next(row for row in leader.social.gift_inbox(clock[0]) if row.get('auction_payout') == lot_key)
        self.assertEqual(dividend['title'], '非天之境拍卖分红')
        self.assertTrue(dividend['claimed'])
        before = store.path.read_bytes()
        self.assertEqual(leader.family.auction.poll_replies(), [])
        self.assertEqual(store.path.read_bytes(), before)
        gift = next(row for row in member.social.gift_inbox(clock[0]) if row['id'] == auction.mail_id(lot))
        self.assertEqual(gift['attachments'], ((feitian.AUCTION_ITEM, 1),))
        claim = struct.pack('>iQQi', 2, 0, gift['id'], 2)
        answer = packet(send(member, mail.CLAIM_REQ, claim), mail.CLAIM_RSP)
        self.assertEqual(struct.unpack_from('>Qi', answer, 12), (gift['id'], 0))
        before = member_store.path.read_bytes()
        send(member, mail.CLAIM_REQ, claim)
        self.assertEqual(member_store.path.read_bytes(), before)
        self.assertTrue(any(item.template_id == feitian.AUCTION_ITEM for item in member_store.state.items))
        hp = hit(leader, '5365', 1101)
        self.assertGreater(hp, 0)
        self.assertLess(hp, feitian.BOSS_HP, base.events[-8:])
        self.assertEqual(leader.world_mobs.feitian_cast[2], 99510)
        cast_time = combat_clock[0]
        leader_health = store.state.powers[0]
        combat_clock[0] = cast_time + .799
        world = leader.world_mobs
        pending = world.feitian_cast
        npc = world.state['mobs'][pending[1]]
        # A confirmed windup is cancelled by the separate downed state.
        with (patch.dict(npc, shangshan_bound_until=combat_clock[0]+1.5),
              patch.object(world, 'feitian_cast', pending)):
            self.assertEqual(world.poll_replies(), [])
            self.assertIsNone(world.feitian_cast)
            self.assertEqual(store.state.powers[0],leader_health)
        self.assertEqual(leader.world_mobs.poll_replies(), [])
        terrains[0].pos = (74744, 293470, 1000, 0)
        combat_clock[0] = cast_time + .801
        visual = accepted_identity(packet(leader.world_mobs.poll_replies(), 0x15f))
        self.assertEqual((visual['skill_id'], visual['routine']), (99510, 0x101))
        self.assertEqual(store.state.powers[0], leader_health)
        self.assertIsNone(leader.world_mobs.feitian_cast)
        terrains[0].pos = (74744, 292963, 1000, 0)
        mobs(member, terrains[1])
        self.assertEqual(member.world_mobs.entries['5365']['hp'][0], hp)
        after = hit(member, '5365', 1111)
        self.assertLess(after, hp, base.events[-8:])
        self.assertEqual(member.world_mobs.feitian_cast[2], 99510)
        proposal = copy.deepcopy(member_store.state)
        maximum_hp = proposal.powers[0][1]
        proposal.powers[0] = (1, maximum_hp)
        member_store._commit(proposal)
        before = member_store.path.read_bytes()
        combat_clock[0] += .81
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(member.world_mobs.poll_replies(), [])
        self.assertEqual(member_store.path.read_bytes(), before)
        combat_clock[0] += 4.1
        counter = member.world_mobs.poll_replies()
        self.assertEqual(accepted_identity(packet(counter, 0x15f))['skill_id'], 99516)
        self.assertEqual(struct.unpack_from('>Q', packet(counter, 0x533), 16), (member_id,))
        saved = PurchaseStore(member_store.path, member_id, member_store.policies)
        self.assertEqual(saved.state.powers[0], (0, maximum_hp))
        self.assertEqual(saved.state.social['feitian_revive_at'], clock[0] + 5)
        clock[0] += 4
        self.assertEqual(member.family_drunk._revive(), [])
        clock[0] += 1
        packet(member.family_drunk._revive(), 0x53d)
        self.assertEqual(member_store.state.powers[0], (maximum_hp, maximum_hp))
        self.assertEqual(member_store.state.social['feitian_revive_at'], 0)

        fight = list(leader.profile['fight'])
        for index in (2, 3, 7, 8):
            fight[index] = 5 * feitian.BOSS_HP
        leader.profile['fight'] = fight
        mobs(leader, terrains[0])
        before = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(hit(leader, '5365', 1102), after)
        self.assertEqual(store.path.read_bytes(), before)
        self.assertEqual(listing(member).read(OUTPUT + 0xc, 4), 1)
        self.assertEqual(hit(leader, '5365', 1103), 0, base.events[-12:])
        self.assertEqual(store.state.social['feitian_damage'][key]['5365'][2], clock[0])
        notices = member.world_mobs.poll_replies()
        self.assertEqual(struct.unpack_from('>i', packet(notices, FULL_SYNC), 28), (1,))
        callbacks = [struct.unpack_from('>iii', p, 12) for p in notices if struct.unpack_from('>I', p, 4)[0] == 0x138d]
        self.assertEqual(callbacks, [(1, feitian.EVENT, 683121), (1, feitian.EVENT, 683773)])
        self.assertEqual(mobs(member, terrains[1]), set())
        clock[0] += 9
        combat_clock[0] += 1
        self.assertEqual(mobs(member, terrains[1]), set())
        clock[0] += 1
        combat_clock[0] += 1
        self.assertEqual(mobs(leader, terrains[0]), {'5366'})
        self.assertEqual(mobs(member, terrains[1]), {'5366'})
        member.profile['fight'] = defensive
        self.assertLess(hit(member, '5366', 1113), feitian.BOSS_HP)
        self.assertEqual(member.world_mobs.feitian_cast[2], 99540)
        combat_clock[0] += 1.01
        body = packet(member.world_mobs.poll_replies(), 0x15f)
        self.assertEqual(accepted_identity(body)['skill_id'], 99540)
        self.assertLess(member_store.state.powers[0][0], maximum_hp)
        self.assertEqual(hit(leader, '5366', 1104), 0)
        clock[0] += 9
        combat_clock[0] += 1
        self.assertEqual(mobs(leader, terrains[0]), set())
        clock[0] += 1
        combat_clock[0] += 1
        tianshu = feitian.TIANSHU_POINT
        guards = set(feitian.GUARDS)
        spawned = []
        self.assertEqual(mobs(leader, terrains[0], spawned), guards | {tianshu})
        self.assertEqual(mobs(member, terrains[1]), guards | {tianshu})
        ghost = leader.world_mobs.entries[tianshu]['actor']
        self.assertEqual({struct.unpack_from('>I', p, 24)[0] for p in spawned
                          if struct.unpack_from('>I', p, 4)[0] == 0x161
                          and struct.unpack_from('>Q', p, 12)[0] == ghost}, set(feitian.TIANSHU_BUFFS))
        self.assertEqual(hit(leader, tianshu, 1120), feitian.BOSS_HP)
        self.assertNotIn(tianshu, store.state.social['feitian_damage'][key])
        legacy = {p: (feitian.BOSS_HP, 0, clock[0] - 10) for p in ('5365', '5366')}
        legacy[tianshu] = (1, 0, 0)
        self.assertEqual(feitian.encounter_state(legacy, clock[0], False), (3, {tianshu}))

        fire = '5375'
        x, y, _, _ = feitian.GUARDS[fire][4]
        terrains[1].pos = (x - 100, y, 1000, 0)
        self.assertGreater(member_store.state.powers[0][0], 0)
        self.assertLess(hit(member, fire, 1130), feitian.GUARD_HP, base.events[-12:])
        self.assertEqual(member.world_mobs.feitian_cast[2], 99574)
        before = member_store.state.powers[0][0]
        combat_clock[0] += 3.01
        strike = accepted_identity(packet(member.world_mobs.poll_replies(), 0x15f))
        self.assertEqual((strike['skill_id'], strike['routine']), (99574, 0x101))
        self.assertLess(member_store.state.powers[0][0], before)
        self.assertGreater(member_store.state.powers[0][0], 0)
        member.profile['fight'] = original_fight

        for seq, point in enumerate(('5375', '5376', '5372'), 1121):
            x, y, _, _ = feitian.GUARDS[point][4]
            terrains[0].pos = (x - 100, y, 1000, 0)
            self.assertEqual(hit(leader, point, seq), 0, base.events[-8:])
        last = '5374'
        cold = PurchaseStore(store.path, actor, store.policies)
        cold_member = PurchaseStore(member_store.path, member_id, member_store.policies)
        leader_damage = cold.state.social['feitian_damage'][key]
        member_damage = cold_member.state.social['feitian_damage'][key]
        self.assertEqual(leader_damage[fire][0] + member_damage[fire][0], feitian.GUARD_HP)
        self.assertEqual({point: leader_damage[point][0] for point in ('5376', '5372')},
                         dict.fromkeys(('5376', '5372'), feitian.GUARD_HP))
        send(member, 0x4e2f, bytes(4))
        load(member, roles[1]['map_id'])
        use(member, talk(1), seq=105)
        load(member, feitian.MAP)
        terrains[1].pos = (74744, 292963, 1000, 0)
        combat_clock[0] += 1
        self.assertEqual(mobs(member, terrains[1]), {tianshu, last})
        ghost = member.world_mobs.entries[tianshu]['actor']
        self.assertFalse(member.world_mobs.state['mobs'][ghost]['enemy'])
        x, y, _, _ = feitian.GUARDS[last][4]
        terrains[0].pos = (x - 100, y, 1000, 0)
        before = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(hit(leader, last, 1125), feitian.GUARD_HP)
        self.assertEqual(store.path.read_bytes(), before)
        self.assertEqual(mobs(member, terrains[1]), {tianshu, last})
        self.assertFalse(member.world_mobs.state['mobs'][ghost]['enemy'])
        self.assertEqual(hit(leader, last, 1124), 0, base.events[-8:])
        awakened = member.world_mobs.poll_replies()
        self.assertTrue(member.world_mobs.state['mobs'][ghost]['enemy'])
        self.assertEqual({struct.unpack_from('>I', p, 28)[0] for p in awakened
                          if struct.unpack_from('>I', p, 4)[0] == 0x162
                          and struct.unpack_from('>Q', p, 12)[0] == ghost}, set(feitian.TIANSHU_BUFFS))
        self.assertEqual(listing(leader).read(OUTPUT + 0xc, 4), 5)
        terrains[0].pos = (74744, 292963, 1000, 0)
        clock[0] += 10
        combat_clock[0] += 1
        self.assertEqual(mobs(leader, terrains[0]), {'5367'})
        self.assertEqual(hit(leader, '5367', 1105), 0)
        finished = clock[0]
        self.assertEqual(leader.social.activity_statuses()[3], finished)
        notice = packet(list(member.poll_replies()), family.FINISH_PLAY_NFY)[12:]
        native = CPU(notice)
        self.assertEqual(native.run(0x38f24d0), (0, 4))
        self.assertEqual(native.read(OUTPUT, 4), 1)
        self.assertFalse(any(struct.unpack_from('>I', p, 4)[0] == family.FINISH_PLAY_NFY
                             for p in member.family._activity_sync()))
        self.assertEqual(mobs(member, terrains[1]), set())
        cold = PurchaseStore(store.path, actor, store.policies)
        self.assertEqual(set(cold.state.social['feitian_damage'][key]), {'5365', '5366', tianshu} | guards)
        health = leader.social.family_for(actor)['health']
        self.assertEqual(cold.state.social['feitian_sales'][key]['bosses'],
                         {point: [health, participants, []] for point in ('5365', '5366', '5367')})
        self.assertEqual(feitian.auction_count(health), 2)
        proposal = copy.deepcopy(store.state)
        proposal.social['owned_family']['health'] = 13000
        store._commit(proposal)
        self.assertEqual(listing(leader).read(OUTPUT + 0xc, 4), 7)

        leave = send(member, 0x4e2f, bytes(4))
        self.assertEqual(scene(leave), (roles[1]['map_id'], roles[1]['map_x'], roles[1]['map_y']))
        self.assertEqual(struct.unpack_from('>Qi', packet(leave, ACTOR_LEAVE), 12), (member_id, feitian.EVENT))
        load(member, roles[1]['map_id'])
        member_enter = talk(1)
        use(member, member_enter, seq=88)
        send(leader, family.XIULUOCHENG_SET_REQ, b'\0')
        send(leader, family.XIULUOCHENG_SET_REQ, b'\x01', 88)
        canceled = load(member, feitian.MAP)
        self.assertEqual(scene(canceled), (roles[1]['map_id'], roles[1]['map_x'], roles[1]['map_y']))
        self.assertIsNone(member.instances.context)
        combat_clock[0] += 1
        returned = list(leader.poll_replies())
        self.assertEqual(scene(returned), (roles[0]['map_id'], roles[0]['map_x'], roles[0]['map_y']))
        self.assertEqual(struct.unpack_from('>Qi', packet(returned, ACTOR_LEAVE), 12), (actor, feitian.EVENT))
        self.assertIsNone(leader.instances.context)
        load(leader, roles[0]['map_id'])
        load(member, roles[1]['map_id'])
        use(leader, talk(0), seq=89)
        load(leader, feitian.MAP)
        self.assertEqual(leader.instances.context['id'], instance)
        self.assertEqual(mobs(leader, terrains[0]), set())
        member_enter = talk(1)
        use(member, member_enter, seq=89)
        timeout = member.travel.deadline + 1
        member.travel.clock = lambda: timeout
        timed_out = list(member.poll_replies())
        self.assertEqual(scene(timed_out), (roles[1]['map_id'], roles[1]['map_x'], roles[1]['map_y']))
        self.assertIsNone(member.instances.context)

        member.travel.clock = lambda: combat_clock[0]
        load(member, roles[1]['map_id'])
        clock[0] = finished + feitian.CLEAR_WINDOW - 1
        combat_clock[0] += 1
        self.assertTrue(leader.social.activity_statuses()[1])
        self.assertIsNotNone(leader.instances.context)
        use(member, talk(1), seq=90)
        clock[0] += 1
        combat_clock[0] += 1
        canceled = load(member, feitian.MAP)
        self.assertEqual(scene(canceled), (roles[1]['map_id'], roles[1]['map_x'], roles[1]['map_y']))
        self.assertIsNone(member.instances.context)
        ended = list(leader.poll_replies())
        self.assertEqual(struct.unpack_from('>i', packet(ended, NOTIFY_SECTION), 12), (feitian.ENDED_SECTION,))
        self.assertEqual(struct.unpack_from('>iii', packet(ended, 0x138d), 12), (1, feitian.EVENT, feitian.ENDED_CALLBACK))
        self.assertEqual(scene(ended), (roles[0]['map_id'], roles[0]['map_x'], roles[0]['map_y']))
        self.assertFalse(leader.social.activity_statuses()[1])
        before = store.path.read_bytes()
        rejected = send(leader, family.XIULUOCHENG_SET_REQ, b'\x01', 90)
        self.assertEqual(struct.unpack_from('>Bi', packet(rejected, family.XIULUOCHENG_SET_RSP), 12), (1, family.LOCAL_REJECT))
        self.assertEqual(store.path.read_bytes(), before)
        load(leader, roles[0]['map_id'])
        self.assertEqual(listing(leader).read(OUTPUT + 0xc, 4), 7)
        use(leader, talk(0), seq=91, error=-1)
        clock[0] = week + 7 * 86400
        self.assertEqual(leader.social.activity_statuses()[3], 0)

    def test_drunk_week_listing_reaches_selected_character_session(self):
        import family_auction as auction
        import family_drunk_state as drunk
        from weekly_calendar_state import week_start

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        base.terrain.deactivate = lambda: None
        role, _, _ = base.enter_world()
        c, actor = base.session, role['actor_id']
        store = c.active[2].store
        c.social.join_alliance(actor, 5)
        proposal = copy.deepcopy(store.state)
        store._deliver(proposal, Offer('test.family', 2002063, 1, 'points', 0, 1), 1)
        proposal.wallets['bound_silver'] = 250_000
        store._commit(proposal)
        guild = c.social.create_family(actor, dict(name='醉侠拍卖', word='醉', logo=0, npc=0),
                                      request_key='a' * 64)['family']['id']
        week = week_start(store.wall_clock()) + 7 * 86400
        cutoff = drunk.rank_cutoff(week)
        proposal = copy.deepcopy(store.state)
        proposal.social['owned_family']['health'] = 13000
        proposal.wallets['family_points'] = 1400
        progress = proposal.social['drunk_challenge']
        encounter = f'{guild:016x}.{cutoff - 1}'
        progress['damage'][encounter] = [30, 0]
        drunk.add_rank_damage(progress, encounter, 30, cutoff - 1)
        store._commit(proposal)
        store.wall_clock = lambda: cutoff
        body = bytes(1) + cs(b'') + struct.pack('>QQiiBIBBQQQBBiiiBQ',
            0x3f3fff3fffff8fff, 0x3ff84, 1, 200, 7, 0x80000000, 0,
            1, 0, guild, 0, 0, 0, 0, 10, 1, 0, 0)
        reply, = c.handle_request(auction.QUERY_REQ, request(auction.QUERY_REQ, actor, body))
        self.assertEqual(struct.unpack_from('>IIII', reply, 4), (auction.QUERY_RSP, auction.QUERY_RSP, 0, 1))
        self.assertEqual(store.state.social['gift_depot']['drunk_weeks'][f'{guild:016x}.{week}']['sale'], [51, 1])
        record, = struct.unpack_from('>Q', reply, 28)
        points = store.state.wallets['points']
        body = struct.pack('>QiBQB', record, 8000, 0, 0, 1)
        replies = {struct.unpack_from('>I', p, 4)[0]: p for p in c.handle_request(auction.BID_REQ, request(auction.BID_REQ, actor, body))}
        self.assertEqual(struct.unpack_from('>iQ', replies[auction.BID_RSP], 12), (0, record))
        self.assertEqual(struct.unpack_from('>Q', replies[0x6cd], 20 + 20 * 8)[0], 0)
        self.assertEqual(store.state.wallets['points'], points - 6600)
        store.wall_clock = lambda: cutoff + 86400
        payouts = {struct.unpack_from('>I', p, 4)[0]: p for p in c.family.initial()}
        self.assertEqual(struct.unpack_from('>Q', payouts[0x6cd], 20 + 20 * 8)[0], 21)
        self.assertEqual(struct.unpack_from('>I', payouts[0x3a68], 16)[0], points - 6600 + 99)

    def test_warehouse_original_npc_and_coordinator_dispatch(self):
        import family_warehouse as warehouse
        from native_items import NormalItem
        from native_world_npcs import npc_actor_id
        from static.test_world_npcs import request as npc_request

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        base.terrain.deactivate = lambda: None
        role, _, _ = base.enter_world()
        c, actor = base.session, role['actor_id']
        mall = c.active[2]
        store = mall.store
        c.social.join_alliance(actor, 5)
        proposed = copy.deepcopy(store.state)
        store._deliver(proposed, Offer('test.family', 2002063, 1, 'points', 0, 1), 1)
        proposed.wallets['bound_silver'] = 250_000
        store._commit(proposed)
        c.social.create_family(actor, dict(name='测试仓库', word='仓', logo=0, npc=0), request_key='a' * 64)
        proposed = copy.deepcopy(store.state)
        proposed.social['commission']['projects']['5'] = [1, 0, 0]
        deposit = NormalItem(2002063, 0x12345678, 1, 10)
        proposed.items = [i for i in proposed.items if i.position != deposit.position] + [deposit]
        store._commit(proposed)
        mall._restore()

        def send(mid, body):
            return {struct.unpack_from('>I', p, 4)[0]: p[12:]
                    for p in c.handle_request(mid, request(mid, actor, body))}

        self.assertEqual(struct.unpack_from('>Ii', send(0x4e25, struct.pack('>Ii', 63, 0))[0x4e26]), (63, 0))
        base.terrain.pos = (252401, 86981, 1000, 0)
        send(0xd47, struct.pack('>III', 10012, 0, 0))
        c.npcs.poll_replies()
        base.terrain.complete()
        c.npcs.poll_replies()
        rid = npc_actor_id(10012, 590)
        self.assertIn(0xce5, {struct.unpack_from('>I', p, 4)[0] for p in c.handle_request(0xcdc, npc_request(0xcdc, rid, actor))})
        self.assertTrue(any(event[0] == 'npc_talk' and fields['functions'] == [1010455800]
                            for event, fields in base.events if event))
        self.assertEqual(struct.unpack_from('>iBi', send(warehouse.GET_REQ, b'\x15')[warehouse.GET_RSP]), (0, 21, 64))
        moved = send(0x3e80, struct.pack('>BBHBHHi', 1, 2, 10, 21, 7, 1, 987))
        self.assertEqual(struct.unpack('>BiIi', moved[0x3e81]), (1, 0, 2002063, 987))
        self.assertIn(warehouse.GET_RSP, moved)
        self.assertNotIn((2, 10), mall.items.bag.items)

        self.assertEqual(struct.unpack('>BiIi', send(0x3e80, struct.pack('>BBHBHHi', 1, 21, 7, 2, 10, 1, 988))[0x3e81]),
                         (1, 0, 2002063, 988))
        settings = struct.pack('>BBi', 0, 4, 3)
        self.assertEqual(send(warehouse.SET_RATE_REQ, settings)[warehouse.SET_RATE_RSP], bytes(4) + settings)
        depot = send(warehouse.GET_REQ, bytes([warehouse.INCENTIVE]))
        self.assertEqual(struct.unpack_from('>iBi', depot[warehouse.GET_RSP]), (0, warehouse.INCENTIVE, 24))
        self.assertEqual(struct.unpack_from('>i', depot[warehouse.GET_RATES_RSP], 21), (3,))
        donated = send(0x3e80, struct.pack('>BBHBHHi', 1, 2, 10, warehouse.INCENTIVE, 23, 1, 989))
        self.assertIn(warehouse.INCENTIVE_NOTICE, donated)
        self.assertNotIn((2, 10), mall.items.bag.items)

    def test_field_commissions_finish_only_at_original_world_goals(self):
        import entity_protocol
        import family_warehouse as warehouse
        import quest_protocol
        from actor_activity_state import DAY, day_start
        from family_commission import field_resources, field_snapshot, quests_by_id
        from native_world_npcs import npc_actor_id
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from static.test_world_npcs import request as npc_request

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        base.terrain.deactivate = lambda: None
        role, _, _ = base.enter_world()
        c, actor = base.session, role['actor_id']
        store, service = c.active[2].store, c.family.field_work
        wall = [day_start(store.wall_clock()) + 500]
        tick = [100.]
        store.wall_clock = lambda: wall[0]
        service.mono = lambda: tick[0]
        c.social.join_alliance(actor, 5)
        proposal = copy.deepcopy(store.state)
        store._deliver(proposal, Offer('test.family', 2002063, 1, 'points', 0, 1), 1)
        proposal.wallets['bound_silver'] = 250_000
        store._commit(proposal)
        guild = c.social.create_family(actor, dict(name='同游委任', word='委', logo=0, npc=0),
                                       request_key='f' * 64)['family']['id']
        proposal = copy.deepcopy(store.state)
        proposal.social['commission']['projects']['5'] = [1, 0, 0]
        store._deliver(proposal, Offer('test.prize', 2002063, 3, 'points', 0, flags=0), 1)
        prize_slot = next(item.position for item in proposal.items if item.template_id == 2002063 and item.flags == 0)
        store._commit(proposal)
        c.active[2]._restore()
        source = field_resources()

        def send(mid, body, seq=87):
            raw = struct.pack('>IIIIQI', 28 + len(body), mid, 0, seq, actor, mid) + body
            return {struct.unpack_from('>I', p, 4)[0]: p[12:] for p in (c.handle_request(mid, raw) or ())}

        teleported = [False]

        def enter_map(mid, x, y, layer):
            if teleported[0]:
                wall[0] += 781
            teleported[0] = True
            destination = {10006: 15, 10009: 21, 10012: 63}[mid]
            offer = send(0x4e25, struct.pack('>Ii', destination, 0), mid)
            self.assertEqual(struct.unpack_from('>Ii', offer[0x4e26]), (destination, 0))
            self.assertFalse(c.scene_ready)
            base.terrain.pos = (x, y, 1000, layer)
            send(0xd47, struct.pack('>III', mid, 0, 0), mid)
            self.assertTrue(c.scene_ready)
            self.assertEqual(c.npcs.map_id, mid)
            self.assertIsNone(store.state.travel['pending'])

        def show_entities(template, point):
            service.poll()
            base.terrain.complete()
            packets = service.poll()
            for p in packets:
                if struct.unpack_from('>I', p, 4)[0] == entity_protocol.ENTER:
                    tid, rid = struct.unpack_from('>iQ', p, 12)
                    if tid == template and service.visible[rid]['instance_id'] == point:
                        return rid
            self.fail('原委任采集点未显示')

        def activate(rid, seq):
            return send(entity_protocol.ACTIVATE_REQ, struct.pack('>iQQ', 1, rid, actor), seq)

        settings = struct.pack('>BBi', 0, warehouse.COMMISSION_ACTIVITY, 10)
        self.assertEqual(send(warehouse.SET_RATE_REQ, settings)[warehouse.SET_RATE_RSP], bytes(4) + settings)
        self.assertIn(warehouse.INCENTIVE_NOTICE,
                      send(0x3e80, struct.pack('>BBHBHHi', 1, 2, prize_slot, warehouse.INCENTIVE, 0, 3, 989)))
        finished = set()
        expected_xiuwei = 0
        for number in range(3):
            kind = 2 if number == 0 else 0
            packets = send(family.QUEST_ACCEPT_REQ, bytes((kind, 0)), 100 + number)
            self.assertEqual(packets[family.QUEST_ACCEPT_RSP], bytes(4))
            self.assertIn(quest_protocol.SNAPSHOT, packets)
            order = service.field()
            qid = order['quest']
            quest = source['quests'][str(qid)]
            self.assertNotIn(quest['group'] if quest['group'] == 1600 else qid, finished)
            finished.add(quest['group'] if quest['group'] == 1600 else qid)
            qrow, = field_snapshot(store.state.social, role['level'], wall[0])
            self.assertEqual((qrow.quest_id, qrow.group_id, qrow.counters[0]), (qid, quest['group'], 0))
            data = CPU(packets[quest_protocol.SNAPSHOT])
            self.assertEqual(data.run(0x3ace3a0), (0, len(packets[quest_protocol.SNAPSHOT])))
            self.assertIn((qid, quest['group']), [struct.unpack('<II', data.bytes(OUTPUT + 16 + i * 0x128, 8))
                                                 for i in range(data.read(OUTPUT + 12, 4))])
            cpu = CPU(packets[family.QUEST_INFO_RSP])
            self.assertEqual(cpu.run(0x39dd040), (0, len(packets[family.QUEST_INFO_RSP])))
            self.assertEqual(struct.unpack('<iBBiii', cpu.bytes(OUTPUT, 18)), (1, kind, 0, order['row'], wall[0], 0))
            self.assertEqual(cpu.read(OUTPUT + 98, 4), 0)
            early = send(quest_protocol.COMMIT_REQ, struct.pack('>IBI', qid, 0, 0))
            self.assertLess(struct.unpack_from('>i', early[quest_protocol.COMMIT_RSP], 4)[0], 0)
            if quest['group'] == 1600:
                point = next(p for p in source['npcs']['npcs'] if p['template_id'] == quest['targets'][0])
                enter_map(quest['map_id'], point['position']['x'], point['position']['y'], point['layer'])
                c.npcs.poll_replies()
                base.terrain.complete()
                c.npcs.poll_replies()
                npc = npc_actor_id(quest['map_id'], point['instance_id'])
                talk = struct.pack('>IQi', qid, npc, 0)
                self.assertNotIn(quest_protocol.COMMIT_RSP, send(quest_protocol.NPC_TALK_REQ, talk))
                self.assertIn(0xce5, {struct.unpack_from('>I', p, 4)[0] for p in
                                     c.handle_request(0xcdc, npc_request(0xcdc, npc, actor))})
                with patch('family_warehouse.secrets.randbelow', side_effect=[0, 0]):
                    result = send(quest_protocol.NPC_TALK_REQ, talk)
            else:
                start, second = quest['targets']
                config = source['entities'][str(start)]
                point = config['points'][0]
                enter_map(quest['map_id'], point['x'], point['y'], point['layer'])
                rid = show_entities(start, point['instance_id'])
                base.terrain.pos = (point['x'] + 601, point['y'], 1000, point['layer'])
                self.assertNotIn(0x15f, activate(rid, 140 + number))
                base.terrain.pos = (point['x'], point['y'], 1000, point['layer'])
                self.assertIn(0x15f, activate(rid, 150 + number))
                canceled = send(0x17c, b'\0')
                self.assertIn(entity_protocol.ACTIVATE_NOTIFY, canceled)
                self.assertEqual(service.field()['point'], 0)
                self.assertIn(0x15f, activate(rid, 160 + number))
                tick[0] += config['duration'] / 1000 - .01
                service.poll()
                self.assertEqual(service.field()['point'], 0)
                tick[0] += .02
                with patch('family_warehouse.secrets.randbelow') as premature_draw:
                    service.poll()
                premature_draw.assert_not_called()
                self.assertEqual(service.field()['point'], point['instance_id'])
                cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock)
                self.assertEqual(cold.state.social, store.state.social)
                replacement = show_entities(second, point['instance_id'])
                self.assertNotEqual(replacement, rid)
                self.assertNotIn(0x15f, activate(rid, 170 + number))
                self.assertIn(0x15f, activate(replacement, 180 + number))
                tick[0] += 3.01
                before = store.path.read_bytes()
                with (patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')),
                      patch('family_warehouse.secrets.randbelow', side_effect=[0, 0])):
                    service.poll()
                self.assertEqual(store.path.read_bytes(), before)
                self.assertEqual(service.field()['point'], point['instance_id'])
                self.assertEqual(store.state.achievements.get('counters', {}).get('21086', 0), number)
                self.assertIn(0x15f, activate(replacement, 190 + number))
                tick[0] += 3.01
                with patch('family_warehouse.secrets.randbelow', side_effect=[0, 0]):
                    result = {struct.unpack_from('>I', p, 4)[0]: p[12:] for p in service.poll()}
            self.assertEqual(struct.unpack_from('>Ii', result[quest_protocol.COMMIT_RSP]), (qid, 0))
            self.assertEqual(struct.unpack('>BBII', result[warehouse.INCENTIVE_NOTICE][-10:]),
                             (warehouse.INCENTIVE, 1, 2002063, 1))
            self.assertEqual(sum(item.count for item in store.state.items
                                 if item.template_id == 2002063 and item.flags == 0), number + 1)
            self.assertEqual(store.state.achievements['counters']['21086'], number + 1)
            self.assertEqual(result[family.QUEST_INFO_RSP], bytes(4))
            self.assertIsNone(service.field())
            expected_xiuwei += quests_by_id()[order['row']]['iAddXiuwei'] * 4
            self.assertEqual(struct.unpack('>Q', result[0xd39]), (expected_xiuwei,))
            saved = store.path.read_bytes()
            self.assertLess(struct.unpack_from('>i', send(quest_protocol.COMMIT_REQ,
                struct.pack('>IBI', qid, 0, 0))[quest_protocol.COMMIT_RSP], 4)[0], 0)
            self.assertEqual(store.path.read_bytes(), saved)
            self.assertEqual(store.state.achievements['counters']['21086'], number + 1)
        self.assertEqual(finished, {1600, 42102, 42103})
        self.assertEqual(sum(item.count for item in store.state.items if item.template_id == 20251034), 30)
        self.assertEqual({key: store.state.weekly_calendar['statistics'][key] for key in ('4148', '4172', '7599')},
                         {'4148': 3, '4172': 3, '7599': 3})
        self.assertEqual(store.state.social['family_dkp'][f'{guild:016x}'], dict(commissions=3, records=[]))
        self.assertFalse(c.social.health_data()[1])

        send(family.QUEST_ACCEPT_REQ, b'\0\0', 201)
        abandoned = service.field()['quest']
        canceled = send(quest_protocol.CANCEL_REQ, struct.pack('>I', abandoned))
        self.assertEqual(struct.unpack_from('>Ii', canceled[quest_protocol.CANCEL_RSP]), (abandoned, 0))
        self.assertIsNone(service.field())
        send(family.QUEST_ACCEPT_REQ, b'\0\0', 202)
        self.assertEqual(service.field()['quest'], abandoned)
        saved = store.path.read_bytes()
        duplicate = send(quest_protocol.CANCEL_REQ, struct.pack('>I', abandoned))
        self.assertLess(struct.unpack_from('>i', duplicate[quest_protocol.CANCEL_RSP], 4)[0], 0)
        self.assertEqual(store.path.read_bytes(), saved)
        wall[0] += DAY
        self.assertIsNone(service.field())
        self.assertEqual(send(family.QUEST_INFO_REQ, bytes(4))[family.QUEST_INFO_RSP], bytes(4))
        self.assertEqual(send(family.QUEST_ACCEPT_REQ, b'\0\0', 203)[family.QUEST_ACCEPT_RSP], bytes(4))

    def test_manor_main_building_commissions_complete_original_field_goals(self):
        import entity_protocol as entities
        import family_manor_quests as manor
        import quest_protocol as quests
        from actor_activity_state import day_start
        from family_commission import field_resources
        from native_world_npcs import npc_actor_id
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from static.test_world_npcs import request as npc_request

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        base.terrain.deactivate = lambda: None
        role, _, _ = base.enter_world(level=105)
        c, actor = base.session, role['actor_id']
        store, service = c.active[2].store, c.family.manor_work
        wall = [day_start(store.wall_clock()) + 500]
        tick = [100.]
        store.wall_clock = lambda: wall[0]
        service.mono = lambda: tick[0]
        c.social.join_alliance(actor, 5)
        proposal = copy.deepcopy(store.state)
        store._deliver(proposal, Offer('test.family', 2002063, 1, 'points', 0, 1), 1)
        proposal.wallets['bound_silver'] = 250_000
        store._commit(proposal)
        guild = c.social.create_family(actor, dict(name='地盘外出', word='地', logo=0, npc=0),
                                       request_key='f' * 64)['family']['id']
        source = field_resources()

        def records(packets):
            return {struct.unpack_from('>I', p, 4)[0]: p for p in packets or ()}

        def send(mid, body, seq=87):
            raw = struct.pack('>IIIIQI', 28 + len(body), mid, 0, seq, actor, mid) + body
            return records(c.handle_request(mid, raw))

        def enter_map(map_id, x, y, layer):
            destination = {10006: 15, 10009: 21, 10012: 63}[map_id]
            reply = send(0x4e25, struct.pack('>Ii', destination, 0), map_id)[0x4e26]
            self.assertEqual(struct.unpack_from('>Ii', reply, 12), (destination, 0))
            base.terrain.pos = (x, y, 1000, layer)
            send(0xd47, struct.pack('>III', map_id, 0, 0), map_id)
            self.assertTrue(c.scene_ready)
            self.assertEqual(c.npcs.map_id, map_id)

        def linked_snapshot(packet, qid, group, progress=0):
            codec = CPU(packet[12:])
            self.assertEqual(codec.run(0x3ace3a0), (0, len(packet)-12))
            linked = [OUTPUT+16+i*0x128 for i in range(codec.read(OUTPUT+12, 4))
                      if codec.read(OUTPUT+16+i*0x128, 4) == qid]
            if group is None:
                self.assertEqual(linked, [])
            else:
                at, = linked
                self.assertEqual(codec.read(at+4, 4), group)
                self.assertEqual(codec.read(at+18, 4), progress)

        def show_entity(template, point):
            service.poll()
            base.terrain.complete()
            for packet in service.poll():
                if int.from_bytes(packet[4:8], 'big') == entities.ENTER:
                    kind, rid = struct.unpack_from('>iQ', packet, 12)
                    if kind == template and service.visible[rid]['instance_id'] == point:
                        return rid
            self.fail('原地盘实体未出现')

        def activate(rid, flow):
            return send(entities.ACTIVATE_REQ, struct.pack('>iQQ', 1, rid, actor), flow)

        slot = 21
        slot_payload = struct.pack('>i', slot)
        seen = set()
        for iteration in range(3):
            answer = send(manor.ACCEPT_REQ, slot_payload, 100+iteration)
            held = service.field()['manor']
            qid = held['related']
            row = manor.rules()['linked'][str(qid)]
            seen.add(row['map_id'])
            for accepted in (answer[manor.ACCEPT_RSP], send(manor.INFO_REQ, bytes(4))[manor.INFO_RSP]):
                codec = CPU(accepted[8:])
                self.assertEqual(codec.run(0x3a598b0), (0, len(accepted)-8))
                self.assertEqual(codec.read(OUTPUT+4+0x134, 4), qid)
            linked_snapshot(answer[quests.SNAPSHOT], qid, row['group'])
            if iteration == 0:
                canceled = send(quests.CANCEL_REQ, struct.pack('>I', qid))
                self.assertEqual(struct.unpack_from('>Ii', canceled[quests.CANCEL_RSP], 12), (qid, 0))
                linked_snapshot(canceled[quests.SNAPSHOT], qid, None)
                answer = send(manor.ACCEPT_REQ, slot_payload, 104)
                linked_snapshot(answer[quests.SNAPSHOT], qid, row['group'])

            direct = send(manor.SUBMIT_REQ, struct.pack('>2i', slot, held['quest']))[manor.SUBMIT_RSP]
            self.assertLess(struct.unpack_from('>i', direct, 20)[0], 0)
            direct_quest = send(quests.COMMIT_REQ, struct.pack('>IBI', qid, 0, 0))[quests.COMMIT_RSP]
            self.assertLess(struct.unpack_from('>i', direct_quest, 16)[0], 0)
            if row['group'] == 22:
                point = next(p for p in source['npcs']['npcs'] if p['template_id'] == row['targets'][0])
                enter_map(row['map_id'], point['position']['x'], point['position']['y'], point['layer'])
                c.npcs.poll_replies()
                base.terrain.complete()
                c.npcs.poll_replies()
                npc = npc_actor_id(row['map_id'], point['instance_id'])
                talk = struct.pack('>IQi', qid, npc, 0)
                self.assertNotIn(quests.COMMIT_RSP, send(quests.NPC_TALK_REQ, talk))
                self.assertIn(0xce5, records(c.handle_request(0xcdc, npc_request(0xcdc, npc, actor))))
                result = send(quests.NPC_TALK_REQ, talk)
            else:
                initial, replacement = row['targets']
                config = source['entities'][str(initial)]
                point = config['points'][0]
                origin = (point['x'], point['y'], 1000, point['layer'])
                enter_map(row['map_id'], *origin[:2], origin[-1])
                rid = show_entity(initial, point['instance_id'])
                base.terrain.pos = (origin[0]+config['radius']+1, *origin[1:])
                self.assertNotIn(0x15f, activate(rid, 120+iteration))
                base.terrain.pos = origin
                self.assertIn(0x15f, activate(rid, 125+iteration))
                tick[0] += config['duration']/1000-.01
                self.assertNotIn(quests.EVENT_NOTIFY, records(service.poll()))
                tick[0] += .02
                progress = records(service.poll())
                self.assertNotIn(manor.SUBMIT_RSP, progress)
                linked_snapshot(progress[quests.SNAPSHOT], qid, row['group'], 1)
                cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock)
                self.assertEqual(cold.state.social['manor_quest']['active']['point'], point['instance_id'])
                next_rid = show_entity(replacement, point['instance_id'])
                self.assertNotEqual(next_rid, rid)
                self.assertNotIn(0x15f, activate(rid, 131+iteration))
                self.assertIn(0x15f, activate(next_rid, 135+iteration))
                duration = source['entities'][str(replacement)]['duration']/1000+.01
                tick[0] += duration
                saved = store.path.read_bytes()
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
                    interrupted = records(service.poll())
                self.assertNotIn(manor.SUBMIT_RSP, interrupted)
                self.assertEqual(store.path.read_bytes(), saved)
                self.assertEqual(service.field()['point'], point['instance_id'])
                self.assertIn(0x15f, activate(next_rid, 139+iteration))
                tick[0] += duration
                result = records(service.poll())
            self.assertEqual(struct.unpack_from('>Ii', result[quests.COMMIT_RSP], 12), (qid, 0))
            self.assertEqual(struct.unpack_from('>3i', result[manor.SUBMIT_RSP], 12),
                             (slot, held['quest'], 0))
            self.assertEqual(struct.unpack_from('>4i', result[manor.BUILD_REWARD], 12),
                             (held['quest'], slot, 1, 1))
            linked_snapshot(result[quests.SNAPSHOT], qid, None)
            self.assertIsNone(service.field())
            saved = store.path.read_bytes()
            repeated = send(manor.SUBMIT_REQ, struct.pack('>2i', slot, held['quest']))[manor.SUBMIT_RSP]
            self.assertLess(struct.unpack_from('>i', repeated, 20)[0], 0)
            self.assertEqual(store.path.read_bytes(), saved)

        self.assertEqual(seen, {10006, 10009, 10012})
        built = store.state.social['owned_family']['manor']
        self.assertEqual((built['exp'], built['build_points']), (3, 597))
        self.assertEqual(store.state.social['item_contributions'][f'{guild:016x}'], 3*(4*15+25))
        send(manor.ACCEPT_REQ, slot_payload, 110)
        held = service.field()['manor']
        wall[0] = held['expires']
        expired = records(service.poll())
        self.assertEqual(struct.unpack_from('>Ii', expired[quests.CANCEL_RSP], 12), (held['related'], 0))
        linked_snapshot(expired[quests.SNAPSHOT], held['related'], None)
        self.assertNotIn(quests.CANCEL_RSP, records(service.poll()))

    def test_construction_and_material_commission_use_native_packets_and_one_save(self):
        import family_warehouse as warehouse
        from types import SimpleNamespace
        from actor_activity_state import DAY, day_start
        from achievement_protocol import build_requirement_value
        from family_commission import field_options, field_resources, quests_by_id
        from native_role_store import save_roles
        from native_social import NativeSocial, SocialError
        from role_appearance_store import store_path
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        coordinator, actor = base.session, role['actor_id']
        store = coordinator.active[2].store
        now = [day_start(store.wall_clock()) + 1000]
        store.wall_clock = lambda: now[0]
        coordinator.social.join_alliance(actor, 5)
        proposed = copy.deepcopy(store.state)
        store._deliver(proposed, Offer('test.family', 2002063, 1, 'points', 0, 1), 1)
        proposed.wallets.update(bound_silver=150_000, silver=1_600_000)
        store._commit(proposed)
        guild = coordinator.social.create_family(actor, dict(name='内廷验收', word='委', logo=0, npc=0),
                                                 request_key='a' * 64)['family']['id']
        coordinator.social.donate(1_600_000, 'b' * 64)

        def send(mid, body, sequence=87):
            raw = struct.pack('>IIIIQI', 28 + len(body), mid, 0, sequence, actor, mid) + body
            return {struct.unpack_from('>I', packet, 4)[0]: packet[12:]
                    for packet in coordinator.handle_request(mid, raw)}

        def project(body):
            decoded = CPU(body)
            self.assertEqual(decoded.run(0x39d99b0), (0, len(body)))
            error, family_id, count = struct.unpack('<iQi', decoded.bytes(OUTPUT, 16))
            self.assertEqual((error, family_id, count), (0, guild, 6))
            return next(row for row in (struct.unpack('<BBiBBi', decoded.bytes(OUTPUT + 16 + i * 12, 12))
                                        for i in range(count)) if row[0] == 5)

        started = send(family.BUILD_REQ, b'\x05')
        self.assertEqual(struct.unpack('>iB', started[family.BUILD_RSP]), (0, 5))
        self.assertEqual(project(started[family.BUILD_INFO_RSP]), (5, 0, 0, 1, 0, 0))
        self.assertEqual(coordinator.social.family_for(actor)['money'], 2_200_000)
        saved = store.path.read_bytes()
        send(family.BUILD_REQ, b'\x05')
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertLess(struct.unpack_from('>i', send(family.BUILD_REQ, b'\x08')[family.BUILD_RSP])[0], 0)
        self.assertEqual(project(send(family.BUILD_STOP_REQ, b'\x05\0')[family.BUILD_INFO_RSP]), (5, 0, 0, 1, 1, 0))
        self.assertEqual(project(send(family.BUILD_STOP_REQ, b'\x05\1')[family.BUILD_INFO_RSP]), (5, 0, 0, 1, 0, 0))

        accepted = send(family.QUEST_ACCEPT_REQ, b'\x05\0')
        self.assertEqual(struct.unpack('>i', accepted[family.QUEST_ACCEPT_RSP]), (0,))
        body = accepted[family.QUEST_INFO_RSP]
        decoded = CPU(body)
        self.assertEqual(decoded.run(0x39dd040), (0, len(body)))
        readback = struct.unpack('<iBBiiiII', decoded.bytes(OUTPUT, 26))
        count, kind, level, task, accepted_at, rows, template, quantity = readback
        self.assertEqual((count, kind, level, accepted_at, rows), (1, 5, 0, now[0], 1))
        self.assertEqual(quantity, quests_by_id()[task]['iRecycleNum'])
        self.assertEqual(struct.unpack('<iII', decoded.bytes(OUTPUT + 98, 12)), (1, template, quantity))
        saved = store.path.read_bytes()
        self.assertEqual(send(family.QUEST_INFO_REQ, bytes(4))[family.QUEST_INFO_RSP], body)
        self.assertEqual(store.path.read_bytes(), saved)
        canceled = send(family.QUEST_CANCEL_REQ, struct.pack('>i', task))
        self.assertEqual(struct.unpack('>ii', canceled[family.QUEST_CANCEL_RSP]), (0, task))
        self.assertEqual(canceled[family.QUEST_INFO_RSP], bytes(4))
        self.assertEqual(send(family.QUEST_ACCEPT_REQ, b'\x05\0', 88)[family.QUEST_INFO_RSP], body)

        commit = struct.pack('>BBi', 5, 0, 11)
        saved = store.path.read_bytes()
        self.assertLess(struct.unpack_from('>i', send(family.QUEST_COMMIT_REQ, commit)[family.QUEST_COMMIT_RSP])[0], 0)
        self.assertEqual(store.path.read_bytes(), saved)
        proposed = copy.deepcopy(store.state)
        store._deliver(proposed, Offer('test.material', template, quantity * 11, 'points', 0, 1), 1)
        store._commit(proposed)
        saved = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertLess(struct.unpack_from('>i', send(family.QUEST_COMMIT_REQ, commit)[family.QUEST_COMMIT_RSP])[0], 0)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertNotIn('21086', store.state.achievements.get('counters', {}))

        received = send(family.QUEST_COMMIT_REQ, commit)
        reply = received[family.QUEST_COMMIT_RSP]
        decoded = CPU(reply)
        self.assertEqual(decoded.run(0x39dc4d0), (0, len(reply)))
        self.assertEqual(struct.unpack('<ii', decoded.bytes(OUTPUT, 8)), (0, 0))
        self.assertEqual(struct.unpack('<iII', decoded.bytes(OUTPUT + 0x58, 12)), (1, 20251034, 100))
        self.assertEqual(struct.unpack('>Q', received[0xd39]), (quests_by_id()[task]['iAddXiuwei'] * 41,))
        self.assertEqual(project(received[family.BUILD_INFO_RSP]), (5, 0, 11, 1, 0, 11))
        self.assertFalse(any(item.template_id == template for item in store.state.items))
        self.assertEqual(sum(item.count for item in store.state.items if item.template_id == 20251034), 100)
        self.assertEqual(coordinator.social.health_data()[1]['0'], 1_230_000)
        self.assertEqual(store.state.social['family_dkp'][f'{guild:016x}'],
                         dict(commissions=1, records=[[now[0], 4, 1]]))
        self.assertEqual(store.state.achievements['counters']['21086'], 11)
        dkp_body = send(family.DKP_RECORD_REQ, struct.pack('>Q', actor))[family.DKP_RECORD_RSP]
        decoded = CPU(dkp_body)
        self.assertEqual(decoded.run(0x39e6720), (0, len(dkp_body)))
        self.assertEqual(struct.unpack('<QQiiiqi', decoded.bytes(OUTPUT, 40)),
                         (actor, guild, 1, now[0], 4, 1, 10))
        self.assertEqual([decoded.read(OUTPUT + 0x1590 + 8 * i, 8) for i in range(5)], [1, 1, 0, 1, 0])
        dkp_body = send(family.DKP_MEMBERS_REQ, struct.pack('>BQ', 0, guild))[family.DKP_MEMBERS_RSP]
        decoded = CPU(dkp_body)
        self.assertEqual(decoded.run(0x39e47d0), (0, len(dkp_body)))
        self.assertEqual(struct.unpack('<BiQQ7q', decoded.bytes(OUTPUT, 77)),
                         (0, 1, actor, guild, 1, 1, 1, 1, 0, 0, 0))
        saved = store.path.read_bytes()
        self.assertEqual(send(family.QUEST_COMMIT_REQ, commit)[family.QUEST_COMMIT_RSP], reply)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(store.state.achievements['counters']['21086'], 11)
        cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock)
        self.assertEqual(cold.state.social, store.state.social)

        member = dict(role, actor_id=actor + 1, name='委任帮众')
        save_roles(base.root / 'offline_roles.json', [role, member])
        member_store = PurchaseStore(store_path(base.root, member['actor_id']), member['actor_id'],
                                     store.policies, wall_clock=store.wall_clock)
        member_social = NativeSocial(SimpleNamespace(store=member_store, nonce='member'), member,
                                     lambda *args, **kwargs: None)
        member_social.join_alliance(member['actor_id'], 5)
        member_social.join_family(member['actor_id'], guild, '')
        coordinator.social.join_list(actor, applicant_ids=[member['actor_id']], agree=True, request_key='c' * 64)
        member_social.receive_reviews()
        with self.assertRaisesRegex(SocialError, '只有帮主'):
            member_social.commission_action('start', {'kind': 2}, 'd' * 64)
        member_social.commission_action('accept', dict(kind=5, level=0), 'e' * 64)
        _, _, member_order = member_social.commission_view()
        member_proposed = copy.deepcopy(member_store.state)
        member_amount = quests_by_id()[member_order[3]]['iRecycleNum']
        member_store._deliver(member_proposed, Offer('test.material', member_order[4], member_amount, 'points', 0, 1), 1)
        member_store._commit(member_proposed)
        before_member = store.path.read_bytes()
        self.assertEqual(member_social.commission_action('commit', dict(kind=5, level=0, count=1), 'f' * 64),
                         ([[20251034, 10]], ()))
        self.assertEqual(member_store.state.achievements['counters']['21086'], 1)
        self.assertEqual(store.path.read_bytes(), before_member)
        self.assertEqual(project(send(family.BUILD_INFO_REQ, struct.pack('>Q', guild))[family.BUILD_INFO_RSP]),
                         (5, 0, 12, 1, 0, 12))
        self.assertEqual(coordinator.social.health_data()[1]['0'], 1_350_000)
        member_social.leave_family(member['actor_id'], request_key='0' * 64)
        self.assertEqual(project(send(family.BUILD_INFO_REQ, struct.pack('>Q', guild))[family.BUILD_INFO_RSP]),
                         (5, 0, 12, 1, 0, 12))

        now[0] += DAY
        coordinator.family.next_review_poll = 0
        maintenance = coordinator.family.poll_replies()
        self.assertEqual(project(next(p[12:] for p in maintenance if struct.unpack_from('>I', p, 4)[0] == family.BUILD_INFO_RSP)),
                         (5, 1, 0, 0, 0, 0))
        queried = send(family.BUILD_INFO_REQ, struct.pack('>Q', guild))
        self.assertEqual(project(queried[family.BUILD_INFO_RSP]), (5, 1, 0, 0, 0, 0))
        before = coordinator.social.family_for(actor)
        now[0] += DAY
        coordinator.family.next_review_poll = 0
        coordinator.family.poll_replies()
        after = coordinator.social.family_for(actor)
        self.assertEqual((before['money'] - after['money'], after['exp'] - before['exp']), (108_000, 96))

        proposed = copy.deepcopy(store.state)
        store._deliver(proposed, Offer('test.prize', 2002063, 3, 'points', 0, flags=0), 1)
        prize_slot = next(item.position for item in proposed.items if item.template_id == 2002063 and item.flags == 0)
        store._commit(proposed)
        coordinator.active[2]._restore()
        self.assertIn(warehouse.INCENTIVE_NOTICE,
                      send(0x3e80, struct.pack('>BBHBHHi', 1, 2, prize_slot, warehouse.INCENTIVE, 23, 3, 989)))
        settings = struct.pack('>BBi', 0, warehouse.COMMISSION_ACTIVITY, 10)
        self.assertEqual(send(warehouse.SET_RATE_REQ, settings)[warehouse.SET_RATE_RSP], bytes(4) + settings)
        self.assertEqual(send(family.BUILD_REQ, b'\x02', 95)[family.BUILD_RSP], bytes(4) + b'\x02')
        self.assertEqual(send(family.QUEST_ACCEPT_REQ, b'\x02\0', 96)[family.QUEST_ACCEPT_RSP], bytes(4))
        _, _, order = coordinator.social.commission_view()
        proposed = copy.deepcopy(store.state)
        amount = quests_by_id()[order[3]]['iRecycleNum'] * 2
        store._deliver(proposed, Offer('test.material', order[4], amount, 'points', 0, 1), 1)
        store._commit(proposed)
        commit = struct.pack('>BBi', 2, 0, 2)
        with patch('family_warehouse.secrets.randbelow', side_effect=[0, 23, 0, 0]) as draw:
            result = send(family.QUEST_COMMIT_REQ, commit, 97)
        self.assertEqual(store.state.achievements['counters']['21086'], 13)
        self.assertEqual([args[0][0] for args in draw.call_args_list], [10, 26, 10, 25])
        self.assertEqual(struct.unpack('>BBII', result[warehouse.INCENTIVE_NOTICE][-10:]),
                         (warehouse.INCENTIVE, 1, 2002063, 1))
        self.assertEqual(store.state.social['warehouse']['families'][f'{guild:016x}']['343'][1]['count'], 2)
        saved = store.path.read_bytes()
        with patch('family_warehouse.secrets.randbelow') as draw:
            replay = send(family.QUEST_COMMIT_REQ, commit, 97)
        draw.assert_not_called()
        self.assertNotIn(warehouse.INCENTIVE_NOTICE, replay)
        self.assertEqual(replay[family.QUEST_COMMIT_RSP], result[family.QUEST_COMMIT_RSP])
        self.assertEqual(store.path.read_bytes(), saved)

        field_row = next(row for row in field_options(role['level'], 0) if row['iRecycleID'] == 0)
        field_source = field_resources()
        field_quest_id = field_row['iAcceptQuestId']
        if not field_quest_id:
            field_quest_id = next(int(qid) for qid, quest in field_source['quests'].items()
                                  if quest['group'] == field_row['iAcceptQuestGroupId'])
        field_quest = field_source['quests'][str(field_quest_id)]
        point = (field_source['entities'][str(field_quest['targets'][0])]['points'][0]['instance_id']
                 if len(field_quest['targets']) == 2 else 0)
        field = dict(family=guild, kind=0, level=0, row=field_row['iQuestID'], quest=field_quest_id,
                     at=now[0], point=point, token='0' * 64)
        proposed = copy.deepcopy(store.state)
        proposed.social['commission']['field'] = field
        store._commit(proposed)
        saved = store.path.read_bytes()
        with patch('family_warehouse.draw_activity_rewards', return_value=()), \
                patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                coordinator.social.advance_field_commission(field, 1)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(store.state.achievements['counters']['21086'], 13)
        self.assertEqual(store.state.social['commission']['field'], field)
        with patch('family_warehouse.draw_activity_rewards', return_value=()):
            coordinator.social.advance_field_commission(field, 1)
        self.assertIsNone(store.state.social['commission']['field'])
        self.assertEqual(store.state.achievements['counters']['21086'], 14)
        updates = coordinator.achievements.sync(force=True)
        self.assertIn(build_requirement_value(21086, 14), updates)
        ready_ids = set()
        for packet in updates:
            if struct.unpack_from('>I', packet, 4)[0] == 0x1d79:
                ready_count, = struct.unpack_from('>i', packet, 12)
                ready_ids.update(struct.unpack_from(f'>{ready_count}I', packet, 16))
        self.assertIn(21086, ready_ids)
        with self.assertRaisesRegex(SocialError, '变更或结束'):
            coordinator.social.advance_field_commission(field, 1)
        self.assertEqual(store.state.achievements['counters']['21086'], 14)

    def test_salary_claim_rolls_back_and_native_contribution_gift_opens(self):
        import achievement_protocol as achievements
        from actor_activity_state import day_start
        from actor_detail_protocol import social_fields
        from native_item_lifetime import activate
        from native_purchase_store import PurchaseError
        from native_social import role_fields
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        c, actor = base.session, role['actor_id']
        mall = c.active[2]
        store = mall.store
        now = [day_start(store.wall_clock()) + 86400 - 1]
        store.wall_clock = lambda: now[0]
        raw = request(family.SALARY_REQ, actor, bytes(4))

        def claim():
            packets = c.handle_request(family.SALARY_REQ, raw)
            replies = {struct.unpack_from('>I', p, 4)[0]: p[12:] for p in packets}
            body = replies[family.SALARY_RSP]
            cpu = CPU(body)
            self.assertEqual(cpu.run(0x38f3320), (0, len(body)))
            level, status = struct.unpack('<ii', cpu.bytes(OUTPUT, 8))
            self.assertEqual(level, role['level'])
            return status, replies

        self.assertLess(claim()[0], 0)
        self.assertEqual(c.handle_request(family.SALARY_REQ, request(family.SALARY_REQ, actor, b'\0\0\0\1')), [])
        self.assertEqual(c.handle_request(family.SALARY_REQ, request(family.SALARY_REQ, actor + 1, bytes(4))), [])
        c.social.join_alliance(actor, 5)
        proposed = copy.deepcopy(store.state)
        store._deliver(proposed, Offer('test.family', 2002063, 1, 'points', 0, 1), 1)
        proposed.wallets.update(bound_silver=150_000, silver=100_000)
        store._commit(proposed)
        guild = c.social.create_family(actor, dict(name='俸禄验证', word='俸', logo=0, npc=0), request_key='a' * 64)['family']
        c.social.donate(10_000, 'b' * 64)
        saved = store.path.read_bytes()
        self.assertLess(claim()[0], 0)
        self.assertEqual(store.path.read_bytes(), saved)
        proposed = copy.deepcopy(store.state)
        proposed.wallets['bound_silver'] = 20_000
        store._commit(proposed)
        saved = store.path.read_bytes()
        with patch.object(store, '_deliver', side_effect=PurchaseError('Bag is full')):
            self.assertLess(claim()[0], 0)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertLess(claim()[0], 0)
        with patch('family_salary_rewards.xiuwei_max', return_value=100):
            self.assertLess(claim()[0], 0)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertNotIn('366', store.state.achievements.get('counters', {}))

        status, packets = claim()
        self.assertEqual(status, 0)
        self.assertEqual(store.state.achievements['counters']['366'], 1)
        sync = c.achievements.sync(force=True)
        self.assertIn(achievements.build_requirement_value(366, 1), sync)
        refreshed = {rid for packet in sync if struct.unpack_from('>I', packet, 4)[0] == 0x1d79
                     for rid in struct.unpack_from(f'>{struct.unpack_from(">i", packet, 12)[0]}I', packet, 16)}
        self.assertIn(366, refreshed)
        completion = c.handle_request(achievements.COMPLETE_REQ,
            request(achievements.COMPLETE_REQ, actor, struct.pack('>I', 502)))[0]
        self.assertEqual(struct.unpack_from('>Ii', completion, 12), (502, 0))
        self.assertEqual(struct.unpack_from('>QQ', packets[0x6cd], 8), (90_000, 10_000))
        self.assertEqual(struct.unpack('>i', packets[family.SELF_CONT_NFY]), (104,))
        self.assertEqual(struct.unpack('>QQ', packets[0x11f6]), (15, 15))
        self.assertEqual(struct.unpack('>Q', packets[0xd39]), (25_200,))
        self.assertTrue(any(item.template_id == 88203 and item.flags == 1 for item in store.state.items))
        after = store.path.read_bytes()
        self.assertLess(claim()[0], 0)
        self.assertEqual(store.path.read_bytes(), after)
        self.assertEqual(store.state.social['salary_contributions'][f"{guild['id']:016x}"], 100)
        cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock)
        self.assertEqual(cold.state.social, store.state.social)
        self.assertEqual(cold.state.wallets['family_salary_charm'], 15)
        self.assertEqual(cold.state.achievements['counters']['366'], 1)
        self.assertIn('502', cold.state.achievements['completed'])

        social = social_fields(role_fields(base.root, role, now=now[0])).family
        data = CPU(social)
        self.assertEqual(data.run(0x3abf920), (0, len(social)))
        self.assertEqual(data.read(OUTPUT + 0x46, 1), 1)

        box = next(item for item in store.state.items if item.template_id == 1000059)
        self.assertEqual((box.count, box.flags), (1, 1))
        c.gifts.randbelow = lambda n: 0
        contents = struct.pack('>BBHBIHHHi', 3, 2, box.position, 0, 0, 1, 0, 0, 77)
        opened = c.handle_request(0x3e80, request(0x3e80, actor, contents))
        receipt = next(packet for packet in opened if struct.unpack_from('>I', packet, 4)[0] == 0x3e81)
        self.assertEqual(struct.unpack_from('>i', receipt, 13)[0], 0)
        self.assertFalse(any(item.template_id == 1000059 for item in store.state.items))
        self.assertEqual(sum(item.count for item in store.state.items if item.template_id == 10701028), 10)
        self.assertEqual(store.state.wallets['shenbing_soul'], 100)
        awarded = {item.template_id: item.flags for item in store.state.items}
        self.assertEqual((awarded[6031038], awarded[20162021]), (1, 1))

        now[0] += 1
        c.family.next_review_poll = 0
        reset = next(p for p in c.family.poll_replies() if struct.unpack_from('>I', p, 4)[0] == 0xda3)
        data = CPU(reset[12:])
        self.assertEqual(data.run(0x3ade570), (0, len(reset)-12))
        self.assertEqual(data.read(OUTPUT + 0xb + 2*0x4d85 + 0x46, 1), 0)
        status, packets = claim()
        self.assertEqual(status, 0)
        self.assertEqual(struct.unpack('>QQ', packets[0x11f6]), (15, 30))
        self.assertEqual(store.state.achievements['counters']['366'], 2)
        higher = copy.deepcopy(store.state)
        higher.social['owned_family']['health'] = 19_800
        higher.wallets['bound_silver'] = 10_000
        store._commit(higher)
        now[0] += 86400
        c.family.next_review_poll = 0
        c.family.poll_replies()
        self.assertEqual(store.state.social['owned_family']['health'], 18_820)
        status, packets = claim()
        self.assertEqual(status, 0)
        self.assertEqual(struct.unpack('>Q', packets[0xd39]), (92_400,))
        counts = {item.template_id: item.flags for item in store.state.items}
        self.assertEqual([counts[template] for template in (88201, 88202, 88203, 2500065)], [1, 1, 1, 1])
        projected = c.social.family_for(actor)
        self.assertEqual((projected['money'], projected['jade']), (65_000, 9))
        self.assertEqual(store.state.achievements['counters']['366'], 3)
        completion = c.handle_request(achievements.COMPLETE_REQ,
            request(achievements.COMPLETE_REQ, actor, struct.pack('>I', 503)))[0]
        self.assertEqual(struct.unpack_from('>Ii', completion, 12), (503, 0))
        saved = store.path.read_bytes()
        self.assertLess(claim()[0], 0)
        self.assertEqual(store.path.read_bytes(), saved)
        cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock)
        self.assertEqual(cold.state.achievements['counters']['366'], 3)
        self.assertIn('503', cold.state.achievements['completed'])

        def use_item(template, quantity, callback):
            source = next(item for item in store.state.items if item.template_id == template)
            contents = struct.pack('>BBHBIHHHi', 3, 2, source.position, 0, 0, quantity, 0, 0, callback)
            packets = c.handle_request(0x3e80, request(0x3e80, actor, contents))
            replies = {struct.unpack_from('>I', p, 4)[0]: p[12:] for p in packets}
            self.assertEqual(struct.unpack_from('>i', replies[0x3e81], 1)[0], 0)
            return replies

        c.gifts.randbelow = lambda n: n - 1 if n == 307 else 0
        use_item(2500065, 1, 78)
        gem_box = next(item for item in store.state.items if item.template_id == 1000675)
        self.assertEqual((gem_box.flags, gem_box.expire_time), (1, now[0] + 259_200))
        with self.assertRaisesRegex(ValueError, 'item_expired'):
            activate(gem_box, gem_box.expire_time)
        pill = next(item for item in store.state.items if item.template_id == 150019)
        self.assertEqual((pill.flags, pill.count), (1, 4))
        packets = use_item(150019, 4, 79)
        self.assertEqual(struct.unpack('>Q', packets[0xd39]), (132_400,))
        use_item(1000675, 1, 80)
        from gift_catalog import reward_grants
        gem_ids = {row['template_id'] for row in reward_grants(c.gifts.catalog['items']['1000675'])}
        self.assertTrue(any(item.template_id in gem_ids and item.flags == 1 for item in store.state.items))
        self.assertFalse(any(item.template_id in (2500065, 150019, 1000675) for item in store.state.items))

    def test_maintenance_and_upgrade_spend_member_funds_once(self):
        from types import SimpleNamespace
        from actor_activity_state import day_start
        from native_family import FamilyService
        from native_role_store import save_roles
        from native_social import NativeSocial, credit_family_funds
        from role_appearance_store import store_path
        from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        c, actor = base.session, role['actor_id']
        store = c.active[2].store
        now = [day_start(store.wall_clock()) + 12 * 3600]
        store.wall_clock = lambda: now[0]
        c.social.join_alliance(actor, 5)
        proposal = copy.deepcopy(store.state)
        store._deliver(proposal, Offer('test.family', 2002063, 1, 'points', 0, 1), 1)
        proposal.wallets['bound_silver'] = 150_000
        store._commit(proposal)
        guild = c.social.create_family(actor, dict(name='维护演武', word='帮', logo=0, npc=0), request_key='a' * 64)['family']

        peer = dict(role, actor_id=actor + 1, name='捐献成员')
        save_roles(base.root / 'offline_roles.json', [role, peer])
        donor = PurchaseStore(store_path(base.root, peer['actor_id']), peer['actor_id'], store.policies,
                              initial_wallets={'silver': 1_480_000}, wall_clock=store.wall_clock)
        emit = lambda *args, **kw: None
        peer_social = NativeSocial(SimpleNamespace(store=donor, actor=peer['actor_id'], nonce='donor'), peer, emit)
        peer_social.join_alliance(peer['actor_id'], 5)
        peer_social.join_family(peer['actor_id'], guild['id'], '')
        c.social.join_list(actor, applicant_ids=[peer['actor_id']], agree=True, request_key='b' * 64)
        peer_social.receive_reviews()
        peer_social.donate(1_460_000, 'c' * 64)
        proposed = copy.deepcopy(donor.state)
        self.assertEqual(credit_family_funds(base.root, peer, proposed.social, 30_000, now=now[0]), 0)
        donor._commit(proposed)
        donor_saved = donor.path.read_bytes()

        raw = request(family.UPGRADE_REQ, actor, bytes(4))

        def send_upgrade():
            packets = c.handle_request(family.UPGRADE_REQ, raw)
            self.assertEqual(struct.unpack_from('>I', packets[0], 4)[0], family.UPGRADE_RSP)
            reply = CPU(packets[0][12:])
            reply.reg.update(rcx=STREAM, rdx=OUTPUT)
            self.assertEqual(reply.run(0x38e83d0), (0, 4))
            return struct.unpack('<i', reply.bytes(OUTPUT, 4))[0], packets[1:]

        def tick():
            c.family.next_review_poll = 0
            return c.family.poll_replies()

        def health_packet(coordinator, rid, totals, change, current, previous):
            raw = request(family.HEALTH_REQ, rid, b'\0')
            packets = coordinator.handle_request(family.HEALTH_REQ, raw)
            body = packets[0][12:]
            self.assertEqual(struct.unpack_from('>I', packets[0], 4)[0], family.HEALTH_RSP)
            cpu = CPU(body)
            self.assertEqual(cpu.run(0x39e4030), (0, len(body)))
            self.assertEqual(struct.unpack('<Qqi', cpu.bytes(OUTPUT, 20)), (guild['id'], sum(totals.values()), len(totals)))
            rows = dict(struct.unpack('<iQ', cpu.bytes(OUTPUT + 20 + 12 * i, 12)) for i in range(len(totals)))
            self.assertEqual(rows, totals)
            self.assertEqual(struct.unpack('<qqq', cpu.bytes(OUTPUT + 0x68, 24)), (change, current, previous))

        def check_snapshot(packet, level, funds, exp, jade):
            self.assertEqual(struct.unpack_from('>I', packet, 4)[0], family.SIMPLE_RSP)
            snapshot = CPU(packet[20:])
            self.assertEqual(snapshot.run(0x39ce880), (0, len(packet) - 20))
            self.assertEqual((snapshot.read(OUTPUT + 8, 4), snapshot.read(OUTPUT + 0x45, 8),
                              snapshot.read(OUTPUT + 0x28, 8), snapshot.read(OUTPUT + 0x2b5, 4)),
                             (level, funds, exp, jade))

        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in tick()],
                         [0xda3, family.BADGE_DISPLAY_NFY])
        self.assertEqual(tick(), [])
        self.assertLess(send_upgrade()[0], 0)
        self.assertEqual(c.handle_request(family.UPGRADE_REQ, request(family.UPGRADE_REQ, actor, b'\0\0\0\1')), [])
        ordinary = FamilyService(peer['actor_id'], emit, peer_social)
        rejected = ordinary.handle_request(family.UPGRADE_REQ, request(family.UPGRADE_REQ, peer['actor_id'], bytes(4)))
        self.assertLess(struct.unpack_from('>i', rejected[0], 12)[0], 0)
        health_packet(c, actor, {4: 30_000, 5: 2_190_000}, -240, 10_000, 10_000)
        health_packet(ordinary, peer['actor_id'], {4: 30_000, 5: 2_190_000}, -240, 10_000, 10_000)
        self.assertEqual(c.handle_request(family.HEALTH_REQ, request(family.HEALTH_REQ, actor, b'\1')), [])

        now[0] += 86400
        check_snapshot(tick()[0], 1, 2_120_000, 80, 50)
        health_packet(c, actor, {}, -284, 9_760, 10_000)
        self.assertLess(send_upgrade()[0], 0)
        before = store.path.read_bytes()
        self.assertEqual(tick(), [])
        self.assertEqual(store.path.read_bytes(), before)

        now[0] += 86400
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(tick(), [])
        self.assertEqual(store.path.read_bytes(), before)
        check_snapshot(tick()[0], 1, 2_020_000, 160, 100)
        health_packet(c, actor, {}, -284, 9_476, 9_760)
        before = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertLess(send_upgrade()[0], 0)
        self.assertEqual(store.path.read_bytes(), before)
        status, updates = send_upgrade()
        self.assertEqual(status, 0)
        check_snapshot(updates[0], 2, 20_000, 160, 100)
        after = store.path.read_bytes()
        self.assertEqual(send_upgrade()[0], 0)
        self.assertEqual(store.path.read_bytes(), after)
        self.assertEqual(donor.path.read_bytes(), donor_saved)
        ledger = store.state.social['family_economy']
        self.assertEqual((ledger['member_spent'], ledger['building_exp'], ledger['tech_exp']), (2_200_000, 500, 200))
        cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock)
        cold_social = NativeSocial(SimpleNamespace(store=cold, actor=actor, nonce='cold'), role, emit)
        self.assertIsNone(cold_social.maintain_family())
        self.assertEqual(cold_social.family_for(actor)['money'], 20_000)

        peer_social.leave_family(peer['actor_id'], request_key='d' * 64)
        now[0] += 3 * 86400
        check_snapshot(tick()[0], 2, 20_000, 0, 100)
        self.assertEqual(c.social.family_for(actor)['treasury'], 730_000)
        self.assertEqual(store.state.social['family_economy']['day'], day_start(now[0]))

        funded = copy.deepcopy(store.state)
        funded.wallets['silver'] = 20_000_000
        store._commit(funded)
        c.social.donate(20_000_000, 'e' * 64)
        health_packet(c, actor, {5: 30_000_000}, 315, 9_192, 9_476)
        now[0] += 86400
        tick()
        health_packet(c, actor, {}, -284, 9_507, 9_192)

        funded = copy.deepcopy(store.state)
        funded.social['owned_family']['tech'] = {key: [2, 0, 0] for key in ('1', '2', '21')}
        funded.social['commission']['projects']['5'] = [0, 1, 0]
        money = c.social.family_for(actor)['money']
        self.assertEqual(credit_family_funds(base.root, role, funded.social, 40_000, now=now[0]), 0)
        store._commit(funded)
        self.assertEqual(c.social.family_for(actor)['money']-money, 40_800)
        self.assertEqual(c.social.health_data()[1]['4'], 40_800)
        before = copy.deepcopy(store.state.social)
        now[0] += 86400
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(tick(), [])
        self.assertEqual(store.state.social, before)
        packets = tick()
        self.assertTrue(packets)
        after = store.state.social
        self.assertEqual(after['owned_family']['exp']-before['owned_family']['exp'], 163)
        self.assertEqual(after['owned_family']['jade']-before['owned_family']['jade'], 54)
        self.assertEqual(after['commission']['projects']['5'], [0, 1, 216])
        self.assertEqual(after['family_economy']['building_exp']-before['family_economy']['building_exp'], 216)
        self.assertEqual(after['family_economy']['tech_exp']-before['family_economy']['tech_exp'], 216)
        self.assertEqual(tick(), [])

    def test_donation_refreshes_wallet_and_native_guild_counters(self):
        from actor_activity_state import day_start
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        c = base.session
        actor = role['actor_id']
        mall = c.active[2]
        store = mall.store
        now = [day_start(store.wall_clock()) + 86400 - 1]
        store.wall_clock = lambda: now[0]
        c.social.join_alliance(actor, 5)
        proposal = copy.deepcopy(store.state)
        store._deliver(proposal, Offer('test.family', 2002063, 1, 'points', 0, 1), 1)
        proposal.wallets.update(bound_silver=200_000, silver=21_000_000)
        store._commit(proposal)
        c.social.create_family(actor, dict(name='测试帮派', word='帮', logo=0, npc=0), request_key='a' * 64)
        bound = store.state.wallets['bound_silver']

        def ask(mid, body, flow=87):
            raw = bytearray(request(mid, actor, body))
            struct.pack_into('>I', raw, 12, flow)
            return {struct.unpack_from('>I', p, 4)[0]: p[12:]
                    for p in c.handle_request(mid, bytes(raw))}

        def donate(amount, flow=87):
            return ask(family.DONATE_REQ, struct.pack('>Q', amount), flow)

        def decode(body, procedure):
            cpu = CPU(body)
            self.assertEqual(cpu.run(procedure), (0, len(body)))
            return cpu

        old = store.path.read_bytes()
        self.assertEqual(ask(family.DAY_DONATE_REQ, bytes(4)), {family.DAY_DONATE_RSP: bytes(4)})
        self.assertEqual(ask(family.DAY_DONATE_REQ, bytes(3) + b'\1'), {})
        self.assertEqual(ask(family.DONATE_REQ, bytes(9)), {})
        self.assertEqual(c.handle_request(family.DONATE_REQ, request(family.DONATE_REQ, actor + 1, bytes(8))), [])
        self.assertLess(struct.unpack_from('>i', donate(9_999)[family.DONATE_RSP])[0], 0)
        self.assertEqual(store.path.read_bytes(), old)

        first = donate(600_000)
        result = decode(first[family.DONATE_RSP], 0x39ac8f0)
        self.assertEqual(struct.unpack('<iiQ', result.bytes(OUTPUT, 16)), (0, 230, 600_000))
        self.assertEqual(struct.unpack('>i', first[family.DAY_DONATE_RSP]), (300_000,))
        self.assertEqual(struct.unpack('>i', first[family.SELF_CONT_NFY]), (230,))
        self.assertEqual(struct.unpack_from('>QQ', first[0x6cd], 8), (20_400_000, bound))
        saved = store.path.read_bytes()
        self.assertEqual(donate(600_000)[family.DONATE_RSP], first[family.DONATE_RSP])
        self.assertEqual(store.path.read_bytes(), saved)

        simple = ask(family.SIMPLE_REQ, bytes(4))[family.SIMPLE_RSP][8:]
        view = decode(simple, 0x39ce880)
        self.assertEqual((view.read(OUTPUT + 0x45, 8), view.read(OUTPUT + 0x2b9, 8)), (900_000, 300_000))
        initial = c.family.initial()[0][12:]
        view = decode(initial, 0x39ca6a0)
        self.assertEqual((view.read(OUTPUT + 0x65, 8), view.read(OUTPUT + 0x20264, 8)), (900_000, 300_000))
        self.assertEqual((view.read(OUTPUT + 0x2e2 + 0xf, 4), view.read(OUTPUT + 0x2e2 + 0x26, 8)), (230, 600_000))
        self.assertEqual(ask(family.SELF_CONT_REQ, b'\0')[family.SELF_CONT_RSP], struct.pack('>i', 230))

        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertLess(struct.unpack_from('>i', donate(19_400_000, 88)[family.DONATE_RSP])[0], 0)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(struct.unpack_from('>i', donate(19_400_000, 88)[family.DONATE_RSP])[0], 0)
        self.assertLess(struct.unpack_from('>i', donate(10_000, 89)[family.DONATE_RSP])[0], 0)
        cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock)
        self.assertEqual(cold.state.social, store.state.social)
        self.assertEqual(cold.state.wallets['silver'], 1_000_000)

        now[0] += 1
        saved = store.path.read_bytes()
        self.assertEqual(ask(family.DAY_DONATE_REQ, bytes(4)), {family.DAY_DONATE_RSP: bytes(4)})
        self.assertEqual(struct.unpack_from('>i', donate(600_000)[family.DONATE_RSP])[0], 0)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertLess(struct.unpack_from('>i', donate(1_000_001, 90)[family.DONATE_RSP])[0], 0)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(struct.unpack('>iiQ', donate(10_000, 90)[family.DONATE_RSP]), (0, 4, 10_000))
        # A new login may reuse the wire sequence, while the day and total stay authoritative.
        mall.nonce = 'different-login'
        self.assertEqual(struct.unpack('>iiQ', donate(10_000, 90)[family.DONATE_RSP]), (0, 4, 10_000))
        self.assertEqual(struct.unpack('>i', ask(family.DAY_DONATE_REQ, bytes(4))[family.DAY_DONATE_RSP]), (10_000,))
        self.assertCountEqual((row['action'] for row in store.state.social['operations'].values()), ('create', 'donate'))

    def test_normal_session_routes_queries_and_rejects_changes_without_save_writes(self):
        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, initial, _ = base.enter_world()
        c = base.session
        actor = role['actor_id']
        self.assertEqual(sum(int.from_bytes(p[4:8], 'big') == alliance.CHOOSE_RESPONSE for p in initial), 1)
        store = c.active[2].store
        before = store.path.read_bytes()
        queries = (
            (family.LIST_REQ, struct.pack('>iii', 0, 10, 0), family.LIST_RSP),
            (family.FUZZY_REQ, cs(b'') + b'\0', family.FUZZY_RSP),
            (family.SIMPLE_REQ, bytes(4), family.SIMPLE_RSP),
            (family.MEMBER_REQ, bytes(4), family.MEMBER_RSP),
            (family.CREATE_REQ, bytes(8) + cs(b'test') + bytes(4) + cs(b''), family.CREATE_RSP),
            (alliance.INFO_REQUEST, b'\5', alliance.INFO_RESPONSE),
            (alliance.STATUS_REQUEST, b'\6', alliance.STATUS_RESPONSE),
            (alliance.CHOOSE_REQUEST, bytes(4), alliance.CHOOSE_RESPONSE),
            (alliance.LEAVE_REQUEST, bytes(4), alliance.LEAVE_RESPONSE),
        )
        for mid, body, expected in queries:
            with self.subTest(mid=hex(mid)):
                packets = c.handle_request(mid, request(mid, actor, body))
                self.assertTrue(packets)
                self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), expected)
                for packet in packets:
                    self.assertEqual(int.from_bytes(packet[:4], 'big'), len(packet))
                if mid in (family.CREATE_REQ, alliance.JOIN_REQUEST, alliance.LEAVE_REQUEST):
                    self.assertLess(int.from_bytes(packets[0][12:16], 'big', signed=True), 0)
                self.assertEqual(store.path.read_bytes(), before)
                self.assertEqual(c.handle_request(mid, request(mid, actor + 1, body)), [])
        c.clear_role()
        self.assertIsNone(c.family)
        self.assertIsNone(c.alliance)

    def test_divination_confirm_create_and_cold_login_keep_one_membership(self):
        from static.test_native_mall import request as mall_order

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        c = base.session
        actor = role['actor_id']
        mall = c.active[2]
        raw = request(alliance.DIVINATION_REQUEST, actor, b'\0')
        packets = c.handle_request(alliance.DIVINATION_REQUEST, raw)
        self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), alliance.DIVINATION_RESPONSE)
        choice = packets[0][-1]
        self.assertIn(choice, (5, 6))
        saved = mall.store.path.read_bytes()
        self.assertEqual(c.handle_request(alliance.DIVINATION_REQUEST, raw)[0], packets[0])
        self.assertEqual(mall.store.path.read_bytes(), saved)
        join = request(alliance.JOIN_REQUEST, actor, b'\1')
        joined = c.handle_request(alliance.JOIN_REQUEST, join)
        self.assertEqual(struct.unpack('>iBB', joined[0][12:]), (0, 1, choice))
        self.assertIn(0xda3, [int.from_bytes(p[4:8], 'big') for p in joined])
        self.assertEqual(mall.store.state.social['alliance_id'], choice)
        self.assertEqual(mall.store.state.social['family_id'], 0)
        proposed = copy.deepcopy(mall.store.state)
        proposed.wallets['bound_silver'] = 150000
        mall.store._commit(proposed)
        mall._restore()
        body = bytes(8) + cs('九华同盟'.encode()) + struct.pack('>i', 1) + cs('盟'.encode())
        create = request(family.CREATE_REQ, actor, body)
        before = mall.store.path.read_bytes()
        rejected = c.handle_request(family.CREATE_REQ, create)
        self.assertLess(int.from_bytes(rejected[0][12:16], 'big', signed=True), 0)
        self.assertEqual(mall.store.path.read_bytes(), before)
        points = mall.store.state.wallets['points']
        purchase = c.handle_request(0x3a6b, mall_order([(2855, 2, 6000, 0)], tick=701, actor=actor))
        reply = next(packet for packet in purchase if int.from_bytes(packet[4:8], 'big') == 0x3a6c)
        self.assertEqual(reply[12:16], bytes(4))
        tokens = [item for item in mall.store.state.items if item.template_id == 2002063]
        self.assertEqual(sum(item.count for item in tokens), 2)
        self.assertTrue(all(item.flags & 1 for item in tokens))
        self.assertEqual(mall.store.state.wallets['points'], points - 6000)
        before = mall.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated family create failure')):
            rejected = c.handle_request(family.CREATE_REQ, create)
        self.assertLess(int.from_bytes(rejected[0][12:16], 'big', signed=True), 0)
        self.assertEqual(mall.store.path.read_bytes(), before)
        packets = c.handle_request(family.CREATE_REQ, create)
        success = next(p for p in packets if int.from_bytes(p[4:8], 'big') == family.CREATE_RSP)
        self.assertEqual(int.from_bytes(success[12:16], 'big'), 0)
        self.assertIn(family.INFO_NFY, [int.from_bytes(p[4:8], 'big') for p in packets])
        self.assertEqual(mall.store.state.wallets['bound_silver'], 0)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == 2002063), 1)
        family_id = mall.store.state.social['family_id']
        self.assertNotEqual(family_id, 0)
        saved = mall.store.path.read_bytes()
        c.handle_request(family.CREATE_REQ, create)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        cold = PurchaseStore(mall.store.path, actor, mall.store.policies)
        self.assertEqual(cold.state.social, mall.store.state.social)
        callback=struct.pack('<ii',4,0)
        names=c.handle_request(0x5368,request(0x5368,actor,struct.pack('>iQi',1,actor,8)+callback))
        self.assertEqual(int.from_bytes(names[0][4:8],'big'),0x5369)
        self.assertIn(role['name'].encode('utf-8'),names[0])
        self.assertTrue(names[0].endswith(callback))
        listed = decode_login_response(c.roles.role_list())['roles'][0]
        self.assertEqual((listed['alliance_id'], listed['family_id'], listed['family_name']),
                         (choice, family_id, '九华同盟'.encode()))
        base.session = base.fresh()
        base.login(base.session)
        base.select(base.session, role)
        self.assertEqual(base.session.social.membership(actor)['alliance_id'], choice)
        self.assertEqual(base.session.social.family_for(actor)['id'], family_id)
        self.assertTrue(base.session.family.initial())

    def test_mall_family_rename_token_changes_only_confirmed_name_and_preserves_history(self):
        from native_role_store import save_roles
        from static.mall.emulate_empty_actor import CPU
        from static.test_native_mall import request as mall_order
        import family_drunk_mail_protocol as mail

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        leader = base.session
        member = dict(role, actor_id=role['actor_id']+1, name='改名见证人')
        save_roles(base.root/'offline_roles.json', [role, member])
        base.terrain = type(base.terrain)()
        peer = base.fresh()
        base.login(peer)
        base.select(peer, member)
        actor, other = role['actor_id'], member['actor_id']
        store, peer_store = leader.active[2].store, peer.active[2].store
        now = int(store.wall_clock())
        store.wall_clock = peer_store.wall_clock = lambda: now

        def send(session, owner, mid, seq, body):
            return session.handle_request(mid, struct.pack('>IIQQI', 28+len(body), mid, seq, owner, mid)+body)

        def replies(packets, mid):
            return next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == mid)

        def rename(session, owner, name, seq, *, ok):
            query = cs(name.encode())
            self.assertEqual(CPU(query).run(0x393f530), (0, len(query)))
            packets = send(session, owner, family.RENAME_REQ, seq, query)
            body = replies(packets, family.RENAME_RSP)[12:]
            self.assertEqual(CPU(body).run(0x39d21a0), (0, len(body)))
            self.assertEqual(struct.unpack_from('>i', body)[0], 0 if ok else family.LOCAL_REJECT)
            return packets

        def names(session, owner, seq, last, prior, original):
            query = struct.pack('>iQQ', 2, guild, 0)
            self.assertEqual(CPU(query).run(0x39d2450), (0, len(query)))
            packets = send(session, owner, family.USED_NAMES_REQ, seq, query)
            body = replies(packets, family.USED_NAMES_RSP)[12:]
            self.assertEqual(CPU(body).run(0x39d2770), (0, len(body)))
            expected = struct.pack('>iQii', 1, guild, last, len(prior))
            self.assertEqual(body, expected + b''.join(cs(name.encode()) for name in (*prior, original)))

        def buy(session, owner, sku, count, currency, seq):
            packet = mall_order([(sku, count, 28800*count, currency)], tick=seq, actor=owner)
            self.assertEqual(replies(session.handle_request(0x3a6b, packet), 0x3a6c)[12:16], bytes(4))

        def events(session, owner, seq, cursor, capacity):
            query = struct.pack('>Biii', 0, cursor, 0, capacity)
            self.assertEqual(CPU(query).run(0x391d1f0), (0, len(query)))
            packets = send(session, owner, family.EVENT_LIST_REQ, seq, query)
            body = replies(packets, family.EVENT_LIST_RSP)[12:]
            self.assertEqual(CPU(body).run(0x39d69d0), (0, len(body)))
            return body

        def tokens(state):
            return sum(item.count for item in state.items if item.template_id == 2490107)

        leader.social.join_alliance(actor, 5)
        peer.social.join_alliance(other, 5)
        proposed = copy.deepcopy(store.state)
        store._deliver(proposed, Offer('test.rename.family', 2002063, 1, 'points', 0, 1), 1)
        proposed.wallets['bound_silver'] = 150000
        store._commit(proposed)
        original, first, second, third, fourth = ('初到九华', '九华青山', '远岫长云', '烟雨长川', '山海同心')
        guild = leader.social.create_family(actor, dict(name=original, word='华', logo=1),
                                            request_key='a'*64)['family']['id']
        peer.social.join_family(other, guild, '')
        leader.social.join_list(actor, applicant_ids=[other], agree=True, request_key='b'*64)
        peer.social.receive_reviews()
        leader.family.initial()
        peer.family.initial()
        names(peer, other, 811, 0, (), original)
        saved = store.path.read_bytes()
        rename(leader, actor, first, 812, ok=False)
        self.assertEqual(store.path.read_bytes(), saved)

        buy(leader, actor, 1494, 1, 0, 813)
        buy(peer, other, 1495, 4, 1, 814)
        balance = dict(store.state.wallets)
        saved = store.path.read_bytes()
        peer_saved = peer_store.path.read_bytes()
        rename(peer, other, first, 815, ok=False)
        self.assertEqual(peer_store.path.read_bytes(), peer_saved)
        self.assertEqual(send(leader, other, family.RENAME_REQ, 816, cs(first.encode())), [])
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated rename write failure')):
            rename(leader, actor, first, 817, ok=False)
        self.assertEqual(store.path.read_bytes(), saved)
        packets = rename(leader, actor, first, 817, ok=True)
        self.assertIn(first.encode(), replies(packets, family.INFO_NFY))
        self.assertEqual((tokens(store.state), store.state.wallets), (0, balance))
        saved = store.path.read_bytes()
        rename(leader, actor, first, 817, ok=True)
        self.assertEqual(store.path.read_bytes(), saved)
        names(peer, other, 818, now, (), original)
        self.assertIn(first.encode(), replies(peer.family._activity_sync(), family.INFO_NFY))

        message, = [row for row in peer.social.gift_inbox(now) if row.get('family_rename')]
        self.assertIn(mail.new_mail(), peer.family_drunk.mailbox.poll_gift_mail())
        mail_index = send(peer, other, mail.LIST_REQ, 819, bytes(20))
        self.assertIn(struct.pack('>Q', message['id']), replies(mail_index, mail.LIST_RSP))
        contents = send(peer, other, mail.READ_REQ, 820, struct.pack('>iQQ', 1, 0, message['id']))
        self.assertIn(f'帮派名称从【{original}】修改为【{first}】。'.encode(), replies(contents, mail.READ_RSP))
        self.assertEqual(next(row for row in peer.social.gift_inbox(now) if row['id']==message['id'])['read_at'], now)

        send(leader, actor, family.TRANSFER_LEADER_REQ, 821, struct.pack('>Q', other))
        self.assertEqual(peer.social.family_for(other)['leader'], other)
        now += 15*86400 - 1
        peer_saved = peer_store.path.read_bytes()
        rename(peer, other, second, 822, ok=False)
        self.assertEqual(peer_store.path.read_bytes(), peer_saved)
        now += 1
        rename(peer, other, original, 823, ok=False)
        self.assertEqual(peer_store.path.read_bytes(), peer_saved)
        rename(peer, other, second, 824, ok=True)
        now += 15*86400
        rename(peer, other, third, 825, ok=True)
        now += 15*86400
        rename(peer, other, fourth, 826, ok=True)
        self.assertEqual(tokens(peer_store.state), 1)
        names(peer, other, 827, now, (third, second), original)
        now += 15*86400
        peer_saved = peer_store.path.read_bytes()
        rename(peer, other, first, 828, ok=False)
        self.assertEqual(peer_store.path.read_bytes(), peer_saved)

        cold = base.fresh()
        base.login(cold)
        base.select(cold, member)
        self.assertEqual(cold.social.family_for(other)['name'], fourth)
        names(cold, other, 829, now-15*86400, (third, second), original)
        mailed = next(row for row in cold.social.gift_inbox(now) if row['id']==message['id'])
        self.assertTrue(mailed['read_at'])
        body = events(cold, other, 830, 0, 2)
        first_at = now-60*86400
        expected = struct.pack('>iBiii', 0, 0, 2, 0, 2)
        expected += struct.pack('>ii', 32, first_at) + cs(original.encode()) + cs(first.encode())
        expected += struct.pack('>ii', 32, first_at+15*86400) + cs(first.encode()) + cs(second.encode())
        self.assertEqual(body, expected)
        self.assertIn(fourth.encode(), events(cold, other, 831, 2, 100))
        self.assertEqual(events(cold, other, 832, 4, 100), struct.pack('>iBiii', 0, 0, 4, 0, 0))

        send(leader, actor, family.LEAVE_REQ, 833, bytes(4))
        self.assertEqual(leader.social.membership(actor)['family_id'], 0)
        saved = store.path.read_bytes()
        create_body = bytes(8) + cs(original.encode()) + struct.pack('>i', 1) + cs(b'')
        failure = send(leader, actor, family.CREATE_REQ, 834, create_body)
        self.assertLess(struct.unpack_from('>i', replies(failure, family.CREATE_RSP), 12)[0], 0)
        self.assertIn('该帮派名称已使用过'.encode(), b''.join(failure))
        self.assertEqual(store.path.read_bytes(), saved)

    def test_leadership_transfer_reaches_two_selected_sessions_and_cold_login(self):
        from native_role_store import save_roles

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        leader = base.session
        successor = dict(role, actor_id=role['actor_id']+1, name='接任帮主')
        save_roles(base.root/'offline_roles.json', [role, successor])
        base.terrain = type(base.terrain)()
        peer = base.fresh()
        base.login(peer)
        base.select(peer, successor)
        actor, target = role['actor_id'], successor['actor_id']
        leader.social.join_alliance(actor, 5)
        peer.social.join_alliance(target, 5)
        store = leader.active[2].store
        draft = copy.deepcopy(store.state)
        store._deliver(draft, Offer('test.leadership', 2002063, 1, 'points', 0, 1), 1)
        draft.wallets['bound_silver'] = 150000
        store._commit(draft)
        guild = leader.social.create_family(actor, dict(name='天涯帮派', word='涯', logo=1, npc=0),
                                            request_key='a'*64)['family']['id']
        peer.social.join_family(target, guild, '')
        leader.social.join_list(actor, applicant_ids=[target], agree=True, request_key='b'*64)
        peer.social.receive_reviews()
        leader.family.initial()
        peer.handle_request(0xd47, request(0xd47, target, struct.pack('>III', role['map_id'], 0, 0)))

        mid = family.TRANSFER_LEADER_REQ
        packets = leader.handle_request(mid, request(mid, actor, struct.pack('>Q', target)))
        self.assertEqual(packets[0], family.build_transfer_leader_result())
        peer.family.next_review_poll = 0
        live = peer.poll_replies()
        for replies in (packets, live):
            mids = [int.from_bytes(p[4:8], 'big') for p in replies]
            self.assertIn(family.INFO_NFY, mids)
            self.assertIn(0xda3, mids)
        self.assertEqual(peer.role_social_fields(successor)['family_duty'], 1)
        self.assertEqual(leader.role_social_fields(role)['family_duty'], 10)
        cold = base.fresh()
        base.login(cold)
        base.select(cold, successor)
        self.assertEqual(cold.social.family_for(target)['leader'], target)
        listed = {row['actor_id']: row for row in decode_login_response(cold.roles.role_list())['roles']}
        for player in (actor, target):
            self.assertEqual(listed[player]['family_id'], guild)
            self.assertEqual(listed[player]['family_leader_name'], successor['name'].encode())

    def test_free_war_synchronizes_two_selected_guilds_and_native_queries(self):
        import family_free_war as war
        from actor_activity_state import DAY
        from native_role_store import save_roles
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        first = base.session
        opponent = dict(role, actor_id=role['actor_id']+1, name='宣战对手')
        save_roles(base.root/'offline_roles.json', [role, opponent])
        base.terrain = type(base.terrain)()
        base.terrain.deactivate = lambda: None
        second = base.fresh()
        base.login(second)
        base.select(second, opponent)
        now = [1800000000]

        def send(session, mid, body):
            return session.handle_request(mid, request(mid, session.role['actor_id'], body))

        guilds = []
        for i, session in enumerate((first, second)):
            actor = session.role['actor_id']
            store = session.active[2].store
            store.wall_clock = lambda: now[0]
            session.social.join_alliance(actor, 5+i)
            draft = copy.deepcopy(store.state)
            store._deliver(draft, Offer('test.free_war', 2002063, 1, 'points', 0, 1), 1)
            draft.wallets['bound_silver'] = 150000
            store._commit(draft)
            guilds.append(session.social.create_family(actor, dict(name=f'演武{i}', word='', logo=1, npc=0),
                                                       request_key='a'*64)['family']['id'])
            draft = copy.deepcopy(store.state)
            draft.social['owned_family'].update(level=5, money=10_000_000)
            store._commit(draft)
        send(second, 0xd47, struct.pack('>III', role['map_id'], 0, 0))
        now[0] += DAY
        body = struct.pack('>QB3i', guilds[1], 1, role['map_id'], 0, 0)
        packets = send(first, war.DECLARE_REQ, body)
        self.assertEqual(packets[0], war.build_result(war.DECLARE_REQ))
        second.family.next_review_poll = 0
        peer = second.poll_replies()
        self.assertTrue(any(int.from_bytes(packet[4:8], 'big') == war.INFO_NFY for packet in peer))
        for i, session in enumerate((first, second)):
            packet, = send(session, war.INFO_REQ, b'\0')
            self.assertEqual(int.from_bytes(packet[4:8], 'big'), war.INFO_RSP)
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(0x39debf0), (0, len(packet)-12))
            self.assertEqual(cpu.read(OUTPUT, 1), 1 if i == 0 else 0)
            records = session.social.family_free_war_view()[i]
            self.assertEqual(records[0][1]['id'], guilds[1-i])
            self.assertEqual(records[0][2]['maps'], [role['map_id']])

    def test_friendship_inquiry_survives_offline_guild_and_refreshes_both_native_sessions(self):
        import family_friendship as friends
        from native_role_store import save_roles
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        first = base.session
        peer_role = dict(role, actor_id=role['actor_id']+1, name='友帮帮主')
        save_roles(base.root/'offline_roles.json', [role, peer_role])
        names = ['发起友帮', '应答友帮']
        now = 1800000000

        def select_peer():
            base.terrain = type(base.terrain)()
            base.terrain.deactivate = lambda: None
            peer = base.fresh()
            base.login(peer)
            base.select(peer, peer_role)
            peer.active[2].store.wall_clock = lambda: now
            return peer

        def send(session, mid, body):
            return session.handle_request(mid, request(mid, session.role['actor_id'], body))

        def decode(packet, mid, address):
            self.assertEqual(int.from_bytes(packet[4:8], 'big'), mid)
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(address), (0, len(packet)-12))
            return cpu

        second = select_peer()
        guilds = []
        for i, session in enumerate((first, second)):
            actor = session.role['actor_id']
            store = session.active[2].store
            store.wall_clock = lambda: now
            session.social.join_alliance(actor, 5+i)
            draft = copy.deepcopy(store.state)
            store._deliver(draft, Offer('test.friendship', 2002063, 1, 'points', 0, 1), 1)
            draft.wallets['bound_silver'] = 150000
            store._commit(draft)
            guilds.append(session.social.create_family(actor, dict(name=names[i], word=chr(0x4e00+i), logo=1, npc=0),
                                                       request_key='a'*64)['family']['id'])
        second.clear_role()
        add = family.cs(names[1].encode())
        self.assertEqual(CPU(add).run(0x393f530), (0, len(add)))
        self.assertEqual(send(first, friends.ADD_REQ, add), [friends.build_reply(friends.ADD_REQ)])
        packet, = send(first, friends.INFO_REQ, b'\0')
        self.assertEqual(decode(packet, friends.INFO_RSP, 0x39df380).read(OUTPUT, 1), 0)

        second = select_peer()
        loaded = send(second, 0xd47, struct.pack('>III', role['map_id'], 0, 0))
        popup, = (packet for packet in loaded if int.from_bytes(packet[4:8], 'big') == friends.INQUIRY)
        native = decode(popup, friends.INQUIRY, 0x391e890)
        self.assertEqual(native.read(OUTPUT, 8), guilds[0])
        self.assertEqual(native.bytes(OUTPUT+8, len(names[0].encode())+1), names[0].encode()+b'\0')
        answer = struct.pack('>QB', guilds[0], 1)
        self.assertEqual(CPU(answer).run(0x38f5b80), (0, 9))
        answer_packets = send(second, friends.ANSWER_REQ, answer)
        status = decode(answer_packets[0], friends.RESULT_NFY, 0x393b490)
        self.assertEqual((status.read(OUTPUT, 1), status.read(OUTPUT+1, 4)), (1, 0))
        self.assertTrue(any(int.from_bytes(packet[4:8], 'big') == friends.INFO_NFY for packet in answer_packets))

        first.family.next_review_poll = 0
        result = first.poll_replies()
        notify, = (packet for packet in result if int.from_bytes(packet[4:8], 'big') == friends.INFO_NFY)
        self.assertEqual(decode(notify, friends.INFO_NFY, 0x39df380).read(OUTPUT+1, 8), guilds[1])
        for session, other in ((first, guilds[1]), (second, guilds[0])):
            packet, = send(session, friends.INFO_REQ, b'\0')
            native = decode(packet, friends.INFO_RSP, 0x39df380)
            self.assertEqual((native.read(OUTPUT, 1), native.read(OUTPUT+1, 8)), (1, other))
        self.assertEqual(send(second, friends.REMOVE_REQ, struct.pack('>Q', guilds[0]))[0],
                         friends.build_reply(friends.REMOVE_REQ))
        first.family.next_review_poll = 0
        self.assertIn(friends.build_info((), notify=True), first.poll_replies())
        self.assertEqual(send(first, friends.INFO_REQ, b'\0'), [friends.build_info(())])

    def test_invitation_survives_offline_target_and_joins_through_native_session(self):
        from native_role_store import save_roles

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role, _, _ = base.enter_world()
        leader = base.session
        recruit = dict(role, actor_id=role['actor_id']+1, name='帮派受邀人')
        save_roles(base.root/'offline_roles.json', [role, recruit])
        actor, target = role['actor_id'], recruit['actor_id']
        clock = 1800000000

        def select_recruit():
            base.terrain = type(base.terrain)()
            base.terrain.deactivate = lambda: None
            session = base.fresh()
            base.login(session)
            base.select(session, recruit)
            session.active[2].store.wall_clock = lambda: clock
            return session

        def send(session, mid, body):
            return session.handle_request(mid, request(mid, session.role['actor_id'], body))

        peer = select_recruit()
        peer.social.join_alliance(target, 5)
        peer.clear_role()
        store = leader.active[2].store
        store.wall_clock = lambda: clock
        leader.social.join_alliance(actor, 5)
        draft = copy.deepcopy(store.state)
        store._deliver(draft, Offer('test.invite', 2002063, 1, 'points', 0, 1), 1)
        draft.wallets['bound_silver'] = 150000
        store._commit(draft)
        name = '邀请演武帮'
        guild = leader.social.create_family(actor, dict(name=name, word='邀', logo=1, npc=0),
                                            request_key='a'*64)['family']['id']
        leader.family.initial()
        mid = family.INVITE_REQ
        self.assertEqual(send(leader, mid, struct.pack('>iQ', 1, target)), [family.build_invite_reply(mid)])

        peer = select_recruit()
        loaded = send(peer, 0xd47, struct.pack('>III', role['map_id'], 0, 0))
        self.assertIn(family.build_invite_notice(actor, role['name'], guild, name), loaded)
        self.assertEqual(peer.role_social_fields(recruit)['family_id'], 0)
        mid = family.ANSWER_INVITE_REQ
        joined = send(peer, mid, struct.pack('>BQQ', 1, actor, guild))
        self.assertEqual(joined[0], family.build_invite_reply(mid))
        self.assertIn(family.INFO_NFY, [int.from_bytes(packet[4:8], 'big') for packet in joined])
        self.assertIn(0xda3, [int.from_bytes(packet[4:8], 'big') for packet in joined])
        leader.family.next_review_poll = 0
        results = leader.poll_replies()
        self.assertIn(family.build_invite_result(target, recruit['name'], True), results)
        self.assertIn(family.MEMBER_JOIN_NFY, [int.from_bytes(packet[4:8], 'big') for packet in results])

        cold = select_recruit()
        family_view = cold.social.family_for(target)
        self.assertEqual(family_view['id'], guild)
        self.assertCountEqual([member['id'] for member in family_view['members']], [actor, target])
        listed = {row['actor_id']: row for row in decode_login_response(cold.roles.role_list())['roles']}
        self.assertEqual((listed[target]['family_id'], listed[target]['family_name']), (guild, name.encode()))

    def test_kicked_member_leaves_loaded_or_pending_guild_home(self):
        from build_scene_probe import decode_scene
        from native_family import HOME_MAP, active_home
        from native_role_store import save_roles

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        base.terrain.deactivate = lambda: None
        role, _, _ = base.enter_world()
        leader = base.session
        recruit = dict(role, actor_id=role['actor_id']+1, name='驻地成员')
        save_roles(base.root/'offline_roles.json', [role, recruit])
        base.terrain = type(base.terrain)()
        base.terrain.deactivate = lambda: None
        peer = base.fresh()
        base.login(peer)
        base.select(peer, recruit)
        actor, target, origin = role['actor_id'], recruit['actor_id'], role['map_id']

        def send(session, mid, body, sequence):
            rid = session.role['actor_id']
            frame = struct.pack('>IIIIQI', 28+len(body), mid, 0, sequence, rid, mid)+body
            return session.handle_request(mid, frame)

        def load(map_id, sequence):
            return send(peer, 0xd47, struct.pack('>III', map_id, 0, 0), sequence)

        load(origin, 1)
        leader.social.join_alliance(actor, 5)
        peer.social.join_alliance(target, 5)
        store = leader.active[2].store
        draft = copy.deepcopy(store.state)
        store._deliver(draft, Offer('test.kick.home', 2002063, 1, 'points', 0, 1), 1)
        draft.wallets['bound_silver'] = 150000
        store._commit(draft)
        name = '驻地权限检查'
        guild = leader.social.create_family(actor, dict(name=name, word='', logo=1, npc=0),
                                            request_key='a'*64)['family']['id']
        notice = family.build_kick_notice(guild, name, actor, role['name'], target)
        for sequence, approval, loaded in ((10, 'b', True), (20, 'c', False)):
            with self.subTest(loaded=loaded):
                peer.social.join_family(target, guild, '')
                leader.social.join_list(actor, applicant_ids=[target], agree=True, request_key=approval*64)
                peer.social.receive_reviews()
                peer.family.initial()
                admitted = send(peer, family.ENTER_HOME_REQ, b'\xe0', sequence)
                self.assertEqual(admitted[0], family.build_enter_home_result())
                if loaded:
                    load(HOME_MAP, sequence+1)
                    self.assertEqual(active_home(peer), guild)
                kicked = send(leader, family.KICK_REQ, struct.pack('>Q', target), sequence+2)
                self.assertEqual(kicked[0], family.build_kick_result(family.KICK_REQ))
                self.assertIn(notice, kicked)
                self.assertIsNone(active_home(peer))
                self.assertEqual(peer.social.membership(target)['family_id'], 0)
                peer.family.next_review_poll = 0
                returned = peer.poll_replies() if loaded else load(HOME_MAP, sequence+3)
                scene = next(packet for packet in returned if int.from_bytes(packet[4:8], 'big') == 0x3fd)
                self.assertEqual(decode_scene(scene)['map_id'], origin)
                self.assertIsNone(peer.instances.context)
                load(origin, sequence+4)
                peer.family.next_review_poll = 0
                packets = [*returned, *peer.poll_replies()]
                self.assertEqual(packets.count(notice), 1)
                self.assertTrue(any(int.from_bytes(packet[4:8], 'big') == 0xda3 for packet in packets))
                self.assertEqual(peer.role_social_fields(recruit)['family_id'], 0)

    def test_haihe_activity_shares_weekly_start_and_original_admission(self):
        import json
        from random import Random
        from actor_activity_state import DAY
        from build_scene_probe import decode_scene
        import family_haihe as haihe
        import family_drunk_mail_protocol as mail
        from native_items import NormalItem
        from native_role_store import save_roles
        from native_world_npcs import npc_actor_id
        from original_bag_layout import allocation_slots
        from role_appearance_store import store_path
        from static.dungeons.designer_event_protocol import ACTOR_JOIN, ACTOR_LEAVE, FULL_SYNC, NOTIFY_SECTION
        from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
        from test_world_mob_runtime import request as cast_request
        from weekly_calendar_state import week_start

        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        base.terrain.deactivate = lambda: None
        role, _, _ = base.enter_world()
        leader, actor = base.session, role['actor_id']
        leader_terrain = base.terrain
        store = leader.active[2].store
        opening = week_start(1800000000) + 5 * DAY + 12 * 3600
        clock = [opening - 8 * DAY]
        store.wall_clock = lambda: clock[0]
        self.assertFalse(haihe.scheduled(opening - 1))
        self.assertTrue(haihe.scheduled(opening))
        self.assertTrue(haihe.scheduled(opening + 36 * 3600 - 1))
        self.assertFalse(haihe.scheduled(opening + 36 * 3600))
        origin = leader.travel.current_location()
        leader.social.join_alliance(actor, 5)
        costs = copy.deepcopy(store.state)
        store._deliver(costs, Offer('test.family', 2002063, 1, 'points', 0, 1), 1)
        costs.wallets['bound_silver'] = 150_000
        store._commit(costs)
        guild = leader.social.create_family(actor, dict(name='海河洲验收', word='海', logo=1, npc=0),
                                             request_key='a' * 64)['family']['id']

        peer = dict(role, actor_id=actor + 1, name='活动帮众')
        save_roles(base.root / 'offline_roles.json', [role, peer])
        peer_store = PurchaseStore(store_path(base.root, actor + 1), actor + 1, store.policies,
                                   initial_wallets=store.state.wallets, initial_powers=store.state.powers,
                                   wall_clock=store.wall_clock)
        joined = copy.deepcopy(peer_store.state)
        joined.social.update(alliance_id=5, family_id=guild, joined_at=opening - 7 * DAY + 1)
        peer_store._commit(joined)
        base.terrain = type(base.terrain)()
        base.terrain.deactivate = lambda: None
        member = base.fresh()
        base.login(member)
        base.select(member, peer)
        member.active[2].store.wall_clock = store.wall_clock

        activity_body = struct.pack('>i', haihe.ACTIVITY)

        def send(c, mid, body, seq=80):
            rid = c.role['actor_id']
            raw = struct.pack('>IIIIQI', 28 + len(body), mid, 0, seq, rid, mid) + body
            return c.handle_request(mid, raw)

        def body(packets, mid):
            return next(p[12:] for p in packets if struct.unpack_from('>I', p, 4)[0] == mid)

        def check_countdown(packets):
            messages = [struct.unpack_from('>I', p, 4)[0] for p in packets]
            self.assertLess(messages.index(FULL_SYNC), messages.index(ACTOR_JOIN))
            self.assertLess(messages.index(ACTOR_JOIN), messages.index(0x138d))
            full = body(packets, FULL_SYNC)
            cpu = CPU(full)
            self.assertEqual(cpu.run(0x3a2bdb0), (0, len(full)))
            self.assertEqual(cpu.read(OUTPUT + 12 + 11 * 4, 4), opening + 3600 - clock[0])
            cpu = CPU(body(packets, 0x138d))
            self.assertEqual(cpu.run(0x3a2c290), (0, 44))
            self.assertEqual(cpu.bytes(OUTPUT, 44), struct.pack('<iii4Q', 1, 25001, 28084, 0, 0, 0, 0))

        def check_section(packets, expected):
            cpu = CPU(body(packets, NOTIFY_SECTION))
            cpu.reg.update(rdx=0x139f, r8=STREAM)
            self.assertEqual(cpu.run(0x3a2ef20), (0, 12))
            self.assertEqual(cpu.bytes(OUTPUT, 12), struct.pack('<iQ', expected, opening))

        def loaded(c, mid):
            return send(c, 0xd47, struct.pack('>III', mid, 0, 0))

        def result(c, mid, seq=80):
            packets = send(c, mid, activity_body, seq)
            kind = family.ACTIVITY_START_RSP if mid == family.ACTIVITY_START_REQ else family.ACTIVITY_ENTER_RSP
            raw = body(packets, kind)
            decoder = CPU(raw)
            self.assertEqual(decoder.run(0x38f3320), (0, len(raw)))
            self.assertEqual(decoder.read(OUTPUT, 4), haihe.ACTIVITY)
            return struct.unpack_from('>i', raw, 4)[0], packets

        loaded(member, peer['map_id'])
        clock[0] = opening - 1
        self.assertLess(result(leader, family.ACTIVITY_START_REQ)[0], 0)
        clock[0] = opening
        self.assertLess(result(member, family.ACTIVITY_START_REQ)[0], 0)
        self.assertEqual(send(leader, family.ACTIVITY_START_REQ, activity_body + b'\0'), [])
        self.assertLess(result(leader, family.ACTIVITY_ENTER_REQ)[0], 0)
        save = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertLess(result(leader, family.ACTIVITY_START_REQ)[0], 0)
        self.assertEqual(store.path.read_bytes(), save)
        self.assertEqual(body(send(member, family.ACTIVITY_REQ, bytes(4)), family.ACTIVITY_SYNC), bytes(8))

        reply, start = result(leader, family.ACTIVITY_START_REQ)
        self.assertEqual(reply, 0)
        sync = body(start, family.ACTIVITY_SYNC)
        cpu = CPU(sync)
        self.assertEqual(cpu.run(0x39dfbf0), (0, len(sync)))
        self.assertEqual(struct.unpack('<iiiIIHHHi', cpu.bytes(OUTPUT, len(sync))),
                         (1 << haihe.ACTIVITY, 1, haihe.ACTIVITY, haihe.ACTIVITY, opening, 0, 1, 0, 0))
        saved_start = store.path.read_bytes()
        self.assertEqual(result(leader, family.ACTIVITY_START_REQ)[0], 0)
        self.assertEqual(store.path.read_bytes(), saved_start)
        self.assertLess(result(leader, family.ACTIVITY_START_REQ, 81)[0], 0)
        member.family.next_review_poll = 0
        self.assertEqual(body(member.family.poll_replies(), family.ACTIVITY_SYNC), sync)
        self.assertLess(result(member, family.ACTIVITY_ENTER_REQ)[0], 0)
        self.assertEqual(PurchaseStore(store.path, actor, store.policies).state.social['haihe'], store.state.social['haihe'])
        legacy = json.loads(saved_start)
        legacy['version'] = 74
        del legacy['social']['haihe']['level']
        old_save = base.root / 'haihe-v74.mall.json'
        old_bytes = json.dumps(legacy).encode()
        old_save.write_bytes(old_bytes)
        migrated = PurchaseStore(old_save, actor, store.policies).state.social
        self.assertEqual((migrated['haihe']['opened'], migrated['haihe']['level']), (opening, 41))
        self.assertEqual(old_save.read_bytes(), old_bytes)

        clock[0] += 1
        member.social.role['level'] = 40
        self.assertLess(result(member, family.ACTIVITY_ENTER_REQ)[0], 0)
        member.social.role['level'] = role['level']
        home = send(leader, family.ENTER_HOME_REQ, b'\0')
        self.assertEqual(struct.unpack('>i', body(home, family.ENTER_HOME_RSP)), (0,))
        loaded(leader, 250014)
        save = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertLess(result(leader, family.ACTIVITY_ENTER_REQ)[0], 0)
        self.assertEqual(store.path.read_bytes(), save)
        self.assertEqual(leader.instances.context['map_id'], 250014)

        self.assertEqual(result(leader, family.ACTIVITY_ENTER_REQ)[0], 0)
        leader.travel.deadline = 0
        rollback = leader.travel.poll_replies()
        scene = decode_scene(next(p for p in rollback if struct.unpack_from('>I', p, 4)[0] == 0x3fd))
        self.assertEqual(scene['map_id'], 250014)
        loaded(leader, 250014)

        for c in (leader, member):
            admitted, packets = result(c, family.ACTIVITY_ENTER_REQ, 82)
            self.assertEqual(admitted, 0)
            scene = decode_scene(next(p for p in packets if struct.unpack_from('>I', p, 4)[0] == 0x3fd))
            self.assertEqual((scene['map_id'], scene['x'], scene['y']), (250015, 73797, 148018))
            self.assertEqual(c.instances.context['id'], haihe.instance_id(guild, opening))
            self.assertEqual(send(c, family.ACTIVITY_ENTER_REQ, activity_body, 82), [])
            self.assertFalse(c.active[2].store.state.social['haihe_rewards'])
            attached = loaded(c, haihe.MAP)
            self.assertEqual(struct.unpack_from('>iiI', body(attached, FULL_SYNC)), (0, haihe.EVENT, opening))
            self.assertEqual(struct.unpack('>Qi', body(attached, ACTOR_JOIN)), (c.role['actor_id'], haihe.EVENT))
            check_countdown(attached)
            self.assertFalse(any(struct.unpack_from('>I', p, 4)[0] == 0x138d for p in loaded(c, haihe.MAP)))
            record, = c.active[2].store.state.social['haihe_rewards'].values()
            self.assertEqual((record['gift'], record['settled']), ([1000057, 9], 0))

        point = leader.world_mobs.points['194']
        self.assertEqual(len(leader.world_mobs.points), 9)
        boat = npc_actor_id(haihe.MAP, 268)
        kaifeng = struct.pack('>QiI', boat, 8004401, 0)
        self.assertEqual(struct.unpack_from('>i', body(send(leader, 0x151a, kaifeng), 0x1519)), (-1,))
        mono = [1000.]
        for c, terrain in ((leader, leader_terrain), (member, base.terrain)):
            terrain.pos = (point['x'] - 100, point['y'], 1000, point['layer'])
            c.world_mobs.clock = c.active[0].clock = c.active[0].wudu_advanced.clock = lambda: mono[0]
            c.world_mobs.rng = Random(21)
            check_section(c.world_mobs.poll_replies(), 12)
            self.assertFalse(c.world_mobs.visible)
            self.assertFalse(c.world_mobs.haihe_targets)
        clock[0] = opening + haihe.PREPARATION
        mono[0] += 1
        for c, terrain in ((leader, leader_terrain), (member, base.terrain)):
            check_section(c.world_mobs.poll_replies(), 1)
            terrain.complete()
            c.world_mobs.poll_replies()
        world = leader.world_mobs
        rid = world.entries['194']['actor']
        self.assertEqual(world.visible, {rid})
        self.assertEqual(member.world_mobs.visible, {rid})

        def boss_casts(packets, npc=rid):
            return [struct.unpack_from('>IQ', p, 12) for p in packets
                    if struct.unpack_from('>I', p, 4)[0] == 0x15f and struct.unpack_from('>Q', p, 16)[0] == npc]

        self.assertEqual(boss_casts(world.poll_replies()), [])
        world.haihe_attack_rng = lambda: .999
        maximum = world.state['mobs'][rid]['hp'][0]
        hit = cast_request(17100001, 921, rid, actor=actor)
        casting = leader.handle_request(0x172, hit)
        self.assertTrue(any(struct.unpack_from('>I', p, 4)[0] == 0x15f for p in casting), base.events[-4:])
        mono[0] += 10
        packets = [*leader.poll_replies(), *leader.poll_replies()]
        self.assertEqual(boss_casts(packets), [(26333, rid)])
        self.assertEqual(world.haihe_attack_ready[rid], mono[0] + 18)
        self.assertEqual(boss_casts(world.poll_replies()), [])
        with (patch.dict(world.state['mobs'][rid], shangshan_bound_until=mono[0]+1.5),
              patch.object(world, 'haihe_attack_ready', {rid:mono[0]})):
            self.assertEqual(boss_casts(world.poll_replies()), [])
            self.assertEqual(world.haihe_attack_ready[rid],mono[0])
        hp = world.state['mobs'][rid]['hp'][0]
        self.assertLess(hp, maximum, base.events[-9:])
        member.world_mobs.poll_replies()
        self.assertEqual(member.world_mobs.state['mobs'][rid]['hp'][0], hp)
        raid_key = f'{world.haihe_scope:016x}'
        self.assertEqual(store.state.social['haihe_damage'][raid_key]['194'][0], maximum - hp)
        self.assertEqual(leader.handle_request(0x172, hit), [])
        reply = cast_request(17100001, 922, rid, actor=peer['actor_id'])
        self.assertTrue(any(struct.unpack_from('>I', p, 4)[0] == 0x15f for p in member.handle_request(0x172, reply)))
        mono[0] += 10
        member.poll_replies()
        member.poll_replies()
        shared_hp = member.world_mobs.state['mobs'][rid]['hp'][0]
        self.assertLess(shared_hp, hp, base.events[-6:])
        self.assertEqual(member.active[2].store.state.social['haihe_damage'][raid_key]['194'][0], hp - shared_hp)
        world.poll_replies()
        self.assertEqual(world.state['mobs'][rid]['hp'][0], shared_hp)
        hp = shared_hp

        self.assertEqual(struct.unpack('>Qi', body(send(member, 0x4e2f, bytes(4)), ACTOR_LEAVE)),
                         (actor + 1, haihe.EVENT))
        loaded(member, peer['map_id'])
        self.assertEqual(result(member, family.ACTIVITY_ENTER_REQ, 83)[0], 0)
        check_countdown(loaded(member, haihe.MAP))
        check_section(member.world_mobs.poll_replies(), 1)
        base.terrain.complete()
        member.world_mobs.poll_replies()
        self.assertEqual(member.world_mobs.state['mobs'][rid]['hp'][0], hp)
        self.assertEqual(struct.unpack('>Qi', body(send(member, 0x4e2f, bytes(4)), ACTOR_LEAVE)),
                         (actor + 1, haihe.EVENT))
        loaded(member, peer['map_id'])

        proposed = copy.deepcopy(store.state)
        proposed.powers[0] = (1, proposed.powers[0][1])
        store._commit(proposed)
        leader.active[2]._restore()
        world.haihe_attack_rng = lambda: .05
        mono[0] = world.haihe_attack_ready[rid]
        leader_terrain.pos = (point['x'] - 501, point['y'], 1000, point['layer'])
        self.assertEqual(boss_casts(world.poll_replies()), [])
        self.assertEqual(store.state.powers[0][0], 1)
        leader_terrain.pos = (point['x'] - 500, point['y'], 1000, point['layer'])
        saved = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(boss_casts(world.poll_replies()), [])
        self.assertEqual(store.path.read_bytes(), saved)
        mono[0] += 18
        packets = world.poll_replies()
        self.assertEqual(boss_casts(packets), [(26333, rid)])
        self.assertTrue(any(struct.unpack_from('>I', p, 4)[0] == 0x533 for p in packets))
        revive_at = clock[0] + 5
        reloaded = PurchaseStore(store.path, actor, store.policies).state
        self.assertEqual((reloaded.powers[0][0], reloaded.social['haihe_revive_at']), (0, revive_at))
        self.assertFalse(any(struct.unpack_from('>I', p, 4)[0] == 0x53d for p in leader.poll_replies()))
        clock[0] = revive_at
        self.assertTrue(any(struct.unpack_from('>I', p, 4)[0] == 0x53d for p in leader.poll_replies()))
        self.assertEqual(store.state.powers[0][0], store.state.powers[0][1])
        self.assertEqual(store.state.social['haihe_revive_at'], 0)

        later_attacks = {2500002: (65056, 923), 2500009: (65051, 924)}
        world.haihe_attack_rng = lambda: .999
        panels = haihe.combat_panels(world.haihe_scope)
        for phase_index, phase in enumerate(haihe.phases(world.haihe_scope)):
            for target_index, (_, key) in enumerate(phase):
                target = world.points[key]
                leader_terrain.pos = (target['x'] - 100, target['y'], 1000, target['layer'])
                mono[0] += 3
                packets = world.poll_replies()
                if phase_index and not target_index:
                    check_section(packets, panels[phase_index])
                else:
                    self.assertFalse(any(struct.unpack_from('>I', p, 4)[0] == NOTIFY_SECTION for p in packets))
                leader_terrain.complete()
                world.poll_replies()
                target_rid = world.entries[key]['actor']
                self.assertIn(target_rid, world.visible)
                if target['template_id'] in later_attacks:
                    spell, flow = later_attacks[target['template_id']]
                    self.assertEqual(boss_casts(world.poll_replies(), target_rid), [])
                    swing = cast_request(17100001, flow, target_rid, actor=actor)
                    self.assertTrue(any(struct.unpack_from('>I', p, 4)[0] == 0x15f
                                        for p in leader.handle_request(0x172, swing)))
                    mono[0] += 10
                    packets = [*leader.poll_replies(), *leader.poll_replies()]
                    self.assertEqual(boss_casts(packets, target_rid), [(spell, target_rid)])
                    self.assertEqual(world.haihe_attack_ready[target_rid], mono[0] + 8)
                after = copy.deepcopy(world.state)
                target_state = after['mobs'][target_rid]
                target_state.update(hp=(0, target_state['hp'][1]), alive=False)
                if key == '194':
                    persisted = store.path.read_bytes()
                    with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
                        with self.assertRaises(OSError):
                            world._capture_deaths(after)
                    self.assertEqual(store.path.read_bytes(), persisted)
                    self.assertEqual(world.state['mobs'][target_rid]['hp'][0], hp)
                world._capture_deaths(after)
        mono[0] += 1
        finished = world.poll_replies()
        check_section(finished, 7)
        self.assertEqual(world.haihe_phase[0], 6)
        self.assertEqual(len(world.haihe_phase[1]), 9)
        full = body(finished, FULL_SYNC)
        decoded = CPU(full)
        self.assertEqual(decoded.run(0x3a2bdb0), (0, len(full)))
        self.assertEqual([decoded.read(OUTPUT + 12 + (slot - 1) * 4, 4) for slot in (1, 2, 3, 4, 5, 6, 9, 10, 11)],
                         [1] * 9)
        self.assertEqual(len(PurchaseStore(store.path, actor, store.policies).state.social['haihe_damage'][raid_key]), 9)

        self.assertEqual(haihe.clear_gift(41, 8), [1000054, 12])
        saved = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(leader.family._settle_haihe(), [])
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(store.state.social['haihe_rewards'][raid_key]['settled'], 0)
        award = leader.family._settle_haihe()
        self.assertEqual(struct.unpack('>i', body(award, family.SELF_CONT_NFY)), (500,))
        self.assertIn(mail.new_mail(), award)
        self.assertEqual(leader.family._settle_haihe(), [])
        self.assertEqual(member.active[2].store.state.social['haihe_rewards'][raid_key]['settled'], 0)
        # A character that first finishes loading after the clear earns no reward.
        late = dict(role, actor_id=actor + 2, name='迟到帮众')
        save_roles(base.root / 'offline_roles.json', [role, peer, late])
        late_store = PurchaseStore(store_path(base.root, actor + 2), actor + 2, store.policies,
                                   initial_wallets=store.state.wallets, initial_powers=store.state.powers,
                                   wall_clock=store.wall_clock)
        joined = copy.deepcopy(late_store.state)
        joined.social.update(alliance_id=5, family_id=guild, joined_at=opening - 7 * DAY)
        late_store._commit(joined)
        member_terrain = base.terrain
        base.terrain = type(member_terrain)()
        base.terrain.deactivate = lambda: None
        late_session = base.fresh()
        base.login(late_session)
        base.select(late_session, late)
        late_session.active[2].store.wall_clock = store.wall_clock
        loaded(late_session, late['map_id'])
        self.assertEqual(result(late_session, family.ACTIVITY_ENTER_REQ, 83)[0], 0)
        loaded(late_session, haihe.MAP)
        self.assertFalse(late_session.active[2].store.state.social['haihe_rewards'])
        late_terrain = base.terrain
        late_terrain.pos = (94676, 167130, 1000, 0)
        check_section(late_session.world_mobs.poll_replies(), 7)

        def talk_to_boat():
            late_session.npcs.poll_replies()
            late_terrain.complete()
            late_session.npcs.poll_replies()
            dialogue = body(send(late_session, 0xcdc, struct.pack('>Q', boat)), 0xce5)
            self.assertEqual(struct.unpack_from('>QiB', dialogue), (boat, 0, 0))

        talk_to_boat()
        late_terrain.pos = (94977, 167130, 1000, 0)
        self.assertEqual(struct.unpack_from('>i', body(send(late_session, 0x151a, kaifeng), 0x1519)), (-1,))
        late_terrain.pos = (94676, 167130, 1000, 0)
        boat_store = late_session.active[2].store
        saved = boat_store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(struct.unpack_from('>i', body(send(late_session, 0x151a, kaifeng), 0x1519)), (-1,))
        self.assertEqual(boat_store.path.read_bytes(), saved)
        self.assertIsNone(boat_store.state.travel['pending'])
        for function, destination in ((8004401, (10012, 234956, 120455)), (8004407, (10010, 174700, 26600))):
            selection = struct.pack('>QiI', boat, function, 0)
            departure = send(late_session, 0x151a, selection)
            self.assertEqual(struct.unpack('>iQiI', body(departure, 0x1519)), (0, boat, function, 0))
            self.assertEqual(struct.unpack('>Qi', body(departure, ACTOR_LEAVE)), (late['actor_id'], haihe.EVENT))
            scene = decode_scene(next(p for p in departure if struct.unpack_from('>I', p, 4)[0] == 0x3fd))
            self.assertEqual((scene['map_id'], scene['x'], scene['y']), destination)
            self.assertEqual(send(late_session, 0x151a, selection), [])
            if function == 8004401:
                late_session.travel.deadline = 0
                rollback = late_session.travel.poll_replies()
                scene = decode_scene(next(p for p in rollback if struct.unpack_from('>I', p, 4)[0] == 0x3fd))
                self.assertEqual((scene['map_id'], scene['x'], scene['y']), (haihe.MAP, 94676, 167130))
                check_countdown(loaded(late_session, haihe.MAP))
                check_section(late_session.world_mobs.poll_replies(), 7)
                talk_to_boat()
            else:
                loaded(late_session, destination[0])
                self.assertIsNone(late_session.instances.context)
                self.assertEqual(late_session.travel.current_location()['map_id'], destination[0])
        base.terrain = member_terrain

        clock[0] = opening + haihe.DURATION
        expired = leader.poll_replies()
        self.assertEqual(struct.unpack('>Qi', body(expired, ACTOR_LEAVE)), (actor, haihe.EVENT))
        loaded(leader, origin['map_id'])
        self.assertEqual(leader.travel.current_location()['map_id'], origin['map_id'])
        self.assertIsNone(leader.instances.context)
        member = base.fresh()
        base.login(member)
        base.select(member, peer)
        member_store = member.active[2].store
        member_store.wall_clock = store.wall_clock
        loaded(member, peer['map_id'])
        packets = member.poll_replies()
        self.assertIn(mail.new_mail(), packets)
        self.assertEqual(struct.unpack('>i', body(packets, family.SELF_CONT_NFY)), (500,))
        row, = haihe.reward_mail(member_store.state.social['haihe_rewards'], clock[0], 365 * DAY)
        self.assertIn(struct.pack('>Q', row['id']), body(send(member, mail.LIST_REQ, bytes(20)), mail.LIST_RSP))
        address = struct.pack('>iQQ', 0, 0, row['id'])
        full_mail = struct.pack('>I', mail.READ_RSP) + body(send(member, mail.READ_REQ, address), mail.READ_RSP)
        decoded = CPU(full_mail)
        decoded.reg.update(rdx=STREAM)
        self.assertEqual(decoded.run(0x3be7a00), (0, len(full_mail)))
        self.assertEqual((decoded.read(OUTPUT + 8, 8), decoded.read(OUTPUT + 0x503, 1), decoded.read(OUTPUT + 0x5ae, 4)),
                         (row['id'], 1, 1000057))
        claim = address + struct.pack('>i', 2)
        source = copy.deepcopy(member_store.state)
        full_bag = copy.deepcopy(source)
        template = 1000057
        slots = allocation_slots(template, full_bag.bag_slots)
        full_bag.items = [NormalItem(template, 0x7650000000000000 + slot, member_store.policies[template].stack_limit,
                                     slot, flags=1) for slot in slots]
        member_store._commit(full_bag)
        self.assertEqual(body(send(member, mail.CLAIM_REQ, claim), mail.CLAIM_RSP), struct.pack('>Qi', row['id'], -1))
        self.assertFalse(member_store.state.social['haihe_rewards'][raid_key]['claimed'])
        member_store._commit(source)
        claimed = send(member, mail.CLAIM_REQ, claim)
        self.assertEqual(body(claimed, mail.CLAIM_RSP), struct.pack('>Qi', row['id'], 0))
        self.assertEqual(sum(item.count for item in member_store.state.items if item.template_id == template), 9)
        saved = member_store.path.read_bytes()
        self.assertEqual(body(send(member, mail.CLAIM_REQ, claim), mail.CLAIM_RSP), struct.pack('>Qi', row['id'], 0))
        self.assertEqual(member_store.path.read_bytes(), saved)
        self.assertLess(result(member, family.ACTIVITY_ENTER_REQ, 84)[0], 0)
        expired_sync = body(send(member, family.ACTIVITY_REQ, bytes(4)), family.ACTIVITY_SYNC)
        self.assertEqual(struct.unpack_from('>ii', expired_sync), (0, 1))
        clock[0] = opening + 7 * DAY
        self.assertEqual(body(send(member, family.ACTIVITY_REQ, bytes(4)), family.ACTIVITY_SYNC), bytes(8))
        self.assertEqual(result(leader, family.ACTIVITY_START_REQ, 85)[0], 0)
        member.social.leave_family(peer['actor_id'], request_key='b' * 64)
        self.assertEqual(body(send(member, family.ACTIVITY_REQ, bytes(4)), family.ACTIVITY_SYNC), bytes(8))
        self.assertLess(result(member, family.ACTIVITY_ENTER_REQ, 86)[0], 0)
        direct = send(member, 0x3f4, struct.pack('>i', haihe.PLANE))
        self.assertLess(struct.unpack('>i', body(direct, 0x3f5))[0], 0)
        self.assertIsNone(member.instances.context)

    def test_guild_home_uses_original_map_and_existing_return_transaction(self):
        from build_scene_probe import decode_scene
        import identity_core
        import identity_hunting_protocol as hunting_wire
        from identity_hunting_resources import map_points
        from native_items import EquipmentItem
        from native_world_npcs import npc_actor_id
        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        (base.root / 'offline_identity_rules.json').write_text(
            '{"version":1,"enabled":true,"policy":"offline-original-cost-identity-v1"}', encoding='utf-8')
        predicates = patch('identity_ui_predicate_bridge.IdentityPredicateBridge.publish', return_value=False)
        predicates.start()
        self.addCleanup(predicates.stop)
        deactivate = patch.object(base.terrain, 'deactivate', create=True)
        deactivate.start()
        self.addCleanup(deactivate.stop)
        role, _, _ = base.enter_world()
        c, actor = base.session, role['actor_id']
        mall = c.active[2]
        origin = c.travel.current_location()
        enter = request(family.ENTER_HOME_REQ, actor, b'\xe0')
        refused = c.handle_request(family.ENTER_HOME_REQ, enter)
        self.assertEqual(struct.unpack('>i', refused[0][12:]), (family.LOCAL_REJECT,))
        self.assertIsNone(mall.store.state.travel['pending'])
        c.social.join_alliance(actor, 5)
        proposed = copy.deepcopy(mall.store.state)
        mall.store._deliver(proposed, Offer('test.family', 2002063, 1, 'points', 0, 1), 1)
        proposed.wallets['bound_silver'] = 150000
        mall.store._commit(proposed)
        c.social.create_family(actor, dict(name='驻地测试', word='', logo=1, npc=0), request_key='a' * 64)

        entered = c.handle_request(family.ENTER_HOME_REQ, enter)
        self.assertEqual(struct.unpack('>Ii', entered[0][8:]), (family.ENTER_HOME_RSP, 0))
        scene = decode_scene(next(p for p in entered if int.from_bytes(p[4:8], 'big') == 0x3fd))
        self.assertEqual((scene['map_id'], scene['x'], scene['y']), (250014, 66088, 155813))
        self.assertEqual(c.instances.context['plane_id'], 74304)
        self.assertEqual(c.handle_request(family.ENTER_HOME_REQ, enter), [])

        def loaded(map_id):
            return c.handle_request(0xd47, request(0xd47, actor, struct.pack('>III', map_id, 0, 0)))

        loaded(250014)
        self.assertEqual(c.instances.context['phase'], 'active')
        guild = c.instance_id

        def send(mid, body, tick=87):
            raw = struct.pack('>IIIIQI', 28 + len(body), mid, 0, tick, actor, mid) + body
            return c.handle_request(mid, raw)

        def body(packets, mid):
            return next(p[12:] for p in packets if int.from_bytes(p[4:8], 'big') == mid)

        def resolve_height(token):
            _, scene, points = next(call for call in base.terrain.calls if call[0] == token)
            base.terrain.results[token] = dict(scene=scene, points=[
                dict(point, ok=True, wire_z=500, physical_z=1000, z_factor=2) for point in points])

        def talk(point, pos):
            npc = npc_actor_id(250014, point)
            base.terrain.pos = (*pos, 1000, 0)
            c.npcs.poll_replies()
            if c.npcs.pending:
                resolve_height(c.npcs.pending)
            c.npcs.poll_replies()
            self.assertIn(npc, c.npcs.visible, base.events[-8:])
            raw = body(send(0xcdc, struct.pack('>Q', npc)), 0xce5)
            self.assertEqual(struct.unpack_from('>QiB', raw), (npc, 0, 0))
            return npc

        driver = talk(477, (68055, 157833))
        hunt = struct.pack('>QiI', driver, 1010466901, 0)
        entry = c.active[0].entry_skills
        state = copy.deepcopy(entry.state) if entry.state else entry.fresh_state(c.npcs.scene)
        state['buffs'].setdefault(str(actor), {})['66704'] = {'until': entry.clock() + 10}
        saved = mall.store.path.read_bytes()
        with patch.object(entry, 'state', state):
            menu = body(send(0xcdc, struct.pack('>Q', driver)), 0xce5)
            self.assertEqual(struct.unpack_from('>QiB', menu), (driver, 0, 0))
            self.assertEqual(struct.unpack_from('>i', body(send(0x151a, hunt), 0x1519)), (-1,))
        base.terrain.pos = (68356, 157833, 1000, 0)
        self.assertEqual(struct.unpack_from('>i', body(send(0x151a, hunt), 0x1519)), (-1,))
        base.terrain.pos = (68055, 157833, 1000, 0)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(struct.unpack_from('>i', body(send(0x151a, hunt), 0x1519)), (-1,))
        self.assertEqual(mall.store.path.read_bytes(), saved)
        send(0x151a, hunt, 86)
        c.travel.deadline = 0
        rollback = c.travel.poll_replies()
        scene = decode_scene(next(p for p in rollback if int.from_bytes(p[4:8], 'big') == 0x3fd))
        self.assertEqual((scene['map_id'], scene['x'], scene['y']), (250014, 68055, 157833))
        loaded(250014)
        self.assertEqual(c.instance_id, guild)
        talk(477, (68055, 157833))
        legs = ((1010466901, 135766, 146161), (1010475700, 66088, 155813))
        for index, (function, x, y) in enumerate(legs):
            selection = struct.pack('>QiI', driver, function, 0)
            departure = send(0x151a, selection)
            self.assertEqual(struct.unpack('>iQiI', body(departure, 0x1519)), (0, driver, function, 0))
            scene = decode_scene(next(p for p in departure if int.from_bytes(p[4:8], 'big') == 0x3fd))
            self.assertEqual((scene['map_id'], scene['x'], scene['y']), (250014, x, y))
            self.assertEqual(send(0x151a, selection), [])
            base.terrain.pos = (x, y, 1000, 0)
            loaded(250014)
            self.assertEqual((c.instance_id, c.instances.context['phase'], c.instances.context['origin']), (guild, 'active', origin))
            if index == 0:
                points = map_points(250014)
                self.assertEqual(len(points), 70)
                point = min(points, key=lambda p: (p['x'] - x)**2 + (p['y'] - y)**2)
                base.terrain.pos = (point['x'] - 100, point['y'], 1000, 0)
                hunting = c.identity.hunting
                mono, wall = [hunting.mono() + 3], [c.identity.clock()]
                hunting.mono, c.identity.clock = lambda: mono[0], lambda: wall[0]
                proposed = copy.deepcopy(mall.store.state)
                player = dict(level=role['level'], gender='SEX_MALE')
                core = identity_core.quote(player, proposed.identity['core'],
                                           dict(action='change', identity_id=7, identity_index=1), int(wall[0]))['progress']
                core['talent_exp']['exp'] = 1_000_000
                for talent in (120, 10, 12, 14, 15, 16, 17):
                    core = identity_core.quote(player, core, dict(action='learn', identity_id=7,
                        talent_id=talent, talent_level=1), int(wall[0]))['progress']
                proposed.identity['core'] = core
                proposed.equipped = [EquipmentItem(4021001, 101, 1, 0, container=7, flags=1),
                                     EquipmentItem(4022001, 102, 2, 0, container=7, flags=1, use_count=50)]
                mall.store._commit(proposed)
                mall._restore()
                hunting.poll_replies()
                resolve_height(hunting.pending[0])
                mono[0] += .3
                hunting.poll_replies()
                animal = next(rid for rid, entry in hunting.visible.items() if entry['point']['key'] == point['key'])
                vitality = mall.store.state.identity['vitality']['current']
                for attempt in range(5):
                    for action in (0, 1):
                        fields = dict.fromkeys(hunting_wire.FIELDS[action], 0)
                        fields['angle_x'] = 1.
                        if action:
                            wall[0] += 2
                        result = send(0x48e6, hunting_wire.request_payload(action, fields), 100 + 2 * attempt + action)
                        self.assertEqual(struct.unpack('>ii', body(result, 0x48e7)), (action, 0))
                    life = hunting.state['animals'][f'{animal}:1']
                    if life['dead']:
                        break
                self.assertTrue(life['dead'])
                self.assertEqual(mall.store.state.equipped[1].use_count, 49 - attempt)
                self.assertEqual(mall.store.state.identity['vitality']['current'], vitality - 5)
                self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == 530032), 1)
                radar = struct.pack('>IIHBQffQB', 910033, 910033, 111, 1, actor, 0., 0., 0, 0)
                self.assertEqual(int.from_bytes(body(send(0x172, radar), 0x161)[12:16], 'big'), 100015)
                guest = copy.deepcopy(entry.state) if entry.state else entry.fresh_state(c.npcs.scene)
                guest['buffs'].setdefault(str(actor), {})['66704'] = {'until': entry.clock() + 10}
                with patch.object(entry, 'state', guest):
                    mono[0] += .3
                    hunting.poll_replies()
                    self.assertFalse(hunting.detection.state['active'])
                    self.assertFalse(hunting.visible)
                    self.assertEqual(mall.store.state.equipped[1].use_count, 49 - attempt)
                driver = talk(573, (135657, 146639))

        driver = talk(477, (68055, 157833))
        returned = send(0x151a, struct.pack('>QiI', driver, 1010466900, 0))
        self.assertEqual(struct.unpack('>iQiI', body(returned, 0x1519)), (0, driver, 1010466900, 0))
        return_scene = decode_scene(next(p for p in returned if int.from_bytes(p[4:8], 'big') == 0x3fd))
        self.assertEqual(return_scene['map_id'], origin['map_id'])
        loaded(origin['map_id'])
        self.assertIsNone(c.instances.context)
        self.assertIsNone(mall.store.state.travel['pending'])
        self.assertEqual(mall.store.state.travel['location'], origin)

        retry_body = b'\0'
        entered = c.handle_request(family.ENTER_HOME_REQ, request(family.ENTER_HOME_REQ, actor, retry_body))
        self.assertEqual(struct.unpack('>i', entered[0][12:]), (0,))
        c.travel.deadline = 0
        rollback = c.travel.poll_replies()
        self.assertTrue(any(decode_scene(p)['map_id'] == origin['map_id'] for p in rollback
                            if int.from_bytes(p[4:8], 'big') == 0x3fd))
        self.assertIsNone(c.instances.context)
        self.assertIsNone(mall.store.state.travel['pending'])


if __name__ == '__main__':
    unittest.main()
