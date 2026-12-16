"""20435之后首个实证候选20491：原i32圆半径与隔离Store边界。"""
import copy
import hashlib
import json
from pathlib import Path
import re
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import quest_protocol as quest
import story_opening as main
from identity_fishing_regions import RegionCatalog, contains_row
from static import audit_story_wudu_shendao_objective_source as area_probe
from static.audit_story_career_modern_bridge import CHILD, HEADER, REQUEST_HEADER, attrs


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'tmp/story_kaifeng_after20435_area_batch'
PARENT_OFFSET, PARENT_END = 1665066412, 1665079655
PARENT_SHA256 = 'aa3ea9be39335ce84a39e3c94cf9e9074836fd868f0df6f68c8122120fc1c5c2'
AREA_FILE = ROOT / 'static/identity/fishing_regions/map10012_AreaCfg.xml_54691773.bin'
AREA_SHA256 = 'bcf96121daefeea061e32d63e856c3f5b8c1ffa80aed0b4eab56eb918f615994'
REGION = dict(x=220439, y=143471, z=4133, layer=0, shape='AREA_SHAPE_CIRCLE', radius=1431)
EXTERIOR = (221870.25, 143471, 4133)
OTHER_REJECTIONS = (
    ('negative_x_fraction', (219007.75, 143471, 4133)),
    ('positive_y_fraction', (220439, 144902.25, 4133)),
    ('negative_y_fraction', (220439, 142039.75, 4133)),
    ('positive_x_circumference', (221870, 143471, 4133)),
    ('negative_x_circumference', (219008, 143471, 4133)),
    ('positive_y_circumference', (220439, 144902, 4133)),
    ('negative_y_circumference', (220439, 142040, 4133)),
)


def poll(position, **fields):
    (WORK / 'tmp').mkdir(parents=True, exist_ok=True)
    with patch.object(area_probe, 'ROOT', WORK):
        return area_probe.area_poll_probe(20491, 2, position, route=3, **fields)


class KaifengAfter20435AreaTests(unittest.TestCase):
    def assert_result(self, result, accepted):
        self.assertTrue(result['sample_boundary_accepted'], result)
        self.assertEqual(result['advanced'], int(accepted), result)
        self.assertEqual(result['save_unchanged'], not accepted, result)
        self.assertTrue(result['persisted'], result)
        self.assertTrue(result['rewards_unchanged'], result)
        self.assertEqual(result['opcodes'].count(quest.EVENT_NOTIFY), int(accepted), result)
        self.assertNotIn(quest.EVENT_NOTIFY, result['duplicate_opcodes'], result)

    def test_original_binding_circle_i32_layer_and_single_instance(self):
        table = ROOT.parent / 'server_build/out/tablebin_decomp.bin'
        with table.open('rb') as stream:
            stream.seek(PARENT_OFFSET)
            raw = stream.read(PARENT_END - PARENT_OFFSET)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), PARENT_SHA256)
        parent = attrs(HEADER.match(raw)[0])
        self.assertEqual((parent['dwQuestID'], parent['dwGroupID']), ('19815', '662'))
        child, = [m[0] for m in CHILD.finditer(raw) if attrs(m[0])['nID'] == '20491']
        self.assertEqual(re.findall(rb'<vecRequestIndex v="([0-9]+)"/>', child), [b'2'])
        request, = [attrs(m[0]) for m in REQUEST_HEADER.finditer(raw) if attrs(m[0])['requestIndex'] == '2']
        self.assertEqual(tuple(request[k] for k in ('enumGoal', 'dwGoalParam1', 'nGoalParam2', 'szTraceText')),
                         ('QRT_ENTER_AREA', '10012', '80011', '[PathArea,丰乐楼,10012,300012]'))
        area = AREA_FILE.read_bytes()
        self.assertEqual(hashlib.sha256(area).hexdigest(), AREA_SHA256)
        row, = [ET.fromstring(m[0]).attrib for m in re.finditer(rb'<m_vecArea\s+[^<>]*/>', area)
                if ET.fromstring(m[0]).attrib['AreaID'] == '80011']
        self.assertEqual(tuple(row[k] for k in ('InstanceID', 'LRange', 'LWidth', 'LHeight', 'AlignedLayer', 'EnableRH')),
                         ('300012', '1431.369995', '13000', '400', '0', 'false'))
        normalized, = RegionCatalog().regions(10012, 80011)
        self.assertEqual(normalized['raw'], row)
        self.assertEqual(normalized['radius'], int(float(row['LRange'])))
        target, = main.SCHOOL_TARGETS[20491]
        self.assertEqual((target['index'], target['target'], target['second'], target['layer']), (2, 10012, 80011, 0))
        self.assertEqual(target['region'], REGION)
        self.assertIn(20491, main.SCHOOL_PATHS[3])

    def test_fractional_exterior_does_not_advance(self):
        self.assertFalse(contains_row(REGION, EXTERIOR))
        self.assert_result(poll(EXTERIOR), False)

    def test_other_axes_circumferences_and_fractional_exteriors_reject(self):
        for name, position in OTHER_REJECTIONS:
            with self.subTest(case=name):
                self.assertFalse(contains_row(REGION, position))
                self.assert_result(poll(position), False)

    def test_interiors_advance_once_and_persist(self):
        for position in ((221869.75, 143471, 4133), (220439, 142040.25, 4133)):
            with self.subTest(position=position):
                self.assertTrue(contains_row(REGION, position))
                self.assert_result(poll(position), True)

    def test_wrong_map_or_layer_cannot_advance(self):
        for fields in (dict(map_id=10010), dict(layer=1)):
            with self.subTest(fields=fields):
                self.assert_result(poll((220439, 143471, 4133), **fields), False)

    def test_candidate_changes_only_one_target_radius(self):
        current = json.loads((ROOT / 'static/story_jiangnan.json').read_bytes())['20491']['targets']
        expected = copy.deepcopy(current)
        expected[0]['region']['radius'] = 1431
        self.assertEqual(main.SCHOOL_TARGETS[20491], expected)


if __name__ == '__main__':
    unittest.main()
