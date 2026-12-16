import json
from pathlib import Path
import unittest
from fractions import Fraction

from cast_plans import plan_feique_entry,child_status_permits,original_active_role


class CastPlansTest(unittest.TestCase):
    def test_exact_threshold_and_buff_exemption_are_separate(self):
        self.assertFalse(plan_feique_entry(129,260).accepted)
        self.assertEqual(plan_feique_entry(129,260,(171502,)).error_message_id,25053)
        p=plan_feique_entry(130,260)
        self.assertTrue(p.accepted)
        self.assertEqual(p.custom0_cost,130)
        self.assertEqual(plan_feique_entry(130,260,(171502,)).custom0_cost,0)

    def test_no_invented_rounding_of_odd_maximum(self):
        self.assertFalse(plan_feique_entry(130,261).accepted)
        self.assertEqual(plan_feique_entry(131,261).custom0_cost,Fraction(261,2))

    def test_original_actions_match_full_runtime_atoms(self):
        source=Path(__file__).resolve().parents[1]/'cultivation/runtime_20261031_205835/events.jsonl'
        payload=next(json.loads(line)['payload']['snapshot'] for line in source.read_text(encoding='utf-8-sig').splitlines()
                     if json.loads(line).get('payload',{}).get('kind')=='advanced_skill_full')
        skill=next(row for row in payload['statements'] if row['id']==17104001)
        observed=[tuple(arg['value'] for arg in cell['arguments']) for frame in skill['functions']['LogicFunc']['frames']
                  for cell in frame['operations']]
        self.assertEqual([x.original_arguments() for x in plan_feique_entry(260,260).add_buffs],observed)

    def test_no_followup_without_native_marker(self):
        for sid in (17104101,17104201,17104301):
            self.assertFalse(child_status_permits(sid,()))
            self.assertTrue(child_status_permits(sid,(171041,)))
        for sid in (17111101,17111201,17111301,17111401):
            self.assertFalse(child_status_permits(sid,(171041,)))
            self.assertTrue(child_status_permits(sid,(171110,)))

    def test_passive_does_not_become_attack(self):
        self.assertEqual(original_active_role(17131101),'passive_not_active')
        self.assertEqual(original_active_role(17111001),'effect_sound_silhouette_no_attack_animation')
        with self.assertRaises(ValueError):child_status_permits(17104404,())

    def test_invalid_powers_fail_closed(self):
        for current,maximum in ((-1,260),(261,260),(0,0),(10.0,260)):
            with self.assertRaises(ValueError):plan_feique_entry(current,maximum)


if __name__=='__main__':unittest.main()
