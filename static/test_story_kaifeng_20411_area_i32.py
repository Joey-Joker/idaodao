"""20411原圆形区域核对；正式入口单目标检查点，不回放前置剧情。"""
import hashlib
from pathlib import Path
import re
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import quest_protocol as quest
import story_opening as main
from identity_fishing_regions import RegionCatalog, contains_row
from static import audit_story_wudu_shendao_objective_source as area_probe
from static.audit_story_career_modern_bridge import CHILD, REQUEST_HEADER, attrs


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'tmp/story_kaifeng_20411_area_i32'
QUEST_OFFSET = 1664973881
QUEST_END = 1664990325
QUEST_SHA256 = 'b79a353a57132262b70bb5497785b6e9e84c39eaebc0f15c4ce3b946459f3356'
AREA_FILE = ROOT / 'static/identity/fishing_regions/map10012_AreaCfg.xml_54691773.bin'
AREA_SHA256 = 'bcf96121daefeea061e32d63e856c3f5b8c1ffa80aed0b4eab56eb918f615994'
EXPECTED_REGION = dict(x=144198, y=159364, z=3914, layer=0,
                       shape='AREA_SHAPE_CIRCLE', radius=11000)
BOUNDARY_CASES = (
    ('positive_x_inside', (155197.75, 159364, 3914), True),
    ('negative_x_inside', (133198.25, 159364, 3914), True),
    ('positive_y_inside', (144198, 170363.75, 3914), True),
    ('negative_y_inside', (144198, 148364.25, 3914), True),
    ('positive_x_circumference', (155198, 159364, 3914), False),
    ('negative_x_circumference', (133198, 159364, 3914), False),
    ('positive_y_circumference', (144198, 170364, 3914), False),
    ('negative_y_circumference', (144198, 148364, 3914), False),
    ('outside_circle_inside_unused_width', (155198.25, 159364, 3914), False),
)


def poll(position, **fields):
    (WORK / 'tmp').mkdir(parents=True, exist_ok=True)
    with patch.object(area_probe, 'ROOT', WORK):
        return area_probe.area_poll_probe(20411, 6, position, route=3, **fields)


class Kaifeng20411AreaI32Tests(unittest.TestCase):
    def test_original_request_child_binding_and_no_other_parent_area(self):
        table = ROOT.parent / 'server_build/out/tablebin_decomp.bin'
        with table.open('rb') as stream:
            stream.seek(QUEST_OFFSET)
            raw = stream.read(QUEST_END - QUEST_OFFSET)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), QUEST_SHA256)
        areas = [attrs(m[0]) for m in REQUEST_HEADER.finditer(raw)
                 if attrs(m[0])['enumGoal'] == 'QRT_ENTER_AREA']
        self.assertEqual(len(areas), 1)
        self.assertEqual(tuple(areas[0][k] for k in
                         ('requestIndex', 'dwGoalParam1', 'nGoalParam2', 'nGoalParam3', 'szTraceText')),
                         ('6', '10012', '80043', '0', '[PathArea,离开朱仙镇,10012,300482]'))
        child, = [m[0] for m in CHILD.finditer(raw) if attrs(m[0])['nID'] == '20411']
        self.assertEqual(re.findall(rb'<vecRequestIndex v="([0-9]+)"/>', child), [b'6'])
        self.assertIn(20411, main.SCHOOL_PATHS[3])

    def test_original_circle_i32_radius_and_layer_match_production(self):
        raw = AREA_FILE.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), AREA_SHA256)
        row, = [ET.fromstring(m[0]).attrib for m in re.finditer(rb'<m_vecArea\s+[^<>]*/>', raw)
                if ET.fromstring(m[0]).attrib['AreaID'] == '80043']
        self.assertEqual(tuple(row[k] for k in ('InstanceID', 'AreaType', 'LRange',
                                               'LWidth', 'LHeight', 'AlignedLayer', 'EnableRH')),
                         ('300482', 'AREA_SHAPE_CIRCLE', '11000', '14979.120117', '1000', '0', 'false'))
        region, = RegionCatalog().regions(10012, 80043)
        self.assertEqual(region['raw'], row)
        self.assertEqual(region['radius'], int(float(row['LRange'])))
        self.assertTrue(-2**31 <= region['radius'] < 2**31)
        target, = main.SCHOOL_TARGETS[20411]
        self.assertEqual(tuple(target[k] for k in ('index', 'kind', 'target', 'second', 'layer')),
                         (6, 'QRT_ENTER_AREA', 10012, 80043, 0))
        self.assertEqual(target['region'], EXPECTED_REGION)
        self.assertNotIn('half_x', target['region'])
        self.assertNotIn('half_y', target['region'])

    def test_circle_boundaries_through_official_poll_and_store(self):
        for name, position, accepted in BOUNDARY_CASES:
            with self.subTest(case=name):
                self.assertEqual(contains_row(EXPECTED_REGION, position), accepted)
                result = poll(position)
                self.assertTrue(result['sample_boundary_accepted'], result)
                self.assertEqual(result['advanced'], int(accepted), result)
                self.assertEqual(result['save_unchanged'], not accepted, result)
                self.assertTrue(result['persisted'], result)
                self.assertTrue(result['rewards_unchanged'], result)
                self.assertEqual(result['opcodes'].count(quest.EVENT_NOTIFY), int(accepted), result)
                self.assertNotIn(quest.EVENT_NOTIFY, result['duplicate_opcodes'], result)

    def test_wrong_map_or_layer_rejects_circle_center(self):
        for fields in (dict(map_id=10010), dict(layer=1)):
            with self.subTest(fields=fields):
                result = poll((144198, 159364, 3914), **fields)
                self.assertTrue(result['sample_boundary_accepted'], result)
                self.assertEqual(result['advanced'], 0, result)
                self.assertTrue(result['save_unchanged'], result)
                self.assertTrue(result['persisted'], result)
                self.assertTrue(result['rewards_unchanged'], result)
                self.assertNotIn(quest.EVENT_NOTIFY, result['opcodes'], result)
                self.assertNotIn(quest.EVENT_NOTIFY, result['duplicate_opcodes'], result)


if __name__ == '__main__':
    unittest.main()
