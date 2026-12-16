"""少林当前合同的来源、证据链接和三昧零扣血验证范围。"""
from pathlib import Path
import hashlib,json,unittest

ROOT=Path(__file__).resolve().parents[2]


class ShaolinFeatureMatrixStatusTests(unittest.TestCase):
 def setUp(self):
  self.matrix=json.loads((ROOT/'static/skill_semantics/shaolin_full_feature_matrix.json').read_text('utf8'))
  self.reference=self.matrix['description_contract']
  self.contract=json.loads((ROOT/self.reference['path']).read_text('utf8'))
  self.features={row['feature']:row for row in self.matrix['features']}
 def test_current_contract_sources_are_stable_and_hashes_match(self):
  self.assertEqual(self.reference['date'],'2026-12-02')
  self.assertTrue(self.contract['validation']['passed'])
  self.assertTrue(self.contract['validation']['source_stable'])
  self.assertFalse(self.contract['source_changes'])
  self.assertEqual(self.contract['source_before'],self.contract['source_after'])
  self.assertEqual(self.reference['sha256'],hashlib.sha256((ROOT/self.reference['path']).read_bytes()).hexdigest())
  current_changes={path for path,digest in self.contract['source_after'].items()
   if digest!=hashlib.sha256((ROOT/path).read_bytes()).hexdigest()}
  self.assertEqual(set(self.matrix['recorded_evidence']['source_changes_since_run']),current_changes)
  self.assertIn('native_career_phase_bridge.py',self.contract['source_after'])
  for path,stamp in self.matrix['sources'].items():
   self.assertEqual(stamp['sha256'],hashlib.sha256((ROOT/path).read_bytes()).hexdigest(),path)
 def test_all_current_entry_tests_are_linked_without_changing_historical_contract(self):
  old=json.loads((ROOT/'static/skill_semantics/shaolin_description_contract_20261122.json').read_text('utf8'))
  self.assertEqual((old['date'],old['validation']['tests']),('2026-11-22',263))
  recorded=set(self.contract['validation']['unique_test_ids'])
  self.assertEqual(len(recorded),self.contract['validation']['tests'])
  linked={test for row in self.features.values()for field in('rule_tests','production_tests','related_tests')for test in row[field]}
  expected={test for test in recorded if test.startswith((
   'static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.',
   'static.skill_semantics.test_shaolin_description_contract.ShaolinAreaTests.',
   'static.skill_semantics.test_shaolin_description_contract.ShaolinSharedKnockbackTests.'))}
  superseded=self.matrix['recorded_evidence']['contract_superseded']
  self.assertEqual(len(superseded),1)
  for old_test,replacement in superseded.items():
   self.assertNotIn(old_test,recorded);self.assertIn(replacement['replacement_test'],recorded)
   self.assertEqual((replacement['previous_cd_reduction_ms'],replacement['current_cd_reduction_ms']),(2000,5000))
   self.assertNotIn(old_test,linked);self.assertIn(replacement['replacement_test'],linked)
  expected-=set(superseded)
  self.assertTrue(expected<=linked)
  self.assertEqual(self.matrix['original_literal_values']['wusheng_wuqu_cd_ms'],5000)
  self.assertEqual(self.matrix['recorded_evidence']['actual_entry_range_shared_tests'],len(expected))
  self.assertEqual(self.matrix['recorded_evidence']['tests'],self.contract['validation']['tests'])
 def test_basic_clipped_damage_evidence_does_not_claim_third_stage_production(self):
  basic=next(row for row in self.matrix['roots']if row['root_skill_id']==11001001)
  self.assertIn('第三段命中目标时，获得10点禅意',basic['description_original'])
  self.assertIn('仅命中怪物目标时',basic['description_original'])
  production='static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_basic_landed_npc_hit_reduces_bodhi_cooldown_when_hp_damage_is_clipped'
  rule='static.skill_semantics.test_shaolin_mechanics.ShaolinTests.test_basic_landed_hit_rewards_survive_zero_hp_damage'
  self.assertIn(production,self.features['basic.cd']['production_tests'])
  self.assertNotIn(production,self.features['basic.zen']['production_tests'])
  for feature in('basic.zen','basic.cd'):
   row=self.features[feature]
   self.assertIn(rule,row['related_tests'])
   self.assertFalse(row['live_validated'])
   self.assertTrue(any('rule-level evidence' in gap for gap in row['remaining_boundaries']))
  self.assertEqual(self.matrix['status'],'partial_offline_description_verified_with_open_boundaries')


if __name__=='__main__':unittest.main()
