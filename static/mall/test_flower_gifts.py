"""Gift the original flowers between two connected role sessions in temp saves."""

from copy import deepcopy
from pathlib import Path
import socket
import struct
import unittest
from unittest.mock import patch

from achievement_catalog import catalog, event_requirements, referenced_requirement_ids
import native_flower_gifts as flowers
from native_cold_firework import rules as firework_rules
from native_firework_ashes import ICE_WINGS_RECEIVED
import native_inventory_store
from native_bliss_flower import FRAGRANCE, FRAGRANCE_ITEM
from native_items import NormalItem
from native_purchase_store import Offer, PurchaseError, PurchaseStore, read_purchase_save
from native_raid_team import Registry
from native_role_store import save_roles
from original_bag_layout import allocation_slots
from social_actor_protocol import QUERY_REQ as ACTOR_QUERY, QUERY_RSP as ACTOR_INFO
from static import test_career_session_integration as fixture
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.test_rally_session import packet, request
from static.test_native_gifts import error, request as use_item
from weekly_calendar_state import week_start


def refreshes(packets, requirement_id):
    for packet in packets:
        if int.from_bytes(packet[4:8], 'big') != 0x1D79:
            continue
        count, = struct.unpack_from('>i', packet, 12)
        if requirement_id in struct.unpack_from(f'>{count}I', packet, 16):
            return True
    return False


