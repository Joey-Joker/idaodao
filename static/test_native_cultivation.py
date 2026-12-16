"""Cultivation mutations are atomic with inventory, currency and receipts."""
from pathlib import Path
import copy,struct,sys,unittest
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_gm_tool as fixtures
from native_cultivation import Cultivation
from native_items import NormalItem,response
from native_purchase_store import PurchaseError

class CultivationTests(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.GMTests();self.case.setUp();self.mall=self.case.mall;self.events=[]
        seed=copy.deepcopy(self.mall.store.state);seed.wallets['bound_silver']=100;self.mall.store._commit(seed)
        self.adapter=SimpleNamespace(REQUESTS={0x4588},initial=lambda actor,p:[response(0x4589,bytes(4))])
        self.engine=Cultivation(self.mall,fixtures.ROLE,'connection-1',lambda *a,**k:self.events.append((a,k)),adapters={'jingmai':self.adapter})
    def tearDown(self):self.case.tearDown()
    def plan(self,role,progress,command,now):
        self.assertTrue(role['inventory'])
        return dict(progress={'nodes':[{'channel':3,'position':0,'level':1}]},costs={'bound_silver':5},
                    consumes=[{'guid':8,'count':2}],response=response(0x458d,bytes(4)),notifications=[response(0x4589,bytes(4))])
    def test_one_commit_retry_and_restart_preserve_all_other_systems(self):
        before=copy.deepcopy(self.mall.store.state);raw=b'owned-request'
        self.engine.execute('jingmai',{'action':'upgrade','type':0},raw,self.plan)
        saved=self.mall.store.path.read_bytes()
        self.assertEqual(self.mall.store.state.achievements['counters']['21088'],1)
        from achievement_catalog import catalog
        from achievement_progress import Conditions
        self.assertTrue(Conditions(self.mall.store.state,fixtures.ROLE).eligible(
            catalog()['definitions']['21071'],0))
        self.assertEqual(self.mall.store.state.items[0].count,2)
        self.assertEqual(self.mall.store.state.wallets['bound_silver'],before.wallets['bound_silver']-5)
        with patch.object(self,'plan',side_effect=AssertionError('retry must not requote')):
            self.engine.execute('jingmai',{'action':'upgrade','type':0},raw,self.plan)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        loaded=self.case.make_mall().store.state
        self.assertEqual(loaded.achievements['counters']['21088'],1)
        self.assertEqual(loaded.cultivation,self.mall.store.state.cultivation)
        for key in ('shenbing','shenbing_history','gm_history','receipts','equipped','fashion_owned'):
            self.assertEqual(getattr(loaded,key),getattr(before,key))
    def test_missing_exact_instance_or_money_rolls_back_entire_plan(self):
        self.mall.store._commit(copy.deepcopy(self.mall.store.state));raw=self.mall.store.path.read_bytes();old=self.mall.store.state
        for change in ({'consumes':[{'guid':99,'count':2}]},{'costs':{'bound_silver':2**63-1}},{'consumes':[{'guid':8,'count':5}]}):
            def quote(*args):value=self.plan(*args);value.update(change);return value
            with self.assertRaises(PurchaseError):self.engine.execute('jingmai',{'action':'upgrade'},b'new'+str(change).encode(),quote)
            self.assertIs(self.mall.store.state,old);self.assertEqual(self.mall.store.path.read_bytes(),raw)
    def test_io_failure_sends_no_success_and_never_changes_live_state(self):
        self.mall.store._commit(copy.deepcopy(self.mall.store.state));old=self.mall.store.state;raw=self.mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk blocked')):
            with self.assertRaises(OSError):self.engine.execute('jingmai',{'action':'upgrade','type':0},b'failure',self.plan)
        self.assertIs(self.mall.store.state,old);self.assertEqual(self.mall.store.path.read_bytes(),raw)
        self.assertFalse(any(a==('cultivation_committed',) for a,k in self.events))
    def test_full_bag_rollback_keeps_material_and_money(self):
        proposed=copy.deepcopy(self.mall.store.state);proposed.items=[NormalItem(2220250,100+i,9999,i) for i in range(32)]
        self.mall.store._commit(proposed);old=self.mall.store.state;raw=self.mall.store.path.read_bytes()
        def quote(role,progress,command,now):
            return dict(progress={'level':1},costs={'bound_silver':5},grants=[{'template_id':200,'count':1,'flags':0}],response=response(0x458d,bytes(4)))
        with self.assertRaises(PurchaseError):self.engine.execute('jingmai',{'action':'upgrade'},b'full',quote)
        self.assertIs(self.mall.store.state,old);self.assertEqual(self.mall.store.path.read_bytes(),raw)
    def test_readonly_info_does_not_write_and_linked_slot_is_atomic(self):
        def read(role,progress,cmd,now):return dict(progress=progress,response=response(0x4589,bytes(4)))
        before=self.mall.store.path.read_bytes();self.engine.execute('jingmai',{'action':'info'},b'read',read)
        self.assertEqual(self.mall.store.path.read_bytes(),before)
        def unlock(role,progress,cmd,now):return dict(progress={'unlocked_slots':[1]},response=response(0x458b,bytes(8)))
        self.engine.execute('jingmai',{'action':'unlock'},b'unlock',unlock)
        self.assertEqual(self.mall.store.state.cultivation['xinfa']['unlocked_slots'],[1])
        self.assertEqual(self.mall.store.state.achievements.get('counters',{}).get('21088',0),0)
    def test_breakdown_wallet_reward_is_atomic_bounded_and_not_repeated(self):
        def quote(role,progress,cmd,now):
            return dict(progress={'bag':{}},wallet_grants={'bound_silver':50000},consumes=[{'guid':8,'count':1}],response=response(0x1a04,bytes(4)))
        self.engine.execute('jingmai',{'action':'breakdown'},b'breakdown-refund',quote)
        self.assertEqual(self.mall.store.state.wallets['bound_silver'],50100)
        before=self.mall.store.path.read_bytes();self.engine.execute('jingmai',{'action':'breakdown'},b'breakdown-refund',None)
        self.assertEqual(self.mall.store.path.read_bytes(),before)
        def invalid(*args):return dict(progress={'changed':1},wallet_grants={'bound_silver':-1})
        with self.assertRaises(PurchaseError):self.engine.execute('jingmai',{'action':'bad'},b'negative',invalid)
        self.assertEqual(self.mall.store.path.read_bytes(),before)

if __name__=='__main__':unittest.main()
