"""第九轮：审查 type247、type94 与家园礼盒的权威成就链。"""
import json
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class AchievementNinthAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads((ROOT / 'static/achievements/catalog.json').read_bytes())
        cls.requirements = cls.catalog['requirements']
        cls.definitions = cls.catalog['definitions']

    def test_catalog_targets_are_original_and_distinct(self):
        self.assertEqual((self.requirements['726']['eAchvReqType'],
                          self.requirements['726']['strDesc']), (94, '领取盟会俸禄'))
        self.assertEqual((self.requirements['1669']['eAchvReqType'],
                          self.requirements['1669']['iAchvReqParam1']), (5, 530501))
        self.assertEqual((self.requirements['1670']['eAchvReqType'],
                          self.requirements['1670']['iAchvReqParam1']), (5, 530502))
        self.assertEqual((self.requirements['4250']['eAchvReqType'],
                          self.requirements['4251']['eAchvReqType']), (260, 9))
        self.assertFalse(any(str(rid) in row for rid in (4250, 4251)
                             for row in self.definitions.values()))

    def test_type247_has_no_sailing_building_projection(self):
        rows = [row for row in self.requirements.values() if row['eAchvReqType'] == 247]
        self.assertTrue(rows)
        self.assertTrue(all(1000 <= row['iAchvReqParam1'] <= 1100 for row in rows))
        from achievement_progress import Conditions
        from native_purchase_store import State

        state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        requirement = next(row for row in rows if row['dwAchvReqId'] == 10112)
        self.assertIsNone(Conditions(state, dict(career=5, level=150)).value(requirement))
        state.achievements = dict(completed={}, counters={'10112': 2}, claimed_levels={}, titles={},
                                  selected_titles=[0] * 8, mail={}, experience_receipts={},
                                  last_login_day=0, login_days=0)
        self.assertEqual(Conditions(state, dict(career=5, level=150)).value(requirement), 2)

    def test_type94_has_only_family_salary_event_and_no_alliance_salary_authority(self):
        social = (ROOT / 'native_social.py').read_text(encoding='utf-8')
        start = social.index('    def claim_salary(self):')
        end = social.index('    def maintain_family(', start)
        claim = social[start:end]
        events = (ROOT / 'achievement_events.py').read_text(encoding='utf-8')
        self.assertIn('family_for(self.actor)', claim)
        self.assertIn('record(proposed, 77)', claim)
        self.assertNotIn('alliance', claim.lower())
        self.assertIn('for kind in (77, 157):', events)
        self.assertNotIn('event_requirements().get(94', events)
        self.assertNotIn('record(proposed, 94', events)

    def test_home_boxes_have_committed_source_use_but_missing_random_pools_remain_explicit(self):
        item_rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        self.assertEqual(item_rows['530501']['other_effect'], 'LuaActorUseRandomBox(4250)')
        self.assertEqual(item_rows['530502']['other_effect'], 'LuaActorUseRandomBox(4251)')
        fixed = json.loads((ROOT / 'static/gifts/fixed_gift_catalog.json').read_bytes())
        self.assertEqual(fixed['unsupported']['530501']['reason'], 'script_requires_server_logic')
        self.assertEqual(fixed['unsupported']['530502']['reason'], 'script_requires_server_logic')
        self.assertNotIn('4250', fixed['items'])
        self.assertNotIn('4251', fixed['items'])
        events = (ROOT / 'achievement_events.py').read_text(encoding='utf-8')
        gifts = (ROOT / 'native_gifts.py').read_text(encoding='utf-8')
        self.assertIn("if not key.startswith('gift.')", events)
        self.assertIn("match = re.match(r'use[.]([0-9]+)[.]', lines[0]['product_id'])", events)
        self.assertIn("proposed.receipts[token]", gifts)
        self.assertIn("self.emit('gift_opened'", gifts)

    def test_achievement_completion_and_level_claim_are_transactional(self):
        achievements = (ROOT / 'native_achievements.py').read_text(encoding='utf-8')
        self.assertIn("ensure(draft)['completed']", achievements)
        self.assertIn('store._commit(draft)', achievements)
        self.assertIn("grant(store, draft, rewards, f'level.", achievements)
        self.assertIn("ensure(draft)['claimed_levels']", achievements)


if __name__ == '__main__':
    unittest.main()
