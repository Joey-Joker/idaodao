"""无生法忍真实双socket队友、各自Store、实际命中/tick/速度。"""
import copy,math,unittest
from pathlib import Path
from unittest.mock import patch
from static.skill_semantics import test_career_team_effects as fx
from static.skill_semantics import audit_description_forms as audit
import native_career_phase_bridge as phase
import native_career_tick_owner as ticks
import native_career_speed_owner as speed
import native_shaolin_team_source as source

class ShaolinTeamTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fx.TeamEffectTests.setUpClass();cls.profiles=fx.TeamEffectTests.profiles
 peer=fx.TeamEffectTests.peer
 ready=fx.TeamEffectTests.ready
 advance=fx.TeamEffectTests.advance
 cast=fx.TeamEffectTests.cast
 def team(self,group=11013012,career=3):
  self.ready(group=group,career=career,source_career=6);self.cast(source.ROOT)
 def route_target(self,root,flow):
  f,w,e=self.target;raw=audit.request(root,flow,w.boss['actor'],actor=e.actor,direction=math.pi)
  pre=w.preflight(0x172,raw)
  return pre if pre is not None else w.accepted(f.skills.handle_request(0x172,raw)or[])
 def hit(self,flow=7650):
  f,w,e=self.target;seen=[];original=phase.quote_player
  def capture(p,*a,**kw):
   result=original(p,*a,**kw);seen.append(p);return result
  with patch.object(phase,'quote_player',side_effect=capture):
   self.route_target(13121001 if e.profile['id']==3 else 11001001,flow);audit.pump(f,3)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertTrue(seen)
  return seen
 def test_real_nonshaolin_recipient_has_shared_base_and_selected_knack(self):
  for group,attack,damage in((11013012,1.2,1.3),(11013011,1.32,1)):
   with self.subTest(group=group):
    self.team(group);before=copy.deepcopy(self.source[2].state)
    rows=self.hit();self.assertAlmostEqual(rows[0].math.external_attack_factor,attack)
    self.assertAlmostEqual(rows[0].math.damage_factor,damage)
    self.assertEqual(self.source[2].state,before);self.doCleanups()
 def test_leave_stale_layer_distance_and_expiry_have_no_aura_damage(self):
  for mode in('leave','stale','layer','outside','expired'):
   with self.subTest(mode=mode):
    self.team();f,w,e=self.target
    if mode=='leave':self.source[1].c.team.detach()
    elif mode=='stale':self.advance(1.01,publish=False)
    elif mode=='expired':self.advance(10)
    else:
     origin=self.source[0].f.terrain.point
     self.source[0].f.terrain.point=(*origin[:3],origin[3]+1)if mode=='layer'else(origin[0]+3001,*origin[1:])
     self.source[1].c.team.refresh_effects()
    rows=self.hit();self.assertEqual(rows[0].math.external_attack_factor,1)
    self.assertEqual(rows[0].math.damage_factor,1);self.doCleanups()
 def test_source_failed_store_never_publishes(self):
  self.ready(group=11013012,career=3,source_career=6);f,w,e=self.source
  with patch.object(w.store,'_commit',side_effect=OSError('来源存档失败')):audit.route(f,source.ROOT,7651)
  self.assertFalse(e.last_result['accepted']);w.c.team.refresh_effects()
  self.assertEqual(self.hit()[0].math.external_attack_factor,1)
 def test_source_leaves_between_real_damage_quote_and_finish_rolls_back_hit(self):
  self.team();f,w,e=self.target;hp=w.boss['hp'];disk=w.store.path.read_bytes()
  self.route_target(13121001,7652);original=phase.quote_player
  def leave(*a,**kw):
   result=original(*a,**kw);self.source[1].c.team.detach();return result
  with patch.object(phase,'quote_player',side_effect=leave):w.accepted(f.skills.poll_replies())
  self.assertEqual(w.boss['hp'],hp)
  self.assertTrue(any(k=='career_description_phase_exception'and '队友来源'in str(v)for k,v in f.events))
 def test_shaolin_actual_tick_zen_once_no_backlog_and_empower_once(self):
  self.team(career=6);f,w,e=self.target;f.effect.powers[9]=(20,100)
  ticks.bind(w,e);ticks.poll(e);self.advance(1);ticks.poll(e)
  # 私服此刻未战斗，既有脱战-10与真实队友+4在同一次接收者Store。
  self.assertEqual(f.effect.powers[9],(14,100));before=copy.deepcopy(e.state)
  ticks.poll(e);self.assertEqual(e.state,before)
  self.assertIn('team_source',e.state['career_semantics']['6']['statuses']['luohan_empower'])
  self.advance(3);ticks.poll(e);self.assertEqual(f.effect.powers[9],(8,100))
 def test_recipient_speed_uses_own_actual_roles_baseline_and_leave_restores(self):
  self.team();f,w,e=self.target
  from native_roles import Roles
  w.c.role=dict(actor_id=e.actor,career=3)
  w.c.roles=Roles(Path(__file__).resolve().parents[2]/'player_speed_candidate.dat',
    Path(f.f.tmp.name)/'party_roles.json',f.emit,lambda *a:None,lambda *a:True,lambda *a:[])
  ticks.bind(w,e);packets=ticks.poll(e)
  def speeds(rows):return [speed.decode(p)['walk']for p in rows if len(p)==32 and int.from_bytes(p[4:8],'big')==0xda3 and p[22]==11]
  self.assertEqual(speeds(packets),[600]);self.source[1].c.team.detach()
  self.advance(1,publish=False);self.assertEqual(speeds(ticks.poll(e)),[500])
 def test_real_recipient_luohan_consumes_empower_once_and_leaving_revokes_it(self):
  for leave in(False,True):
   with self.subTest(leave=leave):
    self.team(group=11013011,career=6);f,w,e=self.target;ticks.bind(w,e);ticks.poll(e)
    self.route_target(11009001,7660);w.accepted(f.skills.poll_replies());self.advance(.81)
    w.accepted(f.skills.poll_replies())
    if leave:self.source[1].c.team.detach()
    self.route_target(11009001,7661);self.assertTrue(e.last_result['accepted'],e.last_result)
    w.accepted(f.skills.poll_replies());self.advance(.61,publish=not leave);rows=[];original=phase.quote_player
    def capture(p,*a,**kw):
     result=original(p,*a,**kw);rows.append(p);return result
    with patch.object(phase,'quote_player',side_effect=capture):w.accepted(f.skills.poll_replies())
    self.assertTrue(rows);self.assertEqual(rows[0].math.damage_factor,1 if leave else 1.5)
    self.advance(.3,publish=not leave);ticks.poll(e)
    self.assertNotIn('luohan_empower',e.state['career_semantics']['6']['statuses']);self.doCleanups()
 def test_recipient_zen_failed_store_does_not_consume_tick_then_retries(self):
  self.team(career=6);f,w,e=self.target;f.effect.powers[9]=(30,100)
  ticks.bind(w,e);ticks.poll(e);self.advance(1);before=copy.deepcopy((e.state,f.effect.powers))
  disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('队友禅意存档失败')):ticks.poll(e)
  self.assertEqual((e.state,f.effect.powers),before);self.assertEqual(w.store.path.read_bytes(),disk)
  ticks.poll(e);self.assertEqual(f.effect.powers[9],(24,100))

if __name__=='__main__':unittest.main(verbosity=2)
