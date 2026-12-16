"""商城提交读写失败、已付款重放的应答契约；仅使用系统临时角色。"""
from copy import deepcopy
import hashlib
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from static.test_native_mall import request as buy_request

ACTOR = 0x10000034FA033
ROWS = [(320, 2, 200, 1), (321, 2, 200, 1)]


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class MallCheckoutIoResponseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='mall_checkout_io_response_')
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'role.json'
        self.now = 1795053700.0
        self.nonce = 'checkout-io-response-20261126'
        self.events = []
        self.open()
        self.mall.store._commit(deepcopy(self.mall.store.state))
        self.packet = buy_request(ROWS, tick=261126, actor=ACTOR)
        self.token = self.nonce + ':' + hashlib.sha256(self.packet).hexdigest()

    def open(self):
        effect = SimpleNamespace(powers={0: (100, 1000), 1: (100, 2000)}, ready_at={},
                                 clock=lambda: 1000.0)
        items = SimpleNamespace(actor=ACTOR, save_path=self.path,
                                bag=SimpleNamespace(items={}, effect_handler=effect),
                                transfers=SimpleNamespace(stack_limits={}))

        def open_store(*args, **kwargs):
            kwargs['wall_clock'] = lambda: self.now
            return PurchaseStore(*args, **kwargs)

        with patch('native_mall.PurchaseStore', side_effect=open_store):
            self.mall = Mall(items, self.nonce,
                             lambda event, **row: self.events.append((event, row)),
                             catalog=self.catalog, role={'level': 150, 'career': 5, 'model': bytes(264).hex()})

    def assert_buy_result(self, packets, error):
        replies = [packet for packet in packets if opcode(packet) == 0x3A6C]
        self.assertEqual(len(replies), 1)
        packet = replies[0]
        self.assertEqual(int.from_bytes(packet[:4], 'big'), len(packet))
        self.assertEqual(struct.unpack_from('>iBQi', packet, 12), (error, 0, 0, len(ROWS)))
        offset = 29
        self.assertEqual([struct.unpack_from('>iiiB', packet, offset + i * 13)
                          for i in range(len(ROWS))], ROWS)
        offset += 13 * len(ROWS)
        self.assertEqual(struct.unpack_from('>i', packet, offset)[0], 0)
        self.assertEqual(packet[offset + 4:], bytes(5))

    def assert_paid_once(self, before):
        state = self.mall.store.state
        self.assertEqual(state.wallets, dict(before.wallets, bound_points=before.wallets['bound_points'] - 400))
        self.assertEqual(set(state.receipts) - set(before.receipts), {self.token})
        self.assertEqual(len(state.receipts), len(before.receipts) + 1)
        for tid in (9554047, 9554049):
            self.assertEqual(sum(item.count for item in state.items if item.template_id == tid), 2)
            self.assertTrue(all(item.flags & 1 == 0 for item in state.items if item.template_id == tid))
        self.assertEqual(self.mall.items.bag.items, {(item.container, item.position): item for item in state.items})
        self.assertEqual(state.ready_at, before.ready_at)
        self.assertEqual(state.powers, before.powers)

    def test_failed_commit_preserves_full_state_disk_live_bag_and_digest(self):
        before = deepcopy(self.mall.store.state)
        bag = deepcopy(self.mall.items.bag.items)
        saved = self.mall.store.path.read_bytes()
        digest = self.mall.store.persisted_sha256
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('checkout interrupted')) as replace_file:
            with patch.object(self.mall, '_restore', wraps=self.mall._restore) as restore:
                packets = self.mall.handle_request(0x3A6B, self.packet)
                self.assert_buy_result(packets, -68520)
                restore.assert_not_called()
            replace_file.assert_called_once()
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(self.mall.store.persisted_sha256, digest)
        self.assertEqual(self.mall.items.bag.items, bag)
        self.assertEqual(self.mall.items.bag.effect_handler.ready_at, before.ready_at)
        self.assertEqual(self.mall.items.bag.effect_handler.powers, before.powers)
        self.assertNotIn(self.token, self.mall.store.state.receipts)
        self.assertEqual(list(self.mall.store.path.parent.glob('*.tmp')), [])

    def test_failed_commit_returns_only_nonzero_3a6c_with_original_order(self):
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('checkout interrupted')):
            packets = self.mall.handle_request(0x3A6B, self.packet)
        self.assert_buy_result(packets, -68520)
        self.assertEqual([opcode(packet) for packet in packets], [0x3A6C])
        event = [row for name, row in self.events if name == 'mall_purchase']
        self.assertEqual(len(event), 1)
        self.assertEqual((event[0]['error'], event[0]['reason'], event[0]['new_commit']),
                         (-68520, 'checkout interrupted', False))
        self.assertEqual(event[0]['wallets'], self.mall.store.state.wallets)

    def test_failed_order_retry_commits_once_then_successful_replay_never_writes(self):
        before = deepcopy(self.mall.store.state)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('checkout interrupted')):
            failed = self.mall.handle_request(0x3A6B, self.packet)
        self.assert_buy_result(failed, -68520)
        self.assertEqual(self.mall.store.state, before)
        import native_inventory_store
        with patch('native_inventory_store.atomic_replace', wraps=native_inventory_store.atomic_replace) as replace_file:
            paid = self.mall.handle_request(0x3A6B, self.packet)
            replace_file.assert_called_once()
        self.assert_buy_result(paid, 0)
        self.assert_paid_once(before)
        committed, saved = deepcopy(self.mall.store.state), self.mall.store.path.read_bytes()
        digest = self.mall.store.persisted_sha256
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('replay must not write')) as replace_file:
            replayed = self.mall.handle_request(0x3A6B, self.packet)
            replace_file.assert_not_called()
        self.assertEqual(replayed, paid)
        self.assertEqual(self.mall.store.state, committed)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(self.mall.store.persisted_sha256, digest)
        self.assertEqual([row['new_commit'] for name, row in self.events if name == 'mall_purchase'],
                         [False, True, False])

    def test_success_replay_after_store_reopen_preserves_paid_order_and_absolute_sync(self):
        before = deepcopy(self.mall.store.state)
        paid = self.mall.handle_request(0x3A6B, self.packet)
        self.assert_buy_result(paid, 0)
        committed, saved = deepcopy(self.mall.store.state), self.mall.store.path.read_bytes()
        self.open()
        self.assertEqual(self.mall.store.state, committed)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('replay must not write')) as replace_file:
            replayed = self.mall.handle_request(0x3A6B, self.packet)
            replace_file.assert_not_called()
        self.assertEqual(replayed, paid)
        self.assertEqual(self.mall.store.state, committed)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assert_paid_once(before)
        self.assertEqual(replayed[-2:], [self.mall.limits(), self.mall.first_buy_info()])
        self.assertFalse([row for name, row in self.events if name == 'mall_purchase'][-1]['new_commit'])

    def test_save_read_failure_returns_rejection_without_stale_absolute_packets(self):
        before = deepcopy(self.mall.store.state)
        saved = self.mall.store.path.read_bytes()
        digest = self.mall.store.persisted_sha256
        bag = deepcopy(self.mall.items.bag.items)
        with patch('native_purchase_store._read_purchase_bytes', side_effect=OSError('checkout read interrupted')) as read_file:
            with patch.object(self.mall, '_restore', wraps=self.mall._restore) as restore:
                packets = self.mall.handle_request(0x3A6B, self.packet)
                restore.assert_not_called()
            read_file.assert_called_once()
        self.assert_buy_result(packets, -68520)
        self.assertEqual([opcode(packet) for packet in packets], [0x3A6C])
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(self.mall.store.persisted_sha256, digest)
        self.assertEqual(self.mall.items.bag.items, bag)
        paid = self.mall.handle_request(0x3A6B, self.packet)
        self.assert_buy_result(paid, 0)
        self.assert_paid_once(before)

    def test_paid_order_read_failure_rejects_replay_without_refund_or_success_packets(self):
        self.assert_buy_result(self.mall.handle_request(0x3A6B, self.packet), 0)
        committed = deepcopy(self.mall.store.state)
        saved = self.mall.store.path.read_bytes()
        with patch('native_purchase_store._read_purchase_bytes', side_effect=OSError('paid order read interrupted')) as read_file:
            with patch.object(self.mall, '_restore', wraps=self.mall._restore) as restore:
                packets = self.mall.handle_request(0x3A6B, self.packet)
                self.assert_buy_result(packets, -68520)
                restore.assert_not_called()
            read_file.assert_called_once()
        self.assertEqual([opcode(packet) for packet in packets], [0x3A6C])
        self.assertEqual(self.mall.store.state, committed)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assert_buy_result(self.mall.handle_request(0x3A6B, self.packet), 0)
        self.assertEqual(self.mall.store.state, committed)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_paid_order_outdated_save_never_emits_cached_absolute_packets(self):
        self.assert_buy_result(self.mall.handle_request(0x3A6B, self.packet), 0)
        committed = deepcopy(self.mall.store.state)
        newer = PurchaseStore(self.mall.store.path, ACTOR, self.catalog.policies, wall_clock=lambda: self.now)
        proposed = deepcopy(newer.state)
        proposed.wallets['bound_points'] -= 1
        newer._commit(proposed)
        saved = self.mall.store.path.read_bytes()
        with patch.object(self.mall, '_restore', wraps=self.mall._restore) as restore:
            packets = self.mall.handle_request(0x3A6B, self.packet)
            self.assert_buy_result(packets, -68520)
            restore.assert_not_called()
        self.assertEqual([opcode(packet) for packet in packets], [0x3A6C])
        self.assertEqual(self.mall.store.state, committed)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(newer.state.wallets['bound_points'], committed.wallets['bound_points'] - 1)


if __name__ == '__main__':
    unittest.main()
