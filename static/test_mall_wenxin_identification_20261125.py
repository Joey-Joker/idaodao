"""核验普通文心鉴定的原表契约和离线实现；角色档只写系统临时目录。"""
from copy import deepcopy
from collections import Counter
from datetime import datetime
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))

import fusion_protocol as wire
from native_items import NormalItem
from static.learning import test_wenxin_items as fixture
from static.mall.emulate_empty_actor import CPU, OUTPUT
from wenxin_item import catalog, encode_item, fixed_identification_rules, item_rows

LEARNING = CORE / 'static/learning'
PENDING = CORE / 'static/mall/current_item_use_pending_store245_house_blueprint_checkout_20261121.json'
EVIDENCE = CORE / 'static/mall/wenxin_identification_evidence_20261125.json'
OBSERVATIONS = {}


class WenxinIdentificationEvidenceTests(unittest.TestCase):
    wenxin_fixture = fixture.WenxinItemTests.wenxin_fixture
    identify_request = fixture.WenxinItemTests.identify_request
    identify_result = fixture.WenxinItemTests.identify_result
    decompose_request = fixture.WenxinItemTests.decompose_request
    result_code = fixture.WenxinItemTests.result_code

    @classmethod
    def setUpClass(cls):
        cls.rows = item_rows()
        pending = json.loads(PENDING.read_bytes())
        cls.pending = {row['id']: row for row in pending['items']
                       if row['status'] == 'wenxin_unappraised_identification_pending'}

    def test_45_pending_inputs_have_exact_original_mapping_and_fees(self):
        rows = {int(row['cost_item_id']): row for row in self.rows}
        self.assertEqual(len(rows), 45)
        self.assertEqual(set(rows), set(self.pending))
        self.assertEqual({(int(row['xilian_pos']), row['quality']) for row in rows.values()},
                         {(realm, f'ITEM_QUALITY_{quality}')
                          for realm in range(1, 10) for quality in range(2, 7)})
        fees = dict(zip((f'ITEM_QUALITY_{q}' for q in range(2, 7)),
                        (30_000, 60_000, 150_000, 600_000, 3_000_000)))
        equipment = catalog()[0]
        fixed, _ = fixed_identification_rules()
        self.assertEqual(len(fixed), 27)
        self.assertFalse(set(rows) & set(fixed))
        for source, row in rows.items():
            with self.subTest(source=source):
                realm = int(row['xilian_pos'])
                self.assertEqual(int(row['cost_money_type']), 0)
                self.assertEqual(int(row['cost_money_num']), fees[row['quality']])
                self.assertEqual(equipment[int(row['item_id'])], (realm, row['quality'], False))
                self.assertEqual(equipment[int(row['item_id_has_teji'])], (realm, row['quality'], True))
        OBSERVATIONS['mapping'] = dict(pending_sources=45, exact_table_inputs=45,
                                       fixed_sources=27, overlap=0, silver_fees=fees)

    def test_four_tables_match_exact_retained_source_slices(self):
        names = {'WenxinXilianItemTable', 'WenxinXilianTable',
                 'WenxinXilianTejiTable', 'WenxinXinjingTable'}
        sources = json.loads((LEARNING / 'wenxin_sources.json').read_bytes())
        checks = []
        for source in sources:
            if source['name'] not in names:
                continue
            name = source['name']
            with self.subTest(table=name):
                xml = (LEARNING / f'{name}.xml').read_bytes()
                self.assertEqual(hashlib.sha256(xml).hexdigest(), source['sha256'])
                with (CORE.parents[1] / source['source']).open('rb') as stream:
                    stream.seek(source['offset'])
                    original = stream.read(source['length'])
                self.assertEqual(original, xml)
                tree = ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]', rb'\1', xml))
                rows = [dict(node.attrib) for node in tree.iter()
                        if node.tag == 'm_Items' and
                        len(set(node.attrib) - {'IsStaticArray', 'ArrayCount', 'XlsProp'}) > 1]
                self.assertEqual(rows, json.loads((LEARNING / f'{name}_rows.json').read_bytes()))
                self.assertEqual(len(rows), source['rows'])
                checks.append(dict(source, exact_source_slice_matched=True))
        self.assertEqual({row['name'] for row in checks}, names)
        OBSERVATIONS['original_table_slices'] = checks

    def test_native_request_reply_limits_and_all_45_attribute_domains(self):
        rows = [(realm - 1, realm, 30) for realm in range(1, 10)]
        request = self.identify_request(rows)
        decoded = wire.decode_request(0x1b3d, request, fixture.ACTOR)
        self.assertEqual(decoded, dict(action='identify',
                                      rows=[dict(slot=s, realm=r, count=n) for s, r, n in rows]))
        cpu = CPU(request[24:])
        cpu.reg['r8'] = 3
        self.assertEqual(cpu.run(0x3cbddd0), (0, len(request) - 24))
        expected = (9, *(value for row in rows for value in row))
        self.assertEqual(tuple(cpu.read(OUTPUT + 4 * n, 4) for n in range(1, len(expected) + 1)),
                         expected)
        for count in (0, 10):
            invalid = self.identify_request([(0, 1, 1)] * count)
            with self.assertRaisesRegex(ValueError, 'row count'):
                wire.decode_request(0x1b3d, invalid, fixture.ACTOR)
            cpu = CPU(invalid[24:])
            cpu.reg['r8'] = 3
            self.assertEqual(cpu.run(0x3cbddd0)[0] == 0, count == 0)
        guids = tuple(0x1000000000000 + n for n in range(270))
        reply = wire.identify_result(guids=guids)
        cpu = CPU(reply[8:])
        cpu.reg['r8'] = 3
        self.assertEqual(cpu.run(0x3cbddd0), (0, len(reply) - 8))
        self.assertEqual(tuple(cpu.read(OUTPUT + 12 + n * 8, 8) for n in range(270)), guids)
        too_many = wire.identify_result(guids=(*guids, 0x100000000ffff))
        cpu = CPU(too_many[8:])
        cpu.reg['r8'] = 3
        self.assertNotEqual(cpu.run(0x3cbddd0)[0], 0)
        _, slots, rates, _ = catalog()
        for row in self.rows:
            realm = int(row['xilian_pos'])
            # 这只是合法属性域样本，不是鉴定抽样或概率策略。
            extension = dict(xinjing_id=realm, attr_ids=[min(pool) for pool in slots[realm]],
                             teji_id=0, attr_rate=rates[row['quality']][0])
            raw = encode_item(int(row['item_id']), extension)
            cpu = CPU(raw)
            self.assertEqual(cpu.run(0x39007a0), (0, 28))
            self.assertEqual(tuple(cpu.read(OUTPUT + 4 * n, 4) for n in range(7)),
                             (realm, *extension['attr_ids'], 0, extension['attr_rate']))
        OBSERVATIONS['native_codecs'] = dict(request='0x1B3D', reply='0x1B3E',
                                            request_rows=9, quantity_per_row=30, reply_guids=270,
                                            native_accepts_zero_rows=True, native_rejects_request_rows=10,
                                            offline_rejects_request_rows=[0, 10], rejected_reply_guids=271,
                                            attribute_domain_samples=45,
                                            validation='bounded interpreter of retained client_text_nr2 instructions plus current PE fallback; no live byte-equivalence claim')

    def test_all_45_production_requests_persist_items_and_replay_without_redraw(self):
        cases = []
        with tempfile.TemporaryDirectory(prefix='mall-wenxin-identification-') as folder:
            for realm in range(1, 10):
                rows = [row for row in self.rows if int(row['xilian_pos']) == realm]
                items = [NormalItem(int(row['cost_item_id']), 120 + n, 2, n, flags=n % 2)
                         for n, row in enumerate(rows)]
                path = Path(folder) / f'ordinary-realm-{realm}.json'
                mall, system = self.wenxin_fixture(path, items,
                    wallets=dict(points=30, bound_points=50, score=0,
                                 silver=1_000_000_000, bound_silver=1_000_000_000))
                for n, row in enumerate(rows):
                    request = self.identify_request([(n, realm, 1)], sequence=n + 1)
                    before = deepcopy(mall.store.state)
                    packets = system.handle_request(0x1b3d, request)
                    error, guids = self.identify_result(packets)
                    self.assertEqual((error, len(guids)), (0, 1))
                    state = mall.store.state
                    item, = [item for item in state.items if item.guid in guids]
                    self.assertEqual((item.template_id, item.flags, item.wenxin['xinjing_id']),
                                     (int(row['item_id']), n % 2, realm))
                    encode_item(item.template_id, item.wenxin)
                    self.assertEqual(next(i.count for i in state.items if i.guid == items[n].guid), 1)
                    self.assertEqual(state.wallets, dict(before.wallets,
                        silver=before.wallets['silver'] - int(row['cost_money_num'])))
                    self.assertNotIn('fixed_identify_seen', state.cultivation['fusion'])
                    self.assertEqual(len(state.cultivation_history), n + 1)
                    result = next(p for p in packets if p[4:8] == bytes.fromhex('00001b3e'))
                    self.assertLess(next(i for i, p in enumerate(packets)
                                         if p[4:8] == bytes.fromhex('00003e82')), packets.index(result))
                    saved = mall.store.path.read_bytes()
                    with patch('native_fusion.SystemRandom', side_effect=AssertionError('Replay redrew attributes')):
                        self.assertEqual(self.identify_result(system.handle_request(0x1b3d, request)), (0, guids))
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                        mall, system = self.wenxin_fixture(path, [])
                        loaded = mall.store.state
                        self.assertEqual(loaded.items, sorted(state.items, key=lambda item: item.position))
                        self.assertEqual(loaded.wallets, state.wallets)
                        self.assertEqual(loaded.cultivation, state.cultivation)
                        self.assertEqual(loaded.cultivation_history, state.cultivation_history)
                        self.assertEqual(self.identify_result(system.handle_request(0x1b3d, request)), (0, guids))
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                    cases.append(dict(source=int(row['cost_item_id']), realm=realm,
                                      output=item.template_id, error=0, replay_without_redraw=True))
        self.assertEqual(len(cases), 45)
        OBSERVATIONS['ordinary_identification'] = cases

    def test_mixed_fixed_and_invalid_batch_has_no_partial_cost_or_draw(self):
        with tempfile.TemporaryDirectory(prefix='mall-wenxin-mixed-') as folder:
            path = Path(folder) / 'mixed.json'
            items = [NormalItem(33350116, 120, 2, 0, flags=1),
                     NormalItem(33350031, 121, 2, 1)]
            mall, system = self.wenxin_fixture(path, items,
                wallets=dict(points=0, bound_points=0, score=0, silver=100_000_000, bound_silver=0))
            before = deepcopy(mall.store.state)
            with patch('native_fusion.SystemRandom', side_effect=AssertionError('Partially drew mixed batch')):
                for rows in ([(0, 1, 1), (1, 1, 1)], [(1, 1, 1), (0, 1, 1)]):
                    request = self.identify_request(rows)
                    for _ in range(2):
                        self.assertEqual(self.identify_result(system.handle_request(0x1b3d, request)),
                                         (-7822714, ()))
                        self.assertEqual(mall.store.state, before)
                        self.assertFalse(mall.store.path.exists())
        OBSERVATIONS['mixed_batch'] = dict(orderings=2, attempts=4, no_partial_cost_or_draw=True)

    def test_existing_fixed_control_persists_binding_and_retry_receipt(self):
        with tempfile.TemporaryDirectory(prefix='mall-wenxin-replay-') as folder:
            path = Path(folder) / 'fixed-control.json'
            nonce = 'wenxin-identification-evidence-20261125'
            mall, system = self.wenxin_fixture(path, [NormalItem(33350116, 120, 2, 0, flags=1)],
                nonce=nonce, wallets=dict(points=0, bound_points=0, score=0,
                                         silver=10_000_000, bound_silver=123))
            request = self.identify_request([(0, 1, 1)])
            error, guids = self.identify_result(system.handle_request(0x1b3d, request))
            self.assertEqual((error, len(guids)), (0, 1))
            store = mall.store
            item, = [item for item in store.state.items if item.guid in guids]
            self.assertEqual((item.template_id, item.flags, item.wenxin['attr_rate']), (4080106, 1, 97))
            self.assertEqual(store.state.wallets['silver'], 7_000_000)
            self.assertEqual(store.state.wallets['bound_silver'], 123)
            self.assertEqual(next(i.count for i in store.state.items if i.template_id == 33350116), 1)
            self.assertEqual(len(store.state.cultivation_history), 1)
            encode_item(item.template_id, item.wenxin)
            before = deepcopy(store.state)
            saved = store.path.read_bytes()
            with patch('native_fusion.SystemRandom', side_effect=AssertionError('Receipt replay redrew attributes')):
                self.assertEqual(self.identify_result(system.handle_request(0x1b3d, request)), (0, guids))
                self.assertEqual(store.path.read_bytes(), saved)
                mall, system = self.wenxin_fixture(path, [], nonce=nonce)
                self.assertEqual(mall.store.state, before)
                self.assertEqual(self.identify_result(system.handle_request(0x1b3d, request)), (0, guids))
                self.assertEqual(mall.store.path.read_bytes(), saved)
                self.assertEqual(self.result_code(system.handle_request(0x1b3f,
                                 self.decompose_request([item.position], sequence=2))), 0)
                after_decompose = deepcopy(mall.store.state)
                saved = mall.store.path.read_bytes()
                self.assertEqual(self.identify_result(system.handle_request(0x1b3d, request)), (0, ()))
                self.assertEqual(mall.store.state, after_decompose)
                self.assertEqual(mall.store.path.read_bytes(), saved)
        OBSERVATIONS['existing_fixed_positive_control'] = dict(source=33350116, output=4080106,
            fee_silver=3_000_000, full_extension=True, bound_bit_preserved=True,
            successful_same_session_replay=True, same_nonce_cold_reload_replay=True,
            stale_result_filters_decomposed_guid=True, redraw_on_replay=False,
            original_server_rng_verified=False)

    def test_original_snapshot_has_no_identification_probability_table(self):
        path = CORE.parents[1] / 'analysis/server_build/out/tablebin_decomp.bin'
        probes = {}
        with path.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
            size = len(data)
            for needle in (b'<WenxinXilianProbTable>', b'WenxinXilianProbTable', b'attr_ratio'):
                probes[needle.decode('ascii')] = data.find(needle)
            quality_at = data.find(b'addit_prob_quality')
        self.assertEqual(set(probes.values()), {-1})
        sources = json.loads((LEARNING / 'wenxin_sources.json').read_bytes())
        common, = [source for source in sources if source['name'] == 'WenxinCommTable']
        self.assertLessEqual(common['offset'], quality_at)
        self.assertLess(quality_at, common['offset'] + common['length'])
        OBSERVATIONS['original_probability_table_lookup'] = dict(
            path=str(path.relative_to(CORE.parents[1])), bytes=size,
            exact_ascii_probes=probes, addit_prob_quality_offset=quality_at,
            addit_prob_quality_owner='WenxinCommTable',
            scope='One retained XML/binary snapshot; exact ASCII needles only. Does not exclude other encodings or other artifacts.')

    def test_common_and_technique_fields_do_not_fill_missing_probabilities(self):
        source, = [source for source in json.loads((LEARNING / 'wenxin_sources.json').read_bytes())
                   if source['name'] == 'WenxinCommTable']
        raw = (LEARNING / 'WenxinCommTable.xml').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), source['sha256'])
        with (CORE.parents[1] / source['source']).open('rb') as stream:
            stream.seek(source['offset'])
            self.assertEqual(stream.read(source['length']), raw)
        tree = ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]', rb'\1', raw))
        original = [dict(node.attrib) for node in tree.iter()
                    if node.tag == 'm_Items' and
                    len(set(node.attrib) - {'IsStaticArray', 'ArrayCount', 'XlsProp'}) > 1]
        self.assertEqual(original, json.loads((LEARNING / 'WenxinCommTable_rows.json').read_bytes()))
        common, = original
        values = [int(value) for value in common['xilian_attr_rate'].split(';')]
        weights = [int(value) for value in common['xilian_attr_rate_prob'].split(';')]
        rate_domain = {rate for lo, hi in catalog()[2].values() for rate in range(lo, hi + 1)}
        self.assertTrue(set(values).isdisjoint(rate_domain))
        self.assertEqual(len(values), len(weights))
        techniques = json.loads((LEARNING / 'WenxinXilianTejiTable_rows.json').read_bytes())
        qualities = dict(Counter(row['item_quality'] for row in techniques))
        counts = dict(Counter(row['xilian_cnt'] for row in techniques))
        self.assertEqual(qualities, {'ITEM_QUALITY_2': 910})
        self.assertEqual(counts, {'0': 910})
        OBSERVATIONS['non_probability_fields'] = dict(
            common_table_exact_source_slice_matched=True,
            common_xilian_attr_rate_values=values, common_xilian_attr_rate_weights=weights,
            legal_attr_rate_domain=[min(rate_domain), max(rate_domain)],
            common_values_are_not_legal_attr_rates=True,
            technique_item_quality_distribution=qualities, technique_xilian_count_distribution=counts,
            technique_quality_distribution=dict(Counter(row['teji_quality'] for row in techniques)),
            conclusion='These fields do not supply normal identification rate weights, technique chance or count milestones. Do not filter techniques by output quality using item_quality alone.')


if __name__ == '__main__':
    write_evidence = '--write-evidence' in sys.argv
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(WenxinIdentificationEvidenceTests)
    started = time.perf_counter()
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if write_evidence:
        evidence = json.loads(EVIDENCE.read_bytes())
        evidence['verification'] = dict(tested_at=datetime.now().astimezone().isoformat(),
            command='E:/Python315/python.exe -B static/test_mall_wenxin_identification_20261125.py --write-evidence',
            tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
            passed=result.wasSuccessful(), seconds=round(time.perf_counter() - started, 3),
            live_saves_used=False, shared_service_restarted=False,
            observations=OBSERVATIONS,
            test_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
        EVIDENCE.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
