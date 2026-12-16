"""Pure original-price local daily market; no target or real saves."""
from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_merchant as p
from identity_core import initial_core
from identity_catalog import IdentityCatalog
from identity_state import default_progress,validate_progress

NOW=1793502000 # Fixed UTC+8 civil date; tests choose relative day/hour below.
class MerchantTests(unittest.TestCase):
    def setUp(self):
        self.now=p.midnight(p.day(NOW))+12*3600
        self.role=dict(level=155,gender='SEX_MALE');self.core=initial_core(130,'SEX_MALE',self.now)
        self.core['identities']=[dict(identity_index=1,identity_id=6,identity_state=2,level=0,consume_exp=0,talents=[])]
    def buy(self,counts=None,state=None,**kw):
        args=dict(role=self.role,core=self.core,token='batch_123456789012345678901234567890',map_id=10010,silver=10**9)
        args.update(kw);return p.buy(state or p.initial_state(),counts or[10,0,0],self.now,**args)
    def alloc(self,state,rows=None):
        return p.allocate(state,rows or[[10,0,0],[],[]],self.now+1,role=self.role,core=self.core)['state_after']
    def test_first_period_original_price_and_empty_actual_history(self):
        q=self.buy();s=q['state_after'];self.assertEqual(q['costs'],{'silver':1000000})
        self.assertEqual(s['last_ranks'],[]);self.assertEqual(s['batch']['prices'],list(p.catalog().prices))
        self.assertEqual(s['batch']['allocation'],p.empty_matrix());self.assertEqual(p.validate_state(s),s)
        progress=default_progress();progress['activities']['merchant']=s;validate_progress(progress)
    def test_original_gate_wallet_minimum_and_budget_no_arbitrary_ten_cap(self):
        self.assertEqual(sum(self.buy([180,0,0])['state_after']['batch']['counts']),180)
        for counts,kw in [([181,0,0],{}),([9,0,0],{}),([10,0,0],{'silver':999999}),([-1,11,0],{}),([10,0,0],{'map_id':10011})]:
            with self.assertRaises(ValueError):self.buy(counts,**kw)
        with self.assertRaises(ValueError):self.buy(role=dict(level=130,gender='SEX_MALE'))
        other=copy.deepcopy(self.core);other['identities']=[]
        with self.assertRaises(ValueError):self.buy(core=other)
    def test_real_talent_budget_bonus_uses_original_attribute(self):
        self.core['identities'][0]['talents']=[dict(talent_id=91,talent_level=1)]
        self.assertEqual(p.bonus(self.core),10)
        self.assertEqual(sum(self.buy([198,0,0])['state_after']['batch']['counts']),198)
        with self.assertRaises(ValueError):self.buy([199,0,0])
    def test_original_remote_all_cities_and_reallocation_never_mints_cargo(self):
        s=self.buy([10,10,10])['state_after'];s=self.alloc(s,[[0,0,10],[10,0,0],[0,10,0]])
        self.assertEqual(p.sums(s['batch']['allocation']),[10,10,10])
        for rows in([[],[],[]],[[11,0,0],[],[]],[[True,9,0],[],[]]):
            with self.assertRaises(ValueError):self.alloc(s,rows)
    def test_night_settlement_freezes_purchase_quote_and_sets_next_real_rank(self):
        s=self.alloc(self.buy()['state_after']);old_prices=list(s['batch']['prices']);end=p.midnight(s['batch']['day'])+82860
        self.assertIsNone(p.due(s,end-61,gongli=18000))
        s=p.due(s,end-60,gongli=18000)['state_after']
        q=p.due(s,end,gongli=18000);new=q['state_after']
        self.assertEqual(q['wallet_grants'],{'silver':1300000});self.assertEqual(new['batch'],{})
        self.assertEqual(new['last_ranks'][-1],dict(city_id=0,item_type=0));self.assertEqual(new['last_settlement']['prices'],old_prices)
        self.assertIsNone(p.due(new,end+10000,gongli=18000))
        self.now+=86400;next_s=self.buy(state=new)['state_after']
        self.assertEqual(next_s['batch']['prices'][0],50000)
    def test_expiry_partial_refund_and_lower_gongli_cannot_duplicate_or_make_silver(self):
        s=self.alloc(self.buy([20,0,0])['state_after']);end=p.midnight(s['batch']['day'])+82800
        q=p.due(s,end,gongli=0);self.assertEqual(q['wallet_grants'],{'silver':900000})
        self.assertIsNone(p.due(q['state_after'],end+1,gongli=0))
        q=p.due(q['state_after'],end+60,gongli=0);self.assertEqual(q['wallet_grants'],{'bound_silver':1300000})
        s=self.alloc(self.buy([20,0,0])['state_after'])
        q=p.due(s,end+86400,gongli=0);self.assertEqual(q['wallet_grants'],{'silver':900000,'bound_silver':1300000})
    def test_daily_single_batch_window_and_strict_saved_prices(self):
        s=self.buy()['state_after']
        with self.assertRaises(ValueError):self.buy(state=s)
        end=p.midnight(s['batch']['day'])+82860;s=p.due(s,end,gongli=0)['state_after']
        with self.assertRaises(ValueError):self.buy(state=s)
        original=self.now;self.now=p.midnight(p.day(original))+82800
        with self.assertRaises(ValueError):self.buy()
        self.now=p.midnight(p.day(original))+59
        with self.assertRaises(ValueError):self.buy()
    def test_forged_state_prices_refunds_duplicate_rank_and_float_rejected(self):
        s=self.buy()['state_after']
        for key,value in [('prices',[200000]*9),('spent',1),('counts',[True,9,0]),('started',float(self.now))]:
            bad=copy.deepcopy(s);bad['batch'][key]=value
            with self.assertRaises(ValueError):p.validate_state(bad)
        bad=copy.deepcopy(s);bad['last_ranks']=[dict(city_id=0,item_type=0)]*9
        with self.assertRaises(ValueError):p.validate_state(bad)
if __name__=='__main__':unittest.main()
