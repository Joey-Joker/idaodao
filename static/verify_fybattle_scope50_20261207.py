"""一次验证馥郁50来源的原记录、43池及拒绝边界；不加载目录总编译。"""
from collections import Counter
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
RESOURCE = ROOT / 'static/gifts/fybattle_scope50_20261207/original_sources_and_pools.json'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static/gifts/npc401_resources_20261112'))


class FybattleScope50(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(RESOURCE.read_bytes())
        cls.route_rejections = {}
        cls.ordinary_pool_diagnostic = {}

    def test_scope_and_source_bytes(self):
        data = self.data
        design = json.loads(Path(data['inputs'][0]['path']).read_text('utf8').removesuffix(chr(92) + 'n'))
        scope = {key for key, row in design['items'].items() if row['primary_mode'] == 'fybattle_random_pool'}
        rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        self.assertEqual(set(data['sources']), scope)
        self.assertEqual(len(scope), 50)
        for key, source in data['sources'].items():
            with self.subTest(source=key):
                self.assertEqual(source['row'], rows[key])
                self.assertEqual(source['design'], design['items'][key])
        self.assertEqual(data['new_sources_enabled'], [])
        self.assertFalse(data['production_module_written'])

    def test_conditions_and_asymmetric_pool_mapping(self):
        for key, source in self.data['sources'].items():
            with self.subTest(source=key):
                pid = source['check_pool']
                reward = source['reward_pool']
                if source['condition_family'] == 'can_only':
                    expected = f'if LuaCanActorUseFybattleRandomBox({pid}) then return true else LuaSendNotice("行囊空间不足") return false end'
                else:
                    expected = (f'if LuaCanActorUseFybattleRandomBox({pid}) then if CheckBuffLayerNum(301371,1) then '
                                'LuaSendNotice("离开馥郁之战后方可使用") return false elseif LuaActorInFybattlePrepare() then '
                                'LuaSendNotice("准备状态无法使用") return false else return true end else LuaSendNotice("行囊空间不足") return false end')
                self.assertEqual(' '.join(source['row']['condition'].split()), expected)
                self.assertEqual(source['row']['other_effect'].strip(), f'LuaActorUseFybattleRandomBox({reward})')
        families = Counter(s['condition_family'] for s in self.data['sources'].values())
        self.assertEqual(families, {'can_only': 32, 'can_buff_prepare': 18})
        asymmetric = {key: (s['check_pool'], s['reward_pool']) for key, s in self.data['sources'].items() if s['check_pool'] != s['reward_pool']}
        self.assertEqual(asymmetric, {'10510731': (8334, 8479)})

    def test_original_pool_bytes_and_all_fields(self):
        from decode_npc_drop_client import Reader, node
        data = self.data
        self.assertEqual(len(data['pools']), 43)
        for scan in data['table_scan']:
            self.assertEqual(hashlib.sha256(Path(scan['path']).read_bytes()).hexdigest(), scan['plain_sha256'])
        self.assertEqual(sum(t['status'] == 'parsed_exact_eof' for t in data['table_scan']), 25)
        self.assertEqual(sum(t['status'] == 'parse_error_not_negative_proof' for t in data['table_scan']), 1)
        for pid, entry in data['pools'].items():
            with self.subTest(pool=pid):
                raw = Path(entry['source_table']).read_bytes()
                start, end = entry['offset'], entry['offset'] + entry['length']
                self.assertEqual(hashlib.sha256(raw[start:end]).hexdigest(), entry['raw_sha256'])
                reader = Reader(raw)
                reader.pos = start
                self.assertEqual(node(reader, 'group'), entry['original'])
                self.assertEqual(reader.pos, end)
                self.assertEqual(entry['original']['m_nId'], int(pid))
                self.assertEqual(entry['logical_table'], 'Data.Table.NpcDropTable.NpcDropTable_TKF')
        referenced = {s[field] for s in data['sources'].values() for field in ('check_pool', 'reward_pool')}
        self.assertEqual(referenced, set(map(int, data['pools'])))

    def test_controls_and_blocker_coverage(self):
        data = self.data
        controlled = {int(key) for key, p in data['pools'].items() if p['original']['is_limitplay']}
        self.assertEqual(len(controlled), 16)
        for pid in controlled:
            pool = data['pools'][str(pid)]['original']
            self.assertEqual(pool['is_limitplay'], 106203752)
            self.assertEqual(pool['m_iBoundSealLevel'], 672233494)
            self.assertEqual((pool['m_fDispatchParam1'], pool['m_fDispatchParam2']), (0, 1))
        self.assertEqual(set(data['blockers']['can_use_and_reward_context']['sources']), set(data['sources']))
        self.assertEqual(set(data['blockers']['dedicated_inventory_atomic_commit']['sources']), set(data['sources']))
        guarded = {k for k, s in data['sources'].items() if s['condition_family'] == 'can_buff_prepare'}
        self.assertEqual(set(data['blockers']['prepare_state_predicate']['sources']), guarded)
        self.assertEqual(len(data['blockers']['battle_day_and_lifecycle']['sources']), 15)
        self.assertFalse(data['boundaries']['context_defaults_invented'])
        self.assertFalse(data['boundaries']['new_weekly_or_global_limits_invented'])

    def test_season_configuration_is_exact_but_not_runtime_context(self):
        evidence = self.data['season_base']
        raw = (RESOURCE.parent / 'FyBattleSeasonBaseCfgTable.xml').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), evidence['sha256'])
        with Path(evidence['path']).open('rb') as stream:
            stream.seek(evidence['offset'])
            self.assertEqual(stream.read(evidence['length']), raw)
        root = ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]', rb'\1', raw))
        rows = [dict(element.attrib) for element in root.iter('mItems') if 'id' in element.attrib]
        self.assertEqual(rows, evidence['rows'])
        self.assertEqual([(r['fy_wh_default_size'], r['fy_bag_default_size'], r['fy_safe_default_size']) for r in rows], [('100', '40', '10')])
        self.assertTrue(evidence['runtime_routing_or_active_season_not_established'])

    def test_original_calls_rejected_by_existing_ordinary_compiler(self):
        from gift_cached_random_rules import compile_cached
        data = self.data
        audit = dict(item_policies=data['item_policies'], npc_drop_client={'matches': []}, money_limits={})
        pools = {int(key): value['original'] for key, value in data['pools'].items()}
        for key, source in data['sources'].items():
            with self.subTest(source=key):
                try:
                    compile_cached(source['row'], data['item_catalog'], audit, decoded_pools=pools)
                except ValueError as error:
                    self.assertEqual(str(error), 'unsupported_cached_random_statement')
                    self.route_rejections[key] = str(error)
                else:
                    self.fail('Ordinary compiler accepted an original Fybattle call without its context: ' + key)
        self.assertEqual(len(self.route_rejections), 50)

    def test_unmodified_pool_diagnostics_do_not_enable_sources(self):
        from gift_decoded_cached_rules import compile_pool
        data = self.data
        for key, entry in data['pools'].items():
            try:
                rule = compile_pool(entry['original'], data['item_catalog'], data['item_policies'])
            except (ValueError, KeyError) as error:
                result = dict(status='ordinary_pool_rejected', reason=type(error).__name__ + ':' + str(error))
            else:
                self.assertEqual(rule['pool_id'], int(key))
                result = dict(status='ordinary_pool_shape_only_not_fybattle_use', groups=len(rule['groups']))
            self.ordinary_pool_diagnostic[key] = result
        self.assertEqual(data['new_sources_enabled'], [])
        self.assertEqual(len(self.ordinary_pool_diagnostic), 43)


