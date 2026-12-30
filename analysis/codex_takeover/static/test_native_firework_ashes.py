"""Six original firework effects through the normal bag-use and scene paths."""
import json
import struct
import unittest
from copy import deepcopy
from unittest.mock import patch

from native_firework_ashes import ITEMS, NOTICES
from native_purchase_store import Offer
from native_role_store import save_roles
from static import test_career_session_integration as roles
from static import test_native_gifts as gifts
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.protocol.buff_codec_oracle import removed_pairs


EXPECTED = {
    2410326: (400674, 610),
    10501271: (400617, 81),
    2020031: (400995, 300),
    2020016: (400859, 14400),
    2020017: (400860, 3600),
    2020018: (400861, 7200),
}


class FireworkAshTests(unittest.TestCase):
    def setUp(self):
        self.case = roles.CareerSessionTests()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.role = dict(self.case.session.roles.roles[0], career=5, level=150)
        self.actor = self.role['actor_id']
        self.now = 1795053600
        self.enter(ready=False)

    def enter(self, *, ready=True):
        save_roles(self.case.root / 'offline_roles.json', [self.role])
        self.session = self.case.fresh()
        self.case.login(self.session)
        self.case.select(self.session, self.role)
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.store.wall_clock = lambda: self.now
        self.session.gifts.clock = lambda: self.now - 1795053500
        return self.ready() if ready else []

    def ready(self):
        body = struct.pack('>III', self.session.travel.location['map_id'], 0, 0)
        return self.session.handle_request(0xd47, roles.partner_request(0xd47, self.actor, body))

    def seed(self, *tids):
        state = deepcopy(self.store.state)
        for tid in tids:
            self.store._deliver(state, Offer(f'firework.fixture.{tid}', tid, 2, 'points', 0, 1), 1)
        self.store._commit(state)
        self.mall._restore()

    def raw(self, tid, tick):
        item = next(i for i in self.store.state.items if i.template_id == tid)
        return gifts.request(tick, item.position, self.actor)

    def use(self, tid, tick):
        return self.session.handle_request(0x3e80, self.raw(tid, tick))

    def count(self, tid):
        return sum(i.count for i in self.store.state.items if i.template_id == tid)

    def added(self, packets):
        decoded = {}
        for packet in packets:
            if roles.op(packet) != 0x161:
                continue
            body = packet[12:]
            cpu = CPU(body)
            self.assertEqual(cpu.run(0x3bf05b0), (0, len(body)))
            self.assertEqual(cpu.read(OUTPUT, 8), self.actor)
            self.assertEqual(cpu.read(OUTPUT+16, 8), self.actor)
            decoded[cpu.read(OUTPUT+12, 4)] = cpu.read(OUTPUT+24, 4), cpu.read(OUTPUT+29, 4)
        return decoded

    @staticmethod
    def removed(packets):
        return dict(pair for packet in packets if roles.op(packet) == 0x162 for pair in removed_pairs(packet))

    def test_each_effect_consumes_one_and_survives_relogin_with_original_remaining_time(self):
        self.assertEqual({tid: (buff, seconds) for tid, (buff, seconds, _) in ITEMS.items()}, EXPECTED)
        self.seed(*EXPECTED)
        previous = json.loads(self.store.path.read_bytes())
        previous['version'] = 134
        self.store.path.write_text(json.dumps(previous), encoding='utf8')
        self.assertEqual(self.added(self.enter()), {})
        initial_wallet = dict(self.store.state.wallets)
        for index, (tid, (buff, seconds)) in enumerate(EXPECTED.items(), 1):
            with self.subTest(tid=tid):
                start = self.now
                raw = self.raw(tid, index)
                sent = self.session.handle_request(0x3e80, raw)
                self.assertEqual(gifts.error(sent), 0)
                active = self.added(sent)
                self.assertEqual({key: value[1] for key, value in active.items()}, {buff: seconds*1000})
                self.assertEqual(self.store.state.firework_ashes, {buff:start+seconds})
                self.assertEqual(self.count(tid), 1)
                saved = self.store.path.read_bytes()
                self.assertEqual(gifts.error(self.session.handle_request(0x3e80, raw)), 0)
                self.assertEqual(self.store.path.read_bytes(), saved)
                self.now += 1
                active = self.added(self.enter())
                serial, remaining = active[buff]
                self.assertEqual(remaining, (seconds-1)*1000)
                self.assertEqual(self.count(tid), 1)
                self.now = start + seconds - 1
                self.assertEqual(self.removed(self.session.timed_appearance.sync()), {})
                self.now += 1
                self.assertEqual(self.removed(self.session.timed_appearance.sync()), {buff:serial})
                self.assertEqual(self.added(self.enter()), {})
        self.assertEqual(self.store.state.wallets, initial_wallet)

    def test_fragrance_and_bliss_flower_exclude_each_other_across_reload(self):
        from native_bliss_flower import BLOCKED, FRAGRANCE, FRAGRANCE_ITEM, FRAGRANCE_SECONDS, ITEM, LINGERING

        self.seed(FRAGRANCE_ITEM, ITEM)
        before = self.store.path.read_bytes()
        self.assertLess(gifts.error(self.use(FRAGRANCE_ITEM, 40)), 0)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.ready()
        before = self.store.path.read_bytes()
        raw = self.raw(FRAGRANCE_ITEM, 41)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('fragrance save failed')):
            io_failed = self.session.handle_request(0x3e80, raw)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.session.timed_appearance.published, {})

        result = self.session.handle_request(0x3e80, raw)
        self.assertEqual(gifts.error(result), 0)
        self.assertEqual({buff: remaining for buff, (_, remaining) in self.added(result).items()},
                         {FRAGRANCE: FRAGRANCE_SECONDS * 1000})
        self.assertEqual(self.count(FRAGRANCE_ITEM), 1)
        deadline = self.now + FRAGRANCE_SECONDS
        self.assertEqual(self.store.state.firework_ashes[FRAGRANCE], deadline)
        self.now += 4
        saved = self.store.path.read_bytes()
        replay = self.session.handle_request(0x3e80, raw)
        self.assertEqual(gifts.error(replay), 0)
        self.assertEqual(self.added(replay), {})
        blocked = self.use(FRAGRANCE_ITEM, 42)
        self.assertLess(gifts.error(blocked), 0)
        self.assertTrue(any(BLOCKED.encode() in packet for packet in blocked))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.added(self.enter())[FRAGRANCE][1], (FRAGRANCE_SECONDS - 4) * 1000)

        saved = self.store.path.read_bytes()
        blocked = self.use(ITEM, 43)
        self.assertLess(gifts.error(blocked), 0)
        self.assertTrue(any(BLOCKED.encode() in packet for packet in blocked))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.now = deadline
        self.assertEqual(set(self.removed(self.session.poll_replies())), {FRAGRANCE})
        result = self.use(ITEM, 44)
        self.assertEqual(gifts.error(result), 0)
        self.assertIn(LINGERING, self.added(result))
        blocked = self.use(FRAGRANCE_ITEM, 45)
        self.assertLess(gifts.error(blocked), 0)
        self.assertTrue(any(BLOCKED.encode() in packet for packet in blocked))
        self.assertEqual((self.count(FRAGRANCE_ITEM), self.count(ITEM)), (1, 1))

    def test_level_scene_conflicts_coexistence_and_atomic_failure(self):
        self.role['level'] = 29
        self.enter(ready=False)
        self.seed(*EXPECTED)
        before = self.store.path.read_bytes()
        self.assertLess(gifts.error(self.use(10501271, 10)), 0)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.ready()
        before = self.store.path.read_bytes()
        self.assertLess(gifts.error(self.use(2020031, 11)), 0)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.role['level'] = 30
        self.enter()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated firework save failure')):
            before = self.store.path.read_bytes()
            io_failed = self.use(10501271, 12)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
            self.assertEqual(self.store.path.read_bytes(), before)
            self.assertEqual(self.session.timed_appearance.published, {})
        self.assertEqual(gifts.error(self.use(10501271, 12)), 0)
        self.assertEqual(gifts.error(self.use(2020031, 13)), 0)
        self.assertEqual(gifts.error(self.use(2020016, 14)), 0)
        self.assertEqual(set(self.store.state.firework_ashes), {400617, 400995, 400859})
        before = self.store.path.read_bytes()
        for index, (item, notice) in enumerate(((2410326, NOTICES[0]), (2020017, NOTICES[1]),
                                               (2020018, NOTICES[1])), 20):
            result = self.use(item, index)
            self.assertLess(gifts.error(result), 0)
            self.assertTrue(any(notice.encode() in packet for packet in result))
            self.assertEqual(self.count(item), 2)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.now += 81
        self.assertEqual(set(self.removed(self.session.timed_appearance.sync())), {400617})
        self.assertEqual(gifts.error(self.use(2410326, 23)), 0)
        self.assertEqual(set(self.store.state.firework_ashes), {400674, 400995, 400859})
