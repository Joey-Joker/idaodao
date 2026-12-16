"""Round6五毒原子目录验收；复用冻结证据，临时写入仅限本轮独占目录。"""
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

from static import test_story_wudu_next_child_inventory as retained

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'tmp/story_wudu_round6_inventory_acceptance'
OBSERVED = retained.OBSERVED


class WuduRound6SourceTests(retained.WuduNextSourceTests):
    def setUp(self):
        self.enterContext(patch.object(retained, 'WORK', WORK))
        self.assertEqual(Path(retained.main.__file__).resolve(), ROOT / 'story_opening.py')

    def test_all_original_children_are_live_after_round6_integration(self):
        evidence = json.loads((WORK / 'source_evidence.json').read_bytes())
        school = {qid for group in evidence['groups'] for qid in group['parents']}
        child_count = 0
        for row in evidence['parents']:
            children = [child['id'] for child in row['children']]
            self.assertEqual(list(retained.main.STAGES.get(row['id'], ())), children)
            if row['id'] in school:
                child_count += len(children)
        self.assertEqual(child_count, 27)
        self.assertEqual(retained.main.STAGES[36020], (36520, 36521))
        self.assertEqual(retained.main.SCHOOL_TARGETS[36020], [])
        self.assertEqual([t['index'] for t in retained.main.SCHOOL_TARGETS[36520]], [3])
        self.assertEqual([t['index'] for t in retained.main.SCHOOL_TARGETS[36521]], [0, 1, 2])
        self.assertEqual(retained.main.STAGES[5402], (5661, 5662))
        OBSERVED['round6'] = dict(school_parents=24, school_children=27,
            checked_parents_through_reunion=30, missing_children=[],
            production_module=str(Path(retained.main.__file__).resolve()),
            production_sha256=hashlib.sha256((ROOT / 'story_opening.py').read_bytes()).hexdigest(),
            production_changes_required=0)


class WuduRound6StoreTests(retained.WuduNextStoreTests):
    def setUp(self):
        self.enterContext(patch.object(retained, 'WORK', WORK))


class WuduRound6SessionTests(retained.WuduNextSessionTests):
    def setUp(self):
        self.enterContext(patch.object(retained, 'WORK', WORK))
        super().setUp()