def main():
    denied_writes = []

    def read_only(event, args):
        if event == 'open':
            _, mode, flags = args
            if (mode is not None and any(letter in mode for letter in 'wax+')) or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
                denied_writes.append(str(args[0]))
                raise AssertionError('Read-only batch attempted a write: ' + str(args[0]))
        if event in ('os.remove', 'os.rename', 'os.rmdir', 'os.mkdir'):
            denied_writes.append(event)
            raise AssertionError('Read-only batch attempted a mutation: ' + event)

    sys.addaudithook(read_only)
    before = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
              for name in ('gift_catalog.py', 'native_gifts.py', 'native_item_lifetime.py')}
    log = io.StringIO()
    result = unittest.TextTestRunner(stream=log, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(FybattleScope50))
    after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in before}
    diagnostics = FybattleScope50.ordinary_pool_diagnostic
    report = dict(success=result.wasSuccessful() and before == after and not denied_writes,
        tests_run=result.testsRun, test_log=log.getvalue(),
        original_source_route_rejections=FybattleScope50.route_rejections,
        ordinary_pool_diagnostics=diagnostics,
        ordinary_pool_diagnostic_counts=dict(Counter(d.get('reason', d['status']) for d in diagnostics.values())),
        new_sources_enabled=[], production_writes=0, denied_writes=denied_writes,
        protected_before=before, protected_after=after, protected_unchanged=before == after,
        resource_sha256=hashlib.sha256(RESOURCE.read_bytes()).hexdigest(),
        verification_script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        integration_not_run=True, saves_opened=False, services_started=False)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report['success'] else 1)


if __name__ == '__main__':
    main()
