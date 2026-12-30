"""逆骨尘已确认远端命中不再受先前地形查询期限截断。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_sister_image as fixture
from static.skill_semantics import test_career_team_effects as team_fixture
import native_career_image_transfer as transfer
import native_career_tick_owner as ticks


class InverseAckLifetimeTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.SisterImageTests.setUpClass();cls.profiles=fixture.SisterImageTests.profiles
 peer=fixture.SisterImageTests.peer
 ready=fixture.SisterImageTests.ready
 activate=fixture.SisterImageTests.activate
 packets=fixture.SisterImageTests.packets
 deliver=fixture.SisterImageTests.deliver
 raw=fixture.SisterImageTests.raw
 start_cast=fixture.SisterImageTests.start_cast
 summon=fixture.SisterImageTests.summon
 inverse_pending=fixture.SisterImageTests.inverse_pending
 receive_hit=fixture.SisterImageTests.receive_hit
 kill_sister=fixture.SisterImageTests.kill_sister

 def late_hit(self,*,past_phase=False):
  service=self.summon();pending=self.inverse_pending(1180);self.receive_hit();f,w,e=self.target
  job=e._xueyi_sister_command_jobs[pending.raw]
  boundary=max(job['deadline'],pending.phase['expires'])if past_phase else job['deadline']
  team_fixture.TeamEffectTests.advance(self,boundary-f.clock()+.05)
  self.assertLess(f.clock(),transfer._ack(pending)['until'])
  return service,pending,job

 def test_confirmed_hit_after_ground_deadline_delivers_one_blink_and_ten_shadow(self):
  service,pending,job=self.late_hit();f,w,e=self.target;sw=self.source[1]
  hp=sw.boss['hp'];shadow=f.effect.powers[10][0];position=service.ledger()['entity']['position']
  out=f.skills.poll_replies();self.assertFalse(transfer.blocked(e));self.assertFalse(e._xueyi_sister_command_jobs)
  self.assertEqual(sw.boss['hp'],hp);self.assertEqual(f.effect.powers[10][0],shadow+10)
  blinks=[packet for packet in out if packet[4:8]==b'\0\0\0\x0f'];self.assertEqual(len(blinks),1)
  self.assertIs(out[0],blinks[0]);self.assertEqual(service.ledger()['entity']['position'],position)
  w.c.sister_runtime.send_owned_response(w.c.connection,blinks[0]);self.sockets[e.actor][1].recv(16384)
  team_fixture.TeamEffectTests.advance(self,.26);ticks.commit(ticks.prepare(e))
  self.assertEqual(service.ledger()['entity']['position'],job['ready']['physical'])
  w.accepted([pending.raw]);self.assertEqual(sw.boss['hp'],hp);self.assertEqual(f.effect.powers[10][0],shadow+10)

 def test_confirmed_hit_after_original_phase_expiry_uses_current_receipt(self):
  service,pending,job=self.late_hit(past_phase=True);f,w,e=self.target;before=f.effect.powers[10][0]
  self.assertIsNone(e.authorize(pending.raw));out=f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e));self.assertEqual(f.effect.powers[10][0],before+10)
  self.assertEqual(sum(packet[4:8]==b'\0\0\0\x0f'for packet in out),1)

 def test_late_ack_store_failure_retries_without_repeating_source_damage_or_shadow(self):
  service,pending,job=self.late_hit();f,w,e=self.target
  before=copy.deepcopy((w.store.state,e.state,w.rng.getstate(),f.effect.powers));hp=self.source[1].boss['hp']
  with patch.object(w.store,'_commit',side_effect=OSError('late inverse receipt Store')):self.assertEqual(f.skills.poll_replies(),[])
  self.assertEqual((w.store.state,e.state,w.rng.getstate(),f.effect.powers),before)
  self.assertIs(e._xueyi_sister_command_jobs[pending.raw],job);self.assertTrue(transfer.blocked(e))
  out=f.skills.poll_replies();self.assertFalse(transfer.blocked(e));self.assertEqual(self.source[1].boss['hp'],hp)
  self.assertEqual(f.effect.powers[10][0],before[3][10][0]+10)
  self.assertEqual(sum(packet[4:8]==b'\0\0\0\x0f'for packet in out),1)
  w.accepted([pending.raw]);self.assertEqual(f.effect.powers[10][0],before[3][10][0]+10)
  self.assertEqual(self.source[1].boss['hp'],hp)

 def test_ground_reply_after_deadline_never_produces_attack(self):
  service=self.summon();f,w,e=self.target;before=copy.deepcopy((service.ledger()['entity'],self.source[1].boss))
  w.accepted(self.start_cast(11141045,1181)or[])
  for _ in range(20):
   if e.__dict__.get('_xueyi_sister_command_jobs'):break
   team_fixture.TeamEffectTests.advance(self,.05);w.accepted(f.skills.poll_replies())
  job=next(iter(e._xueyi_sister_command_jobs.values()));self.assertIsNone(job['ready']);shadow=f.effect.powers[10]
  team_fixture.TeamEffectTests.advance(self,job['deadline']-f.clock()+.01)
  w.terrain.results[job['ticket']]=dict(scene=e.scope[2],points=[dict(**point,ok=True,physical_z=1000,wire_z=10)for point in job['points']])
  out=f.skills.poll_replies();self.assertFalse(transfer.blocked(e));self.assertFalse(e._xueyi_sister_command_jobs)
  self.assertFalse(transfer.incoming(self.source[1],self.source[2]));self.assertEqual(f.effect.powers[10],shadow)
  self.assertEqual((service.ledger()['entity'],self.source[1].boss),before)
  self.assertFalse(any(packet[4:8]==b'\0\0\0\x0f'for packet in out))
  self.assertTrue(any(key=='xueyi_inverse_ground_rejected'for key,value in f.events))

 def test_pending_without_source_commit_cannot_bypass_ground_deadline(self):
  import native_xueyi_sister_command as inverse
  self.summon();pending=self.inverse_pending(1182);f,w,e=self.target;job=e._xueyi_sister_command_jobs[pending.raw]
  team_fixture.TeamEffectTests.advance(self,job['deadline']-f.clock()+.05);self.assertIsNone(transfer._ack(pending))
  with transfer.projection(pending):
   with self.assertRaisesRegex(ValueError,'实际已提交镜像命中回执'):inverse._validate(e,job,committed=pending)
  self.assertEqual(self.source[1].boss['hp'][0],700000)

 def test_confirmed_late_ack_does_not_authorize_cancelled_phase(self):
  service,pending,job=self.late_hit();f,w,e=self.target;before=f.effect.powers[10];hp=self.source[1].boss['hp']
  e.cancel('other_accepted_cast')
  with self.assertRaises(ValueError):transfer.settle(pending,transfer._ack(pending))
  self.assertEqual(f.effect.powers[10],before);self.assertEqual(self.source[1].boss['hp'],hp)
  self.assertIsNone(service.ledger()['pending'])

 def test_sister_death_after_confirmed_hit_keeps_late_reward_without_blink_or_revive(self):
  service,pending,job=self.late_hit();f,w,e=self.target;self.kill_sister(service);shadow=f.effect.powers[10][0]
  hp=self.source[1].boss['hp'];out=f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e));self.assertFalse(e._xueyi_sister_command_jobs)
  self.assertEqual(f.effect.powers[10][0],shadow+10);self.assertEqual(self.source[1].boss['hp'],hp)
  self.assertIsNone(service.ledger()['entity']);self.assertFalse(any(packet[4:8]==b'\0\0\0\x0f'for packet in out))

 def test_confirmed_late_ack_does_not_authorize_replaced_connection_lifetime(self):
  service,pending,job=self.late_hit();f,w,e=self.target;before=f.effect.powers[10];ack=transfer._ack(pending)
  w.c.session_nonce='replacement-session'
  with self.assertRaises(ValueError):transfer.settle(pending,ack)
  self.assertEqual(f.effect.powers[10],before);self.assertIsNone(service.ledger()['pending'])


if __name__=='__main__':unittest.main(verbosity=2)
