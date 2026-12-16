"""Actual source-bound physical packet policy and temporary Coordinator UI.

Run the builder first after source edits stop. A missing/stale contract is a
real failure;these tests do not mock successful gameplay evidence.
"""
import copy,json,struct,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from career_profiles import load_profiles
from native_knack_effects import expand_groups
from deco_protocol import build_deco_sync,decode_deco_sync
import native_career_description_wire as wire
import native_career_wire_replacements as replacements

class PhysicalPublicationTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.profiles=load_profiles(130)
 def setUp(self):
  replacements.contract.cache_clear()
  self.addCleanup(replacements.contract.cache_clear)
  guard=patch.object(wire,'PUBLICATION_ENABLED',True);guard.start();self.addCleanup(guard.stop)
 def profile(self,career,*groups):
  p=copy.deepcopy(self.profiles[career]);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=list(groups);p['deco_ids']=expand_groups(list(groups));return p
 def test_exact_original_rows_only_and_real_physical_packet_encoding(self):
  from native_career_description_overrides import _evidence
  data=replacements.contract();self.assertEqual(len(data['rows']),22)
  rule_ids={row['row_id']for row in _evidence()['rules']}
  published_ids={row['row_id']for row in data['rows']}
  self.assertTrue(published_ids<=rule_ids)
  self.assertNotIn(11013013,rule_ids)
  self.assertCountEqual(data['unfinished_physical_rows'],[13103030,19108300,19107200,19112200,19112201,11315300])
  self.assertCountEqual(data['unfinished_physical_rows'],rule_ids-published_ids)
  for career,group in{(r['career'],r['group_id'])for r in data['rows']}:
   with self.subTest(career=career,group=group):
    p=self.profile(career,group);old=copy.deepcopy(p);review=wire.prepare(p)
    wanted=[i for i in p['deco_ids']if i not in{r['row_id']for r in data['rows']}]
    actor=(1<<48)|123
    ids=wire.ids_for_sync(p);packet=build_deco_sync(actor,ids)
    self.assertEqual(decode_deco_sync(packet),(actor,tuple(wanted)))
    self.assertEqual(wire.publish_candidate(review,p),wanted);self.assertEqual(p,old)
 def test_wusheng_wuqu_keeps_original_cd_and_gcd_decorators_on_wire(self):
  p=self.profile(6,11013013);old=copy.deepcopy(p);actor=(1<<48)|123
  projection=replacements.project(p)
  self.assertEqual(projection,dict(ids=[11013013,11013014],removed=[],held=[]))
  packet=build_deco_sync(actor,wire.ids_for_sync(p))
  self.assertEqual(decode_deco_sync(packet),(actor,(11013013,11013014)))
  self.assertEqual(p,old)
 def test_wuji_wuqu_keeps_both_original_decorators_on_wire(self):
  p=self.profile(0,18114100)
  actor=(1<<48)|123
  packet=build_deco_sync(actor,wire.ids_for_sync(p))
  self.assertEqual(decode_deco_sync(packet),(actor,(18114100,18114101)))
 def test_guixuan_wuqu_keeps_both_original_damage_decorators_on_wire(self):
  p=self.profile(0,18112100)
  actor=(1<<48)|123
  packet=build_deco_sync(actor,wire.ids_for_sync(p))
  self.assertEqual(decode_deco_sync(packet),(actor,(18112100,18112101,18112102,18112103)))
 def test_guixuan_pojun_keeps_original_charge_decorator_on_wire(self):
  p=self.profile(0,18112300)
  self.assertEqual(wire.ids_for_sync(p),[18112300,18112301,18112302,18112303,18112304])
 def test_unfinished_conditions_remain_physical_and_mixed_selection_is_precise(self):
  p=self.profile(8,19113200,19108300);old=copy.deepcopy(p);r=wire.report(p)
  self.assertEqual(set(r['published_rows']),{19113200,19113201,19113202})
  self.assertEqual(set(r['held_rows']),{19108300});self.assertFalse(r['ready_to_publish'])
  self.assertIn(19108300,r['effective_wire_ids'])
  self.assertEqual(p,old);self.assertEqual(p['_knack_deco_groups'],[19113200,19108300])
 def test_gate_off_and_unselected_samecareer_rows_never_change_profile(self):
  p=self.profile(8,19113200);p['_description_semantics_enabled']=False
  self.assertEqual(wire.ids_for_sync(p),p['deco_ids'])
  p=self.profile(5,19001100);self.assertEqual(wire.ids_for_sync(p),p['deco_ids'])
 def test_missing_or_changed_retained_source_cannot_authorize_publication(self):
  data=copy.deepcopy(replacements.contract());data['source_sha256']['missing_actual_source.py']='0'*64
  with tempfile.TemporaryDirectory()as tmp:
   path=Path(tmp)/'bad.json';path.write_text(json.dumps(data),encoding='utf8')
   replacements.contract.cache_clear()
   with patch.object(replacements,'CONTRACT',path):
    with self.assertRaisesRegex(ValueError,'reviewed source changed'):wire.ids_for_sync(self.profile(8,19113200))
 def test_actual_role_selection_knack_change_and_relogin_keep_info_and_save_choices(self):
  from static.skills import test_knack_session as fixture
  from native_role_store import save_roles
  from knack_state import catalog
  import knack_protocol as p
  import native_career_description_gate as normal_gate
  with patch.object(normal_gate,'ENABLED',True):
   case=fixture.career_fixtures.CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
   old=case.session.roles.roles[0]
   role=dict(old,career=8,level=130,actor_id=old['actor_id']+201,name='原配置诀要实测')
   save_roles(case.root/'offline_roles.json',[role])
   c=case.fresh();case.login(c);case.select(c,role);actor=role['actor_id']
   pages=[dict(name=x['name'],is_default=1)for x in catalog().default_plans(8)]+[dict(name='诀要配置1',is_default=0)]
   body=struct.pack('>i',4)+b''.join(p._name(x['name'])+bytes([x['is_default']])for x in pages)
   c.handle_request(0x1971,fixture.request(0x1971,body,actor))
   c.handle_request(0x1967,fixture.request(0x1967,b'\x03',actor,2))
   slot=next(i for i in range(6)if any(r['iSkillDecoID']==19113200 for r in catalog().options(8,i)))
   kid=next(r['iKnackID']for r in catalog().options(8,slot)if r['iSkillDecoID']==19113200)
   replies=c.handle_request(0x196d,fixture.request(0x196d,struct.pack('>Bi',slot,kid),actor,3))
   synced=decode_deco_sync(next(raw for raw in replies if fixture.op(raw)==0x1b8))[1]
   self.assertFalse({19113200,19113201,19113202}&set(synced))
   self.assertEqual(c.profile['_knack_deco_groups'],[19113200])
   self.assertTrue({19113200,19113201,19113202}<=set(c.profile['deco_ids']))
   info=p.decode_info(c.handle_request(0x1965,fixture.request(0x1965,bytes(4),actor))[0])
   self.assertEqual(info['deco_group_ids'],[19113200]);self.assertEqual(info['pages'][3]['knack_ids'][slot],kid)
   again=case.fresh();case.login(again);packets=case.select(again,role)
   self.assertFalse({19113200,19113201,19113202}&set(decode_deco_sync(next(raw for raw in packets if fixture.op(raw)==0x1b8))[1]))
   self.assertEqual(again.profile['_knack_deco_groups'],[19113200])
   again.scene_ready=True
   job=again.gm.bus.submit(actor,dict(action='set_level',level=129))
   grown=again.gm.poll()
   self.assertEqual(again.gm.bus.get(job)['state'],'applied')
   self.assertFalse({19113200,19113201,19113202}&set(decode_deco_sync(next(raw for raw in grown if fixture.op(raw)==0x1b8))[1]))
   self.assertEqual(again.profile['_knack_deco_groups'],[19113200])

