"""真实队伍离渊抵御击水控制；socketpair、原话本攻击与临时 Store。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_team_effects as team_fixture
from static.skill_semantics import test_zhenwu_document_control_contract as control_fixture
import native_all_dungeon_attacks as attacks
import native_career_incoming as incoming


class ZhenwuTeamControlContractTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  team_fixture.TeamEffectTests.setUpClass();cls.profiles=team_fixture.TeamEffectTests.profiles
 peer=team_fixture.TeamEffectTests.peer
 cast=team_fixture.TeamEffectTests.cast
 facts=team_fixture.TeamEffectTests.facts
 advance=team_fixture.TeamEffectTests.advance

 def ready(self):
  team_fixture.TeamEffectTests.ready(self,career=5)
  for f,r,e in(self.source,self.target):
   state=copy.deepcopy(f.store.state)
   state.travel['instance'].update(map_id=10940,plane_id=f.f.planes[10940],hp={},dead=[],casts=[])
   state.travel['instance']['location']['map_id']=10940;r._commit(state)
   r.attack_provider=attacks;r.scene_loaded(10940);r.index=2
   r._spawn(r.rows[2],dict(wire_z=10,physical_z=1000));r.boss['aggro']=True
   r.c.travel.location['map_id']=10940;r.c.instances.context=r.context
   p=r.boss['physical'];control_fixture.ZhenwuDocumentControlContractTests.position(self,f,(p[0]+450,*p[1:]))
   if r.c.shadow:r.c.shadow.on_ground_sample(f.movement)
  self.cast()
  return self.target

 def open_water(self,f,r):
  control_fixture.ZhenwuDocumentControlContractTests.open_water(self,f,r)

 def hit(self,f,r):
  seen=[];original=incoming.Controller.quote_damage
  def observe(controller,*args,**kwargs):
   value=original(controller,*args,**kwargs);seen.append(value);return value
  with patch.object(incoming.Controller,'quote_damage',observe):
   packets=r._attack(f.f.terrain.point)
   if r.document_control.ground is not None:
    q=f.f.terrain.calls[-1]
    f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,wire_z=10,physical_z=1000)for p in q['points']])
    packets=r._attack(f.f.terrain.point)
  self.assertTrue(packets);self.assertTrue(seen);self.assertGreater(seen[-1].original_damage,0)
  return seen[-1]

 def test_actual_other_career_inside_team_array_blocks_water_damage_and_control(self):
  f,r,e=self.ready();self.assertTrue(self.facts()['team_liyuan_ward_active'])
  before=f.store.state.powers[0];source=copy.deepcopy((self.source[1].store.state,self.source[2].state))
  self.open_water(f,r);result=self.hit(f,r)
  self.assertEqual(result.damage_remaining,0);self.assertEqual(f.store.state.powers[0],before)
  self.assertTrue(result.modifiers['immune_control']);self.assertTrue(result.modifiers['team_liyuan_source'])
  self.assertEqual(r.document_control.stagger_until,0);self.assertFalse(e.controlled(e.actor))
  self.assertEqual((self.source[1].store.state,self.source[2].state),source)

 def test_outside_expired_other_map_instance_and_departed_team_keep_water_control(self):
  for mode in('outside','expired','map','instance','left_team'):
   with self.subTest(mode=mode):
    f,r,e=self.ready();source=self.source[1].c
    if mode=='outside':
     p=f.f.terrain.point
     control_fixture.ZhenwuDocumentControlContractTests.position(self,f,(p[0]-401,*p[1:]))
    elif mode=='expired':self.advance(4)
    elif mode=='map':source.travel.location['map_id']+=1;source.team.refresh_effects()
    elif mode=='instance':source.instances.context=dict(source.instances.context,id=999);source.team.refresh_effects()
    else:self.registry.leave(source.team.lease)
    self.assertFalse(self.facts()['team_liyuan_ward_active'])
    self.open_water(f,r);result=self.hit(f,r)
    self.assertGreater(result.damage_remaining,0);self.assertNotIn('team_liyuan_source',result.modifiers)
    self.assertEqual(r.document_control.stagger_until,f.clock()+1.2);self.assertTrue(e.controlled(e.actor))
    self.doCleanups()

 def test_same_party_different_client_scene_tokens_are_valid_sources(self):
  f,r,e=self.ready()
  self.assertNotEqual(r.c.npcs.scene,self.source[1].c.npcs.scene)
  self.open_water(f,r);result=self.hit(f,r)
  self.assertTrue(result.modifiers['immune_control']);self.assertEqual(r.document_control.stagger_until,0)

 def test_failed_receiver_store_keeps_both_sides_and_retry_blocks_control_once(self):
  f,r,e=self.ready();self.open_water(f,r)
  before=copy.deepcopy((f.store.state,e.state,f.effect.powers,r.rng.getstate(),r.document_control.stagger_until,
   self.source[1].store.state,self.source[2].state));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('isolated team control Store failure')):
   with self.assertRaises(OSError):self.hit(f,r)
  self.assertEqual((f.store.state,e.state,f.effect.powers,r.rng.getstate(),r.document_control.stagger_until,
   self.source[1].store.state,self.source[2].state),before)
  self.assertEqual(f.store.path.read_bytes(),disk)
  with patch.object(f.store,'_commit',wraps=f.store._commit)as commits:result=self.hit(f,r)
  self.assertEqual(commits.call_count,1);self.assertTrue(result.modifiers['immune_control'])
  self.assertEqual(r.document_control.stagger_until,0);self.assertFalse(e.controlled(e.actor))
  disk=f.store.path.read_bytes();r._attack(f.f.terrain.point)
  self.assertEqual(f.store.path.read_bytes(),disk)


if __name__=='__main__':unittest.main()
