"""真实会话：上游礼包发放、随机开包、精确重放及临时档冷登录。"""
from copy import deepcopy
import unittest

from analysis.codex_takeover.static import test_career_session_integration as flow
from static import test_native_gifts as wire
from native_items import NormalItem
from native_purchase_store import Offer
from native_role_store import save_roles


class CachedGiftSessionTests(unittest.TestCase):
    def setUp(self):
        self.base = flow.CareerSessionTests()
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        self.role = dict(self.base.session.roles.roles[0], career=5, level=160)
        save_roles(self.base.root / "offline_roles.json", [self.role])
        self.session = self.base.fresh()
        self.base.login(self.session)
        self.base.select(self.session, self.role)
        self.addCleanup(self.session.close)
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.store.wall_clock = lambda: 1795857600
        self.clock = [100.]
        self.store.mono_clock = self.session.gifts.clock = lambda: self.clock[0]
        self.tick = 30000

    def open(self, source):
        item = next(item for item in self.store.state.items if item.template_id == source)
        self.tick += 1
        raw = wire.request(tick=self.tick, slot=item.position, actor=self.role["actor_id"])
        packets = self.session.handle_request(0x3e80, raw)
        self.assertEqual(wire.error(packets), 0)
        self.assertTrue(all(int.from_bytes(packet[:4], "big") == len(packet) for packet in packets))
        saved = self.store.path.read_bytes()
        self.session.gifts.randbelow = lambda n: self.fail("exact replay drew again")
        self.assertEqual(wire.error(self.session.handle_request(0x3e80, raw)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def parent_to_gift_and_cold_login(self, parent, source, received, first, last):
        proposed = deepcopy(self.store.state)
        proposed.items = [item for item in proposed.items if item.container != 2]
        offer = Offer("test.phase30.parent." + str(parent), parent, 1, "points", 0, 1)
        self.store._offer(offer)
        self.store._deliver(proposed, offer, 1)
        self.store._commit(proposed)
        self.mall._restore()
        wallets = dict(self.store.state.wallets)
        pity = deepcopy(self.store.state.gift_pity)
        treasure = deepcopy(self.store.state.treasure_gift_draws)
        self.open(parent)
        self.assertEqual(sum(item.count for item in self.store.state.items
                             if item.template_id == source), received)
        for randbelow, target in ((lambda n: 0, first), (lambda n: n - 1, last)):
            before = sum(item.count for item in self.store.state.items if item.template_id == target)
            self.clock[0] += 1
            self.session.gifts.randbelow = randbelow
            self.open(source)
            rewards = [item for item in self.store.state.items if item.template_id == target]
            self.assertEqual(sum(item.count for item in rewards), before + 1)
            self.assertTrue(all(isinstance(item, NormalItem) and item.flags == 1 for item in rewards))
        self.assertEqual(sum(item.count for item in self.store.state.items
                             if item.template_id == source), received - 2)
        self.assertEqual(self.store.state.wallets, wallets)
        self.assertEqual(self.store.state.gift_pity, pity)
        self.assertEqual(self.store.state.treasure_gift_draws, treasure)
        expected = deepcopy(self.store.state)
        self.session.close()
        cold = self.base.fresh()
        self.base.login(cold)
        self.base.select(cold, self.role)
        self.addCleanup(cold.close)
        restored = cold.active[2].store.state
        self.assertEqual(restored.wallets, expected.wallets)
        self.assertEqual(restored.gift_pity, expected.gift_pity)
        self.assertEqual(restored.treasure_gift_draws, expected.treasure_gift_draws)
        self.assertEqual(restored.receipts, expected.receipts)
        self.assertEqual(sorted(restored.items, key=lambda item: item.guid),
                         sorted(expected.items, key=lambda item: item.guid))

    def test_blue_parent_eighty_boxes_open_and_cold_login(self):
        self.parent_to_gift_and_cold_login(2490305, 1000724, 80, 110103, 131201)

    def test_purple_parent_ninety_nine_plus_twenty_one_boxes_open_and_cold_login(self):
        self.parent_to_gift_and_cold_login(2490306, 1000725, 120, 110602, 131202)

    def test_dye_parent_ten_boxes_open_and_cold_login(self):
        self.parent_to_gift_and_cold_login(2490500, 2490098, 10, 2490091, 2490093)
