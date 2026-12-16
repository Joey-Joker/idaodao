from pathlib import Path
import copy,sys,unittest
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static'))
import test_gm_tool as fixtures
from native_cultivation import Cultivation
from native_items import NormalItem,EquipmentItem
from native_purchase_store import ItemPolicy,PurchaseError
from native_longzhu import normalize
import native_equipment_growth as growth
import native_fumo as fumo

class GrowthTransactionTests(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.GMTests();self.case.setUp()
        self.case.catalog.policies=dict(self.case.catalog.policies,
            **{str(10701001):ItemPolicy('normal',9999,allowed_flags=(0,1))})
        self.case.catalog.policies[10701001]=self.case.catalog.policies.pop(str(10701001))
        self.case.catalog.policies[6003084]=ItemPolicy('equipment',1,1800,allowed_flags=(0,1))
        self.mall=self.case.make_mall();seed=copy.deepcopy(self.mall.store.state)
        seed.items=[NormalItem(10701001,88,10,7)]
        seed.equipped=[EquipmentItem(6003084,99,3,1800,container=1)]
        seed.wallets['bound_silver']=50000;seed.wallets['silver']=0
        seed.cultivation['longzhu']=normalize({},5)
        self.mall.store._commit(seed);self.mall._restore()
        role=dict(fixtures.ROLE,career=5,level=130)
        adapter=SimpleNamespace(REQUESTS=set(),initial=lambda actor,progress:[])
        self.engine=Cultivation(self.mall,role,'equipment-growth-temporary-only',lambda *a,**k:None,
            adapters={'longzhu':adapter},clock=lambda:1000)
    def tearDown(self):self.case.tearDown()
    def test_original_cost_material_progress_one_commit_retry_and_reopen(self):
        before=copy.deepcopy(self.mall.store.state)
        command=dict(action='jinggong',slot=0,material_container=2,material_position=7,count=3)
        self.engine.execute('longzhu',command,b'exact-original-three-materials',growth.quote)
        after=self.mall.store.state
        self.assertEqual(after.wallets['bound_silver'],47000)
        self.assertEqual(after.items[0].count,7)
        self.assertEqual((after.cultivation['longzhu']['slots'][0]['jinggong_level'],after.cultivation['longzhu']['slots'][0]['jinggong_exp']),(1,10))
        saved=self.mall.store.path.read_bytes()
        self.engine.execute('longzhu',command,b'exact-original-three-materials',lambda *a:(_ for _ in()).throw(AssertionError('must not requote')))
        self.assertEqual(saved,self.mall.store.path.read_bytes())
        loaded=self.case.make_mall().store.state
        self.assertEqual(loaded.cultivation,after.cultivation)
        self.assertEqual(loaded.equipped,before.equipped)
    def test_approved_fumo_exact_money_and_io_rollback(self):
        seed=copy.deepcopy(self.mall.store.state);seed.cultivation['longzhu']['fumo_learned']=[[3,1,1]]
        self.mall.store._commit(seed);old=self.mall.store.state;raw=self.mall.store.path.read_bytes()
        command=dict(action='fumo_reset',container=1,position=3,subposition=0)
        with patch('native_purchase_store.os.replace',side_effect=OSError('test failed replace')):
            with self.assertRaises(OSError):self.engine.execute('longzhu',command,b'approved-production-test',fumo.quote)
        self.assertIs(self.mall.store.state,old);self.assertEqual(self.mall.store.path.read_bytes(),raw)
        self.engine.execute('longzhu',command,b'approved-production-test',fumo.quote)
        self.assertEqual(self.mall.store.state.wallets['bound_silver'],50000-1550)
        row=self.mall.store.state.cultivation['longzhu']['slots'][3]['fumo'][0][0]['sets'][0]
        self.assertEqual(row[:3],[0,0,5]);self.assertNotEqual(row[3],0)
        saved=self.mall.store.path.read_bytes()
        self.engine.execute('longzhu',command,b'approved-production-test',None)
        self.assertEqual(saved,self.mall.store.path.read_bytes())
        self.assertEqual(self.case.make_mall().store.state.cultivation,self.mall.store.state.cultivation)

if __name__=='__main__':unittest.main()
