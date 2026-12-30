"""456C实际归属心法：旧会话、已提交回执与读写失败；仅系统临时库存。"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cultivation_adapters import adapters
from native_cultivation import Cultivation
from native_item_effects import ItemEffects
from native_items import Inventory
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer, PurchaseStore
import native_xinfa
import xinfa_protocol
from xinfa_tengxin_protocol import tengxin_response

ACTOR = 0x10000034FA033
STAMP = 1795665600
NONCE = 'career-change-freshness-20261126'
REPORT = ROOT / 'static/mall/career_change_freshness_20261126.json'
BACKUP = ROOT / 'backups/mall_six_agents_20261125/career_change_freshness_20261126'
TEMP = Path(tempfile.gettempdir()).resolve()
OBSERVATIONS = {}
WRITE_TARGETS = set()


def write_guard(event, args):
    def check(value):
        if isinstance(value, (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(value)).resolve()
            if path != REPORT and not path.is_relative_to(TEMP):
                raise PermissionError('Freshness test write outside system temp: ' + str(path))
            WRITE_TARGETS.add(str(path))
    if event == 'open':
        path, mode, flags = args
        if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            check(path)
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        check(args[0])
    elif event in ('os.rename', 'os.replace'):
        check(args[0])
        check(args[1])


def request(mid, body, *, actor=ACTOR, sequence=26001):
    return struct.pack('>IIQQI', 28 + len(body), mid, sequence, actor, mid) + body


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


QUERY = request(0x45ab, bytes(4))
COMBINE = request(0x457e, struct.pack('>ii', 151102, 1))
TENGXIN = request(0x456c, struct.pack('>Hii', 7, 151102, 1))


class CareerChangeFreshness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='career_change_freshness_')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.events = []
        self.mall, self.engine = self.open()
        store = self.mall.store
        draft = deepcopy(store.state)
        for template, count in ((151103, 105), (151102, 2)):
            store._deliver(draft, Offer(f'fixture.freshness.{template}', template, count, 'points', 0, 1), 1)
        draft.cultivation['xinfa'] = {'page_names': ['旧会话页面']}
        native_xinfa._pages(self.engine.role, draft.cultivation['xinfa'])
        store._commit(draft)
        self.mall._restore()
        self.assertTrue(store.path.is_relative_to(TEMP))

    def open(self):
        effect = ItemEffects(ACTOR, powers={0: (100, 280), 1: (100, 500)})
        items = SimpleNamespace(actor=ACTOR, save_path=self.root / 'inventory.json',
            bag=Inventory([], (), effect), transfers=SimpleNamespace(stack_limits={}))
        mall = Mall(items, NONCE, lambda *a, **kw: None, catalog=self.catalog)
        mall.store.wall_clock = lambda: STAMP
        engine = Cultivation(mall, dict(actor_id=ACTOR, career=5, level=150), NONCE,
            lambda *a, **kw: self.events.append((a, kw)), adapters=adapters(), clock=lambda: STAMP)
        return mall, engine

    def external_update(self):
        current = PurchaseStore(self.mall.store.path, ACTOR, self.catalog.policies, wall_clock=lambda: STAMP)
        draft = deepcopy(current.state)
        draft.wallets['bound_points'] += 13
        draft.cultivation['xinfa']['page_names'][0] = '另一会话新页面'
        current._deliver(draft, Offer('fixture.other-session', 1001305, 1, 'points', 0, 1), 1)
        current._commit(draft)
        return current

    def saved_combine(self):
        replies = self.engine.handle_request(0x457e, COMBINE)
        self.assertIn(xinfa_protocol.combine_scroll_response(151102, 1), replies)
        self.assertEqual(len(self.mall.store.state.cultivation_history), 1)

    def unchanged_call(self, label, packet, *, mall=None, engine=None):
        mall, engine = mall or self.mall, engine or self.engine
        before = deepcopy(mall.store.state)
        saved = mall.store.path.read_bytes() if mall.store.path.exists() else None
        bag = dict(mall.items.bag.items)
        with patch.object(mall.store, '_commit', side_effect=AssertionError('Unexpected commit on read/replay')):
            replies = engine.handle_request(int.from_bytes(packet[4:8], 'big'), packet)
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes() if mall.store.path.exists() else None, saved)
        self.assertEqual(mall.items.bag.items, bag)
        for reply in replies:
            self.assertEqual(int.from_bytes(reply[:4], 'big'), len(reply))
        OBSERVATIONS[label] = dict(opcodes=[hex(opcode(p)) for p in replies],
            codes=[struct.unpack_from('>i', p, 12)[0] for p in replies if opcode(p) in (0x45ac, 0x457f, 0x456d)],
            old_page_name_in_reply=any('旧会话页面'.encode() in p for p in replies),
            current_page_name_in_reply=any('另一会话新页面'.encode() in p for p in replies),
            state_live_bag_and_save_unchanged=True,
            rejection_errors=[kw['error'] for a, kw in self.events if a == ('cultivation_rejected',)])
        return replies

    def failure(self, replies, request_mid):
        if request_mid == 0x457e:
            self.assertEqual([opcode(p) for p in replies], [0x457f])
            self.assertEqual(replies, [xinfa_protocol.combine_scroll_response(151102, 0, -120008)])
        elif request_mid == 0x456c:
            self.assertEqual([opcode(p) for p in replies], [0x456d])
            self.assertEqual(replies, [tengxin_response(7, 151102, error=-120008)])
        else:
            self.assertEqual([opcode(p) for p in replies], [0x45ac])
            self.assertEqual(struct.unpack_from('>i', replies[0], 12)[0], -120008)
            self.assertNotIn('旧会话页面'.encode(), replies[0])
            self.assertNotIn('另一会话新页面'.encode(), replies[0])

    def fail_reads(self):
        return patch('native_purchase_store._read_purchase_bytes',
                     side_effect=OSError('isolated authoritative inventory read failure'))

    def test_current_read_query_never_commits(self):
        replies = self.unchanged_call('current_query', QUERY)
        self.assertEqual(replies, native_xinfa.initial(ACTOR, self.mall.store.state.cultivation['xinfa']))

    def test_pending_tengxin_current_request_preserves_rule_guard(self):
        replies = self.unchanged_call('current_tengxin_pending', TENGXIN)
        self.assertEqual([opcode(p) for p in replies], [0x1343, 0x456d])
        self.assertIn('衍心规则尚待核实，本次未消耗卷轴。'.encode(), replies[0])
        self.assertEqual(replies[1], tengxin_response(7, 151102, error=-120008))

    def test_paid_combine_exact_replay_and_cold_reload_are_current(self):
        self.saved_combine()
        first = self.unchanged_call('current_paid_replay', COMBINE)
        mall, engine = self.open()
        cold = self.unchanged_call('cold_paid_replay', COMBINE, mall=mall, engine=engine)
        self.assertEqual([p for p in cold if opcode(p) != 0x3e82], [p for p in first if opcode(p) != 0x3e82])
        self.assertEqual(mall.items.bag.items, self.mall.items.bag.items)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == 151103), 5)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == 151102), 3)
        self.assertEqual(len(mall.store.state.cultivation_history), 1)

    def test_stale_read_query_rejects_old_snapshot(self):
        self.external_update()
        self.failure(self.unchanged_call('stale_query', QUERY), 0x45ab)

    def test_stale_paid_replay_rejects_then_cold_replay_uses_new_snapshot(self):
        self.saved_combine()
        current = self.external_update()
        self.failure(self.unchanged_call('stale_paid_replay', COMBINE), 0x457e)
        mall, engine = self.open()
        replies = self.unchanged_call('cold_after_external_update', COMBINE, mall=mall, engine=engine)
        self.assertIn(xinfa_protocol.combine_scroll_response(151102, 1), replies)
        self.assertTrue(any('另一会话新页面'.encode() in p for p in replies))
        self.assertEqual(mall.store.state.cultivation, current.state.cultivation)
        self.assertEqual(mall.store.state.wallets, current.state.wallets)
        self.assertEqual(sorted(mall.store.state.items, key=lambda i: i.guid), sorted(current.state.items, key=lambda i: i.guid))

    def test_stale_tengxin_rejects_before_pending_rule_quote(self):
        self.external_update()
        self.failure(self.unchanged_call('stale_tengxin', TENGXIN), 0x456c)

    def test_read_failure_query_returns_failure_packet(self):
        with self.fail_reads():
            self.failure(self.unchanged_call('read_failure_query', QUERY), 0x45ab)

    def test_read_failure_paid_replay_returns_failure_packet(self):
        self.saved_combine()
        with self.fail_reads():
            self.failure(self.unchanged_call('read_failure_paid_replay', COMBINE), 0x457e)

    def test_read_failure_tengxin_returns_failure_packet(self):
        with self.fail_reads():
            self.failure(self.unchanged_call('read_failure_tengxin', TENGXIN), 0x456c)

    def test_missing_save_query_and_paid_replay_never_send_old_success(self):
        self.saved_combine()
        parked = self.root / 'parked-save.json'
        self.mall.store.path.rename(parked)
        try:
            for label, packet, mid in (('missing_query', QUERY, 0x45ab), ('missing_paid_replay', COMBINE, 0x457e)):
                with self.subTest(mid=hex(mid)):
                    self.failure(self.unchanged_call(label, packet), mid)
        finally:
            parked.rename(self.mall.store.path)

    def test_new_combine_write_failure_is_atomic_then_same_raw_commits_once(self):
        saved = self.mall.store.path.read_bytes()
        before = deepcopy(self.mall.store.state)
        bag = dict(self.mall.items.bag.items)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated combine disk failure')) as failure:
            replies = self.engine.handle_request(0x457e, COMBINE)
        failure.assert_called_once()
        self.failure(replies, 0x457e)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(self.mall.items.bag.items, bag)
        self.saved_combine()
        self.unchanged_call('write_failure_recovered_exact_replay', COMBINE)
        OBSERVATIONS['new_combine_write_failure'] = dict(actual_writer_calls=1,
            error=-120008, no_success_no_history_no_charge=True, same_raw_retry_then_dedup=True)

    def test_first_query_page_initialization_write_failure_has_feedback(self):
        draft = deepcopy(self.mall.store.state)
        draft.cultivation['xinfa']['page_names'] = ['旧会话页面']
        self.mall.store._commit(draft)
        self.mall._restore()
        before, saved = deepcopy(self.mall.store.state), self.mall.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated query page write failure')) as writer:
            replies = self.engine.handle_request(0x45ab, QUERY)
        writer.assert_called_once()
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        OBSERVATIONS['query_initialization_write_failure'] = dict(opcodes=[hex(opcode(p)) for p in replies],
            actual_writer_calls=1, memory_and_save_unchanged=True)
        self.failure(replies, 0x45ab)
        current = self.engine.handle_request(0x45ab, QUERY)
        self.assertEqual(struct.unpack_from('>i', current[0], 12)[0], 0)
        self.unchanged_call('initialized_query_retry', QUERY)

    def test_foreign_actor_is_rejected_before_reading_owned_save(self):
        with self.fail_reads():
            for packet in (QUERY, COMBINE, TENGXIN):
                packet = packet[:16] + struct.pack('>Q', ACTOR + 1) + packet[24:]
                self.assertEqual(self.unchanged_call('foreign_' + hex(int.from_bytes(packet[4:8], 'big')), packet), [])

    def test_real_career_session_routes_stale_query_and_tengxin_to_owned_failures(self):
        from native_role_store import save_roles
        from static import test_career_session_integration as fixture
        case = fixture.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root / 'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        store = session.active[2].store
        current = PurchaseStore(store.path, role['actor_id'], self.catalog.policies)
        draft = deepcopy(current.state)
        draft.wallets['bound_points'] += 13
        current._commit(draft)
        saved = store.path.read_bytes(), (case.root / 'offline_roles.json').read_bytes()
        before, profile, bag = deepcopy(store.state), deepcopy(session.profile), dict(session.active[2].items.bag.items)
        for mid, body in ((0x45ab, bytes(4)), (0x456c, struct.pack('>Hii', 7, 151102, 1))):
            replies = session.handle_request(mid, request(mid, body, actor=role['actor_id']))
            OBSERVATIONS['full_session_' + hex(mid)] = dict(opcodes=[hex(opcode(p)) for p in replies])
            self.failure(replies, mid)
        self.assertEqual(store.state, before)
        self.assertEqual((store.path.read_bytes(), (case.root / 'offline_roles.json').read_bytes()), saved)
        self.assertEqual(session.profile, profile)
        self.assertEqual(session.active[2].items.bag.items, bag)
        OBSERVATIONS['full_session_runtime_and_files_unchanged'] = True


if __name__ == '__main__':
    phase = sys.argv[sys.argv.index('--phase') + 1] if '--phase' in sys.argv else 'after'
    sys.addaudithook(write_guard)
    started = time.perf_counter()
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(CareerChangeFreshness))
    if '--write-evidence' in sys.argv:
        data = json.loads(REPORT.read_bytes()) if REPORT.exists() else {}
        manifest = json.loads((BACKUP / 'manifest.json').read_bytes())
        sources = [r['path'] for r in manifest['owned'][:2]] + [r['path'] for r in manifest['readonly_sources']]
        snapshots = {n: hashlib.sha256((ROOT / n).read_bytes()).hexdigest() for n in sources}
        dependencies = {n: hashlib.sha256((ROOT / n).read_bytes()).hexdigest() for n in manifest['purchase_dependency_paths']}
        run = dict(tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
            passed=result.wasSuccessful(), seconds=round(time.perf_counter() - started, 3),
            observations=OBSERVATIONS, source_hashes=snapshots,
            failures_and_errors=[dict(test=t.id(), traceback=trace) for t, trace in [*result.failures, *result.errors]],
            inventory_final_targets_system_temp_only=True,
            actual_write_targets=sorted(WRITE_TARGETS - {str(REPORT)}),
            production_methods_replaced=False, live_saves_used=False, shared_service_restarted=False,
            purchase_dependency_drift={n:dict(before=manifest['purchase_dependency_snapshots'][n], after=h)
                for n, h in dependencies.items() if manifest['purchase_dependency_snapshots'][n] != h})
        data.update(task='career_change_freshness_20261126', actual_opcode_owner=dict(
            native_career_change_module_exists=False, request='0x456C Xinfa Tengxin', transfer_request='0x78B5',
            runtime='career_session -> native_cultivation.Cultivation.handle_request -> cultivation_adapters -> native_xinfa'),
            backup=str(BACKUP.relative_to(ROOT)), actual_modified_paths=['native_cultivation.py', 'cultivation_adapters.py',
                'static/test_mall_career_change_freshness_20261126.py', 'static/mall/career_change_freshness_20261126.json'],
            evidence_limits=['衍心原概率和永久转职规则仍pending，本任务不实现生成或迁移。',
                '库存和另一会话更新均为系统临时目录fixture；未操作正式角色。'],
            test_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
        data.setdefault('runs', {})[phase] = run
        REPORT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + chr(10), encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
