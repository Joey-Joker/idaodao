"""天香矩阵证据门禁；只检查报告，不启动客户端或战斗全量回归。"""
import copy,json,unittest
from static.skill_semantics import build_tianxiang_feature_matrix as matrix

class TianxiangMatrixTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.data=matrix.build()
  cls.contract=json.loads((matrix.ROOT/matrix.CONTRACT).read_text('utf8'))
  cls.regression=json.loads((matrix.ROOT/matrix.REGRESSION).read_text('utf8'))
 def test_every_effect_has_one_evidence_scope_and_original_text_is_preserved(self):
  data=self.data;features=data['features']
  self.assertEqual((data['root_count'],data['current_form_count'],data['feature_count']),(22,18,76))
  self.assertEqual(len({r['feature']for r in features}),76)
  self.assertEqual(data['runtime_verified_feature_count']+data['partial_feature_count'],76)
  roots={r['root']:r for r in self.contract['roots']}
  for row in data['roots']:
   self.assertEqual(row['description_original'],roots[row['root_skill_id']]['original_description'])
  for row in features:
   self.assertTrue(row['production_tests']if row['runtime_verified']else row['partial_evidence_scope'])
   self.assertTrue(row['remaining_boundaries']);self.assertFalse(row['client_validated'])
   if row['current_source_verified']:
    self.assertTrue(row['runtime_verified'])
    self.assertIn(row['evidence_status'],('current_hash_gated_incremental_actual_entry_verified','current_full_regression_actual_entry_verified'))
  forms={row['knack_id']:row for row in data['forms']}
  qisha=forms[46303]
  self.assertEqual(qisha['physical_decorator_ids'],[12104301])
  self.assertEqual(qisha['description_original'],'七杀：对非玩家目标伤害提升50%')
  self.assertEqual(qisha['short_description_original'],'调息时间减少2秒')
  self.assertEqual(qisha['description_source'],matrix.KNACK_DESCRIPTIONS+'#rows[12104301].tail.tips')
  self.assertEqual(data['description_literals']['blood_qisha_nonplayer_damage_multiplier'],1.5)
  self.assertEqual(data['description_literals']['blood_qisha_cd_reduction_ms'],0)
  self.assertEqual(data['description_literals']['blood_base_cd_ms'],6000)
  self.assertEqual(data['description_literals']['burst_qisha_nonplayer_damage_multiplier'],3)
  self.assertEqual(data['description_literals']['mark_qisha_nonplayer_damage_multiplier'],1.3)
  self.assertEqual(data['description_literals']['qisha_range_add_cm'],0)
  for knack,physical,tip in((46103,12110301,'七杀：对非玩家目标伤害提升200%'),(46903,12114101,'七杀：对非玩家目标伤害提升30%')):
   self.assertEqual(forms[knack]['physical_decorator_ids'],[physical])
   self.assertEqual(forms[knack]['description_original'],tip)
   self.assertNotIn(knack,matrix.DESCRIPTION_REPAIRS)
   self.assertIsNone(forms[knack]['description_review'])
   self.assertEqual(set(forms[knack]['required_current_test_ids']),set((*matrix.QISHA_DAMAGE_RULE_TESTS,*matrix.QISHA_DAMAGE_ENTRY_TESTS[knack])))
  for knack in matrix.DESCRIPTION_REPAIRS:
   self.assertFalse(forms[knack]['runtime_verified'],knack)
   self.assertTrue(forms[knack]['description_review'],knack)
 def test_seventy_rule_tests_are_not_counted_as_actual_production(self):
  rules={t for row in self.data['features']for t in row['rule_tests']}
  self.assertEqual(len(rules),70)
  for row in self.data['features']:
   self.assertFalse(any('.test_tianxiang_mechanics.'in t for t in row['production_tests']))
  rows={r['feature']:r for r in self.data['features']}
  for feature in('blood.elite','rain.refresh','knack.46302','knack.46904'):
   self.assertFalse(rows[feature]['runtime_verified'],feature)
  self.assertTrue(rows['mark.spin_cd']['runtime_verified'])
  self.assertTrue(rows['blood.mark_cd']['runtime_verified'])
 def test_historical_and_incremental_records_are_distinct_and_never_claim_current(self):
  data=self.data
  self.assertEqual(data['recorded_evidence']['tests'],self.regression['testsRun'])
  if data['incremental_evidence']is not None:self.assertEqual(data['incremental_evidence']['tests'],4)
  if data['recorded_evidence']['source_changes_since_run']:self.assertFalse(data['current_source_verified'])
  self.assertFalse(data['goal_complete']);self.assertFalse(data['client_validated'])
  self.assertNotEqual(data['status'],'PURE_CANDIDATE_NOT_IMPORTED_NOT_LIVE')
  rows={r['feature']:r for r in data['features']};bind=rows['curtain.bind']
  target=matrix.CURTAIN_INCREMENTAL[2]
  self.assertIn(target,bind['production_tests'])
  self.assertEqual(bind['test_evidence'][target],matrix.REGRESSION if data['current_source_verified']else matrix.CONTRACT+'#incremental_verification')
  qisha=rows['knack.46303']
  self.assertEqual(qisha['required_current_test_ids'],[matrix.BLOOD_QISHA_ENTRY_TEST,*matrix.BLOOD_QISHA_RULE_TESTS])
  if not data['current_source_verified']:
   self.assertFalse(qisha['runtime_verified']);self.assertEqual(qisha['production_tests'],[])
   self.assertIn(matrix.BLOOD_QISHA_ENTRY_TEST,data['unrecorded_current_tests'])
  else:
   self.assertTrue(qisha['runtime_verified']);self.assertEqual(qisha['production_tests'],[matrix.BLOOD_QISHA_ENTRY_TEST])
  for knack in matrix.QISHA_DAMAGE_SCOPES:
   row=rows['knack.'+str(knack)];required=[*matrix.QISHA_DAMAGE_RULE_TESTS,*matrix.QISHA_DAMAGE_ENTRY_TESTS[knack]]
   self.assertEqual(row['required_current_test_ids'],required)
   if not data['current_source_verified']:
    self.assertFalse(row['runtime_verified']);self.assertEqual(row['production_tests'],[])
    self.assertEqual(row['related_tests'],[])
    self.assertIn('尚未执行',row['partial_evidence_scope'])
   else:
    self.assertTrue(row['current_source_verified']);self.assertEqual(set(row['production_tests']),set(matrix.QISHA_DAMAGE_ENTRY_TESTS[knack]))
    self.assertTrue(set(required)<=set(self.regression['tests']))
 def test_missing_historical_test_or_changed_run_is_rejected(self):
  for key,value in(('successful',False),('changed_during_run',['native_tianxiang_mechanics.py'])):
   run=copy.deepcopy(self.regression);run[key]=value
   with self.assertRaises(ValueError):matrix.validate_evidence(self.contract,run)
  run=copy.deepcopy(self.regression);run['tests']=run['tests'][:-1]
  with self.assertRaises(ValueError):matrix.validate_evidence(self.contract,run)
 def test_unrecorded_or_duplicate_test_name_cannot_be_linked(self):
  recorded=set(self.regression['tests'])
  recorded.discard(matrix.CURRENT_MARK_TEST)
  with self.assertRaises(ValueError):matrix.linked_tests(('CurrentDescriptionTests.test_public_empowered_mark_uses_actual_hit_count_and_retries_store_once',),recorded)
  name='CurrentDescriptionTests.test_actual_qin_three_inputs_preserve_three_original_stages'
  recorded.add('invented.module.'+name)
  with self.assertRaises(ValueError):matrix.linked_tests((name,),recorded)
 def test_incremental_missing_success_or_count_is_rejected(self):
  for key,value in(('successful',False),('testsRun',6)):
   contract=copy.deepcopy(self.contract)
   contract['incremental_verification']=dict(successful=True,testsRun=4,command='python -m unittest static.skill_semantics.test_player_combat_tianxiang_curtain')
   contract['incremental_verification'][key]=value
   with self.assertRaises(ValueError):matrix.validate_evidence(contract,self.regression)
 def test_empowered_mark_public_test_has_separate_hash_gated_evidence(self):
  evidence=self.data['current_incremental_evidence'];test=matrix.CURRENT_MARK_TEST
  self.assertEqual(evidence['test_id'],test);self.assertTrue(evidence['successful_when_run'])
  self.assertEqual(evidence['tests_run'],1)
  self.assertEqual(evidence['source_sha256_after'],matrix.CURRENT_MARK_SOURCE_HASHES)
  row=next(x for x in self.data['features']if x['feature']=='empower.mark')
  self.assertIn(test,row['production_tests']);self.assertEqual(row['test_evidence'][test],matrix.REGRESSION if self.data['current_source_verified']else matrix.CURRENT_MARK_EVIDENCE)
  self.assertNotIn(test,self.data['unrecorded_current_tests'])
  changed=dict(matrix.CURRENT_MARK_SOURCE_HASHES)
  path=next(iter(changed));changed[path]='0'*64
  with self.assertRaises(ValueError):matrix.validate_current_mark_hashes(changed)
 def test_mark_cooldown_has_separate_hash_gated_entry_evidence(self):
  evidence=self.data['spin_cd_incremental_evidence'];tests=matrix.SPIN_COOLDOWN_TESTS
  self.assertEqual(evidence['test_ids'],list(tests));self.assertEqual(evidence['tests_run'],2)
  self.assertTrue(evidence['successful_when_run'])
  self.assertEqual(evidence['source_sha256_after'],matrix.SPIN_COOLDOWN_SOURCE_HASHES)
  row=next(x for x in self.data['features']if x['feature']=='mark.spin_cd')
  self.assertTrue(row['runtime_verified']);self.assertEqual(row['production_tests'],list(tests))
  self.assertTrue(all(row['test_evidence'][test]==(matrix.REGRESSION if self.data['current_source_verified']else matrix.SPIN_COOLDOWN_EVIDENCE)for test in tests))
  changed=dict(matrix.SPIN_COOLDOWN_SOURCE_HASHES);path=next(iter(changed));changed[path]='0'*64
  with self.assertRaises(ValueError):matrix.validate_spin_cooldown_hashes(changed)
 def test_generated_file_matches_generator_without_rewriting_contract(self):
  generated=matrix.build()
  self.assertEqual(json.loads((matrix.ROOT/matrix.MATRIX).read_text('utf8')),generated)
  self.assertEqual(json.loads(json.dumps(generated,ensure_ascii=False)),generated)
  for field,contract_field,expected in(
   ('description_repairs_required','description_repairs_required',matrix.DESCRIPTION_REPAIRS),
   ('description_implemented_requires_revalidation','description_implemented_scopes',matrix.QISHA_DAMAGE_SCOPES)):
   with self.subTest(field=field):
    self.assertEqual(generated[field],{str(knack):scope for knack,scope in expected.items()})
    self.assertEqual(self.contract[contract_field],generated[field])
 def test_blood_mark_cooldown_has_same_direction_hash_gated_entry_evidence(self):
  evidence=self.data['blood_mark_cd_incremental_evidence'];tests=matrix.BLOOD_MARK_COOLDOWN_TESTS
  self.assertEqual(evidence['test_ids'],list(tests));self.assertEqual(evidence['tests_run'],2)
  self.assertTrue(evidence['successful_when_run']);self.assertEqual(evidence['changed_during_run'],[])
  self.assertEqual(evidence['source_sha256_before'],matrix.BLOOD_MARK_COOLDOWN_SOURCE_HASHES)
  self.assertEqual(evidence['source_sha256_after'],matrix.BLOOD_MARK_COOLDOWN_SOURCE_HASHES)
  row=next(x for x in self.data['features']if x['feature']=='blood.mark_cd')
  self.assertTrue(row['runtime_verified']);self.assertEqual(row['production_tests'],list(tests))
  self.assertEqual(row['status'],'offline_entry_path_verified');self.assertIsNone(row['partial_evidence_scope'])
  self.assertIn('绝命伞真实Entry正伤命中使香意痕调息减少',row['verified_scope'])
  self.assertEqual(self.data['description_literals']['blood_mark_cd_reduction_ms'],1000)
  self.assertFalse(set(row['production_tests'])&set(matrix.SPIN_COOLDOWN_TESTS))
  self.assertTrue(all(row['test_evidence'][test]==(matrix.REGRESSION if self.data['current_source_verified']else matrix.BLOOD_MARK_COOLDOWN_EVIDENCE)for test in tests))
  changed=dict(matrix.BLOOD_MARK_COOLDOWN_SOURCE_HASHES);path=next(iter(changed));changed[path]='0'*64
  with self.assertRaises(ValueError):matrix.validate_blood_mark_cooldown_hashes(changed)
 def test_qin_low_air_has_separate_hash_gated_real_entry_evidence(self):
  evidence=self.data['qin_air_incremental_evidence'];tests=matrix.QIN_AIR_TESTS
  self.assertEqual(evidence['test_ids'],list(tests));self.assertEqual(evidence['tests_run'],4)
  self.assertTrue(evidence['successful_when_run']);self.assertEqual(evidence['changed_during_run'],[])
  self.assertEqual(evidence['source_sha256_before'],matrix.QIN_AIR_SOURCE_HASHES)
  self.assertEqual(evidence['source_sha256_after'],matrix.QIN_AIR_SOURCE_HASHES)
  self.assertEqual(set(evidence['source_sha256_after']),{
   'native_career_cast_bridge.py','native_career_mechanic_facts.py','native_skill_facts.py',
   'native_air_fact.py','native_zhenwu_mechanics.py','native_tianxiang_mechanics.py',
   'static/skill_semantics/test_tianxiang_air_entry.py'})
  self.assertIn('1至250cm',evidence['scope']);self.assertIn('LOCAL',evidence['scope'])
  self.assertIn('付款前拒绝',evidence['scope']);self.assertIn('Air假/未知按普通入口处理',evidence['scope'])
  self.assertIn('首次缺少地形证明先等待',evidence['scope'])
  self.assertIn('同flow重复请求不付款',evidence['scope'])
  self.assertIn('按原flow恢复',evidence['scope']);self.assertIn('251cm恢复后在付款前拒绝',evidence['scope'])
  self.assertIn('无证明超时仅返回原失败包0x17d，不分派且不付款',evidence['scope'])
  self.assertIn('客户端',evidence['scope']);self.assertIn('未验收',evidence['scope'])
  self.assertEqual(self.data['local_policy']['qin_low_airborne_max_height_cm'],250)
  row=next(x for x in self.data['features']if x['feature']=='qin.control')
  self.assertTrue(row['runtime_verified']);self.assertEqual(row['status'],'offline_entry_path_verified')
  self.assertEqual(row['current_source_verified'],self.data['current_source_verified']or evidence['current_source_verified'])
  self.assertIn('付款前拒绝',row['verified_scope'])
  self.assertEqual(row['production_tests'],sorted((
   'static.skill_semantics.test_tianxiang_current_description.CurrentDescriptionTests.test_actual_qin_three_inputs_preserve_three_original_stages',*tests)))
  self.assertTrue(all(row['test_evidence'][test]==(matrix.REGRESSION if self.data['current_source_verified']else matrix.QIN_AIR_EVIDENCE)for test in tests))
  self.assertTrue(set(tests).isdisjoint(self.data['unrecorded_current_tests']))
  self.assertTrue(any('客户端' in boundary and '未验收' in boundary for boundary in row['remaining_boundaries']))
  self.assertIn(matrix.QIN_AIR_REMAINING_BOUNDARY,row['remaining_boundaries'])
  root=next(r for r in self.data['roots']if r['root_skill_id']==12107001)
  self.assertIn(matrix.QIN_AIR_REMAINING_BOUNDARY,root['remaining_boundaries'])
  contract_root=next(r for r in self.contract['roots']if r['root']==12107001)
  self.assertIn(matrix.QIN_AIR_REMAINING_BOUNDARY,contract_root['boundaries'])
  for text in('LOCAL 250cm','可信原Air/地形高度','客户端低空动作、动画和物理到达尚未验收'):
   self.assertIn(text,matrix.QIN_AIR_REMAINING_BOUNDARY)
  for boundary in matrix.QIN_AIR_PREVIOUS_BOUNDARIES:
   self.assertNotIn(boundary,row['remaining_boundaries'])
   self.assertNotIn(boundary,root['remaining_boundaries'])
  for path in matrix.QIN_AIR_SOURCE_HASHES:
   with self.subTest(path=path):
    changed=dict(matrix.QIN_AIR_SOURCE_HASHES);changed[path]='0'*64
    with self.assertRaises(ValueError):matrix.validate_qin_air_hashes(changed)

 def test_sushou_spring_three_stack_entry_has_separate_hash_gated_evidence(self):
  evidence=self.data['sushou_spring_incremental_evidence'];tests=matrix.SUSHOU_SPRING_TESTS
  self.assertEqual(evidence['test_ids'],list(tests));self.assertEqual(evidence['tests_run'],3)
  self.assertEqual(len(set(tests)),3);self.assertTrue(evidence['successful_when_run'])
  self.assertEqual(evidence['changed_during_run'],[])
  self.assertEqual(evidence['source_sha256_before'],matrix.SUSHOU_SPRING_SOURCE_HASHES)
  self.assertEqual(evidence['source_sha256_after'],matrix.SUSHOU_SPRING_SOURCE_HASHES)
  self.assertEqual(len(evidence['source_sha256_after']),13)
  for path in('native_tianxiang_mechanics.py','native_tianxiang_current_source.py','native_tianxiang_team_source.py',
   'native_entry_skills.py','native_career_cast_bridge.py','native_career_tick_owner.py',
   'static/skill_semantics/test_tianxiang_sushou_spring_entry.py'):
   self.assertIn(path,evidence['source_sha256_after'])
  for text in('真实沐雨吟六次治疗取得三层春光','最高+170%及返30香意','源Store失败',
   '同flow重试','接收者Store失败后可重试','源端成功时即返香','LOCAL基础10%','一/二层插值仍为LOCAL','尚未验收'):
   self.assertIn(text,evidence['scope'])
  linked=[]
  for row in self.data['features']:
   if set(tests)&set(row['production_tests']):linked.append(row['feature'])
  self.assertEqual(sorted(linked),['sushou.refund','sushou.spring'])
  for feature in linked:
   row=next(row for row in self.data['features']if row['feature']==feature)
   self.assertTrue(row['runtime_verified']);self.assertEqual(row['current_source_verified'],self.data['current_source_verified']or evidence['current_source_verified'])
   self.assertFalse(row['client_validated']);self.assertIsNone(row['partial_evidence_scope'])
   self.assertEqual(row['production_tests'],sorted(tests))
   self.assertTrue(all(row['test_evidence'][test]==(matrix.REGRESSION if self.data['current_source_verified']else matrix.SUSHOU_SPRING_EVIDENCE)for test in tests))
   self.assertIn(matrix.SUSHOU_SPRING_REMAINING_BOUNDARY,row['remaining_boundaries'])
  root=next(row for row in self.data['roots']if row['root_skill_id']==12101001)
  self.assertIn(matrix.SUSHOU_SPRING_REMAINING_BOUNDARY,root['remaining_boundaries'])
  self.assertEqual(self.data['description_literals']['sushou_spring_heal_add_cap_percent'],170)
  self.assertEqual(self.data['description_literals']['sushou_spring_xiang_refund_cap'],30)
  for path in matrix.SUSHOU_SPRING_SOURCE_HASHES:
   with self.subTest(path=path):
    changed=dict(matrix.SUSHOU_SPRING_SOURCE_HASHES);changed[path]='0'*64
    with self.assertRaises(ValueError):matrix.validate_sushou_spring_hashes(changed)

 def test_spin_more_has_separate_hash_gated_actual_entry_evidence(self):
  evidence=self.data['spin_count_incremental_evidence'];tests=matrix.SPIN_COUNT_TESTS
  self.assertEqual(evidence['test_ids'],list(tests));self.assertEqual(evidence['tests_run'],3)
  self.assertTrue(evidence['successful_when_run']);self.assertEqual(evidence['changed_during_run'],[])
  self.assertEqual(evidence['source_sha256_before'],matrix.SPIN_COUNT_SOURCE_HASHES)
  self.assertEqual(evidence['source_sha256_after'],matrix.SPIN_COUNT_SOURCE_HASHES)
  self.assertEqual(len(evidence['source_sha256_after']),14)
  for text in('实际倍率1.0/1.1/1.5/1.5','目标不丢','漏击及超出原范围目标不增加实际命中计数',
   '每额外实际命中目标+10%','总增幅封顶50%明确为LOCAL数值规则',
   '同一原始请求重试','伞锚仅在Store成功后提交及重放不重复',
   '不是专门的多人倍率失败测试','客户端伤害表现尚未验收'):
   self.assertIn(text,evidence['scope'])
  row=next(row for row in self.data['features']if row['feature']=='spin.more')
  self.assertTrue(row['runtime_verified']);self.assertEqual(row['current_source_verified'],self.data['current_source_verified']or evidence['current_source_verified'])
  self.assertFalse(row['client_validated']);self.assertIsNone(row['partial_evidence_scope'])
  self.assertEqual(row['production_tests'],sorted(tests))
  self.assertTrue(all(row['test_evidence'][test]==(matrix.REGRESSION if self.data['current_source_verified']else matrix.SPIN_COUNT_EVIDENCE)for test in tests))
  self.assertIn(matrix.SPIN_COUNT_REMAINING_BOUNDARY,row['remaining_boundaries'])
  self.assertIn(tests[2],self.regression['tests'])
  self.assertEqual(evidence['current_source_verified'],not evidence['source_changes_since_run'])
  self.assertEqual(evidence['source_changes_since_run'],[p for p,digest in matrix.SPIN_COUNT_SOURCE_HASHES.items()if evidence['observed_source_sha256'][p]!=digest])
  for path in matrix.SPIN_COUNT_SOURCE_HASHES:
   with self.subTest(path=path):
    changed=dict(matrix.SPIN_COUNT_SOURCE_HASHES);changed[path]='0'*64
    with self.assertRaises(ValueError):matrix.validate_spin_count_hashes(changed)

if __name__=='__main__':unittest.main()
