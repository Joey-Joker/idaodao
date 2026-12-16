"""新场景：未领取过的奇珍请求在钱包journal恢复后首次成功。仅系统临时档。"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import native_purchase_store as persistence
from fitting_lottery_protocol import REWARD_REQ, REWARD_RSP
from static import test_qizhen_milestone_consumer_20261126 as milestone
from static.test_mall_fitting_draw_replay_20261126 import role_io

OBSERVATIONS = {}
INPUTS = ('native_fitting_lottery.py', 'fitting_lottery_state.py',
          'native_purchase_store.py', 'fitting_lottery_protocol.py')


class QizhenFirstClaimWalletTests(unittest.TestCase):
    def test_first_claim_after_pending_wallet_commit_synchronizes_wallet_bytes(self):
        flow = milestone.QizhenMilestoneConsumerTests()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        self.assertTrue(flow.case.root.is_relative_to(Path(tempfile.gettempdir())))
        self.assertFalse(flow.case.root.is_relative_to(ROOT))
        # 合成测试资格，不代表实际玩家已有400抽；不启用随机draw。
        flow.seed(400)
        self.assertEqual(flow.store.state.fitting_lottery['history'], {})
        original_wallets = deepcopy(flow.store.state.wallets)
        draft = deepcopy(flow.store.state)
        draft.wallets['points'] -= 5
        draft.wallets['bound_points'] += 7
        draft.wallets['bound_silver'] += 11
        with persistence.purchase_save_guard, role_io(flow.store.path, 'write', fail=True):
            with self.assertRaises(persistence.FamilySavePending):
                persistence.commit_family_saves(flow.case.root, [(flow.store, draft)])
        journal = flow.case.root / persistence._FAMILY_JOURNAL
        self.assertTrue(journal.exists())
        self.assertNotEqual(flow.store.path.read_bytes(), flow.store._serialize(flow.store.state))
        packets, result = flow.call(1401)
        self.assertEqual(result, (0, 15, 400))
        self.assertFalse(journal.exists())
        self.assertEqual(flow.store.state.wallets, draft.wallets)
        self.assertEqual([flow.amount(t) for t in milestone.GIFTS], [1, 1, 0, 0, 0, 0])
        self.assertEqual(flow.store.state.fitting_lottery['claimed']['15'], 400)
        accounts = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3a68]
        monies = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x6cd]
        OBSERVATIONS.update(system_temp_root=str(flow.case.root),
                            synthetic_earned_count=400, previous_receipts=0,
                            reply_result=result, original_wallets=original_wallets,
                            recovered_wallets=deepcopy(flow.store.state.wallets),
                            packet_opcodes=[hex(int.from_bytes(p[4:8], 'big')) for p in packets],
                            account_count=len(accounts), money_count=len(monies),
                            gift_counts=[flow.amount(t) for t in milestone.GIFTS],
                            history_count=len(flow.store.state.fitting_lottery['history']),
                            journal_removed=True)
        flow.cold()
        self.assertEqual(flow.store.state.wallets, draft.wallets)
        self.assertEqual(flow.store.state.fitting_lottery['claimed']['15'], 400)
        self.assertEqual([flow.amount(t) for t in milestone.GIFTS], [1, 1, 0, 0, 0, 0])
        OBSERVATIONS['cold_reload_matches'] = True
        self.assertEqual(len(accounts), 1, '首次成功领取缺少journal恢复后的点券余额包')
        self.assertEqual(len(monies), 1, '首次成功领取缺少journal恢复后的其他钱包包')
        error, points, consume = struct.unpack_from('>iIQ', accounts[0], 12)
        self.assertEqual((error, points, consume), (0, draft.wallets['points'], flow.mall.consume()))
        self.assertEqual(struct.unpack_from('>Q', monies[0], 12)[0], flow.mall.actor)
        self.assertEqual(struct.unpack_from('>QQ', monies[0], 28),
                         (draft.wallets['bound_silver'], draft.wallets['bound_points']))


if __name__ == '__main__':
    label = sys.argv[1] if len(sys.argv) == 2 else 'before'
    if label not in ('before', 'after'):
        raise SystemExit('expected before or after')
    before = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in INPUTS}
    started = time.perf_counter()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(QizhenFirstClaimWalletTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in INPUTS}
    report = dict(tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
                  successes=result.testsRun-len(result.failures)-len(result.errors),
                  seconds=time.perf_counter()-started, observations=OBSERVATIONS,
                  input_hashes_before=before, input_hashes_after=after,
                  input_drift=[name for name in INPUTS if before[name] != after[name]],
                  production_modified_by_this_run=[], existing_test_methods_run=[],
                  failed_test_details=[text for _, text in result.failures + result.errors])
    target = ROOT / ('static/mall/phase14_qizhen_claim_wallet_20261128.' + label + '.json')
    with target.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result.wasSuccessful() and before == after else 1)
