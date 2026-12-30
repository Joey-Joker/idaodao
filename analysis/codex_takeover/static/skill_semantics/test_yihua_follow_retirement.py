"""原已送大音追随失败撤下；跟随敌人死亡不阻塞下一正常技能。"""
import copy,socket,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_image_subject_rebind as subject_fixture
from static.skill_semantics import test_yihua_shuyu_multi_follow as follow_fixture
from native_career_image_owner import NS
from native_local_server import LocalServer,ReplaySession,FrameReader,wire
from static.test_career_session_integration import CANDIDATE
import native_career_tick_owner as tick
import native_career_image_runtime as images


class FollowRetirementTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):subject_fixture.SubjectRebindTests.setUpClass()
 start=subject_fixture.SubjectRebindTests.start
 issue=subject_fixture.SubjectRebindTests.issue
 ready=follow_fixture.ShuyuMultiFollowTests.ready
 cast=follow_fixture.ShuyuMultiFollowTests.cast

 def retire(self,f,r,e,b,tx,rx,before):
  packets=[]
  for _ in range(2):
   p=images.next_prepare(r,e);self.assertIsNotNone(p,'已发送大音必须保留原撤下事务')
   images.validate_store_draft(p,p.after_store_state);r.store._commit(p.after_store_state)
   packets.extend(images.installed(r,e,p)['packets'])
   if packets:break
  self.assertTrue(packets,'失败follow没有发出已发送大音的原raw0撤下')
  packet=next(v for v in packets if b.owns_packet(v));self.assertEqual(packet[44],0)
  row=e.state[NS]['entities']['dayin']
  for key in('actor','until','created_at','subject','parent_cast','source_root'):
   self.assertEqual(row[key],before[key],key)
  self.assertEqual(row['phase'],'removing');self.assertIsNone(b.augment(dict(scope=e.scope)).get('image'))
  session=ReplaySession(CANDIDATE,[f.c],connection=tx);server=LocalServer.__new__(LocalServer)
  server._send_response(tx,packet,session,FrameReader());self.assertEqual(rx.recv(16384),wire(packet))
  server._send_response(tx,packet,session,FrameReader())
  with self.assertRaises(socket.timeout):rx.recv(16384)
  p=images.next_prepare(r,e);self.assertEqual(p.event,'transport')
  images.validate_store_draft(p,p.after_store_state);r.store._commit(p.after_store_state);images.installed(r,e,p)
  self.assertEqual(e.state[NS]['entities']['dayin']['phase'],'missing');self.assertFalse(b.pending_outbox());self.assertFalse(b._jobs)
  f.clock.now=before['until']+.01;self.assertIsNone(images.next_prepare(r,e))

 def test_actual_follow_target_killed_then_next_skill_before_tick_does_not_block(self):
  h,(f,r,e,b,tx,rx,c,actors)=self.start();tick.commit(h.pulse(f,r,e))
  before=copy.deepcopy(e.state[NS]['entities']['dayin']);subject=before['subject'];other=next(a for a in actors if a!=subject)
  r.state['mobs'][other]['hp']=(1,r.state['mobs'][other]['hp'][1]);r.entries[r.state['mobs'][other]['point_id']]['hp']=r.state['mobs'][other]['hp']
  self.issue(h,f,r,e,20007001,other,4490)
  self.assertEqual(r.state['mobs'][other]['hp'][0],0);self.assertGreater(r.state['mobs'][subject]['hp'][0],0)
  self.assertLess(f.clock(),e._career_tick_cursor['next_at'])
  self.issue(h,f,r,e,20002001,subject,4491)
  self.assertTrue(r.casts[(20002001,4491)]['hit']);self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])
  self.retire(f,r,e,b,tx,rx,before)

 def test_sent_follow_query_timeout_sends_original_remove_without_extending_lease(self):
  f,r,e,b,tx,rx,c,actors=self.ready();before=copy.deepcopy(e.state[NS]['entities']['dayin']);other=next(a for a in actors if a!=before['subject'])
  self.cast(f,r,e,other,4492);row=e.state[NS]['entities']['dayin'];ground=b._jobs[row['job']]
  f.clock.now=ground.deadline+.01;self.assertLess(f.clock(),before['until'])
  self.retire(f,r,e,b,tx,rx,before)

 def test_sent_follow_target_moved_sends_original_remove_without_extending_lease(self):
  f,r,e,b,tx,rx,c,actors=self.ready();before=copy.deepcopy(e.state[NS]['entities']['dayin']);other=next(a for a in actors if a!=before['subject'])
  self.cast(f,r,e,other,4493);node=r.state['mobs'][other];physical=node['physical_position'];wire_position=node['wire_position']
  node['physical_position']=(physical[0]+200,*physical[1:]);node['wire_position']=(wire_position[0]+200,*wire_position[1:])
  self.retire(f,r,e,b,tx,rx,before)

 def test_sent_follow_store_crossing_expiry_suppresses_new_spawn_and_removes_old_wire(self):
  f,r,e,b,tx,rx,c,actors=self.ready();before=copy.deepcopy(e.state[NS]['entities']['dayin']);other=next(a for a in actors if a!=before['subject'])
  self.assertGreater(before['transport_write'],0);self.cast(f,r,e,other,4494)
  ground=b._jobs[e.state[NS]['entities']['dayin']['job']]
  r.terrain.results[ground.ticket]=dict(scene=ground.scope[2],points=[dict(**q,ok=True,
   physical_z=ground.origin[2],wire_z=round(ground.target.wire[2]),z_factor=2)for q in ground.points])
  p=images.next_prepare(r,e);self.assertEqual(p.after['outbox']['operation'],'spawn');self.assertTrue(p.packets)
  images.validate_store_draft(p,p.after_store_state);original=r.store._commit
  def slow_store(draft):original(draft);f.clock.now=before['until']+.01
  with patch.object(r.store,'_commit',side_effect=slow_store):r.store._commit(p.after_store_state)
  result=images.installed(r,e,p);self.assertTrue(result['expired_spawn_dropped']);self.assertFalse(result['packets']);self.assertFalse(b.pending_outbox())
  with self.assertRaises(socket.timeout):rx.recv(16384)
  self.retire(f,r,e,b,tx,rx,before)


if __name__=='__main__':unittest.main(verbosity=2)
