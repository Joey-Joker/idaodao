"""校验节点原表、品质、词缀候选及独立目录候选的字段保真性。"""
import json
import unittest
from pathlib import Path

from static.yulingong import build_catalog as builder


ROOT = Path(__file__).resolve().parents[2]
SOURCE = json.loads((ROOT / "tmp/yulingong_tables.json").read_text(encoding="utf8"))
CANDIDATE = json.loads((Path(__file__).with_name("runtime_candidate_node_affix_20261127.json")).read_text(encoding="utf8"))
CURRENT = json.loads((Path(__file__).with_name("runtime.json")).read_text(encoding="utf8"))


def table_rows(table_class):
    return [table for table in SOURCE if table["table_class"] == table_class]


def complete_table(table_class, required_ids):
    candidates = []
    for table in table_rows(table_class):
        rows = {row["attr"]["Id"]: row["attr"] for row in table["rows"]}
        if required_ids.issubset(rows):
            candidates.append(rows)
    if not candidates:
        raise AssertionError(f"原表缺少完整 {table_class} 候选")
    expected = {key: candidates[0][key] for key in required_ids}
    for rows in candidates[1:]:
        if {key: rows[key] for key in required_ids} != expected:
            raise AssertionError(f"{table_class} 的完整候选在被引用记录上不一致")
    return expected


class YulingongNodeAffixCatalogTests(unittest.TestCase):
    def test_runtime_and_candidate_preserve_every_original_node_column(self):
        source_table, = table_rows("YulingongMapNodeTable")
        expected = {row["attr"]["Id"]: row["attr"] for row in source_table["rows"]}
        self.assertEqual(len(expected), 398)
        self.assertEqual(CURRENT["node_catalog"], expected)
        self.assertEqual(CANDIDATE["node_catalog"], expected)

    def test_candidate_preserves_quality_affixnum_and_all_candidate_weights(self):
        quality_tables = table_rows("YulingongMapQualityTable")
        self.assertEqual(len(quality_tables), 2)
        expected_quality = {row["attr"]["Id"]: row["attr"]
                            for row in quality_tables[0]["rows"]}
        for table in quality_tables[1:]:
            self.assertEqual({row["attr"]["Id"]: row["attr"]
                              for row in table["rows"]}, expected_quality)
        self.assertEqual(CANDIDATE["node_qualities"], expected_quality)
        self.assertEqual(
            {key: CANDIDATE["node_qualities"][key]["AffixNum"]
             for key in sorted(CANDIDATE["node_qualities"], key=int)},
            {"1": "0", "2": "1", "3": "2;3",
             "4": "4;5", "5": "6"},
        )

        node_rows = next(iter(table_rows("YulingongMapNodeTable")))["rows"]
        group_ids = {row["attr"]["AffixGroupId"] for row in node_rows
                     if row["attr"].get("AffixGroupId")}
        groups = complete_table("YulingongMapAffixGroupTable", group_ids)
        actual_groups = CANDIDATE["affix_catalog"]["groups"]
        self.assertEqual(set(actual_groups), group_ids)
        affix_ids = set()
        for group_id, source in groups.items():
            actual = actual_groups[group_id]
            self.assertEqual({key: value for key, value in actual.items()
                              if key != "weighted_affixes"}, source)
            ids = [value.strip() for value in source["AffixId"].split(";") if value.strip()]
            weights = [int(value.strip()) for value in source["AffixWeight"].split(";")
                       if value.strip()]
            self.assertEqual(actual["weighted_affixes"],
                             [{"affix_id": affix_id, "weight": weight}
                              for affix_id, weight in zip(ids, weights)])
            self.assertEqual(len(ids), len(weights))
            affix_ids.update(ids)

        definitions = complete_table("YulingongMapAffixTable", affix_ids)
        self.assertEqual(CANDIDATE["affix_catalog"]["definitions"], definitions)

    def test_node_catalog_helper_copies_source_rows_and_rejects_duplicate_ids(self):
        rows = [{"Id": "1", "AffixGroupId": "220101",
                 "AffixNumWeight": "65;30;5", "extra": "保留"}]
        self.assertEqual(builder.node_catalog_rows(rows), {"1": rows[0]})
        with self.assertRaisesRegex(ValueError, "重复 Id"):
            builder.node_catalog_rows(rows + [dict(rows[0])])


if __name__ == "__main__":
    unittest.main()
