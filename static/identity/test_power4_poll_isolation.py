"""An automatic XP-save error must not abort the owning reply pipeline.

Real Items, XP ticker, temporary PurchaseStore and ReplaySession.poll_replies.
No sockets, process access, native execution or real character saves.
"""
import copy,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import native_gameplay as game
from career_profiles import load_profiles
from native_purchase_store import PurchaseStore
from native_local_server import ReplaySession
from native_items import response

class Power4PollIsolation(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.profile=load_profiles(130)[5]
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
  self.now=100.;self.clock=lambda:self.now;self.actor=281475032260659;self.events=[]
  self.store=PurchaseStore(self.root/'role.mall.json',self.actor,{},
   initial_powers={0:(123,1000),1:(17,100)},wall_clock=lambda:10000.,mono_clock=self.clock)
  with patch.object(game,'HERE',self.root):
   self.items=game.Items(self.actor,lambda *a,**k:self.events.append((a,k)),profile=self.profile)
  self.items.bag.effect_handler.clock=self.clock
  self.scope=dict(actor=self.actor,scene='a'*32,map_id=10011,instance=0)
  self.items.bind_power4(self.store,lambda:self.scope,profile_provider=lambda:self.profile)
  self.marker=response(99,bytes(4));self.later_calls=0
  def later():self.later_calls+=1;return [self.marker]
  self.session=ReplaySession.__new__(ReplaySession)
  self.session.handlers=[self.items,SimpleNamespace(poll_replies=later)]
 def check_failure(self,error):
  self.assertEqual(self.session.poll_replies(),[self.marker]);self.now+=1
  before=copy.deepcopy(self.store.state);disk=self.store.path.read_bytes()
  effect=copy.deepcopy(self.items.bag.effect_handler.powers);calls=self.later_calls
  with patch.object(self.store,'_commit',side_effect=error):
   self.assertEqual(self.session.poll_replies(),[self.marker])
  self.assertEqual(self.later_calls,calls+1)
  self.assertEqual(self.store.state,before);self.assertEqual(self.store.path.read_bytes(),disk)
  self.assertEqual(self.items.bag.effect_handler.powers,effect)
  # Permit a bounded adapter backoff. The first successful resource message
  # adds one active second, never backfills the failed/backoff interval.
  for _ in range(48):
   self.now+=.25;packets=self.session.poll_replies()
   resource=[p for p in packets if int.from_bytes(p[4:8],'big')==0xda3]
   self.assertIn(self.marker,packets)
   if resource:break
  else:self.fail('XP recovery did not resume after the temporary save failure')
  self.assertEqual(len(resource),1);self.assertEqual(self.store.state.powers[4],(1,1000))
  self.assertEqual(self.items.bag.effect_handler.powers[4],(1,1000))
 def test_disk_failure_does_not_disconnect_or_skip_other_handlers(self):
  self.check_failure(OSError('temporary XP-save failure'))
 def test_sharing_permission_failure_does_not_disconnect_or_backfill(self):
  self.check_failure(PermissionError('temporary XP-save sharing failure'))

if __name__=='__main__':unittest.main()
