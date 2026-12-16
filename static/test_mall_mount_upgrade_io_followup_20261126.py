"""完整CareerSession新坐骑升级写盘失败回原生ACK，重试与精确重放只扣一次。"""
import errno
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import native_fashion_upgrade as upgrade
from static.test_career_session_integration import op
from static import test_mall_mount_transaction_followup_20261126 as mount_fixture


class MountUpgradeIOFollowupTests(unittest.TestCase):
    setUpClass = classmethod(mount_fixture.MountTransactionFollowupTests.setUpClass.__func__)
    setUp = mount_fixture.MountTransactionFollowupTests.setUp
    enter = mount_fixture.MountTransactionFollowupTests.enter
    send = mount_fixture.MountTransactionFollowupTests.send
    stock = mount_fixture.MountTransactionFollowupTests.stock
    snapshot = mount_fixture.MountTransactionFollowupTests.snapshot
    current_replay = mount_fixture.MountTransactionFollowupTests.current_replay

    def test_full_session_new_upgrade_replace_error_returns_failure_then_retry_commits_once(self):
        state, bag, persisted = self.snapshot()
        saved = self.store.path.read_bytes()
        self.assertNotIn(3587, state.fashion_upgrades)
        self.assertNotIn(3588, state.fashion_owned)
        self.assertEqual(self.stock(1083952), 2)
        real_replace = os.replace
        attempts = []

        def fail_role_once(source, target):
            if Path(target).resolve() == self.store.path.resolve() and not attempts:
                attempts.append({'source': str(source), 'target': str(target)})
                raise OSError(errno.EIO, 'isolated mount upgrade os.replace failure', str(target))
            return real_replace(source, target)

        with patch('native_inventory_store.os.replace', side_effect=fail_role_once):
            with patch('native_fashion_upgrade.randbelow', return_value=0) as roll:
                with patch('native_fashion_upgrade.build_upgrade_result', wraps=upgrade.build_upgrade_result) as ack:
                    with patch.object(self.session.active[2], 'snapshot_packets',
                                      wraps=self.session.active[2].snapshot_packets) as snapshot_packets:
                        returned = self.send()
        self.assertEqual(returned, [self.failure])
        fields = struct.unpack_from('>iBiiii', returned[0], 12)
        self.assertEqual(fields, (-120008, self.raw[28], 3587, 0, 0, 39605))
        self.assertEqual(len(attempts), 1)
        roll.assert_called_once_with(upgrade.ROLL_SCALE)
        ack.assert_called_once_with(self.raw[28], 3587, 0, 0, 39605, error=-120008)
        snapshot_packets.assert_not_called()
        self.assertEqual(self.snapshot(), (state, bag, persisted))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state.receipts, state.receipts)
        self.assertNotIn(3587, self.store.state.fashion_upgrades)
        self.assertNotIn(3588, self.store.state.fashion_owned)
        self.assertEqual(self.stock(1083952), 2)
        self.assertFalse(Path(attempts[0]['source']).exists(), 'failed replacement temporary must be cleaned')

        with patch('native_fashion_upgrade.randbelow', return_value=0) as retry_roll:
            retried = self.send()
        retry_roll.assert_called_once_with(upgrade.ROLL_SCALE)
        self.assertIn(self.success, retried)
        self.assertEqual(self.stock(1083952), 1)
        self.assertEqual(self.store.state.wallets, state.wallets)
        self.assertEqual(self.store.state.receipts, state.receipts)
        self.assertEqual(self.store.state.fashion_owned[3588], 0)
        self.assertEqual(self.store.state.fashion_upgrades[3587],
                         [[hashlib.sha256(self.raw).hexdigest(), True]])
        committed_sha = hashlib.sha256(self.store.path.read_bytes()).hexdigest()
        replay_packets = self.current_replay()
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), committed_sha)
        self.assertEqual(self.store.state.wallets, state.wallets)
        self.assertEqual(self.store.state.receipts, state.receipts)
        observation = {
            'route': 'full CareerSession.handle_request(0x48a), first uncommitted upgrade',
            'request_sha256': hashlib.sha256(self.raw).hexdigest(),
            'injection': {'call': 'native_inventory_store.os.replace', 'errno': errno.EIO,
                          'targeted_role_replace_failures': len(attempts), 'paths': attempts},
            'failure': {'exception_escaped': False, 'returned_normally': True,
                        'returned_packets': [hex(op(p)) for p in returned],
                        'ack_fields': fields, 'packet_hex': returned[0].hex(),
                        'upgrade_ack_encoder_calls': ack.call_count,
                        'snapshot_encoder_calls': snapshot_packets.call_count,
                        'file_sha256_before_and_after': hashlib.sha256(saved).hexdigest(),
                        'store_and_bag_unchanged': True, 'checkout_receipts_unchanged': True,
                        'upgrade_receipt_absent': True, 'target_fashion_absent': True, 'material_remaining': 2},
            'retry': {'success_ack_present': self.success in retried,
                      'packets': [hex(op(p)) for p in retried], 'material_remaining': 1,
                      'upgrade_receipt_count': 1, 'checkout_wallet_and_receipts_unchanged': True,
                      'committed_file_sha256': committed_sha},
            'exact_replay_packets': replay_packets,
            'role_root': str(self.case.root),
            'contract_note': 'A single original 48B failure preserves the request fields and uncommitted assets.'}
        print('MOUNT_UPGRADE_IO_OBSERVATION=' + json.dumps(observation, ensure_ascii=False))


if __name__ == '__main__':
    unittest.main(verbosity=2)
