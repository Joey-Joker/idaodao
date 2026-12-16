"""七种余下质料盒的真实会话首末交付、零冷却和冷登录。"""
from copy import deepcopy
import unittest
from unittest.mock import Mock, call, patch

from native_items import NormalItem
from native_purchase_store import Offer
from static import test_native_gifts as wire
from static import test_phase32_cached_session as previous


BOXES = {
    88302: (217, 3, 1080801, 1080803, 30, 0),
    1801057: (9953, 3, 1081001, 1081003, 1, 200),
    1801058: (9954, 3, 1081201, 1081203, 1, 200),
    2460008: (9952, 30, 1081201, 1081203, 1, 200),
    2490542: (9895, 30, 1081101, 1081103, 1, 200),
    2490667: (9919, 1425, 1080601, 1081203, 1, 200),
    2490757: (9894, 6, 1410012, 1410014, 1, 200),
}


class RemainingMaterialSessionTests(unittest.TestCase):
    setUp = previous.CachedGiftSessionTests.setUp
    count = previous.CachedGiftSessionTests.count
    assert_use_success = previous.CachedGiftSessionTests.assert_use_success

    def open_and_replay(self, source, ticket, total, cooldown):
        if cooldown:
            self.clock[0] += 1
        item = next(item for item in self.store.state.items if item.template_id == source)
        self.tick += 1
        raw = wire.request(tick=self.tick, slot=item.position, actor=self.role['actor_id'])
        receipts = len(self.store.state.receipts)
        draw = Mock(return_value=ticket)
        with patch.object(self.session.gifts, 'randbelow', draw):
            self.assert_use_success(self.session.handle_request(0x3e80, raw))
        self.assertEqual(draw.call_args_list, [call(total)])
        self.assertEqual(len(self.store.state.receipts), receipts + 1)
        if cooldown:
            self.assertEqual(self.store.state.gift_ready_at[source], self.clock[0] + .2)
        else:
            self.assertNotIn(source, self.store.state.gift_ready_at)
        expected = deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch.object(self.session.gifts, 'randbelow',
                          side_effect=AssertionError('精确重放不得再次抽奖')):
            self.assert_use_success(self.session.handle_request(0x3e80, raw))
        self.assertEqual(self.store.state, expected)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_seven_owned_sources_first_last_zero_cooldown_and_cold_login(self):
        proposed = deepcopy(self.store.state)
        proposed.items = [item for item in proposed.items if item.container != 2]
        for source in BOXES:
            offer = Offer(f'test.phase35.owned.{source}', source, 1, 'points', 0, 1)
            self.store._offer(offer)
            self.store._deliver(proposed, offer, 2)
        self.store._commit(proposed)
        self.mall._restore()
        original = deepcopy(self.store.state)
        expected_counts = {}
        for source, (pool_id, total, first, last, min_level, cooldown) in BOXES.items():
            with self.subTest(source=source):
                rule = self.session.gifts.catalog['items'][str(source)]
                self.assertEqual((rule['mode'], rule['binding'], rule['min_level'],
                                  rule['max_level'], rule['batch_max'], rule['cooldown_ms']),
                                 ('native_cached_random', 2, min_level, 0, 1, cooldown))
                self.assertEqual(rule['cached_pools'][0]['pool_id'], pool_id)
                start_clock = self.clock[0]
                for opened, (ticket, target) in enumerate(((0, first), (total - 1, last)), 1):
                    self.open_and_replay(source, ticket, total, cooldown)
                    expected_counts[target] = expected_counts.get(target, 0) + 1
                    self.assertEqual(self.count(source), 2 - opened)
                    for tid, count in expected_counts.items():
                        self.assertEqual(self.count(tid), count)
                if source == 88302:
                    self.assertEqual(self.clock[0], start_clock)
                for key in ('wallets', 'gift_pity', 'treasure_gift_draws'):
                    self.assertEqual(getattr(self.store.state, key), getattr(original, key))
        self.assertEqual(len(self.store.state.receipts), len(original.receipts) + 14)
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


if __name__ == '__main__':
    unittest.main()
