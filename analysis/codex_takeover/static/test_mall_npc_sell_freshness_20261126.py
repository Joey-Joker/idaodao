"""NPC action3生产契约回归；IO故障须返回原生失败包，库存写入仅限系统临时目录。"""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_npc_shops import NpcShops
from native_pet_shop_sales import quote
from native_purchase_store import PurchaseStore
import native_purchase_store as saves
from npc_protocol import build_npc_shop_sell_response
from role_appearance_store import store_path
from static.test_mall_npc_shops_freshness_20261126 import external_proposal, stage_pending
from static.test_npc_shops import OWNER, NPC, SHOP, req

NONCE = 'npc-sell-freshness-20261126'
TEMP = Path(tempfile.gettempdir()).resolve()
REPORT = ROOT / 'static/mall/npc_sell_freshness_20261126.json'
BACKUP = ROOT / 'backups/mall_six_agents_20261125/npc_sell_freshness_20261126'
OBSERVATIONS = {}
WRITE_TARGETS = set()


def temp_writes_only(event, args):
    paths = []
    if event == 'open':
        path, mode, flags = args
        if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            paths = [path]
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        paths = args[:1]
    elif event in ('os.rename', 'os.replace'):
        paths = args[:2]
    for value in paths:
        if isinstance(value, (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(value)).resolve()
            if path != REPORT and not path.is_relative_to(TEMP):
                raise PermissionError('NPC sell write outside system temp: ' + str(path))
            WRITE_TARGETS.add(str(path))


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class NpcSellFreshnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.shop_catalog = json.loads((ROOT / 'static/npc/npc_shop_catalog.json').read_bytes())
        cls.functions = json.loads((ROOT / 'static/npc/npc_service_functions.json').read_bytes())

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='mall_npc_sell_freshness_')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.events = []
        self.sold = NormalItem(1801417, 5, 2, 7, flags=1)
        self.world = SimpleNamespace(scene='npc-sell-freshness', functions=self.functions)
        self.world.interaction_point = lambda actor: dict(template_id=10108085) if actor == NPC else None
        self.mall, self.handler = self.open()
        self.store = self.mall.store
        self.store._commit(deepcopy(self.store.state))
        self.mall._restore()
        body = struct.pack('>BQIIB', 3, NPC, 2, 7, 0)
        self.raw = struct.pack('>IIQQI', 28 + len(body), 0x37de, 31, OWNER, 0x37de) + body
        self.assertEqual(len(self.raw), 46)

    def open(self):
        effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=lambda: 100.)
        owner = SimpleNamespace(actor=OWNER,
            save_path=store_path(self.root, OWNER).with_suffix('').with_suffix('.json'),
            bag=SimpleNamespace(items={(2, 7): deepcopy(self.sold)}, effect_handler=effect),
            transfers=SimpleNamespace(stack_limits={}))
        mall = Mall(owner, NONCE, lambda *a, **kw: None, catalog=self.catalog,
            wallets=dict(points=1000000, bound_points=1000000, score=1000000, silver=1000000, bound_silver=1000000))
        handler = NpcShops(self.world, mall, NONCE, lambda event, **kw: self.events.append((event, kw)),
            catalog=self.shop_catalog, role=dict(actor_id=OWNER, level=100))
        self.assertEqual(mall.store.path, store_path(self.root, OWNER))
        self.assertTrue(mall.store.path.is_relative_to(TEMP))
        opened = handler.handle_request(0x37de, req(1, NPC, SHOP))
        self.assertEqual(int.from_bytes(opened[0][25:29], 'big', signed=True), 0)
        return mall, handler

    def use_voucher(self):
        self.sold = NormalItem(9554002, 5, 1, 7, flags=1)
        draft = deepcopy(self.store.state)
        draft.items = [deepcopy(self.sold)]
        self.store._commit(draft)
        self.mall._restore()

    def snapshot(self, mall=None):
        mall = mall or self.mall
        return (deepcopy(mall.store.state), deepcopy(mall.items.bag.items),
            mall.store.path.read_bytes(), mall.store.persisted_sha256)

    def send(self, label, *, mall=None, handler=None):
        mall, handler = mall or self.mall, handler or self.handler
        before = self.snapshot(mall)
        fact = dict(request_hex=self.raw.hex(), sold_template=self.sold.template_id,
            expected_failure_hex=build_npc_shop_sell_response(NPC, 2, 7, 0, error=-1).hex())
        OBSERVATIONS[self._testMethodName + '.' + label] = fact
        try:
            replies = handler.handle_request(0x37de, self.raw)
        except (ValueError, OSError) as error:
            fact.update(raised=type(error).__name__, reason=str(error), native_result_returned=False)
            raise
        else:
            fact.update(opcodes=[hex(opcode(p)) for p in replies],
                shop_results=[dict(action=p[12], error=int.from_bytes(p[29:33], 'big', signed=True), hex=p.hex())
                    for p in replies if opcode(p) == 0x37dd],
                native_result_returned=any(opcode(p) == 0x37dd and p[12] == 3 for p in replies),
                absolute_inventory_sent=any(opcode(p) in (0x6f5, 0x3e82) for p in replies),
                absolute_money_sent=any(opcode(p) == 0x6cd for p in replies),
                wire_money=[dict(silver=int.from_bytes(p[20:28], 'big'), bound_silver=int.from_bytes(p[28:36], 'big'),
                    bound_points=int.from_bytes(p[36:44], 'big')) for p in replies if opcode(p) == 0x6cd])
            for packet in replies:
                self.assertEqual(int.from_bytes(packet[:4], 'big'), len(packet))
            return replies
        finally:
            after = self.snapshot(mall)
            fact.update(state_unchanged=before[0] == after[0], live_bag_unchanged=before[1] == after[1],
                file_unchanged=before[2] == after[2], digest_unchanged=before[3] == after[3],
                state_and_live_bag_match=mall.items.bag.items == {(i.container, i.position): i for i in mall.store.state.items},
                persisted_sha256=mall.store.persisted_sha256, file_sha256=hashlib.sha256(after[2]).hexdigest(),
                pending_journal_exists=(self.root / saves._FAMILY_JOURNAL).exists(),
                wallets=dict(mall.store.state.wallets), receipt_count=len(mall.store.state.receipts))

    def assert_success(self, replies):
        self.assertEqual(replies[-1], build_npc_shop_sell_response(NPC, 2, 7, 0, error=0, item=self.sold))

    def assert_failure(self, replies):
        self.assertEqual(replies, [build_npc_shop_sell_response(NPC, 2, 7, 0, error=-1)])

    def peer_commit(self):
        peer = PurchaseStore(self.store.path, OWNER, self.catalog.policies)
        peer._commit(external_proposal(peer))
        return peer

    def pending(self, *, external=True):
        if external:
            process = subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()), '--stage-pending', str(self.store.path)],
                cwd=self.root, check=True, capture_output=True, text=True, encoding='utf-8')
            fact = json.loads(process.stdout)
        else:
            fact = stage_pending(self.store.path, self.catalog.policies)
        journal = self.root / saves._FAMILY_JOURNAL
        self.assertEqual(hashlib.sha256(journal.read_bytes()).hexdigest(), fact['journal_sha256'])
        OBSERVATIONS[self._testMethodName + '.pending'] = dict(external_process=external, **fact)
        return fact

    def test_current_trade_in_exact_replay_and_cold_load(self):
        self.assert_success(self.send('new_sale'))
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 1801418), 100)
        self.assertFalse(any(i.template_id == 1801417 for i in self.store.state.items))
        self.assertEqual(len(self.store.state.receipts), 1)
        before = self.snapshot()
        self.assert_success(self.send('exact_replay'))
        self.assertEqual(self.snapshot(), before)
        mall, handler = self.open()
        before = self.snapshot(mall)
        self.assert_success(self.send('cold_replay', mall=mall, handler=handler))
        self.assertEqual(self.snapshot(mall), before)

    def test_current_money_sale_exact_replay_and_cold_load(self):
        self.use_voucher()
        money, price = quote(self.sold)
        self.assertEqual(money, 3)
        before = self.store.state.wallets['bound_points']
        result = self.send('new_sale')
        self.assert_success(result)
        self.assertIn(self.mall.money(), result)
        self.assertEqual(self.store.state.wallets['bound_points'], before + price)
        before = self.snapshot()
        self.assert_success(self.send('exact_replay'))
        self.assertEqual(self.snapshot(), before)
        mall, handler = self.open()
        before = self.snapshot(mall)
        self.assert_success(self.send('cold_replay', mall=mall, handler=handler))
        self.assertEqual(self.snapshot(mall), before)

    def test_external_commit_blocks_new_sale_without_overwrite(self):
        self.peer_commit()
        before = self.snapshot()
        self.assert_failure(self.send('stale_new'))
        self.assertEqual(self.snapshot(), before)

    def test_external_commit_blocks_committed_replay_without_old_snapshot(self):
        self.use_voucher()
        self.assert_success(self.send('new_sale'))
        self.peer_commit()
        before = self.snapshot()
        self.assert_failure(self.send('stale_replay'))
        self.assertEqual(self.snapshot(), before)
        mall, handler = self.open()
        before = self.snapshot(mall)
        result = self.send('cold_current_replay', mall=mall, handler=handler)
        self.assert_success(result)
        self.assertIn(mall.money(), result)
        self.assertEqual(self.snapshot(mall), before)

    def test_external_pending_recovers_then_blocks_new_sale(self):
        fact = self.pending()
        state, bag = deepcopy(self.store.state), deepcopy(self.mall.items.bag.items)
        self.assert_failure(self.send('pending_new'))
        self.assertEqual((self.store.state, self.mall.items.bag.items), (state, bag))
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), fact['committed_sha256'])
        mall, handler = self.open()
        self.assert_success(self.send('cold_current_new', mall=mall, handler=handler))

    def test_external_pending_recovers_then_blocks_committed_replay(self):
        self.assert_success(self.send('new_sale'))
        fact = self.pending()
        state, bag = deepcopy(self.store.state), deepcopy(self.mall.items.bag.items)
        self.assert_failure(self.send('pending_replay'))
        self.assertEqual((self.store.state, self.mall.items.bag.items), (state, bag))
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), fact['committed_sha256'])
        mall, handler = self.open()
        before = self.snapshot(mall)
        self.assert_success(self.send('cold_current_replay', mall=mall, handler=handler))
        self.assertEqual(self.snapshot(mall), before)

    def test_registered_pending_recovers_before_new_sale(self):
        self.pending(external=False)
        self.assert_success(self.send('registered_pending_new'))
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(self.store.persisted_sha256, hashlib.sha256(self.store.path.read_bytes()).hexdigest())
        self.assertEqual(self.mall.items.bag.items, {(i.container, i.position): i for i in self.store.state.items})

    def test_registered_pending_recovers_before_committed_replay(self):
        self.use_voucher()
        self.assert_success(self.send('new_sale'))
        fact = self.pending(external=False)
        self.assert_success(self.send('registered_pending_replay'))
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), fact['committed_sha256'])
        self.assertEqual(self.mall.items.bag.items, {(i.container, i.position): i for i in self.store.state.items})

    def test_new_sale_read_io_failure_must_return_native_failure(self):
        before = self.snapshot()
        try:
            with patch('native_purchase_store._read_purchase_bytes', side_effect=OSError('NPC sale authoritative read failure')):
                self.assert_failure(self.send('read_failure'))
        finally:
            self.assertEqual(self.snapshot(), before)

    def test_committed_replay_read_io_failure_must_return_native_failure(self):
        self.assert_success(self.send('new_sale'))
        before = self.snapshot()
        try:
            with patch('native_purchase_store._read_purchase_bytes', side_effect=OSError('NPC sale authoritative read failure')):
                self.assert_failure(self.send('read_failure'))
        finally:
            self.assertEqual(self.snapshot(), before)

    def test_new_sale_actual_write_failure_must_return_native_failure(self):
        before = self.snapshot()
        try:
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('NPC sale actual atomic replacement failure')) as writer:
                try:
                    self.assert_failure(self.send('write_failure'))
                finally:
                    OBSERVATIONS[self._testMethodName + '.writer_calls'] = writer.call_count
                    self.assertEqual(writer.call_count, 1)
        finally:
            self.assertEqual(self.snapshot(), before)
            self.assertFalse(any(event == 'npc_shop_sale' for event, kw in self.events))

    def test_pending_recovery_write_failure_new_sale_must_return_native_failure(self):
        self.pending_failure(committed=False)

    def test_pending_recovery_write_failure_committed_replay_must_return_native_failure(self):
        self.pending_failure(committed=True)

    def pending_failure(self, *, committed):
        if committed:
            self.assert_success(self.send('new_sale'))
        self.pending()
        before = self.snapshot()
        journal = self.root / saves._FAMILY_JOURNAL
        raw = journal.read_bytes()
        try:
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('NPC sale pending recovery write failure')) as writer:
                try:
                    self.assert_failure(self.send('pending_failure'))
                finally:
                    OBSERVATIONS[self._testMethodName + '.writer_calls'] = writer.call_count
                    self.assertEqual(writer.call_count, 1)
        finally:
            self.assertEqual(self.snapshot(), before)
            self.assertEqual(journal.read_bytes(), raw)


