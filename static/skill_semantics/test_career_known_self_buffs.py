"""Isolated captured-record consumers;not an actual NPC Buff route claim."""
import copy,types,unittest
from pathlib import Path
from unittest.mock import patch
from native_knack_effects import expand_groups
import native_shared_buff_resources as shared
import native_career_known_self_buffs as known

class KnownNativeBuffConsumerTests(unittest.TestCase):
 def entry(self,career=8):
  actor=(1<<48)|37;group=19112100 if career==8 else 13103030
  e=types.SimpleNamespace(actor=actor,scope=(actor,10011,'a'*32,1),clock=lambda:100.,generation=3)
  e.profile=dict(id=career,skills=[19290001]if career==8 else[13103001],_description_semantics_enabled=True,
   _knack_deco_groups=[group],deco_ids=expand_groups([group]));e.state=dict(buffs={str(actor):{}},status={})
  return e
 def row(self,e,buff,*,source=None,serial=71):
  d=shared.definition(buff)
  return dict(id=buff,group=d['group'],categories=d['categories'],effective_categories=d.get('all_categories',d['categories']),
   extra_categories_captured=d.get('extra_categories_captured',False),native=True,definition_captured=True,
   source=((2<<48)|59)if source is None else source,serial=serial,layers=1,until=103.)
 def context(self,e,root=19290001):return dict(scope=e.scope,now=100.,root=root,phase=root,flow=93,generation=4,event_id=f'cast:{root}:93:4',controlled=False)
 def action(self,e):return dict(kind='clear_control',target=e.actor,source_root=19290001,all_removable_negative=True)
 def overlay(self):
  from native_buff_extra_categories import ExtraCategories
  context=patch.object(shared,'_extra_overlay',None);context.start();self.addCleanup(context.stop)
  path=Path(__file__).resolve().parents[2]/'static/combat/extra_buff_categories_bound.json';shared.bind_extra_categories(ExtraCategories(path))
 def test_captured_foreign_bind_soar_precise_remove_keeps_selfcharge_positive_and_unknown(self):
  e=self.entry();rows=e.state['buffs'][str(e.actor)]
  for bid in(1004,11014,160030,20003032):rows[str(bid)]=self.row(e,bid,source=e.actor if bid==20003032 else None,serial=bid)
  rows['unknown']=dict(id=999999,source=(2<<48)|59,serial=5,native=True,definition_captured=False,until=102.)
  packets=[];r=known.clear_known(e,self.action(e),e.state,self.context(e),packets)
  self.assertEqual({v['buff']for v in r['removed']},{1004,11014});self.assertEqual(len(packets),2)
  self.assertEqual(set(rows),{'160030','20003032','unknown'});self.assertFalse(r['complete_native_negative_cleanse'])
  self.assertTrue(r['unresolved']);self.assertFalse(r['native_producer_recovered'])
 def test_original_extra_category4_only_after_validated_source_overlay(self):
  e=self.entry();rows=e.state['buffs'][str(e.actor)];rows['1071']=self.row(e,1071);p=[]
  r=known.clear_known(e,self.action(e),e.state,self.context(e),p);self.assertFalse(r['removed']);self.assertEqual(len(rows),1)
  self.overlay();rows['1071']=self.row(e,1071)
  r=known.clear_known(e,self.action(e),e.state,self.context(e),p);self.assertEqual([v['buff']for v in r['removed']],[1071]);self.assertFalse(rows)
 def test_gb_exact_other_category1_or4_changes_known_predicate_not_dp0(self):
  self.overlay();e=self.entry(3);ctx=self.context(e,13103001);ctx['powers']={3:(0,100)}
  e.state['buffs'][str(e.actor)]['1071']=self.row(e,1071)
  r=known.facts(e,ctx);self.assertIs(r['controlled'],True);self.assertEqual(r['fact_origins']['controlled_buff_predicate']['matches'][0]['buff'],1071)
  e.state['buffs'][str(e.actor)]['1071']['source']=e.actor
  r=known.facts(e,ctx);self.assertIs(r['controlled'],False)
  e.state['buffs'][str(e.actor)].clear();self.assertIs(known.facts(e,ctx)['controlled'],False)
 def test_unknown_source_serial_definition_category_array_and_scope_cannot_silently_match(self):
  for field,value in(('source',None),('serial',True),('definition_captured',False),('categories',[4,0,0,0]),('career_effect_scope',(1,2,3,4))):
   with self.subTest(field=field):
    e=self.entry();row=self.row(e,1004);row[field]=value;e.state['buffs'][str(e.actor)]['1004']=row;before=copy.deepcopy(e.state);p=[]
    r=known.clear_known(e,self.action(e),e.state,self.context(e),p);self.assertFalse(r['removed']);self.assertTrue(r['unresolved']);self.assertEqual(e.state,before);self.assertFalse(p)
  e=self.entry(3);e.state['buffs'][str(e.actor)]['x']=dict(id=44444,source=None,serial=1,until=102.)
  self.assertIsNone(known.facts(e,self.context(e,13103001))['controlled'])
 def test_expiry_wrong_role_form_phase_do_not_clear_and_no_whole_buff_broadcast(self):
  e=self.entry();row=self.row(e,1004);row['until']=100.;e.state['buffs'][str(e.actor)]['1004']=row;p=[]
  self.assertFalse(known.clear_known(e,self.action(e),e.state,self.context(e),p)['removed']);self.assertTrue(e.state['buffs'][str(e.actor)])
  row['until']=103.;c=self.context(e);c['phase']=1;self.assertIsNone(known.clear_known(e,self.action(e),e.state,c,p))
  e.profile['_knack_deco_groups']=[];self.assertIsNone(known.clear_known(e,self.action(e),e.state,self.context(e),p));self.assertFalse(p)

