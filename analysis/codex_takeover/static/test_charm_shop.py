"""魅力随身商店原货架、门槛、限购和事务回归；仅使用临时角色。"""
import ast
from copy import deepcopy
from datetime import datetime
import unittest
from unittest.mock import patch

from achievement_state import ensure
import charm_shop
from mall_period_policy import LOCAL_TIME
from native_items import NormalItem
from native_purchase_store import PurchaseStore
import dungeon_journal
from test_native_market import MarketTests, error, op
from test_npc_shops import req


class CharmShopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        MarketTests.setUpClass()

    def setUp(self):
        self.case = MarketTests()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.market, self.store = self.case.market, self.case.mall.store
        self.market.role = dict(level=140)
        self.now = int(datetime(2026, 11, 21, 12, tzinfo=LOCAL_TIME).timestamp())
        self.store.wall_clock = lambda: self.now
        self.sequence = 10000

    def buy(self, shelf, count=1, sequence=None):
        self.sequence += 1
        return self.case.buy(charm_shop.SHOP, shelf, count, self.sequence if sequence is None else sequence)

    def prepare(self, *, plot=True):
        draft = deepcopy(self.store.state)
        draft.items = []
        draft.wallets['bound_silver'] = 10**12
        draft.wallets['family_salary_charm'] = 72000
        draft.welfare['total'] = 90
        progress = ensure(draft)
        for row in charm_shop.catalog()['shelves'].values():
            expr, _ = charm_shop.condition(row['source']['buy_condition'])
            if expr is None:
                continue
            for node in ast.walk(expr):
                if not isinstance(node, ast.Call) or not node.args:
                    continue
                value = node.args[0].value
                if node.func.id == 'IsCollectFashionForever':
                    draft.fashion_owned[value] = 0
                elif node.func.id == 'IsAchvComplete':
                    progress['completed'][str(value)] = self.now
                elif node.func.id == 'LuaGetShenBingTotalLv':
                    draft.shenbing['rows'][value] = dict(level=16, zhiliao={}, zhuhun=0)
        if plot:
            for boss in range(1, 4):
                dungeon_journal.death(draft, 7001, 10899, boss, [], final=boss == 3, now=self.now)
        self.store._commit(draft)
        self.case.mall._restore()

    def test_original_all_shelves_open_and_every_supported_item_purchases_once(self):
        self.prepare()
        self.assertTrue(self.market.allowed_shop(4081))
        self.assertEqual(len(self.market.stocks(4081)), 144)
        supported = [stock.shelf_id for stock in self.market.stocks(4081) if stock.shelf_id in self.market.offers]
        self.assertEqual(len(supported), 144)
        replies = self.market.handle_request(0x37de, req(1, 0, 4081))
        self.assertEqual([op(p) for p in replies], [0x37dd, 0x37dd])
        from mall.emulate_empty_actor import CPU, STREAM
        for packet in replies:
            cpu = CPU(packet[12:])
            cpu.reg.update(rdx=0x37dd, r8=STREAM)
            self.assertEqual(cpu.run(0x3A66CF0), (0, len(packet)-12))
        for shelf in supported:
            with self.subTest(shelf=shelf):
                self.case.save_bag([])
                row = self.market.catalog['shelves'][str(shelf)]
                before = self.store.state.wallets['bound_silver']
                sequence = shelf + 100000
                self.assertEqual(error(self.buy(shelf, sequence=sequence)), 0)
                item, = self.store.state.items
                self.assertEqual((item.template_id, item.flags), (row['item_id'], 1))
                self.assertEqual(item.count if type(item) is NormalItem else 1, 1)
                self.assertEqual(self.store.state.wallets['bound_silver'], before-row['costs'][0]['cost_param1'])
                saved = self.store.path.read_bytes()
                self.assertEqual(error(self.buy(shelf, sequence=sequence)), 0)
                self.assertEqual(self.store.path.read_bytes(), saved)
        cold = PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        self.assertEqual(cold.state.receipts, self.store.state.receipts)
        self.assertEqual(cold.state.wallets, self.store.state.wallets)

    def test_plot_shop_uses_committed_completion_and_syncs_after_cold_login(self):
        from types import SimpleNamespace
        from native_charm import Charm
        from mall.emulate_empty_actor import CPU, OUTPUT
        self.prepare(plot=False)
        coordinator = SimpleNamespace(active=[None, None, self.case.mall], scene_ready=True,
            cultivation=SimpleNamespace(_condition_state_sent=True))
        charm = Charm(coordinator, lambda *args, **kw: None)

        def status():
            packet = next(p for p in charm.sync(force=True) if op(p) == 0x4F6C)
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(0x38F3320), (0, 8))
            self.assertEqual(cpu.read(OUTPUT, 4), 3131)
            for length in range(8):
                self.assertNotEqual(CPU(packet[12:12+length]).run(0x38F3320)[0], 0)
            return cpu.read(OUTPUT + 4, 4)

        self.assertEqual(status(), 0)
        before = self.store.path.read_bytes()
        self.assertNotEqual(error(self.buy(7716)), 0)
        self.assertEqual(self.store.path.read_bytes(), before)
        draft = deepcopy(self.store.state)
        dungeon_journal.death(draft, 8001, 10899, 1, [], now=self.now)
        dungeon_journal.death(draft, 8001, 10899, 2, [], now=self.now)
        self.store._commit(draft)
        self.assertEqual(status(), 0)
        self.assertNotEqual(error(self.buy(7716)), 0)
        draft = deepcopy(self.store.state)
        dungeon_journal.death(draft, 8001, 10899, 3, [], final=True, now=self.now)
        before = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('fixture plot completion save')):
            with self.assertRaisesRegex(OSError, 'fixture plot completion save'):
                self.store._commit(draft)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(status(), 0)
        self.assertNotEqual(error(self.buy(7716)), 0)
        self.store._commit(draft)
        self.assertEqual(status(), 2)
        cold = PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        self.case.mall.store = self.store = cold
        self.assertEqual(status(), 2)
        before = cold.state.wallets['bound_silver']
        row = self.market.catalog['shelves']['7716']
        self.assertEqual(error(self.buy(7716, sequence=90001)), 0)
        self.assertEqual(cold.state.wallets['bound_silver'], before-row['costs'][0]['cost_param1'])
        self.assertEqual([(i.template_id, i.flags) for i in cold.state.items], [(row['item_id'], 1)])
        saved = cold.path.read_bytes()
        self.assertEqual(error(self.buy(7716, sequence=90001)), 0)
        self.assertEqual(cold.path.read_bytes(), saved)
        other = PurchaseStore(cold.path.with_name('other.json'), cold.actor + 1, cold.policies)
        self.assertEqual(charm_shop.plot_status(other.state), 0)
        from native_purchase_store import PurchaseError
        with self.assertRaises(PurchaseError):
            charm_shop.check(row, other.state, dict(level=150))

    def test_exact_charm_threshold_monthly_refresh_and_permanent_limit(self):
        draft = deepcopy(self.store.state)
        draft.wallets['bound_silver'] = 10**12
        draft.wallets['family_salary_charm'] = 26999
        self.store._commit(draft)
        before = self.store.path.read_bytes()
        self.assertNotEqual(error(self.buy(19200)), 0)
        self.assertEqual(self.store.path.read_bytes(), before)
        draft = deepcopy(self.store.state)
        draft.wallets['family_salary_charm'] = 27000
        self.store._commit(draft)
        self.assertEqual(error(self.buy(19200, sequence=101)), 0)
        self.assertNotEqual(error(self.buy(19200)), 0)
        boundary = int(datetime(2026, 12, 1, 0, 1, tzinfo=LOCAL_TIME).timestamp())
        self.now = boundary-1
        self.assertNotEqual(error(self.buy(19200)), 0)
        self.now = boundary
        self.assertEqual(error(self.buy(19200)), 0)
        self.assertEqual(next(row['bought'] for row in self.market.limit_rows() if row['shelf_id']==19200), 1)
        self.assertEqual(error(self.buy(42299)), 0)
        self.now = int(datetime(2027, 1, 1, 0, 1, tzinfo=LOCAL_TIME).timestamp())
        self.assertNotEqual(error(self.buy(42299)), 0)
        saved = self.store.path.read_bytes()
        self.assertEqual(error(self.buy(19200, sequence=101)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_purchase_checks_signin_level_achievement_and_permanent_fashion(self):
        self.prepare()
        for shelf, field, value in ((7709, 'signin', 6), (7734, 'level', 40),
                                     (7717, 'achievement', 1032), (7747, 'fashion', 1362),
                                     (9017, 'shenbing', 1)):
            with self.subTest(shelf=shelf):
                before = deepcopy(self.store.state)
                draft = deepcopy(before)
                if field == 'signin': draft.welfare['total'] = value
                elif field == 'level': self.market.role['level'] = value
                elif field == 'achievement': del draft.achievements['completed'][str(value)]
                elif field == 'fashion': draft.fashion_owned[value] = self.now + 86400
                else: draft.shenbing['rows'][value]['level'] = 15
                self.store._commit(draft)
                saved = self.store.path.read_bytes()
                self.assertNotEqual(error(self.buy(shelf)), 0)
                self.assertEqual(self.store.path.read_bytes(), saved)
                self.store._commit(before)
                self.market.role['level'] = 140
                self.assertEqual(error(self.buy(shelf)), 0)

    def test_disk_failure_full_bag_and_foreign_shelf_are_atomic(self):
        self.prepare()
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('fixture charm shop save failure')):
            with self.assertRaisesRegex(OSError, 'fixture charm shop save failure'):
                self.buy(7738)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertNotEqual(error(self.buy(18001)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        draft = deepcopy(self.store.state)
        draft.items = [NormalItem(2220250, 0x7000000000000000+i, 1, i) for i in range(32)]
        self.store._commit(draft)
        saved = self.store.path.read_bytes()
        self.assertNotEqual(error(self.buy(7738)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
