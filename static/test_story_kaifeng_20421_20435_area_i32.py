"""仅20421–20435：核对原请求绑定，防止把道具region误算为入区目标。"""
import hashlib
import json
from pathlib import Path
import re
import unittest

from static.audit_story_career_modern_bridge import CHILD, HEADER, REQUEST_HEADER, attrs


ROOT = Path(__file__).resolve().parents[1]
QUEST_IDS = tuple(range(20421, 20436))
ABSENT_IDS = (20421, 20433, 20434, 20435)
PARENTS = (
    (19815, 1665066412, 1665079655, 'aa3ea9be39335ce84a39e3c94cf9e9074836fd868f0df6f68c8122120fc1c5c2'),
    (19816, 1665079662, 1665093071, 'cabe829993ad5a256340ee811e2db48c7e30481761ff5643fdc2fc97c602970e'),
    (19817, 1665093078, 1665106654, 'fd43f38d60cb57bbe06d68e8be207f25d71869d643521f60af6df2bfc7353766'),
    (19818, 1665106661, 1665119802, '9cc167a512a46484189cadb8a77e581e64c02ccf641cf5778b362a5cc90b690c'),
)


def original_rows():
    rows = {}
    with (ROOT.parent / 'server_build/out/tablebin_decomp.bin').open('rb') as stream:
        for parent_id, start, end, expected_hash in PARENTS:
            stream.seek(start)
            raw = stream.read(end - start)
            assert hashlib.sha256(raw).hexdigest() == expected_hash
            parent = attrs(HEADER.match(raw)[0])
            assert int(parent['dwQuestID']) == parent_id
            requests = {int(attrs(m[0])['requestIndex']): attrs(m[0]) for m in REQUEST_HEADER.finditer(raw)}
            for child in CHILD.finditer(raw):
                qid = int(attrs(child[0])['nID'])
                if qid in QUEST_IDS:
                    indices = [int(v) for v in re.findall(rb'<vecRequestIndex v="([0-9]+)"/>', child[0])]
                    rows[qid] = dict(parent=parent_id, chapter=int(parent['dwGroupID']),
                                     requests=[requests[i] for i in indices])
    return rows


class Kaifeng20421To20435AreaScopeTests(unittest.TestCase):
    def test_original_parent_bytes_and_child_request_scope(self):
        rows = original_rows()
        self.assertEqual(tuple(sorted(rows)), tuple(range(20422, 20433)))
        self.assertEqual({r['chapter'] for r in rows.values()}, {662})
        self.assertEqual(sum(len(r['requests']) for r in rows.values()), 13)
        self.assertEqual([qid for qid, row in rows.items() for r in row['requests']
                          if r['enumGoal'] == 'QRT_ENTER_AREA'], [])

    def test_production_range_has_no_enter_area_targets(self):
        production = json.loads((ROOT / 'static/story_jiangnan.json').read_bytes())
        selected = {qid: production[str(qid)] for qid in QUEST_IDS if str(qid) in production}
        self.assertEqual(tuple(qid for qid in QUEST_IDS if qid not in selected), ABSENT_IDS)
        self.assertEqual({s['chapter'] for s in selected.values()}, {662})
        self.assertEqual([qid for qid, stage in selected.items() for t in stage['targets']
                          if t['kind'] == 'QRT_ENTER_AREA'], [])

    def test_registered_request_kinds_and_params_match_original(self):
        production = json.loads((ROOT / 'static/story_jiangnan.json').read_bytes())
        for qid, original in original_rows().items():
            with self.subTest(quest=qid):
                expected = [(int(r['requestIndex']), r['enumGoal'], int(r['dwGoalParam1']), int(r['nGoalParam2']))
                            for r in original['requests']]
                actual = [(t['index'], t['kind'], t['target'], t['second'])
                          for t in production[str(qid)]['targets']]
                self.assertEqual(actual, expected)

    def test_explicit_region_is_use_item_and_outside_enter_area_scope(self):
        production = json.loads((ROOT / 'static/story_jiangnan.json').read_bytes())
        region_targets = [(qid, t['index'], t['kind']) for qid in QUEST_IDS if str(qid) in production
                          for t in production[str(qid)]['targets'] if 'region' in t]
        self.assertEqual(region_targets, [(20432, 2, 'QRT_USE_ITEM')])
        request, = original_rows()[20432]['requests']
        self.assertEqual((request['enumGoal'], request['requestIndex'], request['szTraceText']),
                         ('QRT_USE_ITEM', '2', '[PathArea,荷花池边,10012,300477]'))


if __name__ == '__main__':
    unittest.main()
