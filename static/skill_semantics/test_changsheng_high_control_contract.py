"""织绮云凤灵末段控制：明确LOCAL规则，真实阶段/目标/事务验证。"""
import copy,unittest
from dataclasses import replace
from unittest.mock import patch
from static.skill_semantics import test_changsheng_current_description as current
from static.combat import test_entry_world as world_fixture
import native_changsheng_mechanics as cs


class HighControlTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  current.CurrentDescriptionTests.setUpClass();cls.profiles=current.CurrentDescriptionTests.profiles
  world_fixture.WorldEntryTests.setUpClass()
 ready=current.CurrentDescriptionTests.ready
 powers=current.CurrentDescriptionTests.powers
 pump=current.CurrentDescriptionTests.pump
 cast=current.CurrentDescriptionTests.cast
 hits=current.CurrentDescriptionTests.hits
 activate=current.CurrentDescriptionTests.activate

 def last_packet(self,f,e,owner=None):
  public=owner is not None;owner=owner if public else f.r;clock=f.f.clock if public else f.clock
  for _ in range(80):
   for packet in f.skills.poll_replies():
    phase=e.authorize(packet)
    if phase and phase['root']==cs.HIGH and phase['kind']=='default':
     seq=phase['career_sequence']
     if seq.ordinal==len(seq.sequence.plan['stages']):return packet
    owner.accepted([packet])
   clock.now+=.05
  self.fail('织绮云真实末段未签发')

 def final(self,groups=(),*,stance=True,broken=False,immune=False):
  f,e=self.ready(groups)
  if stance:self.activate(f,e);self.pump(f,1.1)
  f.r.boss['dingli']=(1 if broken else 100000,100000)
  f.r.boss['control_immune']=immune
  self.cast(f,e,cs.HIGH)
  packet=self.last_packet(f,e)
  return f,e,packet

 def test_actual_all_knacks_fengling_only_final_hit_knockup_and_wuqu_condition(self):
  for group in(None,11314300,11314200,11314100):
   for stance in(False,True):
    with self.subTest(group=group,stance=stance):
     f,e,packet=self.final(()if group is None else(group,),stance=stance)
     actor=f.r.boss['actor'];before=e.state['status']['career_controls'].get(str(actor))
     if group!=11314300 or stance:self.assertFalse(before and before['source']==cs.HIGH)
     now=f.clock();f.r.accepted([packet]);row=e.state['status']['career_controls'].get(str(actor))
     expected='knockup'if stance else'suppression'if group==11314300 else None
     self.assertEqual(row['control']if row and row['source']==cs.HIGH else None,expected)
     if expected:self.assertAlmostEqual(row['until'],now+1)
     self.assertEqual(len(self.hits(f,cs.HIGH)),4)
     self.doCleanups()

 def test_actual_broken_wuqu_preserves_suppression_and_existing_longer_control(self):
  for longer in(False,True):
   f,e,packet=self.final((11314300,),broken=True);actor=f.r.boss['actor']
   row=e.state['status']['career_controls'][str(actor)];self.assertEqual(row['control'],'suppression')
   if longer:
    row['until']=f.clock()+4;f.r.boss['career_control_until']=row['until'];f.r.boss['next_attack']=row['until']
   until=row['until'];f.r.accepted([packet]);after=e.state['status']['career_controls'][str(actor)]
   self.assertEqual(after['control'],'suppression');self.assertAlmostEqual(after['until'],until if longer else f.clock()+1)
   self.assertGreaterEqual(f.r.boss['career_control_until'],after['until']);self.doCleanups()

 def test_actual_existing_suppression_without_wuqu_is_not_downgraded(self):
  f,e=self.ready();self.activate(f,e);self.pump(f,1.1)
  self.cast(f,e,cs.BLOOD,88);self.pump(f,.2)
  actor=f.r.boss['actor'];row=e.state['status']['career_controls'][str(actor)]
  self.assertEqual(row['control'],'suppression')
  row['until']=f.clock()+6;f.r.boss['career_control_until']=row['until'];f.r.boss['next_attack']=row['until']
  self.cast(f,e,cs.HIGH);packet=self.last_packet(f,e);before=copy.deepcopy(e.state['status']['career_controls'][str(actor)])
  f.r.accepted([packet]);self.assertEqual(e.state['status']['career_controls'][str(actor)],before)

 def test_actual_space_seal_keeps_block_denial_after_final_knockup(self):
  f,e=self.ready();self.activate(f,e);self.pump(f,1.1)
  self.cast(f,e,cs.CORE,901);actor=f.r.boss['actor']
  before=copy.deepcopy(e.state['status']['career_controls'][str(actor)]);self.assertEqual(before['control'],'space_seal')
  self.cast(f,e,cs.HIGH);packet=self.last_packet(f,e)
  self.assertLess(f.clock(),before['until']);f.r.accepted([packet])
  self.assertEqual(e.state['status']['career_controls'][str(actor)],before)
  npc=f.r._npc();npc=replace(npc,stats=replace(npc.stats,block_rate=1))
  self.assertEqual(e.modify_combatant(npc).stats.block_rate,0);self.assertEqual(f.r._attack(tuple(f.f.terrain.point)),[])

 def test_actual_miss_and_immune_never_install_final_control(self):
  import native_career_phase_bridge as bridge
  for miss,immune in((True,False),(False,True)):
   f,e,packet=self.final(immune=immune);original=bridge.quote_player
   def quote(p,owner,skill,caster,target,**kw):
    if miss:
     caster=replace(caster,stats=replace(caster.stats,hit_rate=0))
     target=replace(target,level=caster.level,stats=replace(target.stats,evasion_rate=1))
    return original(p,owner,skill,caster,target,**kw)
   before=f.r.boss['hp'];f.r.rng.seed(2)
   with patch.object(bridge,'quote_player',side_effect=quote):f.r.accepted([packet])
   if miss:self.assertEqual(f.r.boss['hp'],before)
   else:self.assertLess(f.r.boss['hp'][0],before[0])
   row=e.state['status']['career_controls'].get(str(f.r.boss['actor']))
   self.assertFalse(row and row['source']==cs.HIGH);self.doCleanups()

 def test_actual_final_store_failure_rolls_back_then_retries_control_once(self):
  f,e,packet=self.final();before=copy.deepcopy((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate()))
  disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('织绮云末段控制Store')):self.assertEqual(f.r.accepted([packet]),[])
  self.assertEqual((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.26);f.r.accepted([packet]);row=e.state['status']['career_controls'][str(f.r.boss['actor'])]
  self.assertEqual(row['control'],'knockup');self.assertAlmostEqual(row['until'],f.clock()+1)
  self.assertEqual(len(self.hits(f,cs.HIGH)),4)
  after=copy.deepcopy((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate()))
  f.r.accepted([packet]);self.assertEqual((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate()),after)
  f.route(cs.HIGH,1);self.assertEqual((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate()),after)

 def test_actual_final_control_stops_npc_attack_then_expires(self):
  f,e,packet=self.final();f.r.accepted([packet]);actor=f.r.boss['actor']
  self.assertTrue(e.controlled(actor));hp=f.store.state.powers[0]
  self.assertEqual(f.r._attack(tuple(f.f.terrain.point)),[]);self.assertEqual(f.store.state.powers[0],hp)
  f.clock.advance(1.01);self.assertFalse(e.controlled(actor));f.r._attack(tuple(f.f.terrain.point))
  self.assertLess(f.store.state.powers[0][0],hp[0])

 def test_actual_public_final_controls_every_hit_target_once(self):
  from static.world_mobs.test_world_mob_runtime import request
  private,e0=self.ready();profile=copy.deepcopy(e0.profile)
  f=world_fixture.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);w=f.w;e=f.skills.entry_skills
  f.c.profile=profile;f.skills.update_profile(profile);f.c.npcs.scene='a'*32;f.f.spawn()
  f.effect.powers.update({i:(v,v)for i,v in enumerate(e.profile['powers'])if v>0 or i in(0,1)})
  f.effect.powers[9]=(100,100);f.effect.powers[4]=(500,1000)
  draft=copy.deepcopy(w.store.state);draft.powers.update({i:f.effect.powers[i]for i in(0,1,4)});w.store._commit(draft)
  origin=f.f.terrain.pos;actors=sorted(w.state['mobs'])
  for n,actor in enumerate(actors):
   mob=w.state['mobs'][actor];p=(origin[0]+100+n*100,*origin[1:])
   mob.update(hp=(700000,700000),dingli=(100000,100000),physical_position=p,wire_position=(round(p[0]),round(p[1]),round(p[2]/2),p[3]))
   w.entries[mob['point_id']].update(hp=mob['hp'],dingli=mob['dingli']);mob['original_definition']=copy.deepcopy(mob['original_definition'])
   mob['original_definition']['attributes'].update(nMAX_HP=700000,nMAX_DINGLI=100000)
  def cast(root,flow):
   raw=request(root,flow,actors[0],actor=e.actor);pre=w.preflight(0x172,raw)
   w.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
   self.assertTrue(e.last_result['accepted'],e.last_result)
  cast(cs.CORE,900)
  for _ in range(80):f.f.clock.now+=.05;w.accepted(f.skills.poll_replies())
  self.assertIn('fengling',e.state['career_semantics']['12']['statuses'])
  cast(cs.HIGH,901)
  packet=self.last_packet(f,e,w)
  before=f.effect.powers[9];now=f.f.clock();w.accepted([packet])
  controls=e.state['status']['career_controls']
  for actor in actors:
   self.assertEqual(controls[str(actor)]['control'],'knockup');self.assertAlmostEqual(controls[str(actor)]['until'],now+1)
   self.assertTrue(e.controlled(actor))
  hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==cs.HIGH]
  self.assertEqual(len(hits),4*len(actors));self.assertEqual(f.effect.powers[9],before)
  after=copy.deepcopy((w.state,e.state,f.effect.powers,w.rng.getstate()))
  w.accepted([packet]);self.assertEqual((w.state,e.state,f.effect.powers,w.rng.getstate()),after)


if __name__=='__main__':unittest.main()
