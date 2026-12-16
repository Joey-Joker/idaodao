"""Human-approved LOCAL marks through actual typed Cast/Phase/temp Store.

No fabricated learned children,live client,real save or hand-fed hit facts.
Mock spies retain real source functions and merely observe original quotes.
"""
import copy,math,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as original
from static.skill_semantics.audit_description_forms import route,pump
from native_knack_effects import expand_groups
from native_career_enhancements import enhance_profile
import native_career_shendao_flaw as flaw


class FlawProductionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):original.fixture.RuntimeTests.setUpClass();cls.profiles=original.load_profiles(130)
 def ready(self,forms=(),*,gate=True):
  p=copy.deepcopy(self.profiles[8]);p['_description_semantics_enabled']=gate
  if forms:p['_knack_deco_groups']=list(forms);p['deco_ids']=expand_groups(forms);p=enhance_profile(p)
  f=original.RouteCase(p);self.addCleanup(f.close);f.c.session_nonce='4'*32;f.r.rng.seed(1)
  return f,f.skills.entry_skills
 def count(self,f,e):
  from native_entry_runtime import _snapshot
  c=_snapshot(f.r,dict(spell=19101001,flow=0,target=f.r.boss['actor'],observe_only=True))
  return flaw.facts(f.r,e,c)['target_flaw_stacks']
 def cast(self,f,e,root,flow):
  f.clock.advance(.8);f.r.rng.seed(1);start=len(f.events);route(f,root,flow)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(e.last_result.get('flow'),flow,e.last_result)
  self.assertTrue(f.r.casts.get((root,flow),{}).get('charged'));pump(f,5)
  errors=[v for k,v in f.events[start:]if k=='career_entry_phase_committed'and v.get('reason')]
  self.assertFalse(errors,errors)
  return f.events[start:]
 def three(self,forms=()):
  f,e=self.ready(forms)
  for i in range(3):self.cast(f,e,19101001,2100+i);self.assertEqual(self.count(f,e),i+1)
  return f,e
 def next_default(self,f,e):
  for _ in range(120):
   f.clock.advance(.05)
   packets=f.skills.poll_replies()
   for p in packets:
    owned=e.authorize(p)
    if owned and owned['kind']=='default':return p
    f.r.accepted([p])
  self.fail('Actual original DEFAULT unavailable')
 def test_three_actual_inputs_cap_refresh_and_same_cast_replay_no_duplicate(self):
  f,e=self.three();tag=flaw._tag(f.r.boss['actor']);old=copy.deepcopy(flaw._statuses(e.state)[tag])
  out=route(f,19101001,2102);self.assertEqual(self.count(f,e),3)
  self.cast(f,e,19101001,2103);new=flaw._statuses(e.state)[tag]
  self.assertEqual(self.count(f,e),3);self.assertGreater(new['until'],old['until']);self.assertNotEqual(new['proof_key'],old['proof_key'])
  self.assertTrue(getattr(e,flaw.ATTR).active);self.assertNotIn('flaw',e.state.get('buffs',{}))
 def test_different_actual_paid_root_preserves_existing_layers_and_duan_adds_once(self):
  f,e=self.ready();self.cast(f,e,19101001,2110);self.assertEqual(self.count(f,e),1)
  self.cast(f,e,19107001,2111);self.assertEqual(self.count(f,e),1)
  self.cast(f,e,19120001,2112);self.assertEqual(self.count(f,e),2)
 def test_expiry_requires_no_fake_native_buff_and_fresh_hit_restarts_one(self):
  f,e=self.three();until=flaw._statuses(e.state)[flaw._tag(f.r.boss['actor'])]['until']
  f.clock.advance(until-f.clock()+.01);self.assertEqual(self.count(f,e),0)
  f.r.accepted(f.skills.poll_replies());self.assertNotIn(flaw._tag(f.r.boss['actor']),flaw._statuses(e.state))
  f.clock.advance(max(0,f.r.cooldowns.get(f.r._cd_key(19101001),0)-f.clock())+.01)
  self.cast(f,e,19101001,2120);self.assertEqual(self.count(f,e),1)
 def test_phase_store_failure_does_not_activate_pending_source_and_same_raw_retries(self):
  f,e=self.ready();route(f,19101001,2130);self.assertTrue(e.last_result['accepted']);raw=self.next_default(f,e)
  before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers));disk=f.store.path.read_bytes();rng=f.r.rng.getstate()
  with patch.object(f.store,'_commit',side_effect=OSError('flaw phase Store')):self.assertEqual(f.r.accepted([raw]),[])
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertEqual(f.r.rng.getstate(),rng)
  self.assertEqual(self.count(f,e),0);f.clock.advance(.26)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as writes:f.r.accepted([raw]);self.assertEqual(writes.call_count,1)
  self.assertTrue(e.authorize(raw)['done']);self.assertEqual(self.count(f,e),1);f.r.accepted([raw]);self.assertEqual(self.count(f,e),1)
 def test_forged_namespace_layers_expiry_flow_or_proof_never_become_effective(self):
  for field,value in(('layers',3),('until',999999),('flow',999),('proof_key','flaw:forged')):
   with self.subTest(field=field):
    f,e=self.ready();self.cast(f,e,19101001,2140);row=flaw._statuses(e.state)[flaw._tag(f.r.boss['actor'])];row[field]=value
    self.assertIsNone(self.count(f,e))
 def test_private_replaced_spawn_template_nonce_or_profile_never_inherits_layers(self):
  for kind in('spawn','template','nonce','profile'):
   with self.subTest(kind=kind):
    f,e=self.three()
    if kind=='spawn':f.r.boss=copy.deepcopy(f.r.boss)
    if kind=='template':f.r.boss['row']=dict(f.r.boss['row'],boss_id=f.r.boss['row']['boss_id']+1)
    if kind=='nonce':f.c.session_nonce='5'*32
    if kind=='profile':e.profile=copy.deepcopy(e.profile);e.profile['_longzhu_effects']={'new':True};f.c.profile=e.profile
    self.assertEqual(self.count(f,e),0)
 def test_kuang_current_wuqu_consumes_one_after_actual_quote_not_each_body(self):
  f,e=self.three((19113100,));before=len(f.events);self.cast(f,e,19108001,2150)
  self.assertEqual(self.count(f,e),2)
  bad=[a for k,v in f.events[before:]if k.endswith('_committed')for a in v.get('unexecuted',())if a.get('kind')=='target_status_change'and a.get('status')=='flaw']
  self.assertEqual(bad,[])
  phases=[v['skill']for k,v in f.events[before:]if k=='career_entry_phase_committed']
  self.assertEqual(phases.count(19108101),1);self.assertEqual(phases.count(19108201),5);self.assertEqual(phases.count(19108301),1)
 def test_canghai_qisha_actual_first_hit_and_all_flaw_layers_gain20percent(self):
  f,e=self.ready((19030101,));route(f,19030001,2160)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  # Activation is the existing original entry/tick owner,not a fabricated Buff.
  pump(f,2)
  self.assertIn('canghai',flaw._statuses(e.state))
  until=flaw._statuses(e.state)['canghai']['until']
  import native_career_phase_bridge as bridge
  real=bridge.bind_math;seen=[]
  def spy(values,**kw):
   if kw.get('root')==19101001:seen.append((kw['flow'],values.get('damage_multiplier',1)))
   return real(values,**kw)
  with patch.object(bridge,'bind_math',side_effect=spy):
   for i in range(4):
    self.assertEqual(self.count(f,e),min(i,3));f.clock.advance(.8);f.r.rng.seed(1)
    route(f,19101001,2161+i);self.assertTrue(e.last_result['accepted'],e.last_result);pump(f,1)
  self.assertEqual(self.count(f,e),3);self.assertLess(f.clock(),until)
  for flow in(2161,2162,2163,2164):
   factors=[v for k,v in seen if k==flow];self.assertTrue(factors,seen)
   self.assertTrue(all(abs(v-1.2)<1e-12 for v in factors),seen)
 def test_default_gate_never_produces_local_layers(self):
  f,e=self.ready(gate=False);route(f,19101001,2170);pump(f,4)
  self.assertFalse(any(k.startswith(flaw.PREFIX)for k in flaw._statuses(e.state)))
 def public(self,count=3,forms=()):
  from static.combat import test_entry_world as world
  from native_dungeon_damage import TYPE_WIRES
  world.WorldEntryTests.setUpClass();p=copy.deepcopy(self.profiles[8]);p['_description_semantics_enabled']=True
  if forms:p['_knack_deco_groups']=list(forms);p['deco_ids']=expand_groups(forms);p=enhance_profile(p)
  for i in(2,3,7,8):p['fight'][i]=5
  for i,_ in TYPE_WIRES.values():p['fight'][i]=0
  old=world.fixture.Catalog.__init__
  def catalog(c):
   old(c);seed=c.data['points'][0];c.data['points']=[dict(seed,point_id=i,x=1100+(i-1)*60)for i in range(1,count+1)]
  f=world.WorldEntryTests()
  with patch.object(world.fixture.RuntimeTests,'profile',p),patch.object(world.fixture.Catalog,'__init__',catalog):f.setUp()
  self.addCleanup(f.doCleanups);f.c.session_nonce='6'*32
  f.c.npcs.scene='b'*32;f.w.scene_loaded(10011);f.w.poll_replies();f.f.terrain.complete();f.w.poll_replies()
  from static.skill_semantics.test_career_target_motion_bridge import TargetBridgeTests
  TargetBridgeTests().facing(f.w);f.w.rng.seed(1)
  return f,f.skills.entry_skills
 def world_cast(self,f,e,root,flow,target):
  from static.world_mobs.test_world_mob_runtime import request
  f.f.clock.now+=.8;f.w.rng.seed(1);raw=request(root,flow,target,direction=0)
  pre=f.w.preflight(0x172,raw);out=pre if pre is not None else f.w.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.last_result.get('flow'),flow)
  for _ in range(120):
   f.f.clock.now+=.05;out.extend(f.w.accepted(f.skills.poll_replies()))
   if not e.pending and not f.skills.pending:break
  return out
 def world_count(self,f,e,target):
  from native_entry_world import snapshot
  c=snapshot(f.w,dict(spell=0,flow=0,target=0,observe_only=True))
  # Read-only inspection of an actual registered AoE victim;the helper again
  # obtains its real Target from the registry and grants no damage selection.
  c.update(target=target,target_powers={0:tuple(f.w.state['mobs'][target]['hp'])})
  return flaw.facts(f.w,e,c)['target_flaw_stacks']
 def test_public_actual_multitarget_kuang_once_each_and_legal_world_copy_keeps_proof(self):
  f,e=self.public(forms=(19113100,));targets=sorted(f.w.visible);self.assertEqual(len(targets),3)
  for i,target in enumerate(targets):self.world_cast(f,e,19101001,2180+i,target)
  self.assertEqual([self.world_count(f,e,t)for t in targets],[1,1,1])
  old=[f.w.state['mobs'][t]for t in targets]
  self.world_cast(f,e,19107001,2183,targets[0])
  self.assertTrue(all(f.w.state['mobs'][t]is not n for t,n in zip(targets,old)))
  self.assertEqual([self.world_count(f,e,t)for t in targets],[1,1,1])
  self.world_cast(f,e,19108001,2184,targets[0])
  self.assertEqual([self.world_count(f,e,t)for t in targets],[0,0,0])
  # A real new generation/template cannot borrow an old target's private source.
  f.w.state['mobs'][targets[0]]['generation']+=1
  self.assertEqual(self.world_count(f,e,targets[0]),0)
 def test_real_original_quote_miss_is_not_a_hit_producer(self):
  p=copy.deepcopy(self.profiles[8]);p['_description_semantics_enabled']=True;p['level']=1;p['fight'][37]=0
  f=original.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills;f.c.session_nonce='7'*32;f.r.rng.seed(0)
  import native_career_phase_bridge as bridge
  real=bridge.quote_player;observed=[]
  def spy(*args,**kw):
   q=real(*args,**kw);observed.append(copy.deepcopy(q));return q
  with patch.object(bridge,'quote_player',side_effect=spy):route(f,19101001,2190);pump(f,4)
  self.assertTrue(observed);self.assertTrue(all(not h['hit']for q in observed for h in q['hits']))
  self.assertEqual(self.count(f,e),0)
 def test_isolated_absorption_keeps_real_kernel_hit_and_rng_for_gain_and_consume(self):
  # Explicit TEST-OWNED full HP absorption of a genuine original quote. This
  # does not claim a native/public NPC shield producer has been recovered.
  f,e=self.ready((19113100,));import native_career_phase_bridge as bridge
  real=bridge.quote_player;seen=[]
  def absorb(*args,**kw):
   q=real(*args,**kw);q=copy.deepcopy(q);seen.append(copy.deepcopy(q))
   q['damage']=0;q['new_hp']=q['expected_hp'];q['killed']=False
   for h in q['hits']:h['damage']=0;h['new_hp']=q['expected_hp'][0]
   return q
  hp=f.r.boss['hp']
  with patch.object(bridge,'quote_player',side_effect=absorb):self.cast(f,e,19101001,2191)
  self.assertTrue(any(h['hit']for q in seen for h in q['hits']));self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(self.count(f,e),1)
  with patch.object(bridge,'quote_player',side_effect=absorb):self.cast(f,e,19108001,2192)
  self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(self.count(f,e),0)
 def test_owner_actual_incoming_death_cleans_private_sources_and_namespace(self):
  f,e=self.three()
  # Original NPC attack owns the final real temporary Store+Incoming install.
  before=copy.deepcopy(f.store.state);before.powers[0]=(1,before.powers[0][1]);f.store._commit(before);f.effect.powers[0]=before.powers[0]
  f.r.boss['aggro']=True;f.r.boss['next_attack']=f.clock();f.r.rng.seed(1)
  f.r._attack(f.f.terrain.point)
  self.assertEqual(f.store.state.powers[0][0],0)
  self.assertFalse(any(k.startswith(flaw.PREFIX)for k in flaw._statuses(e.state)))
  self.assertFalse(getattr(e,flaw.ATTR).active)
 def test_kuang_consume_phase_io_keeps_three_and_original_raw_retry_consumes_once(self):
  f,e=self.three((19113100,));f.clock.advance(.8);route(f,19108001,2200);self.assertTrue(e.last_result['accepted'])
  from native_career_phase_sources import catalog
  for _ in range(10):
   raw=self.next_default(f,e);issued=e.authorize(raw)
   if catalog(e,e.stage_row(issued['root'],issued['skill']))[1]:break
   f.r.accepted([raw])
  else:self.fail('Actual damaging Kuang body unavailable')
  before=copy.deepcopy((e.state,f.store.state,f.r.boss));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Kuang flaw consume')):f.r.accepted([raw])
  self.assertEqual((e.state,f.store.state,f.r.boss),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertEqual(self.count(f,e),3)
  f.clock.advance(.26);f.r.accepted([raw]);self.assertEqual(self.count(f,e),2);pump(f,4);self.assertEqual(self.count(f,e),2)
 def test_public_phase_io_cannot_activate_pending_source_or_lose_other_targets(self):
  f,e=self.public();target=f.f.target();f.route(19101001,2201);self.assertTrue(e.last_result['accepted'])
  raw=None
  for _ in range(120):
   f.f.clock.now+=.05
   for packet in f.skills.poll_replies():
    source=e.authorize(packet)
    if source and source['kind']=='default':raw=packet;break
    f.w.accepted([packet])
   if raw is not None:break
  self.assertIsNotNone(raw);before=copy.deepcopy((e.state,f.w.state,f.w.store.state));disk=f.w.store.path.read_bytes()
  with patch.object(f.w.store,'_commit',side_effect=OSError('public flaw source')):f.w.accepted([raw])
  self.assertEqual((e.state,f.w.state,f.w.store.state),before);self.assertEqual(f.w.store.path.read_bytes(),disk);self.assertEqual(self.world_count(f,e,target),0)
  f.f.clock.now+=.26;f.w.accepted([raw]);self.assertEqual(self.world_count(f,e,target),1)
 def test_forged_flaw_layers_stay_invalid_without_gating_canghai_bonus(self):
  f,e=self.ready((19030101,));self.cast(f,e,19030001,2202)
  for _ in range(25):f.clock.advance(.05);f.r.accepted(f.skills.poll_replies())
  self.cast(f,e,19101001,2203);row=flaw._statuses(e.state)[flaw._tag(f.r.boss['actor'])];row['layers']=3
  import native_career_phase_bridge as bridge
  real=bridge.bind_math;seen=[]
  def observe(values,**kw):
   if kw.get('root')==19107001:seen.append(values.get('damage_multiplier',1))
   return real(values,**kw)
  with patch.object(bridge,'bind_math',side_effect=observe):self.cast(f,e,19107001,2204)
  self.assertTrue(seen);self.assertTrue(all(abs(v-1.2)<1e-12 for v in seen));self.assertIsNone(self.count(f,e))
 def test_real_profile_change_revoke_clears_flaw_without_resetting_server_cd(self):
  f,e=self.three();cooldowns=copy.deepcopy(f.r.cooldowns);p=copy.deepcopy(e.profile)
  p['_knack_deco_groups']=[19030101];p['deco_ids']=expand_groups([19030101]);p=enhance_profile(p)
  f.skills.update_profile(p);f.c.profile=p
  self.assertFalse(any(k.startswith(flaw.PREFIX)for k in flaw._statuses(e.state)))
  self.assertEqual(f.r.cooldowns,cooldowns);self.assertEqual(self.count(f,e),0)
 def test_paid_pending_source_nonce_change_never_creates_layers(self):
  f,e=self.ready();route(f,19101001,2205);raw=self.next_default(f,e);f.c.session_nonce='8'*32
  f.r.accepted([raw]);self.assertEqual(self.count(f,e),0)
  self.assertTrue(any(v.get('reason')=='Flaw connection differs from actual paid source Cast'for k,v in f.events if k=='career_entry_phase_committed'))
 def test_first_npc_owner_death_without_previous_cast_scope_is_safe(self):
  f,e=self.ready();self.assertIsNone(e.scope);s=copy.deepcopy(f.store.state);s.powers[0]=(1,s.powers[0][1]);f.store._commit(s);f.effect.powers[0]=s.powers[0]
  f.r.boss['aggro']=True;f.r.boss['next_attack']=f.clock();f.r.rng.seed(1);f.r._attack(f.f.terrain.point)
  self.assertEqual(f.store.state.powers[0][0],0);self.assertFalse(any(k.startswith(flaw.PREFIX)for k in flaw._statuses(e.state)))
 def test_actual_kuang_wuqu_lethal_hit_clears_layers_and_handled_consume_once(self):
  f,e=self.three((19113100,));actor=f.r.boss['actor'];mx=f.r.boss['hp'][1]
  # Arrange one remaining original NPC HP,not a fabricated hit/death receipt.
  d=copy.deepcopy(f.store.state);d.travel['instance']['hp'][str(actor)]=[1,mx];f.store._commit(d);f.r.boss['hp']=(1,mx)
  start=len(f.events);self.cast(f,e,19108001,2206)
  self.assertEqual(f.r.boss['hp'][0],0);self.assertNotIn(flaw._tag(actor),flaw._statuses(e.state))
  self.assertEqual(f.store.state.travel['instance']['dead'].count(actor),1)
  self.assertFalse(any(a.get('kind')=='target_status_change'and a.get('status')=='flaw'for k,v in f.events[start:]if k.endswith('_committed')for a in v.get('unexecuted',())))
 def test_public_same_actor_changed_point_template_or_generation_rejects_old_layers(self):
  for field in('point_id','template_id','generation'):
   with self.subTest(field=field):
    f,e=self.public(count=1);actor=f.f.target();self.world_cast(f,e,19101001,2207,actor);self.assertEqual(self.world_count(f,e,actor),1)
    n=f.w.state['mobs'][actor]
    n[field]=str(n[field])+':new'if field=='point_id'else n[field]+1
    self.assertEqual(self.world_count(f,e,actor),0)
 def test_actual_later_kuang_body_kill_cleans_remaining_layers_without_second_consume(self):
  f,e=self.three((19113100,));f.clock.advance(.8);route(f,19108001,2208)
  from native_career_phase_sources import catalog
  for _ in range(10):
   raw=self.next_default(f,e);i=e.authorize(raw)
   if catalog(e,e.stage_row(i['root'],i['skill']))[1]:break
   f.r.accepted([raw])
  f.r.accepted([raw]);self.assertEqual(self.count(f,e),2)
  actor=f.r.boss['actor'];mx=f.r.boss['hp'][1];d=copy.deepcopy(f.store.state);d.travel['instance']['hp'][str(actor)]=[1,mx];f.store._commit(d);f.r.boss['hp']=(1,mx)
  raw=self.next_default(f,e);f.r.accepted([raw]);self.assertEqual(f.r.boss['hp'][0],0)
  self.assertNotIn(flaw._tag(actor),flaw._statuses(e.state));self.assertEqual(f.store.state.travel['instance']['dead'].count(actor),1)
 def test_actual_career_roundtrip_retires_private_grants_and_new_cast_starts_one(self):
  f,e=self.three();old=copy.deepcopy(flaw._statuses(e.state)[flaw._tag(f.r.boss['actor'])]);powers=copy.deepcopy(f.effect.powers);cd=copy.deepcopy(f.r.cooldowns);original_profile=e.profile
  other=copy.deepcopy(self.profiles[5]);other['_description_semantics_enabled']=True
  f.skills.update_profile(other);f.c.profile=other
  f.skills.update_profile(original_profile);f.c.profile=original_profile
  self.assertFalse(getattr(e,flaw.ATTR).active);self.assertEqual(f.effect.powers,powers);self.assertEqual(f.r.cooldowns,cd)
  self.assertEqual(self.count(f,e),0)
  self.cast(f,e,19120001,2209);self.assertEqual(self.count(f,e),1)
  current=flaw._statuses(e.state)[flaw._tag(f.r.boss['actor'])];self.assertNotEqual(current['proof_key'],old['proof_key'])


if __name__=='__main__':unittest.main()
