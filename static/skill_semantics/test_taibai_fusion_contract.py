"""文心真实选择→正常172→原付款/伤害/入伤/tick事务；仅临时Store。"""
import copy,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from native_career_description_gate import project
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import test_taibai_current_description as current
import native_fusion as fusion
import native_taibai_mechanics as tb
import native_career_tick_owner as tick
import native_taibai_fusion as rules

QISHA=16130001;POJUN=16130002


class FusionContractTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=3,groups=()):
  p=project(self.profiles[1])
  if groups:
   from native_knack_effects import expand_groups
   from native_career_enhancements import enhance_profile
   p.update(_knack_deco_groups=list(groups),deco_ids=expand_groups(list(groups)))
   p=enhance_profile(p)
  p=fusion.quote(dict(actor_id=fixture.ACTOR,career=1,level=200),p,{},
   dict(action='merge',serial=serial,op=0))['prepared_profile']
  f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  x,y,z,l=f.f.terrain.point;f.r.boss.update(physical=(x+100,y,z,l),wire=(x+100,y,z/2,l))
  return f,e
 pump=current.CurrentDescriptionTests.pump
 cast=current.CurrentDescriptionTests.cast
 hits=current.CurrentDescriptionTests.hits
 powers=current.CurrentDescriptionTests.powers
 attack=current.CurrentDescriptionTests.attack
 def statuses(self,e):return e.state['career_semantics']['1']['statuses']
 def start(self,serial=3,groups=()):
  f,e=self.ready(serial,groups);self.cast(f,e,e.profile['_fusion']['target'],900);self.pump(f,.1)
  return f,e
 def test_actual_fusion_restores_neixi_sword_resets_other_cds_and_uses_original_own_cd(self):
  from native_skill_cooldowns import binding
  for serial,root,seconds in((3,QISHA,70),(16,POJUN,90)):
   f,e=self.ready(serial);self.powers(f,{1:(10,758),9:(0,5)})
   key=(binding(tb.FEIYAN)or{}).get('cd_id',tb.FEIYAN);f.r.cooldowns[key]=f.clock()+50
   at=f.clock();self.cast(f,e,root,900)
   self.assertEqual(f.effect.powers[1],(250,758));self.assertEqual(f.effect.powers[9],(5,5))
   self.assertEqual(f.r.cooldowns[key],at);self.assertEqual(f.r.cooldowns[root],at+seconds)
   self.assertFalse({tb.WUHEN,tb.YANXIA}&set(e.profile['skills']))
   self.assertEqual({QISHA,POJUN}&set(e.data['entries']),{root})
 def test_initial_store_failure_keeps_resources_cd_and_no_buff(self):
  f,e=self.ready();self.powers(f,{1:(0,758),9:(0,5)})
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.cooldowns));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('fusion initial Store')):f.route(QISHA,900)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.cooldowns),before)
  self.assertEqual(f.store.path.read_bytes(),disk)
 def test_finite_periodic_sword_from_paid_cast_failed_tick_and_expiry(self):
  for serial,tag,interval,seconds in((3,rules.QISHA_STATUS,3,30),(16,rules.POJUN_STATUS,2,15)):
   f,e=self.start(serial);status=self.statuses(e)[tag];self.assertEqual(status['until'],100+seconds)
   f.effect.powers[9]=(0,5);f.clock.now=100+interval-.01
   p=tick.prepare(e);tick.commit(p);self.assertEqual(f.effect.powers[9],(0,5))
   f.clock.now=100+interval+.26;before=copy.deepcopy((e.state,f.effect.powers,f.store.state));p=tick.prepare(e)
   with patch.object(f.store,'_commit',side_effect=OSError('jiandang sword tick')):
    with self.assertRaises(OSError):tick.commit(p)
   self.assertEqual((e.state,f.effect.powers,f.store.state),before);tick.commit(p);self.assertEqual(f.effect.powers[9],(1,5))
   f.clock.now=100+seconds+.1;tick.commit(tick.prepare(e));self.assertNotIn(tag,self.statuses(e))
   self.assertEqual(f.effect.powers[9],(1,5))
 def test_qisha_four_empowered_skills_preserve_buff_and_poxue_actual_high_damage(self):
  import native_career_phase_bridge as bridge
  for root in(tb.FENGLEI,tb.TIANFENG,tb.FEIYAN,tb.POXUE):
   f,e=self.start();expiry=self.statuses(e)[rules.QISHA_STATUS]['until'];seen=[];real=bridge.bind_math
   def capture(values,**kw):
    m=real(values,**kw);seen.append(m.damage_factor);return m
   with patch.object(bridge,'bind_math',capture):
    self.cast(f,e,root,901)
    if root==tb.FEIYAN:
     self.assertEqual(e.pending['plan']['stages'][0]['delay'],1600)
     self.pump(f,1.6)
     self.assertFalse(self.hits(f,root))
     self.pump(f,.05)
    else:self.pump(f,.2)
   self.assertEqual(self.statuses(e)[rules.QISHA_STATUS]['until'],expiry)
   self.assertTrue(seen);self.assertGreater(self.hits(f,root)[0]['damage'],0)
   expected=11 if root==tb.POXUE else 5.5 if root==tb.TIANFENG else 1.1
   self.assertAlmostEqual(seen[0],expected)
   if root==tb.POXUE:self.assertEqual(e.state['status']['career_controls'][str(f.r.boss['actor'])]['control'],'seal_move_and_skills')
 def test_qisha_tianfeng_all_five_manual_inputs_keep_fusion_factor_and_reduce_feiyan(self):
  import native_career_phase_bridge as bridge
  from native_skill_cooldowns import binding
  f,e=self.start(groups=(16122200,));key=binding(tb.FEIYAN)['cd_id'];f.r.cooldowns[key]=150;seen=[];real=bridge.bind_math
  def capture(values,**kw):
   m=real(values,**kw);seen.append(m.damage_factor);return m
  with patch.object(bridge,'bind_math',capture):
   for i in range(5):self.cast(f,e,tb.TIANFENG,901+i);self.pump(f,.9)
  self.assertEqual(len(self.hits(f,tb.TIANFENG)),5);self.assertEqual(set(seen),{5.5})
  self.assertEqual(f.r.cooldowns[key],143.5);self.assertIn(rules.QISHA_STATUS,self.statuses(e))
 def test_pojun_tianfeng_consumes_once_but_empowers_entire_manual_combo(self):
  import native_career_phase_bridge as bridge
  f,e=self.start(16,groups=(16122200,));seen=[];real=bridge.bind_math
  def capture(values,**kw):
   m=real(values,**kw);seen.append(m.damage_factor);return m
  with patch.object(bridge,'bind_math',capture):
   for i in range(5):
    self.cast(f,e,tb.TIANFENG,901+i);self.pump(f,.9);self.assertNotIn(rules.GUARD,self.statuses(e))
  self.assertEqual(len(self.hits(f,tb.TIANFENG)),5);self.assertEqual(set(seen),{2})
 def test_fusion_self_cleanse_contract_removes_only_suppression(self):
  # 当前NPC没有控制副作用生产者；仅验现有控制账本消费者的类别边界。
  for serial in(3,16):
   for kind in('suppression','airborne','bind'):
    f,e=self.ready(serial);self.cast(f,e,tb.HUIFENG,899);self.pump(f,.1)
    control=dict(source=62105,control=kind,until=f.clock()+10,scope=e.scope)
    e.state['status']['career_controls'][str(e.actor)]=control
    self.cast(f,e,e.profile['_fusion']['target'],900)
    self.assertEqual(str(e.actor)in e.state['status']['career_controls'],kind!='suppression')
 def test_pojun_only_one_of_three_consumes_counter_and_not_fifteen_second_buff(self):
  for root in(tb.FENGLEI,tb.TIANFENG,tb.POXUE):
   f,e=self.start(16);f.effect.powers[9]=(0,5)
   self.cast(f,e,root,901);self.pump(f,.1)
   self.assertNotIn(rules.GUARD,self.statuses(e));self.assertIn(rules.POJUN_STATUS,self.statuses(e))
   if root==tb.POXUE:self.assertEqual(f.effect.powers[9],(5,5))
   other=tb.TIANFENG if root!=tb.TIANFENG else tb.POXUE
   self.pump(f,.9);self.cast(f,e,other,902)
   metas=[v for k,v in self.statuses(e).items()if k.startswith('cast:'+str(other)+':')]
   self.assertFalse(any(v.get('empowered')for v in metas))
 def test_failed_empower_consumption_preserves_counter_then_success_consumes(self):
  f,e=self.start(16);before=copy.deepcopy((e.state,f.effect.powers,f.r.cooldowns))
  with patch.object(f.store,'_commit',side_effect=OSError('fusion empower Store')):f.route(tb.POXUE,901)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.effect.powers,f.r.cooldowns),before)
  self.cast(f,e,tb.POXUE,902);self.assertNotIn(rules.GUARD,self.statuses(e))
 def test_paid_pojun_counter_survives_unrelated_cast_generation_and_blocks_real_npc(self):
  f,e=self.start(16);self.cast(f,e,tb.HUIFENG,901);self.pump(f,.1);f.clock.now=104.9
  sword=f.effect.powers[9];hp=f.effect.powers[0];enemy=f.r.boss['hp'];quote=self.attack(f,e)
  self.assertEqual(quote.damage_remaining,0);self.assertEqual(f.effect.powers[0],hp)
  self.assertEqual(f.effect.powers[9],sword);self.assertEqual(f.r.boss['hp'],enemy)
  f,e=self.start(16);f.clock.now=105.01;self.assertGreater(self.attack(f,e).damage_remaining,0)
 def test_pojun_counter_store_failure_preserves_incoming_then_retry_and_consume_end(self):
  f,e=self.start(16);f.r.rng.seed(1);before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.r.flow,f.effect.powers,f.r.rng.getstate()))
  with patch.object(f.store,'_commit',side_effect=OSError('jiandang incoming Store')):
   with self.assertRaises(OSError):f.r._attack(f.f.terrain.point)
  self.assertEqual((e.state,f.store.state,f.r.boss,f.r.flow,f.effect.powers,f.r.rng.getstate()),before)
  self.assertEqual(self.attack(f,e).damage_remaining,0)
  f,e=self.start(16);self.cast(f,e,tb.TIANFENG,901)
  self.pump(f,.9);self.assertGreater(self.attack(f,e).damage_remaining,0)
 def test_qisha_no_counter_and_pojun_non_counterable_attack_not_cancelled(self):
  for serial in(3,16):
   f,e=self.start(serial)
   if serial==16:f.r.boss['counterable']=False
   self.assertGreater(self.attack(f,e).damage_remaining,0)
 def test_pojun_feiyan_each_sword_count_boosts_actual_damage_cd_and_keeps_counter(self):
  import native_career_phase_bridge as bridge
  from native_skill_cooldowns import binding
  for sword,count in enumerate((2,3,4,6,11),1):
   f,e=self.start(16,groups=(16122300,));f.effect.powers[9]=(sword,5);seen=[];real=bridge.bind_math
   def capture(values,**kw):
    m=real(values,**kw);seen.append(m.damage_factor);return m
   at=f.clock()
   with patch.object(bridge,'bind_math',capture):
    self.cast(f,e,tb.FEIYAN,901);self.assertEqual(f.effect.powers[9],(0,5));self.pump(f,3.6)
   self.assertEqual(len(self.hits(f,tb.FEIYAN)),count);self.assertTrue(seen)
   self.assertAlmostEqual(seen[0],1+.2*sword)
   self.assertEqual(set(round(v,5)for v in seen),{round(1+.2*sword,5),round((1+.2*sword)*.25,5)})
   self.assertEqual(f.r.cooldowns[binding(tb.FEIYAN)['cd_id']],at+e.row(tb.FEIYAN)['cdLength']/1000-sword)
   self.assertIn(rules.GUARD,self.statuses(e));self.assertEqual(f.effect.powers[9],(1,5))
 def test_fused_fenglei_drinking_pojun_keeps_removed_wuhen_unlearned(self):
  f,e=self.start(groups=(16107300,));cd=f.r.cooldowns[QISHA];f.r.boss['hp']=(100,700000)
  draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[100,700000];f.store._commit(draft)
  self.cast(f,e,tb.FENGLEI,901);self.pump(f,.2)
  self.assertGreater(len(self.hits(f,tb.FENGLEI)),0);self.assertEqual(f.r.cooldowns[QISHA],cd)
  self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])
 def test_separation_clears_buff_counter_and_future_sword(self):
  for serial in(3,16):
   f,e=self.start(serial);f.effect.powers[9]=(0,5)
   p=fusion.quote(dict(actor_id=e.actor,career=1,level=200),e.profile,
    dict(version=1,selected_serial=serial,backup=[]),dict(action='separate',serial=serial,op=1))['prepared_profile']
   f.skills.update_profile(p);f.c.profile=f.skills.profile;f.clock.advance(4)
   tick.commit(tick.prepare(e));self.assertEqual(f.effect.powers[9],(0,5))
   self.assertFalse(rules.ROOTS&set(e.data['entries']))
   self.assertGreater(self.attack(f,e).damage_remaining,0)
 def test_prepared_sword_tick_cannot_be_committed_past_its_source_expiry(self):
  f,e=self.start(16);f.effect.powers[9]=(0,5);f.clock.now=114.9;p=tick.prepare(e)
  self.assertIsNotNone(p);f.clock.now=115.01
  with self.assertRaisesRegex(ValueError,'Jiandang sword restore source expired'):tick.commit(p)
  self.assertEqual(f.effect.powers[9],(0,5))
 def test_qisha_global_bonus_expires_and_real_cast_metadata_blocks_player_damage_contract(self):
  import native_career_phase_bridge as bridge
  for elapsed,factor in((.2,1.1),(30.1,1)):
   f,e=self.start();f.clock.now=100+elapsed;seen=[];real=bridge.bind_math
   def capture(values,**kw):
    m=real(values,**kw);seen.append(m.damage_factor);return m
   with patch.object(bridge,'bind_math',capture):self.cast(f,e,tb.HUIFENG,901);self.pump(f,.1)
   self.assertEqual(set(seen),{factor})
  # 无敌对玩家生产者：这里只验证来自真实付款状态的公式约束，不冒称PvP端到端。
  f,e=self.start();from native_entry_runtime import _snapshot
  c=_snapshot(f.r,dict(spell=tb.HUIFENG,flow=902,target=f.r.boss['actor'],observe_only=True))
  c.update(root=tb.HUIFENG,now=f.clock(),powers=f.effect.powers,target_is_player=True,event_id='player-contract',ordinal=1)
  self.assertEqual(tb.evaluate('before_damage',e.profile,e.state,c).modifiers['damage_multiplier'],0)


class FusionPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.skill_semantics import test_taibai_current_area as public
  public.CurrentAreaTests.setUpClass();cls.profiles=load_profiles(200)
 def ready(self,serial=16):
  from static.skill_semantics import test_taibai_current_area as public
  h=public.CurrentAreaTests();self.addCleanup(h.doCleanups);f,w,e,place=h.ready()
  p=fusion.quote(dict(actor_id=e.actor,career=1,level=200),project(self.profiles[1]),{},
   dict(action='merge',serial=serial,op=0))['prepared_profile']
  f.skills.update_profile(p);f.c.profile=e.profile
  for mob in w.state['mobs'].values():
   mob['hp']=w.entries[mob['point_id']]['hp']=(700000,700000)
   mob['original_definition']=copy.deepcopy(mob['original_definition'])
   mob['original_definition']['attributes']['nMAX_HP']=700000
  f.effect.powers.update({i:(v,v)for i,v in enumerate(e.profile['powers'])if i in(0,1)or v>0})
  state=copy.deepcopy(w.store.state);state.powers.update({i:f.effect.powers[i]for i in(0,1,4)});w.store._commit(state)
  h.cast(f,w,e,p['_fusion']['target'],900);h.pump(f,w,.1)
  return h,f,w,e,place
 def test_pojun_real_public_feiyan_front_area_and_qisha_all_around(self):
  import math
  for serial in(3,16):
   for direction in(0,math.pi/2):
    h,f,w,e,place=self.ready(serial);a,b=sorted(w.state['mobs']);origin=f.f.terrain.pos
    dx=round(100*math.cos(direction));dy=round(100*math.sin(direction))
    place(w,a,origin,dx,dy);place(w,b,origin,-dx,-dy)
    h.cast(f,w,e,tb.FEIYAN,901,direction=direction,target=a);h.pump(f,w,2.1)
    hits=h.hits(f,tb.FEIYAN);self.assertEqual(len(hits),22 if serial==3 else 11)
    self.assertEqual({v['actor']for v in hits},{a,b}if serial==3 else{a})
    self.assertTrue(all(v['damage']>0 for v in hits))
 def test_pojun_front_range_layer_generation_and_store_failure_replay(self):
  import native_career_area_owner as area
  h,f,w,e,place=self.ready();a,b=sorted(w.state['mobs']);origin=f.f.terrain.pos
  h.cast(f,w,e,tb.FEIYAN,901,target=a);raw,packet,ctx=h.issued(f,w,e)
  place(w,a,origin,100,0);place(w,b,origin,801,0)
  self.assertEqual(area.select_targets(w,e,packet,ctx).actors,(a,))
  place(w,b,origin,100,0,0,origin[3]+1);self.assertEqual(area.select_targets(w,e,packet,ctx).actors,(a,))
  place(w,b,origin,100,0);w.state['mobs'][b]['generation']+=1
  self.assertEqual(area.select_targets(w,e,packet,ctx).actors,(a,))
  before=copy.deepcopy((w.state,e.state,f.effect.powers,w.rng.getstate()));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('Jiuxiao public Store')):self.assertEqual(w.accepted(raw),[])
  self.assertEqual((w.state,e.state,f.effect.powers,w.rng.getstate()),before);self.assertEqual(w.store.path.read_bytes(),disk)
  f.f.clock.now+=.31;retry=f.skills.poll_replies();self.assertEqual(retry,raw);w.accepted(retry)
  self.assertEqual([v['actor']for v in h.hits(f,tb.FEIYAN)],[a])
  after=copy.deepcopy((w.state,e.state,f.effect.powers,w.rng.getstate()));w.accepted(retry)
  self.assertEqual((w.state,e.state,f.effect.powers,w.rng.getstate()),after)


if __name__=='__main__':unittest.main()
