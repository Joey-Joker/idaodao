"""Production update_profile/Coordinator/LocalServer with temporary Store only."""
import copy,socket,unittest
from unittest.mock import patch
from static.skill_semantics.test_career_image_owner import ImageOwnerTests
from native_career_image_owner import NS
import native_career_image_runtime as runtime
import native_career_image_profile as cleanup
from native_local_server import LocalServer,ReplaySession,FrameReader,wire
from static.test_career_session_integration import CANDIDATE

class ProfileTests(ImageOwnerTests):
 def bound(self):
  f,e,b,tx,rx,ctx=self.start(coordinated=True);p,_,_=self.route(f,e,b,20003001);self.answer(f,p)
  packet=self.settle(f,e,runtime.next_prepare(f.r,e))['packets'][0]
  server=LocalServer.__new__(LocalServer);session=ReplaySession(CANDIDATE,[f.c],connection=tx)
  server._send_response(tx,packet,session,FrameReader());self.assertEqual(rx.recv(4096),wire(packet))
  self.settle(f,e,runtime.next_prepare(f.r,e));self.assertTrue(b.augment(ctx)['image']['alive'])
  return f,e,b,tx,rx,ctx,packet,server,session
 def replace(self,f,e,*,changed=True):
  profile=copy.deepcopy(e.profile)
  if changed:profile['level']+=1
  draft=copy.deepcopy(f.store.state);f.store._commit(draft);f.c.profile=profile;e.update_profile(profile)
  return profile
 def send(self,server,session,tx,packet):server._send_response(tx,packet,session,FrameReader())
 def test_actual_update_profile_removes_native_image_once_and_retains_unrelated_state(self):
  f,e,b,tx,rx,ctx,old,server,session=self.bound();e.state['independent']={'revision':4}
  self.replace(f,e);self.assertIsNone(f.c.career_image_owner);self.assertNotIn(NS,e.state);self.assertEqual(e.state['independent'],{'revision':4})
  packets=cleanup.poll_packets(f.c);self.assertEqual(len(packets),1);self.assertEqual(packets[0][44],0)
  self.send(server,session,tx,packets[0]);self.assertEqual(rx.recv(4096),wire(packets[0]));self.assertFalse(cleanup.poll_packets(f.c))
  self.send(server,session,tx,packets[0]);self.send(server,session,tx,old)
  with self.assertRaises(socket.timeout):rx.recv(4096)
 def test_equal_fingerprint_real_update_rebinds_without_revoking_or_extending(self):
  f,e,b,tx,rx,ctx,old,server,session=self.bound();image=b.augment(ctx)['image'];new=self.replace(f,e,changed=False)
  self.assertIs(e.profile,new);self.assertIs(f.c.career_image_owner,b);self.assertEqual(b.augment(ctx)['image'],image);self.assertFalse(cleanup.poll_packets(f.c))
 def test_late_queued_spawn_after_actual_ack_is_consumed_not_ordinary_sendall(self):
  f,e,b,tx,rx,ctx,packet,server,session=self.bound();self.assertFalse(b.pending_outbox())
  self.send(server,session,tx,packet)
  with self.assertRaises(socket.timeout):rx.recv(4096)
  # Only its own sealed frame is swallowed; unrelated frames use original path.
  ordinary=packet[:10]+b'\x01\x01'+packet[12:]
  self.send(server,session,tx,ordinary);self.assertEqual(rx.recv(4096),wire(ordinary))
 def test_profile_changed_after_oldframe_queue_does_not_resend_spawn(self):
  f,e,b,tx,rx,ctx,old,server,session=self.bound();queued=[old];self.replace(f,e)
  for packet in queued:self.send(server,session,tx,packet)
  with self.assertRaises(socket.timeout):rx.recv(4096)
  packet=cleanup.poll_packets(f.c)[0];self.send(server,session,tx,packet);self.assertEqual(rx.recv(4096),wire(packet))
 def test_actual_scene_reset_consumes_history_and_old_cleanup_without_oldscene_wire(self):
  from native_career_entity_runtime import reset
  f,e,b,tx,rx,ctx,old,server,session=self.bound();self.replace(f,e);remove=cleanup.poll_packets(f.c)[0]
  reset(f.c);f.c.npcs.scene='d'*32;e.state=None;e.scope=None
  self.send(server,session,tx,old);self.send(server,session,tx,remove);self.assertFalse(cleanup.poll_packets(f.c))
  with self.assertRaises(socket.timeout):rx.recv(4096)
 def test_original_profile_store_failure_does_not_retire_or_queue_cleanup(self):
  f,e,b,tx,rx,ctx,old,server,session=self.bound();before=copy.deepcopy(e.state);disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('isolated profile Store failure')):
   with self.assertRaises(OSError):self.replace(f,e)
  self.assertIs(f.c.career_image_owner,b);self.assertEqual(e.state,before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(cleanup.poll_packets(f.c));self.assertTrue(b.augment(ctx)['image']['alive'])
 def test_changed_profile_without_original_new_store_is_rejected_before_detach(self):
  f,e,b,tx,rx,ctx,old,server,session=self.bound();new=copy.deepcopy(e.profile);new['level']+=1;f.c.profile=new
  with self.assertRaises(ValueError):e.update_profile(new)
  self.assertIs(f.c.career_image_owner,b);self.assertIn(NS,e.state);self.assertFalse(cleanup.poll_packets(f.c))

def load_tests(loader,tests,pattern):return unittest.TestSuite(ProfileTests(name)for name in ProfileTests.__dict__ if name.startswith('test_'))
if __name__=='__main__':unittest.main()
