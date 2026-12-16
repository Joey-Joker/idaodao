"""Actual paid C4F + production shooting + temp Store atomic replay only."""
from pathlib import Path
import copy,sys,struct,unittest,hashlib
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.identity import test_native_identity_hunting_adapter as fixtures
from static.identity.test_native_identity_contracts import request,ACTOR
from identity_effects import compose_sources
from identity_protocol import decode_snapshot
from native_purchase_store import PurchaseStore
import identity_hunting_talent_policy as policy
import identity_hunting_protocol as wire
import native_identity_hunting as hunting

class PaidHunting(unittest.TestCase):
    def setUp(self):
        fixtures.HuntingAdapter.setUpClass();self.f=fixtures.HuntingAdapter();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.prepared=[];self.flow=2000
        def prepare(state):
            result=compose_sources(state.identity['core'],strict=True);self.prepared.append(result)
            return result,copy.deepcopy(state.powers)
        self.f.c.prepare_identity_profile=prepare;self.f.c.sync_shenbing_profile=lambda state:[]
        state=copy.deepcopy(self.f.store.state);state.identity['core']['talent_exp']['exp']=1000000;self.f.store._commit(state)
        for tid in(10,12,14,15,16,101):self.learn(tid)
        self.rid=self.f.spawn()
    def learn(self,tid,level=1):
        before=self.f.host.state['core']['talent_exp']['exp'];self.flow+=1
        row=self.f.host.catalog.talent(7,tid,level);cost=self.f.host.catalog.talent_cost(row,1)['talent_exp']
        out=self.f.host.handle_request(0xc4f,request(0xc4f,bytes((7,tid,level)),self.flow))
        self.assertEqual(next(p for p in out if int.from_bytes(p[4:8],'big')==0xc50)[-4:],bytes(4))
        self.assertEqual(self.f.host.state['core']['talent_exp']['exp'],before-cost)
        self.c63=decode_snapshot(next(p for p in out if int.from_bytes(p[4:8],'big')==0xc63))['attributes']
    def token(self,wanted):
        for i in range(10000):
            t=hashlib.sha256(('actual-owned-shot-'+str(i)).encode()).hexdigest()[:32]
            if policy.frozen_roll(actor=ACTOR,shot_id=t,target=self.rid,generation=1)['value']==wanted:return t
        self.fail('boundary ticket unavailable')
    def draw(self,roll):
        token=self.token(roll)
        with patch('native_identity_hunting.uuid.uuid4',return_value=SimpleNamespace(hex=token)):self.f.send(0)
        self.assertEqual(self.f.rt.state['pending']['id'],token)
        return token
    def release(self,flow=2100):
        fields={k:0 for k in wire.FIELDS[1]};fields.update(angle_x=1.,strength=9999.,target=123)
        raw=request(0x48e6,wire.request_payload(1,fields),flow)
        return raw,self.f.rt.handle_request(0x48e6,raw)
    def test_actual_paid_chain_full_draw_noncrit_and_saved_sources(self):
        self.assertEqual([self.c63[i]for i in(14,25,26)],[50,4,6]);self.assertTrue(self.prepared)
        self.assertTrue(all(not r['unresolved']for r in self.prepared))
        vital=self.f.host.state['vitality']['current'];token=self.draw(99);self.f.clock.now+=2;raw,out=self.release()
        self.assertEqual(self.f.rt.state['animals'][f'{self.rid}:1']['hp'],250)
        r=self.f.rt.state['receipts'][token]['talent_result'];self.assertEqual((r['normal_damage'],r['nominal_damage'],r['crit']),(750,750,False))
        self.assertEqual(next(i.use_count for i in self.f.store.state.equipped if i.position==2),49)
        self.assertEqual(self.f.host.state['vitality']['current'],vital)
        hit=next(p for p in out if int.from_bytes(p[4:8],'big')==0x48e5 and p[12:16]==struct.pack('>i',6));self.assertEqual(hit[-1],0)
        saved=self.f.path.read_bytes();self.f.rt.handle_request(0x48e6,raw);self.assertEqual(saved,self.f.path.read_bytes())
        loaded=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock);self.assertEqual(loaded.state,self.f.store.state)
        self.assertEqual(policy.talent_values(loaded.state.identity['core'])['ITAE_ARCHER_ATK']['value'],50)
    def test_half_draw_freezes_original_talents_before_later_upgrade(self):
        token=self.draw(99);self.learn(101,2)
        self.assertEqual(self.c63[14],100);self.f.clock.now+=1;self.release()
        r=self.f.rt.state['receipts'][token]['talent_result']
        self.assertEqual((r['c63']['14'],r['normal_damage']),(50,375))
        self.assertEqual(self.f.rt.state['animals'][f'{self.rid}:1']['hp'],625)
    def test_precision156_percent_atomic_lethal_io_retry_same_token_and_reload(self):
        self.f.rt.reward_resolver=hunting.local_material_reward
        token=self.draw(0);self.f.clock.now+=2;before=copy.deepcopy(self.f.store.state);disk=self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('only temp disk unavailable')):
            with self.assertRaises(OSError):self.release()
        self.assertEqual(self.f.path.read_bytes(),disk);self.assertEqual(self.f.store.state,before)
        raw,out=self.release(2101);r=self.f.rt.state['receipts'][token]['talent_result']
        self.assertEqual((r['roll'],r['crit'],r['normal_damage'],r['nominal_damage']),(0,True,750,1170))
        self.assertTrue(self.f.rt.state['animals'][f'{self.rid}:1']['dead'])
        self.assertEqual(self.f.host.state['vitality']['current'],before.identity['vitality']['current']-5)
        self.assertEqual(self.f.host.state['activities']['practice']['rows'][5]['practice_value'],5)
        self.assertEqual(self.f.host.state['core']['talent_exp']['exp'],before.identity['core']['talent_exp']['exp']+30)
        self.assertEqual([(i.template_id,i.count)for i in self.f.store.state.items],[(530032,1)])
        self.assertEqual(next(i.use_count for i in self.f.store.state.equipped if i.position==2),49)
        hit=next(p for p in out if int.from_bytes(p[4:8],'big')==0x48e5 and p[12:16]==struct.pack('>i',6));self.assertEqual(hit[-1],1)
        saved=self.f.path.read_bytes();self.f.rt.handle_request(0x48e6,raw);self.assertEqual(saved,self.f.path.read_bytes())
        loaded=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock);self.assertEqual(loaded.state,self.f.store.state)
    def test_legacy_pending_cancels_without_arrow_and_unconsumed_range_remains_blocked(self):
        self.draw(99);state=copy.deepcopy(self.f.store.state);state.identity['activities']['hunting']['pending'].pop('talent_core');self.f.store._commit(state)
        self.f.clock.now+=1;self.release();self.assertFalse(self.f.rt.state['pending'])
        self.assertEqual(next(i.use_count for i in self.f.store.state.equipped if i.position==2),50)
        before=self.f.path.read_bytes();out=self.f.host.handle_request(0xc4f,request(0xc4f,bytes((7,28,1)),2200))
        self.assertNotEqual(next(p for p in out if int.from_bytes(p[4:8],'big')==0xc50)[-4:],bytes(4));self.assertEqual(before,self.f.path.read_bytes())

if __name__=='__main__':unittest.main()
