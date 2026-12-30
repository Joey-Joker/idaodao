"""烹饪盒归属回归：真实临时双 Store，不加载角色或二进制夹具。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import identity_cooking_protocol as wire
import identity_vitality_items as counts
from identity_transaction import IdentityTransaction
from native_identity import Identity
from native_identity_cook_boxes import CookBoxes, COUNT_REQ, resources
from native_items import NormalItem, build_update, response
from native_purchase_store import ItemPolicy, PurchaseError, PurchaseStore

ACTOR = 0x10000034fa033
BOX, REWARD = 2220400, 2210001
NOW = 1700000100


def request(mid, body, sequence):
    return struct.pack('>IIQQI', 28 + len(body), mid, sequence, ACTOR, mid) + body


class TemporaryCookHost:
    def __init__(self, store):
        self.mall = SimpleNamespace(actor=ACTOR, store=store, _restore=lambda: None,
            snapshot_packets=lambda: [build_update(store.state.items)])
        self.c = SimpleNamespace()
        self.clock = lambda: NOW
        self.role = dict(career=5, level=130)
        self.tx = IdentityTransaction(self.mall, 'round2-cook-box-owner', schedule=())

    @property
    def state(self):
        return self.mall.store.state.identity

    def _ready(self):
        return None

    def emit(self, *args, **kwargs):
        return None

    def _plan(self, identity, **fields):
        return dict(expected_identity=deepcopy(self.state), identity=identity, **fields)

    def _commit(self, operation, command, inner, plan):
        packets, _ = self.tx.commit(operation, command, inner, plan, NOW)
        return packets


class CookBoxOwnerTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix='achievement-round2-cook-boxes-')
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'temporary-role.json'
        self.policies = {template: ItemPolicy('normal', 9999, allowed_flags=(0, 1))
                         for template in (BOX, REWARD)}
        self.store = PurchaseStore(self.path, ACTOR, self.policies,
            initial_items=[NormalItem(BOX, 60001, 1, 0, flags=0)],
            wall_clock=lambda: NOW)
        proposed = deepcopy(self.store.state)
        state = counts.initial_state()
        periods = counts.period_keys(NOW, resources()['limits']['16'])
        state['counts']['16'] = dict(day_key=periods['day'], week_key=periods['week'],
                                    day_count=1, week_count=1)
        proposed.identity['activities']['vitality_items'] = state
        self.store._commit(proposed)
        self.host = TemporaryCookHost(self.store)
        self.boxes = CookBoxes(self.host)
        self.raw = request(wire.OPEN_BOX_REQ,
            wire.open_box_request(BOX, 0, 1, (REWARD,)), 92001)
        self.query = request(COUNT_REQ, b'\0', 92002)
        self.failure = response(wire.OPEN_BOX_RSP, wire.open_box_response(-1, BOX, 0, 0))

    def send(self):
        return self.boxes.handle_request(wire.OPEN_BOX_REQ, self.raw)

    def external_commit(self):
        external = PurchaseStore(self.path, ACTOR, self.policies, wall_clock=self.host.clock)
        proposed = deepcopy(external.state)
        entry = proposed.identity['activities']['vitality_items']['counts']['16']
        entry['day_count'] += 1
        entry['week_count'] += 1
        external._commit(proposed)
        return external

    def open_last_box(self):
        success = response(wire.OPEN_BOX_RSP, wire.open_box_response(0, BOX, 0, 1))
        self.assertIn(success, self.send())
        self.assertFalse(any(item.template_id == BOX for item in self.store.state.items))
        self.assertEqual(sum(item.count for item in self.store.state.items
                             if item.template_id == REWARD), 18)
        self.assertIn(self.host.tx.token('cook_box', self.raw), self.host.state['history'])
        return success

    def test_current_initial_and_query_return_same_counters_without_write(self):
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        expected = [self.boxes.counter_packet()]
        with patch.object(self.store, '_commit', wraps=self.store._commit) as committed:
            self.assertEqual(self.boxes.initial(), expected)
            self.assertEqual(self.boxes.handle_request(COUNT_REQ, self.query), expected)
        committed.assert_not_called()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_stale_root_initial_rejects_before_reaching_box_counters(self):
        external = self.external_commit()
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        # 生产唯一初始化调用方是 Identity.initial；适配器不重复 root 校验。
        with patch.object(self.boxes, 'counter_packet', wraps=self.boxes.counter_packet) as packet:
            with self.assertRaisesRegex(PurchaseError, '角色存档已在其他会话更新'):
                Identity.initial(self.host)
        packet.assert_not_called()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(external.state.identity['activities']['vitality_items']['counts']['16']['week_count'], 2)

    def test_stale_query_returns_empty_without_cached_counter_or_write(self):
        external = self.external_commit()
        before, peer_before = deepcopy(self.store.state), deepcopy(external.state)
        saved = self.path.read_bytes()
        with patch.object(self.boxes, 'counter_packet', wraps=self.boxes.counter_packet) as packet, patch.object(
                self.store, '_commit', wraps=self.store._commit) as committed:
            self.assertEqual(self.boxes.handle_request(COUNT_REQ, self.query), [])
        packet.assert_not_called()
        committed.assert_not_called()
        self.assertEqual(self.store.state, before)
        self.assertEqual(external.state, peer_before)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_exhausted_receipt_current_and_cold_replays_do_not_deliver_again(self):
        success = self.open_last_box()
        saved = self.path.read_bytes()
        cold = PurchaseStore(self.path, ACTOR, self.policies, wall_clock=self.host.clock)
        for store, adapter in ((self.store, self.boxes), (cold, CookBoxes(TemporaryCookHost(cold)))):
            with self.subTest(cold=store is cold):
                before = deepcopy(store.state)
                with patch.object(store, '_commit', wraps=store._commit) as committed, patch.object(
                        store, '_deliver', wraps=store._deliver) as delivered, patch.object(
                        adapter, '_quote', wraps=adapter._quote) as quoted:
                    packets = adapter.handle_request(wire.OPEN_BOX_REQ, self.raw)
                self.assertIn(success, packets)
                self.assertIn(build_update(store.state.items), packets)
                committed.assert_not_called()
                delivered.assert_not_called()
                quoted.assert_not_called()
                self.assertEqual(store.state, before)
                self.assertEqual(self.path.read_bytes(), saved)

    def test_stale_exhausted_receipt_returns_only_failure_without_new_consumption(self):
        self.open_last_box()
        external = self.external_commit()
        before, peer_before = deepcopy(self.store.state), deepcopy(external.state)
        saved = self.path.read_bytes()
        with patch.object(self.host.mall, 'snapshot_packets', wraps=self.host.mall.snapshot_packets) as snapshot, patch.object(
                self.boxes, '_quote', wraps=self.boxes._quote) as quoted, patch.object(
                self.store, '_commit', wraps=self.store._commit) as committed:
            self.assertEqual(self.send(), [self.failure])
        snapshot.assert_not_called()
        quoted.assert_not_called()
        committed.assert_not_called()
        self.assertEqual(self.store.state, before)
        self.assertEqual(external.state, peer_before)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_query_and_paid_replay_keep_existing_oserror_failures(self):
        self.open_last_box()
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        for mid, raw, expected in ((COUNT_REQ, self.query, []),
                                    (wire.OPEN_BOX_REQ, self.raw, [self.failure])):
            with self.subTest(mid=hex(mid)), patch('native_purchase_store.read_purchase_save',
                    side_effect=OSError('temporary read unavailable')), patch.object(
                    self.host.mall, 'snapshot_packets', wraps=self.host.mall.snapshot_packets) as snapshot, patch.object(
                    self.store, '_commit', wraps=self.store._commit) as committed:
                self.assertEqual(self.boxes.handle_request(mid, raw), expected)
            snapshot.assert_not_called()
            committed.assert_not_called()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_root_initial_keeps_oserror_visible_before_counter_output(self):
        with patch('native_purchase_store.read_purchase_save',
                side_effect=OSError('temporary read unavailable')), patch.object(
                self.boxes, 'counter_packet', wraps=self.boxes.counter_packet) as packet:
            with self.assertRaisesRegex(OSError, 'temporary read unavailable'):
                Identity.initial(self.host)
        packet.assert_not_called()


if __name__ == '__main__':
    unittest.main()