class DeferredReleaseClosureTests(unittest.TestCase):
 def test_tangxuanling_motion_is_retained_before_gameplay_imports(self):
  import sys
  from native_career_release import closure_paths
  paths=closure_paths()
  for path in('native_dungeon_tangxuanling.py','native_dungeon_tangxuanling_motion.py','static/dungeons/reference_mechanics/tangxuanling.json'):
   self.assertIn(path,paths)
  self.assertIn('native_dungeon_tangxuanling_motion',sys.modules)

 def test_jiuchi_combat_motion_and_enabled_partial_data_are_retained(self):
  import sys
  from native_career_release import closure_paths,ROOT,EXPLICIT,DATA
  paths=closure_paths()
  for name in('native_dungeon_jiuchi','native_dungeon_jiuchi_combat','native_dungeon_jiuchi_motion'):
   self.assertIn(name,EXPLICIT)
   self.assertIn(name+'.py',paths)
   self.assertIn(name,sys.modules)
  path='static/dungeons/reference_mechanics/jiuchi.json'
  self.assertIn(path,DATA)
  self.assertIn(path,paths)
  data=json.loads((ROOT/path).read_bytes())
  self.assertTrue(data['runtime_enabled'])
  self.assertTrue(all(row['status']=='partial' for row in data['requirement_status'].values()))
  self.assertFalse(data['client_observed'])

if __name__=='__main__':unittest.main(verbosity=2)
