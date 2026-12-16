"""Candidate-only atomic proficiency/lease replay on actual temporary stores.

This independent pure-hook harness writes exclusively TemporaryDirectory.
The approved production adapter is covered in test_native_identity_music_gain.
"""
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
from static.identity.test_native_identity_contracts import Clock
from static.identity.test_identity_music_local_gain import ACTOR,learned_core
import identity_music as music
import identity_music_local_gain as gain
import identity_performance as performance
import identity_performance_protocol as wire

KEY='music_local_gain_candidate'
def request(mid,body,flow=1):return struct.pack('>IIQQI',28+len(body),mid,flow,ACTOR,mid)+body

class StoreTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.policies=MallCatalog().policies
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.path=Path(tmp.name)/'role.json';self.clock=Clock()
  self.store=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock)
  mall=NS(actor=ACTOR,store=self.store,_restore=lambda:None,money=lambda:response(99,bytes(4)))
  mall.snapshot_packets=lambda:[build_update(self.store.state.items)]
  self.c=NS(active=[NS(),NS(),mall],role=dict(career=5,level=130,model='00000000'),session_nonce='gain-candidate-test',scene_ready=True,npcs=NS(scene='owned-scene'))
  self.host=Identity(self.c,lambda *a,**k:None,clock=self.clock)
  proposed=copy.deepcopy(self.store.state);proposed.identity['core']=copy.deepcopy(learned_core(7,0))
  proposed.identity['activities']['music']=performance.owned_music(proposed.identity['core'],[])['rows']
  proposed.equipped.append(EquipmentItem(4024001,1234,3,self.policies[4024001].durability,container=7));self.store._commit(proposed)
  self.adapter=Music(self.host,monotonic=self.clock);self.adapter.handle_request(0x4fa7,request(0x4fa7,b'\1'))
  self.producer=gain.CompletionProducer()
 def start(self):
  masks=music.prelude_masks(performance.original_song(7));command=dict(action='music_prelude',count=len(masks),inputs=masks+bytes(16-len(masks)))
  self.inner=request(0x4fa9,b'\0'+bytes((len(masks),))+command['inputs'],2)
  context=self.adapter._context();start=music.quote_start(context,self.host.state['activities']['music'],command,int(self.clock()))
  self.producer.begin(context,start,command,start_receipt=self.host.tx.token('music_start',self.inner),started_monotonic_ms=int(self.clock()*1000))
  self.adapter.handle_request(0x4fa9,self.inner);self.assertEqual(start,self.adapter.active['quote'])
 def complete_plan(self):
  context=self.adapter._context();session=self.adapter.active
  q=music.quote_complete(context,self.host.state['activities']['music'],session['quote'],int(self.clock()),self.clock()-session['started'])
  proof=self.producer.complete(context,self.host.state,q,completion_receipt=self.host.tx.token('music_complete',self.inner),
    now_ms=int(self.clock()*1000),monotonic_ms=int(self.clock()*1000))
  candidate=gain.quote_gain(self.host.state['activities'].get(KEY,{}),proof,duration_ms=600000,now_ms=int(self.clock()*1000),instance_id=22)
  after=copy.deepcopy(self.host.state);after['activities']['music']=q['rows_after'];after['activities'][KEY]=candidate['state_after']
  packets=[*q['packets'],wire.stop_sync(ACTOR,ACTOR),wire.group_remove(ACTOR)]
  return proof,self.host._plan(after,response=packets),candidate
 def persist(self,plan):return self.host._commit('music_complete',dict(session_id=self.adapter.active['id']),self.inner,plan)
 def test_actual_store_same_commit_prof_lease_reload_and_receipt_no_refresh(self):
  self.start();self.clock.now+=10;proof,plan,candidate=self.complete_plan();self.persist(plan);self.producer.acknowledge(proof)
  saved=self.path.read_bytes();state=self.host.state
  self.assertEqual(next(r['proficiency']for r in state['activities']['music']if r['id']==7),100)
  self.assertIn(self.host.tx.token('music_complete',self.inner),state['history'])
  reload=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=self.clock)
  self.assertEqual(reload.state,self.store.state)
  self.clock.now+=300
  resumed=gain.for_scene(reload.state.identity['activities'][KEY],actor=ACTOR,scene='new-login-scene',now_ms=int(self.clock()*1000))
  self.assertEqual(list(resumed['remaining_ms'].values()),[300000]);self.assertEqual(resumed['sources'][0]['primary'],[60]*5+[0])
  replay=gain.quote_gain(state['activities'][KEY],proof,duration_ms=1800000,now_ms=int(self.clock()*1000),instance_id=23)
  self.assertTrue(replay['replayed']);self.assertEqual(replay['added_leases'],[])
  self.persist(plan);self.assertEqual(self.path.read_bytes(),saved)
  self.clock.now+=301
  self.assertEqual(gain.for_scene(state['activities'][KEY],actor=ACTOR,scene='new-login-scene',now_ms=int(self.clock()*1000))['sources'],[])
 def test_actual_write_failure_neither_prof_nor_lease_then_retry_once(self):
  self.start();self.clock.now+=10;proof,plan,candidate=self.complete_plan();before=self.path.read_bytes();state=copy.deepcopy(self.store.state)
  with patch.object(self.store,'_commit',side_effect=OSError('test temporary disk failure')):
   with self.assertRaises(OSError):self.persist(plan)
  self.assertEqual(self.path.read_bytes(),before);self.assertEqual(self.store.state,state);self.assertNotIn(KEY,self.host.state['activities'])
  self.clock.now+=5;again,plan,retry=self.complete_plan();self.assertIs(proof,again)
  self.assertEqual(retry['added_leases'][0]['expires_at_ms'],1010000+600000)
  self.persist(plan);self.producer.acknowledge(again)
  saved=self.path.read_bytes();self.persist(plan);self.assertEqual(self.path.read_bytes(),saved)
  self.assertEqual(next(r['proficiency']for r in self.host.state['activities']['music']if r['id']==7),100)

if __name__=='__main__':unittest.main()
