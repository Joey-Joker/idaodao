"""Original bag use and travel through two real connected role sessions."""

import copy
import socket
import struct
import unittest
from unittest.mock import patch

from build_scene_probe import decode_scene
from career_session import create_career_handlers
from family_protocol import ENTER_HOME_REQ, ENTER_HOME_RSP
from native_family import HOME_MAP, HOME_PLANE
from native_purchase_store import Offer, PurchaseStore
from native_raid_team import Registry
from native_role_store import save_roles
import native_rally_protocol as wire
from static import test_career_session_integration as fixture
from static.test_native_gifts import request as use_item
from static.test_native_mall import request as buy_items


def request(mid, actor, body, tick=87):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, tick, actor, mid) + body


def packet(packets, mid):
    return next(row for row in packets if fixture.op(row) == mid)


class RallySessionTest(unittest.TestCase):
    def setUp(self):
        self.base = fixture.CareerSessionTests()
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        self.now = 100.0
        self.registry = Registry(clock=lambda: self.now)
        default = self.base.session.roles.roles[0]
        self.caller = dict(default, level=130, map_id=10001, map_x=268935, map_y=362800)
        self.member = dict(default, actor_id=default['actor_id'] + 1, name='召集测试帮众',
                           level=130, map_id=10002, map_x=308359, map_y=132737)
        save_roles(self.base.root / 'offline_roles.json', [self.caller, self.member])
        self.leader = self.connect(self.caller)
        self.receiver = self.connect(self.member)
        src, dst = self.caller['actor_id'], self.member['actor_id']
        for session in (self.leader, self.receiver):
            session.social.join_alliance(session.role['actor_id'], 5)
        self.store = self.leader.active[2].store
        draft = copy.deepcopy(self.store.state)
        self.store._deliver(draft, Offer('fixture.guild', 2002063, 1, 'points', 0, 1), 1)
        self.store._deliver(draft, Offer('fixture.rally', 9554041, 1, 'points', 0, 1), 2)
        draft.wallets['bound_silver'] = 150_000
        self.store._commit(draft)
        self.leader.active[2]._restore()
        self.group = self.leader.social.create_family(src, dict(name='召集令验收', word='召', logo=1, npc=0),
                                                     request_key='a' * 64)['family']['id']
        self.receiver.social.join_family(dst, self.group, '召集')
        self.leader.social.join_list(src, applicant_ids=[dst], agree=True, request_key='b' * 64)
        self.receiver.social.receive_reviews()
        self.leader.poll_replies()
        self.receiver.poll_replies()

    def connect(self, role):
        server, client = socket.socketpair()
        self.addCleanup(server.close)
        self.addCleanup(client.close)
        session = create_career_handlers(fixture.CANDIDATE, lambda *args, **kwargs: None,
                                         team_registry=self.registry)[0]
        session.bind_connection(server)
        self.base.login(session)
        self.base.select(session, role)
        session.travel.clock = lambda: self.now
        self.load(session, role['map_id'])
        return session

    def load(self, session, map_id):
        return session.handle_request(0xd47, request(0xd47, session.role['actor_id'],
                                                     struct.pack('>III', map_id, 0, 0)))

    def enter_home(self, session):
        result = session.handle_request(ENTER_HOME_REQ, request(
            ENTER_HOME_REQ, session.role['actor_id'], b'\0'))
        self.assertEqual(struct.unpack_from('>i', packet(result, ENTER_HOME_RSP), 12)[0], 0)
        self.load(session, HOME_MAP)

    def use(self, tick=100, item=9554041):
        source = next(row for row in self.store.state.items if row.template_id == item)
        return self.leader.handle_request(0x3e80, use_item(tick, source.position, self.caller['actor_id']))

    def buy_orders(self, products, price, template):
        wallet = self.store.state.wallets.copy()
        previous = sum(row.count for row in self.store.state.items if row.template_id == template)
        for tick, (product, currency) in enumerate(zip(products, (0, 1), strict=True), 300):
            raw = buy_items([(product, 1, price, currency)], tick=tick, actor=self.caller['actor_id'])
            result = packet(self.leader.handle_request(0x3a6b, raw), 0x3a6c)
            self.assertEqual(struct.unpack_from('>i', result, 12)[0], 0)
            saved = self.store.path.read_bytes()
            replay = packet(self.leader.handle_request(0x3a6b, raw), 0x3a6c)
            self.assertEqual(struct.unpack_from('>i', replay, 12)[0], 0)
            self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(sum(row.count for row in self.store.state.items if row.template_id == template), previous + 2)
        self.assertEqual(self.store.state.wallets['points'], wallet['points'] - price)
        self.assertEqual(self.store.state.wallets['bound_points'], wallet['bound_points'] - price)

    def accept(self, *, caller=None, map_id=None, kind=wire.GUILD, group=None):
        body = struct.pack('>BQIQi', kind, self.group if group is None else group, wire.ITEMS_BY_TYPE[kind],
                           self.caller['actor_id'] if caller is None else caller,
                           self.caller['map_id'] if map_id is None else map_id)
        return self.receiver.handle_request(wire.TRANSPORT_REQ,
                    request(wire.TRANSPORT_REQ, self.member['actor_id'], body, tick=200))

    def test_real_bag_use_invites_and_accepts_only_after_world_load(self):
        replies = self.use()
        self.assertEqual(struct.unpack_from('>iIBii', packet(replies, wire.ITEM_USE_RSP), 12),
                         (0, 9554041, wire.GUILD, 150, 30))
        source, = [row for row in self.store.state.items if row.template_id == 9554041]
        self.assertEqual(source.count, 1)
        loaded_store = PurchaseStore(self.store.path, self.caller['actor_id'], self.store.policies,
                                     wall_clock=self.store.wall_clock, mono_clock=self.store.mono_clock)
        self.assertGreater(loaded_store.state.gift_ready_at[9554041], self.store.mono_clock() + 170)
        saved = self.store.path.read_bytes()
        self.assertEqual(struct.unpack_from('>i', packet(self.use(), 0x3e81), 13)[0], 0)
        self.assertEqual(struct.unpack_from('>i', packet(self.use(101), wire.ITEM_USE_RSP), 12)[0], -120008)
        self.assertEqual(self.store.path.read_bytes(), saved)
        invite = packet(self.receiver.poll_replies(), wire.INVITATION)
        self.assertEqual(struct.unpack_from('>BQIQ', invite, 12),
                         (wire.GUILD, self.group, 9554041, self.caller['actor_id']))
        self.assertEqual(struct.unpack_from('>i', self.accept(caller=self.member['actor_id'])[0], 12)[0],
                         -153804)
        out = self.accept()
        self.assertEqual(struct.unpack_from('>i', packet(out, wire.TRANSPORT_RSP), 12)[0], 0)
        scene = decode_scene(packet(out, 0x3fd))
        self.assertEqual((scene['actor'], scene['map_id'], scene['x'], scene['y']),
                         (self.member['actor_id'], 10001, self.caller['map_x'], self.caller['map_y']))
        self.assertNotIn(wire.INVITATION_COUNT, [fixture.op(row) for row in self.leader.poll_replies()])
        self.assertEqual([fixture.op(row) for row in self.accept()], [wire.TRANSPORT_RSP])
        self.assertEqual(self.load(self.receiver, 10002), [])
        self.load(self.receiver, 10001)
        count = packet(self.leader.poll_replies(), wire.INVITATION_COUNT)
        self.assertEqual(struct.unpack_from('>BQIiB', count, 12), (wire.GUILD, self.group, 9554041, 1, 0))
        self.assertEqual(self.receiver.active[2].store.state.travel['location']['map_id'], 10001)
        self.assertEqual([fixture.op(row) for row in self.accept()], [wire.TRANSPORT_RSP])
        self.now += 30
        result = packet(self.leader.poll_replies(), wire.INVITATION_COUNT)
        self.assertEqual(struct.unpack_from('>BQIiB', result, 12), (wire.GUILD, self.group, 9554041, 1, 1))
        self.assertEqual(struct.unpack_from('>i', self.accept()[0], 12)[0], -153806)

    def test_issuer_save_failure_keeps_item_and_does_not_invite(self):
        saved = self.store.path.read_bytes()
        with patch.object(self.store, '_commit', side_effect=OSError('fixture write failed')):
            out = self.use()
        self.assertEqual(struct.unpack_from('>i', packet(out, wire.ITEM_USE_RSP), 12)[0], -120008)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertNotIn(wire.INVITATION, [fixture.op(row) for row in self.receiver.poll_replies()])
        self.assertFalse(self.registry.rally_invites.calls)

    def test_mall_guild_orders_can_be_bought_and_used_in_the_normal_team_session(self):
        draft = copy.deepcopy(self.store.state)
        draft.items = [row for row in draft.items if row.template_id != 9554041]
        self.store._commit(draft)
        self.leader.active[2]._restore()
        self.buy_orders((16, 130), 1280, 9554041)

        replies = self.use()
        self.assertEqual(struct.unpack_from('>i', packet(replies, wire.ITEM_USE_RSP), 12)[0], 0)
        self.assertEqual(sum(row.count for row in self.store.state.items if row.template_id == 9554041), 1)
        self.assertIn(wire.INVITATION, [fixture.op(row) for row in self.receiver.poll_replies()])
        result = self.accept()
        self.assertEqual(struct.unpack_from('>i', packet(result, wire.TRANSPORT_RSP), 12)[0], 0)
        self.load(self.receiver, 10001)
        count = packet(self.leader.poll_replies(), wire.INVITATION_COUNT)
        self.assertEqual(struct.unpack_from('>BQIiB', count, 12), (wire.GUILD, self.group, 9554041, 1, 0))

    def test_home_invitation_enters_the_real_shared_guild_scene_and_keeps_public_return(self):
        origin = self.receiver.travel.current_location()
        self.enter_home(self.leader)
        self.leader.travel.location.update(x=67550, y=155991, z=150)
        result = self.use()
        self.assertEqual(struct.unpack_from('>i', packet(result, wire.ITEM_USE_RSP), 12)[0], 0)
        packet(self.receiver.poll_replies(), wire.INVITATION)
        out = self.accept(map_id=HOME_MAP)
        data = decode_scene(packet(out, 0x3fd))
        self.assertEqual((data['map_id'], data['x'], data['y']), (HOME_MAP, 67550, 155991))
        context = self.receiver.instances.context
        self.assertEqual((context['id'], context['plane_id'], context['phase'], context['origin']),
                         (self.group, HOME_PLANE, 'loading', origin))
        self.load(self.receiver, HOME_MAP)
        self.assertEqual(self.receiver.instances.context['phase'], 'active')
        self.assertEqual(self.receiver.instance_id, self.leader.instance_id)
        count = packet(self.leader.poll_replies(), wire.INVITATION_COUNT)
        self.assertEqual(struct.unpack_from('>BQIiB', count, 12), (wire.GUILD, self.group, 9554041, 1, 0))
        self.receiver.close()
        reopened = self.connect(self.member)
        self.assertIsNone(reopened.instances.context)
        self.assertEqual(reopened.travel.current_location(), origin)

    def test_same_home_invitation_preserves_existing_entry_and_return(self):
        self.enter_home(self.leader)
        self.enter_home(self.receiver)
        before = copy.deepcopy(self.receiver.instances.context)
        self.leader.travel.location.update(x=67212, y=155333, z=200)
        self.assertEqual(struct.unpack_from('>i', packet(self.use(), wire.ITEM_USE_RSP), 12)[0], 0)
        packet(self.receiver.poll_replies(), wire.INVITATION)
        out = self.accept(map_id=HOME_MAP)
        data = decode_scene(packet(out, 0x3fd))
        self.assertEqual((data['map_id'], data['x'], data['y']), (HOME_MAP, 67212, 155333))
        self.load(self.receiver, HOME_MAP)
        after = self.receiver.instances.context
        self.assertEqual(after, dict(before, location=self.leader.travel.current_location()))
        self.assertEqual(self.receiver.active[2].store.state.travel['location'], before['origin'])

    def test_rally_excludes_a_member_whose_instance_cannot_receive_the_transfer(self):
        self.enter_home(self.receiver)
        saved = self.store.path.read_bytes()
        response = packet(self.use(), wire.ITEM_USE_RSP)
        self.assertEqual(struct.unpack_from('>i', response, 12)[0], -120008)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertNotIn(wire.INVITATION, [fixture.op(row) for row in self.receiver.poll_replies()])
        self.assertFalse(self.registry.rally_invites.calls)

    def test_leaving_guild_during_home_arrival_returns_to_public_origin(self):
        origin = self.receiver.travel.current_location()
        self.enter_home(self.leader)
        self.assertEqual(struct.unpack_from('>i', packet(self.use(), wire.ITEM_USE_RSP), 12)[0], 0)
        packet(self.receiver.poll_replies(), wire.INVITATION)
        out = self.accept(map_id=HOME_MAP)
        self.assertEqual(struct.unpack_from('>i', packet(out, wire.TRANSPORT_RSP), 12)[0], 0)
        progress = self.receiver.active[2].store.state.travel
        transfer = progress['pending']['token']
        self.receiver.social.leave_family(self.member['actor_id'], request_key='c' * 64)
        out = self.load(self.receiver, HOME_MAP)
        self.assertEqual(decode_scene(packet(out, 0x3fd))['map_id'], origin['map_id'])
        self.load(self.receiver, origin['map_id'])
        self.receiver.poll_replies()
        self.assertIsNone(self.receiver.instances.context)
        self.assertEqual(self.receiver.travel.current_location(), origin)
        self.assertEqual(self.receiver.active[2].store.state.travel['history'][transfer], 'refunded')
        self.assertNotIn(wire.INVITATION_COUNT, [fixture.op(row) for row in self.leader.poll_replies()])

    def test_union_order_delivers_to_a_different_guild_and_retries_failed_transfer(self):
        actor = self.member['actor_id']
        self.receiver.social.leave_family(actor, request_key='c' * 64)
        receiver_store = self.receiver.active[2].store
        draft = copy.deepcopy(receiver_store.state)
        receiver_store._deliver(draft, Offer('fixture.guild', 2002063, 1, 'points', 0, 1), 1)
        draft.wallets['bound_silver'] = 150_000
        receiver_store._commit(draft)
        self.receiver.active[2]._restore()
        other = self.receiver.social.create_family(actor, dict(name='异帮验收', word='异', logo=1, npc=0),
                                                   request_key='d' * 64)['family']['id']
        group = 0x9000000000000151
        draft = copy.deepcopy(self.store.state)
        draft.social['family_union']['owned'][f'{group:016x}'] = dict(
            name='跨帮验收', word='验', created_at=int(self.store.wall_clock()), members=[self.group, other])
        self.store._commit(draft)
        self.leader.active[2]._restore()
        self.buy_orders((1324, 1325), 4800, 2490081)

        replies = self.use(item=2490081)
        self.assertEqual(struct.unpack_from('>iIBii', packet(replies, wire.ITEM_USE_RSP), 12),
                         (0, 2490081, wire.GUILD_UNION, 300, 180))
        invite = packet(self.receiver.poll_replies(), wire.INVITATION)
        self.assertEqual(struct.unpack_from('>BQIQ', invite, 12),
                         (wire.GUILD_UNION, group, 2490081, self.caller['actor_id']))
        saved = receiver_store.path.read_bytes()
        with patch.object(receiver_store, '_commit', side_effect=OSError('fixture write failed')):
            failed = self.accept(kind=wire.GUILD_UNION, group=group)
        self.assertEqual(struct.unpack_from('>i', packet(failed, wire.TRANSPORT_RSP), 12)[0], -153805)
        self.assertEqual(receiver_store.path.read_bytes(), saved)
        out = self.accept(kind=wire.GUILD_UNION, group=group)
        self.assertEqual(struct.unpack_from('>i', packet(out, wire.TRANSPORT_RSP), 12)[0], 0)
        token = receiver_store.state.travel['pending']['token']
        self.now += 61
        self.receiver.poll_replies()
        self.assertEqual(receiver_store.state.travel['history'][token], 'refunded')
        self.load(self.receiver, 10002)
        out = self.accept(kind=wire.GUILD_UNION, group=group)
        self.assertEqual(struct.unpack_from('>i', packet(out, wire.TRANSPORT_RSP), 12)[0], 0)
        self.assertNotEqual(receiver_store.state.travel['pending']['token'], token)
        self.load(self.receiver, 10001)
        count = packet(self.leader.poll_replies(), wire.INVITATION_COUNT)
        self.assertEqual(struct.unpack_from('>BQIiB', count, 12), (wire.GUILD_UNION, group, 2490081, 1, 0))
