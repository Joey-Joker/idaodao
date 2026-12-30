"""Description effects on real typed requests,paid Entry and original damage.

No closure declaration is used as proof. Tests inspect real pending timing,
original formula results,installed scopes and temporary Store failure replay.
"""
import copy,unittest,struct
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as audit
import native_career_combat_closure as closure
import native_dungeon_damage as damage
import native_shenbing_passive_damage as drinking_damage

class DescriptionCombatClosureTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
 def ready(self,career=8,groups=(),*,level=130):
  p=copy.deepcopy(self.profiles[career]if level==130 else audit.load_profiles(level)[career]);p['_description_semantics_enabled']=True
  if groups:
   from native_knack_effects import expand_groups
   from native_career_enhancements import enhance_profile
   p['_knack_deco_groups']=list(groups);p['deco_ids']=sorted(set(p.get('deco_ids',()))|set(expand_groups(list(groups))));p=enhance_profile(p)
  f=audit.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills;f.effect.powers[9]=(100,100);f.r.boss['super_armor']=False;f.r.rng.seed(1)
  if career==8:
   x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x-100,y,z,l)
  return f,e
 def route(self,f,e,root,flow):
  f.route(root,flow);self.assertTrue(e.last_result['accepted'],e.last_result);return e.pending['plan']
 def impact(self,f,e,root,flow):
  original=damage.quote_player_attack;quotes=[]
  def observe(*args,**kw):
   plan=original(*args,**kw);quotes.append((copy.deepcopy(plan),kw.get('career_modifiers')));return plan
  with patch.object(damage,'quote_player_attack',side_effect=observe),patch.object(drinking_damage,'quote_player_attack',side_effect=observe):self.route(f,e,root,flow);f.drain()
  self.assertTrue(quotes,[(k,v.get('reason'))for k,v in f.events[-5:]])
  return quotes
 def xiao_impact(self,f,e,flow):
  import native_career_phase_bridge as bridge
  from static.skill_semantics.audit_description_forms import pump
  original=bridge.quote_player;quotes=[]
  def observe(*args,**kwargs):
   result=original(*args,**kwargs);quotes.append((args[0].math,result));return result
  with patch.object(bridge,'quote_player',side_effect=observe):
   self.route(f,e,19104001,flow);pump(f,1)
  self.assertTrue(quotes,[(k,v.get('reason'))for k,v in f.events[-5:]])
  f.clock.advance(max(0,f.c.fashion_summons.cooldowns[(e.actor,0)]-f.clock())+.01)
  return quotes
 def issued_default(self,f,e):
  for _ in range(50):
   packets=f.skills.poll_replies();found=[v for v in packets if(e.authorize(v)or{}).get('kind')=='default']
   if found:return found[0]
   f.r.accepted(packets);f.clock.advance(.05)
  self.fail('No actual original DEFAULT phase')
 def positive_default(self,f,e):
  from native_career_sequence import resolve_phase_row
  from native_career_phase_sources import can_damage
  for _ in range(30):
   raw=self.issued_default(f,e);phase=e.authorize(raw);row=resolve_phase_row(e,phase,dict(scope=e.scope))
   if can_damage(e,row):return raw
   f.r.accepted([raw])
  self.fail('Original chain never reached actual positive source')
 def canghai(self,f,e):
  self.route(f,e,19030001,1700);f.clock.advance(1.01);f.r.accepted(f.skills.poll_replies())
  self.assertIn('canghai',e.state['career_semantics']['8']['statuses'])
 def team(self,f,e):
  from native_solo_team import SoloTeam
  f.c.session_nonce='closure-owned-team'
  def member():
   hp=f.store.state.powers[0];mp=f.store.state.powers[1];x,y,z,l=f.f.terrain.point
   return dict(actor=e.actor,name='closure',map_id=f.r.context['map_id'],instance=f.r.context['id'],x=x,y=y,
    hp=hp[0],max_hp=hp[1],mp=mp[0],max_mp=mp[1],career=8,level=e.profile['level'],gongli=0,zhanli=0)
  team=SoloTeam(dict(actor_id=e.actor),f.c.session_nonce,member,f.emit,clock=f.clock);f.c.team=team
  raw=struct.pack('>IIIIQI',29,0x23bd,0,1,e.actor,0x23bd)+b'\0';self.assertTrue(team.handle_request(0x23bd,raw));self.assertNotEqual(team.team_id,0)
  return team
 def public_windfire(self):
  from pathlib import Path
  from static.combat import test_entry_world as public
  from static.skill_semantics import test_career_target_motion_bridge as target_fixture
  from native_career_enhancements import enhance_profile
  from native_knack_effects import expand_groups
  from native_roles import Roles
  from native_dungeon_damage import TYPE_WIRES
  public.WorldEntryTests.setUpClass();p=copy.deepcopy(self.profiles[8]);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=[19030201];p['deco_ids']=sorted(set(p.get('deco_ids',()))|set(expand_groups([19030201])))
  # Declared low-offense owned test character prevents the real112HP mobs
  # dying before pull. NPC original templates/health remain unchanged.
  for i in(2,3,7,8):p['fight'][i]=5
  for i,_ in TYPE_WIRES.values():p['fight'][i]=0
  p=enhance_profile(p);f=public.WorldEntryTests()
  with patch.object(public.fixture.RuntimeTests,'profile',p):f.setUp()
  self.addCleanup(f.doCleanups);f.r=f.w;f.clock=f.f.clock;f.store=f.w.store;e=f.skills.entry_skills
  f.c.npcs.scene='a'*32;f.w.scene_loaded(10011);f.w.poll_replies();f.f.terrain.complete();f.w.poll_replies()
  target_fixture.TargetBridgeTests().facing(f.w) # Synthetic guarded original native-facing fixture,not a live observation.
  f.c.role=dict(actor_id=e.actor,career=8);root=Path(__file__).resolve().parents[2]
  f.c.roles=Roles(root/'player_speed_candidate.dat',Path(f.f.tmp.name)/'closure.roles.json',f.w.emit,lambda *a:None,lambda *a:True,lambda *a:[])
  f.effect.powers[9]=(100,100);f.w.rng.seed(1);f.route(19030001,1750);self.assertTrue(e.last_result['accepted'])
  f.clock.now+=1.01;f.w.accepted(f.skills.poll_replies());self.assertIn('canghai',e.state['career_semantics']['8']['statuses'])
  f.route(19130001,1751);self.assertTrue(e.last_result['accepted'])
  for _ in range(30):
   f.w.accepted(f.skills.poll_replies())
   rows=[v for b in getattr(e,'_career_target_motion_bridges',{}).values()for v in b.rows.values()]
   if rows:return f,e,rows[0]['pending']
   f.clock.now+=.05
  self.fail('Actual two-mob Fenghuo never reached ground pull: '+repr([(k,v.get('reason'))for k,v in f.events[-4:]]))
 def target_ground(self,f,pending):
  import math
  for req in pending.job.requests:
   if req.ticket:f.f.terrain.results[req.ticket]=dict(scene=pending.job.authority.scope[2],points=[dict(**q,ok=True,physical_z=req.target.physical[2],wire_z=math.trunc(req.target.physical[2]/2),z_factor=2)for q in req.points])
 def test_actual_yingji_wuqu_npc_base_damage_original_following_duan_hold(self):
  timings=[];damages=[]
  for groups in ([],[19108100]):
   f,e=self.ready(groups=groups)
   quotes=self.impact(f,e,closure.YINGJI,1701);damages.append(sum(q['damage']for q,m in quotes))
   self.assertGreater(damages[-1],0)
   self.assertNotIn('yingji_link',e.state['career_semantics']['8']['statuses'])
   plan=self.route(f,e,closure.DUAN,1702)
   timings.append([(stage['hold'],stage['delay'],stage['row']['gcdLengths'])for stage in plan['stages']])
  self.assertEqual(damages[0],damages[1]);self.assertEqual(timings[0],timings[1])
 def test_actual_expiry_or_non_wuqu_does_not_grant_following_duan_speed(self):
  for expired in(False,True):
   f,e=self.ready(groups=[19108100]if expired else[]);self.route(f,e,closure.YINGJI,1701);f.drain()
   if expired:f.clock.advance(3.01)
   p=self.route(f,e,closure.DUAN,1702);self.assertTrue(all(closure.MARKER not in s for s in p['stages']))
 def test_true_duan_cast_store_failure_after_wuqu_retries_at_original_timing(self):
  f,e=self.ready(groups=[19108100]);self.route(f,e,closure.YINGJI,1701);f.drain()
  before=copy.deepcopy((e.state,e.generation,f.store.state,f.r.cooldowns,f.effect.powers));request=audit.fixture.request(closure.DUAN,1702,f.r.boss['actor'])
  self.assertIsNone(f.r.preflight(0x172,request))
  with patch.object(f.store,'_commit',side_effect=OSError('following Duan actual Cast Store IO')):
   failed=f.skills.handle_request(0x172,request);self.assertFalse(e.last_result['accepted']);self.assertTrue(failed)
  self.assertEqual((e.state,e.generation,f.store.state,f.r.cooldowns,f.effect.powers),before)
  self.route(f,e,closure.DUAN,1703)
  self.assertNotIn('yingji_link',e.state['career_semantics']['8']['statuses']);self.assertNotIn(closure.MARKER,e.pending['plan']['stages'][0])
 def test_current_canghai_two_roots_have_actual_point7_hold_not_squared_duplicate(self):
  for root in(closure.LANGZI,closure.YINGJI):
   f,e=self.ready();self.canghai(f,e);profile=copy.deepcopy(e.profile);p=self.route(f,e,root,1701)
   self.assertTrue(all(s[closure.MARKER]['multiplier']==.7 for s in p['stages']))
   self.assertTrue(all(s['hold']==s[closure.MARKER]['before']*.7 for s in p['stages']));self.assertEqual(e.profile,profile)
   event=next(v for k,v in reversed(f.events)if k=='career_description_cast_committed'and v['root']==root)
   self.assertFalse(any(a['kind']=='action_hold_adjustment'for a in event['unexecuted']))
 def test_paid_canghai_charge_can_activate_and_adjust_hold_in_same_following_cast_store(self):
  f,e=self.ready();self.route(f,e,19030001,1700);f.clock.advance(1.01)
  # No tick/poll between charge and next real request:the pure candidate
  # settles its already-paid charge in this one following Cast transaction.
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:p=self.route(f,e,closure.LANGZI,1701);self.assertEqual(saves.call_count,1)
  self.assertTrue(all(s[closure.MARKER]['multiplier']==.7 for s in p['stages']))
  self.assertIn('canghai',e.state['career_semantics']['8']['statuses'])
 def test_actual_wuqu_early_activation_near_charge_end_uses_later_owned_generation_once(self):
  f,e=self.ready(groups=[19030001]);self.route(f,e,19030001,1700);f.clock.advance(.9);self.route(f,e,19030001,1701)
  self.assertIn('canghai',e.state['career_semantics']['8']['statuses']);p=self.route(f,e,closure.LANGZI,1702)
  self.assertTrue(all(s[closure.MARKER]['multiplier']==.7 for s in p['stages']))
  self.assertTrue(all(s[closure.MARKER]['origins'][0]['source_flow']==1701 for s in p['stages']))
 def test_real_yingji_qisha_known_nonplayer50percent_preserves_original_quote(self):
  actual=[]
  for group in(None,19108200):
   f,e=self.ready(groups=[]if group is None else[group]);hp=f.r.boss['hp'][0]
   qs=self.impact(f,e,closure.YINGJI,1701);q,mods=qs[-1]
   self.assertEqual(hp-f.r.boss['hp'][0],q['damage']);self.assertGreater(q['damage'],0)
   self.assertEqual(mods.damage_factor,1 if group is None else 1.5);actual.append(q)
  self.assertEqual(actual[0]['hits'][0]['original_fields'],actual[1]['hits'][0]['original_fields'])
  self.assertEqual(actual[0]['hits'][0]['raw_damage'],actual[1]['hits'][0]['raw_damage'])
  self.assertIn(actual[1]['damage'],(int(actual[0]['damage']*1.5),int(actual[0]['damage']*1.5)+1))
 def test_real_yingji_pojun_keeps_kuang_cd_on_hit_miss_store_retry(self):
  from native_skill_cooldowns import binding
  from native_career_phase_guard import poll
  for miss,io in((False,False),(True,False),(False,True)):
   f,e=self.ready(groups=[19108300],level=73 if miss else 130);key=(binding(19108001)or{}).get('cd_id',19108001);until=f.clock()+20;f.r.cooldowns[key]=until
   self.route(f,e,closure.YINGJI,1701);raw=self.issued_default(f,e)
   if miss:f.r.rng.seed(2)
   if io:
    before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers));rng=f.r.rng.getstate()
    with patch.object(f.store,'_commit',side_effect=OSError('yingji pojun actual phase IO')):self.assertEqual(f.r.accepted([raw]),[])
    self.assertEqual(f.r.cooldowns[key],until);self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),rng)
    f.clock.advance(.26);self.assertEqual(poll(e),[raw])
   hp=f.r.boss['hp'];f.r.accepted([raw]);self.assertEqual(f.r.cooldowns[key],until)
   if miss:self.assertEqual(f.r.boss['hp'],hp)
   else:self.assertLess(f.r.boss['hp'][0],hp[0])
   f.r.accepted([raw]);self.assertEqual(f.r.cooldowns[key],until)
 def test_actual_xiao_qisha_nonplayer_cast_fills_and_damage_increases50percent(self):
  actual=[]
  for groups in([],[19107200]):
   f,e=self.ready(groups=groups);f.effect.powers[9]=(13,100);hp=f.r.boss['hp'][0]
   qs=self.xiao_impact(f,e,1701);mods,q=qs[-1];actual.append(q)
   self.assertEqual(f.effect.powers[9],(100 if groups else 13,100))
   self.assertEqual(mods.damage_factor,1.5 if groups else 1);self.assertFalse(mods.force_crit)
   self.assertEqual(hp-f.r.boss['hp'][0],q['damage'])
   self.assertNotIn('next_critical',e.state['career_semantics']['8']['statuses'])
   following=self.impact(f,e,closure.YINGJI,1702)[-1][1]
   self.assertFalse(following.force_crit);self.assertEqual(following.damage_factor,1)
  self.assertEqual(actual[0]['hits'][0]['original_fields'],actual[1]['hits'][0]['original_fields'])
  self.assertEqual(actual[0]['hits'][0]['raw_damage'],actual[1]['hits'][0]['raw_damage'])
  self.assertIn(actual[1]['damage'],(int(actual[0]['damage']*1.5),int(actual[0]['damage']*1.5)+1))
 def test_actual_xiao_qisha_cast_failure_retry_and_replay_fill_once(self):
  f,e=self.ready(groups=[19107200]);f.effect.powers[9]=(0,100)
  before=copy.deepcopy((e.state,e.generation,f.store.state,f.r.cooldowns,f.effect.powers))
  raw=audit.fixture.request(19104001,1701,f.r.boss['actor']);self.assertIsNone(f.r.preflight(0x172,raw))
  with patch.object(f.store,'_commit',side_effect=OSError('xiao qisha Cast Store IO')):f.skills.handle_request(0x172,raw)
  self.assertFalse(e.last_result['accepted'])
  self.assertEqual((e.state,e.generation,f.store.state,f.r.cooldowns,f.effect.powers),before)
  self.route(f,e,19104001,1701);self.assertEqual(f.effect.powers[9],(100,100))
  self.assertEqual(e.pending['plan']['costs'][9],(100,100));self.assertEqual(f.r.boss['hp'][0],700000)
  f.effect.powers[9]=(40,100)
  before=copy.deepcopy((e.state,e.generation,f.store.state,f.r.cooldowns,f.effect.powers))
  f.route(19104001,1701)
  self.assertEqual((e.state,e.generation,f.store.state,f.r.cooldowns,f.effect.powers),before)
 def test_actual_xiao_qisha_phase_failure_retries_damage_without_refilling(self):
  from native_career_phase_guard import poll
  import native_career_phase_bridge as bridge
  f,e=self.ready(groups=[19107200]);f.effect.powers[9]=(0,100);self.route(f,e,19104001,1701)
  self.assertEqual(f.effect.powers[9],(100,100));raw=self.positive_default(f,e)
  f.effect.powers[9]=(40,100)
  self.assertEqual(f.r.accepted([raw]),[])
  for request in f.f.terrain.calls:
   f.f.terrain.results[request['id']]=dict(scene=request['scene'],points=[dict(**p,ok=True,physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z)for p in request['points']])
  before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers));rng=f.r.rng.getstate()
  with patch.object(f.store,'_commit',side_effect=OSError('xiao qisha phase Store IO'))as writes:
   self.assertEqual(f.r.accepted([raw]),[]);self.assertEqual(writes.call_count,1)
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),rng)
  f.clock.advance(.26);self.assertEqual(poll(e),[raw]);seen=[];original=bridge.quote_player
  def quote(p,*args,**kwargs):
   q=original(p,*args,**kwargs);seen.append((p.math,q));return q
  with patch.object(bridge,'quote_player',side_effect=quote):f.r.accepted([raw])
  self.assertTrue(seen);self.assertEqual(seen[0][0].damage_factor,1.5)
  self.assertEqual(before[2]['hp'][0]-f.r.boss['hp'][0],seen[0][1]['damage'])
  self.assertEqual(f.effect.powers[9],(40,100))
  after=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers));f.r.accepted([raw])
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),after)
 def test_actual_xiao_qisha_nonplayer_miss_still_fills_on_cast(self):
  f,e=self.ready(groups=[19107200],level=73);f.effect.powers[9]=(0,100);f.r.rng.seed(2)
  hp=f.r.boss['hp'];qs=self.xiao_impact(f,e,1701)
  self.assertTrue(all(not h['hit']for _,q in qs for h in q['hits']))
  self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.effect.powers[9],(100,100))
  self.assertTrue(all(m.damage_factor==1.5 for m,_ in qs))
 def test_actual_xiao_qisha_keeps_drinking_and_elite_execution(self):
  actual=[]
  for groups in([],[19107200]):
   f,e=self.ready(groups=groups);f.effect.powers[9]=(13,100)
   hp=f.r.boss['hp'];f.r.boss['hp']=(hp[1]//5,hp[1])
   draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=list(f.r.boss['hp']);f.store._commit(draft)
   _,q=self.xiao_impact(f,e,1701)[-1];actual.append(q)
   self.assertTrue(q['career_drinking']['current_force_critical'])
   self.assertTrue(q['hits'][0]['critical'])
  self.assertIn(actual[1]['damage'],(int(actual[0]['damage']*1.5),int(actual[0]['damage']*1.5)+1))
  f,e=self.ready(groups=[19107200]);f.effect.powers[9]=(0,100)
  f.r.boss['hp']=(1,700000);f.r.boss['original_definition']=dict(attributes=dict(enumNpcType='ET_ELITE'))
  draft=copy.deepcopy(f.store.state);maximum=draft.powers[0][1];draft.powers[0]=(maximum//2,maximum)
  draft.powers[4]=(0,draft.powers[4][1]);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=list(f.r.boss['hp']);f.store._commit(draft)
  f.effect.powers[0]=draft.powers[0];f.effect.powers[4]=draft.powers[4]
  self.xiao_impact(f,e,1702)
  self.assertEqual(f.r.boss['hp'][0],0);self.assertEqual(f.effect.powers[9],(100,100))
  self.assertGreater(f.effect.powers[0][0],maximum//2);self.assertGreaterEqual(f.effect.powers[4][0],50)
  self.assertLessEqual(f.r.cooldowns[f.r._cd_key(19104001)],f.clock())
 def test_real_one_member_team_zhuo_qisha_free_cd13_keeps_base_critdamage(self):
  from native_skill_cooldowns import binding
  f,e=self.ready(groups=[19112200]);team=self.team(f,e);baseline=f.r._player(f.f.terrain.point).stats.crit_damage
  p=self.route(f,e,19290001,1701);self.assertEqual(f.effect.powers[9][0],100)
  key=(binding(19290001)or{}).get('cd_id',19290001);self.assertAlmostEqual(f.r.cooldowns[key]-f.clock(),13)
  after=f.r._player(f.f.terrain.point).stats.crit_damage;self.assertEqual(after,baseline)
  leases=e.state['status'].get('career_effect_leases',{});owned=[v for v in leases.values()if v.get('source')==19290001 and v.get('modifiers',{}).get('crit_damage_add')==.1]
  self.assertEqual(owned,[])
  f.clock.advance(30.01);self.assertAlmostEqual(f.r._player(f.f.terrain.point).stats.crit_damage,baseline)
 def test_actual_zhuo_qisha_free_cast_store_failure_retries_cd13_once(self):
  f,e=self.ready(groups=[19112200]);self.team(f,e);base=f.r._player(f.f.terrain.point).stats.crit_damage
  f.effect.powers[9]=(0,100)
  before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.cooldowns));raw=audit.fixture.request(19290001,1701,f.r.boss['actor']);self.assertIsNone(f.r.preflight(0x172,raw))
  with patch.object(f.store,'_commit',side_effect=OSError('zhuo party boon Cast IO')):f.skills.handle_request(0x172,raw)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.cooldowns),before)
  self.assertAlmostEqual(f.r._player(f.f.terrain.point).stats.crit_damage,base)
  self.route(f,e,19290001,1701);self.assertEqual(f.effect.powers[9][0],0);self.assertEqual(f.r._player(f.f.terrain.point).stats.crit_damage,base)
  self.assertAlmostEqual(f.r.cooldowns[f.r._cd_key(19290001)]-f.clock(),13)
 def test_yingji_qisha_real_public_normal_npc_uses_same50percent_consumer(self):
  from static.combat import test_entry_world as public
  public.WorldEntryTests.setUpClass();actual=[]
  for selected in(False,True):
   p=copy.deepcopy(self.profiles[8]);p['_description_semantics_enabled']=True
   if selected:
    from native_knack_effects import expand_groups
    from native_career_enhancements import enhance_profile
    p['_knack_deco_groups']=[19108200];p['deco_ids']=sorted(set(p.get('deco_ids',()))|set(expand_groups([19108200])));p=enhance_profile(p)
   f=public.WorldEntryTests()
   with patch.object(public.fixture.RuntimeTests,'profile',p):f.setUp()
   self.addCleanup(f.doCleanups);f.r=f.w;f.clock=f.f.clock;f.store=f.w.store;e=f.skills.entry_skills;f.w.rng.seed(1)
   qs=self.impact(f,e,closure.YINGJI,1701);q,mods=qs[-1];self.assertGreater(q['damage'],0)
   self.assertEqual(mods.damage_factor,1.5 if selected else 1);actual.append(q)
  self.assertEqual(actual[0]['hits'][0]['original_fields'],actual[1]['hits'][0]['original_fields'])
 def test_actual_pishan_qisha_full_heavy_adds_eighty_percent_and_retries_once(self):
  from native_career_phase_guard import poll
  for ji,armor,factor in ((0,False,1),(0,True,2),(100,True,3.6)):
   f,e=self.ready(3,[13102120]);f.effect.powers[10]=(ji,100);f.r.boss['super_armor']=armor
   self.route(f,e,13102101,1701)
   self.assertFalse(any(v.get('source')==13102101 and v.get('kind')=='superarmor'
                        for v in e.state['status']['career_effect_leases'].values()))
   raw=self.positive_default(f,e)
   before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers));rng=f.r.rng.getstate()
   if ji==100:
    with patch.object(f.store,'_commit',side_effect=OSError('劈山金刚碎写盘失败')):self.assertEqual(f.r.accepted([raw]),[])
    self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),rng)
    f.clock.advance(.26);self.assertEqual(poll(e),[raw])
   observed=[];original=damage.quote_player_attack
   def trace(*args,**kw):
    q=original(*args,**kw);observed.append((q,kw.get('career_modifiers')));return q
   with patch.object(damage,'quote_player_attack',side_effect=trace),patch.object(drinking_damage,'quote_player_attack',side_effect=trace):f.r.accepted([raw])
   self.assertTrue(observed)
   self.assertAlmostEqual(observed[0][1].damage_factor,factor)
   self.assertTrue(all(mod.crit_add==0 for _,mod in observed))
   self.assertLess(f.r.boss['hp'][0],before[2]['hp'][0])
   hp=f.r.boss['hp'];f.r.accepted([raw]);self.assertEqual(f.r.boss['hp'],hp)
 def test_actual_lixian_pojun_both_real_inputs_apply_cd_minus15_once(self):
  from native_skill_cooldowns import binding
  f,e=self.ready(3,[13103030]);key=(binding(13103001)or{}).get('cd_id',13103001)
  plan=self.route(f,e,13103001,1701);original_cd=e.row(13103001)['cdLength']/1000
  self.assertEqual(f.r.cooldowns[key],f.clock()+max(0,original_cd-15));first_cd=f.r.cooldowns[key]
  self.impact_started=[];original=damage.quote_player_attack
  def observe(*args,**kw):
   q=original(*args,**kw);self.impact_started.append(q);return q
  with patch.object(damage,'quote_player_attack',side_effect=observe),patch.object(drinking_damage,'quote_player_attack',side_effect=observe):f.drain()
  self.assertTrue(self.impact_started)
  f.clock.advance(max(0,f.c.fashion_summons.cooldowns[(e.actor,0)]-f.clock())+.01)
  second=self.route(f,e,13103001,1702);self.assertEqual(f.r.cooldowns[key],first_cd);self.assertEqual(len(second['stages']),1)
  f.drain();self.assertEqual(f.r.cooldowns[key],first_cd)
 def test_lixian_qisha_two_actual_npc_inputs_gain_three_hundred_percent(self):
  for groups,factor,expected_loss in (([],1,98),([13103020],4,395)):
   with self.subTest(groups=groups):
    f,e=self.ready(3,groups);f.effect.powers[9]=(0,100)
    for flow in (1701,1702):
     before=f.r.boss['hp'][0]
     quotes=self.impact(f,e,13103001,flow)
     self.assertEqual(quotes[-1][1].damage_factor,factor)
     self.assertEqual(before-f.r.boss['hp'][0],expected_loss)
     f.clock.advance(max(0,f.c.fashion_summons.cooldowns[(e.actor,0)]-f.clock())+.01)
 def test_lixian_pojun_low_and_high_hp_both_inputs_keep_base_damage_and_crit(self):
  for low,selected in((True,True),(False,True),(True,False)):
   f,e=self.ready(3,[13103030]if selected else[])
   if low:
    hp=f.r.boss['hp'];f.r.boss['hp']=(100000,hp[1]);draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[100000,hp[1]];f.store._commit(draft)
   first=self.impact(f,e,13103001,1701)
   f.clock.advance(max(0,f.c.fashion_summons.cooldowns[(e.actor,0)]-f.clock())+.01)
   second=self.impact(f,e,13103001,1702)
   for quotes in(first,second):
    q,m=quotes[-1];self.assertEqual(m.damage_factor,3)
    self.assertEqual(m.crit_add,0)
 def test_actual_kuang_qisha_charge_precast_behavior_only_and_three_bodies_superarmor_x3point5(self):
  from native_career_motion_owner import _events
  def behavior59(p):return [int.from_bytes(v[1:5],'big')for v in _events(p)if v[0]==59]
  for armor in(False,True):
   f,e=self.ready(groups=[19113200]);f.r.boss['super_armor']=armor;x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x-100,y,z,l)
   plan=self.route(f,e,19108001,1701);ids=[s['skill']for s in plan['stages']]
   self.assertEqual(ids,[19108101,19108201,19108201,19108201,19108301]);self.assertEqual(plan['stages'][0]['delay'],300)
   charge=self.issued_default(f,e);self.assertEqual(e.authorize(charge)['skill'],19108101);out=f.r.accepted([charge])
   visuals=[p for p in out if int.from_bytes(p[4:8],'big')==0x15f]
   self.assertEqual(sum(behavior59(p).count(19108401)for p in visuals),1)
   raw=self.positive_default(f,e);observed=[];original=damage.quote_player_attack
   def quote(*a,**kw):
    q=original(*a,**kw);observed.append((q,kw.get('career_modifiers')));return q
   with patch.object(damage,'quote_player_attack',side_effect=quote):body=f.r.accepted([raw])
   self.assertTrue(observed);self.assertEqual(observed[-1][1].damage_factor,3.5 if armor else 1);self.assertGreater(observed[-1][0]['damage'],0)
   # Damage feedback packets carry37;their event31/59 list still parses via
   # the original cast-layout reader. Only the charge was rewritten by68.
   for p in body:
    if int.from_bytes(p[4:8],'big')==0x15f:
     block=p[38:];self.assertNotIn(bytes([59])+int(19108401).to_bytes(4,'big'),block)
 def test_actual_canghai_pojun_two_public_hits_pull_and_stat_speed5percent_same_store(self):
  from native_career_speed_owner import decode
  f,e,p=self.public_windfire();before=copy.deepcopy((f.w.state,f.store.state,e.state,f.effect.powers));self.target_ground(f,p)
  ready=e.poll();self.assertIn(p.raw,ready)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.w.accepted([p.raw]);self.assertEqual(saves.call_count,1)
  self.assertTrue(e.authorize(p.raw)['done']);self.assertIn('canghai',e.state['career_semantics']['8']['statuses'])
  wind=e.state['career_semantics']['8']['statuses']['windfire'];self.assertTrue(all(v==1.05 for v in wind['modifiers'].values()))
  self.assertEqual(len(f.w.state['mobs']),2);self.assertTrue(all(f.w.state['mobs'][a]['hp'][0]<old['hp'][0]for a,old in before[0]['mobs'].items()))
  # Issuance is not arrival. The original owner advances only the issued,
  # grounded server path on its ordinary world tick.
  self.assertTrue(all(f.w.state['mobs'][a]['physical_position']==old['physical_position']for a,old in before[0]['mobs'].items()))
  packets=[v for v in out if len(v)==32 and int.from_bytes(v[4:8],'big')==0xda3 and v[22]==11]
  self.assertTrue(packets);self.assertEqual(decode(packets[-1])['walk'],525);self.assertEqual(decode(packets[-1])['back'],315)
  self.assertEqual(sum(int.from_bytes(v[4:8],'big')==7 for v in out),4) # Stop+Move for each actual NPC.
  f.clock.now+=.3;f.w.poll_replies()
  self.assertTrue(all(f.w.state['mobs'][a]['physical_position']!=old['physical_position']for a,old in before[0]['mobs'].items()))
 def test_actual_multi_hit_pull_io_does_not_move_or_boost_then_original_tick_restores_speed_on_expiry(self):
  from native_career_speed_owner import decode
  from native_career_phase_guard import poll
  f,e,p=self.public_windfire();self.target_ground(f,p);self.assertIn(p.raw,e.poll())
  before=copy.deepcopy((f.w.state,f.store.state,e.state,f.effect.powers));rng=f.w.rng.getstate()
  with patch.object(f.store,'_commit',side_effect=OSError('actual multi target windfire Store IO')):self.assertEqual(f.w.accepted([p.raw]),[])
  self.assertEqual((f.w.state,f.store.state,e.state,f.effect.powers),before);self.assertEqual(f.w.rng.getstate(),rng)
  self.assertFalse(any(b.service.active for b in e._career_target_motion_bridges.values()))
  f.clock.now+=.26;self.assertEqual(poll(e),[p.raw]);out=f.w.accepted([p.raw]);self.assertTrue(out)
  self.assertAlmostEqual(f.w._caster(f.w._sample()).stats.external_attack[0],5*1.05) # 风火5%常驻；违天命10%由实际打击即时分量结算。
  f.clock.now+=16;out=f.w.accepted(f.skills.poll_replies())
  packets=[v for v in out if len(v)==32 and int.from_bytes(v[4:8],'big')==0xda3 and v[22]==11]
  self.assertTrue(packets);self.assertEqual(decode(packets[-1])['walk'],500);self.assertEqual(decode(packets[-1])['back'],300)
  self.assertAlmostEqual(f.w._caster(f.w._sample()).stats.external_attack[0],5) # 风火结束；普通违天命5%仍在后续实际打击即时结算。
  self.assertFalse(any(tag.endswith(':windfire')and f.clock()<v['until']for tag,v in e.state['status']['career_effect_leases'].items()))
 def test_actual_zhuo_wuqu_near_cast_waives_cost_and_requests_only_suppression_clear(self):
  f,e=self.ready(groups=[19112100]);profile=copy.deepcopy(e.profile);self.route(f,e,19290001,1701)
  self.assertEqual(f.effect.powers[9][0],100);self.assertEqual(e.profile,profile)
  event=next(v for k,v in reversed(f.events)if k=='career_description_cast_committed'and v['root']==19290001)
  self.assertTrue(any(a.get('kinds')==['suppression'] and 'native control-source'in a.get('reason','')for a in event['unexecuted']))
 def test_isolated_wuqu_suppression_action_preserves_other_negative_effects(self):
  # There is no original NPC self-debuff producer for these categories yet.
  # This is explicitly an isolated owner-boundary test,not a fake NPC cast.
  from native_career_target_conditions import clear_supported_negative,KEY,POLICY
  from native_career_mechanic_state import profile_fingerprint
  f,e=self.ready(groups=[19112100]);self.route(f,e,19290001,1701);scope=e.scope
  state=copy.deepcopy(e.state);before=copy.deepcopy(e.state);status=state['status'];fp=profile_fingerprint(e.profile)
  status[KEY]={'known':dict(target=e.actor,scope=scope,policy=POLICY,profile=fp,fields={'incoming_damage_multiplier':1.1}),
   'foreign':dict(target=e.actor,scope=(e.actor,999,'foreign',0),policy=POLICY,profile=fp,fields={'disable_qinggong':True})}
  status['career_effect_leases']={'mixed':dict(target=e.actor,scope=scope,modifiers={'external_attack_multiplier':1.1,'external_defense_multiplier':.5,'speed_multiplier':.5,'crit_add':-.2}),
   'foreign':dict(target=e.actor,scope=(e.actor,999,'foreign',0),modifiers={'speed_multiplier':.5})}
  state['buffs'][str(e.actor)]={'999999':dict(id=999999,native=True,definition_captured=False,category='unknown')}
  expected=copy.deepcopy(state)
  result=clear_supported_negative(e,dict(kind='clear_control',source_root=19290001,kinds=['suppression']),state,dict(scope=scope))
  self.assertEqual(e.state,before);self.assertEqual(state,expected);self.assertIsNone(result)
 def test_actual_zhuo_qisha_nonplayer_x4_without_blind(self):
  actual=[]
  for groups in((),(19112200,)):
   f,e=self.ready(groups=groups);qs=self.impact(f,e,19290001,1701)
   self.assertTrue(qs);self.assertTrue(all(m.damage_factor==(4 if groups else 1) for q,m in qs))
   actual.append(qs[-1][0])
   if groups:
    self.assertNotIn(str(f.r.boss['actor']),e.state['status'].get('career_controls',{}))
    hp=f.store.state.powers[0][0];f.r.rng.seed(1);f.r._attack(f.f.terrain.point);self.assertLess(f.store.state.powers[0][0],hp)
  self.assertEqual(actual[0]['hits'][0]['original_fields'],actual[1]['hits'][0]['original_fields'])
 def test_canghai_qisha_actual_nonplayer_without_flaws_requires_active_stance(self):
  import native_career_shendao_flaw as flaw
  for expired in(False,True):
   with self.subTest(expired=expired):
    f,e=self.ready(groups=[19030101]);self.canghai(f,e)
    stance=flaw._statuses(e.state)['canghai']
    self.assertEqual(stance['source'],19030001)
    self.assertLess(f.clock(),stance['until'])
    self.assertFalse(any(tag.startswith(flaw.PREFIX)for tag in flaw._statuses(e.state)))
    if expired:f.clock.advance(stance['until']-f.clock())
    qs=self.impact(f,e,closure.YINGJI,1701)
    for quote,modifiers in qs:self.assertAlmostEqual(modifiers.damage_factor,1 if expired else 1.2)
    self.assertFalse(any(tag.startswith(flaw.PREFIX)for tag in flaw._statuses(e.state)))
    if expired:self.assertNotIn('canghai',flaw._statuses(e.state))
    else:self.assertLess(f.clock(),stance['until'])
    events=[value for event,value in f.events if event=='career_description_phase_committed'
            and value['root']==closure.YINGJI and value['flow']==1701]
    self.assertTrue(events)
    self.assertFalse(any(action.get('fact')=='target_flaw_stacks'
                         for event in events for action in event['unexecuted']))

if __name__=='__main__':unittest.main(verbosity=2)
