"""商城续期读写失败使用原生应答；角色和journal仅写系统临时目录。"""
from copy import deepcopy
from pathlib import Path
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'static/mall'))

import native_inventory_store
import native_purchase_store as saves
from fashion_protocol import RENEW, build_renew_result
from native_fashion_renew import VOUCHER, recipes
from native_purchase_store import Offer
from static import test_sisi_niuyin_gifts as fixture
from static.test_mall_key_box_receipt_freshness_20261126 import temp_writes_only
from static.test_native_fashion_advance import wardrobe_request


class FashionRenewIOTests(unittest.TestCase):
    enter = fixture.SisiNiuyinTests.enter

    @classmethod
    def setUpClass(cls):
        sys.addaudithook(temp_writes_only)

    def setUp(self):
        fixture.SisiNiuyinTests.setUp(self)
        self.renew_id = 101202
        self.source, self.target, self.cost = recipes()[self.renew_id]
        state = deepcopy(self.store.state)
        state.fashion_owned[self.source] = 0
        self.store._deliver(state, Offer('fixture.renew-io', VOUCHER, self.cost+3, 'points', 0, 1), 1)
        self.store._commit(state)
        self.session.active[2]._restore()
        self.raw = wardrobe_request(self.actor, RENEW, struct.pack('>iii', self.target, self.renew_id, 19001), 9001)
        self.failure = build_renew_result(self.target, 19001, error=-120008)

    def send(self):
        return self.session.handle_request(0x48a, self.raw)

    def unchanged(self, state, data):
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.store.path.read_bytes(), data)

    def test_normal_replay_and_cold_load_charge_once(self):
        packets = self.send()
        self.assertIn(build_renew_result(self.target, 19001), packets)
        self.assertEqual(self.store.state.fashion_owned[self.target], 0)
        state, data = deepcopy(self.store.state), self.store.path.read_bytes()
        self.assertIn(build_renew_result(self.target, 19001), self.send())
        self.unchanged(state, data)
        self.enter()
        state, data = deepcopy(self.store.state), self.store.path.read_bytes()
        self.assertIn(build_renew_result(self.target, 19001), self.send())
        self.unchanged(state, data)
        self.assertEqual(sum(i.count for i in state.items if i.template_id == VOUCHER), 3)

    def test_read_failure_returns_only_original_failure(self):
        state, data = deepcopy(self.store.state), self.store.path.read_bytes()
        with patch('native_purchase_store._read_purchase_bytes', side_effect=OSError('isolated renewal read failure')):
            self.assertEqual(self.send(), [self.failure])
        self.unchanged(state, data)

    def test_atomic_write_failure_returns_only_original_failure_and_retries(self):
        state, data = deepcopy(self.store.state), self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated renewal write failure')):
            self.assertEqual(self.send(), [self.failure])
        self.unchanged(state, data)
        self.assertIn(build_renew_result(self.target, 19001), self.send())
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == VOUCHER), 3)

    def test_real_pending_recovery_io_returns_failure_without_overwrite(self):
        script = ('import sys; from pathlib import Path; '
                  'from static import test_mall_key_box_receipt_freshness_20261126 as peer; '
                  'sys.addaudithook(peer.temp_writes_only); peer.ACTOR=int(sys.argv[2]); '
                  'peer.stage_pending(Path(sys.argv[1]))')
        subprocess.run([sys.executable, '-B', '-c', script, str(self.store.path), str(self.actor)],
                       check=True, capture_output=True, text=True)
        state, data = deepcopy(self.store.state), self.store.path.read_bytes()
        writer = native_inventory_store.atomic_replace
        def fail_role(source, target):
            if Path(target).resolve() == self.store.path.resolve():
                raise OSError('isolated renewal recovery write failure')
            return writer(source, target)
        with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
            self.assertEqual(self.send(), [self.failure])
        self.unchanged(state, data)
        self.assertTrue((self.store.path.parent/saves._FAMILY_JOURNAL).is_file())
        self.assertEqual(self.send(), [self.failure])
        self.assertFalse((self.store.path.parent/saves._FAMILY_JOURNAL).exists())
        self.assertEqual(self.store.state, state)
        recovered = saves.PurchaseStore(self.store.path, self.actor, self.store.policies)
        self.assertEqual(recovered.state.wallets['bound_points'], state.wallets['bound_points']+13)
        self.assertNotIn(self.renew_id, recovered.state.fashion_renews)

    def test_success_encoder_error_is_exposed_after_committed_renewal(self):
        with patch.object(self.session.fashion, 'initial', side_effect=OSError('isolated renewal encoder error')):
            with self.assertRaisesRegex(OSError, 'isolated renewal encoder error'):
                self.send()
        self.assertEqual(self.store.state.fashion_owned[self.target], 0)
        self.assertIn(self.renew_id, self.store.state.fashion_renews)
        self.assertIn(build_renew_result(self.target, 19001), self.send())

    def test_replay_encoder_error_is_exposed_without_new_write(self):
        self.send()
        state, data = deepcopy(self.store.state), self.store.path.read_bytes()
        with patch.object(self.session.fashion, 'initial', side_effect=OSError('isolated replay encoder error')):
            with self.assertRaisesRegex(OSError, 'isolated replay encoder error'):
                self.send()
        self.unchanged(state, data)


if __name__ == '__main__':
    unittest.main(verbosity=2)
