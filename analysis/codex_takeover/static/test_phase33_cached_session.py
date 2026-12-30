"""神兵福袋家族末三源：真实父子礼包、额外六项奖和冷登录。"""
from copy import deepcopy
import unittest

from native_items import NormalItem
from native_purchase_store import Offer
from static import test_phase32_cached_session as previous


class CachedGiftSessionTests(unittest.TestCase):
    setUp = previous.CachedGiftSessionTests.setUp
    count = previous.CachedGiftSessionTests.count
    assert_use_success = previous.CachedGiftSessionTests.assert_use_success
    open_and_replay = previous.CachedGiftSessionTests.open_and_replay
    parent_to_child_and_cold_login = previous.CachedGiftSessionTests.parent_to_child_and_cold_login

    def test_2490711_to_2490712_first_last_and_cold_login(self):
        self.parent_to_child_and_cold_login(2490711, 2490712, 9925, 5808, 36, 1081003, 50)

    def test_2490867_to_2490868_first_last_and_cold_login(self):
        self.parent_to_child_and_cold_login(2490867, 2490868, 9963, 375, 36, 1081003, 50)

    def test_2490870_parent_six_way_bonus_first_last_and_miss_survive_cold_login(self):
        source = 2490871
        rule = self.session.gifts.catalog['items'][str(source)]
        self.assertEqual((rule['mode'], rule['min_level'], rule['batch_max'],
                          rule['cooldown_ms'], rule['binding']),
                         ('native_cached_random', 1, 1, 200, 2))
        pool, = rule['cached_pools']
        self.assertEqual(pool['pool_id'], 9968)
        main, extra = pool['groups']
        self.assertEqual((main['total_weight'], len(main['choices'])), (585, 21))
        self.assertEqual((extra['probability'], extra['total_weight'], len(extra['choices'])),
                         (dict(numerator=5368709, denominator=268435456), 12, 6))
        proposed = deepcopy(self.store.state)
        proposed.items = [item for item in proposed.items if item.container != 2]
        offer = Offer('test.phase33.parent.2490870', 2490870, 1, 'points', 0, 1)
        self.store._offer(offer)
        self.store._deliver(proposed, offer, 3)
        self.store._commit(proposed)
        self.mall._restore()
        wallets = deepcopy(self.store.state.wallets)
        pity = deepcopy(self.store.state.gift_pity)
        treasure = deepcopy(self.store.state.treasure_gift_draws)
        receipts = len(self.store.state.receipts)
        for count in range(1, 4):
            self.open_and_replay(2490870)
            self.assertEqual(self.count(source), count)
            self.assertEqual(self.count(2490873), count)
            self.assertEqual(self.count(1082001), count * 100)
        branches = (
            (1080601, 1081501, (0, 0, 0), (585, 268435456, 12)),
            (1801185, 1081603, (584, 5368708, 11), (585, 268435456, 12)),
            (1801185, None, (584, 5368709), (585, 268435456)),
        )
        for opened, (target, bonus, draws, bounds) in enumerate(branches, 1):
            old = self.count(target)
            rare = {tid: self.count(tid) for tid in (1081501, 1081502, 1081503,
                                                    1081601, 1081602, 1081603)}
            self.open_and_replay(source, draws, bounds)
            self.assertEqual(self.count(target), old + 1)
            self.assertEqual(self.count(source), 3 - opened)
            for tid, count in rare.items():
                self.assertEqual(self.count(tid), count + (tid == bonus))
            self.assertEqual(self.count(2490873), 3)
            self.assertEqual(self.count(1082001), 300)
            self.assertEqual(self.store.state.wallets, wallets)
            self.assertEqual(self.store.state.gift_pity, pity)
            self.assertEqual(self.store.state.treasure_gift_draws, treasure)
        self.assertEqual(len(self.store.state.receipts), receipts + 6)
        for tid in (1080601, 1801185, 1081501, 1081603, 1082001, 2490873):
            rewards = [item for item in self.store.state.items if item.template_id == tid]
            self.assertTrue(rewards)
            self.assertTrue(all(isinstance(item, NormalItem) and item.flags == 1 for item in rewards))
        expected = deepcopy(self.store.state)
        self.session.close()
        self.session = self.base.fresh()
        self.base.login(self.session)
        self.base.select(self.session, self.role)
        self.mall = self.session.active[2]
        self.store = self.mall.store
        restored = self.store.state
        self.assertEqual(sorted(restored.items, key=lambda item: item.guid),
                         sorted(expected.items, key=lambda item: item.guid))
        self.assertEqual(restored.wallets, expected.wallets)
        self.assertEqual(restored.gift_pity, expected.gift_pity)
        self.assertEqual(restored.treasure_gift_draws, expected.treasure_gift_draws)
        self.assertEqual(restored.receipts, expected.receipts)
        self.assertEqual(restored.gift_ready_at, expected.gift_ready_at)
