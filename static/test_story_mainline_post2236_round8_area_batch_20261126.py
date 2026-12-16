import hashlib
import json
import os
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'tmp/story_mainline_post2236_round8_area_batch_20261126'
MODE = os.environ.get('POST2236_MODE', 'candidate')
assert MODE in ('baseline', 'candidate', 'production')
RUNTIME_ROOT = ROOT if MODE == 'production' else WORK / MODE
sys.path[:0] = [str(ROOT)] if MODE == 'production' else [str(RUNTIME_ROOT), str(ROOT)]
import story_opening as main
from static.audit_story_career_modern_bridge import HEADER, REQUEST_HEADER, CHILD, attrs

assert Path(main.__file__).resolve() == RUNTIME_ROOT / 'story_opening.py'
PREPARED = json.loads((WORK / 'prepared.json').read_bytes())

class Post2236TerminalAreaTests(unittest.TestCase):
    def test_exact_original_tail_requests_bind_without_enter_area(self):
        request_count = 0
        with Path(PREPARED['source']['table']).open('rb') as stream:
            for record in PREPARED['records']:
                with self.subTest(parent=record['parent']):
                    raw = Path(record['retained']).read_bytes()
                    self.assertEqual(hashlib.sha256(raw).hexdigest(), record['sha256'])
                    stream.seek(record['offset'])
                    self.assertEqual(stream.read(record['end_offset']-record['offset']), raw)
                    self.assertEqual(attrs(HEADER.match(raw)[0])['dwGroupID'], '64')
                    children = {int(attrs(m[0])['nID']):m for m in CHILD.finditer(raw)}
                    requests = {int(attrs(m[0])['requestIndex']):attrs(m[0]) for m in REQUEST_HEADER.finditer(raw)}
                    for binding in record['remaining_bindings']:
                        child = children[binding['qid']]
                        indices = [int(v) for v in re.findall(rb'<vecRequestIndex v="([0-9]+)"/>', child[0])]
                        self.assertEqual(indices, binding['indices'])
                        self.assertEqual(hashlib.sha256(child[0]).hexdigest(), binding['child_sha256'])
                        runtime = main.SCHOOL_TARGETS[binding['qid']]
                        self.assertEqual(runtime, binding['targets'])
                        for index, target in zip(indices, runtime):
                            original = requests[index]
                            self.assertEqual((target['index'], target['kind'], target['target'], target['second']),
                                             (index, original['enumGoal'], int(original['dwGoalParam1']), int(original['nGoalParam2'])))
                            self.assertNotEqual(original['enumGoal'], 'QRT_ENTER_AREA')
                            request_count += 1
        self.assertEqual(request_count, 10)

    def test_runtime_route_after2236_ends_at_original2240(self):
        path = main.SCHOOL_PATHS[3]
        self.assertEqual(list(path[path.index(2236)+1:]), PREPARED['tail_stages'])
        self.assertEqual(path[-1], 2240)
        self.assertEqual(main.TERMINAL_STAGES[2240], 1)
        self.assertTrue(all(t['kind'] != 'QRT_ENTER_AREA'
                            for q in path[path.index(2236)+1:] for t in main.SCHOOL_TARGETS[q]))
        terminal = next(v for v in PREPARED['records'] if v['parent'] == 2240)
        binding, = terminal['remaining_bindings']
        self.assertEqual(binding['qid'], 2241)
        self.assertIn('天涯明月刀的故事暂时告一段落', binding['original_child']['szDesc'])
        target, = main.SCHOOL_TARGETS[2241]
        self.assertEqual((target['kind'], target['target']), ('QRT_LEVEL_UP', 120))

    def test_2239_keeps_four_original_talk_requests(self):
        binding = next(b for r in PREPARED['records'] for b in r['remaining_bindings'] if b['qid'] == 2239)
        self.assertEqual(binding['indices'], [4, 5, 7, 8])
        self.assertEqual([t['index'] for t in main.SCHOOL_TARGETS[2239]], [4, 5, 7, 8])
        self.assertEqual([t['kind'] for t in main.SCHOOL_TARGETS[2239]], ['QRT_NPC_TALK'] * 4)

    def test_no_candidate_change_and_round8_snapshot_identity(self):
        handoff = json.loads((WORK / 'handoff_snapshot.json').read_bytes())
        for name, expected in PREPARED['frozen_inputs'].items():
            relative = ('static/' if name.endswith('.json') else '') + name
            baseline = (WORK / 'baseline' / relative).read_bytes()
            candidate = (WORK / 'candidate' / relative).read_bytes()
            self.assertEqual(candidate, baseline)
            self.assertEqual(hashlib.sha256(baseline).hexdigest(), expected)
            self.assertEqual(expected, handoff['baseline_sha256'][relative])
        self.assertEqual((WORK / 'candidate.patch').read_bytes(), b'')
        self.assertEqual(PREPARED['changed_fields'], [])
        self.assertEqual(PREPARED['selected_area_targets'], [])

if __name__ == '__main__':
    program = unittest.main(exit=False, verbosity=2)
    result = program.result
    (WORK / f'{MODE}_test_result.json').write_bytes((json.dumps(dict(
        mode=MODE, runtime_source=str(Path(main.__file__).resolve()), tests_run=result.testsRun,
        failures=len(result.failures), errors=len(result.errors), success=result.wasSuccessful(),
        failed_methods=[str(t) for t, _ in result.failures], error_methods=[str(t) for t, _ in result.errors]),
        ensure_ascii=False, indent=2)+chr(10)).encode('utf8'))
    raise SystemExit(not result.wasSuccessful())
