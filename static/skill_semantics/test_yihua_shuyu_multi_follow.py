"""真实公共漱玉多目标命中只跟随一个目标，原幻象身份与寿命不变。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_yihua_dayin_owner as fixture
from static.world_mobs.test_world_mob_runtime import request
from native_career_image_owner import NS
from native_local_server import LocalServer,ReplaySession,FrameReader,wire
from static.test_career_session_integration import CANDIDATE
import native_career_tick_owner as tick

ROOT=20007001


class ShuyuMultiFollowTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.DayinProductionTests.setUpClass()
 def ready(self):
  h=fixture.DayinProductionTests();self.addCleanup(h.doCleanups)
  f,r,e,b,tx,rx,context,actors=h.active(public=True)
  f.skills.movement.sampled=True
  return f,r,e,b,tx,rx,context,actors
 def place(self,r,actor,context,dx,dy):
  p=context['position'];node=r.state['mobs'][actor];z=node['wire_position'][2]
  node['physical_position']=(p[0]+dx,p[1]+dy,p[2],p[3])
  node['wire_position']=(round(p[0]+dx),round(p[1]+dy),round(z),p[3])
 def cast(self,f,r,e,target,flow):
  raw=request(ROOT,flow,target,actor=e.actor,direction=0.)
  # Only hold the unrelated periodic field while exercising original C2S,
  # issued phase, per-target damage, source seal and follow transaction.
  with patch.object(tick,'poll',return_value=[]):
   pre=r.preflight(0x172,raw)
   r.accepted(f.skills.handle_request(0x172,raw)or[])if pre is None else pre
   self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.last_result['flow'],flow)
   for _ in range(30):
    r.accepted(f.skills.poll_replies())
    if r.casts[(ROOT,flow)].get('hit'):break
    f.clock.now+=.05
   else:self.fail('Actual original Shuyu phase did not complete')
  self.assertTrue(r.casts[(ROOT,flow)]['charged'])
  self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])
  return [v for k,v in f.events if k=='world_mob_hit'and v['spell']==ROOT]
 def settle(self,f,r,e,b,tx,rx):
  row=e.state[NS]['entities']['dayin'];ground=b._jobs[row['job']]
  r.terrain.results[ground.ticket]=dict(scene=ground.scope[2],points=[dict(**q,ok=True,
   physical_z=ground.origin[2],wire_z=round(ground.target.wire[2]),z_factor=2)for q in ground.points])
  f.clock.now+=.26;p=tick.prepare(e);self.assertIsNotNone(p);self.assertEqual(p.image.event,'poll')
  packets=tick.commit(p);packet=next(v for v in packets if b.owns_packet(v))
  session=ReplaySession(CANDIDATE,[f.c],connection=tx);server=LocalServer.__new__(LocalServer)
  server._send_response(tx,packet,session,FrameReader());self.assertEqual(rx.recv(16384),wire(packet))
  f.clock.now+=1.01;p=tick.prepare(e);self.assertIsNotNone(p);self.assertEqual(p.image.event,'transport');tick.commit(p)
  row=e.state[NS]['entities']['dayin'];self.assertEqual(row['phase'],'active');self.assertGreater(row['transport_write'],0)
  return row,ground
 def assert_follow(self,f,r,e,b,tx,rx,before,target,hits,expected_hits):
  self.assertEqual({v['actor']for v in hits if v['damage']>0},set(expected_hits))
  row=e.state[NS]['entities']['dayin'];self.assertEqual(row['phase'],'ground')
  self.assertEqual(row['follow_target'],target);self.assertEqual(set(e.state[NS]['entities']),{'dayin'})
  follows=[v for k,v in f.events if k=='career_image_lifecycle_committed'and v['operation']=='follow']
  self.assertEqual(len(follows),1);self.assertEqual({v['target']for v in follows[0]['handled']},set(expected_hits))
  self.assertEqual(len(b._jobs),1);self.assertIs(b._jobs[row['job']].target.node,r.state['mobs'][target])
  row,ground=self.settle(f,r,e,b,tx,rx)
  self.assertEqual(tuple(row['physical']),ground.destination)
  for key in('actor','until','created_at','subject','parent_cast','source_root'):
   self.assertEqual(row[key],before[key],key)
 def test_selected_actual_hit_wins_among_two_real_hits(self):
  f,r,e,b,tx,rx,c,actors=self.ready();before=copy.deepcopy(e.state[NS]['entities']['dayin'])
  selected=actors[-1];self.assertNotEqual(selected,before['subject'])
  hits=self.cast(f,r,e,selected,4401)
  self.assert_follow(f,r,e,b,tx,rx,before,selected,hits,actors)
 def test_selected_behind_misses_and_first_actual_hit_is_followed(self):
  f,r,e,b,tx,rx,c,actors=self.ready();before=copy.deepcopy(e.state[NS]['entities']['dayin'])
  selected=actors[-1];actual=actors[0]
  self.place(r,selected,c,-100,0);self.place(r,actual,c,100,0)
  hits=self.cast(f,r,e,selected,4402)
  self.assert_follow(f,r,e,b,tx,rx,before,actual,hits,[actual])
 def test_all_targets_behind_have_no_hit_or_follow(self):
  f,r,e,b,tx,rx,c,actors=self.ready();before=copy.deepcopy(e.state[NS]['entities']['dayin'])
  for i,actor in enumerate(actors):self.place(r,actor,c,-100-i*100,0)
  hp={a:r.state['mobs'][a]['hp']for a in actors};hits=self.cast(f,r,e,actors[-1],4403)
  self.assertEqual(hits,[]);self.assertEqual({a:r.state['mobs'][a]['hp']for a in actors},hp)
  self.assertFalse([v for k,v in f.events if k=='career_image_lifecycle_committed'and v['operation'].startswith('follow')])
  after=copy.deepcopy(e.state[NS]['entities']['dayin']);before['subject_identity']=after['subject_identity']
  self.assertEqual(after,before);self.assertFalse(b._jobs)


if __name__=='__main__':unittest.main(verbosity=2)
