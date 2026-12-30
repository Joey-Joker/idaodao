"""Real issued Qisha energy hit/ground/ActionOwner/temporary Store path."""
import copy,math,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from static.combat.test_basic_attack_real_routes import positive_feedback
from static.skill_semantics import audit_description_forms as audit
from native_knack_effects import expand_groups
import native_career_target_motion_bridge as bridge
from native_zhenwu_guixuan_gather import center

class GuixuanGatherTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def pending(self):
  p=copy.deepcopy(self.profiles[0]);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=[18112200];p['deco_ids']=expand_groups([18112200])
  f=fixture.RouteCase(p);self.addCleanup(f.close);r=f.r;e=f.skills.entry_skills
  from native_zhenwu_shadow import CareerPuppet
  f.c.shadow=CareerPuppet(dict(actor_id=e.actor,career=0,model='00000000'),lambda *a,**k:None)
  f.c.shadow.on_ground_sample(f.movement)
  audit.route(f,18112101,2751)
  for _ in range(100):
   raw=f.skills.poll_replies()
   if any((e.authorize(q)or{}).get('skill')==18112201 and(e.authorize(q)or{}).get('kind')=='default'for q in raw):
    before=copy.deepcopy((e.state,r.boss,r.store.state,r.rng.getstate()));disk=r.store.path.read_bytes()
    self.assertEqual(r.accepted(raw),[])
    self.assertEqual((e.state,r.boss,r.store.state,r.rng.getstate()),before);self.assertEqual(r.store.path.read_bytes(),disk)
    rows=getattr(e,bridge.ATTR)[id(r)].rows;self.assertEqual(len(rows),1)
    pending=next(iter(rows.values()))['pending'];return f,r,e,raw,pending
   r.accepted(raw);f.clock.advance(.05)
  self.fail('Actual first Guixuan damage DEFAULT not reached')
 def answer(self,r,p):
  for req in p.job.requests:
   if req.ticket:r.terrain.results[req.ticket]=dict(scene=p.job.authority.scope[2],points=[dict(**q,ok=True,physical_z=req.target.physical[2],wire_z=req.target.physical[2]/2,z_factor=2)for q in req.points])
 def test_gather_endpoint_is_own_energy_center_not_caster_front(self):
  f,r,e,raw,p=self.pending();req=p.job.requests[0];origin=p.job.begin['physical_position']
  self.assertEqual(req.operation,'gather');self.assertAlmostEqual(req.points[-1]['x'],origin[0]-400,delta=1)
  self.assertAlmostEqual(req.points[-1]['y'],origin[1],delta=1)
  self.answer(r,p);self.assertEqual(e.poll(),raw);before=r.boss['hp'][0]
  self.assertTrue(r.accepted(raw));self.assertLess(r.boss['hp'][0],before)
  events=[v for k,v in f.events if k=='career_target_motion_committed'];self.assertEqual(len(events),1);self.assertFalse(events[0]['cancelled'])
  after=copy.deepcopy((r.store.state,r.boss));r.accepted(raw);self.assertEqual((r.store.state,r.boss),after)
 def test_small_source_drift_keeps_the_ground_reply_for_anchored_gather(self):
  f,r,e,raw,p=self.pending();terrain=r.terrain
  terrain.have_sample=False
  self.assertFalse(e.poll())
  terrain.have_sample=True
  x,y,z,layer=terrain.point;terrain.point=(x+30,y,z,layer)
  f.clock.advance(.10);calls=len(terrain.calls);self.answer(r,p)
  self.assertEqual(e.poll(),raw);before=r.boss['hp'][0]
  hits=positive_feedback(r.accepted(raw));hp=r.boss['hp'][0]
  self.assertGreater(before,hp)
  self.assertEqual([h for _,h in hits],[dict(actor=r.boss['actor'],power=0,amount=before-hp,hp=hp)])
  self.assertEqual(len(terrain.calls),calls)
  moves=[v for k,v in f.events if k=='career_target_motion_committed']
  self.assertEqual(len(moves),1);self.assertFalse(moves[0]['cancelled'])
 def test_large_source_drift_releases_damage_before_terrain_reply(self):
  f,r,e,raw,p=self.pending();x,y,z,layer=r.terrain.point
  r.terrain.point=(x+120,y,z,layer);f.clock.advance(.10)
  self.assertLess(f.clock(),p.job.deadline)
  with patch.object(r.terrain,'cancel_height',wraps=r.terrain.cancel_height) as cancel:
   self.assertEqual(e.poll(),raw)
   self.assertEqual([c.args[0] for c in cancel.call_args_list],[q.ticket for q in p.job.requests])
  before=r.boss['hp'][0]
  hits=positive_feedback(r.accepted(raw));hp=r.boss['hp'][0]
  self.assertGreater(before,hp)
  self.assertEqual([h for _,h in hits],[dict(actor=r.boss['actor'],power=0,amount=before-hp,hp=hp)])
  self.assertFalse([k for k,v in f.events if k=='career_target_motion_committed'])
  errors=[a['reason'] for k,v in f.events if k=='career_target_motion_unexecuted' for a in v['actions']]
  self.assertEqual(errors,['Fresh player pose drifted during target query'])
  self.answer(r,p);self.assertFalse(positive_feedback(r.accepted(raw)))
  self.assertEqual(r.boss['hp'][0],hp)
 def test_source_drift_does_not_reuse_ground_for_a_target_that_has_moved(self):
  f,r,e,raw,p=self.pending();x,y,z,layer=r.terrain.point
  r.terrain.point=(x+30,y,z,layer)
  for key in ('physical','wire'):
   x,y,z,layer=r.boss[key];r.boss[key]=(x+20,y,z,layer)
  f.clock.advance(.10);self.assertLess(f.clock(),p.job.deadline)
  with patch.object(r.terrain,'cancel_height',wraps=r.terrain.cancel_height) as cancel:
   self.assertEqual(e.poll(),raw)
   self.assertEqual([c.args[0] for c in cancel.call_args_list],[q.ticket for q in p.job.requests])
  before=r.boss['hp'][0];actor=r.boss['actor']
  hits=positive_feedback(r.accepted(raw));hp=r.boss['hp'][0]
  self.assertGreater(before,hp)
  self.assertEqual([h for _,h in hits],[dict(actor=actor,power=0,amount=before-hp,hp=hp)])
  self.assertFalse([k for k,v in f.events if k=='career_target_motion_committed'])
  errors=[a['reason'] for k,v in f.events if k=='career_target_motion_unexecuted' for a in v['actions']]
  self.assertEqual(errors,['Fresh quote target/action/pose differs from cached geometry'])
  self.answer(r,p);self.assertFalse(positive_feedback(r.accepted(raw)))
  self.assertEqual(r.boss['hp'][0],hp)
 def test_save_failure_preserves_hp_rng_and_ground_requote_uses_same_instant(self):
  f,r,e,raw,p=self.pending();self.answer(r,p);self.assertEqual(e.poll(),raw)
  before=copy.deepcopy((e.state,r.boss,r.store.state,r.rng.getstate()));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('isolated energy same Store failure')):self.assertEqual(r.accepted(raw),[])
  self.assertEqual((e.state,r.boss,r.store.state,r.rng.getstate()),before);self.assertEqual(r.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);self.assertTrue(r.accepted(retry))
  self.assertEqual(len([v for k,v in f.events if k=='career_target_motion_committed']),1)

 def test_late_first_gather_finishes_before_the_next_wave_samples_targets(self):
  from native_dungeon_packets import build_npc_stop
  f,r,e,raw,p=self.pending()
  next_at=e.pending['next_at'];f.clock.now=next_at-.02
  self.answer(r,p);self.assertEqual(e.poll(),raw)
  self.assertTrue(positive_feedback(r.accepted(raw)))
  owner=getattr(e,bridge.ATTR)[id(r)]
  lease=owner.service.active[r.boss['actor']];end=lease['end_at']
  self.assertGreater(end,next_at);first_hp=r.boss['hp'][0]

  f.clock.now=next_at+.001;early=e.poll()
  self.assertFalse(any((e.authorize(packet)or{}).get('ordinal')==3 for packet in early))
  self.assertEqual(e.pending['next_at'],end)
  self.assertEqual(r.boss['hp'][0],first_hp)

  f.clock.now=end+.001;ready=e.poll()
  wave,=[packet for packet in ready if (e.authorize(packet)or{}).get('ordinal')==3]
  self.assertEqual(ready[0],build_npc_stop(r.boss['actor'],lease['path'].wire_path[-1],lease['path'].direction))
  self.assertEqual(r.boss['physical'],lease['path'].physical_path[-1])
  r.accepted([wave])
  second,=[row['pending']for row in owner.rows.values()];self.answer(r,second)
  r.accepted(e.poll());self.assertLess(r.boss['hp'][0],first_hp)
 def test_unissued_center_forgery_and_changed_profile_rejected(self):
  f,r,e,raw,p=self.pending();authority=p.job.authority;action=p.job.requests[0].action
  forged=dict(action,_guixuan_gather_key='arbitrary destination')
  with self.assertRaises(ValueError):center(authority,forged)
  e.profile['_knack_deco_groups']=[]
  with self.assertRaises(ValueError):center(authority,action)
 def test_missing_or_bad_ground_keeps_actual_damage_but_records_unexecuted_gather(self):
  f,r,e,raw,p=self.pending()
  for req in p.job.requests:
   r.terrain.results[req.ticket]=dict(scene=p.job.authority.scope[2],points=[dict(**q,ok=False)for q in req.points])
  self.assertEqual(e.poll(),raw);before=r.boss['hp'][0];self.assertTrue(r.accepted(raw));self.assertLess(r.boss['hp'][0],before)
  self.assertTrue(any(k=='career_target_motion_unexecuted'for k,v in f.events));self.assertFalse(any(k=='career_target_motion_committed'for k,v in f.events))

 def test_each_moving_pulse_keeps_gathered_slow_target_with_integer_terrain_waypoints(self):
  from static.world_mobs.test_world_mob_runtime import request
  for direction in (math.pi,3*math.pi/4):
   with self.subTest(direction=direction):
    p=copy.deepcopy(self.profiles[0]);p['_description_semantics_enabled']=True;p['fight'][37]=100000
    p['_knack_deco_groups']=[18112200];p['deco_ids']=expand_groups([18112200])
    f=fixture.RouteCase(p)
    try:
     audit.prepare_zhenwu(f,18112101)
     raw=request(18112101,2752,f.r.boss['actor'],direction=direction)
     self.assertIsNone(f.r.preflight(0x172,raw))
     f.r.accepted(f.skills.handle_request(0x172,raw)or[])
     audit.pump(f)
     hits=[v for k,v in f.events if k=='dungeon_player_hit']
     gathers=[v for k,v in f.events if k=='career_target_motion_committed']
     self.assertEqual(len(hits),5)
     self.assertEqual(len(gathers),5)
     self.assertTrue(all(v['damage']>0 for v in hits))
     self.assertTrue(all(not v['cancelled']for v in gathers))
    finally:f.close()

 def test_qisha_committed_armored_contact_follows_pose_and_returns_yin(self):
  from native_career_phase_bridge import quote_player
  from static.skill_semantics.test_career_description_selection import DescriptionSelectionTests
  ready=DescriptionSelectionTests()
  ready.profiles=self.profiles
  self.addCleanup(ready.doCleanups)
  first_damage={}
  for armor in (False,True):
   f,r,e=ready.ready(0,18112200)
   r.boss.update(super_armor=armor,control_immune=True)
   f.effect.powers[9]=(0,100)
   r.rng.seed(7)
   seen=[]
   def capture(p,*args,**kwargs):
    result=quote_player(p,*args,**kwargs)
    if p.issued['root']==18112101:
     seen.append((result['damage'],result['dingli_damage'],p.math.hp_damage_factor))
    return result
   with patch('native_career_phase_bridge.quote_player',side_effect=capture):
    audit.route(f,18112101,2753)
    for _ in range(40):
     r.accepted(f.skills.poll_replies())
     if any(k=='dungeon_player_hit'for k,v in f.events):break
     f.clock.advance(.05)
    self.assertTrue(any(k=='dungeon_player_hit'for k,v in f.events),f.events[-6:])
    first_damage[armor]=seen[0][:2]
    self.assertEqual(seen[0][2],2 if armor else 1)
    if armor:
     tag,= [value for name,value in e.state['career_semantics']['0']['statuses'].items() if name.startswith('guixuan_follow:')]
     self.assertEqual((tag['actor'],tag['generation']),(r.boss['actor'],id(r.boss)))
     x,y,z,layer=f.f.terrain.point
     r.boss.update(physical=(x+1200,y,z,layer),wire=(x+1200,y,z/2,layer),step=None)
    audit.pump(f)
   self.assertEqual(f.effect.powers[9][0],50 if armor else 0)
   if armor:self.assertEqual(sum(k=='dungeon_player_hit'for k,v in f.events),5)
  self.assertEqual(first_damage[True],(2*first_damage[False][0],first_damage[False][1]))

 def test_walking_npc_keeps_all_five_qisha_gathers_and_damage(self):
  # 原行走路径的推进（含同一结算写入的中间位）不属于外部位移；聚怪不得因此取消，
  # 否则移动剑气每道 499cm 会把未聚拢的怪留在原地，后续段落全部 actions=0。
  for dx,dy,duration in ((30.0,10.0,1.0),(120.0,0.0,1.0),(60.0,20.0,0.5)):
   with self.subTest(dx=dx,dy=dy,duration=duration):
    p=copy.deepcopy(self.profiles[0]);p['_description_semantics_enabled']=True
    p['_knack_deco_groups']=[18112200];p['deco_ids']=expand_groups([18112200])
    f=fixture.RouteCase(p);self.addCleanup(f.close)
    r=f.r;e=f.skills.entry_skills
    from native_zhenwu_shadow import CareerPuppet
    f.c.shadow=CareerPuppet(dict(actor_id=e.actor,career=0,model='00000000'),lambda *a,**k:None)
    f.c.shadow.on_ground_sample(f.movement)
    node=r.boss;start=tuple(node['physical']);end=(start[0]+dx,start[1]+dy,start[2],start[3])
    node['step']=dict(start=start,end=end,wire_end=(round(end[0]),round(end[1]),round(start[2]/2),start[3]),
                      begin=f.clock(),end_at=f.clock()+duration)
    audit.route(f,18112101,2750);audit.pump(f)
    hits=[v for k,v in f.events if k=='dungeon_player_hit']
    gathers=[v for k,v in f.events if k=='career_target_motion_committed']
    self.assertEqual([v['resolved']for v in hits],[18112201]*5)
    self.assertTrue(all(v['damage']>0 and v['spell']==18112101 for v in hits))
    self.assertEqual(len(gathers),5)
    self.assertTrue(all(not v['cancelled']for v in gathers))
    self.assertTrue(all(len(v['handled'])==1 for v in gathers))


if __name__=='__main__':unittest.main()
