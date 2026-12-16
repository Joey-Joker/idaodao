"""明确LOCAL长鞭翼杀，与双生之绊/自主未满保持独立。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_xueyi_autonomous as helpers
from static.skill_semantics import test_xueyi_fusion_contract as fusion_tests
from native_career_tick_owner import prepare,commit
import native_xueyi_autonomous as auto


class WingTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):helpers.AutonomousTests.setUpClass()
 ready=helpers.AutonomousTests.ready
 def wing_range(self,f,r,distance=400):
  origin=r.service.ledger()['entity']['position'];f.r.boss.update(physical=(origin[0]+distance,*origin[1:]),wire=(origin[0]+distance,origin[1],500,origin[3]))
 def test_actual_both_forms_sister_only_600_range_without_control_and_half_cd(self):
  import native_dungeon_damage as damage
  for serial,factor in((12,11.2),(25,1)):
   f,e,r,tx,rx=self.ready(serial);self.wing_range(f,r);start=f.clock();seen=[];real=damage.quote_attack
   def capture(*args,**kw):seen.append(kw['career_modifiers'].damage_factor);return real(*args,**kw)
   with patch.object(damage,'quote_attack',capture):p=prepare(e)
   self.assertEqual(len(p.action.quotes),1);q=p.action.quotes[0]['damage_plan'];self.assertEqual(q['skill_id'],auto.WING)
   self.assertEqual(q['caster'],r.service.ledger()['entity']['actor']);self.assertGreater(q['damage'],0);self.assertEqual(seen,[factor])
   commit(p);self.assertEqual(f.effect.powers[10],(10,100));self.assertFalse(e.state['status']['career_controls'])
   self.assertEqual(r.service.ledger()['entity']['cooldowns'][auto.WING],start+20*.5);self.assertNotIn(auto.KEY,e.state['status'])
   self.assertFalse(e.handles(auto.WING));self.assertNotIn(auto.WING,e.profile['skills']);self.assertNotIn(11141037,f.r.cooldowns)
 def test_actual_ten_second_cd_failed_store_and_same_packet_cannot_repeat(self):
  f,e,r,tx,rx=self.ready();self.wing_range(f,r);start=f.clock();p=prepare(e)
  before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('wing Store')):
   with self.assertRaises(OSError):commit(p)
  self.assertEqual((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk)
  commit(prepare(e));hp=f.r.boss['hp'];f.clock.now=start+9.99;p=prepare(e);self.assertFalse(p.action.quotes);commit(p)
  self.assertEqual(f.r.boss['hp'],hp);f.clock.now=start+10.5;p=prepare(e);self.assertEqual(len(p.action.quotes),1);commit(p)
  self.assertEqual(f.effect.powers[10],(20,100))
  with self.assertRaises(ValueError):commit(p)
 def test_wing_and_weiman_cannot_interrupt_same_sister_sequence(self):
  f,e,r,tx,rx=self.ready();commit(prepare(e));self.assertEqual(e.state['status'][auto.KEY]['phase'],2)
  f.clock.advance(.26);self.assertIsNone(prepare(e));self.assertNotIn(auto.WING_KEY,e.state['status'])
  f.clock.advance(.24001);commit(prepare(e));f.clock.advance(.50001);commit(prepare(e))
  self.assertEqual(e.state['status'][auto.KEY]['phase'],0);f.clock.advance(.50001);p=prepare(e)
  self.assertEqual({q['damage_plan']['skill_id']for q in p.action.quotes},{auto.WING});commit(p)
  self.assertEqual(f.effect.powers[10],(40,100));self.assertEqual(set(r.service.ledger()['entity']['cooldowns']),{auto.ROOT,auto.WING})
 def test_real_npc_damage_then_each_ability_heals_instead_of_colliding_once_key(self):
  f,e,r,tx,rx=self.ready();x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x+100,y,z,l);f.r.rng.seed(1);f.r._attack(f.f.terrain.point)
  hp=r.service.ledger()['entity']['hp'];commit(prepare(e));self.assertGreater(r.service.ledger()['entity']['hp'][0],hp[0])
  f.clock.advance(3.01);commit(prepare(e)) # 取消迟到未满剩余段。
  f.r.boss.update(skill_ready={},next_attack=0);f.r.rng.seed(1);f.r._attack(f.f.terrain.point);hp=r.service.ledger()['entity']['hp']
  f.clock.advance(.50001);p=prepare(e);self.assertEqual({q['damage_plan']['skill_id']for q in p.action.quotes},{auto.WING});commit(p)
  self.assertEqual(r.service.ledger()['entity']['hp'][0],min(hp[1],hp[0]+hp[1]//100))
 def test_sister_death_or_new_session_rejects_quoted_wing(self):
  for mode in('remove','session'):
   f,e,r,tx,rx=self.ready();self.wing_range(f,r);p=prepare(e);hp=f.r.boss['hp']
   if mode=='session':f.c.session_nonce='new-session'
   else:
    f.clock.now=136;fusion_tests.XueyiFusionTests.route(self,f,e,11141006,812);self.assertTrue(e.last_result['accepted'],e.last_result)
   with self.assertRaises(ValueError):commit(p)
   self.assertEqual(f.r.boss['hp'],hp);self.doCleanups()
 def test_real_elite_drinking_restores_sister_cooldowns_atomically_after_failed_store(self):
  f,e,r,tx,rx=self.ready();x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x+100,y,z,l);f.r.rng.seed(1);f.r._attack(f.f.terrain.point)
  self.assertLess(r.service.ledger()['entity']['hp'][0],r.service.ledger()['entity']['hp'][1])
  self.wing_range(f,r);commit(prepare(e));old_cd=r.service.ledger()['entity']['cooldowns'];self.assertIn(auto.WING,old_cd)
  f.r.boss['hp']=(1,700000);f.r.boss['row']=copy.deepcopy(f.r.boss['row']);f.r.boss['row']['original_definition']['attributes']['enumNpcType']='ET_ELITE'
  draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(f.r.boss['actor'])]=[1,700000];f.store._commit(draft)
  fusion_tests.XueyiFusionTests.route(self,f,e,11141047,990,target=f.r.boss['actor']);self.assertTrue(e.last_result['accepted'],e.last_result)
  raw=f.skills.poll_replies();before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers))
  with patch.object(f.store,'_commit',side_effect=OSError('elite restore Store')):f.r.accepted(raw)
  self.assertEqual((e.state,f.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers),before)
  f.clock.advance(.31);f.r.accepted(raw);self.assertEqual(f.r.boss['hp'][0],0);self.assertFalse(r.service.ledger()['entity']['cooldowns'])
  self.assertEqual(r.service.ledger()['entity']['hp'][0],r.service.ledger()['entity']['hp'][1])
  self.assertFalse([a for k,v in f.events if k=='career_description_phase_committed'and v['root']==11141047 for a in v['unexecuted']if a.get('kind')=='restore_owned_sister'])


class WingPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):helpers.AutonomousPublicTests.setUpClass()
 ready=helpers.AutonomousPublicTests.ready
 place=helpers.AutonomousPublicTests.place
 def test_whole_circle_front_rear_600_edge_and_single_resource_no_npc_player_bonus(self):
  for xyz,layer,hit in(((600,0,0),0,True),((-400,0,0),0,True),((0,600,0),0,True),((601,0,0),0,False),((400,0,0),1,False),((400,0,500),0,False)):
   f,w,e,r,actors,origin=self.ready();a,b=actors;self.place(w,a,origin,400);self.place(w,b,origin,*xyz,layer)
   p=prepare(e);self.assertEqual({q['target']for q in p.action.quotes},{a,b}if hit else{a});commit(p)
   self.assertEqual(f.effect.powers[10],(10,100));self.assertFalse(e.state['status']['career_controls']);self.doCleanups()
 def test_wing_public_batch_failure_miss_and_generation_revalidation(self):
  f,w,e,r,actors,origin=self.ready();a,b=actors;self.place(w,a,origin,400);self.place(w,b,origin,-400)
  w.state['mobs'][b]['original_definition']['attributes']['nLevel']=200;w.rng.seed(2)
  p=prepare(e);self.assertEqual(len(p.action.quotes),2);self.assertEqual(sum(q['damage_plan']['damage']>0 for q in p.action.quotes),1)
  before=copy.deepcopy((e.state,w.state,w.store.state,w.rng.getstate(),f.effect.powers))
  with patch.object(w.store,'_commit',side_effect=OSError('wing batch Store')):
   with self.assertRaises(OSError):commit(p)
  self.assertEqual((e.state,w.state,w.store.state,w.rng.getstate(),f.effect.powers),before)
  w.state['mobs'][a]['generation']+=1
  with self.assertRaises(ValueError):commit(p)
  self.assertEqual(f.effect.powers[10],(0,100))
 def test_elite_drinking_real_reset_allows_wing_on_another_live_target_before_ten_seconds(self):
  f,w,e,r,actors,origin=self.ready();a,b=actors;self.place(w,a,origin,400);self.place(w,b,origin,1500)
  commit(prepare(e));deadline=r.service.ledger()['entity']['cooldowns'][auto.WING]
  w.state['mobs'][a]['hp']=(1,700000);w.entries[w.state['mobs'][a]['point_id']]['hp']=(1,700000)
  w.state['mobs'][a]['original_definition']['attributes']['enumNpcType']='ET_ELITE'
  fusion_tests.XueyiFusionPublicTests.route(self,f,e,11141047,991,target=a)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  for _ in range(5):w.accepted(f.skills.poll_replies());f.f.clock.now+=.1
  self.assertEqual(w.state['mobs'][a]['hp'][0],0);self.assertFalse(r.service.ledger()['entity']['cooldowns'])
  self.place(w,b,origin,400);f.f.clock.now+=.50001;p=prepare(e)
  self.assertEqual([q['target']for q in p.action.quotes],[b],f.events[-8:]);self.assertEqual(p.action.quotes[0]['damage_plan']['skill_id'],auto.WING)
  self.assertLess(f.f.clock(),deadline);commit(p)
