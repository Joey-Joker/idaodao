"""衍心残页合成、拒用与库存边界；只写系统临时角色档。"""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from cultivation_adapters import adapters
from native_cultivation import Cultivation
from native_item_effects import ItemEffects
from native_items import Inventory, NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog

ACTOR = 281475032260659
PAIRS = ((151102, 151103), (151202, 151203))
OBSERVATIONS = {}


def packet(mid, body, flow=1, actor=ACTOR):
    return struct.pack('>IIQQI', 28 + len(body), mid, flow, actor, mid) + body


class YanxinBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='phase10_yanxin_20261127_')
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'temporary_role.mall.json'
        self.events = []
        self.open()

    def open(self, nonce='phase10-yanxin'):
        effects = ItemEffects(ACTOR, powers={0: (100, 280), 1: (100, 500)})
        items = SimpleNamespace(actor=ACTOR, save_path=self.path, bag=Inventory([], (), effects),
                                transfers=SimpleNamespace(stack_limits={}))
        self.mall = Mall(items, nonce, lambda *a, **kw: None, catalog=self.catalog)
        self.engine = Cultivation(self.mall, dict(actor_id=ACTOR, career=5, level=150), nonce,
            lambda *a, **kw: self.events.append((a, kw)), adapters=adapters())
        self.assertTrue(self.mall.store.path.is_relative_to(Path(self.temp.name)))

    def seed(self, rows):
        draft = deepcopy(self.mall.store.state)
        draft.items = list(rows)
        draft.next_guid = max([draft.next_guid, *(item.guid + 1 for item in rows)])
        self.mall.store._commit(draft)
        self.mall._restore()

    def stock(self, tid):
        return sum(item.count for item in self.mall.store.state.items if item.template_id == tid)

    def send(self, raw):
        return self.engine.handle_request(int.from_bytes(raw[4:8], 'big'), raw)

    def combine(self, tid, count=1, flow=1):
        return packet(0x457e, struct.pack('>ii', tid, count), flow)

    def result(self, replies, tid, count, error=0):
        reply, = [p for p in replies if int.from_bytes(p[4:8], 'big') == 0x457f]
        self.assertEqual(struct.unpack_from('>iii', reply, 12), (error, tid, count))

    def unchanged(self, raw, *, no_commit=False):
        store = self.mall.store
        before = deepcopy(store.state)
        saved = store.path.read_bytes()
        bag = deepcopy(self.mall.items.bag.items)
        if no_commit:
            with patch.object(store, '_commit', side_effect=AssertionError('unexpected commit')):
                replies = self.send(raw)
        else:
            replies = self.send(raw)
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(self.mall.items.bag.items, bag)
        return replies

    def test_one_two_three_four_are_real_combine_counts_and_same_nonce_cold_replays(self):
        self.seed([NormalItem(fragment, 700 + i, 1000, i, flags=1)
                   for i, (_, fragment) in enumerate(PAIRS)])
        original = deepcopy(self.mall.store.state)
        requests = []
        for tid, fragment in PAIRS:
            total = 0
            for count in (1, 2, 3, 4):
                with self.subTest(scroll=tid, count=count):
                    raw = self.combine(tid, count, tid + count)
                    self.result(self.send(raw), tid, count)
                    total += count
                    self.assertEqual((self.stock(tid), self.stock(fragment)), (total, 1000 - 100 * total))
                    self.result(self.unchanged(raw, no_commit=True), tid, count)
                    requests.append((tid, count, raw))
        self.assertEqual(self.mall.store.state.wallets, original.wallets)
        self.assertEqual(self.mall.store.state.cultivation, original.cultivation)
        self.open()
        for tid, count, raw in reversed(requests):
            self.result(self.unchanged(raw, no_commit=True), tid, count)
        self.assertEqual([self.stock(t) for t in (151102, 151202, 151103, 151203)], [10, 10, 0, 0])
        OBSERVATIONS['combine_1_2_3_4'] = dict(real_commits=8, same_session_replays=8,
            same_nonce_cold_replays=8, scrolls=[10, 10], fragments_spent=[1000, 1000],
            random_consumer_executed=False, original_ui_selection_semantics_proven=False)

    def test_split_bound_and_unbound_fragments_consumed_once_in_bound_first_order(self):
        for index, (tid, fragment) in enumerate(PAIRS):
            with self.subTest(scroll=tid):
                self.seed([NormalItem(fragment, 700, 80, 0), NormalItem(fragment, 701, 70, 1, flags=1)])
                raw = self.combine(tid, flow=20 + index)
                self.result(self.send(raw), tid, 1)
                remainder, = [i for i in self.mall.store.state.items if i.template_id == fragment]
                result, = [i for i in self.mall.store.state.items if i.template_id == tid]
                self.assertEqual((remainder.guid, remainder.count, remainder.flags), (700, 50, 0))
                self.assertEqual((result.count, result.flags), (1, 1))
                self.result(self.unchanged(raw, no_commit=True), tid, 1)
        OBSERVATIONS['split_fragments'] = dict(cases=2, bound_spent=70, unbound_spent=30, result_bound=True)

    def test_full_bag_rejects_when_partial_source_cannot_free_slot_then_retries(self):
        for index, (tid, fragment) in enumerate(PAIRS):
            with self.subTest(scroll=tid):
                rows = [NormalItem(fragment, 700, 101, 0, flags=1)]
                rows += [NormalItem(6304, 700 + pos, 1, pos) for pos in range(1, 32)]
                self.seed(rows)
                raw = self.combine(tid, flow=30 + index)
                self.result(self.unchanged(raw, no_commit=True), tid, 0, -120008)
                self.seed([replace(rows[0], count=100), *rows[1:]])
                self.result(self.send(raw), tid, 1)
                self.assertEqual((self.stock(fragment), self.stock(tid), len(self.mall.store.state.items)), (0, 1, 32))
        OBSERVATIONS['full_bag'] = dict(rejects=2, failed_request_retry_after_capacity_available=2,
            failures_do_not_consume=True, exact_source_depletion_reuses_slot=True)

    def test_full_bag_existing_bound_stack_accepts_output_without_a_free_slot(self):
        for index, (tid, fragment) in enumerate(PAIRS):
            with self.subTest(scroll=tid):
                rows = [NormalItem(fragment, 700, 101, 0, flags=1), NormalItem(tid, 701, 1, 1, flags=1)]
                rows += [NormalItem(6304, 700 + pos, 1, pos) for pos in range(2, 32)]
                self.seed(rows)
                self.result(self.send(self.combine(tid, flow=40 + index)), tid, 1)
                self.assertEqual((self.stock(fragment), self.stock(tid), len(self.mall.store.state.items)), (1, 2, 32))
        OBSERVATIONS['full_bag_stack_merge'] = dict(cases=2, existing_bound_stack_reused=True)

    def test_pending_consumer_counts_and_malformed_requests_never_commit(self):
        self.seed([NormalItem(tid, 700 + i, 10, i, flags=1) for i, (tid, _) in enumerate(PAIRS)])
        calls = 0
        for tid, _ in PAIRS:
            for count in (-2147483648, -1, 0, 1, 2, 3, 4, 5, 6, 2147483647):
                body = struct.pack('>Hii', 0, tid, count)
                replies = self.unchanged(packet(0x456c, body, 50 + calls), no_commit=True)
                response, = [p for p in replies if int.from_bytes(p[4:8], 'big') == 0x456d]
                self.assertEqual(struct.unpack_from('>iHi', response, 12), (-120008, 0, 0))
                self.assertIn('衍心规则尚待核实，本次未消耗卷轴。'.encode(), replies[0])
                calls += 1
            for bad in (body[:-1], body + b'\0', body + struct.pack('>i', 4)):
                self.assertEqual(self.unchanged(packet(0x456c, bad), no_commit=True), [])
            self.assertEqual(self.unchanged(packet(0x456c, body, actor=ACTOR + 1), no_commit=True), [])
        OBSERVATIONS['pending_consumer'] = dict(valid_shape_rejections=calls, malformed_rejections=8,
            commits=0, generated_hearts=0, tested_count_values=[-2147483648, -1, 0, 1, 2, 3, 4, 5, 6, 2147483647])

    def test_write_failure_retries_without_duplicate_output(self):
        self.seed([NormalItem(fragment, 700 + i, 100, i, flags=1) for i, (_, fragment) in enumerate(PAIRS)])
        for index, (tid, fragment) in enumerate(PAIRS):
            raw = self.combine(tid, flow=80 + index)
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('phase10 yanxin isolated write failure')) as write:
                self.result(self.unchanged(raw), tid, 0, -120008)
            write.assert_called_once()
            self.result(self.send(raw), tid, 1)
            self.result(self.unchanged(raw, no_commit=True), tid, 1)
            self.assertEqual((self.stock(fragment), self.stock(tid)), (0, 1))
        OBSERVATIONS['write_failure'] = dict(failed_writes=2, retries_succeeded=2, replayed_without_commit=2)

    def test_rotated_nonce_is_a_new_transaction_not_a_durable_replay(self):
        self.seed([NormalItem(fragment, 700 + i, 200, i, flags=1) for i, (_, fragment) in enumerate(PAIRS)])
        requests = [(tid, self.combine(tid, flow=90 + i)) for i, (tid, _) in enumerate(PAIRS)]
        for tid, raw in requests:
            self.result(self.send(raw), tid, 1)
        self.open('phase10-yanxin-next-login')
        for tid, raw in requests:
            self.result(self.send(raw), tid, 1)
        self.assertEqual([self.stock(t) for t in (151102, 151202, 151103, 151203)], [2, 2, 0, 0])
        OBSERVATIONS['rotated_nonce'] = dict(exact_wire_reused=True, new_nonce_reexecutes=True,
            durable_across_login_replay_claimed=False, interpretation='现有交易身份含会话nonce；不扩大为跨登录幂等')

    def test_original_candidate_rows_do_not_define_one_two_three_four_item_selection_or_odds(self):
        import xinfa_catalog as catalog
        from cultivation_adapters import xinfa_decode

        previous_path = ROOT / 'static/mall/yanxin_determinism_evidence_20261127.json'
        previous = json.loads(previous_path.read_bytes())
        sources = []
        for name in ('XinFa2HuajuanTable', 'XinFa2ChengwuPoolTable', 'XinFa2ChengwuEfficiencyTable',
                     'XinFa2NingxinAttrPoolTable', 'XinFa2MilestoneTable'):
            identity = catalog.tables()[name]['source']
            path = ROOT / 'static/xinfa' / identity['file']
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(digest, identity['sha256'])
            sources.append(dict(path=path.relative_to(ROOT).as_posix(), sha256=digest))
        observed = []
        for tid, fragment in PAIRS:
            scroll, = [r for r in catalog.rows('XinFa2HuajuanTable') if catalog.integer(r, 'm_nHuajuanItemID') == tid]
            efficiencies = [r for r in catalog.rows('XinFa2ChengwuEfficiencyTable')
                            if r['m_nChengwuQualityGroup'] == scroll['m_nChengwuQualityGroup']]
            attributes = [r for r in catalog.rows('XinFa2NingxinAttrPoolTable')
                          if r['m_nNingxinQualityGroup'] == scroll['m_nNingxinQualityGroup']]
            self.assertEqual(scroll, previous['candidates'][str(tid)]['scroll'])
            self.assertEqual(efficiencies, previous['candidates'][str(tid)]['efficiencies'])
            self.assertEqual((catalog.integer(scroll, 'm_nHuajuanCostNum'),
                              catalog.integer(scroll, 'm_nFragmentExchangeNum')), (1, 100))
            self.assertEqual(len(attributes), 45 if tid == 151102 else 76)
            fields = {key for row in [*efficiencies, *attributes] for key in row}
            self.assertFalse(any(word in key.lower() for key in fields for word in ('weight', 'probability', 'chance')))
            for count in (1, 2, 3, 4):
                raw = packet(0x456c, struct.pack('>Hii', 2, tid, count))
                self.assertEqual(xinfa_decode(raw, ACTOR), dict(mid=0x456c, position=2, item_id=tid, count=count))
            observed.append(dict(scroll=tid, fragment=fragment, scroll_cost_field=1, fragments_per_scroll=100,
                efficiency_levels=[int(r['m_nEfficiencyLevel']) for r in efficiencies],
                skill_efficiency_pct=[int(r['m_nSkillEfficiencyPct']) for r in efficiencies],
                full_epiphany_levels=[int(r['m_nEfficiencyLevel']) for r in efficiencies if r.get('m_bHasFullEpiphany') == 'TRUE'],
                ningxin_rows=len(attributes), ningxin_select_group_counts=sorted({int(r['m_nSelectGroupCount']) for r in attributes})))
        OBSERVATIONS['selection_and_random_contract'] = dict(cases=observed, source_xml_verified=sources,
            prior_evidence=dict(path=previous_path.relative_to(ROOT).as_posix(), sha256=hashlib.sha256(previous_path.read_bytes()).hexdigest()),
            current_request_fields=['position:u16', 'item_id:i32', 'count:i32'],
            count_1_2_3_4_decodes=True, original_ui_selection_semantics_recovered=False,
            efficiency_levels_are_not_proof_of_consuming_1_2_3_4_scrolls=True,
            random_weights_recovered=False, original_settlement_recovered=False,
            local_uniform_planner_executed=False, native_binary_reinspected=False)


