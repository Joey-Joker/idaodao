"""伙伴三类只读查询：当前存档可读，旧会话和IO失败不得发送旧状态。"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'static'))
import test_mall_partner_receipt_freshness_20261126 as receipt
import native_inventory_store
import native_partner_catalog as catalog
import native_purchase_store as saves
from native_purchase_store import Offer, PurchaseStore
import partner_protocol as protocol
import partner_state
from test_partner_protocol import decode, OUTPUT

ACTOR = receipt.ACTOR
STAMP = receipt.STAMP
EVIDENCE = {}


def updated_proposal(store):
    proposed = deepcopy(store.state)
    proposed.partners['owned']['1']['level'] = 61
    proposed.partners['equipment'][0]['id'] = 2
    proposed.partners['dispatches']['1001']['claimed'] = 1
    store._deliver(proposed, Offer('partner.query.external', 1001305, 1, 'points', 0, 1), 1)
    return proposed


def external_commit(path, pending):
    """独立进程写真实Store；pending分支在日志提交后注入角色文件替换失败。"""
    store = PurchaseStore(path, ACTOR, receipt.MallCatalog().policies, wall_clock=lambda: STAMP)
    before = store.path.read_bytes()
    proposed = updated_proposal(store)
    if pending:
        replace = native_inventory_store.atomic_replace

        def fail_role(source, target):
            if Path(target) == store.path:
                raise OSError('partner query external role write failure')
            return replace(source, target)

        with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
            try:
                with saves.purchase_save_guard:
                    saves.commit_family_saves(store.path.parent, [(store, proposed)])
            except saves.FamilySavePending:
                pass
            else:
                raise AssertionError('expected durable pending transaction')
        assert store.path.read_bytes() == before
    else:
        store._commit(proposed)
    journal = store.path.parent / saves._FAMILY_JOURNAL
    assert journal.exists() == pending
    print(json.dumps(dict(before_sha256=hashlib.sha256(before).hexdigest(),
        committed_sha256=store.persisted_sha256, pending=pending,
        journal_sha256=hashlib.sha256(journal.read_bytes()).hexdigest() if pending else None,
        system_temp_only_enforced=True, write_destination_count=len(receipt.WRITES))))


class QueryChecks:
    @classmethod
    def setUpClass(cls):
        cls.catalog = receipt.MallCatalog()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='partner_query_role_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now, self.sequence, self.events = STAMP, 0, []
        self.role = dict(actor_id=ACTOR, name='伙伴查询隔离', career=5, level=200)
        self.attach()
        proposed = deepcopy(self.store.state)
        proposed.partners['owned']['1'] = dict(partner_state.new_partner(), level=60, last_dispatch=STAMP - 3600)
        proposed.partners['equipment'] = [dict(id=1, template_id=15113, partner_id=0, slot=3, quality=3)]
        proposed.partners['dispatches']['1001'] = dict(partner_ids=[1], started_at=STAMP - 3600, ready_at=STAMP, claimed=0)
        self.store._commit(proposed)
        self.mall._restore()

    def attach(self):
        receipt.ReceiptChecks.attach(self)

    def snapshot(self):
        return deepcopy(self.store.state), deepcopy(self.mall.items.bag.items), self.store.path.read_bytes(), self.store.persisted_sha256

    def request(self):
        self.sequence += 1
        body = b'\0' if self.mid == protocol.LIST_REQ else struct.pack('>i', 0)
        return struct.pack('>IIQQI', 28 + len(body), self.mid, self.sequence, ACTOR, self.mid) + body

    def observe(self, raw, packets):
        observation = dict(request_hex=raw.hex(), opcodes=[hex(int.from_bytes(p[4:8], 'big')) for p in packets],
            saved_sha256=hashlib.sha256(self.store.path.read_bytes()).hexdigest() if self.store.path.exists() else None,
            persisted_sha256=self.store.persisted_sha256, journal_exists=(self.root / saves._FAMILY_JOURNAL).exists())
        for packet in packets:
            if int.from_bytes(packet[4:8], 'big') != self.mid + 1:
                continue
            cpu, status, consumed = decode(0x3B9D970, packet[8:])
            self.assertEqual((status, consumed), (0, len(packet) - 8))
            if self.mid == protocol.LIST_REQ:
                base = OUTPUT + 4
                fact = dict(partner_count=cpu.read(base, 4), partner_level=cpu.read(base + 8, 4),
                    equipment_count=cpu.read(base + 0x225c4, 4), equipment_id=cpu.read(base + 0x225cc, 4),
                    dispatch_count=cpu.read(base + 0x36aec, 4), claimed=cpu.read(base + 0x36b00, 4))
            elif self.mid == protocol.EQUIP_LIST_REQ:
                fact = dict(result=struct.unpack_from('>i', packet, 12)[0],
                    equipment_count=struct.unpack_from('>i', packet, 16)[0],
                    equipment_id=struct.unpack_from('>i', packet, 24)[0] if len(packet) > 24 else 0,
                    current_id=struct.unpack_from('>i', packet, len(packet) - 4)[0])
            else:
                count = struct.unpack_from('>i', packet, 12)[0]
                fact = dict(dispatch_count=count, claimed=struct.unpack_from('>i', packet, 28)[0] if count else 0)
            observation.update(reply_hex=packet.hex(), decoded=fact, decoder_status=status, decoder_consumed=consumed)
        EVIDENCE.setdefault(self.id(), []).append(observation)
        return packets

    def query(self):
        raw = self.request()
        return self.observe(raw, self.partners.handle_request(self.mid, raw))

    def assert_current(self, packets, *, changed=False, empty=False):
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [self.mid + 1])
        fact = EVIDENCE[self.id()][-1]['decoded']
        if self.mid == protocol.LIST_REQ:
            self.assertEqual((fact['partner_count'], fact['equipment_count'], fact['dispatch_count']), (0, 0, 0) if empty else (1, 1, 1))
            if not empty:
                self.assertEqual((fact['partner_level'], fact['equipment_id'], fact['claimed']), (61, 2, 1) if changed else (60, 1, 0))
        elif self.mid == protocol.EQUIP_LIST_REQ:
            self.assertEqual((fact['result'], fact['equipment_count'], fact['current_id']),
                             (0, 0, 0) if empty else (0, 1, 2 if changed else 1))
            if not empty:
                self.assertEqual(fact['equipment_id'], 2 if changed else 1)
        else:
            self.assertEqual((fact['dispatch_count'], fact['claimed']), (0, 0) if empty else (1, int(changed)))

    def assert_rejected(self, packets):
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [0x1343])
        self.assertTrue(packets[0][12:])

    def external(self, *, pending):
        process = subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()),
            '--external', str(self.store.path), 'pending' if pending else 'complete'],
            capture_output=True, text=True, check=True)
        fact = json.loads(process.stdout)
        EVIDENCE.setdefault(self.id(), []).append(dict(external_process=fact))
        self.assertNotEqual(fact['committed_sha256'], self.store.persisted_sha256)
        return fact

    def test_current_query_repeats_and_reads_own_new_commit_without_writing(self):
        before = self.snapshot()
        with patch.object(self.store, '_commit', side_effect=AssertionError('normal query must not write')):
            for _ in range(2):
                self.assert_current(self.query())
        self.assertEqual(self.snapshot(), before)
        self.store._commit(updated_proposal(self.store))
        self.mall._restore()
        before = self.snapshot()
        self.assert_current(self.query(), changed=True)
        self.assertEqual(self.snapshot(), before)

    def test_external_commit_rejects_old_session_and_cold_login_reads_latest(self):
        self.assert_current(self.query())
        self.external(pending=False)
        before = self.snapshot()
        self.assert_rejected(self.query())
        self.assertEqual(self.snapshot(), before)
        self.attach()
        before = self.snapshot()
        self.assert_current(self.query(), changed=True)
        self.assertEqual(self.snapshot(), before)

    def test_role_read_io_failure_is_retryable_without_old_data(self):
        before = self.snapshot()
        open_path = Path.open

        def fail_role(path, *args, **kwargs):
            if path == self.store.path:
                raise OSError('partner query role read failure')
            return open_path(path, *args, **kwargs)

        raw = self.request()
        with patch.object(Path, 'open', new=fail_role):
            packets = self.partners.handle_request(self.mid, raw)
        self.assert_rejected(self.observe(raw, packets))
        self.assertEqual(self.snapshot(), before)
        self.assert_current(self.query())
        self.assertEqual(self.snapshot(), before)

    def test_external_pending_transaction_recovers_then_rejects_old_session(self):
        fact = self.external(pending=True)
        before = deepcopy(self.store.state), deepcopy(self.mall.items.bag.items)
        self.assert_rejected(self.query())
        self.assertEqual((self.store.state, self.mall.items.bag.items), before)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), fact['committed_sha256'])
        self.attach()
        before = self.snapshot()
        self.assert_current(self.query(), changed=True)
        self.assertEqual(self.snapshot(), before)

    def test_pending_recovery_io_failure_rejects_then_recovers_on_retry(self):
        self.external(pending=True)
        before = self.snapshot()
        journal = self.root / saves._FAMILY_JOURNAL
        journal_before = journal.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('partner query recovery write failure')):
            packets = self.query()
        self.assert_rejected(packets)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(journal.read_bytes(), journal_before)
        self.assert_rejected(self.query())
        self.attach()
        before = self.snapshot()
        self.assert_current(self.query(), changed=True)
        self.assertEqual(self.snapshot(), before)

    def test_registered_live_pending_transaction_recovers_and_allows_query(self):
        peer = PurchaseStore(self.store.path, ACTOR, self.catalog.policies, wall_clock=lambda: self.now)
        proposed = deepcopy(peer.state)
        proposed.wallets['bound_points'] += 7
        old_bytes = self.store.path.read_bytes()
        replace = native_inventory_store.atomic_replace

        def fail_role(source, target):
            if Path(target) == self.store.path:
                raise OSError('partner query registered role write failure')
            return replace(source, target)

        with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
            with self.assertRaises(saves.FamilySavePending):
                with saves.purchase_save_guard:
                    saves.commit_family_saves(self.root, [(peer, proposed)])
        self.assertEqual(self.store.persisted_sha256, peer.persisted_sha256)
        self.assertNotEqual(hashlib.sha256(old_bytes).hexdigest(), self.store.persisted_sha256)
        expected = deepcopy(self.store.state)
        self.assert_current(self.query())
        self.assertEqual(self.store.state, expected)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), self.store.persisted_sha256)
        before = self.snapshot()
        self.assert_current(self.query())
        self.assertEqual(self.snapshot(), before)

    def test_empty_unpersisted_low_level_query_still_returns_original_empty_data(self):
        self.root = self.root / 'empty'
        self.root.mkdir()
        self.role['level'] = 1
        self.attach()
        before = deepcopy(self.store.state)
        self.assertFalse(self.store.path.exists())
        self.assert_current(self.query(), empty=True)
        self.assertFalse(self.store.path.exists())
        self.assertEqual(self.store.state, before)


class ListQueryFreshness(QueryChecks, unittest.TestCase):
    mid = protocol.LIST_REQ


class EquipmentQueryFreshness(QueryChecks, unittest.TestCase):
    mid = protocol.EQUIP_LIST_REQ


class DispatchInfoQueryFreshness(QueryChecks, unittest.TestCase):
    mid = protocol.DISPATCH_INFO_REQ


def source_hashes():
    result = receipt.source_hashes()
    path = 'static/test_mall_partner_query_freshness_20261126.py'
    result[path] = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
    return result


def main():
    sys.addaudithook(receipt.temp_write_guard)
    if len(sys.argv) == 4 and sys.argv[1] == '--external':
        external_commit(Path(sys.argv[2]), pending=sys.argv[3] == 'pending')
        return 0
    run_dir = Path(tempfile.mkdtemp(prefix='partner_query_freshness_'))
    before, started = source_hashes(), time.monotonic()
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(cls)
        for cls in (ListQueryFreshness, EquipmentQueryFreshness, DispatchInfoQueryFreshness))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    after = source_hashes()
    report = dict(schema='partner-query-freshness-run-20261126-v1', store_version=saves.VERSION,
        tests_run=result.testsRun, success=result.wasSuccessful(), elapsed_seconds=round(time.monotonic() - started, 3),
        failures=[dict(test=str(test), traceback=trace) for test, trace in result.failures],
        errors=[dict(test=str(test), traceback=trace) for test, trace in result.errors],
        sources_stable=before == after, source_hashes_before=before, source_hashes_after=after,
        system_temp_only_enforced=True, write_destinations=sorted(receipt.WRITES), evidence=EVIDENCE)
    target = run_dir / 'results.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('RESULT_JSON=' + str(target), flush=True)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
