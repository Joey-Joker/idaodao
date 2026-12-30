"""Fashion dye IO ACK boundaries on real temporary PurchaseStore saves."""
from copy import deepcopy
import errno
import hashlib
from pathlib import Path
import struct
import sys
from unittest.mock import patch
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fashion_protocol import build_set_wire
from native_purchase_store import Offer, PurchaseStore
from static import test_native_fashion as fixture
from static.test_mall_gift_receipt_freshness_20261126 import temp_writes_only

ACTOR = fixture.ACTOR
HAIR = 4047
MATERIAL = 2490969
COLOR = 27237
CALLBACK = 9231


def dye_request(tick, callback=CALLBACK):
    tint = struct.pack('>Bi', 2, COLOR) + bytes(33)
    body = struct.pack('>BiiiBB', 5, 1, HAIR, 0, 0, 1) + tint + struct.pack('>i', callback)
    return struct.pack('>IIIIQI', 28 + len(body), 0x48a, 0, tick, ACTOR, 0x48a) + body


def ack_error(packets):
    packet, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x48b]
    return struct.unpack_from('>i', packet, 12)[0]


class FashionDyeIOBoundaryTests(unittest.TestCase):
    fresh = fixture.FashionTests.fresh

    @classmethod
    def setUpClass(cls):
        sys.addaudithook(temp_writes_only)

    def setUp(self):
        fixture.FashionTests.setUp(self)
        self.addCleanup(self.tmp.cleanup)
        self.store = self.mall.store
        self.fashion.role.update(career=5, level=150, model='00000000')
        proposed = deepcopy(self.store.state)
        proposed.fashion_owned[HAIR] = 0
        style = [0] * 35
        style[17] = HAIR
        proposed.fashion_sets = {1: build_set_wire(style).hex()}
        proposed.fashion_active = 1
        self.store._deliver(proposed, Offer('fixture.dye-material', MATERIAL, 10, 'points', 0, 1), 1)
        self.store._commit(proposed)
        self.mall._restore()
        self.policy = self.store.policies
        self.initial = self.snapshot()

    def send(self, raw):
        return self.fashion.handle_request(0x48a, raw)

    def snapshot(self):
        return (deepcopy(self.store.state), deepcopy(self.items.bag.items),
                self.store.persisted_sha256, self.store.path.read_bytes())

    def stock(self):
        return sum(item.count for item in self.store.state.items if item.template_id == MATERIAL)

    def assert_committed_once(self, raw):
        cold = PurchaseStore(self.store.path, ACTOR, self.policy)
        for state in (self.store.state, cold.state):
            self.assertEqual(sum(item.count for item in state.items if item.template_id == MATERIAL), 0)
            self.assertIn(hashlib.sha256(raw).hexdigest(), state.fashion_dyes[HAIR]['history'])
            self.assertEqual(state.fashion_dyes[HAIR]['history'][hashlib.sha256(raw).hexdigest()], CALLBACK)

    def test_paid_exact_replay_snapshot_oserror_propagates(self):
        raw = dye_request(701)
        self.assertEqual(ack_error(self.send(raw)), 0)
        before = self.snapshot()
        self.assert_committed_once(raw)
        fault = OSError(errno.EIO, 'injected paid dye replay snapshot failure')
        with patch.object(self.mall, 'snapshot_packets', side_effect=fault):
            with self.assertRaises(OSError) as caught:
                self.send(raw)
        self.assertIs(caught.exception, fault)
        self.assertEqual(self.snapshot(), before)
        self.assert_committed_once(raw)
        with patch.object(self.store, '_commit', side_effect=AssertionError('paid replay must not commit')):
            self.assertEqual(ack_error(self.send(raw)), 0)
        self.assertEqual(self.snapshot(), before)

    def test_postcommit_success_snapshot_oserror_propagates(self):
        raw = dye_request(702)
        before_state = self.store.state
        fault = OSError(errno.EIO, 'injected postcommit dye snapshot failure')
        with patch.object(self.mall, 'snapshot_packets', side_effect=fault):
            with self.assertRaises(OSError) as caught:
                self.send(raw)
        self.assertIs(caught.exception, fault)
        self.assertIsNot(self.store.state, before_state)
        self.assert_committed_once(raw)
        committed = self.snapshot()
        with patch.object(self.store, '_commit', side_effect=AssertionError('paid retry must not commit')):
            self.assertEqual(ack_error(self.send(raw)), 0)
        self.assertEqual(self.snapshot(), committed)

    def test_postcommit_restore_oserror_propagates(self):
        raw = dye_request(704)
        original_state = self.store.state
        real_restore = self.mall._restore
        fault = OSError(errno.EIO, 'injected dye restore after durable commit')

        def restore_then_fail():
            self.assertIsNot(self.store.state, original_state)
            real_restore()
            raise fault

        with patch.object(self.mall, '_restore', side_effect=restore_then_fail):
            with self.assertRaises(OSError) as caught:
                self.send(raw)
        self.assertIs(caught.exception, fault)
        self.assert_committed_once(raw)
        committed = self.snapshot()
        with patch.object(self.store, '_commit', side_effect=AssertionError('paid retry must not commit')):
            self.assertEqual(ack_error(self.send(raw)), 0)
        self.assertEqual(self.snapshot(), committed)

    def test_uncommitted_replace_oserror_returns_failure_ack_and_retry_commits_once(self):
        raw = dye_request(703)
        before = self.snapshot()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError(errno.EIO, 'injected dye replace failure')):
            rejected = self.send(raw)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in rejected], [0x48b])
        self.assertEqual(ack_error(rejected), -120008)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.stock(), 10)
        self.assertEqual(ack_error(self.send(raw)), 0)
        self.assert_committed_once(raw)
        committed = self.snapshot()
        with patch.object(self.store, '_commit', side_effect=AssertionError('exact replay must not commit')):
            self.assertEqual(ack_error(self.send(raw)), 0)
        self.assertEqual(self.snapshot(), committed)


if __name__ == '__main__':
    unittest.main(verbosity=2)
