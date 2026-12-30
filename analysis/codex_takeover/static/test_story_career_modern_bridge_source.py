"""原表桥接证据专项检查；不导入会话、大型测试或真实存档。"""
import ast
import hashlib
import json
import mmap
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / 'static/story_career_modern_bridge_evidence.json'


class ModernBridgeSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = json.loads(EVIDENCE.read_text('utf8'))
        cls.source = Path(cls.evidence['source']['path']).open('rb')
        cls.mapped = mmap.mmap(cls.source.fileno(), 0, access=mmap.ACCESS_READ)
        cls.rows = cls.evidence['source_evidence']['quests']

    @classmethod
    def tearDownClass(cls):
        cls.mapped.close()
        cls.source.close()

    def test_all_selected_original_ranges_and_nested_fragments(self):
        stat = Path(self.evidence['source']['path']).stat()
        self.assertEqual(stat.st_size, self.evidence['source']['size_bytes'])
        self.assertEqual(stat.st_mtime_ns, self.evidence['source']['mtime_ns'])
        for key, row in self.rows.items():
            with self.subTest(quest=key):
                raw = self.mapped[row['offset']:row['end_offset']]
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
                self.assertTrue(raw.startswith(f'<mQuests dwQuestID="{key}"'.encode()))
                self.assertTrue(raw.endswith(b'</mQuests>'))
                self.assertEqual(len(row['requests']), len(re.findall(rb'<request requestIndex=', raw)))
                for request in row['requests']:
                    self.assertEqual(self.mapped[request['offset']:request['end_offset']].decode('utf8'), request['xml'])
                for child in row['children']:
                    child_raw = self.mapped[child['offset']:child['end_offset']]
                    self.assertEqual(child_raw.decode('utf8'), child['xml'])
                    self.assertEqual(hashlib.sha256(child_raw).hexdigest(), child['sha256'])
        for row in self.evidence['source_evidence']['groups'].values():
            self.assertEqual(hashlib.sha256(self.mapped[row['offset']:row['end_offset']]).hexdigest(), row['sha256'])
            self.assertEqual(hashlib.sha256(self.mapped[row['header_offset']:row['header_end_offset']]).hexdigest(), row['header_sha256'])

    def test_true_entry_is_2053_then_27201_with_original_six_children(self):
        entry = self.rows['27201']
        self.assertEqual(entry['prerequisites'], [dict(field='dwForwardQuestsIdArray', quest=2053)])
        self.assertEqual(entry['attributes']['bAutoAccept'], 'true')
        self.assertEqual(entry['attributes']['dwAcceptNpcID'], '0')
        self.assertEqual(entry['attributes']['otherCondition'], '')
        self.assertEqual(entry['attributes']['enCareer'], 'ANY_MARTIALART')
        self.assertEqual([r['quest'] for r in entry['children']], list(range(27211, 27217)))
        first = entry['children'][0]
        self.assertEqual(first['request_indices'], [0])
        goal = entry['requests'][0]['attributes']
        self.assertEqual((goal['enumGoal'], goal['dwGoalParam1'], goal['nGoalParam2']),
                         ('QRT_ENTER_AREA', '10005', '80152'))
        self.assertEqual(self.rows['2053']['requests'][0]['attributes']['dwGoalParam1'], '7')
        for qid in ('27201', '2200'):
            group = str(self.rows[qid]['group_id'])
            self.assertEqual(self.evidence['source_evidence']['groups'][group]['attributes']['dwMutexQuestGroupID'], '0')
        self.assertEqual(self.rows['2200']['prerequisites'], [dict(field='dwForwardQuestsIdArray', quest=2150)])

    def test_23931_requires_real_23930_and_level_seal(self):
        row = self.rows['23931']
        self.assertEqual(row['prerequisites'], [dict(field='dwForwardQuestsIdArray', quest=23930)])
        self.assertEqual(row['attributes']['bAutoAccept'], 'true')
        self.assertEqual(row['attributes']['bAutoCommit'], 'true')
        self.assertEqual([(r['attributes']['enumGoal'], r['attributes']['dwGoalParam1']) for r in row['requests']],
                         [('QRT_LIFT_LEVEL_SEAL', '5')])
        self.assertEqual(self.rows['23930']['requests'][0]['attributes']['dwGoalParam1'], '100')
        all_forward = {p['quest'] for q in self.evidence['modern_segment']['groups'].values()
                       for qid in q['parents'] for p in self.rows[str(qid)]['prerequisites']}
        self.assertNotIn(2240, all_forward)

    def test_accepted_and_unaccepted_prerequisites_remain_distinct(self):
        choice = self.rows['27508']
        goal = choice['requests'][0]
        self.assertEqual(goal['attributes']['enumGoal'], 'QRT_ACCEPT_ANY_QUEST')
        self.assertEqual(goal['arrays']['nGoalParam5Array'], [27601, 27801])
        self.assertEqual({p['quest'] for p in choice['prerequisites']
                          if p['field'] == 'dwForwardUnAcceptQuestsIdArray'}, {27601, 27801})
        for qid in ('27601', '27801'):
            self.assertEqual(self.rows[qid]['prerequisites'],
                             [dict(field='dwForwardAcceptQuestsIdArray', quest=27508)])
            self.assertEqual(self.rows[qid]['attributes']['bAutoAccept'], 'false')
        self.assertEqual({p['quest'] for p in self.rows['23401']['prerequisites']}, {27711, 27913})
        self.assertTrue(all(p['field'] == 'dwAnyForwardQuestsIdArray' for p in self.rows['23401']['prerequisites']))

    def test_exact_original_choice_menu_and_binary_cache_agree(self):
        ui = self.evidence['original_ui']
        xml = ui['xml_functions']
        self.assertEqual([q for q in xml['1011626500']['child_ids'] if q], [1011626501, 1011626503])
        self.assertEqual([q for q in xml['1011626501']['child_ids'] if q], [1011626502])
        self.assertEqual([q for q in xml['1011626503']['child_ids'] if q], [1011626504])
        self.assertEqual(xml['1011626501']['attributes']['szTitle'], '潜入青龙会。')
        self.assertEqual(xml['1011626503']['attributes']['szTitle'], '不潜入青龙会。')
        for fid, qid in ((1011626502, 27601), (1011626504, 27801)):
            self.assertEqual(xml[str(fid)]['function_params'][0], qid)
            binary = ui['binary_functions'][str(fid)]
            self.assertEqual(binary['row']['type'], 156)
            self.assertEqual(binary['row']['params'], [qid, 0, 0, 0])
            self.assertEqual(binary['row']['conditions'][0], dict(type=21, params=[27508, 2, 0, 0]))
            self.assertEqual(hashlib.sha256(self.mapped[binary['offset']:binary['end_offset']]).hexdigest(), binary['sha256'])
        for row in xml.values():
            self.assertEqual(self.mapped[row['offset']:row['end_offset']].decode('utf8'), row['xml'])
        for name, length_key, hash_key in (('npc_functions.json', 'table_bytes', 'table_sha256'),
                                           ('npc_function_entries.json', 'source_bytes', 'source_sha256')):
            cache = json.loads((ROOT / 'static/npc' / name).read_text('utf8'))
            start = cache['source_offset']
            raw = self.mapped[start:start + cache[length_key]]
            self.assertEqual(hashlib.sha256(raw).hexdigest(), cache[hash_key])

    def test_every_original_career_gate_and_actual_legacy_paths(self):
        expected = {0:25092, 1:25100, 2:25101, 3:25102, 4:25103, 5:25104,
                    6:25091, 7:25105, 8:25106, 9:25108, 10:25109, 11:25110, 12:25111, 13:25112}
        legacy = {0, 1, 2, 3, 4, 5, 7, 8, 9, 13}
        modern = {6, 10, 12}
        for route in self.evidence['career_routes']:
            career = route['career']
            self.assertEqual(route['source_bridge'], expected[career])
            gate = self.rows[str(expected[career])]
            if career in legacy or career == 11:
                self.assertEqual(gate['prerequisites'], [dict(field='dwForwardQuestsIdArray', quest=23931)])
            if career in legacy:
                self.assertTrue(route['has_2053'])
                self.assertFalse(route['has_27201'])
                self.assertFalse(route['has_23931'])
                self.assertEqual(route['current_endpoint'], 2240)
                self.assertEqual(route['legacy_terminal_checkpoint']['terminal_bits'], [0, 1])
            elif career in modern:
                self.assertTrue(route['has_bridge'])
                self.assertTrue(route['has_2646'])
                self.assertFalse(route['has_23931'])
        self.assertEqual({r['career'] for r in self.evidence['career_routes'] if r['modern_entry_after_2053_missing']}, legacy)

    def test_ancestor_scope_and_controller_contract_are_not_reported_as_implemented(self):
        segment = self.evidence['modern_segment']
        trace = self.evidence['ancestry_trace']
        self.assertEqual([r['quest'] for r in trace if r['overlaps_current_route']], [2053])
        self.assertEqual(segment['parent_records_including_both_alternatives'], 232)
        ids = [q for group in segment['groups'].values() for q in group['parents']]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(sum(len(self.rows[str(q)]['children']) for q in ids),
                         segment['child_records_including_both_alternatives'])
        self.assertEqual(self.evidence['written_runtime_modules'], [])
        self.assertEqual(self.evidence['validation']['runtime_tests_run'], 0)
        self.assertFalse(self.evidence['validation']['real_save_access'])
        self.assertFalse(self.evidence['validation']['game_restart'])
        tree = ast.parse((ROOT / 'story_opening.py').read_text('utf8'))
        validate = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'validate')
        self.assertIn('len(tokens) != len(paid)', ast.unparse(validate))
        store_source = (ROOT / 'native_purchase_store.py').read_text('utf8')
        self.assertIn('story_opening=s.story_opening', store_source)

    def test_quick_completion_is_explicit_evidence_without_invented_entitlement(self):
        quick = self.evidence['original_quick_completion']
        self.assertEqual(hashlib.sha256(self.mapped[quick['offset']:quick['end_offset']]).hexdigest(), quick['sha256'])
        records = {int(r['attributes']['iQuestId']): r['attributes'] for r in quick['selected_rows']}
        self.assertEqual((records[2053]['iId'], records[27201]['iId']), ('576', '577'))
        self.assertEqual(records[23931]['iId'], '808')
        self.assertEqual(records[27601]['iExcludedQuestGroupId'], '910')
        self.assertEqual(records[27801]['iExcludedQuestGroupId'], '908')
        self.assertIn('未核实快进请求', quick['limitation'])


if __name__ == '__main__':
    unittest.main()
