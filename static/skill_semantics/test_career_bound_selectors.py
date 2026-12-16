"""Real learned typed172 routes,original raw shapes/native ground/TempStore."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as audit
from native_career_mechanic_state import NAMESPACE
import native_career_umbrella_source as umbrella

class BoundSelectorTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
 def ready(self,career):
  p=dict(copy.deepcopy(self.profiles[career]),_description_semantics_enabled=True)
  f=audit.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  body=f.f.terrain.point;f.r.boss['physical']=(body[0]+500,body[1],body[2],body[3]);f.r.boss['wire']=(body[0]+500,body[1],500,body[3])
  f._answered_ground=set();return f,e
 def ground(self,f):
  for call in f.f.terrain.calls:
   if call['id']in f._answered_ground:continue
   f._answered_ground.add(call['id']);f.f.terrain.results[call['id']]=dict(scene=call['scene'],points=[dict(**q,ok=True,physical_z=1000,wire_z=500,z_factor=2)for q in call['points']])
 def step(self,f,seconds=.01,answer=True):
  if answer:self.ground(f)
  f.clock.advance(seconds);out=f.r.accepted(f.skills.poll_replies());f.outputs.extend(out);return out
 def drain(self,f,seconds=10):
  for _ in range(int(seconds/.05)):self.step(f,.05)
 def hits(self,f,root):return[v for k,v in f.events if k=='dungeon_player_hit'and v.get('spell')==root]
 def public(self,career,group=None):
  from static.combat.test_entry_world import WorldEntryTests
  from native_career_enhancements import enhance_profile
  from native_gameplay import Skills
  from native_movement_state import MovementState
  from native_entry_world import authority
  from native_dungeon_damage import TYPE_WIRES
  from pathlib import Path
  WorldEntryTests.setUpClass();f=WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);w=f.w;c=f.c
  c.npcs.scene='a'*32;w.scene=c.npcs.scene;w.state['scene']=w.scene
  for node in w.state['mobs'].values():node['scene']=w.scene
  profile=copy.deepcopy(self.profiles[career])
  if group is not None:
   from native_knack_effects import expand_groups
   profile['_knack_deco_groups']=[group];profile['deco_ids']=expand_groups([group])
  for i in(2,3,7,8,49,91,*[v[0]for v in TYPE_WIRES.values()]):profile['fight'][i]=0
  p=enhance_profile(dict(profile,_description_semantics_enabled=True));c.profile=p
  for i in(0,1):f.effect.powers[i]=(p['powers'][i],p['powers'][i])
  draft=copy.deepcopy(w.store.state);draft.powers.update({i:f.effect.powers[i]for i in(0,1)});w.store._commit(draft)
  c.role=dict(actor_id=w.mall.actor,career=career,model='00000000');c.session_nonce='actual-public-bound-selector';c.world_mobs=w;c.dungeon=None;c.npcs.map_id=w.map_id
  q=Skills(Path(__file__).resolve().parents[2]/'player_speed_candidate.dat',lambda event,**kw:f.events.append((event,kw)),profile=p,actor=w.mall.actor,clock=f.f.clock,movement=MovementState(w.mall.actor,(1000,1000,500,0)))
  q.skillbar.root=Path(f.f.tmp.name);q.skillbar.path=q.skillbar.root/'source.skillbar.json';q.bind_power_effect(f.effect);c.active[0]=q;f.skills=q;e=q.entry_skills
  e.bind_authority(lambda action,proposal:authority(w,action,proposal));f._answered_ground=set();return f,w,e
 def public_step(self,f,w,seconds=.05):
  for key,scene,points in f.f.terrain.calls:
   if key in f._answered_ground:continue
   f._answered_ground.add(key);f.f.terrain.results[key]=dict(scene=scene,points=[dict(**q,ok=True,physical_z=1000,wire_z=500,z_factor=2)for q in points])
  f.f.clock.now+=seconds;return w.poll_replies()+w.accepted(f.skills.poll_replies())
 def test_public_spin_actual_two_target_batch_same_store_remote_refpoint_and_motion(self):
  from static.combat.test_basic_attack_real_routes import watch_numbers,fallback_rows,decoded_number_rows
  f,w,e=self.public(7);before={a:n['hp'][0]for a,n in w.state['mobs'].items()}
  notices=watch_numbers(w,w.scene,w.mall.actor,w.map_id)
  out=f.route(12108001,1410);self.assertTrue(e.last_result['accepted'],e.last_result)
  for _ in range(30):out.extend(self.public_step(f,w))
  hits=[v for k,v in f.events if k=='world_mob_hit'and v.get('spell')==12108001]
  self.assertEqual({v['actor']for v in hits},set(before));self.assertTrue(all(v['damage']>0 for v in hits))
  self.assertTrue(any(v['resolved']==12108201 for v in hits));self.assertTrue(any(int.from_bytes(p[4:8],'big')==7 for p in out))
  self.assertTrue(getattr(e,umbrella.ATTR).committed)
  self.assertEqual(fallback_rows(notices),decoded_number_rows(out))
 def test_public_retreat_excludes_respawned_old_generation_from_original_area(self):
  f,w,e=self.public(7);f.route(12111001,1411);self.assertTrue(e.last_result['accepted'],e.last_result)
  other=next(a for a in w.state['mobs']if a!=f.f.target());node=w.state['mobs'][other];hp=node['hp'];node['generation']+=1;w.entries[node['point_id']]['generation']=node['generation']
  for _ in range(10):self.public_step(f,w)
  hits=[v for k,v in f.events if k=='world_mob_hit'and v.get('spell')==12111001]
  self.assertEqual({v['actor']for v in hits},{f.f.target()});self.assertEqual(w.state['mobs'][other]['hp'],hp)
 def test_tangmen_star_all_three_original_children_now_positive_no_raw_or_profile_rewrite(self):
  f,e=self.ready(4);before=copy.deepcopy(e.profile);raw=e.row(14101301)['raw_hex']
  for flow in(1401,1402,1403):
   f.route(14101001,flow);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.last_result['flow'],flow);self.drain(f,2)
  hits=self.hits(f,14101001);self.assertEqual([h['resolved']for h in hits],[14101101,14101201,14101301]);self.assertTrue(all(h['damage']>0 for h in hits))
  self.assertEqual(e.profile,before);self.assertEqual(e.row(14101301)['raw_hex'],raw);self.assertEqual(e.row(14101301)['selection']['cooperatorType'],1)
 def test_tangmen_xp_original_three_special_shapes_damage_and_single_original_xp_fee(self):
  f,e=self.ready(4);f.effect.powers[4]=(1000,1000);draft=copy.deepcopy(f.store.state);draft.powers[4]=(1000,1000);f.r._commit(draft)
  before=copy.deepcopy(e.profile);f.route(14400001,1402);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(f.effect.powers[4],(500,1000));self.drain(f,12)
  hits=self.hits(f,14400001);resolved={h['resolved']for h in hits if h['damage']>0}
  self.assertTrue({14400101,14400701,14400801}<=resolved,[(k,v)for k,v in f.events if 'rejected'in k or k=='career_entry_phase_committed'])
  self.assertEqual(f.effect.powers[4],(500,1000));self.assertEqual(e.profile,before)
 def test_retreat_first_origin_damage_then_real_lease_native_return_child_is_utility_only(self):
  f,e=self.ready(7);origin=f.f.terrain.point;f.route(12111001,1403);self.assertTrue(e.last_result['accepted'],e.last_result)
  cd=copy.deepcopy(f.r.cooldowns);self.drain(f,.5)
  self.assertEqual(len(self.hits(f,12111001)),1);self.assertTrue(e.state['status']['career_motion_receipts'])
  f.f.terrain.point=(origin[0]-300,*origin[1:]);f.route(12111001,1404);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[12111201]);self.assertEqual(f.r.cooldowns,cd)
  self.drain(f,.5);self.assertEqual(len(self.hits(f,12111001)),1);self.assertIn('windwall',e.state[NAMESPACE]['7']['statuses'])
  self.assertNotIn('umbrella_return',e.state[NAMESPACE]['7']['statuses'])
 def spin(self):
  f,e=self.ready(7);f.route(12108001,1405);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.step(f,0,False);self.assertTrue(getattr(e,umbrella.ATTR).pending)
  return f,e
 def test_spin_true_first_phase_waits_native_four_points_then_same_store_anchor_and_gather(self):
  f,e=self.spin();body=f.f.terrain.point;hp=f.r.boss['hp'];disk=f.store.path.read_bytes();self.assertEqual(self.hits(f,12108001),[])
  s=getattr(e,umbrella.ATTR);job=next(iter(s.pending.values()));self.assertEqual(job['points'][-1]['x'],body[0]+1200)
  self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.store.path.read_bytes(),disk)
  self.drain(f,.3);self.assertTrue(s.committed);a=next(iter(s.committed.values()))[0]
  self.assertEqual(a.position,(body[0]+1200,body[1],1000,body[3]));self.assertNotEqual(a.position,body)
  self.assertTrue(self.hits(f,12108001));self.assertIn('spin_blink',e.state[NAMESPACE]['7']['statuses'])
  self.assertEqual(e.state[NAMESPACE]['7']['statuses']['spin_blink']['anchor_token'],a.token)
  self.assertTrue(any(k=='career_target_motion_committed'for k,v in f.events))
  self.assertTrue(any(int.from_bytes(p[4:8],'big')==7 for p in f.outputs))
 def test_spin_ref_one_second_phase_uses_same_real_remote_anchor_not_body(self):
  f,e=self.spin();self.drain(f,2)
  hits=self.hits(f,12108001);self.assertTrue(any(h['resolved']==12108201 and h['damage']>0 for h in hits),f.events[-6:])
 def test_spin_hit_empowered_blink_uses_same_cap_original_ground_and_no_own_cooldown(self):
  f,e=self.spin();self.drain(f,.3);blink=e.state[NAMESPACE]['7']['statuses']['spin_blink'];old=copy.deepcopy(f.r.cooldowns)
  f.route(12106001,1406);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(f.r.cooldowns,old)
  self.drain(f,.4);self.assertNotIn('spin_blink',e.state[NAMESPACE]['7']['statuses'])
  self.assertTrue(e.state['status']['career_motion_receipts'])
 def ready_spin_raw(self):
  f,e=self.spin()
  for _ in range(12):
   self.ground(f);f.clock.advance(.01);raw=f.skills.poll_replies()
   bridge_rows=[row for bridge in getattr(e,'_career_target_motion_bridges',{}).values()for row in bridge.rows.values()]
   if raw and any(row.get('notified')for row in bridge_rows):return f,e,raw
   f.r.accepted(raw)
  self.fail('Original spin/gather ground never produced a prepared actual DEFAULT')
 def test_spin_phase_store_failure_keeps_anchor_uncommitted_and_retries_original_raw_once(self):
  f,e,raw=self.ready_spin_raw();s=getattr(e,umbrella.ATTR)
  before=copy.deepcopy((e.state,e.serial,f.r.boss,f.r.rng.getstate(),f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual spin source/gather Store failed')):self.assertEqual(f.r.accepted(raw),[])
  self.assertFalse(s.committed);self.assertEqual((e.state,e.serial,f.r.boss,f.r.rng.getstate(),f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as save:f.r.accepted(retry);self.assertEqual(save.call_count,1)
  self.assertTrue(s.committed);count=len(self.hits(f,12108001));hp=f.r.boss['hp'];f.r.accepted(retry)
  self.assertEqual(len(self.hits(f,12108001)),count);self.assertEqual(f.r.boss['hp'],hp)
 def test_bad_native_spin_ground_and_changed_launch_body_never_create_umbrella_or_damage(self):
  for case in('wrong_scene','moved_body'):
   with self.subTest(case=case):
    f,e=self.spin();s=getattr(e,umbrella.ATTR);hp=f.r.boss['hp'];before=f.store.path.read_bytes();job=next(iter(s.pending.values()))
    self.ground(f)
    if case=='wrong_scene':f.f.terrain.results[job['ticket']]['scene']='b'*32
    else:
     p=f.f.terrain.point;f.f.terrain.point=(p[0]+100,*p[1:])
    self.step(f,.01,False);self.assertFalse(s.committed);self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.store.path.read_bytes(),before)
    self.assertIsNone(e.pending)
 def test_coordinates_or_fake_motion_authority_cannot_obtain_real_spin_blink_capability(self):
  from types import SimpleNamespace
  f,e=self.spin();self.drain(f,.3);a=next(iter(getattr(e,umbrella.ATTR).committed.values()))[0]
  fake=SimpleNamespace(root=umbrella.EMPOWER,controller=e,owner=f.r,cast_plan=None)
  self.assertFalse(umbrella.return_anchor(fake,dict(kind='movement'),a.position))
  self.assertIsNone(umbrella.gather_center(fake,dict(kind='umbrella_gather_request',source_root=umbrella.SPIN,anchor_token=a.token)))
 def test_real_umbrella_blink_lease_expiry_cannot_override_original_healing_gate(self):
  f,e=self.spin();self.drain(f,.3);source=e.state[NAMESPACE]['7']['statuses']['spin_blink'];f.clock.advance(3.01)
  before=f.store.path.read_bytes();f.route(12106001,1407);self.assertFalse(e.last_result['accepted']);self.assertEqual(f.store.path.read_bytes(),before)

if __name__=='__main__':unittest.main()
