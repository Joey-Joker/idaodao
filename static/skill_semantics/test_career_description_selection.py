"""Actual paid inputs/issued phases/primary Stores for two described selectors."""
import copy,math,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import audit_description_forms as audit
from static.skill_semantics import test_career_area_owner as public_fixture
from native_knack_effects import expand_groups
from native_dungeon_damage import TYPE_WIRES

class DescriptionSelectionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.fixture.RuntimeTests.setUpClass();public_fixture.ActualOwnerTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,career,group=None):
  p=copy.deepcopy(self.profiles[career]);p['_description_semantics_enabled']=True
  if group:p['_knack_deco_groups']=[group];p['deco_ids']=expand_groups([group])
  f=fixture.RouteCase(p);self.addCleanup(f.close)
  if career==0:
   from native_zhenwu_shadow import CareerPuppet
   e=f.skills.entry_skills
   f.r.c.shadow=CareerPuppet(dict(actor_id=e.actor,career=0,model='00000000'),lambda *a,**kw:None)
   f.r.c.shadow.on_ground_sample(f.movement)
  return f,f.r,f.skills.entry_skills
 def test_guixuan_actual_four_original_positive_ticks_span_three_seconds(self):
  f,r,e=self.ready(0);times=[];emit=r.emit
  def capture(kind,**fields):
   emit(kind,**fields)
   if kind=='dungeon_player_hit':times.append(f.clock())
  r.emit=capture;audit.route(f,18112101,2501);before=copy.deepcopy(e.profile);f.drain()
  self.assertEqual(len(times),4);self.assertAlmostEqual(times[-1]-times[0],3,places=3)
  self.assertEqual(e.profile,before);self.assertFalse(any(k=='career_description_phase_exception'for k,v in f.events))
 def test_guixuan_pojun_moves_past_stationary_npc_without_controlling_it(self):
  f,r,e=self.ready(0,18112300);audit.route(f,18112101,2502);self.assertEqual(len(e.pending['plan']['stages']),6);audit.pump(f)
  hits=[v for k,v in f.events if k=='dungeon_player_hit'];self.assertEqual(len(hits),1);self.assertGreater(hits[0]['damage'],0)
  self.assertFalse(e.controlled(r.boss['actor']))
  self.assertNotIn(str(r.boss['actor']),e.state['status'].get('career_controls',{}))
 def test_guixuan_pojun_same_npc_in_each_moving_wave_commits_five_hits_once(self):
  from native_career_phase_bridge import quote_player
  f,r,e=self.ready(0,18112300);origin=f.f.terrain.point;before=r.boss['hp'][0];quotes=[];times=[];emit=r.emit
  def capture(kind,**fields):
   emit(kind,**fields)
   if kind=='dungeon_player_hit':times.append(f.clock())
  def quote(phase,*args,**kwargs):
   result=quote_player(phase,*args,**kwargs)
   if phase is not None and phase.issued['root']==18112101:quotes.append((phase.math.damage_factor,result['damage']))
   return result
  r.emit=capture;audit.route(f,18112101,2511);self.assertTrue(e.last_result['accepted'],e.last_result)
  direction=e.pending['plan']['direction'];last=[]
  with patch('native_career_phase_bridge.quote_player',side_effect=quote):
   for _ in range(20):
    if e.pending is None:break
    pending=e.pending;index=pending['index'];stages=pending['plan']['stages']
    if index<len(stages)and stages[index]['skill']==18112201:
     # 目标主动随剑气前进；不改真实选区，不把静止目标误认成必吃五跳。
     distance=400+499*(stages[index]['semantic_ordinal']-1)
     x=origin[0]+math.cos(direction)*distance;y=origin[1]+math.sin(direction)*distance
     r.boss.update(physical=(x,y,*origin[2:]),wire=(round(x),round(y),r.boss['wire'][2],origin[3]),step=None)
    f.clock.advance(max(0,pending['next_at']-f.clock()))
    packets=f.skills.poll_replies();r.accepted(packets)
    if any((e.authorize(p)or{}).get('skill')==18112201 and(e.authorize(p)or{}).get('kind')=='default'for p in packets):last=packets
  hits=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==18112101]
  self.assertEqual(len(hits),5);self.assertEqual([v['resolved']for v in hits],[18112201]*5)
  self.assertTrue(all(v['damage']>0 for v in hits));self.assertEqual([factor for factor,_ in quotes],[1]*5)
  self.assertEqual(before-r.boss['hp'][0],sum(v['damage']for v in hits));self.assertAlmostEqual(times[-1]-times[0],4,places=3)
  self.assertFalse(e.controlled(r.boss['actor']));self.assertTrue(last)
  after=copy.deepcopy((r.boss,r.rng.getstate(),r.store.state));r.accepted(last)
  self.assertEqual((r.boss,r.rng.getstate(),r.store.state),after)
  self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==18112101]),5)
 def test_guixuan_open_position_race_replays_visual_then_all_four_damage_ticks(self):
  import native_career_action_owner as actions
  f,r,e=self.ready(0);audit.route(f,18112101,2510);packets=f.skills.poll_replies()
  self.assertTrue(any((e.authorize(p)or{}).get('skill')==18112301 for p in packets))
  before=copy.deepcopy((r.boss,r.rng.getstate(),r.store.state,e.state,e.serial,r.cooldowns));original=actions._sample
  moved=False
  def sample(owner,context,private):
   nonlocal moved
   value=original(owner,context,private)
   if not moved:
    # 当前受击/施法姿态快照在事务内固定；直接模拟校验读到新的采样。
    moved=True;x,y,z,layer=value;return(x+1,y,z,layer)
   return value
  with patch.object(actions,'_sample',side_effect=sample):self.assertEqual(r.accepted(packets),[])
  self.assertTrue(moved);self.assertTrue(e._career_phase_retries)
  self.assertEqual((r.boss,r.rng.getstate(),r.store.state,e.state,e.serial,r.cooldowns),before)
  f.clock.advance(.26);retry=f.skills.poll_replies();self.assertEqual(retry,packets)
  out=r.accepted(retry)
  self.assertTrue(any(p[4:8]==b'\x00\x00\x01\x5f'and int.from_bytes(p[12:16],'big')==18112301 for p in out))
  audit.pump(f);self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit']),4)
  self.assertEqual(r.cooldowns,before[-1]);self.assertEqual(r.store.state.powers,before[2].powers)
 def test_guixuan_original_phase_store_failure_retries_only_same_damage_instant(self):
  f,r,e=self.ready(0);audit.route(f,18112101,2503)
  # Reach the first real damage DEFAULT,not its original zero enter/open.
  raw=None
  for _ in range(80):
   values=f.skills.poll_replies()
   if any((e.authorize(p)or{}).get('skill')==18112201 and(e.authorize(p)or{}).get('kind')=='default'for p in values):raw=values;break
   r.accepted(values);f.clock.advance(.05)
  self.assertIsNotNone(raw);before=copy.deepcopy((r.boss,r.rng.getstate(),e.state,e.serial));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('isolated Guixuan phase IO')):self.assertEqual(r.accepted(raw),[])
  self.assertEqual((r.boss,r.rng.getstate(),e.state,e.serial),before);self.assertEqual(r.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);r.accepted(retry);hp=r.boss['hp'];r.accepted(retry);self.assertEqual(r.boss['hp'],hp)
 def test_feiyan_private_eleven_true_hits_and_repeat_target_quarter_factor(self):
  f,r,e=self.ready(1);audit.route(f,16106001,2504);self.assertEqual(len(e.pending['plan']['stages']),11);audit.pump(f)
  hits=[v for k,v in f.events if k=='dungeon_player_hit'];self.assertEqual(len(hits),11);self.assertTrue(all(v['damage']>0 for v in hits));self.assertEqual(f.effect.powers[9][0],0)
  self.assertFalse(any(k=='career_description_phase_exception'for k,v in f.events))
 def test_real_public_feiyan_distributes_and_empowered_hits_all_original_targets(self):
  for empowered in(False,True):
   h=public_fixture.ActualOwnerTests();self.addCleanup(h.doCleanups);f,w,e=h.world(1);f.skills.update_profile(e.profile)
   # Production scenes use UUID hex;this older generic world fixture's
   # scene-A placeholder is invalid for the real passive recast owner.
   w.scene=f.c.npcs.scene='a'*32;w.state['scene']=w.scene
   for node in w.state['mobs'].values():node['scene']=w.scene
   for index in(7,8,2,3,49,91,*[a for a,d in TYPE_WIRES.values()]):e.profile['fight'][index]=1
   draft=copy.deepcopy(w.store.state)
   for i in(0,1):draft.powers[i]=(e.profile['powers'][i],e.profile['powers'][i]);f.effect.powers[i]=draft.powers[i]
   w.store._commit(draft)
   if empowered:
    f.route(16102001,2505);self.assertTrue(e.last_result['accepted'],e.last_result)
    f.drain(f.c.fashion_summons.cooldowns[(e.actor,0)]-f.f.clock()+.05)
   start=len(f.events);f.route(16106001,2506);f.drain(10)
   hits=[v for k,v in f.events[start:]if k=='world_mob_hit'];actors=set(w.state['mobs'])
   self.assertEqual({v['actor']for v in hits},actors);self.assertEqual(len(hits),22 if empowered else 11)
 def test_lixian_pojun_current_condition_replaces_only_exact_obsolete_frame(self):
  f,r,e=self.ready(3,13103030);original=copy.deepcopy(e.profile);audit.route(f,13103001,2507)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertAlmostEqual(r.cooldowns[13103001]-f.clock(),15)
  audit.pump(f);self.assertTrue(any(k=='dungeon_player_hit'for k,v in f.events));self.assertEqual(e.profile,original)

if __name__=='__main__':unittest.main()
