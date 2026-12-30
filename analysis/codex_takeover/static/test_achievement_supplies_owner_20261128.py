"""补给回执与额度只由当前存档会话发布，全部使用临时双 Store。"""
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

from static.identity import test_native_identity_supplies as fixture
from native_identity_supplies import SHOP, Supplies
from native_purchase_store import PurchaseError, PurchaseStore


class SuppliesOwnerTests(unittest.TestCase):
    def setUp(self):
        self.case = fixture.SuppliesTests(methodName='runTest')
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.f.c.npc_shops.extra_stocks = self.case.rt.stocks

    def external_update(self):
        f = self.case.f
        external = PurchaseStore(f.path, f.store.actor, f.policies, wall_clock=f.clock)
        draft = deepcopy(external.state)
        draft.wallets['silver'] += 1
        external._commit(draft)
        return external

    def limit_query(self):
        return fixture.request(0x37de, b'\x07', 901)

    def stock_query(self):
        return fixture.request(0x37de, struct.pack('>BiI', 9, 1, SHOP), 902)

    def assert_stale_query_rejected(self, raw):
        case = self.case
        external = self.external_update()
        before = case.f.path.read_bytes(), deepcopy(case.f.store.state), deepcopy(external.state)
        with patch.object(case.f.store, '_commit', side_effect=AssertionError('旧查询不得提交')):
            self.assertEqual(case.rt.handle_request(0x37de, raw), [])
        self.assertEqual((case.f.path.read_bytes(), case.f.store.state, external.state), before)

    def test_stale_purchase_replay_and_new_purchase_return_failure_without_snapshots(self):
        case = self.case
        case.open_shop()
        raw = case.buy_packet()
        case.rt.handle_request(0x37de, raw)
        external = self.external_update()
        before = case.f.path.read_bytes(), deepcopy(case.f.store.state), deepcopy(external.state)
        with (patch.object(case.f.store, '_commit', side_effect=AssertionError('旧购买不得提交')),
              patch.object(case.f.host.mall, 'snapshot_packets', side_effect=AssertionError('旧购买不得发布背包')),
              patch.object(case.f.host.mall, 'money', side_effect=AssertionError('旧购买不得发布钱包'))):
            for packet in (raw, case.buy_packet(flow=903)):
                with self.subTest(replay=packet == raw):
                    packets = case.rt.handle_request(0x37de, packet)
                    self.assertEqual(len(packets), 1)
                    self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), 0x37dd)
                    response = struct.unpack_from('>BQIiIiii', packets[0], 12)
                    self.assertEqual(response[:5], (2, case.npc, SHOP, 3623, 1))
                    self.assertEqual(response[-1], -1)
        self.assertEqual((case.f.path.read_bytes(), case.f.store.state, external.state), before)

    def test_stale_login_limit_query_cannot_return_before_owner_check(self):
        self.assertIsNone(self.case.rt.opened)
        self.assert_stale_query_rejected(self.limit_query())

    def test_stale_opened_limit_query_does_not_publish_old_quota(self):
        self.case.open_shop()
        self.case.rt.handle_request(0x37de, self.case.buy_packet())
        self.assert_stale_query_rejected(self.limit_query())

    def test_stale_stock_refresh_does_not_publish_old_stock(self):
        self.case.open_shop()
        self.case.rt.handle_request(0x37de, self.case.buy_packet())
        self.assert_stale_query_rejected(self.stock_query())

    def test_stale_snapshot_providers_reject_before_serializing_rows(self):
        case = self.case
        external = self.external_update()
        before = case.f.path.read_bytes(), deepcopy(case.f.store.state), deepcopy(external.state)
        for provider in (case.rt.limit_packets, lambda: case.rt.stocks(SHOP)):
            with self.subTest(provider=provider):
                with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                    provider()
        self.assertEqual(case.rt.stocks(999), [])
        self.assertEqual((case.f.path.read_bytes(), case.f.store.state, external.state), before)

    def test_stale_open_returns_existing_failure_without_opening_shop(self):
        case = self.case
        external = self.external_update()
        before = case.f.path.read_bytes(), deepcopy(case.f.store.state), deepcopy(external.state)
        packets = case.rt.handle_request(0x37de, case.open)
        self.assertIsNone(case.rt.opened)
        self.assertEqual(len(packets), 1)
        self.assertEqual(struct.unpack_from('>BQIi', packets[0], 12), (1, case.npc, SHOP, -1))
        self.assertEqual((case.f.path.read_bytes(), case.f.store.state, external.state), before)

    def test_stale_poll_closes_shop_without_publishing_old_quota(self):
        case = self.case
        case.open_shop()
        external = self.external_update()
        before = case.f.path.read_bytes(), deepcopy(case.f.store.state), deepcopy(external.state)
        with patch.object(case.f.store, '_commit', side_effect=AssertionError('旧轮询不得提交')):
            self.assertEqual(case.rt.poll_replies(), [])
        self.assertIsNone(case.rt.opened)
        self.assertEqual((case.f.path.read_bytes(), case.f.store.state, external.state), before)

    def test_stale_prepared_ui_is_revoked_before_successful_open(self):
        from npc_terrain import TerrainBridge, route_bridge_message
        from identity_supply_ui_bridge import SHELVES
        case = self.case
        terrain = TerrainBridge()
        sent = []
        terrain.bind(sent.append)
        terrain.activate(case.f.c.npcs.scene, case.f.host.mall.actor, case.f.c.travel.location['map_id'])
        case.rt.ui = terrain.enable_supply_ui(wall_clock=case.f.host.clock)
        case.open_shop()
        case.rt.poll_replies()
        context = next(message['payload'] for message in reversed(sent)
                       if message['type'] == 'identity_supply_ui_context' and message['payload'])
        proof = dict(context, kind='identity_supply_ui_result', ok=True,
                     shelf_ids=list(SHELVES), live_screen_verified=False)
        self.assertTrue(route_bridge_message(terrain, dict(type='send', payload=proof)))
        self.assertTrue(case.rt.local_ui_ready())
        self.assertFalse(case.rt.open_sent)
        external = self.external_update()
        before = case.f.path.read_bytes(), deepcopy(case.f.store.state), deepcopy(external.state)
        with patch.object(case.f.c.npc_shops, '_stocks', side_effect=AssertionError('旧准备状态不得发布货架')):
            self.assertEqual(case.rt.poll_replies(), [])
        self.assertIsNone(case.rt.opened)
        self.assertIsNone(case.rt.pending_open)
        self.assertIsNone(case.f.c.npc_shops.opened)
        self.assertFalse(case.rt.open_sent)
        self.assertFalse(case.rt.local_ui_ready())
        self.assertIsNone(sent[-1]['payload'])
        self.assertEqual((case.f.path.read_bytes(), case.f.store.state, external.state), before)

    def test_current_owner_and_reloaded_owner_replay_with_current_quota_without_writes(self):
        case = self.case
        case.open_shop()
        raw = case.buy_packet()
        case.rt.handle_request(0x37de, raw)
        case.rt.handle_request(0x37de, case.buy_packet(flow=904))
        for reloaded in (False, True):
            with self.subTest(reloaded=reloaded):
                if reloaded:
                    case.f.store = PurchaseStore(case.f.path, case.f.store.actor, case.f.policies, wall_clock=case.f.clock)
                    case.f.host.mall.store = case.f.store
                    case.rt = Supplies(case.f.host)
                    case.f.c.npc_shops.extra_stocks = case.rt.stocks
                    case.open_shop()
                before = case.f.path.read_bytes(), deepcopy(case.f.store.state)
                with patch.object(case.f.store, '_commit', side_effect=AssertionError('重放和查询不得重复扣款')):
                    packets = case.rt.handle_request(0x37de, raw)
                    purchase = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x37dd and p[12] == 2)
                    self.assertEqual(struct.unpack_from('>i', purchase, len(purchase) - 4)[0], 0)
                    limit = case.rt.handle_request(0x37de, self.limit_query())[0]
                    self.assertEqual(struct.unpack_from('>iIiii', limit, 17), (3623, 2, 0, 0, 7))
                    stock = case.rt.handle_request(0x37de, self.stock_query())[0]
                    self.assertEqual((int.from_bytes(stock[4:8], 'big'), stock[12]), (0x37dd, 9))
                    self.assertEqual(struct.unpack_from('>ii', stock, 13), (0, 1))
                    self.assertEqual(next(row.current_stock for row in case.rt.stocks(SHOP) if row.shelf_id == 3623), 6)
                self.assertEqual((case.f.path.read_bytes(), case.f.store.state), before)

    def test_save_read_io_errors_propagate_without_success_or_mutation(self):
        case = self.case
        case.open_shop()
        raw = case.buy_packet()
        case.rt.handle_request(0x37de, raw)
        before = case.f.path.read_bytes(), deepcopy(case.f.store.state)
        with patch('native_purchase_store.read_purchase_save', side_effect=OSError('supplies read unavailable')):
            for packet in (raw, self.limit_query(), self.stock_query()):
                with self.subTest(action=packet[28]):
                    with self.assertRaisesRegex(OSError, 'supplies read unavailable'):
                        case.rt.handle_request(0x37de, packet)
            with self.assertRaisesRegex(OSError, 'supplies read unavailable'):
                case.rt.poll_replies()
            with self.assertRaisesRegex(OSError, 'supplies read unavailable'):
                case.rt.handle_request(0x37de, case.open)
        self.assertEqual((case.f.path.read_bytes(), case.f.store.state), before)
        case.open_shop()
        self.assertTrue(case.rt.handle_request(0x37de, raw))
        self.assertEqual((case.f.path.read_bytes(), case.f.store.state), before)


if __name__ == '__main__':
    unittest.main()
