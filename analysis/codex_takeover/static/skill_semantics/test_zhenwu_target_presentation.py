"""通过真实入口验证真武准备动作、目标、绕身路径与驱影时序。"""
import copy,json,math,struct,unittest
from pathlib import Path
from unittest.mock import patch
from static.skill_semantics import test_career_driver_parent as driver_fixture
from static.skill_semantics import test_zhenwu_control_channel as control_fixture
from native_dungeon_packets import _cast_layout
from native_career_motion_owner import _events
import native_career_driver_parent as driver


def casts(packets,skill):
 return [p for p in packets if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==skill]

def events(packet):
 from common_motion_protocol import _one
 n=packet[32];block=packet[38+8*n:-8];at=0;out=[]
 while at<len(block):
  kind=block[at]
  end=at+17 if kind==10 else at+2 if kind==13 else at+3+18*block[at+2]if kind==37 else _one(block,at)
  out.append(block[at:end]);at=end
 return out

class TargetPresentationTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):driver_fixture.DriverParentTests.setUpClass();control_fixture.ControlChannelTests.setUpClass()
 def ready(self,group=None):
  helper=driver_fixture.DriverParentTests();self.addCleanup(helper.doCleanups)
  return (helper,*helper.ready(group))
 def test_heguang_starts_captured_prepare_sword_effects_with_real_target(self):
  h,f,r,e=self.ready();out=f.route(18108001,980);out+=r.accepted(f.skills.poll_replies())
  frames=casts(out,18108001);defaults=[p for p in frames if struct.unpack_from('>H',p,35+8*p[32])[0]&0x100]
  self.assertEqual(len(defaults),1);raw=defaults[0]
  from skill_cast_routines import visual_element_flags
  self.assertTrue(visual_element_flags(struct.unpack_from('>H',raw,35+8*raw[32])[0])&4)
  self.assertEqual(_cast_layout(raw)[0],[r.boss['actor']])
  start=next(v for v in events(raw)if v[0]==1)
  self.assertEqual(tuple(int.from_bytes(start[1+i*3:4+i*3],'big')for i in range(3)),
   r.boss['wire'][:3])
  source=Path('static/skills/7c462b4f1d164eb684a4816cd813365c_driver_resources_204019.jsonl')
  data=next(x['payload']for x in map(json.loads,source.read_bytes().splitlines())if x.get('payload',{}).get('kind')=='zhenwu_visual_resources')
  behavior=next(b for b in data['behaviors']if b['id']==181080)
  effects={c['value']for v in behavior['events']if v['group']=='attacker'and v['usage']==4 for c in v.get('pointer_string_candidates',[])if c.get('value')}
  self.assertTrue({'ZW_air_004_a','ZW_air_020'}<=effects)
 def test_heguang_driver_counts_use_original_approach_and_first_knockdown(self):
  for group,expected,count,strike in ((None,.8,6,18108201),(18108100,.8,9,18108201),(18108300,.8,1,18108105)):
   with self.subTest(group=group):
    h,f,r,e=self.ready(group);h.prime(f,r,e,18108001)
    out=f.route(18102001,981);self.assertEqual(len(casts(out,18108101)),1)
    self.assertFalse(casts(out,strike));s=driver._service(e)
    self.assertEqual(len(s.active['window'].specs),count)
    self.assertTrue(all(abs(x.hold-expected)<1e-6 for x in s.active['window'].specs))
    f.clock.advance(1.19);self.assertFalse(r.accepted(f.skills.poll_replies()))
    times=[];slashes=[]
    for i in range(count):
     f.clock.advance(max(.001,s.active['next_at']-f.clock()+.00001))
     packets=r.accepted(f.skills.poll_replies());times.append(f.clock());slashes+=casts(packets,strike)
     self.assertTrue(all(struct.unpack_from('>H',p,35+8*p[32])[0]==0 for p in casts(packets,18102001)))
     if i==0:self.assertEqual(e.state['status']['career_controls'][str(r.boss['actor'])]['control'],'knockdown')
    self.assertEqual(len(slashes),count)
    for a,b in zip(times,times[1:]):self.assertAlmostEqual(b-a,expected,places=4)
 def test_wuji_has_original_pursuit_before_one_damage_and_one_yin_gain(self):
  h,f,r,e=self.ready();h.prime(f,r,e,18105001);f.route(18102001,982);h.drain(f,r,e)
  x,y,z,layer=f.f.terrain.point;r.boss['physical']=(x+500,y,z,layer);r.boss['wire']=(x+500,y,10,layer)
  before=r.boss['hp'];f.effect.powers[9]=(20,100)
  f.route(18114001,983);out=r.accepted(f.skills.poll_replies())
  lead=casts(out,18115101);self.assertEqual(len(lead),1);self.assertEqual(r.boss['hp'],before)
  self.assertEqual(_cast_layout(lead[0])[0],[r.boss['actor']]);self.assertIn(31,_cast_layout(lead[0])[3])
  self.assertEqual(e.state['status']['career_motion_issued']['endpoint'],(x+500,y,10,layer))
  self.assertEqual(f.effect.powers[9],(20,100))
  out=r.accepted(f.skills.poll_replies());self.assertEqual(len(casts(out,18115201)),1)
  self.assertLess(r.boss['hp'][0],before[0]);self.assertEqual(f.effect.powers[9],(30,100))
 def test_guixuan_puppet_and_caster_use_same_locked_self_heading(self):
  h=control_fixture.ControlChannelTests();self.addCleanup(h.doCleanups);f,r,e=h.ready(private=True)
  original=e.authority
  def authority(kind,value):
   answer=original(kind,value)
   if kind=='snapshot':answer.update(original_native_facing_origin='original-owned-actor-direction-read-only',original_native_facing_radians=math.pi/2)
   return answer
  e.authority=authority;out=h.cast(f,r,e,18112101,target=r.boss['actor'])
  self.assertAlmostEqual(e.pending['plan']['direction'],math.pi/2)
  for _ in range(100):f.clock.advance(.05);out+=r.accepted(f.skills.poll_replies())
  for raw in casts(out,18112301)+casts(out,18112201):
   dirs={v[1]:struct.unpack_from('>f',v,2)[0]for v in events(raw)if v[0]==36}
   self.assertAlmostEqual(dirs[0],math.pi/2,places=5);self.assertAlmostEqual(dirs[1],math.pi/2,places=5)
  from native_zhenwu_shadow import shadow_actor_id
  turns=[p for p in out if int.from_bytes(p[4:8],'big')==0xb and int.from_bytes(p[12:20],'big')==shadow_actor_id(e.actor,1)]
  self.assertEqual(len(turns),3) # 入场、蓄力、唯一施放，后续持续伤害不再转向。
  self.assertTrue(all(abs(struct.unpack_from('>f',p,20)[0]-math.pi/2)<1e-6 for p in turns))
  for raw in casts(out,18112301)+casts(out,18112201):
   routine=struct.unpack_from('>H',raw,35+8*raw[32])[0]
   if routine:self.assertIn(out[out.index(raw)-1],turns)
 def test_weiming_second_input_moves_around_actual_target(self):
  h,f,r,e=self.ready();h.prime(f,r,e,18103001)
  while e.pending:f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.00001));r.accepted(f.skills.poll_replies())
  x,y,z,layer=f.f.terrain.point;r.boss['physical']=(x+250,y,z,layer);r.boss['wire']=(x+250,y,10,layer)
  f.route(18103001,984);out=r.accepted(f.skills.poll_replies());raw=casts(out,18103201)[0]
  self.assertEqual(_cast_layout(raw)[0],[r.boss['actor']])
  move=next(v for v in events(raw)if v[0]==31);pts=[tuple(int.from_bytes(move[5+i*10+j:8+i*10+j],'big')for j in (0,3,6))for i in range(move[4])]
  self.assertEqual(len(pts),4);self.assertEqual(pts[-1][:2],(x+250,y-249))
  self.assertTrue(all(abs(math.dist(p[:2],(x+250,y))-250)<2 for p in pts))
  self.assertEqual([v['resolved']for k,v in f.events if k=='dungeon_player_hit'and v['spell']==18103001],[18103101,18103201])
  # 用实际签发落点作为下一次原生位置，验证任意朝向下后续输入仍在原攻击范围。
  while e.pending:f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.00001));r.accepted(f.skills.poll_replies())
  endpoint=e.state['status']['career_motion_issued']['endpoint'];f.f.terrain.point=(endpoint[0],endpoint[1],z,layer)
  f.route(18103001,989);out=r.accepted(f.skills.poll_replies())
  self.assertEqual(len(casts(out,18103301)),1)
  self.assertEqual([v['resolved']for k,v in f.events if k=='dungeon_player_hit'and v['spell']==18103001],[18103101,18103201,18103301])
 def test_weiming_store_failure_has_no_movement_or_damage(self):
  h,f,r,e=self.ready();f.route(18103001,985);raw=f.skills.poll_replies();before=copy.deepcopy((e.state,r.boss));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('phase failed')):self.assertEqual(r.accepted(raw),[])
  self.assertEqual((e.state,r.boss),before);self.assertEqual(r.store.path.read_bytes(),disk)
  f.clock.advance(.31);out=r.accepted(f.skills.poll_replies())
  self.assertEqual(sum(_cast_layout(p)[3].count(31)for p in casts(out,18103101)),1)
 def test_shadow_continues_remaining_orbit_without_moving_owner(self):
  h,f,r,e=self.ready();h.prime(f,r,e,18103001);f.route(18102001,986);out=r.accepted(f.skills.poll_replies())
  raw=casts(out,18103201)[0];from native_zhenwu_shadow import shadow_actor_id
  self.assertEqual(int.from_bytes(raw[16:24],'big'),shadow_actor_id(e.actor));self.assertTrue(any(v[0]==31 for v in events(raw)))
  self.assertEqual(int.from_bytes(raw[33:41],'big'),r.boss['actor']);h.drain(f,r,e)
  self.assertEqual(len([v for k,v in f.events if k=='career_driver_parent_phase_committed']),4)
 def test_weiming_shadow_still_hits_when_owner_has_retreated(self):
  h,f,r,e=self.ready();h.prime(f,r,e,18103001);f.route(18102001,987)
  x,y,z,layer=f.f.terrain.point;f.f.terrain.point=(x-1000,y,z,layer)
  h.drain(f,r,e)
  hits=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
  self.assertEqual(len(hits),4);self.assertTrue(all(v['damage']>0 for v in hits))
 def test_weiming_outside_original_reach_sends_no_path(self):
  h,f,r,e=self.ready();x,y,z,layer=f.f.terrain.point
  r.boss['physical']=(x+600,y,z,layer);r.boss['wire']=(x+600,y,10,layer);hp=r.boss['hp']
  out=f.route(18103001,988);out+=r.accepted(f.skills.poll_replies())
  self.assertEqual(r.boss['hp'],hp)
  self.assertFalse(any(v[0]==31 for raw in casts(out,18103101)for v in events(raw)))
 def test_other_careers_restore_only_source_proved_prepare_phases(self):
  from static.skill_semantics import test_original_manual_groups as manual
  manual.ManualGroupsTests.setUpClass()
  for career,root,leaf,inputs in ((4,14114001,14114001,1),(9,20002001,20002001,1),(4,14101001,14101301,3)):
   with self.subTest(root=root):
    h=manual.ManualGroupsTests();self.addCleanup(h.doCleanups);f,e=h.ready(career,root);out=[]
    for i in range(inputs):
     f.route(root,990+i);out+=f.r.accepted(f.skills.poll_replies());h.settle(f,e)
    raw=casts(out,leaf);self.assertEqual(len(raw),1)
    self.assertEqual(struct.unpack_from('>H',raw[0],35+8*raw[0][32])[0],0x111)
 def test_original_decoder_accepts_targets_directions_prepare_and_shadow_paths(self):
  import sys
  root=Path(__file__).resolve().parents[2];sys.path[:0]=[str(root/'static'),str(root/'static/mall')]
  import emulate_empty_actor as em
  h,f,r,e=self.ready();out=f.route(18108001,995);out+=r.accepted(f.skills.poll_replies())
  h.prime(f,r,e,18103001,996);out+=f.route(18102001,997);out+=r.accepted(f.skills.poll_replies())
  for raw in casts(out,18108001)+casts(out,18103201):
   cpu=em.CPU(raw[12:]);self.assertEqual(cpu.run(0x3befef0),(0,len(raw)-12))

 def test_fly_destination_is_decoded_into_native_direction_point(self):
  import sys
  root=Path(__file__).resolve().parents[2];sys.path[:0]=[str(root/'static'),str(root/'static/mall')]
  import emulate_empty_actor as em
  h,f,r,e=self.ready();out=f.route(18108001,1001);out+=r.accepted(f.skills.poll_replies())
  raw=next(p for p in casts(out,18108001)if any(v[0]==1 for v in events(p)))
  origin=next(v for v in events(raw)if v[0]==1);cpu=em.CPU(raw[12:])
  self.assertEqual(cpu.run(0x3befef0),(0,len(raw)-12))
  slot=next(em.OUTPUT+0x21a+i*0x111 for i in range(cpu.read(em.OUTPUT+0x219,1))if cpu.read(em.OUTPUT+0x21a+i*0x111,1)==1)
  values=tuple((cpu.read(slot+1+i*3,1)<<16)|cpu.read(slot+2+i*3,2)for i in range(3))
  self.assertEqual(values,tuple(int.from_bytes(origin[1+i*3:4+i*3],'big')for i in range(3)))
  self.assertEqual(values,r.boss['wire'][:3])
  from native_entry_runtime import _snapshot
  caster=_snapshot(r,dict(spell=18108001,flow=1001,target=r.boss['actor']))['wire_position']
  self.assertGreater(math.dist(values[:2],caster[:2]),0)
  for size in range(9):
   short=em.CPU(origin[1:1+size]);short.reg.update(rdx=1,r8=em.STREAM)
   self.assertNotEqual(short.run(0x3bee3e0)[0],0)
  # 原事件写行为+104/108/10c；飞行消费者使用该点减施法者位置。
  native=em.m;index=native.rd(0x2cc5180,1)[0]
  self.assertEqual(native.IB+int.from_bytes(native.rd(0x2cc50f0+4*index,4),'little'),0x2cc39ca)
  self.assertEqual(native.rd(0x2cc3a79,8),bytes.fromhex('f30f118004010000'))
  self.assertEqual(native.rd(0x29fe60b,9),bytes.fromhex('f3440f108004010000'))
  self.assertEqual(native.rd(0x1b2a344,10),bytes.fromhex('f3440f1006f3440f5c00'))

 def test_projectile_flight_time_survives_native_decoder_and_matches_resource(self):
  import sys
  root=Path(__file__).resolve().parents[2];sys.path[:0]=[str(root/'static'),str(root/'static/mall')]
  import emulate_empty_actor as em
  h,f,r,e=self.ready();out=f.route(18108001,1009);out+=r.accepted(f.skills.poll_replies())
  raw=next(p for p in casts(out,18108001)if any(v[0]==8 for v in events(p)))
  event=next(v for v in events(raw)if v[0]==8);self.assertEqual(event,b'\x08\x01\xfe')
  cpu=em.CPU(raw[12:]);self.assertEqual(cpu.run(0x3befef0),(0,len(raw)-12))
  slot=next(em.OUTPUT+0x21a+i*0x111 for i in range(cpu.read(em.OUTPUT+0x219,1))if cpu.read(em.OUTPUT+0x21a+i*0x111,1)==8)
  self.assertEqual(cpu.read(slot+1,2),510)
  for size in range(2):
   short=em.CPU(event[1:1+size]);short.reg.update(rdx=8,r8=em.STREAM)
   self.assertNotEqual(short.run(0x3bee3e0)[0],0)
  data=next(x['payload']for x in map(json.loads,Path('static/skills/bcf07b4dd0ef4ed1a38427a2670a7c09_projectile_resources_220001.jsonl').read_bytes().splitlines())if x.get('payload',{}).get('kind')=='zhenwu_visual_resources')
  from native_career_prepare_visual import FLY_TIME_MS
  for behavior,skill in ((181080,18108001),(141071,14114001)):
   source=next(b for b in data['behaviors']if b['id']==behavior)
   effect=next(v for v in source['events']if v['type']==13 and v['usage']==4)
   time=struct.unpack_from('<f',bytes.fromhex(effect['effect_resource_248']),0x78)[0]
   offset=struct.unpack_from('<f',bytes.fromhex(effect['strike_raw']),0x24)[0]
   self.assertEqual(round(1000*(time+offset)),FLY_TIME_MS[skill])
  # 星雨未配置单枚飞行时长；明确验证本地选择的原阶段终点，不当成原服时序。
  source=next(b for b in data['behaviors']if b['id']==141023)
  self.assertEqual(round(1000*next(v['strikeTime']for v in source['events']if v['usage']==4)),FLY_TIME_MS[14101301])

 def test_prepare_projectiles_of_other_careers_use_actual_target_wire_position(self):
  from static.skill_semantics import test_original_manual_groups as manual
  manual.ManualGroupsTests.setUpClass()
  for career,root,leaf,inputs in ((4,14114001,14114001,1),(9,20002001,20002001,1),(4,14101001,14101301,3)):
   with self.subTest(root=root):
    h=manual.ManualGroupsTests();self.addCleanup(h.doCleanups);f,e=h.ready(career,root);out=[]
    for i in range(inputs):
     f.route(root,1010+i);out+=f.r.accepted(f.skills.poll_replies());h.settle(f,e)
    raw=casts(out,leaf)[0];event=next(v for v in events(raw)if v[0]==1)
    destination=tuple(int.from_bytes(event[1+i*3:4+i*3],'big')for i in range(3))
    self.assertEqual(destination,f.r.boss['wire'][:3])

 def test_heguang_without_target_does_not_commit_normal_cast(self):
  h=control_fixture.ControlChannelTests();self.addCleanup(h.doCleanups);f,w,e=h.ready()
  before=w.store.path.read_bytes()
  raw=control_fixture.public.request(18108001,1,0)
  self.assertIsNone(w.preflight(0x172,raw))
  out=w.accepted(e.handle_entry(18108001,1,0,0)or[])
  self.assertEqual(e.last_result['reason'],'target_required')
  self.assertFalse(casts(out,18108001))
  self.assertIsNone(e.pending)
  self.assertEqual(w.store.path.read_bytes(),before)

 def test_guixuan_failed_store_does_not_emit_shadow_movement(self):
  h=control_fixture.ControlChannelTests();self.addCleanup(h.doCleanups);f,r,e=h.ready(private=True)
  h.cast(f,r,e,18112101,target=r.boss['actor'])
  for _ in range(30):
   f.clock.advance(.05);queued=f.skills.poll_replies()
   if any(p in e.issued and e.issued[p]['ordinal']==2 and e.issued[p]['kind']=='default'for p in queued):break
   r.accepted(queued)
  else:self.fail('Guixuan first DEFAULT not issued')
  before=copy.deepcopy(e.state);disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('wall phase Store failure')):self.assertEqual(r.accepted(queued),[])
  self.assertEqual(e.state,before);self.assertEqual(r.store.path.read_bytes(),disk)

 def test_guixuan_wall_moves_forward_once_in_all_headings_and_branches(self):
  from native_zhenwu_shadow import shadow_actor_id
  for group in (None,18112100,18112200,18112300):
   for direction in (0,math.pi/2,math.pi,-math.pi/2):
    with self.subTest(group=group,direction=direction):
     h=control_fixture.ControlChannelTests();self.addCleanup(h.doCleanups);f,r,e=h.ready(private=True,group=group)
     original=e.authority
     def authority(kind,value):
      answer=original(kind,value)
      if kind=='snapshot':answer.update(original_native_facing_origin='original-owned-actor-direction-read-only',original_native_facing_radians=direction)
      return answer
     e.authority=authority;out=h.cast(f,r,e,18112101,target=r.boss['actor'])
     origin=e.pending['plan']['_career_cast'].original_context['wire_position']
     for _ in range(100):f.clock.advance(.05);out+=r.accepted(f.skills.poll_replies())
     moves=[(raw,v)for raw in casts(out,18112201)for v in events(raw)if v[0]==31]
     self.assertEqual(len(moves),1);raw,move=moves[0];self.assertEqual(move[1],1)
     points=[tuple(int.from_bytes(move[5+i*10+j:8+i*10+j],'big')for j in(0,3,6))for i in range(move[4])]
     self.assertEqual(points[0],origin[:3])
     self.assertEqual(points[-1],(round(origin[0]+400*math.cos(direction)),round(origin[1]+400*math.sin(direction)),origin[2]))
     self.assertGreater((points[-1][0]-origin[0])*math.cos(direction)+(points[-1][1]-origin[1])*math.sin(direction),399)
     self.assertFalse(any(v[0]==31 and v[1]==0 for frame in casts(out,18112201)for v in events(frame)))
     buffs=[p for p in out if int.from_bytes(p[4:8],'big')==0x161 and int.from_bytes(p[12:20],'big')==shadow_actor_id(e.actor,1)]
     self.assertTrue(buffs);self.assertLess(out.index(raw),out.index(buffs[0]))

 def test_heguang_shadow_path_reaches_target_and_tracks_each_slash_after_store(self):
  h,f,r,e=self.ready(18108100);h.prime(f,r,e,18108001)
  x,y,z,layer=f.f.terrain.point;r.boss['physical']=(x+900,y+300,z,layer);r.boss['wire']=(x+900,y+300,10,layer)
  out=f.route(18102001,1002);a=driver._service(e).active;approach=casts(out,18108101)[0]
  move=next(v for v in events(approach)if v[0]==31);self.assertEqual(move[1],1)
  self.assertEqual(tuple(int.from_bytes(move[5+j:8+j],'big')for j in(0,3,6)),(x,y,10))
  before=a['shadow_wire'];self.assertAlmostEqual(math.dist(before[:2],r.boss['wire'][:2]),300,delta=1)
  f.clock.advance(1.201);queued=f.skills.poll_replies();hp=r.boss['hp']
  with patch.object(r.store,'_commit',side_effect=OSError('shadow stage Store failure')):self.assertEqual(r.accepted(queued),[])
  self.assertEqual(a['shadow_wire'],before);self.assertEqual(r.boss['hp'],hp)
  f.clock.advance(.31);out=r.accepted(f.skills.poll_replies());raw=casts(out,18108201)[0]
  move=next(v for v in events(raw)if v[0]==31);self.assertEqual(move[1],1)
  self.assertEqual(tuple(int.from_bytes(move[5+j:8+j],'big')for j in(0,3,6)),before[:3])
  self.assertAlmostEqual(math.dist(a['shadow_wire'][:2],r.boss['wire'][:2]),100,delta=1)
  from native_zhenwu_shadow import shadow_actor_id
  turn=out[out.index(raw)-1];self.assertEqual(int.from_bytes(turn[4:8],'big'),0xb)
  self.assertEqual(int.from_bytes(turn[12:20],'big'),shadow_actor_id(e.actor))
  self.assertFalse(any(v[0]==31 and v[1]==0 for v in events(raw)))

if __name__=='__main__':unittest.main()
