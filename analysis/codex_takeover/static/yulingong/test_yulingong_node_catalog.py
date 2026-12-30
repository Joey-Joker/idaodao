"""节点次数和品质配置必须保留原表字段，不能由坐标代替。"""
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class YulingongNodeCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = json.loads((ROOT / "tmp/yulingong_tables.json").read_text("utf8"))
        cls.catalog = json.loads(Path(__file__).with_name("runtime.json").read_text("utf8"))

    def test_all_398_node_limits_match_the_original_table(self):
        table = next(row for row in self.source
                     if row["table_class"] == "YulingongMapNodeTable")
        expected = {row["attr"]["Id"]: row["attr"]["Cnt"] for row in table["rows"]}
        actual = {node_id: node.get("Cnt")
                  for node_id, node in self.catalog["node_catalog"].items()}
        self.assertEqual(len(expected), 398)
        self.assertEqual(actual, expected)
        self.assertEqual((actual["1"], actual["21"], actual["3502"]), ("0", "3", "0"))

    def test_quality_rows_preserve_both_identical_source_candidates(self):
        tables = [row for row in self.source
                  if row["table_class"] == "YulingongMapQualityTable"]
        self.assertEqual(len(tables), 2)
        for table in tables:
            expected = {row["attr"]["Id"]: row["attr"] for row in table["rows"]}
            self.assertEqual(self.catalog.get("node_qualities"), expected)
        self.assertEqual(self.catalog["node_qualities"]["1"]["AffixNum"], "0")
        self.assertEqual(self.catalog["node_qualities"]["5"]["AffixNum"], "6")


if __name__ == "__main__":
    unittest.main()
