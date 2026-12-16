"""Real634/635/636 source casts,phases and temporary original Stores."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import audit_description_forms as audit
from native_knack_effects import expand_groups
from native_wanxiang_original_core_knacks import GUARD,CORE,QIAN,GUAN,MARKER
import native_career_phase_bridge as phase_bridge
import native_career_tick_owner as tick
import native_career_target_motion_bridge as target_bridge
from static.skill_semantics import test_wanxiang_mechanics as pure
import native_wanxiang_mechanics as base
import native_wanxiang_original_core_knacks as core

class IsolatedCoreConditions(unittest.TestCase):
 """Conditional formulas only;trusted fixture players are not live PvP proof."""
 @classmethod
 def setUpClass(cls):pure.WanxiangTests.setUpClass()
 def setUp(self):
  self.h=pure.WanxiangTests();self.h.setUp();self.h.profile['_description_semantics_enabled']=True
 def choose(self,group):self.h.select(group)
 def apply(self,event,root,**kw):
  h=self.h;c=h.context(root,**kw);before=copy.deepcopy((h.profile,h.state,h.powers,c))
  b=base.evaluate(event,h.profile,h.state,c);q=core.apply(event,h.profile,h.state,c,b)
  self.assertEqual((h.profile,h.state,h.powers,c),before);q.validate(h.profile,h.state,c)
  h.state=q.install(h.state);h.powers.update(q.power_changes());return q
 def test_qian_pojun_multiplayer_only_bounded_condition(self):
  self.choose(11415300)
  for player,count,want in((False,64,1),(None,64,1),(True,1,1),(True,2,1.1),(True,64,1.5),(True,True,1)):
   q=self.apply('before_damage',QIAN,target_is_player=player,player_target_count=count)
   self.assertEqual(q.modifiers.get('damage_multiplier',1),want)
 def test_core_qisha_exact_self_lease_expiry_and_derived_formula(self):
  self.choose(11416100);self.apply('cast',CORE)
  for player,want in((False,1.15),(True,0),(None,1)):
   q=self.apply('before_damage',core.POJUN,target_is_player=player)
   self.assertEqual(q.modifiers.get('damage_multiplier',1),want)
  self.h.now=125
  q=self.apply('before_damage',core.POJUN,target_is_player=False);self.assertEqual(q.modifiers.get('damage_multiplier',1),1)
 def test_core_pojun_player_conditional_cap_tick_and_four_kill_extension(self):
  self.choose(11416300);scope=pure.SCOPE
  targets=[dict(actor=pure.T+i,generation=1,scope=scope,alive=True,enemy=True,target_is_player=True,position=(1000+i,1000,1000,0))for i in range(8)]
  q=self.apply('cast',CORE,hostile_roster_verified=True,hostiles=targets)
  own=self.h.state['career_semantics']['13'];self.assertEqual(own['statuses']['core_armor']['until'],106)
  self.h.now=105;q=self.apply('tick',0,hostile_roster_verified=True,hostiles=targets)
  hits=[a for a in q.actions if a['kind']=='owned_periodic_damage'];self.assertEqual(len(hits),8)
  self.assertTrue(all(a['multiplier']==1.5 and a['coefficient_from_root']==core.POJUN for a in hits))
  for i in range(5):self.apply('hit',core.POJUN,killed=True,target_is_player=True,target=pure.T+i,target_generation=i+1)
  own=self.h.state['career_semantics']['13'];self.assertEqual(own['statuses']['qiankun']['end_at'],137)
  self.assertEqual(own['statuses']['qiankun']['until'],137.251)
  self.assertEqual(own['statuses']['original_core_pojun']['kills'],4)

class OriginalCoreKnackTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,*groups):
  p=copy.deepcopy(self.profiles[13]);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=list(groups);p['deco_ids']=expand_groups(groups)
  f=fixture.RouteCase(p);self.addCleanup(f.close);return f,f.r,f.skills.entry_skills
 def test_guard_qisha_actual_npc_direct_area_spends_all_points_monotonically(self):
  damage=[]
  for points in(0,2,4):
   f,r,e=self.ready(11414100);f.effect.powers[10]=(points,4);r.rng.seed(5);before=r.boss['hp'][0]
   audit.route(f,GUARD,3101);self.assertTrue(e.last_result['accepted'],e.last_result)
   self.assertEqual(f.effect.powers[10][0],0);self.assertLess(r.boss['hp'][0],before)
   self.assertNotIn('guard',e.state['career_semantics']['13']['statuses']);damage.append(before-r.boss['hp'][0])
  self.assertLess(damage[0],damage[1]);self.assertLess(damage[1],damage[2])
 def test_guard_qisha_failed_store_does_not_spend_or_damage(self):
  f,r,e=self.ready(11414100);f.effect.powers[10]=(4,4);before=copy.deepcopy((e.state,e.serial,e.generation,r.boss,r.store.state,r.rng.getstate(),f.effect.powers));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('isolated original direct form Store failure')):audit.route(f,GUARD,3102)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,e.serial,e.generation,r.boss,r.store.state,r.rng.getstate(),f.effect.powers),before);self.assertEqual(r.store.path.read_bytes(),disk)
  audit.route(f,GUARD,3103);self.assertTrue(e.last_result['accepted'],e.last_result)
 def test_core_qisha_extra_three_points_reset_and_exact_first_form_reach_cd(self):
  f,r,e=self.ready(11416100);f.effect.powers[10]=(0,4);r.cooldowns[GUARD]=f.clock()+60
  audit.route(f,CORE,3104);audit.pump(f,1);self.assertEqual(f.effect.powers[10],(4,4));self.assertLessEqual(r.cooldowns[GUARD],f.clock())
  f.clock.advance(1);audit.route(f,GUAN,3105);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[11160902]);self.assertEqual(e.pending['plan']['stages'][0]['row']['selection']['distanceMax'],1300)
  self.assertAlmostEqual(r.cooldowns[GUAN]-f.clock(),15);audit.pump(f,2)
  self.assertNotIn('guan_second',e.state['career_semantics']['13']['statuses']);self.assertFalse(any(k=='career_description_phase_exception'for k,v in f.events))
 def test_core_qisha_guan_contract_also_applies_without_core_buff(self):
  f,r,e=self.ready(11416100);f.effect.powers[10]=(0,4)
  x,y,z,layer=r.boss['physical'];f.f.terrain.point=(x-1100,y,z,layer);before=r.boss['hp'][0]
  audit.route(f,GUAN,3110);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertNotIn('qiankun',e.state['career_semantics']['13']['statuses'])
  self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[11160902])
  self.assertEqual(e.pending['plan']['stages'][0]['row']['selection']['distanceMax'],1300)
  self.assertAlmostEqual(r.cooldowns[GUAN]-f.clock(),15);audit.pump(f,2)
  self.assertLess(r.boss['hp'][0],before);self.assertNotIn('career_motion_issued',e.state['status'])
  self.assertEqual(f.effect.powers[10],(1,4));self.assertNotIn('guan_second',e.state['career_semantics']['13']['statuses'])
 def test_core_qisha_actual_npc_damage_multiplier_through_entry(self):
  damage={}
  for group in(None,11416100):
   f,r,e=self.ready(*([]if group is None else[group]))
   if group:
    audit.route(f,CORE,3114);self.assertTrue(e.last_result['accepted'],e.last_result);audit.pump(f,1)
   before=r.boss['hp'][0];audit.route(f,11160201,3115);self.assertTrue(e.last_result['accepted'],e.last_result)
   audit.pump(f,4);damage[group]=before-r.boss['hp'][0]
  self.assertGreater(damage[None],0)
  self.assertAlmostEqual(damage[11416100]/damage[None],1.15,delta=.01)
 def test_core_wuqu_real_guan_materializes_three_second_disorder_and_control(self):
  f,r,e=self.ready(11416200);audit.route(f,CORE,3111);audit.pump(f,1);f.clock.advance(1)
  audit.route(f,GUAN,3112);self.assertTrue(e.last_result['accepted'],e.last_result);audit.pump(f,2)
  from native_career_target_conditions import values
  conditions=values(e,r.boss['actor'])
  self.assertTrue(conditions.get('deny_qinggong'),conditions)
  self.assertGreater(r.boss.get('career_control_until',0),f.clock())
  self.assertFalse(any(k=='career_description_phase_exception'for k,v in f.events))
 def test_core_pojun_actual_npcs_do_not_fabricate_players_or_periodic_damage(self):
  f,r,e=self.ready(11416300);audit.route(f,CORE,3113);audit.pump(f,1)
  original_hp=r.boss['hp'][0];until=e.state['career_semantics']['13']['statuses']['qiankun']['until']
  audit.pump(f,5.5)
  self.assertEqual(r.boss['hp'][0],original_hp)
  self.assertEqual(e.state['career_semantics']['13']['statuses']['qiankun']['until'],until)
  self.assertFalse(any(k=='career_description_tick_exception'for k,v in f.events))
 def test_core_wuqu_actual_one_second_tick_adds_four_ink_once(self):
  f,r,e=self.ready(11416200);f.effect.powers[9]=(0,100);audit.route(f,CORE,3106)
  self.assertEqual(f.effect.powers[9][0],50);f.clock.advance(1);p=tick.prepare(e);self.assertIsNotNone(p)
  self.assertEqual(p.changes[9][0],54);tick.commit(p);self.assertEqual(f.effect.powers[9][0],54);self.assertIsNone(tick.prepare(e))
 def test_qian_qisha_original_three_numeric_sources_and_whole_cast_immunity(self):
  f,r,e=self.ready(11415100);audit.route(f,QIAN,3107);self.assertTrue(e.last_result['accepted'],e.last_result)
  mapped=[s['row'][MARKER]['source_leaf']for s in e.pending['plan']['stages']if MARKER in s['row']]
  self.assertEqual(mapped,[11160410,11160411,11160412]);self.assertFalse(set(mapped)&set(e.profile['skills']))
  leases=[v for v in e.state['status']['career_effect_leases'].values()if v.get('sequence_owner')];self.assertEqual(len(leases),1)
  captures={};original=phase_bridge.prepare
  def prepare(*args,**kw):
   value=original(*args,**kw)
   if value and value.math:captures[value.issued['ordinal']]=value.math
   return value
  with patch.object(phase_bridge,'prepare',side_effect=prepare):audit.pump(f,10)
  self.assertEqual(len(captures),3);self.assertTrue(all(m.damage_factor==3 for m in captures.values())) # 1.2 original paid-ink boost × current NPC2.5.
  self.assertFalse(any(v.get('sequence_owner')for v in e.state['status']['career_effect_leases'].values()))
 def test_qian_pojun_real_short_charge_gather_same_original_store(self):
  f,r,e=self.ready(11415300);audit.route(f,QIAN,3108);self.assertEqual(e.pending['plan']['stages'][0]['delay'],300)
  pending=None;raw=None
  for _ in range(100):
   raw=f.skills.poll_replies();r.accepted(raw);rows=getattr(e,target_bridge.ATTR,{}).get(id(r))
   if rows and rows.rows:pending=next(iter(rows.rows.values()))['pending'];break
   f.clock.advance(.05)
  self.assertIsNotNone(pending);self.assertEqual(pending.job.requests[0].operation,'wanxiang_gather')
  for request in pending.job.requests:
   if request.ticket:r.terrain.results[request.ticket]=dict(scene=e.scope[2],points=[dict(**q,ok=True,physical_z=request.target.physical[2],wire_z=request.target.physical[2]/2,z_factor=2)for q in request.points])
  self.assertEqual(e.poll(),raw);before=r.boss['hp'][0];self.assertTrue(r.accepted(raw));self.assertLess(r.boss['hp'][0],before)
  result=[v for k,v in f.events if k=='career_target_motion_committed'];self.assertEqual(len(result),1);self.assertFalse(result[0]['cancelled'])

 def test_centered_gather_commits_damage_without_native_facing(self):
  from native_wanxiang_original_attack_knacks import LIUYUN
  from static.combat.test_basic_attack_real_routes import positive_feedback
  for group,root in ((11411100,LIUYUN),(11415300,QIAN)):
   with self.subTest(root=root):
    f,r,e=self.ready(group)
    x,y,z,layer=r.boss['physical'];before=r.boss['hp'][0]
    f.f.terrain.point=(x,y,z,layer);r.boss['wire']=(x,y,int(z/2),layer)
    packets=[];accepted=r.accepted
    def collect(*args,**kwargs):
     out=accepted(*args,**kwargs);packets.extend(out);return out
    with patch.object(r,'accepted',side_effect=collect):
     audit.route(f,root,3116);self.assertTrue(e.last_result['accepted'],e.last_result)
     audit.pump(f)
    hits=[hit for _,hit in positive_feedback(packets) if hit['actor']==r.boss['actor']]
    self.assertTrue(hits)
    self.assertEqual(sum(hit['amount'] for hit in hits),before-r.boss['hp'][0])
    self.assertEqual(hits[-1]['hp'],r.boss['hp'][0])
    self.assertEqual(tuple(r.context['hp'][str(r.boss['actor'])]),r.boss['hp'])
    self.assertEqual(r.boss['physical'],(x,y,z,layer))
    moves=[v for k,v in f.events if k=='career_target_motion_committed']
    self.assertTrue(moves)
    self.assertTrue(all(not v['cancelled'] and v['skipped']==[
     dict(actor=r.boss['actor'],reason='target_already_at_effect_center')] for v in moves))

if __name__=='__main__':unittest.main()