if __name__ == '__main__':
    inputs = ['native_xinfa.py', 'xinfa_tengxin.py', 'xinfa_tengxin_protocol.py', 'xinfa_protocol.py',
              'native_cultivation.py', 'cultivation_adapters.py', 'native_purchase_store.py',
              'native_inventory_store.py', 'native_mall.py', 'native_mall_catalog.py',
              'original_bag_layout.py', 'static/xinfa/catalog.json']
    def snapshot():
        return {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in inputs}
    before = snapshot()
    started = time.perf_counter()
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(YanxinBoundaryTests))
    after = snapshot()
    report = dict(schema='phase10-yanxin-boundary-tests-v1', tested_at=datetime.now().astimezone().isoformat(),
        tests_run=result.testsRun, passed=result.wasSuccessful(), seconds=round(time.perf_counter()-started, 3),
        failures=[dict(test=t.id(), traceback=trace) for t, trace in result.failures + result.errors],
        observations=OBSERVATIONS, source_hashes_before=before, source_hashes_after=after,
        source_drift=[p for p in inputs if before[p] != after[p]],
        test_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        transaction_writes='system_temporary_directory_only', historical_282_applied_to_current_sources=False,
        formal_save_historical_identity_claimed=False)
    output = Path(__file__).with_name('phase10_yanxin_20261127_results.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('tests_run', 'passed', 'seconds', 'source_drift')}, ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful() else 1)
