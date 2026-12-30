"""Original ground ticket,real BC_MOVE7/socket receipt and one owner Store."""
import copy,socket,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_sister_owner as fixture
from native_career_sister_follow import driver,SPEED
from native_local_server import wire

class SisterFollowTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.SisterOwnerTests.setUpClass();cls.profiles=fixture.SisterOwnerTests.profiles
 start=fixture.SisterOwnerTests.start;proof=fixture.SisterOwnerTests.proof;prepare=fixture.SisterOwnerTests.prepare;commit=fixture.SisterOwnerTests.commit;present=fixture.SisterOwnerTests.present
 def move(self):
  f,e,s,tx,rx,c=self.present();d=driver(s);origin=s.ledger()['entity']['position'];f.f.terrain.point=(origin[0]+400,*origin[1:])
  self.assertIsNone(d.prepare());j=d.job;self.assertIsNotNone(j)
  f.f.terrain.results[j['ticket']]=dict(scene=s.scope[2],points=[dict(**q,ok=True,physical_z=1000,wire_z=10)for q in j['points']])
  p=d.prepare();self.assertEqual(s.ledger()['entity']['position'],origin);self.assertEqual(p.packets[0][4:8],(7).to_bytes(4,'big'))
  return f,e,s,d,p,tx,rx,origin
 def test_grounded_move_store_then_actual_send_receipt_then_timeline_no_fake_arrival(self):
  f,e,s,d,p,tx,rx,origin=self.move();self.commit(f,s,p);self.assertEqual(s.ledger()['entity']['position'],origin)
  self.assertIsNone(d.prepare());self.assertEqual(s.ledger()['entity']['position'],origin)
  self.assertTrue(d.send_if_owned(tx,p.packets[0]));self.assertEqual(rx.recv(4096),wire(p.packets[0]));ack=d.prepare();self.commit(f,s,ack)
  self.assertIn('follow_motion',s.ledger()['entity']);self.assertEqual(s.ledger()['entity']['position'],origin)
  f.clock.advance(.25);progress=d.prepare();self.commit(f,s,progress)
  self.assertAlmostEqual(s.ledger()['entity']['position'][0],origin[0]+SPEED*.25)
  self.assertFalse(s.augment(dict(scope=s.scope))['sister']['client_physics_observed'])
  f.clock.advance(10);stop=d.prepare();self.commit(f,s,stop);self.assertEqual(s.ledger()['entity']['position'][0],origin[0]+400)
  self.assertNotIn('follow_motion',s.ledger()['entity']);self.assertEqual(int.from_bytes(stop.packets[0][4:8],'big'),7)
 def test_move_io_failure_does_not_advance_position_or_emit_uncommitted_command(self):
  f,e,s,d,p,tx,rx,origin=self.move();before=copy.deepcopy((e.state,f.store.state))
  with patch('native_purchase_store.os.replace',side_effect=OSError('follow IO')):
   with self.assertRaises(OSError):self.commit(f,s,p)
  self.assertEqual((e.state,f.store.state),before);self.assertFalse(d.outbox());self.assertFalse(d.send_if_owned(tx,p.packets[0]))
  self.commit(f,s,p);self.assertTrue(d.outbox())
 def test_send_failure_no_motion_and_ack_io_retry_never_resends(self):
  f,e,s,d,p,tx,rx,origin=self.move();self.commit(f,s,p);tx.shutdown(socket.SHUT_WR)
  with self.assertRaises(OSError):d.send_if_owned(tx,p.packets[0])
  self.assertFalse(d.receipts);self.assertNotIn('follow_motion',s.ledger()['entity'])
  f,e,s,d,p,tx,rx,origin=self.move();self.commit(f,s,p);d.send_if_owned(tx,p.packets[0]);rx.recv(4096);ack=d.prepare()
  with patch('native_purchase_store.os.replace',side_effect=OSError('follow ack IO')):
   with self.assertRaises(OSError):self.commit(f,s,ack)
  self.assertTrue(d.send_if_owned(tx,p.packets[0]))
  with self.assertRaises(socket.timeout):rx.recv(1)
  self.commit(f,s,d.prepare());self.assertIn('follow_motion',s.ledger()['entity'])
 def test_new_cast_unsent_drops_and_sent_stops_without_player_move_or_teleport(self):
  f,e,s,d,p,tx,rx,origin=self.move();self.commit(f,s,p);e.generation+=1;self.assertFalse(d.outbox());q=d.prepare();self.commit(f,s,q)
  self.assertEqual(s.ledger()['entity']['position'],origin);self.assertNotIn('follow_outbox',s.ledger())
  f,e,s,d,p,tx,rx,origin=self.move();self.commit(f,s,p);d.send_if_owned(tx,p.packets[0]);rx.recv(4096);f.clock.advance(.1);e.generation+=1
  q=d.prepare();self.commit(f,s,q);self.assertAlmostEqual(s.ledger()['entity']['position'][0],origin[0]+50)
  self.assertEqual(s.ledger()['follow_outbox']['kind'],'stop');self.assertNotIn('follow_motion',s.ledger()['entity'])
 def test_bad_terrain_wrong_scene_new_cast_drift_and_recall_never_emit_old_move(self):
  for mode in('height','scene','generation','drift','exit'):
   f,e,s,tx,rx,c=self.present();d=driver(s);origin=s.ledger()['entity']['position'];f.f.terrain.point=(origin[0]+400,*origin[1:]);d.prepare();j=d.job
   answer=dict(scene=s.scope[2],points=[dict(**q,ok=True,physical_z=1000,wire_z=10)for q in j['points']])
   if mode=='height':answer['points'][2]['physical_z']+=1000
   elif mode=='scene':answer['scene']='foreign'
   elif mode=='generation':e.generation+=1
   elif mode=='drift':f.f.terrain.point=(origin[0]+600,*origin[1:])
   else:self.commit(f,s,s.prepare_remove('actual-exit'))
   f.f.terrain.results[j['ticket']]=answer
   if mode in('height','scene'):
    with self.assertRaises(ValueError):d.prepare()
   else:self.assertIsNone(d.prepare())
   self.assertFalse(d.outbox())

if __name__=='__main__':unittest.main(verbosity=2)
