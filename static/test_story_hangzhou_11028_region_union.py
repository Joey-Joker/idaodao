"""11028原四子区；真实TerrainBridge接收、school_poll与隔离Store。"""
import hashlib
from pathlib import Path
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import quest_protocol as quest
import story_opening as main
from identity_fishing_regions import RegionCatalog, contains_row
from static import audit_story_wudu_shendao_objective_source as area_probe
from static.audit_story_career_modern_bridge import CHILD, REQUEST_HEADER, attrs


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'tmp/story_hangzhou_11028_region_union'
AREA_FILE = ROOT / 'static/identity/fishing_regions/map10010_AreaCfg.xml_225975752.bin'
AREA_SHA256 = 'ee112724b956aac33fe4b73fa9015d784a622d635e8c68dfebd74b7ace865391'
QUEST_OFFSET, QUEST_END = 593843146, 593860915
QUEST_SHA256 = 'ba3e6b5079f1806e2a466b18e374160ac806f7b8f5db0191624d3c8743a89792'


def poll(position, **fields):
    # 复用既有检查点夹具；Store只写本路目录，不宣称前置剧情已回放。
    (WORK / 'tmp').mkdir(parents=True, exist_ok=True)
    with patch.object(area_probe, 'ROOT', WORK):
        return area_probe.area_poll_probe(11028, 0, position, route=3, **fields)


class Hangzhou11028RegionUnionTests(unittest.TestCase):
    def assert_result(self, result, accepted):
        self.assertTrue(result['sample_boundary_accepted'], result)
        self.assertEqual(result['before_bits'], 0, result)
        self.assertEqual(result['after_bits'], int(accepted), result)
        self.assertEqual(result['advanced'], int(accepted), result)
        self.assertEqual(result['save_unchanged'], not accepted, result)
        self.assertTrue(result['persisted'], result)
        self.assertTrue(result['rewards_unchanged'], result)
        self.assertEqual(result['opcodes'], [quest.EVENT_NOTIFY] if accepted else [], result)
        self.assertEqual(result['duplicate_opcodes'], [], result)

    def test_original_parent_request_and_child_binding(self):
        with (ROOT.parent / 'server_build/out/tablebin_decomp.bin').open('rb') as stream:
            stream.seek(QUEST_OFFSET)
            raw = stream.read(QUEST_END - QUEST_OFFSET)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), QUEST_SHA256)
        request = attrs(next(REQUEST_HEADER.finditer(raw))[0])
        self.assertEqual(tuple(request[k] for k in ('requestIndex', 'enumGoal', 'dwGoalParam1',
                                                    'nGoalParam2', 'nGoalParam3', 'nGoalParam4',
                                                    'nGoalParam5', 'szTraceText')),
                         ('0', 'QRT_ENTER_AREA', '10010', '80073', '0', '0', '',
                          '[PathArea,百里荡,10010,300111]'))
        child = next(m[0] for m in CHILD.finditer(raw) if m[0].startswith(b'<vecQiaoduan nID="11028"'))
        self.assertIn(b'<vecRequestIndex v="0"/>', child)
        self.assertEqual(main.SHARED_STAGES['10815']['children'], [11028, 11029, 11030, 11031])
        target, = main.SCHOOL_TARGETS[11028]
        self.assertEqual((main.SCHOOL_MAPS[11028], target['index'], target['kind'],
                          target['target'], target['second'], target['instance'], target['layer']),
                         (10010, 0, 'QRT_ENTER_AREA', 10010, 80073, 300111, 0))

    def test_retained_original_rows_and_catalog_are_exact(self):
        raw = AREA_FILE.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), AREA_SHA256)
        rows = [n.attrib for n in ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
                .findall('./m_vecArea/m_vecArea') if n.attrib['AreaID'] == '80073']
        catalog = RegionCatalog().regions(10010, 80073)
        self.assertEqual([r['InstanceID'] for r in rows], ['300111', '300117', '300118', '300119'])
        self.assertEqual([r['raw'] for r in catalog], rows)
        self.assertEqual({r['AlignedLayer'] for r in rows}, {'0'})
        self.assertEqual({r['AreaType'] for r in rows}, {'AREA_SHAPE_CIRCLE'})
        self.assertEqual([r['radius'] for r in catalog], [2874, 3278, 2874, 2089])

    def test_all_four_original_centers_advance_once_and_persist(self):
        for row in RegionCatalog().regions(10010, 80073):
            with self.subTest(instance=row['instance_id']):
                self.assert_result(poll((row['x'], row['y'], row['z'])), True)

    def test_exposed_original_integer_circle_boundaries(self):
        directions = {300111: (0, -1), 300117: (-1, 0), 300118: (0, -1), 300119: (1, 0)}
        catalog = RegionCatalog()
        for row in catalog.regions(10010, 80073):
            dx, dy = directions[row['instance_id']]
            for offset, accepted in ((-0.25, True), (0, False), (0.25, False)):
                position = (row['x'] + dx * (row['radius'] + offset),
                            row['y'] + dy * (row['radius'] + offset), row['z'])
                with self.subTest(instance=row['instance_id'], offset=offset):
                    self.assertEqual(catalog.contains(10010, 80073, position, layer=0), accepted)
                    self.assert_result(poll(position), accepted)

    def test_wrong_map_layer_and_union_envelope_do_not_advance(self):
        rows = RegionCatalog().regions(10010, 80073)
        for row in rows:
            for fields in (dict(map_id=10011), dict(layer=1)):
                with self.subTest(instance=row['instance_id'], fields=fields):
                    self.assert_result(poll((row['x'], row['y'], row['z']), **fields), False)
        # 四个原圆的包围盒角落不属于union，不能按总包围框放宽。
        self.assert_result(poll((208071, 253233, 11044)), False)

    def test_xml_fractional_radius_is_not_a_new_acceptance_band(self):
        position = (222112, 256107 - 2874.125, 11044)
        legacy = dict(shape='AREA_SHAPE_CIRCLE', x=222112, y=256107, radius=2874.273193)
        self.assertTrue(contains_row(legacy, position))
        self.assertFalse(RegionCatalog().contains(10010, 80073, position, layer=0))
        self.assert_result(poll(position), False)


if __name__ == '__main__':
    unittest.main()
