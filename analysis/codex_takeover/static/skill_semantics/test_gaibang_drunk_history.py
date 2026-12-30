"""真实喷酒提交后的职业历史窗口按事件时间读取敌方醉酒。"""
import copy,math,unittest
from types import SimpleNamespace
from static.skill_semantics import test_gaibang_drunk_source_boundary as source
from native_career_event_read import EventReadWindow,KEY
from native_entry_runtime import _snapshot
from npc_terrain import TerrainBridge
import native_gaibang_jianghu as spray


class DrunkHistoryTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):source.DrunkSourceBoundaryTests.setUpClass()

 def test_committed_spray_uses_sealed_event_time_after_present_lease_expiry(self):
  helper=source.DrunkSourceBoundaryTests();self.addCleanup(helper.doCleanups)
  f,r,e=helper.sprayed();lease=helper.lease(r,e)
  context=_snapshot(r,dict(spell=13108001,flow=990,target=r.boss['actor']))
  context['root']=13108001;scope=context['scope'];point=context['position']
  bridge=TerrainBridge(clock=f.clock);bridge.activate(scope[2],e.actor,scope[1])
  history=bridge.enable_player_history(scope[2],e.actor,scope[1]);r.terrain=bridge
  r.c.team=None
  r.c.shared_npc=None
  r.c.shenbing_combat=SimpleNamespace(qls=SimpleNamespace(clock=f.clock))
  def receive(sequence):
   self.assertTrue(bridge.receive(dict(kind='npc_player_sample',scene=scope[2],actor=str(e.actor),map_id=scope[1],
    history_nonce=bridge.history_nonce,source_sequence=sequence,z_factor=2,
    position=[math.trunc(point[0]),math.trunc(point[1]),math.trunc(point[2]/2),point[3]],physical_position=list(point[:3]))))
  receive(1);history.commit(history.prepare_anchor(),lambda:None)
  window=EventReadWindow(r,e,context)
  sequence=1
  while f.clock()<lease['until']+.2:
   f.clock.advance(.2);sequence+=1;receive(sequence)
  window.bind_history(history.prepare())
  self.assertGreater(f.clock(),lease['until'])
  before=(copy.deepcopy(e.state),copy.deepcopy(f.effect.powers),r.rng.getstate(),r.store.state,e.serial)
  disk=r.store.path.read_bytes()
  self.assertFalse(spray.facts(r,e,context)['target_drunk'])
  past=window.frame(lease['until']-.001)
  self.assertIs(past[KEY].window,window)
  self.assertTrue(spray.facts(r,e,past)['target_drunk'])
  self.assertFalse(spray.facts(r,e,window.frame(lease['until']))['target_drunk'])
  self.assertEqual((e.state,f.effect.powers,r.rng.getstate(),r.store.state,e.serial),before)
  self.assertIs(r.store.state,before[3]);self.assertEqual(r.store.path.read_bytes(),disk)
  self.assertIs(history.pending,window.batch)


if __name__=='__main__':unittest.main(verbosity=2)