class KnownRecordRealRouteConsumerTests(unittest.TestCase):
 """Injected isolated original records -> real C2S/Store consumer only.

 The records do NOT assert a current NPC Buff producer/native observation.
 NPCs are not given invented attacks or control callbacks by these tests.
 """
 @classmethod
 def setUpClass(cls):
  from static.skill_semantics import test_career_current_conditional_closure as fixture
  fixture.ConditionalClosureTests.setUpClass();cls.profiles=fixture.ConditionalClosureTests.profiles
 def ready(self,career,group):
  from static.skill_semantics import test_career_current_conditional_closure as fixture
  import native_career_tick_owner as tick
  f,r,e=fixture.ConditionalClosureTests.ready(self,career,group=group)
  tick.bind(r,e);tick.commit(tick.prepare(e));return f,r,e
 def record(self,f,r,e,buff,*,source=None,serial=71):
  d=shared.definition(buff)
  e.state['buffs'].setdefault(str(e.actor),{})[str(buff)]=dict(id=buff,group=d['group'],categories=d['categories'],
   effective_categories=d.get('all_categories',d['categories']),extra_categories_captured=d.get('extra_categories_captured',False),
   native=True,definition_captured=True,source=r.boss['actor']if source is None else source,serial=serial,layers=1,until=f.clock()+3)
 def test_isolated_foreign_record_real_gb_cast_keeps_controlled_base_cd_not_minus15(self):
  from static.skill_semantics.audit_description_forms import route
  got=[]
  for present in(False,True):
   f,r,e=self.ready(3,13103030)
   if present:self.record(f,r,e,1004)
   with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:route(f,13103001,3970);self.assertEqual(saves.call_count,1)
   self.assertTrue(e.last_result['accepted'],e.last_result);got.append(r.cooldowns[r._cd_key(13103001)]-f.clock())
  self.assertEqual(got,[15.,30.])
 def test_isolated_records_real_sd_cast_preserves_non_suppression_native_instances(self):
  from static.skill_semantics.audit_description_forms import route
  f,r,e=self.ready(8,19112100);self.record(f,r,e,1004,serial=71);self.record(f,r,e,11014,serial=72)
  self.record(f,r,e,160030,serial=73);self.record(f,r,e,20003032,source=e.actor,serial=74)
  rows=e.state['buffs'][str(e.actor)];rows['999999']=dict(id=999999,source=r.boss['actor'],serial=75,layers=1,until=f.clock()+3,native=True,definition_captured=False)
  f.effect.powers[9]=(100,100)
  with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:packets=route(f,19290001,3971);self.assertEqual(saves.call_count,1)
  self.assertTrue(e.last_result['accepted'],e.last_result);rows=e.state['buffs'][str(e.actor)]
  self.assertTrue({'1004','11014','160030','20003032','999999'}<=set(rows))
  from native_buff_protocol import build_buff_remove
  self.assertNotIn(build_buff_remove(e.actor,1004,71),packets);self.assertNotIn(build_buff_remove(e.actor,11014,72),packets)
  self.assertEqual(f.effect.powers[9][0],100)
 def test_isolated_sd_record_real_cast_io_does_not_remove_or_send_until_retry(self):
  from static.skill_semantics.audit_description_forms import route
  f,r,e=self.ready(8,19112100);self.record(f,r,e,1004);before=copy.deepcopy(e.state);f.effect.powers[9]=(100,100)
  with patch.object(r.store,'_commit',side_effect=OSError('known selfBuff cast IO')):out=route(f,19290001,3972)
  self.assertEqual(e.state,before);self.assertEqual(f.effect.powers[9][0],100)
  from native_buff_protocol import build_buff_remove
  self.assertNotIn(build_buff_remove(e.actor,1004,71),out)
  out=route(f,19290001,3973);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertIn('1004',e.state['buffs'][str(e.actor)]);self.assertEqual(f.effect.powers[9][0],100)

if __name__=='__main__':unittest.main(verbosity=2)
