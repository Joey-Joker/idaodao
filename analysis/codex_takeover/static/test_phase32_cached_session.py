"""真实会话验证三组神兵父子礼包、首末奖励、独立奖励和冷登录。"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from native_items import NormalItem
from native_purchase_store import Offer, PurchaseStore
from native_role_store import save_roles
from static import test_career_session_integration as flow
from static import test_native_gifts as wire


class CachedGiftSessionTests(unittest.TestCase):
    def setUp(self):
        self.clock = [100.]

        def clocked_store(*args, **kwargs):
            kwargs['wall_clock'] = lambda: 1795857600
            kwargs['mono_clock'] = lambda: self.clock[0]
            return PurchaseStore(*args, **kwargs)

        self.enterContext(patch('native_mall.PurchaseStore', clocked_store))
        self.base = flow.CareerSessionTests()
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        self.addCleanup(self.base.session.close)
        self.role = dict(self.base.session.roles.roles[0], career=5, level=160)
        save_roles(self.base.root / 'offline_roles.json', [self.role])
        self.session = self.base.fresh()
        self.base.login(self.session)
        self.base.select(self.session, self.role)
        self.addCleanup(lambda: self.session.close())
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.tick = 32000

    def count(self, template):
        return sum(item.count for item in self.store.state.items if item.template_id == template)

    def assert_use_success(self, packets):
        self.assertIsNotNone(packets)
        self.assertTrue(all(int.from_bytes(packet[:4], 'big') == len(packet) for packet in packets))
        result, = [packet for packet in packets if wire.op(packet) == 0x3e81]
        self.assertEqual(int.from_bytes(result[13:17], 'big', signed=True), 0, self.base.events)

    def open_and_replay(self, source, draws=(), bounds=()):
        self.clock[0] += 1
        item = next(item for item in self.store.state.items if item.template_id == source)
        self.tick += 1
        raw = wire.request(tick=self.tick, slot=item.position, actor=self.role['actor_id'])
        receipts = len(self.store.state.receipts)
        draw = Mock(side_effect=draws)
        with patch.object(self.session.gifts, 'randbelow', draw):
            self.assert_use_success(self.session.handle_request(0x3e80, raw))
        self.assertEqual(draw.call_args_list, [call(bound) for bound in bounds])
        self.assertEqual(len(self.store.state.receipts), receipts + 1)
        self.assertEqual(self.store.state.gift_ready_at[source], self.clock[0] + .2)
        expected = deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch.object(self.session.gifts, 'randbelow',
                          side_effect=AssertionError('同请求重放不得再次抽取')):
            self.assert_use_success(self.session.handle_request(0x3e80, raw))
        self.assertEqual(self.store.state, expected)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def parent_to_child_and_cold_login(self, parent, source, pool_id, total_weight,
                                       choice_count, last, parent_material, *, bonus=False):
        rule = self.session.gifts.catalog['items'][str(source)]
        self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                          rule['batch_max'], rule['cooldown_ms'], rule['binding']),
                         ('native_cached_random', 1, 0, 1, 200, 2))
        pool, = rule['cached_pools']
        self.assertEqual(pool['pool_id'], pool_id)
        groups = pool['groups']
        self.assertEqual(len(groups), 2 if bonus else 1)
        main = groups[0]
        self.assertEqual((main['probability'], main['rounds'], main['total_weight'], len(main['choices'])),
                         ({'numerator': 1, 'denominator': 1}, 1, total_weight, choice_count))
        self.assertEqual(main['choices'][0]['grants'],
                         [dict(template_id=1080101, count=1, bound=True, binding=0)])
        self.assertEqual(main['choices'][-1]['grants'],
                         [dict(template_id=last, count=1, bound=True, binding=0)])
        if bonus:
            extra = groups[1]
            self.assertEqual((extra['probability'], extra['rounds'], extra['total_weight']),
                             ({'numerator': 13421773, 'denominator': 134217728}, 1, 1))
            choice, = extra['choices']
            self.assertEqual(choice['grants'],
                             [dict(template_id=1082001, count=50, bound=True, binding=0)])

        # Seed only the two actual parent items in the fixture's system temporary save.
        proposed = deepcopy(self.store.state)
        proposed.items = [item for item in proposed.items if item.container != 2]
        offer = Offer(f'test.phase32.parent.{parent}', parent, 1, 'points', 0, 1)
        self.store._offer(offer)
        self.store._deliver(proposed, offer, 2)
        self.store._commit(proposed)
        self.mall._restore()
        wallets = deepcopy(self.store.state.wallets)
        pity = deepcopy(self.store.state.gift_pity)
        treasure = deepcopy(self.store.state.treasure_gift_draws)
        receipts = len(self.store.state.receipts)
        for opened in (1, 2):
            self.open_and_replay(parent)
            self.assertEqual(self.count(parent), 2 - opened)
            self.assertEqual(self.count(source), opened)
            self.assertEqual(self.count(1082001), parent_material * opened)
        child, = [item for item in self.store.state.items if item.template_id == source]
        self.assertEqual((child.count, child.flags), (2, 1))

        if bonus:
            branches = ((1080101, (0, 0, 0), (total_weight, 134217728, 1), 50),
                        (last, (total_weight - 1, 134217727), (total_weight, 134217728), 0))
        else:
            branches = ((1080101, (0,), (total_weight,), 0),
                        (last, (total_weight - 1,), (total_weight,), 0))
        for opened, (target, draws, bounds, extra_count) in enumerate(branches, 1):
            previous = self.count(target)
            materials = self.count(1082001)
            self.open_and_replay(source, draws, bounds)
            self.assertEqual(self.count(target), previous + 1)
            self.assertEqual(self.count(source), 2 - opened)
            self.assertEqual(self.count(1082001), materials + extra_count)
            self.assertEqual(self.store.state.wallets, wallets)
            self.assertEqual(self.store.state.gift_pity, pity)
            self.assertEqual(self.store.state.treasure_gift_draws, treasure)
        self.assertEqual(len(self.store.state.receipts), receipts + 4)
        self.assertEqual(self.count(1082001), 2 * parent_material + (50 if bonus else 0))
        for template in (1080101, last, 1082001):
            rewards = [item for item in self.store.state.items if item.template_id == template]
            self.assertTrue(rewards)
            self.assertTrue(all(isinstance(item, NormalItem) and item.flags == 1 for item in rewards))
        self.assertEqual(self.store.state.gift_ready_at, {source: self.clock[0] + .2})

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
        self.assertEqual(restored.wallets, wallets)
        self.assertEqual(restored.gift_pity, pity)
        self.assertEqual(restored.treasure_gift_draws, treasure)
        self.assertEqual(restored.receipts, expected.receipts)
        self.assertEqual(restored.gift_ready_at, expected.gift_ready_at)

    def test_2490553_to_2490554_first_last_bonus_hit_miss_and_cold_login(self):
        self.parent_to_child_and_cold_login(2490553, 2490554, 9900, 8439, 30, 1081103, 15, bonus=True)

    def test_2490591_to_2490592_first_last_and_cold_login(self):
        self.parent_to_child_and_cold_login(2490591, 2490592, 9906, 5634, 30, 1081103, 50)

    def test_2490614_to_2490615_first_and_1081203_last_and_cold_login(self):
        self.parent_to_child_and_cold_login(2490614, 2490615, 9912, 5637, 33, 1081203, 50)


if __name__ == '__main__':
    unittest.main()
