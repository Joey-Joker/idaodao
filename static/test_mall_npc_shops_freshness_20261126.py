"""直接调用普通货币NPC货架生产入口；库存最终写入仅限系统临时目录。"""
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
from native_purchase_store import Offer, PurchaseStore
import native_inventory_store
import native_purchase_store as saves
from npc_protocol import build_npc_shop_buy_response
from role_appearance_store import store_path
from static.test_npc_shops import OWNER, NPC, SHOP, req

NONCE = 'npc-shops-freshness-20261126'
TEMP = Path(tempfile.gettempdir()).resolve()
REPORT = ROOT / 'static/mall/npc_shops_freshness_20261126.json'
BACKUP = ROOT / 'backups/mall_six_agents_20261125/npc_shops_freshness_20261126'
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
                raise PermissionError('NPC shop test write outside system temp: ' + str(path))
            WRITE_TARGETS.add(str(path))


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


def external_proposal(peer):
    draft = deepcopy(peer.state)
    draft.wallets['silver'] += 13
    draft.wallets['bound_silver'] += 17
    draft.wallets['bound_points'] += 37
    peer._deliver(draft, Offer('npc-freshness.external', 1001305, 4, 'points', 0, 1), 1)
    return draft


def stage_pending(path, policies):
    peer = PurchaseStore(path, OWNER, policies)
    draft = external_proposal(peer)
    original = native_inventory_store.atomic_replace

    def fail_role(source, target):
        if Path(target) == path:
            raise OSError('NPC shop fixture role failure after durable journal')
        return original(source, target)

    with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
        with saves.purchase_save_guard:
            try:
                saves.commit_family_saves(path.parent, [(peer, draft)])
            except saves.FamilySavePending:
                pass
            else:
                raise AssertionError('Expected a real durable pending transaction')
    journal = path.parent / saves._FAMILY_JOURNAL
    rows = json.loads(journal.read_bytes())
    assert len(rows) == 1 and rows[0][0] == OWNER
    return dict(committed_sha256=rows[0][2], journal_sha256=hashlib.sha256(journal.read_bytes()).hexdigest())


class NpcShopsFreshnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.shop_catalog = json.loads((ROOT / 'static/npc/npc_shop_catalog.json').read_bytes())
        cls.functions = json.loads((ROOT / 'static/npc/npc_service_functions.json').read_bytes())

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='mall_npc_shops_freshness_')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.events = []
        self.world = SimpleNamespace(scene='npc-shop-freshness', functions=self.functions, out=False)
        self.world.interaction_point = lambda actor: dict(template_id=10108085) if actor == NPC and not self.world.out else None
        self.mall, self.handler = self.open()
        self.store = self.mall.store
        self.store._commit(deepcopy(self.store.state))
        self.mall._restore()
        eligible = [s for s in self.shop_catalog['shops'][str(SHOP)]['shelf_ids']
            if s in self.handler.offers and self.handler.offers[s].currency in ('silver', 'bound_silver', 'bound_points')
            and self.handler.offers[s].unit_price > 0]
        self.assertTrue(eligible, 'Need a real positive-price ordinary-currency shelf')
        self.shelf = min(eligible, key=lambda s: (self.handler.offers[s].unit_price, s))
        self.offer = self.handler.offers[self.shelf]
        self.raw = req(2, NPC, SHOP, self.shelf, 2, sequence=22)
        self.open_raw = req(1, NPC, SHOP)
        self.open_reply = self.handler.handle_request(0x37de, self.open_raw)
        self.assertEqual(int.from_bytes(self.open_reply[0][25:29], 'big', signed=True), 0)
        self.assertIsNone(self.handler.extra_stocks)
        OBSERVATIONS[self._testMethodName + '.shelf'] = dict(shop=SHOP, npc=NPC, npc_template=10108085,
            shelf=self.shelf, template_id=self.offer.template_id, pack_count=self.offer.pack_count,
            currency=self.offer.currency, unit_price=self.offer.unit_price, binding=self.offer.flags)

    def open(self):
        effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=lambda: 100.)
        item = NormalItem(1001913, 5, 12, 7, flags=1)
        owner = SimpleNamespace(actor=OWNER,
            save_path=store_path(self.root, OWNER).with_suffix('').with_suffix('.json'),
            bag=SimpleNamespace(items={(2, 7): item}, effect_handler=effect), transfers=SimpleNamespace(stack_limits={}))
        mall = Mall(owner, NONCE, lambda *a, **kw: None, catalog=self.catalog,
            wallets=dict(points=1000000, bound_points=1000000, score=1000000, silver=1000000, bound_silver=1000000))
        handler = NpcShops(self.world, mall, NONCE, lambda event, **kw: self.events.append((event, kw)),
            catalog=self.shop_catalog, role=dict(actor_id=OWNER, level=100))
        self.assertEqual(mall.store.path, store_path(self.root, OWNER))
        self.assertTrue(mall.store.path.is_relative_to(TEMP))
        handler.handle_request(0x37de, req(1, NPC, SHOP))
        return mall, handler

    def snapshot(self, mall=None):
        mall = mall or self.mall
        return (deepcopy(mall.store.state), deepcopy(mall.items.bag.items),
            mall.store.path.read_bytes() if mall.store.path.exists() else None, mall.store.persisted_sha256)

    def send(self, label, raw=None, *, mall=None, handler=None):
        mall, handler = mall or self.mall, handler or self.handler
        raw = self.raw if raw is None else raw
        before = self.snapshot(mall)
        fact = dict(request_hex=raw.hex())
        OBSERVATIONS[self._testMethodName + '.' + label] = fact
        try:
            replies = handler.handle_request(0x37de, raw)
        except (ValueError, OSError) as error:
            fact.update(raised=type(error).__name__, reason=str(error))
            raise
        else:
            fact.update(opcodes=[hex(opcode(p)) for p in replies],
                shop_results=[dict(action=p[12], error=int.from_bytes(p[25:29] if p[12] == 1 else p[-4:], 'big', signed=True)) for p in replies if opcode(p) == 0x37dd],
                absolute_inventory_sent=any(opcode(p) in (0x6f5, 0x3e82) for p in replies),
                absolute_money_sent=any(opcode(p) == 0x6cd for p in replies),
                money_matches_in_memory_store=[p for p in replies if opcode(p) == 0x6cd] == [mall.money()],
                wire_money=[dict(silver=int.from_bytes(p[20:28], 'big'), bound_silver=int.from_bytes(p[28:36], 'big'),
                    bound_points=int.from_bytes(p[36:44], 'big')) for p in replies if opcode(p) == 0x6cd])
            for packet in replies:
                self.assertEqual(int.from_bytes(packet[:4], 'big'), len(packet))
            return replies
        finally:
            after = self.snapshot(mall)
            journal = mall.store.path.parent / saves._FAMILY_JOURNAL
            fact.update(state_unchanged=before[0] == after[0], live_bag_unchanged=before[1] == after[1], file_unchanged=before[2] == after[2],
                state_and_live_bag_match=mall.items.bag.items == {(i.container, i.position): i for i in mall.store.state.items},
                persisted_sha256=mall.store.persisted_sha256,
                file_sha256=hashlib.sha256(after[2]).hexdigest() if after[2] is not None else None,
                pending_journal_exists=journal.exists(), wallets=dict(mall.store.state.wallets))

    def assert_success(self, replies):
        self.assertEqual(replies[-1], build_npc_shop_buy_response(NPC, SHOP, self.shelf, 2, stock=0, error=0))

    def assert_failure(self, replies):
        self.assertEqual([opcode(p) for p in replies], [0x37dd])
        self.assertEqual(replies[0], build_npc_shop_buy_response(NPC, SHOP, self.shelf, 2, stock=0, error=-1))

    def peer_commit(self):
        peer = PurchaseStore(self.store.path, OWNER, self.catalog.policies)
        peer._commit(external_proposal(peer))
        return peer

    def fail_reads(self):
        return patch('native_purchase_store._read_purchase_bytes', side_effect=OSError('NPC shop authoritative save read failure'))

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

    def test_current_paid_purchase_exact_replay_and_cold_load(self):
        before = self.snapshot()
        self.assert_success(self.send('paid'))
        self.assertEqual(self.store.state.wallets[self.offer.currency], before[0].wallets[self.offer.currency] - 2 * self.offer.unit_price)
        self.assertEqual(len(self.store.state.receipts), 1)
        saved = self.snapshot()
        self.assert_success(self.send('exact_replay'))
        self.assertEqual(self.snapshot(), saved)
        mall, handler = self.open()
        saved = self.snapshot(mall)
        self.assert_success(self.send('cold_replay_same_nonce', mall=mall, handler=handler))
        self.assertEqual(self.snapshot(mall), saved)

    def test_open_after_external_commit_is_static_and_has_no_absolute_save_state(self):
        self.assert_success(self.send('paid'))
        self.peer_commit()
        before = self.snapshot()
        replies = self.send('static_query', self.open_raw)
        self.assertEqual(replies, self.open_reply)
        self.assertEqual([opcode(p) for p in replies], [0x37dd])
        self.assertEqual(replies[0][12], 1)
        self.assertEqual(self.snapshot(), before)

    def test_open_with_pending_transaction_and_read_fault_only_returns_static_stock(self):
        self.assert_success(self.send('paid'))
        self.pending()
        before = self.snapshot()
        journal = self.root / saves._FAMILY_JOURNAL
        raw = journal.read_bytes()
        with self.fail_reads() as reader:
            self.assertEqual(self.send('static_pending_query', self.open_raw), self.open_reply)
            self.assertEqual(reader.call_count, 0)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(journal.read_bytes(), raw)

    def test_stale_paid_replay_must_not_publish_old_absolute_inventory_or_money(self):
        self.assert_success(self.send('paid'))
        self.peer_commit()
        before = self.snapshot()
        self.assert_failure(self.send('stale_replay'))
        self.assertEqual(self.snapshot(), before)
        mall, handler = self.open()
        before = self.snapshot(mall)
        self.assert_success(self.send('cold_current_replay', mall=mall, handler=handler))
        self.assertEqual(self.snapshot(mall), before)

    def test_stale_new_purchase_is_already_rejected_without_overwrite(self):
        self.peer_commit()
        before = self.snapshot()
        self.assert_failure(self.send('stale_new'))
        self.assertEqual(self.snapshot(), before)

    def test_missing_save_paid_replay_must_not_succeed(self):
        self.assert_success(self.send('paid'))
        self.store.path.unlink()
        before = self.snapshot()
        self.assert_failure(self.send('missing_replay'))
        self.assertEqual(self.snapshot(), before)

    def test_paid_replay_read_io_failure_must_return_native_failure(self):
        self.assert_success(self.send('paid'))
        before = self.snapshot()
        with self.fail_reads():
            self.assert_failure(self.send('read_failure'))
        self.assertEqual(self.snapshot(), before)

    def test_new_purchase_read_io_failure_must_return_native_failure(self):
        before = self.snapshot()
        with self.fail_reads():
            self.assert_failure(self.send('read_failure'))
        self.assertEqual(self.snapshot(), before)

    def test_new_purchase_write_failure_must_return_native_failure_and_retry_once(self):
        before = self.snapshot()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('NPC shop actual atomic replacement failure')) as writer:
            try:
                self.assert_failure(self.send('write_failure'))
            finally:
                OBSERVATIONS[self._testMethodName + '.writer_calls'] = writer.call_count
            self.assertEqual(writer.call_count, 1)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(any(event == 'npc_shop_purchase' and kw['error'] == 0 for event, kw in self.events))
        self.assert_success(self.send('same_raw_retry'))
        before = self.snapshot()
        self.assert_success(self.send('deduplicated_retry'))
        self.assertEqual(self.snapshot(), before)

    def test_external_pending_recovers_before_paid_replay(self):
        self.assert_success(self.send('paid'))
        fact = self.pending()
        old_state, old_bag = deepcopy(self.store.state), deepcopy(self.mall.items.bag.items)
        self.assert_failure(self.send('pending_replay'))
        self.assertEqual((self.store.state, self.mall.items.bag.items), (old_state, old_bag))
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), fact['committed_sha256'])
        mall, handler = self.open()
        before = self.snapshot(mall)
        self.assert_success(self.send('cold_after_recovery', mall=mall, handler=handler))
        self.assertEqual(self.snapshot(mall), before)

    def test_external_pending_new_purchase_is_already_rejected_after_recovery(self):
        fact = self.pending()
        old_state = deepcopy(self.store.state)
        self.assert_failure(self.send('pending_new'))
        self.assertEqual(self.store.state, old_state)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), fact['committed_sha256'])

    def test_pending_recovery_write_failure_must_block_paid_replay(self):
        self.assert_success(self.send('paid'))
        self.pending()
        before = self.snapshot()
        journal = self.root / saves._FAMILY_JOURNAL
        raw = journal.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('NPC shop pending recovery write failure')):
            self.assert_failure(self.send('pending_failure'))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(journal.read_bytes(), raw)

    def test_pending_recovery_write_failure_must_return_native_failure_for_new_purchase(self):
        self.pending()
        before = self.snapshot()
        journal = self.root / saves._FAMILY_JOURNAL
        raw = journal.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('NPC shop pending recovery write failure')):
            self.assert_failure(self.send('pending_failure'))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(journal.read_bytes(), raw)

    def test_registered_live_pending_paid_replay_must_recover_before_success(self):
        self.assert_success(self.send('paid'))
        fact = self.pending(external=False)
        self.assertNotEqual(self.store.persisted_sha256, hashlib.sha256(self.store.path.read_bytes()).hexdigest())
        self.assert_success(self.send('registered_pending_replay'))
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), fact['committed_sha256'])
        self.assertEqual(self.mall.items.bag.items, {(i.container, i.position): i for i in self.store.state.items})

    def test_owner_and_range_guards_remain_active(self):
        before = self.snapshot()
        foreign = self.raw[:16] + struct.pack('>Q', OWNER + 1) + self.raw[24:]
        with self.fail_reads():
            for raw in (foreign, self.raw + bytes(1)):
                with self.subTest(raw=raw.hex()), self.assertRaises(ValueError):
                    self.handler.handle_request(0x37de, raw)
        self.world.out = True
        self.assert_failure(self.send('out_of_range'))
        self.assertEqual(self.snapshot(), before)


