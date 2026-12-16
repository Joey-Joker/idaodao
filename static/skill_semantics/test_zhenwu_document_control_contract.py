"""原龙首山击水命中与真武付费技能；控制时长沿用已标注 LOCAL 话本规则。"""
import copy,unittest
from unittest.mock import patch
from static.dungeons import test_document_control as control_fixture
from static.dungeons import test_tangqingrong_career as cast_fixture
from native_zhenwu_shadow import CareerPuppet
import native_career_incoming as incoming


class ZhenwuDocumentControlContractTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):control_fixture.ActualCareerControlTests.setUpClass()

 def ready(self):
  helper=control_fixture.ActualCareerControlTests();self.addCleanup(helper.doCleanups)
  x=helper.case(0,3);r=x.r;e=x.skills.entry_skills;p=r.boss['physical']
  self.position(x,(p[0]+450,*p[1:]))
  x.c.shadow=CareerPuppet(dict(actor_id=e.actor,career=0,model='00000000'),x.emit)
  self.assertTrue(x.c.shadow.on_ground_sample(x.movement))
  return x,r,e

 def position(self,x,p):
  x.f.terrain.point=tuple(p);x.movement.position=(round(p[0]),round(p[1]),10,p[3]);x.movement.sampled=True

 def cast(self,x,r,e,root=18106001,flow=1801):
  cast_fixture.TangqingrongCareerTests.cast(self,x,r,e,root,flow)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertTrue(r.casts[(root,flow)]['charged']);self.assertTrue(r.casts[(root,flow)]['accepted'])

 def open_water(self,x,r):
  option=next(o for o in r._phase_attack_choices()if o['skill_id']==66610)
  job=dict(root=66610,index=0,open=False,cooldown_ms=option['cooldown_ms'],next_skill_index=0,stages=option['stages'])
  r.boss['battle_sequence']=job;r._open_boss_stage(r.boss,job,x.f.terrain.point,x.clock())
  x.clock.advance(option['stages'][0]['cast_ms']/1000+.001);r.rng.seed(1)

 def water(self,x,r):
  self.open_water(x,r);quoted=[];original=incoming.Controller.quote_damage
  def quote(controller,*args,**kwargs):
   result=original(controller,*args,**kwargs);quoted.append(result);return result
  with patch.object(incoming.Controller,'quote_damage',quote),patch.object(x.store,'_commit',wraps=x.store._commit)as saves:
   packets=r._attack(x.f.terrain.point)
   if r.document_control.ground is not None:
    q=x.f.terrain.calls[-1]
    x.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,wire_z=10,physical_z=1000)for p in q['points']])
    packets=r._attack(x.f.terrain.point)
  self.assertTrue(packets);self.assertEqual(saves.call_count,1);self.assertTrue(quoted)
  self.assertGreater(quoted[-1].original_damage,0)
  self.assertTrue(all(v['installed']for v in x.skills.entry_skills._career_incoming_receipts.values()))
  return quoted[-1]

 def test_paid_liyuan_blocks_real_water_control_and_damage_inside_array(self):
  x,r,e=self.ready();self.cast(x,r,e);hp=x.store.state.powers[0]
  self.assertFalse(e.controlled(r.boss['actor']))
  result=self.water(x,r)
  self.assertEqual(result.damage_remaining,0);self.assertEqual(x.store.state.powers[0],hp)
  self.assertEqual(r.document_control.stagger_until,0);self.assertFalse(e.controlled(e.actor))
  self.assertTrue(any(a['kind']=='prevent_control'for a in result.batch.actions))

 def test_leave_or_expire_array_restores_real_water_control(self):
  for mode in ('leave','expire'):
   with self.subTest(mode=mode):
    x,r,e=self.ready();self.cast(x,r,e);origin=x.f.terrain.point
    if mode=='leave':self.position(x,(origin[0]-401,*origin[1:]))
    else:x.clock.advance(4)
    result=self.water(x,r)
    self.assertGreater(result.damage_remaining,0)
    self.assertEqual(r.document_control.stagger_until,x.clock()+1.2);self.assertTrue(e.controlled(e.actor))

 def test_paid_liyuan_clears_actual_water_stagger_then_protects_new_hit(self):
  x,r,e=self.ready();self.water(x,r);self.assertTrue(e.controlled(e.actor))
  self.cast(x,r,e)
  self.assertEqual(r.document_control.stagger_until,0);self.assertFalse(e.controlled(e.actor))
  hp=x.store.state.powers[0];result=self.water(x,r)
  self.assertEqual(result.damage_remaining,0);self.assertEqual(x.store.state.powers[0],hp)
  self.assertEqual(r.document_control.stagger_until,0)

 def test_failed_liyuan_save_keeps_actual_control_and_grants_no_array(self):
  x,r,e=self.ready();self.water(x,r)
  before=copy.deepcopy((e.state,x.store.state,x.effect.powers,r.document_control.stagger_until));disk=x.store.path.read_bytes()
  with patch.object(x.store,'_commit',side_effect=OSError('离渊解控写盘失败')):x.route(18106001,1801)
  self.assertFalse(e.last_result['accepted'])
  self.assertEqual((e.state,x.store.state,x.effect.powers,r.document_control.stagger_until),before)
  self.assertEqual(x.store.path.read_bytes(),disk);self.assertTrue(e.controlled(e.actor))
  self.cast(x,r,e,flow=1802);self.assertFalse(e.controlled(e.actor))

 def test_shangshan_absorbs_water_damage_without_claiming_unrelated_control_immunity(self):
  for ranged in (False,True):
   with self.subTest(ranged=ranged):
    x,r,e=self.ready()
    # The real water hit is in melee range; register a ranged fixture to isolate damage absorption.
    if ranged:r.boss['attack_facts']['66611']['attack_is_ranged']=True
    self.cast(x,r,e,18110001);hp=x.store.state.powers[0]
    result=self.water(x,r)
    self.assertEqual(result.damage_remaining,0);self.assertEqual(x.store.state.powers[0],hp)
    self.assertEqual(any(a['kind']=='prevent_control' and a['feature']=='shangshan.guard'
     for a in result.batch.actions),not ranged)
    self.assertEqual(r.document_control.stagger_until,x.clock()+1.2 if ranged else 0)
    self.assertEqual(e.controlled(e.actor),ranged)

 def fusion_ready(self,serial=1):
  from static.skill_semantics import test_zhenwu_fusion_contract as fusion_fixture
  import native_all_dungeon_attacks as attacks
  fusion_fixture.FusionContractTests.setUpClass()
  helper=fusion_fixture.FusionContractTests();self.addCleanup(helper.doCleanups)
  x,r,e=helper.ready(serial);state=copy.deepcopy(x.store.state)
  state.travel['instance'].update(map_id=10940,plane_id=x.f.planes[10940],hp={},dead=[],casts=[])
  state.travel['instance']['location']['map_id']=10940;r._commit(state)
  r.attack_provider=attacks;r.scene_loaded(10940);r.index=2;r._spawn(r.rows[2],dict(wire_z=10,physical_z=1000))
  r.boss['aggro']=True;p=r.boss['physical'];self.position(x,(p[0]+450,*p[1:]))
  return x,r,e

 def test_fusion_armor_blocks_actual_water_control_but_keeps_damage(self):
  for serial in (1,14):
   with self.subTest(serial=serial):
    x,r,e=self.fusion_ready(serial);self.cast(x,r,e,e.profile['_fusion']['target'])
    hp=x.store.state.powers[0][0];result=self.water(x,r)
    self.assertGreater(result.damage_remaining,0);self.assertLess(x.store.state.powers[0][0],hp)
    self.assertEqual(r.document_control.stagger_until,0);self.assertFalse(e.controlled(e.actor))

 def test_fusion_source_end_removes_protection_from_same_actual_water_hit(self):
  for mode in ('move','expire','roll'):
   with self.subTest(mode=mode):
    x,r,e=self.fusion_ready()
    if mode=='roll':
     from native_offline_learning import decorate_profile
     x.skills.update_profile(decorate_profile(e.profile));x.c.profile=e.profile
    self.cast(x,r,e,e.profile['_fusion']['target']);origin=x.f.terrain.point
    if mode=='move':self.position(x,(origin[0]+11,*origin[1:]))
    elif mode=='expire':x.clock.advance(4)
    else:
     x.route(1107005,1802)
     self.assertTrue(e.last_result['accepted'],e.last_result)
     self.assertTrue(r.casts[(1107005,1802)]['charged'])
     self.assertEqual(x.f.terrain.point,origin)
    result=self.water(x,r)
    self.assertGreater(result.damage_remaining,0)
    self.assertFalse(any(v.get('modifiers',{}).get('immune_control')for v in e.state['status']['career_effect_leases'].values()))
    self.assertEqual(r.document_control.stagger_until,x.clock()+1.2);self.assertTrue(e.controlled(e.actor))

 def test_failed_fusion_end_hit_keeps_armor_and_control_until_actual_retry(self):
  x,r,e=self.fusion_ready();self.cast(x,r,e,e.profile['_fusion']['target']);origin=x.f.terrain.point
  self.position(x,(origin[0]+11,*origin[1:]));self.open_water(x,r)
  self.assertEqual(r._attack(x.f.terrain.point),[]);q=x.f.terrain.calls[-1]
  x.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,wire_z=10,physical_z=1000)for p in q['points']])
  before=copy.deepcopy((e.state,x.store.state,x.effect.powers,r.boss,r.flow));disk=x.store.path.read_bytes();rng=r.rng.getstate()
  with patch.object(x.store,'_commit',side_effect=OSError('融合终止受击写盘失败')):
   with self.assertRaisesRegex(OSError,'融合终止受击写盘失败'):r._attack(x.f.terrain.point)
  self.assertEqual((e.state,x.store.state,x.effect.powers,r.boss,r.flow),before)
  self.assertEqual(x.store.path.read_bytes(),disk);self.assertEqual(r.rng.getstate(),rng)
  self.assertEqual(r.document_control.stagger_until,0)
  with patch.object(x.store,'_commit',wraps=x.store._commit)as saves:self.assertTrue(r._attack(x.f.terrain.point))
  self.assertEqual(saves.call_count,1)
  self.assertFalse(any(v.get('modifiers',{}).get('immune_control')for v in e.state['status']['career_effect_leases'].values()))
  self.assertEqual(r.document_control.stagger_until,x.clock()+1.2)

 def test_three_independent_boss_controls_use_fusion_state_after_same_hit(self):
  from static.dungeons.test_situyin_career import SituyinCareerTests
  from static.dungeons.test_shenguhong_career import ShenguhongCareerTests
  from static.dungeons.test_guibuyin_career import GuibuyinCareerTests
  for fixture,mid,kind in ((SituyinCareerTests,11608,'frontal_line'),(ShenguhongCareerTests,11604,'chain'),(GuibuyinCareerTests,11604,'chain')):
   for moved in (False,True):
    with self.subTest(boss=fixture.__name__,moved=moved):
     x,r,e=self.fusion_ready();helper=fixture();self.addCleanup(helper.doCleanups);r,m=helper.place(x,mid)
     # 原首段可致死；本例沿既有话本夹具以100kHP隔离控制，仍保留原伤害和防御。
     profile=copy.deepcopy(x.c.profile);profile['fight'][0]=100000
     x.c.profile=x.profile=profile;x.skills.update_profile(profile)
     draft=copy.deepcopy(x.store.state);draft.powers[0]=(100000,100000);draft.travel['instance']['plane_id']=x.f.planes[mid];r._commit(draft)
     if fixture is ShenguhongCareerTests:
      m.p2_target=True;m._open_chain(x.f.terrain.point)
      job=next(j for j in m.jobs.values()if j['kind']=='chain');x.clock.advance(job['due']-x.clock())
     else:job=helper.job(x,m,kind)
     self.cast(x,r,e,e.profile['_fusion']['target']);origin=x.f.terrain.point
     if moved:helper.point(x,(origin[0]+11,*origin[1:]))
     result,_=helper.hit(x,r,e,m,job);self.assertGreater(result.damage_remaining,0)
     self.assertGreater(x.store.state.powers[0][0],0)
     if moved:
      self.assertFalse(any(v.get('modifiers',{}).get('immune_control')for v in e.state['status']['career_effect_leases'].values()))
      self.assertGreater(r.document_control.stagger_until,x.clock());self.assertTrue(e.controlled(e.actor))
     else:
      self.assertEqual(r.document_control.stagger_until,0);self.assertFalse(e.controlled(e.actor))


if __name__=='__main__':unittest.main()
