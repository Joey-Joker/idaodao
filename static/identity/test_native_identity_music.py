"""Actual temp-store normal-score sessions; no real role/process writes."""
import copy,struct,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from native_identity import Identity
from native_identity_music import Music
from native_purchase_store import PurchaseStore
from native_mall_catalog import MallCatalog
from native_items import EquipmentItem,response,build_update
from static.identity.test_native_identity_contracts import ACTOR,Clock
from static.identity import test_identity_performance_adapter as old
import identity_music as rules
import identity_performance as performance
import identity_performance_protocol as wire
def request(mid,body,flow=1):return struct.pack('>IIQQI',28+len(body),mid,flow,ACTOR,mid)+body
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.policies=MallCatalog().policies
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'role.json';self.clock=Clock()
  self.store=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock)
  self.mall=NS(actor=ACTOR,store=self.store,_restore=lambda:None,money=lambda:response(99,bytes(4)))
  self.mall.snapshot_packets=lambda:[build_update(self.store.state.items)]
  self.c=NS(active=[NS(),NS(),self.mall],role=dict(career=5,level=130,model='00000000'),session_nonce='music-tests',scene_ready=True,npcs=NS(scene='owned-scene'))
  self.events=[];self.h=Identity(self.c,lambda e,**k:self.events.append((e,k)),clock=self.clock)
  ctx,_=old.FreePerformanceAdapterTests().context();p=copy.deepcopy(self.store.state)
  p.identity['core']=ctx['core'];p.identity['activities']['music']=performance.owned_music(ctx['core'],[])['rows']
  p.equipped.append(EquipmentItem(4023001,1234,3,self.policies[4023001].durability,container=7));self.store._commit(p)
  self.music=Music(self.h,monotonic=self.clock)
  self.music.handle_request(0x4fa7,request(0x4fa7,b'\1'))
 def play(self,flow=2):
  masks=rules.prelude_masks(performance.original_song(6));return request(0x4fa9,b'\0'+bytes((len(masks),))+masks+bytes(16-len(masks)),flow)
 def prof(self):return self.h.state['activities']['music'][0]['proficiency']
 def test_original_prelude_group_play_duration_and_real_saved_prof_once(self):
  raw=self.play();out=self.music.handle_request(0x4fa9,raw)
  self.assertEqual([int.from_bytes(v[4:8],'big')for v in out[:3]],[0x4fb3,0x4faa,0x4fac]);self.assertIsNotNone(self.music.active)
  old=self.path.read_bytes();self.music.handle_request(0x4fa9,raw);self.assertEqual(old,self.path.read_bytes())
  self.clock.now+=9.99;self.assertEqual(self.music.poll_replies(),[]);self.assertEqual(self.prof(),0)
  self.clock.now+=.01;out=self.music.poll_replies();self.assertEqual(self.prof(),100);self.assertIsNone(self.music.active)
  self.assertNotIn(0x161,[int.from_bytes(v[4:8],'big')for v in out])
  saved=self.path.read_bytes();self.music.poll_replies();self.music.handle_request(0x4fa9,raw);self.assertEqual(self.path.read_bytes(),saved)
  self.assertEqual(PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock).state,self.store.state)
 def test_stop_switch_death_scene_and_unworn_cancel_no_award(self):
  for action in('stop','free','dead','scene','unworn'):
   self.setUp()if action!='stop'else None
   self.music.handle_request(0x4fa9,self.play());self.clock.now+=5
   if action=='stop':self.music.handle_request(0x4faf,request(0x4faf,b'\0',3))
   elif action=='free':self.music.handle_request(0x4fa7,request(0x4fa7,b'\2',3))
   elif action=='dead':self.store.state.powers[0]=(0,self.store.state.powers[0][1])
   elif action=='scene':self.c.npcs.scene='new-scene'
   else:self.store.state.equipped=[]
   self.clock.now+=20;self.music.poll_replies();self.assertEqual(self.prof(),0);self.assertIsNone(self.music.active)
 def test_repeat_normal_mode_does_not_cancel_or_restart_session(self):
  self.music.handle_request(0x4fa9,self.play());self.clock.now+=5;old=self.music.active
  self.music.handle_request(0x4fa7,request(0x4fa7,b'\1',3));self.assertIs(self.music.active,old)
  self.clock.now+=5;self.music.poll_replies();self.assertEqual(self.prof(),100)
 def test_failed_start_write_no_play_no_cooldown_and_retry_same_packet(self):
  raw=self.play();saved=self.path.read_bytes()
  with patch.object(self.store,'_commit',side_effect=OSError('temp disk failure')):out=self.music.handle_request(0x4fa9,raw)
  self.assertIsNone(self.music.active);self.assertEqual(saved,self.path.read_bytes());self.assertEqual(self.prof(),0)
  self.assertFalse(any(int.from_bytes(v[4:8],'big')==0x4fb3 for v in out))
  self.music.handle_request(0x4fa9,raw);self.assertIsNotNone(self.music.active)
 def test_failed_completion_write_retries_same_session_exactly_once(self):
  self.music.handle_request(0x4fa9,self.play());self.clock.now+=10;before=self.path.read_bytes()
  with patch.object(self.store,'_commit',side_effect=OSError('temp disk failure')):self.assertEqual(self.music.poll_replies(),[])
  self.assertEqual(before,self.path.read_bytes());self.assertIsNotNone(self.music.active);self.assertEqual(self.prof(),0)
  self.music.poll_replies();self.assertEqual(self.prof(),100);self.music.poll_replies();self.assertEqual(self.prof(),100)
 def test_no_autoplay_no_other_score_or_group_or_reconnect_award(self):
  for body in(b'\1'+struct.pack('>i',6),b'\1'+struct.pack('>i',1)):
   out=self.music.handle_request(0x4fa9,request(0x4fa9,body,3));self.assertNotEqual(wire.decode_snapshot(out[-1])['error'],0)
  self.music.handle_request(0x4fa9,self.play());self.music.close();self.clock.now+=10;self.music.poll_replies();self.assertEqual(self.prof(),0)
  self.assertNotEqual(wire.decode_snapshot(self.music.handle_request(0x4fb1,request(0x4fb1,struct.pack('>Q',999)))[0])['error'],0)
 def test_old_start_replay_cannot_stop_new_session_or_award_twice(self):
  first=self.play();self.music.handle_request(0x4fa9,first);self.clock.now+=10;self.music.poll_replies();self.assertEqual(self.prof(),100)
  self.music.handle_request(0x4fa9,self.play(flow=3));active=self.music.active;self.clock.now+=5
  out=self.music.handle_request(0x4fa9,first);self.assertIs(self.music.active,active)
  self.assertFalse(any(int.from_bytes(p[4:8],'big')in(0x4fb0,0x4fb4,0x4faa)for p in out))
  self.clock.now+=5;self.music.poll_replies();self.assertEqual(self.prof(),200)
 def test_failure_response_stops_server_timer_and_source_revocation(self):
  self.music.handle_request(0x4fa9,self.play());self.clock.now+=5
  self.music.handle_request(0x4fa9,self.play(flow=3));self.assertIsNone(self.music.active)
  self.clock.now+=5;self.music.poll_replies();self.assertEqual(self.prof(),0)
  self.music.handle_request(0x4fa9,self.play(flow=4));self.clock.now+=10
  with patch.object(rules,'source_sha',return_value='changed'):
   out=self.music.poll_replies()
  self.assertIsNone(self.music.active);self.assertEqual(self.prof(),0)
  self.assertEqual([int.from_bytes(p[4:8],'big')for p in out],[0x4fb0,0x4fb4])
 def test_real_host_request_dispatch_preserves_free_then_score(self):
  # Use production Identity.handle_request, not a parallel mock dispatcher.
  self.h.music=self.music
  opened=self.h.handle_request(0x4fa7,request(0x4fa7,b'\2',3))
  modes=[wire.decode_snapshot(p)['pattern']for p in opened if int.from_bytes(p[4:8],'big')==0x4fa8]
  self.assertEqual(modes[-1],2)
  frame=dict(actor=ACTOR,down=[(1,10)],up=[])
  raw=wire.free_sync(frame)[12:]+b'\0'+bytes(64)
  out=self.h.handle_request(0x4fad,request(0x4fad,raw,4))
  self.assertEqual(wire.decode_snapshot(out[0])['down'],[(1,10)])
  self.assertEqual(self.prof(),0);self.assertIsNone(self.music.active)
  self.h.handle_request(0x4fa7,request(0x4fa7,b'\1',5))
  out=self.h.handle_request(0x4fa9,self.play(flow=6))
  self.assertEqual(int.from_bytes(out[0][4:8],'big'),0x4fb3)
  self.clock.now+=10;self.h.music.poll_replies();self.assertEqual(self.prof(),100)
 def test_actual_capture_source_revocation_cancels_without_award(self):
  self.music.handle_request(0x4fa9,self.play());self.clock.now+=10
  with patch.object(rules.native_resources,'source_sha',side_effect=OSError('capture temporarily unavailable')):
   out=self.music.poll_replies()
  self.assertIsNone(self.music.active);self.assertEqual(self.prof(),0)
  self.assertEqual([int.from_bytes(p[4:8],'big')for p in out],[0x4fb0,0x4fb4])
if __name__=='__main__':unittest.main()
