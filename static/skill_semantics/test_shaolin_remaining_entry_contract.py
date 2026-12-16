"""少林剩余条款：真实 Entry、报价消费者与原 Store 的窄合同。"""
import copy
import unittest
from unittest.mock import patch
from static.skill_semantics import test_shaolin_description_contract as fixture
from static.skill_semantics import audit_description_forms as audit
from static.skill_semantics import test_original_manual_groups as manual_fixture
from static.skill_semantics import test_career_described_motion as motion_fixture
import native_shaolin_mechanics as s
import native_career_manual_groups as manual
import native_career_phase_bridge as phase


class ShaolinRemainingAreaTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.ShaolinAreaTests.setUpClass();manual_fixture.ManualGroupsTests.setUpClass();motion_fixture.DescribedMotionTests.setUpClass()
 ready=fixture.ShaolinAreaTests.ready
 def test_luohan_wuqu_only_actual_single_second_hit_gains_twenty_percent(self):
  for single in(False,True):
   with self.subTest(single=single):
    h,f,w,e,a,b=self.ready(11009022);seen=[];original=phase.quote_player
    def capture(p,*args,**kw):
     q=original(p,*args,**kw);seen.append((p,q));return q
    with patch.object(phase,'quote_player',side_effect=capture):
     f.route(s.LUOHAN,7850);f.drain(.8)
     self.assertTrue(seen);self.assertTrue(all(p.math.damage_factor==1 for p,q in seen))
     h.place(w,a,f.f.terrain.pos,200,0)
     h.place(w,b,f.f.terrain.pos,200,900 if single else 100)
     seen.clear();deadline=w.cooldowns[s.LUOHAN]
     f.route(s.LUOHAN,7851);f.drain(.8)
    self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertCountEqual([(p.issued['skill'],q['target'])for p,q in seen],
     [(11009201,t)for t in((a,)if single else(a,b))])
    self.assertTrue(all(abs(p.math.damage_factor-(1.2 if single else 1))<1e-9 for p,q in seen))
    self.assertTrue(all(q['damage']>0 for p,q in seen))
    self.assertEqual(w.cooldowns[s.LUOHAN],deadline)
 def test_ash_qisha_actual_first_and_manual_followup_each_gain_thirty_percent(self):
  for group in(None,11008011):
   with self.subTest(group=group):
    helper=manual_fixture.ManualGroupsTests();self.addCleanup(helper.doCleanups)
    profiles=copy.deepcopy(helper.profiles);p=copy.deepcopy(profiles[6]);p['_knack_deco_groups']=[group]if group else[]
    if group:
     from native_knack_effects import expand_groups
     p['deco_ids']=expand_groups([group])
    else:p['deco_ids']=[]
    from native_career_enhancements import enhance_profile
    profiles[6]=enhance_profile(p);helper.profiles=profiles
    f,e=helper.ready(6,s.ASH);f.r.boss['aggro']=True
    f.effect.powers[9]=(100,100);seen=[];original=phase.quote_player
    def capture(p,*args,**kw):
     q=original(p,*args,**kw);seen.append((p,q));return q
    with patch.object(phase,'quote_player',side_effect=capture):
     for index,wanted in enumerate(manual.SPECS[(6,s.ASH)]['groups']):
      f.route(s.ASH,7880+index);self.assertTrue(e.last_result['accepted'],e.last_result)
      self.assertEqual(tuple(stage['skill']for stage in e.pending['plan']['stages']),wanted)
      helper.settle(f,e)
    self.assertEqual({p.issued['skill']for p,q in seen},{11008001,11008101,11008201,11008301,11008401,11008501})
    self.assertTrue(all(abs(p.math.damage_factor-(1.3 if group else 1))<1e-9 for p,q in seen))
    self.assertTrue(all(q['damage']>0 for p,q in seen))
 def test_ash_pojun_actual_registered_kill_resets_jingang_cooldown_once(self):
  helper=manual_fixture.ManualGroupsTests();self.addCleanup(helper.doCleanups)
  profiles=copy.deepcopy(helper.profiles);p=copy.deepcopy(profiles[6]);p['_knack_deco_groups']=[11008013]
  from native_knack_effects import expand_groups
  from native_career_enhancements import enhance_profile
  p['deco_ids']=expand_groups([11008013]);profiles[6]=enhance_profile(p);helper.profiles=profiles
  f,e=helper.ready(6,s.ASH);f.r.boss['aggro']=True
  actor=f.r.boss['actor'];maximum=f.r.boss['hp'][1]
  draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(actor)]=[1,maximum]
  f.store._commit(draft);f.r.boss['hp']=(1,maximum);deadline=f.clock()+60;f.r.cooldowns[s.DASH]=deadline
  seen=[];original=phase.quote_player
  def capture(p,*args,**kw):
   q=original(p,*args,**kw);seen.append(q);return q
  with patch.object(phase,'quote_player',side_effect=capture):
   f.route(s.ASH,7890);self.assertTrue(e.last_result['accepted'],e.last_result);helper.settle(f,e)
  self.assertEqual(f.r.boss['hp'][0],0);self.assertEqual(f.r.context['dead'],[actor])
  self.assertTrue(seen)
  self.assertIn('once:ash_reset:'+f'{s.ASH}:7890:{e.generation}',e.state['career_semantics']['6']['once'])
  self.assertLessEqual(f.r.cooldowns[s.DASH],f.clock())
 def test_ash_rush_uses_paid_original_target_motion_once(self):
  helper=motion_fixture.DescribedMotionTests();f,e,p,earlier=helper.ground(6,motion_fixture.described.ASH)
  self.addCleanup(f.close);action=p.job.action;authority=p.job.authority
  self.assertEqual((authority.root,authority.skill,authority.ordinal),(s.ASH,11008001,2))
  self.assertEqual((action['kind'],action['mode'],action['stop_distance_cm']),('movement','rush_to_target',150))
  self.assertIsNotNone(p.job.target)
  helper.finish(f,e,p)
 def test_king_actual_circle_retains_original_hp_and_determination_words(self):
  for outside in(False,True):
   with self.subTest(outside=outside):
    h,f,w,e,a,b=self.ready(angry=True)
    h.place(w,b,f.f.terrain.pos,200,900 if outside else 100)
    seen=[];original=phase.quote_player
    def capture(p,*args,**kw):
     q=original(p,*args,**kw);seen.append((p,q));return q
    before={t:copy.deepcopy(w.state['mobs'][t]['hp'])for t in(a,b)}
    f.route(s.KING,7854);self.assertTrue(e.last_result['accepted'],e.last_result)
    stages=e.pending['plan']['stages'];self.assertEqual(stages[0]['hold'],.6)
    damage_stage=next(stage for stage in stages if stage['skill']==11006201)
    self.assertEqual(damage_stage['row']['words'][24:29],e.row(11006201)['words'][24:29])
    with patch.object(phase,'quote_player',side_effect=capture):f.drain(2)
    expected=(a,)if outside else(a,b)
    self.assertCountEqual([(p.issued['skill'],q['target'])for p,q in seen],[(11006201,t)for t in expected])
    self.assertTrue(all(q['damage']>0 and q['dingli_damage']>0 for p,q in seen))
    for t in expected:self.assertLess(w.state['mobs'][t]['hp'][0],before[t][0])
    if outside:self.assertEqual(w.state['mobs'][b]['hp'],before[b])


class ShaolinRemainingPrivateTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.ShaolinDescriptionTests.setUpClass();cls.profiles=fixture.ShaolinDescriptionTests.profiles
 ready=fixture.ShaolinDescriptionTests.ready
 def test_passive_actual_quote_consumes_ya_hit_and_nu_crit_at_live_zen(self):
  for angry in(False,True):
   for zen in(0,50,100):
    with self.subTest(angry=angry,zen=zen):
     f,r,e=self.ready(angry=angry);f.effect.powers[9]=(zen,100)
     seen=[];original=phase.quote_player
     def capture(p,*args,**kw):
      q=original(p,*args,**kw);seen.append((p,q));return q
     with patch.object(phase,'quote_player',side_effect=capture):
      audit.route(f,s.DASH if angry else s.BASIC,7855);audit.pump(f,.8)
     self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(len(seen),1)
     p,q=seen[0];cur,mx=p.facts['powers'][9]
     hit=0 if angry else .1*(1-cur/mx);crit=.1*cur/mx if angry else 0
     self.assertAlmostEqual(p.math.hit_add,hit);self.assertAlmostEqual(p.math.crit_add,crit)
     self.assertTrue(q['hits']);self.assertTrue(all(h['hit_chance']>=hit and h['crit_chance']>=crit for h in q['hits']))
     self.assertGreater(q['damage'],0)
 def test_king_actual_entry_installs_only_the_short_control_armor_lease(self):
  f,r,e=self.ready(angry=True);audit.route(f,s.KING,7862)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  status=e.state['career_semantics']['6']['statuses']['king_armor']
  self.assertAlmostEqual(status['until']-f.clock(),.6)
  def incoming(now):
   return s.evaluate('incoming',e.profile,e.state,dict(scope=e.scope,powers=copy.deepcopy(f.effect.powers),
    now=now,root=0,phase=0,flow=7863,generation=e.generation,ordinal=1,event_id='king-armor-probe',
    target=0,position=tuple(f.f.terrain.point),incoming_ordinary=True,incoming_control_ordinary=True)).modifiers
  active=incoming(f.clock());self.assertEqual(active.get('immune_control'),1)
  self.assertNotIn('incoming_damage_multiplier',active)
  expired=incoming(status['until']+.001);self.assertNotIn('immune_control',expired)
 def test_array_actual_entry_protection_requires_owner_inside_the_paid_field(self):
  for distance,layer,protected in((0,0,True),(500,0,True),(501,0,False),(0,1,False)):
   with self.subTest(distance=distance,layer=layer):
    f,r,e=self.ready();audit.route(f,s.ARRAY,7860)
    self.assertTrue(e.last_result['accepted'],e.last_result)
    origin=tuple(e.state['career_semantics']['6']['statuses']['array']['origin'])
    incoming=dict(scope=e.scope,powers=copy.deepcopy(f.effect.powers),now=f.clock(),root=0,phase=0,
     flow=7861,generation=e.generation,ordinal=1,event_id='actual-incoming',target=0,
     position=(origin[0]+distance,origin[1],origin[2],origin[3]+layer),incoming_ordinary=True,incoming_control_ordinary=True)
    plan=s.evaluate('incoming',e.profile,e.state,incoming)
    mods=plan.modifiers
    self.assertEqual(mods.get('incoming_damage_multiplier'),0 if protected else None)
    self.assertEqual(mods.get('immune_control'),1 if protected else None)


if __name__=='__main__':unittest.main(verbosity=2)
