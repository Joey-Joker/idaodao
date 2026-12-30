"""六种质料盒的真实会话交付、同名区别、冷登录及原销售守卫。"""
from copy import deepcopy
import unittest

from native_items import NormalItem
from native_mall_catalog import CatalogError
from native_purchase_store import Offer
from static import test_phase32_cached_session as previous


BOXES = {
    1001450: (9951, 6, 1081301, 1081303),
    2490509: (9894, 6, 1410012, 1410014),
    2490395: (9886, 780, 1080601, 1081103),
    2490560: (9901, 1689, 1080601, 1081103),
    2490396: (9887, 6750, 1080101, 1080503),
    2490561: (9902, 6750, 1080101, 1080503),
}


class CachedMaterialSessionTests(unittest.TestCase):
    setUp = previous.CachedGiftSessionTests.setUp
    count = previous.CachedGiftSessionTests.count
    assert_use_success = previous.CachedGiftSessionTests.assert_use_success
    open_and_replay = previous.CachedGiftSessionTests.open_and_replay

    def test_six_owned_sources_first_last_exact_rewards_and_cold_login(self):
        proposed = deepcopy(self.store.state)
        proposed.items = [item for item in proposed.items if item.container != 2]
        # 仅在系统临时存档放入已拥有的源道具，不推断商城或父礼包来源。
        for source in BOXES:
            offer = Offer(f'test.phase34.owned.{source}', source, 1, 'points', 0, 1)
            self.store._offer(offer)
            self.store._deliver(proposed, offer, 2)
        self.store._commit(proposed)
        self.mall._restore()
        original = deepcopy(self.store.state)
        expected_counts = {}
        for source, (pool_id, total, first, last) in BOXES.items():
            with self.subTest(source=source):
                rule = self.session.gifts.catalog['items'][str(source)]
                self.assertEqual((rule['mode'], rule['binding'], rule['min_level'],
                                  rule['max_level'], rule['batch_max'], rule['cooldown_ms']),
                                 ('native_cached_random', 2, 1, 0, 1, 200))
                self.assertEqual(rule['cached_pools'][0]['pool_id'], pool_id)
                for opened, (ticket, target) in enumerate(((0, first), (total - 1, last)), 1):
                    self.open_and_replay(source, (ticket,), (total,))
                    expected_counts[target] = expected_counts.get(target, 0) + 1
                    self.assertEqual(self.count(source), 2 - opened)
                    for tid, count in expected_counts.items():
                        self.assertEqual(self.count(tid), count)
                self.assertEqual(self.store.state.wallets, original.wallets)
                self.assertEqual(self.store.state.gift_pity, original.gift_pity)
                self.assertEqual(self.store.state.treasure_gift_draws, original.treasure_gift_draws)
        self.assertEqual(len(self.store.state.receipts), len(original.receipts) + 12)
        for target in expected_counts:
            awarded = [item for item in self.store.state.items if item.template_id == target]
            self.assertTrue(awarded)
            self.assertTrue(all(isinstance(item, NormalItem) and item.flags == 1 for item in awarded))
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
        for key in ('wallets', 'receipts', 'gift_ready_at', 'gift_pity', 'treasure_gift_draws'):
            self.assertEqual(getattr(restored, key), getattr(expected, key))

    def test_original_closed_sale_and_activity_guards_still_refuse_before_write(self):
        state = deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        for product, reason in ((11540, 'sale_ended'), (11491, 'draw_ticket_activity_unavailable')):
            with self.subTest(product=product):
                with self.assertRaisesRegex(CatalogError, '^' + reason + '$'):
                    self.mall.catalog.quote(dict(commodity_id=product), now=1795857600, level=160)
                self.assertEqual(self.store.state, state)
                self.assertEqual(self.store.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
