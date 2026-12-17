"""太白当前群伤原选区、真实公共NPC与临时Store回归。"""
import copy,math,struct,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_bound_selectors as fixture
from static.skill_semantics import test_career_area_owner as spatial
import native_career_area_owner as area
from native_career_cast_bridge import PRECAST_TOLERANCE
import native_taibai_mechanics as tb

# 客户端预输入容差对应的毫秒数。
margin = round(PRECAST_TOLERANCE * 1000)

class CurrentAreaTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.BoundSelectorTests.setUpClass()
 def ready(self,group=None):
  h=fixture.BoundSelectorTests();self.addCleanup(h.doCleanups);f,w,e=h.public(1,group)
  position=f.f.terrain.player_sample()['position'];stop=struct.pack('>IIQQI',41,0xc,0,e.actor,0xc)+struct.pack('>iiiB',*position)
  f.skills.movement.observe(0xc,stop);f.c.movement=f.skills.movement
  f.effect.powers[9]=(0,5);place=spatial.ActualOwnerTests().place
  for n,a in enumerate(sorted(w.state['mobs'])):place(w,a,f.f.terrain.pos,200,n*50)
  return f,w,e,place
 def pump(self,f,w,seconds):
  for _ in range(round(seconds/.05)):
   for key,scene,points in f.f.terrain.calls:
    if key not in f.f.terrain.results:f.f.terrain.results[key]=dict(scene=scene,points=[dict(**q,ok=True,physical_z=1000,wire_z=500,z_factor=2)for q in points])
   w.accepted(f.skills.poll_replies());f.f.clock.now+=.05
 def request(self,f,w,e,root,flow,*,direction=0,target=None):
  raw=spatial.public.fixture.request(root,flow,f.f.target()if target is None else target,direction=direction)
  self.assertIsNone(w.preflight(0x172,raw));packets=f.skills.handle_request(0x172,raw)or[]
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual((e.last_result['spell'],e.last_result['flow']),(root,flow))
  return packets
 def cast(self,f,w,e,root,flow,*,direction=0,target=None):
  w.accepted(self.request(f,w,e,root,flow,direction=direction,target=target))
 def hits(self,f,root):return[v for k,v in f.events if k=='world_mob_hit'and v['spell']==root]
 def issued(self,f,w,e):
  from native_entry_world import snapshot
  for _ in range(100):
   raw=f.skills.poll_replies()
   for p in raw:
    phase=e.authorize(p)
    if phase and phase['kind']=='default':
     return raw,p,snapshot(w,dict(spell=phase['root'],flow=phase['flow'],target=0,observe_only=True))
   w.accepted(raw);f.f.clock.now+=.05
  self.fail('No actual Taibai DEFAULT')
 def test_huifeng_lateral_edges_with_westward_native_heading(self):
  f,w,e,place=self.ready()
  self.cast(f,w,e,tb.HUIFENG,8101,direction=math.pi,target=0)
  raw,packet,ctx=self.issued(f,w,e)
  a,b=sorted(w.state['mobs']);origin=f.f.terrain.pos
  for side in (-1,1):
   place(w,a,origin,-600,side*600)
   place(w,b,origin,-600,side*601)
   self.assertEqual(area.select_targets(w,e,packet,ctx).actors,(a,))
  place(w,a,origin,0,500);place(w,b,origin,1,0)
  self.assertEqual(area.select_targets(w,e,packet,ctx).actors,())
  place(w,a,origin,-1200,0,300);place(w,b,origin,-1201,0)
  self.assertEqual(area.select_targets(w,e,packet,ctx).actors,(a,))
 def test_actual_public_yuluo_both_inputs_hit_two_targets_and_pojun_second_always_fifty(self):
  import native_career_phase_bridge as bridge
  for group in(None,16113300):
   f,w,e,place=self.ready(group);seen=[];original=bridge.quote_player
   def capture(p,*args,**kw):
    if p is not None:seen.append(p.math.damage_factor)
    return original(p,*args,**kw)
   self.cast(f,w,e,tb.YULUO,1);self.pump(f,w,.9)
   with patch.object(bridge,'quote_player',capture):self.cast(f,w,e,tb.YULUO,2);self.pump(f,w,.9)
   hits=self.hits(f,tb.YULUO);self.assertEqual(len(hits),4)
   self.assertEqual({h['actor']for h in hits},set(w.state['mobs']));self.assertTrue(all(h['damage']>0 for h in hits))
   self.assertEqual(set(seen),{1.5 if group else 1});self.assertEqual(f.effect.powers[9],(1,5));self.doCleanups()
 def test_actual_public_pojun_two_targets_outside_base_first_and_second_reach_and_width(self):
  f,w,e,place=self.ready(16113300);actors=sorted(w.state['mobs']);origin=f.f.terrain.pos
  for n,a in enumerate(actors):place(w,a,origin,650,n*50)
  self.cast(f,w,e,tb.YULUO,1);self.pump(f,w,.9)
  for n,a in enumerate(actors):place(w,a,origin,930,250+n*30)
  self.cast(f,w,e,tb.YULUO,2);self.pump(f,w,.9)
  self.assertEqual([h['resolved']for h in self.hits(f,tb.YULUO)],[16113101,16113101,16113201,16113201])
 def test_actual_public_second_rectangle_width_height_layer_generation_and_direction_boundaries(self):
  for group in(None,16113300):
   f,w,e,place=self.ready(group);self.cast(f,w,e,tb.YULUO,1);self.pump(f,w,.9)
   self.cast(f,w,e,tb.YULUO,2,direction=math.pi/2);raw,packet,ctx=self.issued(f,w,e);a,b=sorted(w.state['mobs']);origin=f.f.terrain.pos
   half=300;reach=1000 if group else 800
   place(w,a,origin,half-.1,600);place(w,b,origin,half+.1,600)
   result=area.select_targets(w,e,packet,ctx);self.assertEqual(result.actors,(a,));self.assertEqual(result.source_geometry['width'],half*2)
   place(w,a,origin,0,-100);place(w,b,origin,0,reach+.1);self.assertEqual(area.select_targets(w,e,packet,ctx).actors,(a,))
   place(w,a,origin,0,-100.1);place(w,b,origin,0,reach);self.assertEqual(area.select_targets(w,e,packet,ctx).actors,(b,))
   place(w,a,origin,0,200,301);place(w,b,origin,0,200,0,origin[3]+1);self.assertEqual(area.select_targets(w,e,packet,ctx).actors,())
   place(w,a,origin,0,200);w.state['mobs'][a]['generation']+=1
   result=area.select_targets(w,e,packet,ctx);self.assertEqual(result.actors,());self.assertIn((a,'not_in_accepted_generation_lock'),result.excluded);self.doCleanups()
 def test_actual_public_canglong_origin_rectangle_hits_both_and_one_speed_or_cd_effect(self):
  from native_skill_cooldowns import binding
  f,w,e,place=self.ready(16103100);self.cast(f,w,e,tb.CANGLONG,1);cd=w.cooldowns[binding(tb.CANGLONG)['cd_id']];self.pump(f,w,.5)
  hits=self.hits(f,tb.CANGLONG);self.assertEqual(len(hits),2);self.assertEqual({h['actor']for h in hits},set(w.state['mobs']))
  self.assertEqual(w.cooldowns[binding(tb.CANGLONG)['cd_id']],cd-2)
 def test_canglong_npc_hits_separately_respect_immunity(self):
  import native_entry_world
  f,w,e,place=self.ready()
  vulnerable,immune=sorted(w.state['mobs'])
  w.state['mobs'][immune]['control_immune']=True
  accept,commit=native_entry_world._accept,w.store._commit
  committed_at=[]
  def slow_store(state):
   commit(state)
   f.f.clock.now+=1.25
   committed_at.append(f.f.clock.now)
  def accept_default(owner,packet):
   phase=e.authorize(packet) if owner is w else None
   if phase and phase['root']==tb.CANGLONG and phase['kind']=='default' and not phase.get('done'):
    with patch.object(w.store,'_commit',side_effect=slow_store):return accept(owner,packet)
   return accept(owner,packet)
  self.cast(f,w,e,tb.CANGLONG,73,target=0)
  with patch.object(native_entry_world,'_accept',side_effect=accept_default):self.pump(f,w,.15)
  installed_at,=committed_at
  self.assertEqual({row['actor']for row in self.hits(f,tb.CANGLONG)},{vulnerable,immune})
  own=e.state['buffs']
  floating=own[str(vulnerable)]['1004']
  pressure=own[str(vulnerable)]['1005']
  self.assertEqual((floating['original_lifetime_literal'],pressure['original_lifetime_literal']),(900,1000))
  self.assertAlmostEqual(floating['until'],installed_at+.9)
  self.assertAlmostEqual(pressure['until'],installed_at+1)
  self.assertFalse({'1004','1005'} & own.get(str(immune),{}).keys())
  self.assertTrue(e.controlled(vulnerable))
  self.assertFalse(e.controlled(immune))
 def test_canglong_whiff_bind_starts_after_forward_store_once(self):
  from native_buff_protocol import build_buff_add
  import native_entry_world
  for group in (None, 16103300):
   with self.subTest(group=group):
    f,w,e,place=self.ready(group)
    origin=f.f.terrain.pos
    for index,actor in enumerate(sorted(w.state['mobs'])):place(w,actor,origin,0,300+index*30)
    self.cast(f,w,e,tb.CANGLONG,77,target=0)
    def bind():
     return e.state['buffs'].get(str(e.actor),{}).get('1002')
    self.assertIsNone(bind())
    commit=w.store._commit
    accept=native_entry_world._accept
    accepted=w.accepted
    attempts=[];responses=[]
    def save_canglong(draft):
     if not attempts:
      attempts.append(None)
      raise OSError('苍龙前冲写盘暂缓')
     commit(draft)
     f.f.clock.now+=1
     attempts.append(f.f.clock.now)
    def accept_canglong(owner,packet):
     phase=e.authorize(packet) if owner is w else None
     if (phase and phase['root']==tb.CANGLONG and phase['kind']=='default'
         and phase.get('done') is not True):
      with patch.object(w.store,'_commit',side_effect=save_canglong):
       return accept(owner,packet)
     return accept(owner,packet)
    def observe(raw):
     replies=accepted(raw)
     responses.extend(replies)
     return replies
    with patch.object(native_entry_world,'_accept',side_effect=accept_canglong), patch.object(w,'accepted',side_effect=observe):
     self.pump(f,w,.15)
     self.assertEqual(attempts,[None])
     self.assertIsNone(bind())
     self.pump(f,w,.55)
    failure,committed_at=attempts
    self.assertIsNone(failure)
    packet,= [raw for raw,phase in e.issued.items()
              if phase['root']==tb.CANGLONG and phase['kind']=='default' and phase.get('done') is True]
    current=bind()
    self.assertEqual(current['career_effect_source'],tb.CANGLONG)
    self.assertAlmostEqual(current['until'],committed_at+.8)
    expected=build_buff_add(e.actor,1002,e.actor,current['serial'],800,statuses=((12,1),))
    self.assertEqual(responses.count(expected),1)
    self.assertEqual(self.hits(f,tb.CANGLONG),[])
    self.assertNotIn(expected,w.accepted([packet]))
    self.assertEqual(bind(),current)
    self.doCleanups()
 def test_public_canglong_wuqu_releases_fenglei_at_four_hundred_ms(self):
  f,w,e,place=self.ready(16103100)
  start=f.f.clock.now
  self.cast(f,w,e,tb.CANGLONG,70)
  self.pump(f,w,.25)
  self.assertEqual(len(self.hits(f,tb.CANGLONG)),2)
  f.f.clock.now=start+.4-margin/1000-.001
  raw=spatial.public.fixture.request(tb.FENGLEI,71,f.f.target(),direction=0)
  self.assertIsNone(w.preflight(0x172,raw))
  w.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertFalse(e.last_result['accepted'])
  self.assertIn('苍龙出水公共调息',e.last_result['reason'])
  f.f.clock.now=start+.4-margin/1000
  self.assertGreater(e.state['buffs'][str(e.actor)]['1002']['until'],f.f.clock.now)
  self.cast(f,w,e,tb.FENGLEI,72)
  self.pump(f,w,.15)
  self.assertEqual(len(self.hits(f,tb.FENGLEI)),1)
  row=e.state['buffs'][str(e.actor)]['1002']
  self.assertEqual(row['career_effect_source'],tb.FENGLEI)
  self.assertAlmostEqual(row['until'],start+.4-margin/1000+.6)
 def test_actual_public_round_first_and_canglong_rectangle_use_their_boundary(self):
  from native_entry_world import snapshot
  for root in(tb.YULUO,tb.CANGLONG):
   f,w,e,place=self.ready();raw=self.request(f,w,e,root,1,target=0)
   packet,=[p for p in raw if (phase:=e.authorize(p)) and phase['kind']=='default']
   ctx=snapshot(w,dict(spell=root,flow=1,target=0,observe_only=True))
   a,b=sorted(w.state['mobs']);origin=f.f.terrain.pos
   rear=-100 if root==tb.YULUO else -200
   place(w,a,origin,100,100);place(w,b,origin,rear-1,0)
   self.assertEqual(area.select_targets(w,e,packet,ctx).actors,(a,))
   place(w,a,origin,100,301 if root==tb.YULUO else 201);place(w,b,origin,rear,0)
   self.assertEqual(area.select_targets(w,e,packet,ctx).actors,(b,))
   if root==tb.CANGLONG:
    place(w,a,origin,1800,0);place(w,b,origin,1801,0)
    self.assertEqual(area.select_targets(w,e,packet,ctx).actors,(a,))
   self.doCleanups()
 def test_actual_public_yuluo_second_store_failure_keeps_both_hp_rng_and_sword_then_retries_once(self):
  f,w,e,place=self.ready(16113300);self.cast(f,w,e,tb.YULUO,1);self.pump(f,w,.9);self.cast(f,w,e,tb.YULUO,2)
  from native_buff_protocol import build_buff_remove
  combo=e.state['buffs'][str(e.actor)]['1024']
  self.assertEqual(combo['original_lifetime_literal'],460)
  expired=[build_buff_remove(e.actor,1024,combo['serial'])]
  for actor in sorted(w.state['mobs']):
   first=e.state['buffs'][str(actor)]['1011']
   self.assertEqual(first['original_lifetime_literal'],1395)
   expired.append(build_buff_remove(actor,1011,first['serial']))
  raw,packet,ctx=self.issued(f,w,e);before=copy.deepcopy((w.state,e.state,w.rng.getstate(),w.cooldowns,f.effect.powers));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('Yuluo public area Store')):self.assertEqual(w.accepted(raw),expired)
  self.assertEqual((w.state,e.state,w.rng.getstate(),w.cooldowns,f.effect.powers),before);self.assertEqual(w.store.path.read_bytes(),disk)
  f.f.clock.now+=.31;retry=f.skills.poll_replies();self.assertEqual(retry,[packet]);w.accepted(retry)
  for actor in w.state['mobs']:
   rows=e.state['buffs'][str(actor)]
   for key,ms in (('1002',800),('1011',1000),('1129',300)):
    self.assertAlmostEqual(rows[key]['until'],f.f.clock.now+ms/1000)
  self.assertEqual(len(self.hits(f,tb.YULUO)),4);after=copy.deepcopy((w.state,e.state,w.rng.getstate(),w.cooldowns,f.effect.powers));w.accepted(retry)
  self.assertEqual((w.state,e.state,w.rng.getstate(),w.cooldowns,f.effect.powers),after)

if __name__=='__main__':unittest.main()
