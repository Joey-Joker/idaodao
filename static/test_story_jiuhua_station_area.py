"""主线九华驿站12630：原矩形轴向及整数边界，隔离Store。"""
import hashlib
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

import quest_protocol as quest
import story_opening as main
from identity_fishing_regions import RegionCatalog
from static.audit_story_wudu_shendao_objective_source import area_poll_probe


ROOT = Path(__file__).resolve().parents[1]


class JiuhuaStationAreaTests(unittest.TestCase):
    def test_original_rectangle_axes_and_integer_dimensions(self):
        raw = (ROOT / "static/identity/fishing_regions/map10001_AreaCfg.xml_320183108.bin").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "5618eb3619dec96903744e67ac06e159ba287f0d9b8cf82b2a6420768d67ac5b")
        row, = (n.attrib for n in ET.fromstring(raw.replace(b"[XlsProp]", b"XlsProp")).findall("./m_vecArea/m_vecArea")
                if n.attrib["AreaID"] == "80027")
        self.assertEqual((row["InstanceID"], row["LHeight"], row["LWidth"], row["AlignedLayer"]),
                         ("300048", "3080.648438", "2352.663574", "0"))
        region, = RegionCatalog().regions(10001, 80027)
        self.assertEqual(region["raw"], row)
        target, = main.SCHOOL_TARGETS[12630]
        self.assertEqual((target["target"], target["second"], target["layer"]), (10001, 80027, 0))
        self.assertEqual(target["region"], dict(shape="AREA_SHAPE_RECTANGLE", x=291347, y=279232,
                                              half_x=int(float(row["LHeight"])), half_y=int(float(row["LWidth"]))))

    def test_axis_directions_edges_and_fractional_exterior_persist_correctly(self):
        for dx, dy, accepted in ((2700, 0, True), (0, 2700, False),
                                 (3080, 0, True), (-3080, 0, True),
                                 (0, 2352, True), (0, -2352, True),
                                 (3080.25, 0, False), (0, 2352.25, False)):
            with self.subTest(dx=dx, dy=dy):
                result = area_poll_probe(12630, 0, (291347 + dx, 279232 + dy, 18763), route=3)
                self.assertEqual(result["advanced"], int(accepted), result)
                self.assertEqual(result["save_unchanged"], not accepted)
                self.assertTrue(result["persisted"])
                self.assertTrue(result["rewards_unchanged"])
                self.assertEqual(quest.EVENT_NOTIFY in result["opcodes"], accepted)
                self.assertNotIn(quest.EVENT_NOTIFY, result["duplicate_opcodes"])

    def test_wrong_map_and_layer_cannot_advance(self):
        for fields in (dict(map_id=10003), dict(layer=1)):
            with self.subTest(fields=fields):
                result = area_poll_probe(12630, 0, (291347, 279232, 18763), route=3, **fields)
                self.assertEqual(result["advanced"], 0)
                self.assertTrue(result["save_unchanged"])
                self.assertTrue(result["persisted"])
                self.assertTrue(result["rewards_unchanged"])


if __name__ == "__main__":
    unittest.main()
