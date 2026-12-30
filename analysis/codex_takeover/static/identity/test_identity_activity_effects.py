"""Original reachable paid C4F talents, strict SkillData and temp Store only."""
import copy,hashlib,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.identity import test_native_identity_hunting_adapter as fixtures
from static.identity.test_native_identity_contracts import request
import identity_activity_effects as activity
from identity_catalog import IdentityCatalog
from identity_effects import compose_sources
import identity_core,identity_hunting_capture as capture,identity_merchant as merchant
from native_purchase_store import PurchaseStore
from identity_protocol import decode_snapshot

class ActivityEffects(unittest.TestCase):
    def setUp(self):
        fixtures.HuntingAdapter.setUpClass();self.f=fixtures.HuntingAdapter();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.c=IdentityCatalog();self.strict=[];self.flow=1500
        def prepare(proposed):
            result=compose_sources(proposed.identity['core'],strict=True);self.strict.append(result)
            return result,copy.deepcopy(proposed.powers)
        self.f.c.prepare_identity_profile=prepare;self.f.c.sync_shenbing_profile=lambda prepared:[]
        p=copy.deepcopy(self.f.store.state);p.identity['core']['talent_exp']['exp']=min(1000000,p.identity['core']['talent_exp']['max_exp'])
        p.wallets.update(silver=10000000,bound_silver=10000000);self.f.store._commit(p)
    def learn(self,iid,tid,lv=1):
        q=identity_core.quote(dict(level=self.f.c.role['level'],gender='SEX_MALE'),self.f.host.state['core'],dict(action='learn',identity_id=iid,talent_id=tid,talent_level=lv),int(self.f.clock()))
        for effect in q['effects']:
            if effect['type']in activity.SUPPORTED_ACTIVITY_ATTRS:activity.require_supported(effect,catalog=self.c)
        before=self.f.host.state['core']['talent_exp']['exp'];self.flow+=1
        raw=request(0xc4f,bytes((iid,tid,lv)),self.flow);out=self.f.host.handle_request(0xc4f,raw)
        ack=next(p for p in out if int.from_bytes(p[4:8],'big')==0xc50)
        self.assertEqual(ack[-4:],bytes(4));self.assertEqual(self.f.host.state['core']['talent_exp']['exp'],before-q['costs']['talent_exp'])
        attrs=next(p for p in out if int.from_bytes(p[4:8],'big')==0xc63)
        self.assertEqual(decode_snapshot(attrs)['attributes'],self.c.attributes(self.f.host.state['core']['identities']))
        return raw,out
    def context(self):return dict(actor=self.f.host.mall.actor,scene='fixture-owned',map_id=10011,dead=False,instance_id=0,native_sample_verified=True,level=130,
        core=copy.deepcopy(self.f.host.state['core']),position=[100,200,500,0],physical_position=[100,200,1000,0])
    def place(self,ctx,token):
        definition=capture.catalog.current_trap_definitions()['definitions'][30102001]
        item=dict(container=2,slot=0,uid=4444,template_id=30102001,amount=1,flags=1)
        return capture.place(capture.initial_state(),ctx,item,definition,1000,token=token,policy=capture.POLICY)
    def test_real_reachable_range_duration_and_beast_rate_paid_ui_requests(self):
        baseline=self.place(self.context(),'before')['after']['traps']['before']
        raw,_=self.learn(7,10);after=self.place(self.context(),'after')['after']['traps']['after']
        self.assertEqual(after['radius'],baseline['radius']+10)
        self.learn(7,12);after=self.place(self.context(),'after2')['after']['traps']['after2']
        self.assertEqual(after['expires']-after['placed'],baseline['expires']-baseline['placed']+180)
        before_rate=self.context();self.learn(7,14);after_rate=self.context()
        d=capture.catalog.capture_animal(30101001);target=dict(resource_verified=True,owner=self.f.host.mall.actor,scene='fixture-owned',map_id=10011,alive=True,
            animal_id=30101001,template_id=30101001,original_definition=d['original_definition'],rare=False,rid=987654321,generation=1,position=[100,200,1000,0])
        # Deterministic ticket located at the REAL original70% vs75% boundary.
        for i in range(10000):
            token='talent-rate-'+str(i);key='987654321:1'
            roll=lambda label:int.from_bytes(hashlib.sha256((token+':'+key+':'+label).encode()).digest(),'big')%100
            if 70<=roll('capture')<75 and roll('evade')>=2:break
        else:self.fail('boundary ticket unavailable')
        b=self.place(before_rate,token)['after'];a=self.place(after_rate,token)['after']
        self.assertFalse(capture.poll(b,before_rate,[target],1001,policy=capture.POLICY)['grants'])
        self.assertTrue(capture.poll(a,after_rate,[target],1001,policy=capture.POLICY)['grants'])
        saved=self.f.path.read_bytes();self.f.host.handle_request(0xc4f,raw);self.assertEqual(saved,self.f.path.read_bytes())
        self.assertTrue(self.strict);self.assertTrue(all(not r['unresolved']for r in self.strict))
        self.assertEqual(PurchaseStore(self.f.path,self.f.host.mall.actor,self.f.policies,wall_clock=self.f.clock).state,self.f.store.state)
    def test_merchant_real_no_prerequisite_paid_node_changes_existing_budget(self):
        self.f.c.role['level']=155;p=copy.deepcopy(self.f.store.state)
        p.identity['core']=identity_core.initial_core(155,'SEX_MALE',1000,self.c)
        p.identity['core']=identity_core.quote(dict(level=155,gender='SEX_MALE'),p.identity['core'],dict(action='change',identity_id=6,identity_index=1),1000,self.c)['progress']
        p.identity['core']['talent_exp']['exp']=1000000;self.f.store._commit(p)
        before=merchant.budget(merchant.bonus(self.f.host.state['core']));self.learn(6,91)
        after=merchant.budget(merchant.bonus(self.f.host.state['core']))
        self.assertEqual(after,before*110//100);self.assertTrue(self.strict)
    def test_exact_original_guards_and_unconsumed_effects_still_rejected(self):
        seen=set()
        for row in self.c.talents.values():
            if row.get('m_bIsValid')not in('1','TRUE'):continue
            for effect in self.c.effects(row):
                if effect['type']in activity.SUPPORTED_ACTIVITY_ATTRS:
                    info=activity.require_supported(effect,catalog=self.c);self.assertEqual(info['index'],self.c.attribute_indices[effect['type']]);seen.add(effect['type'])
        self.assertEqual(seen,activity.SUPPORTED_ACTIVITY_ATTRS)
        effect=self.c.effects(self.c.talent(7,10,1))[0];effect['original']=dict(effect['original'],iAttrEffect1Param1='999')
        with self.assertRaises(ValueError):activity.require_supported(effect,catalog=self.c)
        for kind in('ITAE_ARCHER_RANGE','ITAE_SELF_PROPATATION','ITAE_FOLLOW_COST_RATE','ITAE_TRAP_RATE_SPECIAL','ITAE_DOUBLE_AFFIX_PRODUCE','ITDE_BUFF'):
            with self.assertRaises(ValueError):activity.require_supported(dict(type=kind),catalog=self.c)
        # Unknown upper-stage range remains locked/unimplemented; no blanket gate.
        self.learn(7,10);saved=self.f.path.read_bytes()
        out=self.f.host.handle_request(0xc4f,request(0xc4f,bytes((7,28,1)),1600))
        self.assertNotEqual(next(p for p in out if int.from_bytes(p[4:8],'big')==0xc50)[-4:],bytes(4))
        self.assertEqual(saved,self.f.path.read_bytes())

if __name__=='__main__':unittest.main()
