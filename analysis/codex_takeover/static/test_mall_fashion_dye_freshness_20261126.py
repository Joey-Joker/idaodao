"""染色回执的新鲜度、真实待恢复事务和IO失败应答；角色只写系统临时目录。"""
from copy import copy, deepcopy
from dataclasses import replace
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fashion_dye_protocol import build_dye_result, decode_dye
from fashion_protocol import build_set_wire
from native_fashion import Fashion
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
import native_purchase_store as persistence
from native_purchase_store import PurchaseStore
from static.mall.test_dyes_five_agents_20261125 import basic_request

ACTOR = 0x10000034FA033
MATERIAL, FASHION = 2490091, 8272


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class FashionDyeFreshnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='mall_fashion_dye_freshness_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.inventory_path = self.root / f'role_inventory_{ACTOR}.json'
        self.events = []
        self.role = dict(actor_id=ACTOR, career=5, level=150, model=bytes(264).hex())
        self.connect()
        state = deepcopy(self.mall.store.state)
        state.items = [NormalItem(MATERIAL, 1, 100, 0, flags=1)]
        state.next_guid = max(state.next_guid, 2)
        state.fashion_owned = {FASHION: 0}
        ids = [0] * 35
        ids[2] = FASHION
        state.fashion_sets = {1: build_set_wire(ids).hex()}
        state.fashion_active = 1
        self.mall.store._commit(state)
        self.mall._restore()

    def connect(self):
        effect = SimpleNamespace(powers={0: (100, 1000), 1: (100, 1000)},
                                 ready_at={}, clock=lambda: 1000.0)
        items = SimpleNamespace(actor=ACTOR, save_path=self.inventory_path, equipment=(),
                                bag=SimpleNamespace(items={}, effect_handler=effect),
                                transfers=SimpleNamespace(stack_limits={}))
        emit = lambda event, **data: self.events.append((event, data))
        self.mall = Mall(items, 'dye-freshness', emit, catalog=self.catalog, role=self.role)
        self.path = self.mall.store.path
        self.fashion = Fashion(self.mall, self.role, emit)

    def apply(self, packet):
        return self.fashion.handle_request(0x48A, packet)

    def stock(self, items=None):
        return sum(item.count for item in (self.mall.store.state.items if items is None else items)
                   if item.template_id == MATERIAL)

    def cold_store(self):
        return PurchaseStore(self.path, ACTOR, self.mall.store.policies)

    def assert_success(self, replies, callback):
        self.assertEqual([packet for packet in replies if opcode(packet) == 0x48B],
                         [build_dye_result(callback)])
        cold = self.cold_store()
        wardrobe = copy(self.fashion)
        wardrobe.mall = SimpleNamespace(store=cold)
        self.assertEqual([packet for packet in replies if opcode(packet) == 0x48C],
                         [wardrobe.initial()])
        expected = self.mall.snapshot_packets(cold.state)
        self.assertEqual(replies[:len(expected)], expected)

    def assert_failure(self, replies, callback):
        self.assertEqual(replies, [build_dye_result(callback, error=-120008)])

    def family_stock(self, count, *, pending=False):
        store = self.mall.store
        proposed = deepcopy(store.state)
        proposed.items = [replace(item, count=count) if item.template_id == MATERIAL else item
                          for item in proposed.items]
        proposed.wallets['points'] -= 100
        original = persistence._replace_purchase_bytes

        def fail_role(path, data):
            if path == self.path:
                raise OSError('isolated pending role write')
            return original(path, data)

        with persistence.purchase_save_guard:
            if pending:
                with patch('native_purchase_store._replace_purchase_bytes', side_effect=fail_role):
                    with self.assertRaises(persistence.FamilySavePending):
                        persistence.commit_family_saves(self.root, [(store, proposed)])
            else:
                persistence.commit_family_saves(self.root, [(store, proposed)])
        self.assertEqual(self.stock(), count)
        return self.root / persistence._FAMILY_JOURNAL

    def test_current_success_exact_replay_and_cold_login_keep_one_charge_and_current_snapshots(self):
        packet = basic_request(callback=101)
        self.assert_success(self.apply(packet), 101)
        self.assertEqual(self.stock(), 70)
        raw = self.path.read_bytes()
        self.assert_success(self.apply(packet), 101)
        self.assertEqual(self.path.read_bytes(), raw)
        self.connect()
        self.assert_success(self.apply(packet), 101)
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(self.stock(), 70)
        record = self.mall.store.state.fashion_dyes[FASHION]
        self.assertEqual(len(record['history']), 1)
        self.assertAlmostEqual(decode_dye(bytes.fromhex(record['current']))['values'][0], 0.3)

    def test_external_session_new_request_and_exact_replay_are_rejected_without_snapshots(self):
        packet = basic_request(callback=102)
        self.assert_success(self.apply(packet), 102)
        other = self.cold_store()
        state = deepcopy(other.state)
        state.wallets['points'] -= 77
        other._commit(state)
        raw = self.path.read_bytes()
        for request, callback in ((packet, 102), (basic_request(callback=103), 103)):
            self.assert_failure(self.apply(request), callback)
            self.assertEqual(self.path.read_bytes(), raw)
        self.connect()
        self.assert_success(self.apply(packet), 102)
        self.assertEqual(self.path.read_bytes(), raw)

    def test_read_io_failure_returns_failure_for_new_request_and_replay(self):
        packet = basic_request(callback=104)
        original = persistence._read_purchase_bytes

        def fail_role(path):
            if path == self.path:
                raise PermissionError('isolated role read denied')
            return original(path)

        for replay in (False, True):
            if replay:
                self.assert_success(self.apply(packet), 104)
            raw, state, bag = self.path.read_bytes(), deepcopy(self.mall.store.state), dict(self.fashion.items.bag.items)
            with patch('native_purchase_store._read_purchase_bytes', side_effect=fail_role):
                self.assert_failure(self.apply(packet), 104)
            self.assertEqual(self.path.read_bytes(), raw)
            self.assertEqual(self.mall.store.state, state)
            self.assertEqual(self.fashion.items.bag.items, bag)

    def test_write_io_failure_has_failure_packet_atomic_retry_and_success_replay(self):
        packet = basic_request(callback=105)
        raw, state, bag = self.path.read_bytes(), deepcopy(self.mall.store.state), dict(self.fashion.items.bag.items)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated dye disk full')):
            self.assert_failure(self.apply(packet), 105)
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(self.mall.store.state, state)
        self.assertEqual(self.fashion.items.bag.items, bag)
        self.assert_success(self.apply(packet), 105)
        self.assertEqual(self.stock(), 70)
        raw = self.path.read_bytes()
        self.connect()
        self.assert_success(self.apply(packet), 105)
        self.assertEqual(self.path.read_bytes(), raw)

    def test_published_family_inventory_is_consumed_instead_of_stale_bag_cache(self):
        self.family_stock(40)
        self.assertEqual(self.stock(self.fashion.items.bag.items.values()), 100)
        self.assert_success(self.apply(basic_request(callback=106)), 106)
        self.assertEqual(self.stock(), 10)
        self.assertEqual(self.stock(self.cold_store().state.items), 10)
        self.assertEqual(self.stock(self.fashion.items.bag.items.values()), 10)

    def test_pending_transaction_recovers_before_dye_consumes_authoritative_inventory(self):
        journal = self.family_stock(40, pending=True)
        self.assertTrue(journal.exists())
        self.assertEqual(self.stock(self.fashion.items.bag.items.values()), 100)
        self.assert_success(self.apply(basic_request(callback=107)), 107)
        self.assertFalse(journal.exists())
        self.assertEqual(self.stock(), 10)
        self.assertEqual(self.stock(self.cold_store().state.items), 10)

    def test_pending_recovery_io_failure_suppresses_success_replay_and_old_snapshots(self):
        packet = basic_request(callback=108)
        self.assert_success(self.apply(packet), 108)
        journal = self.family_stock(40, pending=True)
        raw, state = self.path.read_bytes(), deepcopy(self.mall.store.state)
        original = persistence._replace_purchase_bytes

        def fail_role(path, data):
            if path == self.path:
                raise OSError('isolated recovery remains unavailable')
            return original(path, data)

        with patch('native_purchase_store._replace_purchase_bytes', side_effect=fail_role):
            self.assert_failure(self.apply(packet), 108)
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(self.mall.store.state, state)
        self.assertTrue(journal.exists())
        self.assert_success(self.apply(packet), 108)
        self.assertFalse(journal.exists())
        self.assertEqual(self.stock(), 40)
        self.connect()
        self.assert_success(self.apply(packet), 108)
        self.assertEqual(self.stock(), 40)

    def test_failed_response_uses_original_native_callback_layout(self):
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        packet = basic_request(callback=0x12345678)
        with patch('native_purchase_store._read_purchase_bytes', side_effect=OSError('isolated read fault')):
            replies = self.apply(packet)
        self.assert_failure(replies, 0x12345678)
        cpu = CPU(replies[0][12:])
        self.assertEqual(cpu.run(0x3AFA730), (0, len(replies[0]) - 12))
        self.assertEqual(cpu.read(OUTPUT, 4), (-120008) & 0xFFFFFFFF)
        self.assertEqual(cpu.read(OUTPUT + 4, 1), 5)
        self.assertEqual(cpu.read(OUTPUT + 0x262, 4), 0x12345678)


if __name__ == '__main__':
    unittest.main()
