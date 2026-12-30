"""真武实际输入、范围控制与归玄持续结算回归；使用隔离角色存档。"""
import copy,struct,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_area_owner as area_fixture
from static.skill_semantics import test_original_manual_groups as manual_fixture
from static.combat.test_entry_world import fixture as public
from native_zhenwu_shadow import CareerPuppet
from native_career_enhancements import enhance_profile
from native_knack_effects import expand_groups
import native_career_tick_owner as tick

class ControlChannelTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  area_fixture.ActualOwnerTests.setUpClass();cls.profiles=area_fixture.ActualOwnerTests.profiles
 def ready(self,private=False,group=None):
  f,w,e=area_fixture.ActualOwnerTests.dungeon(self,0)if private else area_fixture.ActualOwnerTests.world(self,0)
  if group:
   p=enhance_profile(dict(copy.deepcopy(e.profile),_knack_deco_groups=[group],deco_ids=expand_groups([group])))
   w.c.profile=p;e.update_profile(p)
  w.c.shadow=CareerPuppet(dict(actor_id=e.actor,career=0,model='00000000'),lambda *a,**k:None)
  w.c.shadow.initialize((0,0,0,0))
  return f,w,e
 def cast(self,f,w,e,root,flow=1,target=0):
  raw=public.request(root,flow,target);pre=w.preflight(0x172,raw)
  self.assertIsNone(pre)
  packets=w.accepted(e.handle_entry(root,flow,0,target)or[])
  self.assertTrue(e.last_result['accepted'],e.last_result)
  return packets
 def test_liyuan_without_selection_controls_all_nearby_and_finishes_at_original_center(self):
  f,w,e=self.ready();origin=tuple(f.f.terrain.pos);actors=sorted(w.state['mobs'])
  self.assertEqual(len(actors),2)
  for n,actor in enumerate(actors):
   node=w.state['mobs'][actor];node['physical_position']=(origin[0]+100*(n+1),*origin[1:])
  packets=self.cast(f,w,e,18106001)
  self.assertTrue(all(e.controlled(a)for a in actors))
  self.assertEqual({int.from_bytes(p[12:20],'big')for p in packets if int.from_bytes(p[4:8],'big')==7},set(actors))
  self.assertTrue(all(v['fields']['disable_qinggong']for v in e.state['status']['career_target_conditions'].values()))
  f.f.terrain.pos=(origin[0]+2000,*origin[1:]);f.f.clock.now+=4.01
  packets=tick.poll(e)
  for actor in actors:
   self.assertEqual(e.state['status']['career_controls'][str(actor)]['control'],'knockup')
   self.assertIn('1004',e.state['buffs'][str(actor)])
  self.assertEqual(sum(int.from_bytes(p[4:8],'big')==0x161 and int.from_bytes(p[24:28],'big')==1004 for p in packets),2)
 def test_liyuan_respects_radius_layer_and_immunity(self):
  for mode in ('outside','layer','immune'):
   with self.subTest(mode=mode):
    f,w,e=self.ready();origin=tuple(f.f.terrain.pos);actors=sorted(w.state['mobs'])
    for actor in actors:w.state['mobs'][actor]['physical_position']=(origin[0]+100,*origin[1:])
    node=w.state['mobs'][actors[1]]
    if mode=='outside':node['physical_position']=(origin[0]+401,*origin[1:])
    elif mode=='layer':node['physical_position']=(*node['physical_position'][:3],origin[3]+1)
    else:node['control_immune']=True
    self.cast(f,w,e,18106001)
    self.assertTrue(e.controlled(actors[0]));self.assertFalse(e.controlled(actors[1]))
 def test_liyuan_npc_immunity_keeps_lightness_seal_until_original_array_expiry(self):
  from native_career_target_conditions import KEY,restrictions
  for immunity in ('control_immune','super_armor','superarmor','super_armor_until'):
   with self.subTest(immunity=immunity):
    f,w,e=self.ready();origin=tuple(f.f.terrain.pos);actor=sorted(w.state['mobs'])[0]
    node=w.state['mobs'][actor];node['physical_position']=(origin[0]+100,*origin[1:])
    node[immunity]=e.clock()+10 if immunity=='super_armor_until' else True
    self.cast(f,w,e,18106001)
    end=e.state['career_semantics']['0']['statuses']['liyuan_area']['until']
    slot=f'{actor}:18106001:liyuan_seal';seal=e.state['status'][KEY][slot]
    self.assertEqual((seal['target'],seal['source'],seal['generation']),(actor,18106001,node['generation']))
    self.assertEqual(seal['fields'],{'disable_qinggong':True});self.assertEqual(seal['until'],end)
    self.assertTrue(restrictions(e,actor)['deny_qinggong']);self.assertFalse(e.controlled(actor))
    self.assertNotIn('1004',e.state.get('buffs',{}).get(str(actor),{}))
    f.f.clock.now+=1.1;tick.poll(e)
    self.assertAlmostEqual(e.state['status'][KEY][slot]['until'],end)
    self.assertTrue(restrictions(e,actor)['deny_qinggong']);self.assertFalse(e.controlled(actor))
    f.f.clock.now=end
    self.assertFalse(restrictions(e,actor)['deny_qinggong'])
    tick.poll(e)
    self.assertFalse(e.controlled(actor));self.assertFalse(restrictions(e,actor)['deny_qinggong'])
    self.assertNotIn('1004',e.state.get('buffs',{}).get(str(actor),{}))
    self.doCleanups()
 def test_liyuan_failed_store_does_not_stop_targets_or_leave_controls(self):
  f,w,e=self.ready();before=copy.deepcopy((e.state,w.state));disk=w.store.path.read_bytes()
  raw=public.request(18106001,1,0);self.assertIsNone(w.preflight(0x172,raw))
  with patch.object(w.store,'_commit',side_effect=OSError('control Store failure')):
   packets=w.accepted(e.handle_entry(18106001,1,0,0)or[])
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,w.state),before)
  self.assertEqual(w.store.path.read_bytes(),disk);self.assertFalse(any(int.from_bytes(p[4:8],'big')==7 for p in packets))
 def test_liyuan_later_entry_uses_remaining_lifetime(self):
  f,w,e=self.ready();origin=tuple(f.f.terrain.pos);actor=sorted(w.state['mobs'])[0]
  w.state['mobs'][actor]['physical_position']=(origin[0]+600,*origin[1:])
  self.cast(f,w,e,18106001);self.assertFalse(e.controlled(actor))
  end=e.state['career_semantics']['0']['statuses']['liyuan_area']['until']
  w.state['mobs'][actor]['physical_position']=(origin[0]+100,*origin[1:]);f.f.clock.now+=1.1
  tick.poll(e);self.assertTrue(e.controlled(actor))
  self.assertEqual(e.state['status']['career_controls'][str(actor)]['until'],end)
 def test_liyuan_private_control_and_finish_need_no_selection(self):
  f,w,e=self.ready(private=True);actor=w.boss['actor']
  self.cast(f,w,e,18106001);self.assertTrue(e.controlled(actor))
  f.clock.advance(4.01);tick.poll(e)
  self.assertEqual(e.state['status']['career_controls'][str(actor)]['control'],'knockup')
  self.assertIn('1004',e.state['buffs'][str(actor)])
 def test_original_liyuan_backstep_keeps_immediate_control_and_original_array_center(self):
  from native_career_motion_owner import _events
  from native_entry_motion import jobs
  from native_entry_runtime import _snapshot
  from native_entry_world import snapshot
  for private in (False,True):
   with self.subTest(private=private):
    f,w,e=self.ready(private=private)
    f.skills.update_profile(e.profile)
    terrain=w.terrain;clock=w.clock
    origin=tuple(terrain.point if private else terrain.pos)
    target=w.boss['actor']if private else sorted(w.state['mobs'])[0]
    if not private:w.state['mobs'][target]['physical_position']=(origin[0]+100,*origin[1:])
    root=18106001;flow=392;direction=0 if private else 1.5707963267948966
    ctx=(_snapshot if private else snapshot)(w,dict(spell=root,flow=flow,target=0,observe_only=True))
    e.scope=ctx['scope'];e.state=e.fresh_state(e.scope)
    e.state['status'].update(control_actor=e.actor,control_until=clock()+2)
    self.assertTrue(e.controlled(e.actor))
    raw=public.request(root,flow,0,direction=direction)
    self.assertIsNone(w.preflight(0x172,raw))
    packets=w.accepted(f.skills.handle_request(0x172,raw)or[])
    self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertFalse(e.controlled(e.actor));self.assertTrue(e.controlled(target))
    area=copy.deepcopy(e.state['career_semantics']['0']['statuses']['liyuan_area'])
    self.assertEqual(tuple(area['position']),origin)
    for _ in range(30):
     packets+=w.accepted(f.skills.poll_replies())
     if jobs(w):break
     clock.now+=.05
    self.assertTrue(jobs(w),'paid original first phase never requested a grounded backstep')
    job,=jobs(w).values()
    self.assertEqual(job['phase']['skill'],root)
    self.assertEqual(job['phase']['ordinal'],1)
    self.assertEqual(job['behavior'],181060)
    self.assertTrue(job['ticket'])
    self.assertEqual(len(job['points']),4)
    self.assertFalse(any(v[0]==31 for p in packets if int.from_bytes(p[4:8],'big')==0x15f for v in _events(p)))
    x,y=origin[:2];endpoint=(x-400,y)if private else(x,y-400)
    self.assertEqual((job['points'][-1]['x'],job['points'][-1]['y']),endpoint)
    wz=10 if private else 500
    terrain.results[job['ticket']]=dict(scene=e.scope[2],points=[dict(p,ok=True,physical_z=origin[2],wire_z=wz)for p in job['points']])
    out=w.accepted([job['packet']])
    move=[(p,v)for p in out if int.from_bytes(p[4:8],'big')==0x15f for v in _events(p)if v[0]==31]
    (visual,path),=move
    self.assertEqual(int.from_bytes(visual[12:16],'big'),root)
    self.assertEqual((path[1],path[4]),(0,2))
    self.assertEqual(tuple(int.from_bytes(path[i:i+3],'big')for i in (15,18)),endpoint)
    self.assertEqual(e.state['career_semantics']['0']['statuses']['liyuan_area'],area)
    self.assertEqual(w.accepted([job['packet']]),[])
 def test_rejected_backstep_terrain_keeps_the_original_phases_and_array(self):
  from native_dungeon_packets import _cast_layout
  from native_entry_motion import jobs,poll
  f,w,e=self.ready()
  root=18106001
  self.cast(f,w,e,root)
  for _ in range(30):
   w.accepted(f.skills.poll_replies())
   if jobs(w):break
   f.f.clock.now+=.05
  job,=jobs(w).values()
  f.f.terrain.complete(ok=False)
  out=poll(w)
  self.assertIn(job['packet'],out)
  self.assertTrue(job['phase']['done'])
  self.assertFalse(jobs(w))
  out+=f.drain(seconds=2)
  phases=[(int.from_bytes(p[12:16],'big'),_cast_layout(p)[3])for p in out if int.from_bytes(p[4:8],'big')==0x15f]
  self.assertIn(18107001,[skill for skill,_ in phases])
  self.assertFalse(any(31 in events for _,events in phases))
  self.assertIn('liyuan_area',e.state['career_semantics']['0']['statuses'])
 def test_guixuan_one_launch_with_four_or_five_damage_instants(self):
  for group,count,buff in ((None,4,181125),(18112100,4,181125),(18112300,5,181128)):
   with self.subTest(group=group):
    f,w,e=self.ready(private=True,group=group);packets=self.cast(f,w,e,18112101,target=w.boss['actor'])
    plan=e.pending['plan'];self.assertEqual(len(plan['stages']),count+1)
    for _ in range(140):
     packets.extend(w.accepted(f.skills.poll_replies()));f.clock.advance(.05)
    bodies=[p for p in packets if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==18112201]
    routines=[struct.unpack_from('>H',p,35+8*p[32])[0]for p in bodies]
    self.assertEqual(sum(bool(v&0x100)for v in routines),1,routines)
    self.assertEqual(routines.count(0),count-1,routines)
    if group in(18112100,18112300):
     original_behavior=181123 if group==18112100 else 181125
     self.assertTrue(any(b'\x3b'+struct.pack('>i',original_behavior)in p for p in bodies))
    if group in (18112100,18112300):self.assertEqual(plan['stages'][1]['delay'],500)
    self.assertEqual(sum(int.from_bytes(p[4:8],'big')==0x161 and int.from_bytes(p[24:28],'big')==buff for p in packets),1)
    self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==18112101]),1 if group==18112300 else count)
 def test_weiming_five_manual_inputs_reopen_while_moving(self):
  manual_fixture.ManualGroupsTests.setUpClass();helper=manual_fixture.ManualGroupsTests();self.addCleanup(helper.doCleanups)
  f,e=helper.ready(0,18103001);original=f.f.terrain.player_sample;reads=[]
  def moving(*args):
   value=original(*args);offset=len(reads)%5;reads.append(value);x,y,z=value['physical_position']
   return dict(value,physical_position=(x+offset,y,z),position=(value['position'][0]+offset,*value['position'][1:]))
  with patch.object(f.f.terrain,'player_sample',side_effect=moving):
   for i in range(5):
    with f.r.wudu_entry_pose():f.route(18103001,810+i)
    self.assertTrue(e.last_result['accepted'],e.last_result);helper.settle(f,e)
    if i<4:self.assertIn(18103001,e._career_recast_views)
  self.assertEqual([v['resolved']for v in helper.hits(f,18103001)],[18103101,18103201,18103301,18103401,18103501])
  self.assertFalse(any(k=='career_description_tick_rejected'for k,v in f.events))

if __name__=='__main__':unittest.main()
