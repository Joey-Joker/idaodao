"""唐门诀要沿真实请求、范围结算和临时 Store 的专项回归。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_tangmen_current_description_contract as fixture
import native_career_phase_bridge as phase

RUYAN=14119001;EXPLODE=14113001

class TangmenKnackProductionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.TangmenCurrentPublicTests.setUpClass()
 def ready(self,group,*,low_hit=False):
  h=fixture.TangmenCurrentPublicTests();self.addCleanup(h.doCleanups)
  return h.ready(group=group,low_hit=low_hit)
 def test_ruyan_qisha_actual_ordinary_and_enhanced_area_hit_reduce_ready_once(self):
  for enhanced in (False,True):
   with self.subTest(enhanced=enhanced):
    h,f,w,e=self.ready(14119200)
    if enhanced:f.f.clock.now+=7.1;w.accepted(f.skills.poll_replies())
    f.route(RUYAN,981);self.assertTrue(e.last_result['accepted'],e.last_result)
    ready=e.state['career_semantics']['4']['counters']['ruyan_ready_at']
    f.drain(1.5)
    hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==RUYAN]
    self.assertEqual(len(hits),2);self.assertTrue(all(v['damage']>0 for v in hits))
    self.assertAlmostEqual(e.state['career_semantics']['4']['counters']['ruyan_ready_at'],ready-3)
 def test_ruyan_pojun_actual_enhanced_targets_restore6_and_misses_restore_none(self):
  for enhanced,miss,gain in ((False,False,0),(True,False,12),(True,True,0)):
   with self.subTest(enhanced=enhanced,miss=miss):
    h,f,w,e=self.ready(14119300,low_hit=miss)
    if enhanced:f.f.clock.now+=7.1;w.accepted(f.skills.poll_replies())
    before=f.effect.powers[9][0]
    f.route(RUYAN,982);self.assertTrue(e.last_result['accepted'],e.last_result)
    if miss:w.rng.seed(2)
    f.drain(1.5)
    hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==RUYAN]
    self.assertEqual(len(hits),2);self.assertEqual(sum(v['damage']>0 for v in hits),0 if miss else 2)
    self.assertEqual(f.effect.powers[9][0],before+gain)
 def test_ruyan_qisha_actual_misses_leave_ordinary_and_enhanced_ready_time_unchanged(self):
  for enhanced in (False,True):
   with self.subTest(enhanced=enhanced):
    h,f,w,e=self.ready(14119200,low_hit=True)
    if enhanced:f.f.clock.now+=7.1;w.accepted(f.skills.poll_replies())
    f.route(RUYAN,987);self.assertTrue(e.last_result['accepted'],e.last_result)
    ready=e.state['career_semantics']['4']['counters']['ruyan_ready_at'];w.rng.seed(2)
    f.drain(1.5)
    hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==RUYAN]
    self.assertEqual(len(hits),2);self.assertTrue(all(v['damage']==0 for v in hits))
    self.assertEqual(e.state['career_semantics']['4']['counters']['ruyan_ready_at'],ready)
 def test_ruyan_qisha_store_failure_retry_and_replay_reduce_ready_three_seconds_once(self):
  h,f,w,e=self.ready(14119200)
  f.f.clock.now+=7.1;w.accepted(f.skills.poll_replies())
  f.route(RUYAN,988);self.assertTrue(e.last_result['accepted'],e.last_result)
  raw=f.skills.poll_replies();self.assertTrue(raw)
  before=copy.deepcopy((w.state,e.state,f.effect.powers,w.rng.getstate()));disk=w.store.path.read_bytes()
  ready=e.state['career_semantics']['4']['counters']['ruyan_ready_at']
  with patch.object(w.store,'_commit',side_effect=OSError('乳燕七杀存储失败'))as writer:
   self.assertEqual(w.accepted(raw),[]);self.assertTrue(writer.called)
  self.assertEqual((w.state,e.state,f.effect.powers,w.rng.getstate()),before)
  self.assertEqual(w.store.path.read_bytes(),disk)
  f.f.clock.now+=.31;retry=f.skills.poll_replies();self.assertEqual(retry,raw);w.accepted(retry)
  hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==RUYAN]
  self.assertEqual(len(hits),2);self.assertTrue(all(v['damage']>0 for v in hits))
  self.assertEqual(e.state['career_semantics']['4']['counters']['ruyan_ready_at'],ready-3)
  committed=copy.deepcopy((w.state,e.state,f.effect.powers,w.rng.getstate()));disk=w.store.path.read_bytes()
  self.assertEqual(w.accepted(retry),[])
  self.assertEqual((w.state,e.state,f.effect.powers,w.rng.getstate()),committed)
  self.assertEqual(w.store.path.read_bytes(),disk)
 def test_ruyan_pojun_single_actual_target_restores_no_resource(self):
  h,f,w,e=self.ready(14119300)
  other=next(a for a in w.state['mobs']if a!=f.f.target());node=w.state['mobs'][other]
  x,y,z,layer=node['physical_position'];node['physical_position']=(x+5000,y,z,layer)
  f.f.clock.now+=7.1;w.accepted(f.skills.poll_replies());before=f.effect.powers[9]
  f.route(RUYAN,984);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain(1.5)
  hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==RUYAN]
  self.assertEqual(len(hits),1);self.assertGreater(hits[0]['damage'],0)
  self.assertEqual(f.effect.powers[9],before)
 def test_ruyan_pojun_two_candidates_with_only_one_actual_hit_restore_none(self):
  h,f,w,e=self.ready(14119300,low_hit=True)
  target=f.f.target();other=next(a for a in w.state['mobs']if a!=target)
  for actor,y in ((target,1000),(other,1200)):
   w.state['mobs'][actor].update(physical_position=(1300,y,1000,0),wire_position=(1300,y,500,0))
  f.f.clock.now+=7.1;w.accepted(f.skills.poll_replies());before=f.effect.powers[9]
  f.route(RUYAN,985);self.assertTrue(e.last_result['accepted'],e.last_result)
  w.rng.seed(22);f.drain(1.5)
  hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==RUYAN]
  self.assertEqual(len(hits),2);self.assertEqual(sum(v['damage']>0 for v in hits),1)
  self.assertEqual(f.effect.powers[9],before)
 def test_ruyan_pojun_store_failure_retry_and_replay_restore_each_actual_target_once(self):
  h,f,w,e=self.ready(14119300)
  f.f.clock.now+=7.1;w.accepted(f.skills.poll_replies())
  f.route(RUYAN,986);self.assertTrue(e.last_result['accepted'],e.last_result)
  raw=f.skills.poll_replies();self.assertTrue(raw)
  before=copy.deepcopy((w.state,e.state,f.effect.powers,w.rng.getstate()));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('乳燕破军存储失败'))as writer:
   self.assertEqual(w.accepted(raw),[]);self.assertTrue(writer.called)
  self.assertEqual((w.state,e.state,f.effect.powers,w.rng.getstate()),before)
  self.assertEqual(w.store.path.read_bytes(),disk)
  f.f.clock.now+=.31;retry=f.skills.poll_replies();self.assertEqual(retry,raw);w.accepted(retry)
  self.assertEqual(f.effect.powers[9][0],before[2][9][0]+12)
  committed=copy.deepcopy((w.state,e.state,f.effect.powers,w.rng.getstate()));disk=w.store.path.read_bytes()
  self.assertEqual(w.accepted(retry),[])
  self.assertEqual((w.state,e.state,f.effect.powers,w.rng.getstate()),committed)
  self.assertEqual(w.store.path.read_bytes(),disk)
 def test_explosion_qisha_actual_single_target_doubles_both_phases_only(self):
  for count,factor in ((1,2),(2,1)):
   with self.subTest(count=count):
    h,f,w,e=self.ready(14113200)
    if count==1:
     other=next(a for a in w.state['mobs']if a!=f.f.target());node=w.state['mobs'][other]
     x,y,z,layer=node['physical_position'];node['physical_position']=(x+5000,y,z,layer)
    rows=[];original=phase.quote_player
    def capture(p,*args,**kwargs):
     if p.issued['root']==EXPLODE:rows.append((p.facts['target_count'],p.math.damage_factor))
     return original(p,*args,**kwargs)
    with patch.object(phase,'quote_player',side_effect=capture):
     f.route(EXPLODE,983);self.assertTrue(e.last_result['accepted'],e.last_result)
     w.accepted(f.skills.poll_replies());f.f.clock.now+=.30001;w.accepted(f.skills.poll_replies())
    self.assertEqual(rows,[(count,factor)]*(2*count))
    hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==EXPLODE]
    self.assertEqual(len(hits),2*count);self.assertTrue(all(v['damage']>0 for v in hits))

if __name__=='__main__':unittest.main(verbosity=2)
