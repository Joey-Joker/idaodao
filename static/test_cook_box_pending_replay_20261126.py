"""料理盒已付回执遇真实耐久journal；只写系统Temp，仅一个测试方法。"""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import identity_cooking_protocol as wire
import native_identity_cook_boxes as boxes
import native_purchase_store as saves
from native_identity import Identity
from native_items import NormalItem, build_update, response
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from role_appearance_store import store_path
from static.identity import test_native_identity_cook_boxes as fixture
from static.test_mall_key_box_receipt_freshness_20261126 import temp_writes_only

BOX, REWARD, PEER_ITEM = 2220400, 2210001, 1001305
OBSERVATIONS = {}
INPUTS = [
    'native_identity_cook_boxes.py', 'identity_transaction.py', 'native_identity.py',
    'native_purchase_store.py', 'native_inventory_store.py', 'native_items.py',
    'native_mall_catalog.py', 'role_appearance_store.py', 'identity_state.py',
    'identity_cooking.py', 'identity_cooking_protocol.py', 'identity_vitality_items.py',
    'static/identity/test_native_identity_cook_boxes.py',
    'static/identity/test_native_identity_contracts.py',
    'static/test_mall_key_box_receipt_freshness_20261126.py',
    'static/test_key_boxes.py', 'static/test_cook_box_pending_replay_20261126.py',
    'static/identity/cooking_catalog.json', 'static/identity/cooking_box_resources.json',
    'static/mall/item_catalog.json',
]
INPUTS += [row['file'] for row in json.loads(
    (ROOT / 'static/identity/cooking_box_resources.json').read_bytes())['sources']]


def hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in INPUTS}


