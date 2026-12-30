"""少林姿态与禅意：实际 Entry/原 Tick Store 的独立窄合同。"""
import copy
import math
import unittest
from unittest.mock import patch
from static.skill_semantics import test_shaolin_description_contract as fixture
from static.skill_semantics import audit_description_forms as audit
import native_shaolin_mechanics as s
import native_career_tick_owner as ticks


class ShaolinStanceEntryTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.ShaolinDescriptionTests.setUpClass();cls.profiles=fixture.ShaolinDescriptionTests.profiles
 ready=fixture.ShaolinDescriptionTests.ready
 def test_stance_entry_fee_toggle_failed_store_retry_and_duplicate(self):
  f,r,e=self.ready();f.effect.powers[9]=(30,100)
  before=copy.deepcopy((e.state,r.cooldowns,f.effect.powers,r.store.state));saved=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('姿态切换存档失败')):
   audit.route(f,s.STANCE,7780)
  self.assertFalse(e.last_result['accepted'])
  self.assertEqual((e.state,r.cooldowns,f.effect.powers,r.store.state),before)
  self.assertEqual(r.store.path.read_bytes(),saved)
  with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:
   audit.route(f,s.STANCE,7780)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(saves.call_count,1)
  self.assertEqual(f.effect.powers[9],(20,100))
  self.assertEqual(e.state['career_semantics']['6']['counters']['stance'],'nu')
  self.assertTrue(e._buff(e.state,e.actor,110100,f.clock()))
  audit.route(f,s.STANCE,7780);self.assertEqual(f.effect.powers[9],(20,100))
  audit.pump(f,3);self.assertIsNone(e.pending)
  audit.route(f,s.STANCE,7781);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(f.effect.powers[9],(20,100))
  self.assertEqual(e.state['career_semantics']['6']['counters']['stance'],'ya')
  self.assertFalse(e._buff(e.state,e.actor,110100,f.clock()))
  self.assertNotIn(9,r.store.state.powers)
 def test_luohan_and_wusheng_actual_entry_commit_nu_without_toggle_or_extra_fee(self):
  for root in(s.LUOHAN,s.WUSHENG):
   for angry in(False,True):
    with self.subTest(root=root,angry=angry):
     f,r,e=self.ready(angry=angry);f.effect.powers[9]=(30,100)
     before=copy.deepcopy((e.state,r.cooldowns,f.effect.powers,r.store.state));saved=r.store.path.read_bytes()
     with patch.object(r.store,'_commit',side_effect=OSError('少林转怒入口存档失败')):
      audit.route(f,root,7811)
     self.assertFalse(e.last_result['accepted'])
     self.assertEqual((e.state,r.cooldowns,f.effect.powers,r.store.state),before)
     self.assertEqual(r.store.path.read_bytes(),saved)
     with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:
      audit.route(f,root,7811)
     self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(saves.call_count,1)
     self.assertEqual(e.state['career_semantics']['6']['counters']['stance'],'nu')
     self.assertTrue(e._buff(e.state,e.actor,110100,f.clock()))
     self.assertEqual(f.effect.powers[9],(30,100))
     committed=copy.deepcopy((e.state,r.cooldowns,f.effect.powers,r.store.state));saved=r.store.path.read_bytes()
     with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:
      audit.route(f,root,7811)
     self.assertEqual(saves.call_count,0)
     self.assertEqual((e.state,r.cooldowns,f.effect.powers,r.store.state),committed)
     self.assertEqual(r.store.path.read_bytes(),saved)
 def test_luohan_actual_first_knockback_terrain_and_superarmor_keep_one_damage(self):
  import native_career_phase_bridge as phase
  import native_career_target_motion_bridge as motion
  from native_career_target_runtime import tick as tick_motion
  for blocked,armor in((False,False),(True,False),(False,True)):
   with self.subTest(blocked=blocked,armor=armor):
    f,r,e=self.ready();f.effect.powers[9]=(30,100);r.boss['super_armor']=armor
    origin=f.f.terrain.point;before=r.boss['physical'];hp=r.boss['hp'][0]
    audit.route(f,s.LUOHAN,7812);self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertEqual([row['skill']for row in e.pending['plan']['stages']],[11009101])
    deadline=r.cooldowns[s.LUOHAN];quotes=[];original=phase.quote_player
    def capture(*args,**kwargs):
     result=original(*args,**kwargs);quotes.append(result);return result
    with patch.object(phase,'quote_player',side_effect=capture):
     r.accepted(f.skills.poll_replies())
     if blocked:
      pending=next(iter(getattr(e,motion.ATTR)[id(r)].rows.values()))['pending']
      request,=pending.job.requests
      self.assertEqual(len(request.points),4)
      f.f.terrain.results[request.ticket]=dict(scene=pending.job.authority.scope[2],
       points=[dict(**point,ok=False)for point in request.points])
     audit.pump(f,3);f.clock.advance(2);tick_motion(r,e)
    self.assertTrue(quotes);self.assertGreater(quotes[0]['damage'],0)
    self.assertTrue(all(row['skill_id']==11009101 and row['damage']==quotes[0]['damage']for row in quotes))
    self.assertEqual(hp-r.boss['hp'][0],quotes[0]['damage'])
    hits=[data for event,data in f.events if event=='dungeon_player_hit'and data['spell']==s.LUOHAN]
    self.assertEqual(len(hits),1);self.assertEqual(hits[0]['damage'],quotes[0]['damage'])
    controls=e.state.get('status',{}).get('career_controls',{})
    if armor:self.assertNotIn(str(r.boss['actor']),controls)
    else:self.assertEqual(controls[str(r.boss['actor'])]['control'],'knockback')
    if blocked or armor:self.assertEqual(r.boss['physical'],before)
    else:
     distance=math.dist(origin[:2],r.boss['physical'][:2])-math.dist(origin[:2],before[:2])
     self.assertAlmostEqual(distance,s.POLICY_VALUES['knockback_cm'],delta=1)
     committed=[data for event,data in f.events if event=='career_target_motion_committed']
     self.assertEqual(len(committed),1);self.assertFalse(committed[0]['arrival_verified'])
    after=copy.deepcopy((e.state,r.boss,r.cooldowns,f.effect.powers,r.store.state))
    with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:
     audit.route(f,s.LUOHAN,7812)
    self.assertEqual(saves.call_count,0)
    self.assertEqual((e.state,r.boss,r.cooldowns,f.effect.powers,r.store.state),after)
    self.assertEqual(r.cooldowns[s.LUOHAN],deadline)
 def test_stance_actual_tick_battle_out_of_battle_no_backlog_and_zero_returns_ya(self):
  f,r,e=self.ready();f.effect.powers[9]=(50,100)
  audit.route(f,s.STANCE,7782);audit.pump(f,3);self.assertEqual(f.effect.powers[9],(40,100))
  r.boss['aggro']=True;f.clock.advance(1)
  with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:ticks.poll(e)
  self.assertEqual(saves.call_count,1);self.assertEqual(f.effect.powers[9],(39,100))
  ticks.poll(e);self.assertEqual(f.effect.powers[9],(39,100))
  r.boss['aggro']=False;f.clock.advance(20);ticks.poll(e)
  self.assertEqual(f.effect.powers[9],(27,100))
  f.effect.powers[9]=(1,100);f.clock.advance(1);ticks.poll(e)
  self.assertEqual(f.effect.powers[9],(0,100))
  self.assertEqual(e.state['career_semantics']['6']['counters']['stance'],'ya')
  self.assertFalse(e._buff(e.state,e.actor,110100,f.clock()))
  self.assertNotIn(9,r.store.state.powers)
 def test_stance_actual_tick_store_failure_preserves_due_before_retry(self):
  f,r,e=self.ready();f.effect.powers[9]=(30,100)
  audit.route(f,s.STANCE,7783);audit.pump(f,3);r.boss['aggro']=True;f.clock.advance(1)
  before=copy.deepcopy((e.state,r.cooldowns,f.effect.powers,r.store.state,e._career_tick_cursor))
  saved=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('禅意周期存档失败')):ticks.poll(e)
  self.assertEqual((e.state,r.cooldowns,f.effect.powers,r.store.state,e._career_tick_cursor),before)
  self.assertEqual(r.store.path.read_bytes(),saved)
  with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:ticks.poll(e)
  self.assertEqual(saves.call_count,1);self.assertEqual(f.effect.powers[9],(19,100))
  ticks.poll(e);self.assertEqual(f.effect.powers[9],(19,100))
 def test_bodhi_actual_first_adds_ten_once_and_followup_does_not_repeat(self):
  f,r,e=self.ready();f.effect.powers[9]=(20,100)
  with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:
   audit.route(f,s.BODHI,7784)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(saves.call_count,1)
  self.assertEqual(f.effect.powers[9],(30,100));deadline=r.cooldowns[s.BODHI]
  audit.route(f,s.BODHI,7784);self.assertEqual(f.effect.powers[9],(30,100))
  audit.pump(f,1);before=f.effect.powers[9]
  audit.route(f,s.BODHI,7785);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(f.effect.powers[9],before);self.assertEqual(r.cooldowns[s.BODHI],deadline)
  self.assertNotIn(9,r.store.state.powers)
 def test_bodhi_shenbing_actual_heal_failed_store_retry_and_replay(self):
  from native_shenbing_passive_entry import bind
  from native_shenbing_combat_runtime import runtime_part
  from native_shenbing_passives import effects
  f,r,e=self.ready();draft=copy.deepcopy(r.store.state)
  draft.shenbing['rows'][11]=dict(level=32,zhiliao={},zhuhun=1)
  maximum=draft.powers[0][1];draft.powers[0]=(max(1,maximum//10),maximum)
  r.store._commit(draft);f.effect.powers[0]=draft.powers[0]
  bridge=bind(e,r.store,session_nonce='shaolin-private',wall_clock=lambda:1000.)
  expected_hp=(min(maximum,draft.powers[0][0]+effects(draft.shenbing)['heal']),maximum)
  before=copy.deepcopy((e.state,r.cooldowns,f.effect.powers,r.store.state,bridge._last_installed))
  saved=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('菩提神兵回血存档失败')):
   audit.route(f,s.BODHI,7820)
  self.assertFalse(e.last_result['accepted'])
  self.assertEqual((e.state,r.cooldowns,f.effect.powers,r.store.state,bridge._last_installed),before)
  self.assertEqual(r.store.path.read_bytes(),saved)
  with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:
   audit.route(f,s.BODHI,7820)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(saves.call_count,1)
  self.assertEqual(r.store.state.powers[0],expected_hp);self.assertEqual(f.effect.powers[0],expected_hp)
  rose=runtime_part(r.store.state.shenbing_runtime,'rose',actor=e.actor)
  self.assertEqual((rose['last_cast_serial'],rose['ready_at'],bridge._last_installed),(1,1030.,1))
  self.assertEqual(len(rose['events']),1)
  committed=copy.deepcopy((e.state,r.cooldowns,f.effect.powers,r.store.state,bridge._last_installed))
  saved=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:
   audit.route(f,s.BODHI,7820)
  self.assertEqual(saves.call_count,0)
  self.assertEqual((e.state,r.cooldowns,f.effect.powers,r.store.state,bridge._last_installed),committed)
  self.assertEqual(r.store.path.read_bytes(),saved)
  audit.pump(f,1);draft=copy.deepcopy(r.store.state);draft.powers[0]=(max(1,maximum//10),maximum)
  r.store._commit(draft);f.effect.powers[0]=draft.powers[0];deadline=r.cooldowns[s.BODHI]
  with patch.object(r.store,'_commit',wraps=r.store._commit)as saves:
   audit.route(f,s.BODHI,7821)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(saves.call_count,1)
  self.assertEqual(r.store.state.powers[0],draft.powers[0]);self.assertEqual(f.effect.powers[0],draft.powers[0])
  rose2=runtime_part(r.store.state.shenbing_runtime,'rose',actor=e.actor)
  self.assertEqual((rose2['last_cast_serial'],rose2['ready_at'],bridge._last_installed),(2,1030.,2))
  self.assertEqual(len(rose2['events']),2);self.assertEqual(r.cooldowns[s.BODHI],deadline)


if __name__=='__main__':unittest.main()
