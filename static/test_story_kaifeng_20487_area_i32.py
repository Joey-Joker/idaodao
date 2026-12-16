"""20487原整数圆半径；正式TerrainBridge/poll与独占临时Store。"""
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
from static import audit_story_wudu_shendao_objective_source as probe
from static.audit_story_career_modern_bridge import CHILD, HEADER, REQUEST_HEADER, attrs


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'tmp/story_kaifeng_remaining_20487_20488_20456'
PARENT_OFFSET, PARENT_END = 1665145291, 1665161029
PARENT_SHA256 = '983f8e6dfebcd8e6eb13f1bdc46529e407c10a56f70057d002a79ae6851b104e'
AREA_FILE = ROOT / 'static/identity/fishing_regions/map10012_AreaCfg.xml_54691773.bin'
AREA_SHA256 = 'bcf96121daefeea061e32d63e856c3f5b8c1ffa80aed0b4eab56eb918f615994'
REGION = dict(x=252973, y=33186, z=4012, layer=0, shape='AREA_SHAPE_CIRCLE', radius=3414)
EXTERIOR = (256387.25, 33186, 4012)
OTHER_REJECTIONS = (
    ('negative_x_fraction', (249558.75, 33186, 4012)),
    ('positive_y_fraction', (252973, 36600.25, 4012)),
    ('negative_y_fraction', (252973, 29771.75, 4012)),
    ('positive_x_circumference', (256387, 33186, 4012)),
    ('negative_x_circumference', (249559, 33186, 4012)),
    ('positive_y_circumference', (252973, 36600, 4012)),
    ('negative_y_circumference', (252973, 29772, 4012)),
)


def poll(position, **fields):
    (WORK / 'tmp').mkdir(parents=True, exist_ok=True)
    with patch.object(probe, 'ROOT', WORK):
        return probe.area_poll_probe(20487, 1, position, route=3, **fields)


class Kaifeng20487AreaI32Tests(unittest.TestCase):
    def assert_result(self, result, accepted):
        self.assertTrue(result['sample_boundary_accepted'], result)
        self.assertEqual(result['advanced'], int(accepted), result)
        self.assertEqual(result['save_unchanged'], not accepted, result)
        self.assertTrue(result['persisted'], result)
        self.assertTrue(result['rewards_unchanged'], result)
        self.assertEqual(result['opcodes'].count(quest.EVENT_NOTIFY), int(accepted), result)
        self.assertNotIn(quest.EVENT_NOTIFY, result['duplicate_opcodes'], result)

    def test_original_binding_i32_radius_layer_and_single_instance(self):
        with (ROOT.parent / 'server_build/out/tablebin_decomp.bin').open('rb') as stream:
            stream.seek(PARENT_OFFSET)
            raw = stream.read(PARENT_END - PARENT_OFFSET)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), PARENT_SHA256)
        parent = attrs(HEADER.match(raw)[0])
        self.assertEqual((parent['dwQuestID'], parent['dwGroupID']), ('19821', '663'))
        child, = [m[0] for m in CHILD.finditer(raw) if attrs(m[0])['nID'] == '20487']
        self.assertEqual(re.findall(rb'<vecRequestIndex v="([0-9]+)"/>', child), [b'1'])
        req, = [attrs(m[0]) for m in REQUEST_HEADER.finditer(raw) if attrs(m[0])['requestIndex'] == '1']
        self.assertEqual(tuple(req[k] for k in ('enumGoal', 'dwGoalParam1', 'nGoalParam2', 'szTraceText')),
                         ('QRT_ENTER_AREA', '10012', '80015', '[PathArea,百鸟林,10012,300016]'))
        area = AREA_FILE.read_bytes()
        self.assertEqual(hashlib.sha256(area).hexdigest(), AREA_SHA256)
        row, = [ET.fromstring(m[0]).attrib for m in re.finditer(rb'<m_vecArea\s+[^<>]*/>', area)
                if ET.fromstring(m[0]).attrib['AreaID'] == '80015']
        self.assertEqual(tuple(row[k] for k in ('InstanceID', 'LRange', 'LWidth', 'LHeight', 'AlignedLayer', 'EnableRH')),
                         ('300016', '3414.602539', '13000', '400', '0', 'false'))
        normalized, = RegionCatalog().regions(10012, 80015)
        self.assertEqual(normalized['raw'], row)
        self.assertEqual(normalized['radius'], int(float(row['LRange'])))
        target, = main.SCHOOL_TARGETS[20487]
        self.assertEqual((target['index'], target['target'], target['second'], target['layer']), (1, 10012, 80015, 0))
        self.assertEqual(target['region'], REGION)
        self.assertIn(20487, main.SCHOOL_PATHS[3])

    def test_fractional_exterior_does_not_advance(self):
        self.assertFalse(contains_row(REGION, EXTERIOR))
        self.assert_result(poll(EXTERIOR), False)

    def test_other_axes_circumferences_and_fractional_exteriors_reject(self):
        for name, position in OTHER_REJECTIONS:
            with self.subTest(case=name):
                self.assertFalse(contains_row(REGION, position))
                self.assert_result(poll(position), False)

    def test_interiors_advance_once_and_persist(self):
        for position in ((256386.75, 33186, 4012), (252973, 29772.25, 4012)):
            with self.subTest(position=position):
                self.assertTrue(contains_row(REGION, position))
                self.assert_result(poll(position), True)

    def test_wrong_map_or_layer_cannot_advance(self):
        for fields in (dict(map_id=10010), dict(layer=1)):
            with self.subTest(fields=fields):
                self.assert_result(poll((252973, 33186, 4012), **fields), False)

    def test_candidate_only_changes_target_radius(self):
        current = json.loads((ROOT / 'static/story_jiangnan.json').read_bytes())['20487']['targets']
        expected = copy.deepcopy(current)
        expected[0]['region']['radius'] = 3414
        self.assertEqual(main.SCHOOL_TARGETS[20487], expected)


if __name__ == '__main__':
    unittest.main()
