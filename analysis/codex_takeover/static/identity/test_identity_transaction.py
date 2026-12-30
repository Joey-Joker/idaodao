"""Real original first-discovery quote committed with bag/wallet/vitality once."""
import copy,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from native_items import NormalItem,response
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore,PurchaseError
from identity_state import default_progress
from identity_transaction import IdentityTransaction
from identity_cooking import recommended_materials,quote_cook,offline_award
from identity_cooking_protocol import cook_response,proficiency_sync
from vitality_state import initialize

class IdentityTransactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'role.json'
        self.actor=281475032260659
        self.materials=recommended_materials(2)
        self.items=[NormalItem(row['template_id'],100+i,row['amount']*3,32+i,flags=1) for i,row in enumerate(self.materials)]
        self.store=PurchaseStore(self.path,self.actor,self.policies,initial_items=self.items,initial_wallets={'bound_silver':30000,'silver':7},wall_clock=lambda:1000,mono_clock=lambda:100)
        self.store.state.identity['vitality']=initialize(5,130,1000,current=64000,restore_sec=0,restore_count=0)
        self.store._commit(self.store.state)
        self.mall=SimpleNamespace(store=self.store,_restore=lambda:None)
        self.tx=IdentityTransaction(self.mall,'session',schedule=((43200,14),))
    def plan(self):
        before=self.store.state.identity
        mats=[dict(container=2,slot=i.position,amount=m['amount']) for i,m in zip(self.items,self.materials)]
        request=dict(recipe_id=0,materials=mats,not_bound=0,fire_rid=0)
        inventory=[dict(container=i.container,slot=i.position,template_id=i.template_id,amount=i.count,uid=i.guid) for i in self.store.state.items]
        q=quote_cook(before['cooking'],request,inventory,practice_level=1,vitality_current=64000,money_current=30000)
        q=offline_award(q,before['cooking']);new=copy.deepcopy(before);new['cooking']=q['cooking_after']
        replies=[response(0x7DCC,cook_response(0,q['recipe_id'],q['recipe_prof_after'],products=[(r['template_id'],r['amount']) for r in q['grants']])),response(0x7DCD,proficiency_sync(q['recipe_id'],q['recipe_prof_after']))]
        p=dict(expected_identity=copy.deepcopy(before),identity=new,costs={'bound_silver':q['money_cost']},vitality_cost=q['vitality_cost'],consumes=q['consumes'],
               grants=[dict(row,flags=1) for row in q['grants']],response=replies)
        return request,p
    def test_discovery_native_ack_all_debits_grants_progress_and_reload_once(self):
        command,p=self.plan();reply,new=self.tx.commit('cook',command,b'original-request',p,1000)
        self.assertTrue(new);self.assertEqual(reply,p['response'])
        self.assertEqual(self.store.state.wallets,{'bound_silver':20000,'silver':7})
        self.assertEqual(self.store.state.identity['vitality']['current'],63880)
        self.assertEqual(self.store.state.identity['cooking'],{'recipes':{'2':1}})
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id==2220002),1)
        loaded=PurchaseStore(self.path,self.actor,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
        self.assertEqual(loaded.state,self.store.state);saved=self.path.read_bytes()
        again,new=self.tx.commit('cook',command,b'original-request',p,1001)
        self.assertFalse(new);self.assertEqual(again,reply);self.assertEqual(saved,self.path.read_bytes())
    def test_disk_failure_has_no_half_debits_or_discovery_and_can_retry(self):
        command,p=self.plan();old=copy.deepcopy(self.store.state);raw=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):self.tx.commit('cook',command,b'io-request',p,1000)
        self.assertEqual(self.store.state,old);self.assertEqual(self.path.read_bytes(),raw)
        self.assertTrue(self.tx.commit('cook',command,b'io-request',p,1000)[1])
    def test_stale_identity_and_late_material_failure_never_debit(self):
        command,p=self.plan();old=copy.deepcopy(self.store.state);raw=self.path.read_bytes()
        p['consumes'][-1]['expected_amount']+=1
        with self.assertRaises(PurchaseError):self.tx.commit('cook',command,b'stale-material',p,1000)
        self.assertEqual(self.store.state,old);self.assertEqual(self.path.read_bytes(),raw)
        command,p=self.plan();p['expected_identity']['vitality']['current']-=1
        with self.assertRaises(PurchaseError):self.tx.commit('cook',command,b'stale-identity',p,1000)
        self.assertEqual(self.store.state,old)

if __name__=='__main__':unittest.main()
