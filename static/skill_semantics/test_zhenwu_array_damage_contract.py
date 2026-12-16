"""动愈七杀通过真实施放、周期报价、NPC扣血及临时Store验收。"""
import copy,struct,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_driver_parent as fixture
import native_career_tick_owner as tick
from native_zhenwu_array_damage import MARK_BUFF,MARK_FIELD,MARK_MS,POLICY


class ArrayDamageContractTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.DriverParentTests.setUpClass();cls.profile=fixture.DriverParentTests.profile
 ready=fixture.DriverParentTests.ready

 def cast(self,group=18109601):
  f,r,e=self.ready(group);f.effect.powers[3]=(20,100)
  f.route(18109501,111);self.assertTrue(e.last_result['accepted'],e.last_result)
  return f,r,e

 def test_qisha_damage_once_per_second_without_dingli_recovery(self):
  from native_dungeon_packets import _cast_layout
  from static.mall.emulate_empty_actor import CPU,OUTPUT
  f,r,e=self.cast();f.clock.advance(1)
  p=tick.prepare(e);self.assertEqual(len(p.action.quotes),1)
  q=p.action.quotes[0]['damage_plan'];self.assertEqual(q['coefficient_policy'],POLICY)
  self.assertGreater(q['damage'],0);self.assertEqual(q['dingli_damage'],0)
  hp=r.boss['hp'][0];packets=tick.commit(p)
  self.assertEqual(r.boss['hp'][0],hp-q['damage']);self.assertEqual(f.effect.powers[3],(20,100))
  visuals=[p for p in packets if struct.unpack_from('>I',p,4)[0]==0x15f and struct.unpack_from('>I',p,12)[0]==18109611]
  self.assertEqual(len(visuals),1)
  packet,=visuals;targets,count_at,_,tags=_cast_layout(packet)
  self.assertEqual(targets,[r.boss['actor']]);self.assertEqual(tags,[37])
  self.assertEqual(struct.unpack_from('>QQ',packet,16),(e.actor,0))
  self.assertEqual(struct.unpack_from('>HH',packet,count_at-4),(111,0x101))
  self.assertEqual(struct.unpack_from('>BBBBi9xi',packet,count_at+1),
                   (37,2,1,0,q['damage'],r.boss['hp'][0]))
  cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3BEFEF0),(0,len(packet)-12))
  # Original skill type 4 uses the caster's slot 3 without a wire override.
  caster,table=OUTPUT+0x20000,OUTPUT+0x21000
  cpu.put('r14',OUTPUT);cpu.put('r13',0);cpu.put('r9',caster);cpu.put('r8',4)
  cpu.write(caster,table,8);cpu.run(0x3717f69)
  self.assertEqual(cpu.calls[-1][:4],('0x3717fda','0x0',hex(caster),'0x4'))
  mark=copy.deepcopy(r.boss[MARK_FIELD]);serial=mark['serial']
  add,=[p for p in packets if struct.unpack_from('>I',p,4)[0]==0x161 and struct.unpack_from('>I',p,24)[0]==MARK_BUFF]
  self.assertEqual(struct.unpack_from('>QiIQIBIH',add,12),(r.boss['actor'],1,MARK_BUFF,e.actor,serial,0,MARK_MS,1))
  self.assertEqual(mark['until'],f.clock()+5)
  self.assertIsNone(tick.prepare(e));self.assertEqual(tick.poll(e),[])
  f.clock.advance(1);p=tick.prepare(e);self.assertEqual(len(p.action.quotes),1);packets=tick.commit(p)
  update,=[p for p in packets if struct.unpack_from('>I',p,4)[0]==0x168 and struct.unpack_from('>I',p,28)[0]==MARK_BUFF]
  self.assertEqual(struct.unpack_from('>QiIIIH',update,12),(r.boss['actor'],1,serial,MARK_BUFF,MARK_MS,1))
  self.assertEqual(r.boss[MARK_FIELD],dict(mark,until=f.clock()+5))

 def test_only_paid_empowered_daosheng_triples_damage_against_live_mark(self):
  damage={};dingli={}
  for mode in ('plain','ordinary','marked','expired'):
   with self.subTest(mode=mode):
    f,r,e=self.ready(18109601) if mode=='plain' else self.cast()
    f.effect.powers[10]=(3,3)
    if mode!='plain':
     f.clock.advance(1);tick.commit(tick.prepare(e))
     mark=copy.deepcopy(r.boss[MARK_FIELD])
     f.clock.advance(2);f.route(18109501,112)
     self.assertTrue(e.last_result['accepted'])
     f.clock.advance(5 if mode=='expired' else .5)
    if mode!='ordinary':
     fixture.arm_chongying(f,81)
     self.assertTrue(e.last_result['accepted'])
     f.clock.advance(.2)
    r.rng.seed(7);hp=r.boss['hp'][0];dp=r.boss['dingli'][0]
    f.route(18105001,82)
    f.clock.advance(.65);r.accepted(f.skills.poll_replies())
    self.assertTrue(e.last_result['accepted'])
    damage[mode]=hp-r.boss['hp'][0];dingli[mode]=dp-r.boss['dingli'][0]
    self.assertGreater(damage[mode],0)
    if mode!='plain':self.assertEqual(r.boss[MARK_FIELD],mark)
  self.assertEqual(damage['marked'],damage['plain']*3)
  self.assertEqual(damage['expired'],damage['plain'])
  self.assertEqual(damage['ordinary'],damage['plain'])
  self.assertEqual(dingli['marked'],dingli['plain'])

 def test_qisha_array_quotes_npc_damage_with_selected_zhixiang_qisha(self):
  from native_knack_effects import expand_groups
  chances=[]
  for extra,yang in (([],1),([18102200],0),([18102200],1)):
   f,r,e=self.ready(18109601)
   f.effect.powers[10]=(yang,3)
   groups=[18109601]+extra
   e.profile.update(_knack_deco_groups=groups,deco_ids=expand_groups(groups))
   f.route(18109501,111);self.assertTrue(e.last_result['accepted'],e.last_result)
   f.clock.advance(1);p=tick.prepare(e)
   q=p.action.quotes[0]['damage_plan']
   chances.append(q['hits'][0]['crit_chance'])
   hp=r.boss['hp'][0];tick.commit(p)
   self.assertEqual(r.boss['hp'][0],hp-q['damage'])
  self.assertEqual(chances[0],chances[1])
  self.assertAlmostEqual(chances[2]-chances[0],.08)

 def test_other_forms_restore_dingli_and_do_not_deal_periodic_damage(self):
  for group in(None,18109501,18109701):
   with self.subTest(group=group):
    f,r,e=self.cast(group);f.clock.advance(1);p=tick.prepare(e)
    self.assertFalse(p.action.quotes);tick.commit(p)
    self.assertEqual(f.effect.powers[3],(33 if group==18109501 else 30,100))

 def test_own_dingli_restore_uses_original_geometry(self):
  for group,distance,height,expected in ((None,800,300,30),(18109501,800,-300,33),
      (18109701,800,300,30),(18109701,801,300,20),(18109701,800,-300,30),(18109701,800,301,20)):
   with self.subTest(group=group,distance=distance,height=height):
    f,r,e=self.cast(group);x,y,z,layer=f.f.terrain.point
    f.f.terrain.point=(x+distance,y,z+height,layer)
    f.clock.advance(1);tick.commit(tick.prepare(e))
    self.assertEqual(f.effect.powers[3],(expected,100))

 def test_original_circle_includes_boundary_and_excludes_other_layer(self):
  for distance,height,layer,count in((800,0,0,1),(801,300,0,0),(800,300,0,1),(800,-300,0,1),(800,301,0,0),(100,0,1,0)):
   with self.subTest(distance=distance,height=height,layer=layer):
    f,r,e=self.cast();x,y,z,_=f.f.terrain.point
    r.boss['physical']=(x+distance,y,z+height,layer);r.boss['wire']=(x+distance,y,(z+height)/2,layer)
    hp=r.boss['hp'][0];f.clock.advance(1);p=tick.prepare(e)
    self.assertEqual(len(p.action.quotes),count);tick.commit(p)
    self.assertEqual(r.boss['hp'][0]<hp,bool(count))

 def test_damage_stays_at_array_when_caster_leaves(self):
  f,r,e=self.cast();x,y,z,layer=f.f.terrain.point
  f.f.terrain.point=(x+1000,y,z,layer);f.clock.advance(1)
  p=tick.prepare(e);self.assertEqual(len(p.action.quotes),1);tick.commit(p)

 def test_qisha_damage_range_does_not_extend_yinyang_claim(self):
  f,r,e=self.cast();x,y,z,layer=f.f.terrain.point
  for pool in(9,10):f.effect.powers[pool]=(0,f.effect.powers[pool][1])
  f.f.terrain.point=(x+401,y,z,layer);f.clock.advance(10)
  tick.commit(tick.prepare(e))
  self.assertIn('shouzhong_array',e.state['career_semantics']['0']['statuses'])
  self.assertTrue(all(f.effect.powers[pool][0]==0 for pool in (9,10)))
  f.f.terrain.point=(x+400,y,z,layer);f.clock.advance(1)
  tick.commit(tick.prepare(e))
  self.assertNotIn('shouzhong_array',e.state['career_semantics']['0']['statuses'])
  self.assertTrue(all(f.effect.powers[pool][0]==f.effect.powers[pool][1] for pool in (9,10)))

 def test_early_ready_and_natural_ready_stop_periodic_damage(self):
  for early in(True,False):
   with self.subTest(early=early):
    f,r,e=self.cast()
    if early:
     f.clock.advance(3);f.route(18109501,112);self.assertTrue(e.last_result['accepted'])
    else:f.clock.advance(10)
    f.clock.advance(1);p=tick.prepare(e);self.assertFalse(p.action.quotes);tick.commit(p)

 def test_save_failure_keeps_hp_rng_and_due_tick_for_retry(self):
  f,r,e=self.cast();f.clock.advance(1)
  before=copy.deepcopy((r.boss,e.state,r.store.state,r.rng.getstate(),f.effect.powers));disk=f.store.path.read_bytes()
  p=tick.prepare(e)
  with patch.object(f.store,'_commit',side_effect=OSError('array Store unavailable')):
   with self.assertRaises(OSError):tick.commit(p)
  self.assertEqual((r.boss,e.state,r.store.state,r.rng.getstate(),f.effect.powers),before)
  self.assertEqual(f.store.path.read_bytes(),disk);tick.commit(p)
  self.assertLess(r.boss['hp'][0],before[0]['hp'][0]);self.assertIn(MARK_FIELD,r.boss)

 def test_unpaid_array_cast_cannot_deal_damage(self):
  f,r,e=self.ready(18109601)
  with patch.object(f.store,'_commit',side_effect=OSError('array cast Store unavailable')):f.route(18109501,111)
  self.assertFalse(e.last_result['accepted']);f.clock.advance(1)
  tick.bind(r,e);p=tick.prepare(e);self.assertFalse(p.action.quotes)

 def test_quote_cannot_commit_after_charge_end(self):
  f,r,e=self.cast();f.clock.advance(9.9);p=tick.prepare(e)
  self.assertEqual(len(p.action.quotes),1);f.clock.advance(.2)
  with self.assertRaisesRegex(ValueError,'charge ended'):tick.commit(p)

 def test_public_circle_hits_each_registered_enemy_without_selection(self):
  f,w,e=fixture.DriverParentTests.public(self)
  from native_knack_effects import expand_groups
  profile=copy.deepcopy(e.profile);profile['_knack_deco_groups']=[18109601]
  profile['deco_ids']=expand_groups([18109601]);f.skills.update_profile(profile)
  w.c.profile=e.profile;w.scene=w.c.npcs.scene='b'*32;w.state['scene']=w.scene
  x,y,z,layer=w._sample()['physical_position']+(w._sample()['position'][3],)
  targets=list(w.state['mobs'])
  for index,node in enumerate(w.state['mobs'].values()):
   side=1 if index%2==0 else -1
   node['scene']=w.scene;node['physical_position']=(x+side*800,y,z+side*300,layer)
   node['wire_position']=(x+side*800,y,(z+side*300)/2,layer)
  from static.combat import test_entry_world as public_fixture
  raw=public_fixture.fixture.request(18109501,111,0)
  self.assertIsNone(w.preflight(0x172,raw))
  w.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertTrue(e.last_result['accepted'],e.last_result)
  f.clock.advance(1);p=tick.prepare(e)
  self.assertEqual({q['target']for q in p.action.quotes},set(targets))
  before={a:n['hp'][0]for a,n in w.state['mobs'].items()};tick.commit(p)
  self.assertTrue(all(w.state['mobs'][a]['hp'][0]<before[a]for a in targets))
  self.assertTrue(all(MARK_FIELD in w.state['mobs'][a] for a in targets))


if __name__=='__main__':unittest.main()
