"""只读审计 type212 战场事件的目录、成功持久化和成就投影边界。"""

import ast
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "static" / "achievements" / "catalog.json"


TARGETS = {
    200251: "掠夺战杀人",
    200261: "挑战杀人",
    200271: "合璧之战杀人",
    200272: "合璧之战杀人",
    250021: "争锋战杀人",
    700022: "孤鸿战令-王府战场累计击杀",
}


class AchievementType212BattlefieldAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
        cls.definitions = cls.catalog["definitions"]
        cls.requirements = cls.catalog["requirements"]
        cls.referenced = {
            int(row[f"dwAchvReqId{index}"])
            for row in cls.definitions.values()
            for index in range(1, 17)
            if row.get(f"dwAchvReqId{index}")
        }

    def test_referenced_type212_catalog_rows_are_distinct_from_the_mall_probe(self):
        rows = [
            row for row in self.requirements.values()
            if row["eAchvReqType"] == 212
        ]
        referenced = [row for row in rows if row["dwAchvReqId"] in self.referenced]
        self.assertEqual(len(rows), 553)
        self.assertEqual(len(referenced), 236)

        found = {
            row["iAchvReqParam1"]: row["strDesc"]
            for row in referenced
            if row["iAchvReqParam1"] in TARGETS
        }
        self.assertEqual(found, TARGETS)
        self.assertNotIn(50001, {row["iAchvReqParam1"] for row in referenced})

    def test_receiver_has_committed_pvp_storage_but_no_type212_projection(self):
        receiver = (ROOT / "native_player_combat_receiver.py").read_text(encoding="utf-8")
        self.assertIn("league.record_hit(proposed.social", receiver)
        self.assertIn("manor_battle.record_hit(proposed.social", receiver)
        self.assertIn("family_free_war_report.record_hit(proposed.social['free_war_stats']", receiver)
        self.assertIn("record_pvp_damage(proposed.social", receiver)
        self.assertNotIn("achievement_events", receiver)

        manor = (ROOT / "family_manor_battle.py").read_text(encoding="utf-8")
        free_war = (ROOT / "family_free_war_report.py").read_text(encoding="utf-8")
        league = (ROOT / "family_league.py").read_text(encoding="utf-8")
        self.assertIn("manor_combat", manor)
        self.assertIn("deaths", free_war)
        self.assertIn("def record_hit", league)

    def test_battlefield_modules_do_not_record_type212(self):
        hits = []
        for path in ROOT.glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or len(node.args) < 2:
                    continue
                function = node.func
                name = function.id if isinstance(function, ast.Name) else function.attr if isinstance(function, ast.Attribute) else None
                if name == "record" and isinstance(node.args[1], ast.Constant) and node.args[1].value == 212:
                    hits.append(path.name)
        battlefield = {"native_player_combat_receiver.py", "native_social.py",
                       "family_league.py", "family_manor_battle.py",
                       "family_free_war_report.py"}
        self.assertFalse(set(hits) & battlefield)


if __name__ == "__main__":
    unittest.main()
