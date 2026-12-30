"""Actual paid C4F/172/temp PurchaseStore; no live game or real save."""
from pathlib import Path
import copy,struct,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.identity import test_native_identity_hunting_adapter as fixture
from static.identity.test_native_identity_contracts import request,ACTOR
from identity_effects import compose_sources
from identity_protocol import decode_snapshot
from native_purchase_store import PurchaseStore
from native_identity_hunting_detection import HuntingDetection,KEY,SKILL,BUFF,validate_state,initial_state
from cooldown_protocol import decode_cooldown

def mids(packets):return [int.from_bytes(p[4:8],'big')for p in packets]
def adds(packets):return [p for p in packets if int.from_bytes(p[4:8],'big')==0x161]
def duration(packet):return int.from_bytes(packet[41:45],'big')

class Detection(unittest.TestCase):
    def setUp(self):
        fixture.HuntingAdapter.setUpClass();self.f=fixture.HuntingAdapter();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.prepared=[];self.flow=3000
        def prepare(state):
            q=compose_sources(state.identity['core'],strict=True);self.prepared.append(q);return q,copy.deepcopy(state.powers)
        self.f.c.prepare_identity_profile=prepare;self.f.c.sync_shenbing_profile=lambda state:[]
        state=copy.deepcopy(self.f.store.state);state.identity['core']['talent_exp']['exp']=1000000
        state.identity['core']['identities'][0]['talents']=[];state.equipped=[];self.f.store._commit(state)
        for tid in(120,10,12,14,15,16,17):self.learn(tid)
        self.rt=self.f.rt;self.d=self.rt.detection
    def learn(self,tid):
        self.flow+=1;before=self.f.host.state['core']['talent_exp']['exp']
        row=self.f.host.catalog.talent(7,tid,1);cost=self.f.host.catalog.talent_cost(row,1)['talent_exp']
        out=self.f.host.handle_request(0xc4f,request(0xc4f,bytes((7,tid,1)),self.flow))
        self.assertEqual(next(p for p in out if int.from_bytes(p[4:8],'big')==0xc50)[-4:],bytes(4))
        self.assertEqual(self.f.host.state['core']['talent_exp']['exp'],before-cost)
        self.c63=decode_snapshot(next(p for p in out if int.from_bytes(p[4:8],'big')==0xc63))['attributes']
    def cast(self,flow=4000,target=ACTOR,owner=ACTOR,typ=1,spell=SKILL,selected=0):
        raw_target=struct.pack('>Q',target)if typ in(1,5)else bytes(1)if typ==0 else b''
        raw=request(0x172,struct.pack('>IIHB',spell,spell,flow,typ)+raw_target+struct.pack('>ffQB',0.,0.,selected,0),flow)
        raw=raw[:16]+owner.to_bytes(8,'big')+raw[24:]
        return raw,self.rt.handle_request(0x172,raw)
    def test_real_paid_chain_strict_compose_and_original_self172_no_tools_or_cost(self):
        self.assertTrue(self.prepared);self.assertTrue(all(not p['unresolved']for p in self.prepared));self.assertEqual(self.c63[42],0)
        before=copy.deepcopy(self.f.store.state);raw,out=self.cast()
        self.assertEqual(int.from_bytes(adds(out)[0][24:28],'big'),BUFF)
        self.assertEqual(duration(adds(out)[0]),600000)
        a=self.d.state['active'];self.assertEqual((a['expires_ms'],self.d.state['ready_at_ms']),(1600000,4600000))
        self.assertEqual(self.f.store.state.equipped,[]);self.assertEqual(self.f.store.state.items,before.items)
        self.assertEqual(self.f.store.state.wallets,before.wallets);self.assertEqual(self.f.host.state['vitality'],before.identity['vitality'])
        self.assertEqual(self.f.host.state['core'],before.identity['core']);self.assertEqual(self.f.host.state['activities']['practice'],before.identity['activities']['practice'])
        self.assertIn(0x15f,mids(out));self.assertNotIn(0x17d,mids(out))
    def test_replay_remaining_not_extend_expiry_then_expired_receipt_never_resurrects(self):
        raw,_=self.cast();state=self.d.state;disk=self.f.path.read_bytes();self.f.clock.now+=11
        out=self.rt.handle_request(0x172,raw)
        self.assertEqual(duration(adds(out)[0]),589000);self.assertEqual(state,self.d.state);self.assertEqual(disk,self.f.path.read_bytes())
        _,out=self.cast(flow=4001);self.assertIn(0x17d,mids(out));self.assertFalse(adds(out))
        self.f.clock.now=1601.;out=self.d.poll_replies();self.assertIn(0x162,mids(out));self.assertFalse(self.d.state['active']);self.assertEqual(self.d.state['ready_at_ms'],4600000)
        self.assertFalse(adds(self.rt.handle_request(0x172,raw)))
        self.f.clock.now=4601.;self.assertFalse(adds(self.rt.handle_request(0x172,raw)))
        _,out=self.cast(flow=4002);self.assertTrue(adds(out));self.assertEqual(self.d.state['ready_at_ms'],8201000)
    def test_io_rolls_back_buff_cd_receipt_then_same_packet_can_retry(self):
        before=copy.deepcopy(self.f.store.state);disk=self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('temp radar disk')):
            with self.assertRaises(OSError):self.cast()
        self.assertEqual(self.f.store.state,before);self.assertEqual(disk,self.f.path.read_bytes());self.assertFalse(self.d.state['active'])
        raw,out=self.cast();self.assertEqual(len(adds(out)),1);self.assertEqual(len(self.d.state['receipts']),1)
        self.assertEqual(len(adds(self.rt.handle_request(0x172,raw))),1)
    def test_missing_sample_preserves_active_while_real_scene_death_and_close_revoke(self):
        self.f.spawn() # Exercise the actual visible-animals close path too.
        raw,_=self.cast();before=self.d.state
        self.f.terrain.player_sample=lambda *a:None;self.f.clock.now+=.3;self.rt.poll_replies()
        self.assertEqual(self.d.state,before)
        self.assertFalse(self.rt.visible)
        self.f.c.npcs.scene='different';self.f.clock.now+=.3;out=self.rt.poll_replies()
        self.assertIn(0x162,mids(out));self.assertFalse(self.d.state['active']);self.assertEqual(self.d.state['ready_at_ms'],before['ready_at_ms'])
        self.assertFalse(adds(self.rt.handle_request(0x172,raw)))
        # Real death has durable authoritative evidence, independent of samples.
        self.f.clock.now=4601.;self.d.sample_provider=lambda:dict(physical_position=[1,2,3],position=[1,2,3,0])
        self.cast(flow=4003);p=copy.deepcopy(self.f.store.state);p.powers[0]=(0,p.powers[0][1]);self.f.store._commit(p)
        out=self.d.poll_replies();self.assertIn(0x162,mids(out));self.assertFalse(self.d.state['active'])
    def test_reload_initial_revoke_keeps_cooldown_and_old_success_cannot_revive(self):
        raw,_=self.cast();ready=self.d.state['ready_at_ms']
        loaded=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock);self.assertEqual(loaded.state,self.f.store.state)
        other=HuntingDetection(self.f.host,sample_provider=self.f.rt._sample,connection='new-owned-connection')
        out=other.initial();self.assertIn(0x162,mids(out));self.assertFalse(other.state['active']);self.assertEqual(other.state['ready_at_ms'],ready)
        self.assertFalse(adds(other.handle_request(0x172,raw)));self.assertFalse(other.initial())
        self.f.clock.now=4601.;raw,out=self.cast(flow=4010);self.assertTrue(adds(out));out=self.rt.close();self.assertIn(0x162,mids(out));self.assertFalse(self.d.state['active'])

    def test_stale_owner_close_still_clears_local_hunting_scene_state(self):
        self.f.spawn()
        self.cast()
        external=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock)
        proposed=copy.deepcopy(external.state)
        proposed.wallets['silver']=proposed.wallets.get('silver',0)+1
        external._commit(proposed)
        out=self.rt.close()
        self.assertNotIn(0x162,mids(out))
        self.assertFalse(self.rt.visible)
        self.assertFalse(self.rt.points)
        self.assertFalse(self.rt.heights)
        self.assertIsNone(self.rt.pending)
        self.assertIsNone(self.rt.scene)
        self.assertIsNone(self.rt.map_id)
        self.assertIsNone(self.rt.mode)
        persisted=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock)
        self.assertTrue(persisted.state.identity['activities'][KEY]['active'])
    def test_owned_self_alive_public_native_sample_and_exact_skill_authority(self):
        disk=self.f.path.read_bytes();_,out=self.cast(owner=ACTOR+1);self.assertEqual(out,[])
        for kw in(dict(target=ACTOR+1),dict(typ=0)):
            _,out=self.cast(**kw);self.assertIn(0x17d,mids(out));self.assertFalse(adds(out))
        self.assertEqual(self.f.path.read_bytes(),disk)
        self.f.c.instance_id=887;_,out=self.cast();self.assertFalse(adds(out));self.f.c.instance_id=0
        self.f.terrain.player_sample=lambda *a:None;_,out=self.cast();self.assertFalse(adds(out))
        self.d.sample_provider=lambda:dict(physical_position=[1,2,3],position=[1,2,3,0])
        # A separate legacy fixture without the learned capability. Its old
        # per-node credit ledger cannot accompany an intentionally changed core.
        p=copy.deepcopy(self.f.store.state);p.identity['activities'].pop('identity_credits',None)
        p.identity['core']['identities'][0]['talents']=[t for t in p.identity['core']['identities'][0]['talents']if t['talent_id']!=17];self.f.store._commit(p)
        _,out=self.cast();self.assertFalse(adds(out));self.assertIn(0x17d,mids(out))
        self.assertEqual(self.rt.handle_request(0x172,b'bad'),[])
    def test_exact_captured_cd_ui_binding_only_and_typed_state_rejects_corruption(self):
        # Explicit codec fixture is not a claim that this derived ID was read.
        self.d.binding=dict(id=SKILL,cd_id=1234,native_cd_ms=3600000);self.d._binding_checked=True
        _,out=self.cast();rows=decode_cooldown(next(p for p in out if int.from_bytes(p[4:8],'big')==0x4269))[1]
        self.assertEqual((rows[0].left,rows[0].total),(3600000,3600000))
        self.f.clock.now+=5;rows=decode_cooldown(self.d.initial()[-1])[1];self.assertEqual(rows[0].left,3595000)
        for key,value in(('ready_at_ms',True),('active',[]),('receipts',[])):
            state=initial_state();state[key]=value
            with self.assertRaises(ValueError):validate_state(state)
        state=self.d.state;state['active']['expires_ms']+=1
        with self.assertRaises(ValueError):validate_state(state)
    def test_c4f_learning_receipt_replay_never_charges_twice_or_changes_capability(self):
        # The last actual C4F used3007 for the paid17 node.
        packet=request(0xc4f,bytes((7,17,1)),3007);before=self.f.path.read_bytes()
        out=self.f.host.handle_request(0xc4f,packet)
        self.assertEqual(self.f.path.read_bytes(),before)
        self.assertEqual(decode_snapshot(next(p for p in out if int.from_bytes(p[4:8],'big')==0xc63))['attributes'][42],0)
        self.assertEqual(len([t for t in self.f.host.state['core']['identities'][0]['talents']if t['talent_id']==17]),1)
        self.cast();now=self.d.state;self.f.host.handle_request(0xc4f,packet);self.assertEqual(self.d.state,now)
    def test_original_self_selector5_and_loaded_state_revoke_no_old_receipt_revive(self):
        raw,out=self.cast(typ=5);self.assertTrue(adds(out));ready=self.d.state['ready_at_ms']
        self.f.c.scene_ready=False;out=self.d.poll_replies();self.assertIn(0x162,mids(out))
        self.assertEqual(self.d.state['ready_at_ms'],ready);self.f.c.scene_ready=True
        self.assertFalse(adds(self.rt.handle_request(0x172,raw)))
        # Foreign positions and malformed request variants cannot reach a cast.
        for raw in(b'',b'\0'*28,raw[:-1],raw+b'\0'):
            self.assertEqual(self.rt.handle_request(0x172,raw),[])
    def test_explicit_self_with_independent_selected_enemy_only_buffs_owner(self):
        enemy=self.f.spawn();before=copy.deepcopy(self.f.store.state)
        for typ in(3,6):
            _,out=self.cast(typ=typ,selected=enemy);self.assertIn(0x17d,mids(out));self.assertFalse(adds(out))
        self.assertEqual(self.f.store.state,before)
        raw,out=self.cast(typ=1,selected=enemy)
        self.assertEqual(len(adds(out)),1)
        self.assertEqual(int.from_bytes(adds(out)[0][12:20],'big'),ACTOR)
        self.assertEqual(int.from_bytes(adds(out)[0][28:36],'big'),ACTOR)
        self.assertEqual(self.f.store.state.powers,before.powers)
        self.assertEqual(self.rt.state['animals'],before.identity.get('activities',{}).get('hunting',{}).get('animals',{}))
        self.assertEqual(self.d.state['active']['scope']['actor'],ACTOR)
        self.assertEqual(self.rt.visible[enemy]['dead_at'],None)

if __name__=='__main__':unittest.main()