class FlowerGiftTests(unittest.TestCase):
    def setUp(self):
        base = fixture.CareerSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        self.root = base.root
        self.now = 1795053600
        original = base.session.roles.roles[0]
        self.sender = dict(original, level=61)
        self.recipient = dict(original, actor_id=original['actor_id'] + 1, name='收花测试', level=70)
        self.src, self.dst = self.sender['actor_id'], self.recipient['actor_id']
        save_roles(self.root / 'offline_roles.json', [self.sender, self.recipient])
        registry = Registry(wall_clock=lambda: self.now)
        self.sessions = []
        for role in (self.sender, self.recipient):
            server, client = socket.socketpair()
            self.addCleanup(server.close)
            self.addCleanup(client.close)
            session = fixture.create_career_handlers(fixture.CANDIDATE, lambda *args, **kw: None,
                                                      team_registry=registry)[0]
            self.addCleanup(session.close)
            session.bind_connection(server)
            base.login(session)
            base.select(session, role)
            store = session.active[2].store
            store.wall_clock = lambda: self.now
            session.handle_request(0xD47, request(0xD47, role['actor_id'], struct.pack('>III', role['map_id'], 0, 0)))
            self.sessions.append(session)
        self.left, self.right = self.sessions
        self.source, self.dest = [session.active[2].store for session in self.sessions]
        for store, peer in ((self.source, self.dst), (self.dest, self.src)):
            draft = deepcopy(store.state)
            draft.social['personal_friends'][f'{peer:016x}'] = 1000
            draft.social['tongxin'] = dict(partner=peer, id=150, created_at=self.now - 60,
                                          inscription=dict(name='同心试验', color=0))
            if store is self.source:
                for tid in flowers.rules():
                    store._deliver(draft, Offer(f'flower.fixture.{tid}', tid, 4, 'points', 0, 1), 1)
            store._commit(draft)
        self.left.active[2]._restore()

    def send(self, rows, *, tick=100, owner=None, recipient=None, mode=1):
        owner = self.src if owner is None else owner
        recipient = self.dst if recipient is None else recipient
        body = struct.pack('>BQi', mode, recipient, len(rows))
        body += struct.pack(f'>{2 * len(rows)}I', *(tid for tid, _ in rows), *(count for _, count in rows))
        return request(flowers.SEND, owner, body, tick)

    def result(self, replies):
        result = packet(replies, flowers.SENT)
        self.assertEqual(CPU(result[8:]).run(0x3C97690), (0, 17))
        return struct.unpack_from('>BiQ', result, 12)

    @staticmethod
    def count(store, tid):
        return sum(item.count for item in store.state.items if item.template_id == tid)

    def seed_fireworks(self, *templates):
        draft = deepcopy(self.source.state)
        for tid in templates:
            self.source._deliver(draft, Offer(f'firework.fixture.{tid}', tid, 2, 'points', 0), 1)
        self.source._commit(draft)
        self.left.active[2]._restore()

    def firework(self, tid, tick, *, target=None):
        item = next(item for item in self.source.state.items if item.template_id == tid)
        return request(0x3E80, self.src, struct.pack('>BBHBQHHHi', 3, 2, item.position, 1,
                       self.dst if target is None else target, 1, 0, 0, tick), tick)

    def test_all_original_fireworks_deliver_both_rewards_send_native_cast_and_keep_cooldown(self):
        self.seed_fireworks(*firework_rules())
        referenced = referenced_requirement_ids()
        popularity = affinity = tongxin = 0
        for index, (tid, (rule, flower, _)) in enumerate(firework_rules().items(), 500):
            with self.subTest(tid=tid):
                raw = self.firework(tid, index)
                reward = rule['bound_reward_each']
                before = [self.count(store, reward) for store in (self.source, self.dest)]
                replies = self.left.handle_request(0x3E80, raw)
                self.assertEqual(error(replies), 0)
                self.assertEqual(self.count(self.source, tid), 1)
                for store in (self.source, self.dest):
                    for requirement in ('396', '364'):
                        self.assertNotIn(requirement, store.state.achievements.get('counters', {}))
                for requirement in event_requirements()[413]:
                    if requirement['iAchvReqParam1'] == tid:
                        key = str(requirement['dwAchvReqId'])
                        if int(key) in referenced:
                            self.assertEqual(self.source.state.achievements['counters'][key], 1)
                            self.assertNotIn(key, self.dest.state.achievements.get('counters', {}))
                        else:
                            self.assertNotIn(key, self.source.state.achievements.get('counters', {}))
                visual = packet(replies, 0x15F)
                self.assertEqual(CPU(visual[12:]).run(0x3BEFEF0), (0, len(visual) - 12))
                self.assertEqual(struct.unpack_from('>IQQBQ', visual, 12),
                                 (rule['skill_id'], self.src, 0, 1, self.dst))
                self.assertIn(visual, self.right.poll_replies())
                for prior, store in zip(before, (self.source, self.dest), strict=True):
                    self.assertEqual(self.count(store, reward), prior + 1)
                    self.assertEqual({item.flags for item in store.state.items if item.template_id == reward}, {1})
                popularity += flower['iValue']
                affinity += rule['friendship']
                tongxin += flower['iTongXinExp']
                for store, other, direction in ((self.source, self.dst, 'sent'), (self.dest, self.src, 'received')):
                    state = store.state.social['flowers']
                    self.assertEqual(state[direction][0], popularity)
                    self.assertEqual(state['affinity'][f'{other:016x}'], affinity)
                    self.assertEqual(state['tongxin'][f'{150:016x}'], tongxin)
                saved = [store.path.read_bytes() for store in (self.source, self.dest)]
                retry = self.left.handle_request(0x3E80, raw)
                self.assertEqual(error(retry), 0)
                self.assertFalse(any(fixture.op(reply) == 0x15F for reply in retry))
                self.assertLess(error(self.left.handle_request(0x3E80, self.firework(tid, index + 100))), 0)
                self.assertEqual(saved, [store.path.read_bytes() for store in (self.source, self.dest)])
        persisted = PurchaseStore(self.source.path, self.src, self.source.policies,
                                  wall_clock=self.source.wall_clock, mono_clock=self.source.mono_clock)
        self.assertEqual(set(firework_rules()) & persisted.state.gift_ready_at.keys(), set(firework_rules()))
        self.assertEqual(self.dest.state.firework_ashes[ICE_WINGS_RECEIVED], self.now + 35)
        self.now += 35
        self.right.poll_replies()
        self.assertNotIn(ICE_WINGS_RECEIVED, self.right.timed_appearance.published)

    def test_firework_unavailable_target_full_reward_bag_and_interrupted_save(self):
        tid = 2410325
        self.seed_fireworks(tid)
        empty = deepcopy(self.dest.state)
        full = deepcopy(empty)
        for position in allocation_slots(NormalItem(2410326, 1, 1, 0, flags=1), full.bag_slots):
            if any(item.position == position for item in full.items):
                continue
            guid = self.dest.allocate_guid(full, self.dest.inventory_guids(full))
            full.items.append(NormalItem(40103033, guid, 1, position, flags=1))
        self.dest._commit(full)
        raw = self.firework(tid, 981)
        saved = [store.path.read_bytes() for store in (self.source, self.dest)]
        for target in (self.src, self.dst + 1, self.dst):
            self.assertLess(error(self.left.handle_request(0x3E80, self.firework(tid, 981, target=target))), 0)
        self.assertEqual(saved, [store.path.read_bytes() for store in (self.source, self.dest)])
        self.dest._commit(empty)

        original = native_inventory_store.atomic_replace

        def fail_receiver(src, dst):
            if Path(dst) == self.dest.path:
                raise OSError('receiver replace interrupted')
            return original(src, dst)

        with patch.object(native_inventory_store, 'atomic_replace', side_effect=fail_receiver):
            self.assertEqual(error(self.left.handle_request(0x3E80, raw)), 0)
        self.assertTrue((self.root / 'offline_family_leadership.pending.json').is_file())
        self.assertEqual(error(self.left.handle_request(0x3E80, raw)), 0)
        read_purchase_save(self.dest.path)
        self.assertEqual(self.count(self.source, tid), 1)
        self.assertEqual(self.count(self.dest, 2410326), 1)
        self.assertFalse((self.root / 'offline_family_leadership.pending.json').exists())

    def test_mixed_gift_settles_both_roles_and_receiver_can_use_reward_before_poll(self):
        from achievement_protocol import build_requirement_value

        for store, other in ((self.source, self.dst), (self.dest, self.src)):
            draft = deepcopy(store.state)
            draft.social['personal_friends'][f'{other:016x}'] = 0
            store._commit(draft)
        self.left.achievements.sync(force=True)

        raw = self.send([(40103050, 2), (40103033, 1)])
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, raw)), (1, 0, self.dst))
        self.assertEqual([self.count(self.source, tid) for tid in (40103050, 40103033)], [2, 3])
        self.assertEqual(self.count(self.dest, FRAGRANCE_ITEM), 2)
        for store, other, direction in ((self.source, self.dst, 'sent'), (self.dest, self.src, 'received')):
            state = store.state.social
            self.assertEqual(state['flowers'][direction][0], 61)
            self.assertEqual(state['flowers']['affinity'], {f'{other:016x}': 110})
            self.assertEqual(state['personal_friends'], {f'{other:016x}': 110})
            self.assertEqual(state['flowers']['tongxin'], {f'{150:016x}': 201})
        self.assertIn(build_requirement_value(21805, 1), self.left.achievements.sync(force=True))
        saved = [store.path.read_bytes() for store in (self.source, self.dest)]
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, raw)), (1, 0, self.dst))
        self.assertEqual(saved, [store.path.read_bytes() for store in (self.source, self.dest)])

        gift = next(item for item in self.dest.state.items if item.template_id == FRAGRANCE_ITEM)
        reply = self.right.handle_request(0x3e80, use_item(101, gift.position, self.dst))
        self.assertEqual(error(reply), 0)
        self.assertEqual(self.count(self.dest, FRAGRANCE_ITEM), 1)
        self.assertIn(FRAGRANCE, self.right.timed_appearance.published)
        self.right.poll_replies()
        self.assertIn(flowers.RECEIVED_EFFECT, self.right.timed_appearance.published)
        self.now += 10
        self.right.poll_replies()
        self.assertNotIn(flowers.RECEIVED_EFFECT, self.right.timed_appearance.published)

        for now, periodic in ((self.now, 61), (week_start(self.now) + 604800, 0)):
            self.now = now
            query = request(flowers.QUERY, self.dst, b'\0')
            status = packet(self.right.handle_request(flowers.QUERY, query), flowers.INFO)
            cpu = CPU(status[8:])
            self.assertEqual(cpu.run(0x3C97690), (0, 48))
            self.assertEqual([cpu.read(OUTPUT + offset, 4) for offset in (28, 32, 40)], [61, periodic, periodic])

    def test_successful_flower_delivery_advances_give_and_receive_achievements(self):
        import achievement_protocol as wire
        import native_achievements
        from achievement_progress import Conditions

        from achievement_state import ensure

        draft = deepcopy(self.source.state)
        ensure(draft)['counters']['396'] = 49
        self.source._commit(draft)
        draft = deepcopy(self.dest.state)
        ensure(draft)['counters']['364'] = 49
        self.dest._commit(draft)
        self.left.achievements.sync(force=True)
        self.right.achievements.sync(force=True)
        draft = deepcopy(self.source.state)
        self.source._deliver(draft, Offer('flower.achievement.fixture', 40103050, 46, 'points', 0, 1), 1)
        self.source._commit(draft)
        self.left.active[2]._restore()

        raw = self.send([(40103050, 49)])
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, raw)), (1, 0, self.dst))
        self.assertEqual(self.source.state.achievements['counters']['396'], 50)
        self.assertNotIn('364', self.source.state.achievements['counters'])
        self.assertEqual(self.dest.state.achievements['counters']['364'], 50)
        self.assertNotIn('396', self.dest.state.achievements['counters'])
        with patch.object(native_achievements.time, 'monotonic', return_value=10**12):
            sender_packets = self.left.achievements.sync(force=True)
            receiver_packets = self.right.achievements.sync(force=True)
        for packets, requirement in ((sender_packets, 396), (receiver_packets, 364)):
            self.assertTrue(any(fixture.op(p) == 0x1D6C
                                and struct.unpack_from('>I', p, 12)[0] == requirement for p in packets))
        role = dict(career=5, level=70)
        self.assertTrue(Conditions(self.source.state, role).eligible(catalog()['definitions']['2193'], self.now))
        self.assertTrue(Conditions(self.dest.state, role).eligible(catalog()['definitions']['2194'], self.now))
        self.assertFalse(Conditions(self.source.state, role).eligible(catalog()['definitions']['2194'], self.now))
        self.assertFalse(Conditions(self.dest.state, role).eligible(catalog()['definitions']['2193'], self.now))
        self.assertTrue(Conditions(self.source.state, role).eligible(catalog()['definitions']['21186'], self.now))
        self.assertTrue(Conditions(self.dest.state, role).eligible(catalog()['definitions']['21186'], self.now))

        raw = self.send([(40103050, 1)], tick=101)
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, raw)), (1, 0, self.dst))
        self.assertEqual((self.source.state.achievements['counters']['396'],
                          self.dest.state.achievements['counters']['364']), (51, 51))
        self.assertTrue(Conditions(self.source.state, role).eligible(catalog()['definitions']['2193'], self.now))
        self.assertTrue(Conditions(self.dest.state, role).eligible(catalog()['definitions']['2194'], self.now))
        for store in (self.source, self.dest):
            self.assertTrue(Conditions(store.state, role).eligible(catalog()['definitions']['21186'], self.now))

        for session, actor, aid in ((self.left, self.src, 2193), (self.right, self.dst, 2194),
                                    (self.left, self.src, 21186), (self.right, self.dst, 21186)):
            replies = session.handle_request(wire.COMPLETE_REQ,
                request(wire.COMPLETE_REQ, actor, struct.pack('>I', aid), 102))
            finished, error, _ = struct.unpack_from('>IiI', packet(replies, 0x1D6E), 12)
            self.assertEqual((finished, error), (aid, 0))
            self.assertIn(str(aid), session.active[2].store.state.achievements['completed'])

        saved = [store.path.read_bytes() for store in (self.source, self.dest)]
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, raw)), (1, 0, self.dst))
        self.assertEqual(saved, [store.path.read_bytes() for store in (self.source, self.dest)])
        cold_sender = PurchaseStore(self.source.path, self.src, self.source.policies,
                                     wall_clock=self.source.wall_clock, mono_clock=self.source.mono_clock)
        cold_receiver = PurchaseStore(self.dest.path, self.dst, self.dest.policies,
                                       wall_clock=self.dest.wall_clock, mono_clock=self.dest.mono_clock)
        self.assertEqual((cold_sender.state.achievements['counters']['396'],
                          cold_receiver.state.achievements['counters']['364']), (51, 51))

    def test_sender_gift_count_recovers_from_committed_flower_receipts(self):
        import achievement_protocol as wire
        import native_achievements
        from achievement_progress import Conditions

        draft = deepcopy(self.source.state)
        self.source._deliver(draft, Offer('flower.legacy.progress.fixture', 40103050, 47, 'points', 0, 1), 1)
        self.source._commit(draft)
        self.left.active[2]._restore()

        raw = self.send([(40103050, 49)])
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, raw)), (1, 0, self.dst))
        raw = self.send([(40103050, 1)], tick=102)
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, raw)), (1, 0, self.dst))
        self.assertEqual(len(self.source.state.social['flowers']['receipts']), 2)

        draft = deepcopy(self.source.state)
        draft.achievements['counters'].pop('396')
        self.source._commit(draft)
        self.left.active[2]._restore()

        role = dict(career=5, level=70)
        requirement = catalog()['requirements']['396']
        cold_sender = PurchaseStore(self.source.path, self.src, self.source.policies,
                                    wall_clock=self.source.wall_clock, mono_clock=self.source.mono_clock)
        self.assertEqual(Conditions(cold_sender.state, role).value(requirement), 2)
        initial = native_achievements.initial_packets(cold_sender.state, role)
        initial_state = next(p for p in initial if int.from_bytes(p[4:8], 'big') == 0x1D6B)
        self.assertIn(struct.pack('>IiI', 396, 0, 2), initial_state)
        self.assertTrue(refreshes(initial, 396))
        self.assertTrue(Conditions(self.source.state, role).eligible(catalog()['definitions']['531'], self.now))
        saved = self.source.path.read_bytes()
        with patch.object(native_achievements.time, 'monotonic', return_value=10**12):
            packets = self.left.achievements.sync(force=True)
        self.assertIn(wire.build_requirement_value(396, 2), packets)
        self.assertTrue(refreshes(packets, 396))
        self.assertEqual(self.source.path.read_bytes(), saved)

        claim = request(wire.COMPLETE_REQ, self.src, struct.pack('>I', 531), 103)
        reply = packet(self.left.handle_request(wire.COMPLETE_REQ, claim), 0x1D6E)
        self.assertEqual(struct.unpack_from('>Ii', reply, 12), (531, 0))
        cold_sender = PurchaseStore(self.source.path, self.src, self.source.policies,
                                    wall_clock=self.source.wall_clock, mono_clock=self.source.mono_clock)
        self.assertIn('531', cold_sender.state.achievements['completed'])
        self.assertEqual(Conditions(cold_sender.state, role).value(requirement), 2)

        new_send = self.send([(40103050, 1)], tick=104)
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, new_send)), (1, 0, self.dst))
        self.assertEqual(Conditions(self.source.state, role).value(requirement), 3)
        saved = self.source.path.read_bytes()
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, new_send)), (1, 0, self.dst))
        self.assertEqual(self.source.path.read_bytes(), saved)

        self.assertGreater(self.dest.state.social['flowers']['received'][0], 0)
        self.assertEqual(self.dest.state.social['flowers']['receipts'], [])
        draft = deepcopy(self.dest.state)
        draft.achievements['counters'].pop('364')
        self.dest._commit(draft)
        cold_receiver = PurchaseStore(self.dest.path, self.dst, self.dest.policies,
                                      wall_clock=self.dest.wall_clock, mono_clock=self.dest.mono_clock)
        self.assertEqual(Conditions(cold_receiver.state, role).value(catalog()['requirements']['364']), 3)
        receiver_initial = native_achievements.initial_packets(cold_receiver.state, role)
        receiver_state = next(p for p in receiver_initial if int.from_bytes(p[4:8], 'big') == 0x1D6B)
        self.assertIn(struct.pack('>IiI', 364, 0, 3), receiver_state)
        self.assertTrue(refreshes(receiver_initial, 364))

    def test_receiver_gift_count_recovers_from_committed_deliveries(self):
        import achievement_protocol as wire
        import native_achievements
        from achievement_progress import Conditions

        role = dict(career=5, level=70)
        requirement = catalog()['requirements']['364']
        legacy = deepcopy(self.dest.state)
        legacy.social['flowers'].update(sent=[0] * 5, received=[0] * 5, affinity={}, tongxin={},
                                        receipts=[], rewards=0, notice_until=0)
        legacy.achievements['counters']['364'] = 49
        self.dest._commit(legacy)
        legacy_receiver = PurchaseStore(self.dest.path, self.dst, self.dest.policies,
                                        wall_clock=self.dest.wall_clock, mono_clock=self.dest.mono_clock)
        self.assertEqual(Conditions(legacy_receiver.state, role).value(requirement), 49)

        draft = deepcopy(self.dest.state)
        invalid = deepcopy(draft)
        invalid.social['flowers']['received_gifts'] = -1
        with self.assertRaises(PurchaseError):
            self.dest._commit(invalid)
        self.right.active[2]._restore()

        before = self.right.achievements.sync(force=True)
        self.assertTrue(refreshes(before, 364))

        raw = self.send([(40103050, 1)], tick=300)
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, raw)), (1, 0, self.dst))
        self.assertEqual(self.dest.state.social['flowers']['received_gifts'], 50)
        self.assertEqual(self.dest.state.achievements['counters']['364'], 50)
        with patch.object(native_achievements.time, 'monotonic', return_value=10**12):
            packets = self.right.achievements.sync(force=True)
        self.assertIn(wire.build_requirement_value(364, 50), packets)
        self.assertFalse(refreshes(packets, 364))

        saved = [store.path.read_bytes() for store in (self.source, self.dest)]
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, raw)), (1, 0, self.dst))
        self.assertEqual(saved, [store.path.read_bytes() for store in (self.source, self.dest)])
        self.assertEqual(self.dest.state.social['flowers']['received_gifts'], 50)

        draft = deepcopy(self.dest.state)
        draft.achievements['counters'].pop('364')
        self.dest._commit(draft)
        cold_receiver = PurchaseStore(self.dest.path, self.dst, self.dest.policies,
                                      wall_clock=self.dest.wall_clock, mono_clock=self.dest.mono_clock)
        self.assertEqual(Conditions(cold_receiver.state, role).value(requirement), 50)
        initial = native_achievements.initial_packets(cold_receiver.state, role, now=self.now)
        initial_state = next(p for p in initial if int.from_bytes(p[4:8], 'big') == 0x1D6B)
        self.assertIn(struct.pack('>IiI', 364, 0, 50), initial_state)
        self.assertTrue(refreshes(initial, 364))

        self.right.active[2]._restore()
        claim = request(wire.COMPLETE_REQ, self.dst, struct.pack('>I', 2194), 301)
        finished, error, _ = struct.unpack_from('>IiI', packet(
            self.right.handle_request(wire.COMPLETE_REQ, claim), 0x1D6E), 12)
        self.assertEqual((finished, error), (2194, 0))
        cold_receiver = PurchaseStore(self.dest.path, self.dst, self.dest.policies,
                                      wall_clock=self.dest.wall_clock, mono_clock=self.dest.mono_clock)
        self.assertIn('2194', cold_receiver.state.achievements['completed'])
        self.assertEqual(Conditions(cold_receiver.state, role).value(requirement), 50)

    def test_tongxin_flower_achievements_follow_successful_single_send_quantity(self):
        import achievement_protocol as wire
        import native_achievements

        with patch.object(native_achievements.time,'monotonic',return_value=10**12):
            self.left.achievements.sync()
        raw = self.send([(40103050, 1)])
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, raw)), (1, 0, self.dst))
        counters = self.source.state.achievements['counters']
        self.assertNotIn('6627', counters)
        self.assertNotIn('6638', counters)
        self.assertNotIn('6627', self.dest.state.achievements.get('counters', {}))
        with patch.object(native_achievements.time,'monotonic',return_value=10**12+2):
            packets=self.left.achievements.sync()
        self.assertNotIn(wire.build_requirement_value(6638,1),packets)

        draft = deepcopy(self.source.state)
        self.source._deliver(draft, Offer('flower.quantity.fixture', 40103050, 9, 'points', 0, 1), 1)
        self.source._commit(draft)
        self.left.active[2]._restore()
        raw = self.send([(40103050, 9)], tick=101)
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, raw)), (1, 0, self.dst))
        counters = self.source.state.achievements['counters']
        self.assertNotIn('6627', counters)
        self.assertEqual(counters['6638'], 1)
        with patch.object(native_achievements.time,'monotonic',return_value=10**12+4):
            packets=self.left.achievements.sync()
        self.assertIn(wire.build_requirement_value(6638,1),packets)
        self.assertTrue(refreshes(packets,6638))

        draft = deepcopy(self.source.state)
        self.source._deliver(draft, Offer('flower.quantity.fixture', 40103033, 99, 'points', 0, 1), 1)
        self.source._commit(draft)
        self.left.active[2]._restore()
        raw = self.send([(40103033, 99)], tick=102)
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, raw)), (1, 0, self.dst))
        self.assertEqual(self.source.state.achievements['counters']['6647'], 1)
        with patch.object(native_achievements.time,'monotonic',return_value=10**12+6):
            packets=self.left.achievements.sync()
        self.assertIn(wire.build_requirement_value(6647,1),packets)
        self.assertTrue(refreshes(packets,6647))

        saved = {key: self.source.state.achievements['counters'].get(key, 0) for key in ('6638', '6647')}
        for store in (self.source, self.dest):
            draft = deepcopy(store.state)
            draft.social['tongxin'] = None
            store._commit(draft)
        self.left.active[2]._restore()
        raw = self.send([(40103050, 1)], tick=103)
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, raw)), (1, 0, self.dst))
        self.assertEqual({key: self.source.state.achievements['counters'].get(key, 0) for key in saved}, saved)

    def test_rejections_and_journal_recovery_preserve_one_transfer(self):
        saved = [store.path.read_bytes() for store in (self.source, self.dest)]
        self.assertFalse(self.left.handle_request(flowers.SEND, self.send([(40103050, 1)], owner=self.dst)))
        cases = [self.send([(40103050, 1)], recipient=self.src), self.send([(40103050, 5)]),
                 self.send([(40103050, 1), (40103050, 1)]), self.send([(40103033, 0)])]
        for raw in cases:
            self.assertLess(self.result(self.left.handle_request(flowers.SEND, raw))[1], 0)
        self.left.role['level'] = 60
        raw = self.send([(40103050, 1)], tick=201)
        self.assertLess(self.result(self.left.handle_request(flowers.SEND, raw))[1], 0)
        self.left.role['level'] = 61
        self.assertEqual(saved, [store.path.read_bytes() for store in (self.source, self.dest)])

        original = native_inventory_store.atomic_replace

        def fail_journal(src, dst):
            if Path(dst).name == 'offline_family_leadership.pending.json':
                raise OSError('journal unavailable')
            return original(src, dst)

        with patch.object(native_inventory_store, 'atomic_replace', side_effect=fail_journal):
            self.assertLess(self.result(self.left.handle_request(flowers.SEND, raw))[1], 0)
        self.assertEqual(saved, [store.path.read_bytes() for store in (self.source, self.dest)])
        self.assertEqual(self.dest.state.social['flowers'].get('received_gifts', 0), 0)

        def fail_receiver(src, dst):
            if Path(dst) == self.dest.path:
                raise OSError('receiver replace interrupted')
            return original(src, dst)

        with patch.object(native_inventory_store, 'atomic_replace', side_effect=fail_receiver):
            self.assertEqual(self.result(self.left.handle_request(flowers.SEND, raw)), (1, 0, self.dst))
        self.assertTrue((self.root / 'offline_family_leadership.pending.json').is_file())
        self.assertEqual(self.dest.state.social['flowers']['received_gifts'], 1)
        read_purchase_save(self.dest.path)
        self.assertFalse((self.root / 'offline_family_leadership.pending.json').exists())
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, raw)), (1, 0, self.dst))
        persisted = PurchaseStore(self.dest.path, self.dst, self.dest.policies)
        self.assertEqual(self.count(persisted, FRAGRANCE_ITEM), 1)
        self.assertEqual(persisted.state.social['flowers']['received_gifts'], 1)
        self.assertEqual(self.count(self.source, 40103050), 3)
        self.assertEqual(persisted.state.social['flowers']['received'][0], 30)
        self.assertEqual(self.source.state.achievements['counters']['396'], 1)
        self.assertEqual(persisted.state.achievements['counters']['364'], 1)

    def test_full_recipient_bag_preserves_both_roles_and_offline_retry_delivers(self):
        empty = deepcopy(self.dest.state)
        full = deepcopy(empty)
        sample = NormalItem(FRAGRANCE_ITEM, 1, 1, 0, flags=1)
        used = self.dest.inventory_guids(full)
        occupied = {item.position for item in full.items}
        for position in allocation_slots(sample, full.bag_slots):
            if position not in occupied:
                guid = self.dest.allocate_guid(full, used)
                used.add(guid)
                full.items.append(NormalItem(40103033, guid, 1, position, flags=1))
        self.dest._commit(full)
        saved = [store.path.read_bytes() for store in (self.source, self.dest)]
        raw = self.send([(40103050, 1)], mode=0)
        self.assertLess(self.result(self.left.handle_request(flowers.SEND, raw))[1], 0)
        self.assertEqual(saved, [store.path.read_bytes() for store in (self.source, self.dest)])

        self.dest._commit(empty)
        self.right.close()
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, raw)), (0, 0, self.dst))
        persisted = PurchaseStore(self.dest.path, self.dst, self.dest.policies)
        self.assertEqual(self.count(persisted, FRAGRANCE_ITEM), 1)
        self.assertEqual(persisted.state.social['flowers']['received'][0], 30)
        self.assertEqual(self.count(self.source, 40103050), 3)

    def test_flower_ranks_resolve_and_gift_to_local_actor_returned_by_native_listing(self):
        def rank(kind, edition=1, start=1, size=3, callback=0, actor=None):
            actor = self.src if actor is None else actor
            raw = request(flowers.RANK, actor, struct.pack('>IIIIQ', kind, edition, start, size, callback))
            result = packet(self.left.handle_request(flowers.RANK, raw), flowers.RANK_RESULT)
            header = struct.unpack_from('>iIiIIII', result, 12)
            self.assertEqual(header[:4], (0, kind, self.now, edition))
            self.assertEqual(header[5], start)
            end = 40 + 14 * header[6]
            self.assertEqual(struct.unpack_from('>iQ', result, end), (self.now, callback))
            self.assertEqual(CPU(result[8:]).run(0x3C97690), (0, len(result) - 8))
            self.assertNotEqual(CPU(result[8:-1]).run(0x3C97690)[0], 0)
            return header[4], [(actor, points) for actor, old, points in struct.iter_unpack('>QHi', result[40:end])]

        def my_rank(session, actor, kind, edition=1):
            raw = request(flowers.SELF_RANK, actor, struct.pack('>II', kind, edition))
            result = packet(session.handle_request(flowers.SELF_RANK, raw), flowers.SELF_RANK_RESULT)
            self.assertEqual(CPU(result[8:]).run(0x3C97690), (0, 32))
            self.assertEqual(struct.unpack_from('>IIi', result, 12), (kind, edition, 0))
            position, owner, previous, score = struct.unpack_from('>HQHi', result, 24)
            self.assertEqual((owner, previous), (actor, 0))
            return position, score

        self.assertEqual(rank(0x40), (0, []))
        self.assertEqual(self.left.handle_request(flowers.SELF_RANK,
            request(flowers.SELF_RANK, 0, struct.pack('>II', 0x40, 1))), [])
        self.assertFalse(any(fixture.op(reply) == flowers.RANK_RESULT for reply in self.left.handle_request(
            flowers.RANK, request(flowers.RANK, self.dst, struct.pack('>IIIIQ', 0x40, 2, 1, 3, 0)))))
        self.assertEqual(my_rank(self.right, self.dst, 0x40), (0, 0))
        saved = [store.path.read_bytes() for store in (self.source, self.dest)]
        self.assertEqual(rank(0x3F), (0, []))
        self.assertEqual(saved, [store.path.read_bytes() for store in (self.source, self.dest)])
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND, self.send([(40103050, 1)])))[1], 0)
        draft = deepcopy(self.dest.state)
        self.dest._deliver(draft, Offer('flower.rank.fixture', 40103033, 1, 'points', 0, 1), 1)
        self.dest._commit(draft)
        back = self.send([(40103033, 1)], owner=self.dst, recipient=self.src, tick=201)
        self.assertEqual(self.result(self.right.handle_request(flowers.SEND, back))[1], 0)

        for kind in flowers.RANK_STAT:
            first, second = (self.dst, self.src) if flowers.RANK_STAT[kind][0] == 'received' else (self.src, self.dst)
            self.assertEqual(rank(kind), (2, [(first, 30), (second, 1)]))
            self.assertEqual(rank(kind, edition=2), (0, []))
            self.assertEqual(my_rank(self.left, self.src, kind, edition=2), (0, 0))
            self.assertEqual(my_rank(self.right, self.dst, kind, edition=2), (0, 0))
        self.assertEqual(rank(0x40, edition=1, start=2, size=1, callback=0x123), (2, [(self.src, 1)]))
        self.assertEqual(rank(0x40, edition=0, start=4), (2, []))
        self.assertEqual(my_rank(self.right, self.dst, 0x40), (1, 30))
        self.assertEqual(my_rank(self.left, self.src, 0x40), (2, 1))

        _, leaders = rank(0x40)
        target, _ = leaders[0]
        callback = struct.pack('<II', 0x47, 0)
        raw = request(ACTOR_QUERY, self.src, struct.pack('>iQi', 1, target, len(callback)) + callback)
        names = packet(self.left.handle_request(ACTOR_QUERY, raw), ACTOR_INFO)
        self.assertIn(self.recipient['name'].encode('utf8') + b'\0', names)
        self.assertTrue(names.endswith(callback))
        self.assertEqual(self.result(self.left.handle_request(flowers.SEND,
            self.send([(40103050, 1)], recipient=target, tick=202)))[1], 0)
        self.assertEqual(rank(0x40)[1][0], (target, 60))
        self.assertEqual(self.count(self.dest, FRAGRANCE_ITEM), 2)

        self.now = week_start(self.now) + 604800
        self.assertEqual(rank(0x3F), (0, []))
        self.assertEqual(rank(0x40), (0, []))
        self.assertEqual(rank(0x4E)[1][0], (target, 60))
        for kind, edition, start, size in ((0x58, 2, 1, 3), (0x40, 3, 1, 3), (0x40, 2, 0, 3), (0x40, 2, 1, 101)):
            raw = request(flowers.RANK, self.src, struct.pack('>IIIIQ', kind, edition, start, size, 0))
            self.assertFalse(any(fixture.op(p) == flowers.RANK_RESULT
                                 for p in self.left.handle_request(flowers.RANK, raw)))


if __name__ == '__main__':
    unittest.main()
