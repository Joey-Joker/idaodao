"""丐帮开场原区域整数半径；真实采样入口与隔离Store。"""
import hashlib
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

import quest_protocol as quest
import story_opening as main
from identity_fishing_regions import RegionCatalog, contains_row
from static.audit_story_wudu_shendao_objective_source import area_poll_probe


ROOT = Path(__file__).resolve().parents[1]
AREAS = ((28871, 0), (28875, 2), (28891, 0), (28822, 0),
         (29983, 0), (28824, 0), (28895, 0), (28897, 0))


class GaibangAreaScalarTests(unittest.TestCase):
    def test_original_area_bytes_and_integer_radius(self):
        raw = (ROOT / "static/identity/fishing_regions/map10003_AreaCfg.xml_26756017.bin").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "0870400ec30b59a727c6ca20a70382146624beaf9b7f0acbc1e023c83ee8efab")
        rows = [r.attrib for r in ET.fromstring(raw.replace(b"[XlsProp]", b"XlsProp")).findall("./m_vecArea/m_vecArea")]
        catalog = RegionCatalog()
        for qid, index in AREAS:
            target, = (t for t in main.SCHOOL_TARGETS[qid] if t["index"] == index)
            row, = (r for r in rows if r["AreaID"] == str(target["second"]))
            retained, = catalog.regions(target["target"], target["second"])
            with self.subTest(quest=qid):
                self.assertEqual((target["target"], target["layer"], row["AlignedLayer"]), (10003, 0, "0"))
                self.assertEqual(retained["raw"], row)
                self.assertEqual(retained["radius"], int(float(row["LRange"])))
                self.assertEqual(target["region"], dict(shape="AREA_SHAPE_CIRCLE",
                                 x=int(row["PosX"]), y=int(row["PosY"]), radius=retained["radius"]))

    def test_circle_circumference_and_fractional_exterior_do_not_persist(self):
        catalog = RegionCatalog()
        for qid, index in AREAS:
            target, = (t for t in main.SCHOOL_TARGETS[qid] if t["index"] == index)
            region, = catalog.regions(target["target"], target["second"])
            for delta in (0, .1, 1):
                position = (region["x"] + region["radius"] + delta, region["y"], region["z"])
                with self.subTest(quest=qid, delta=delta):
                    self.assertFalse(contains_row(region, position))
                    result = area_poll_probe(qid, index, position)
                    self.assertEqual(result["advanced"], 0, result)
                    self.assertTrue(result["save_unchanged"])
                    self.assertTrue(result["persisted"])
                    self.assertTrue(result["rewards_unchanged"])

    def test_interior_persists_once_without_reward(self):
        catalog = RegionCatalog()
        for qid, index in AREAS:
            target, = (t for t in main.SCHOOL_TARGETS[qid] if t["index"] == index)
            region, = catalog.regions(target["target"], target["second"])
            with self.subTest(quest=qid):
                result = area_poll_probe(qid, index, (region["x"] + region["radius"] - .25, region["y"], region["z"]))
                self.assertEqual(result["advanced"], 1)
                self.assertIn(quest.EVENT_NOTIFY, result["opcodes"])
                self.assertNotIn(quest.EVENT_NOTIFY, result["duplicate_opcodes"])
                self.assertTrue(result["persisted"])
                self.assertTrue(result["rewards_unchanged"])

    def test_wrong_layer_or_map_rejects_interior(self):
        catalog = RegionCatalog()
        for qid, index in AREAS:
            target, = (t for t in main.SCHOOL_TARGETS[qid] if t["index"] == index)
            region, = catalog.regions(target["target"], target["second"])
            for fields in (dict(layer=1), dict(map_id=10010)):
                with self.subTest(quest=qid, fields=fields):
                    result = area_poll_probe(qid, index, (region["x"], region["y"], region["z"]), **fields)
                    self.assertEqual(result["advanced"], 0)
                    self.assertTrue(result["save_unchanged"])
                    self.assertTrue(result["rewards_unchanged"])


if __name__ == "__main__":
    unittest.main()