class CookBoxPendingReplayTests(unittest.TestCase):
    def owner(self, store):
        mall = SimpleNamespace(actor=fixture.ACTOR, store=store, _restore=lambda: None,
            snapshot_packets=lambda: [build_update(store.state.items)],
            money=lambda: response(99, bytes(4)))
        coordinator = SimpleNamespace(active=[SimpleNamespace(), SimpleNamespace(), mall],
            role=dict(career=5, level=130, model='00000000'),
            session_nonce='cook-box-pending-test', scene_ready=True)
        return Identity(coordinator, lambda kind, **fields: None, clock=self.clock)

    def files(self):
        return {str(p.relative_to(self.root)): p.read_bytes()
                for p in self.root.rglob('*') if p.is_file()}

    def test_paid_replay_recovers_real_pending_then_rejects_stale_owner_and_cold_replays_once(self):
        temporary = tempfile.TemporaryDirectory(prefix='cook_box_pending_replay_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.clock = fixture.Clock()
        policies = MallCatalog().policies
        path = store_path(self.root, fixture.ACTOR)
        store = PurchaseStore(path, fixture.ACTOR, policies, wall_clock=self.clock)
        host = self.owner(store)
        original = boxes.resources()['items'][str(BOX)]
        self.assertTrue(original['native_verified'])
        self.assertEqual((original['use_num'], original['count_limit_id']), (1, 0))
        proposed = deepcopy(store.state)
        proposed.items = [NormalItem(BOX, 1234, 2, 0, flags=0)]
        self.assertNotIn('bound_points', proposed.wallets)
        proposed.wallets['bound_points'] = 0
        store._commit(proposed)
        raw = fixture.request(box=BOX, count=1, selected=(REWARD,), flow=927)
        success = response(wire.OPEN_BOX_RSP, wire.open_box_response(0, BOX, 0, 1))
        failure = response(wire.OPEN_BOX_RSP, wire.open_box_response(-1, BOX, 0, 0))
        initial_packets = host.handle_request(wire.OPEN_BOX_REQ, raw)
        self.assertIn(success, initial_packets)
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == BOX), 1)
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == REWARD), 18)
        self.assertEqual(len(store.state.identity['history']), 1)
        self.assertEqual(store.state.wallets['bound_points'], 0)
        self.assertFalse(any(i.template_id == PEER_ITEM for i in store.state.items))
        old_live = deepcopy(store.state), store.persisted_sha256
        old_inventory_packet = build_update(store.state.items)
        paid_bytes = path.read_bytes()
        command = wire.parse_open_box_request(raw[28:])
        self.assertIsNotNone(host.tx.previous('cook_box', command, raw))

        # 独立进程避免commit_family_saves将本进程旧owner的_live_stores同步。
        script = (
            'import sys; from pathlib import Path; '
            'from static import test_mall_key_box_receipt_freshness_20261126 as helper; '
            'sys.addaudithook(helper.temp_writes_only); helper.ACTOR=int(sys.argv[2]); '
            'helper.stage_pending(Path(sys.argv[1]))'
        )
        staged = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', script,
            str(path), str(fixture.ACTOR)], cwd=ROOT, capture_output=True, encoding='utf-8')
        self.assertEqual(staged.returncode, 0, staged.stdout + staged.stderr)
        journal = self.root / saves._FAMILY_JOURNAL
        self.assertTrue(journal.is_file())
        journal_bytes = journal.read_bytes()
        rows = json.loads(journal_bytes)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], fixture.ACTOR)
        self.assertEqual(rows[0][1], store.persisted_sha256)
        self.assertNotEqual(rows[0][2], rows[0][1])
        self.assertEqual(path.read_bytes(), paid_bytes)
        self.assertEqual((store.state, store.persisted_sha256), old_live)

        with patch.object(store, 'assert_current_save', wraps=store.assert_current_save) as freshness:
            with patch('native_purchase_store._recover_family_save', wraps=saves._recover_family_save) as recovery:
                with patch.object(host.mall, 'snapshot_packets', wraps=host.mall.snapshot_packets) as snapshot:
                    with patch.object(store, '_commit', wraps=store._commit) as committed:
                        with patch.object(store, '_deliver', wraps=store._deliver) as delivered:
                            with patch.object(host.cook_boxes, '_quote', wraps=host.cook_boxes._quote) as quoted:
                                stale_packets = host.handle_request(wire.OPEN_BOX_REQ, raw)
        self.assertEqual(stale_packets, [failure])
        self.assertEqual(freshness.call_count, 1)
        self.assertEqual(recovery.call_count, 1)
        self.assertEqual(snapshot.call_count, 0)
        self.assertEqual((committed.call_count, delivered.call_count, quoted.call_count), (0, 0, 0))
        self.assertFalse(journal.exists())
        self.assertNotEqual(path.read_bytes(), paid_bytes)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), rows[0][2])
        self.assertEqual((store.state, store.persisted_sha256), old_live)
        recovered_files = self.files()

        loaded = PurchaseStore(path, fixture.ACTOR, policies, wall_clock=self.clock)
        self.assertEqual(loaded.state.wallets['bound_points'], 13)
        self.assertEqual(sum(i.count for i in loaded.state.items if i.template_id == PEER_ITEM), 1)
        self.assertEqual(loaded.state.identity['history'], old_live[0].identity['history'])
        cold = self.owner(loaded)
        self.assertEqual(cold.c.session_nonce, host.c.session_nonce)
        self.assertEqual(self.files(), recovered_files)
        current_live = deepcopy(loaded.state), loaded.persisted_sha256
        current_inventory_packet = build_update(loaded.state.items)
        self.assertNotEqual(current_inventory_packet, old_inventory_packet)
        with patch.object(loaded, 'assert_current_save', wraps=loaded.assert_current_save) as cold_freshness:
            with patch.object(cold.mall, 'snapshot_packets', wraps=cold.mall.snapshot_packets) as cold_snapshot:
                with patch.object(loaded, '_commit', wraps=loaded._commit) as cold_commit:
                    with patch.object(loaded, '_deliver', wraps=loaded._deliver) as cold_delivery:
                        with patch.object(cold.cook_boxes, '_quote', wraps=cold.cook_boxes._quote) as cold_quote:
                            cold_packets = cold.handle_request(wire.OPEN_BOX_REQ, raw)
        self.assertEqual([p for p in cold_packets if int.from_bytes(p[4:8], 'big') == wire.OPEN_BOX_RSP], [success])
        self.assertIn(current_inventory_packet, cold_packets)
        self.assertNotIn(old_inventory_packet, cold_packets)
        self.assertEqual(cold_freshness.call_count, 1)
        self.assertEqual(cold_snapshot.call_count, 1)
        self.assertEqual((cold_commit.call_count, cold_delivery.call_count, cold_quote.call_count), (0, 0, 0))
        self.assertEqual(sum(i.count for i in loaded.state.items if i.template_id == BOX), 1)
        self.assertEqual(sum(i.count for i in loaded.state.items if i.template_id == REWARD), 18)
        self.assertEqual(sum(i.count for i in loaded.state.items if i.template_id == PEER_ITEM), 1)
        self.assertEqual(loaded.state.wallets['bound_points'], 13)
        self.assertEqual(loaded.state.identity['history'], old_live[0].identity['history'])
        self.assertEqual((loaded.state, loaded.persisted_sha256), current_live)
        self.assertEqual(self.files(), recovered_files)
        OBSERVATIONS[self._testMethodName] = dict(
            canonical_temp_store_path=str(path), source_box=BOX, reward=REWARD,
            real_identity_owner=True, original_paid_request=True, source_after_payment=1, reward_count=18,
            helper='static.test_mall_key_box_receipt_freshness_20261126.stage_pending',
            helper_process_exit_code=staged.returncode, real_commit_family_saves=True,
            failure_injection='existing helper denies only target replace after durable journal',
            journal_sha256=hashlib.sha256(journal_bytes).hexdigest(),
            journal_before_sha256=rows[0][1], journal_after_sha256=rows[0][2],
            stale_owner=dict(freshness_calls=freshness.call_count, recovery_calls=recovery.call_count,
                packets=['0x7dcf'], ret=-1, count=0, snapshot_calls=snapshot.call_count,
                commit_calls=committed.call_count, delivery_calls=delivered.call_count,
                quote_calls=quoted.call_count, journal_removed=True, old_live_unchanged=True),
            cold_owner=dict(same_nonce=True, same_request=True, freshness_calls=cold_freshness.call_count,
                snapshot_calls=cold_snapshot.call_count, commit_calls=cold_commit.call_count,
                delivery_calls=cold_delivery.call_count, quote_calls=cold_quote.call_count,
                current_inventory_packet=True, old_inventory_packet_absent=True,
                peer_bound_points=13, peer_item=PEER_ITEM, peer_item_count=1,
                source_remaining=1, reward_count=18, history_count=1, state_and_files_unchanged=True))


if __name__ == '__main__':
    sys.addaudithook(temp_writes_only)
    initial = hashes()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(CookBoxPendingReplayTests)
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    final = hashes()
    print('COOK_BOX_PENDING_RESULT=' + json.dumps(dict(tests_run=result.testsRun,
        failures=len(result.failures), errors=len(result.errors), skipped=len(result.skipped),
        input_sha256_before=initial, input_sha256_after=final, inputs_unchanged=initial == final,
        observations=OBSERVATIONS), ensure_ascii=False))
    sys.exit(0 if result.wasSuccessful() and initial == final else 1)