if __name__ == '__main__':
    sys.addaudithook(temp_writes_only)
    if '--stage-pending' in sys.argv:
        print(json.dumps(stage_pending(Path(sys.argv[-1]), MallCatalog().policies)))
    else:
        phase = sys.argv[sys.argv.index('--phase') + 1] if '--phase' in sys.argv else 'after'
        started = time.perf_counter()
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(NpcSellFreshnessTests))
        if '--write-evidence' in sys.argv:
            manifest = json.loads((BACKUP / 'manifest.json').read_bytes())
            sources = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in manifest['readonly_sources']}
            production_errors = []
            fixture_errors = []
            for test, trace in result.errors:
                facts = [v for k, v in OBSERVATIONS.items() if k.startswith(test._testMethodName + '.') and isinstance(v, dict)]
                target = production_errors if any(v.get('raised') in ('OSError', 'FamilySavePending') for v in facts) else fixture_errors
                target.append(test.id())
            data = json.loads(REPORT.read_bytes()) if REPORT.exists() else {}
            history = data.setdefault('runs', {})
            if 'before' not in history and 'run' in data:
                history['before'] = data['run']
                data['baseline_summary'] = data['summary']
            run = dict(tests_run=result.testsRun, passed_count=result.testsRun-len(result.failures)-len(result.errors),
                    failures=len(result.failures), errors=len(result.errors), fixture_errors=fixture_errors,
                    production_io_errors=production_errors, seconds=round(time.perf_counter()-started, 3),
                    failures_and_errors=[dict(test=t.id(), traceback=trace) for t, trace in [*result.failures, *result.errors]],
                    observations=OBSERVATIONS, source_hashes=sources,
                    source_drift={p:dict(before=manifest['readonly_sources'][p], current=h) for p,h in sources.items() if manifest['readonly_sources'][p]!=h},
                    actual_write_targets=sorted(WRITE_TARGETS-{str(REPORT)}))
            after = phase == 'after'
            data.update(task='npc_sell_freshness_20261126',
                status=('targeted_tests_passed' if result.wasSuccessful() else 'targeted_tests_failed') if after else 'readonly_reproduction_recorded',
                production_write_authorized=after, production_modified_paths=['native_npc_shops.py'] if after else [],
                actual_modified_paths=(['native_npc_shops.py'] if after else []) +
                    ['static/test_mall_npc_sell_freshness_20261126.py', 'static/mall/npc_sell_freshness_20261126.json'],
                backup=BACKUP.relative_to(ROOT).as_posix(), schema_version=saves.VERSION,
                test_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), run=run,
                scope=dict(inventory_final_targets_system_temp_only=True, live_role_files_used=False,
                    production_consumer_methods_replaced=False, shared_game_restarted=False, buy_tests_repeated=False))
            history[phase] = run
            REPORT.write_text(json.dumps(data, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
        raise SystemExit(0 if result.wasSuccessful() else 1)
