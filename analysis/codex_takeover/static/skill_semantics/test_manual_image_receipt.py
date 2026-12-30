"""星雨原手动输入只接受同阶段已提交镜像回执，不借用本地NPC记录。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_tangmen_dark_image as fixture
import native_career_manual_groups as groups
import native_career_image_transfer as transfer


class ManualImageReceiptTests(unittest.TestCase):
 attacker_career=4
 @classmethod
 def setUpClass(cls):fixture.DarkImageTests.setUpClass();cls.profiles=fixture.DarkImageTests.profiles
 peer=fixture.DarkImageTests.peer
 ready=fixture.DarkImageTests.ready
 activate=fixture.DarkImageTests.activate
 packets=fixture.DarkImageTests.packets
 deliver=fixture.DarkImageTests.deliver
 raw=fixture.DarkImageTests.raw
 start_cast=fixture.DarkImageTests.start_cast
 receive_hit=fixture.DarkImageTests.receive_hit
 advance=fixture.DarkImageTests.advance
 setup_source=fixture.DarkImageTests.setup_source
 primary=fixture.DarkImageTests.primary

 def pending(self,flow):
  f,w,e=self.target;w.accepted(self.start_cast(14101001,flow)or[])
  for _ in range(30):
   if transfer.blocked(e):return e._remote_image_pending
   self.advance(.05);w.accepted(f.skills.poll_replies())
  self.fail('原星雨首击未进入真实镜像回执等待')

 def test_receiver_and_attacker_store_must_both_commit_before_manual_next_input(self):
  f,w,e=self.setup_source();pending=self.pending(5801);source=groups._module()._rows(e)[14101001]
  self.advance(1.01);self.assertFalse(groups._settled(source));self.assertIsNone(groups.lease(e,14101001,e.scope,f.clock()))
  self.receive_hit();hp=self.source[1].boss['hp'];before=copy.deepcopy((e.state,w.store.state,w.rng.getstate(),f.effect.powers))
  with patch.object(w.store,'_commit',side_effect=OSError('manual image ACK store')):
   self.assertFalse(transfer.poll(e))
  self.assertEqual((e.state,w.store.state,w.rng.getstate(),f.effect.powers),before)
  self.assertFalse(groups._settled(source));self.assertIsNone(groups.lease(e,14101001,e.scope,f.clock()))
  w.accepted(transfer.poll(e));self.assertEqual(self.source[1].boss['hp'],hp)
  self.assertTrue(groups._settled(source));self.assertIsNone(groups.lease(e,14101001,e.scope,f.clock()))
  self.advance(e.pending['next_at']-f.clock()+.00001)
  self.assertIsNotNone(groups.lease(e,14101001,e.scope,f.clock()))
  cooldowns=copy.deepcopy(w.cooldowns);rng=w.rng.getstate();state=copy.deepcopy(e.state)
  self.assertFalse(transfer.poll(e));self.assertEqual((w.rng.getstate(),e.state),(rng,state))
  second=self.primary(14101001,5802);self.assertEqual(second.row['id'],14101201)
  self.assertEqual(w.cooldowns,cooldowns);self.assertEqual(pending.row['id'],14101101)

 def test_done_key_alone_or_other_phase_owner_scope_cannot_unlock_input(self):
  f,w,e=self.setup_source();pending=self.primary(14101001,5810);self.advance(1.01)
  source=groups._module()._rows(e)[14101001];frames=e._remote_image_frames
  self.assertTrue(groups._settled(source));self.assertIn(pending.offer['key'],e.state['status'][transfer.DONE])
  row=next(r for r in frames.values()if r['phase']is pending.phase)
  for field,value in(('phase',dict(pending.phase)),('owner',self.source[1]),('entry',self.source[2]),('scope',(e.actor,0,0,0)),('key','other-phase')):
   with self.subTest(field=field):
    old=row[field];row[field]=value
    try:self.assertFalse(groups._settled(source));self.assertIsNone(groups.lease(e,14101001,e.scope,f.clock()))
    finally:row[field]=old
  e._remote_image_frames={}
  try:self.assertFalse(groups._settled(source))
  finally:e._remote_image_frames=frames
  self.assertTrue(groups._settled(source))

 def test_successful_remote_receipt_keeps_original_hold_and_three_second_window(self):
  f,w,e=self.setup_source();self.primary(14101001,5820);source=groups._module()._rows(e)[14101001]
  self.assertLess(f.clock(),source.eligible_at);self.assertTrue(groups._settled(source))
  self.assertIsNone(groups.lease(e,14101001,e.scope,f.clock()))
  self.advance(max(source.eligible_at,e.pending['next_at'])-f.clock()+.00001)
  self.assertIsNotNone(groups.lease(e,14101001,e.scope,f.clock()))
  self.advance(source.until-f.clock()+.00001);self.assertIsNone(groups.lease(e,14101001,e.scope,f.clock()))


if __name__=='__main__':unittest.main()
