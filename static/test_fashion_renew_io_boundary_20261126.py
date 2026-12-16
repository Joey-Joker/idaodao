"""Pin the post-commit restore failure boundary through CareerSession."""
from hashlib import sha256
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static/mall'))

from fashion_protocol import build_renew_result
from static import test_mall_fashion_renew_io_20261126 as fixture
from static.test_mall_key_box_receipt_freshness_20261126 import temp_writes_only


class FashionRenewCommitBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.addaudithook(temp_writes_only)

    def setUp(self):
        self.harness = fixture.FashionRenewIOTests('test_normal_replay_and_cold_load_charge_once')
        self.harness.setUp()
        self.addCleanup(self.harness.doCleanups)

    def test_restore_oserror_after_durable_commit_is_not_a_failure_ack(self):
        committed_at_restore = []
        durable_bytes = []
        request_key = sha256(self.harness.raw).hexdigest()

        def fail_restore_after_commit():
            state = self.harness.store.state
            committed_at_restore.append((state.fashion_renews.get(self.harness.renew_id),
                                         sum(item.count for item in state.items
                                             if item.template_id == fixture.VOUCHER)))
            durable_bytes.append(self.harness.store.path.read_bytes())
            raise OSError('isolated post-commit fashion restore failure')

        with self.assertRaisesRegex(OSError, 'isolated post-commit fashion restore failure'):
            with patch.object(self.harness.session.fashion.mall, '_restore',
                              side_effect=fail_restore_after_commit):
                self.harness.send()
        self.assertEqual(committed_at_restore, [(request_key, 3)])
        self.assertEqual(self.harness.store.state.fashion_renews[self.harness.renew_id], request_key)
        self.assertEqual(sum(item.count for item in self.harness.store.state.items
                             if item.template_id == fixture.VOUCHER), 3)
        self.assertEqual(self.harness.store.path.read_bytes(), durable_bytes[0])
        committed_state = fixture.deepcopy(self.harness.store.state)
        self.assertIn(build_renew_result(self.harness.target, 19001), self.harness.send())
        self.assertEqual(self.harness.store.state, committed_state)
        self.assertEqual(self.harness.store.path.read_bytes(), durable_bytes[0])


if __name__ == '__main__':
    unittest.main(verbosity=2)