if __name__ == '__main__':
    sys.addaudithook(temp_writes_only)
    if '--stage-pending' in sys.argv:
        print(json.dumps(stage_pending(Path(sys.argv[-1]), MallCatalog().policies)))
    else:
        phase = sys.argv[sys.argv.index('--phase') + 1] if '--phase' in sys.argv else 'before'
        started = time.perf_counter()
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(NpcShopsFreshnessTests))
        if '--write-evidence' in sys.argv:
            manifest = json.loads((BACKUP / 'manifest.json').read_bytes())
            data = json.loads(REPORT.read_bytes()) if REPORT.exists() else {}
            sources = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in manifest['readonly_sources']}
            dependencies = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in manifest['purchase_dependency_paths']}
            run = dict(tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors), passed=result.wasSuccessful(),
                passed_count=result.testsRun - len(result.failures) - len(result.errors),
                seconds=round(time.perf_counter() - started, 3), observations=OBSERVATIONS,
                failures_and_errors=[dict(test=t.id(), traceback=trace) for t, trace in [*result.failures, *result.errors]], source_hashes=sources,
                production_drift={p: dict(before=manifest['readonly_sources'][p], current=h) for p, h in sources.items() if manifest['readonly_sources'][p] != h},
                purchase_dependency_drift={p: dict(before=manifest['purchase_dependency_snapshots'][p], current=h) for p, h in dependencies.items() if manifest['purchase_dependency_snapshots'][p] != h},
                actual_write_targets=sorted(WRITE_TARGETS - {str(REPORT)}), inventory_final_targets_system_temp_only=True,
                production_consumer_methods_replaced=False, live_saves_used=False, shared_service_restarted=False)
            after = phase == 'after'
            data.update(task='npc_shops_freshness_20261126',
                status=('targeted_tests_passed' if result.wasSuccessful() else 'targeted_tests_failed') if after else 'reproduced_pending_production_write_window',
                production_write_authorized_now=after, production_modified_paths=['native_npc_shops.py'] if after else [],
                actual_modified_paths=(['native_npc_shops.py'] if after else []) +
                    ['static/test_mall_npc_shops_freshness_20261126.py', 'static/mall/npc_shops_freshness_20261126.json'],
                backup=BACKUP.relative_to(ROOT).as_posix(), test_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
            data.setdefault('runs', {})[phase] = run
            REPORT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + chr(10), encoding='utf-8')
        raise SystemExit(0 if result.wasSuccessful() else 1)
