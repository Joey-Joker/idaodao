"""青梅令原29货架、31级、永久/周限购及全商店统一快照。"""
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import copy,json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_simple_gift_rewards as base
import test_langwen_weekly_exchange as limits
from native_market import Market,QINGMEI_WEEKLY,QINGMEI_PERMANENT,PERSONAL_LIMITS
from native_purchase_store import PurchaseError
from mall_period_policy import LOCAL_TIME
from weekly_calendar_state import week_start

ROOT=Path(__file__).resolve().parents[1]


def request(action=2,shelf=7111,count=1,sequence=1,actor=base.ACTOR):
    body=struct.pack('>BQI',1,0,6001)if action==1 else struct.pack('>BQIiI',2,0,6001,shelf,count)
    return struct.pack('>IIQQI',28+len(body),0x37de,sequence,actor,0x37de)+body


def error(reply):
    packet=next(p for p in reversed(reply)if int.from_bytes(p[4:8],'big')==0x37dd and p[12]==2)
    return int.from_bytes(packet[-4:],'big',signed=True)


class QingmeiMarketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):base.SimpleRewardsTests.setUpClass()
    def setUp(self):
        self.case=base.SimpleRewardsTests();self.case.setUp();self.addCleanup(self.case.doCleanups)
        self.now=datetime(2026,11,9,0,0,59,tzinfo=LOCAL_TIME).timestamp()
    def attach(self,name='role',level=31):
        mall,_=self.case.attach(2220447,1,name=name);mall.store.wall_clock=lambda:self.now
        if not mall.store.state.receipts:
            state=copy.deepcopy(mall.store.state);state.wallets['qingmei_tokens']=1000000
            mall.store._commit(state);mall._restore()
        market=Market(mall,'qingmei',lambda *a,**kw:None,role=dict(level=level))
        market.handle_request(0x37de,request(1));return mall,market
    def test_all_29_original_shelves_charge_exact_price_bind_encode_cold_reload_and_retry(self):
        _,initial=self.attach('catalog');shelves=initial.catalog['shops']['6001']['shelf_ids']
        self.assertEqual(len(shelves),29);self.assertTrue(set(shelves)<=set(initial.offers))
        self.assertEqual(len(initial.qingmei_policies),29)
        for sid in shelves:
            with self.subTest(shelf=sid):
                mall,market=self.attach(str(sid));row=market.catalog['shelves'][str(sid)];offer=market.offers[sid]
                source=row['source'];self.assertEqual(offer.flags,1)
                self.assertEqual((offer.template_id,offer.unit_price),(row['item_id'],row['costs'][0]['cost_param1']))
                packet=request(shelf=sid);reply=market.handle_request(0x37de,packet);self.assertEqual(error(reply),0)
                self.assertEqual(mall.store.state.wallets['qingmei_tokens'],1000000-offer.unit_price)
                item=next(i for i in mall.store.state.items if i.template_id==offer.template_id)
                self.assertEqual(item.flags,1)
                self.assertEqual(getattr(item,'count',1),offer.pack_count)
                self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x6cd for p in reply))
                cold,other=self.attach(str(sid));a,b=asdict(cold.store.state),asdict(mall.store.state)
                # Storage orders item rows by slot; compare the complete rows by identity.
                for value in(a,b):value['items'].sort(key=lambda item:item['guid'])
                self.assertEqual(a,b)
                saved=cold.store.path.read_bytes();self.assertEqual(error(other.handle_request(0x37de,packet)),0)
                self.assertEqual(cold.store.path.read_bytes(),saved)
                if source['personal_limit']:
                    self.assertEqual(limits.limit_rows(reply)[sid][0],1)
    def test_all_five_permanent_limits_survive_week_change_and_reject_second_charge(self):
        mall,market=self.attach();before=mall.store.state.wallets['qingmei_tokens']
        cost=0
        for sid in QINGMEI_PERMANENT:
            self.assertEqual(error(market.handle_request(0x37de,request(shelf=sid,sequence=sid))),0)
            cost+=market.offers[sid].unit_price
        self.assertEqual(mall.store.state.wallets['qingmei_tokens'],before-cost)
        self.now+=7*86400;cold,market=self.attach()
        for sid in QINGMEI_PERMANENT:
            saved=cold.store.path.read_bytes()
            self.assertLess(error(market.handle_request(0x37de,request(shelf=sid,sequence=sid+10000))),0)
            self.assertEqual(cold.store.path.read_bytes(),saved)
            self.assertEqual(next(r['bought']for r in market.limit_rows()if r['shelf_id']==sid),1)
    def test_all_five_weekly_caps_reset_at_original_extra_minute_and_old_retry_spends_no_new_quota(self):
        for sid,maximum in QINGMEI_WEEKLY.items():
            with self.subTest(shelf=sid):
                self.now=datetime(2026,11,9,0,0,59,tzinfo=LOCAL_TIME).timestamp()
                mall,market=self.attach(str(sid));packet=request(shelf=sid,count=maximum)
                self.assertEqual(error(market.handle_request(0x37de,packet)),0)
                saved=mall.store.path.read_bytes()
                self.assertLess(error(market.handle_request(0x37de,request(shelf=sid,sequence=2))),0)
                self.assertEqual(mall.store.path.read_bytes(),saved)
                self.now+=1
                self.assertEqual(next(r['bought']for r in market.limit_rows()if r['shelf_id']==sid),0)
                self.assertEqual(error(market.handle_request(0x37de,packet)),0)
                self.assertEqual(mall.store.path.read_bytes(),saved)
                self.assertEqual(next(r['bought']for r in market.limit_rows()if r['shelf_id']==sid),0)
                self.assertEqual(error(market.handle_request(0x37de,request(shelf=sid,count=maximum,sequence=3))),0)
                self.assertEqual(next(r['bought']for r in market.limit_rows()if r['shelf_id']==sid),maximum)
    def test_original_policy_lifetime_binding_and_weekly_rule_changes_remain_rejected(self):
        _,market=self.attach();original=market.catalog['shelves']['7100']
        for field,value in(('personal_limit',5),('refresh_mode',0),('refresh_parameter','1-00:00'),('personal_inventory_max',1)):
            row=copy.deepcopy(original);row['source'][field]=value
            with self.subTest(field=field),self.assertRaises(PurchaseError):market.quote(row)
        row=market.catalog['shelves']['7111'];tid=str(row['item_id'])
        for field,value in(('expire_duration',60),('count_limit_id',27),('binding',99),('kind','equipment')):
            policy=dict(market.qingmei_policies[tid],**{field:value})
            with patch.dict(market.qingmei_policies,{tid:policy}),self.subTest(field=field),self.assertRaises(PurchaseError):market.quote(row)
    def test_failed_limited_purchase_keeps_wallet_receipts_and_quota(self):
        mall,market=self.attach();state=copy.deepcopy(mall.store.state)
        state.wallets['qingmei_tokens']=399;mall.store._commit(state);mall._restore();saved=mall.store.path.read_bytes()
        self.assertLess(error(market.handle_request(0x37de,request(shelf=7100))),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        state.wallets['qingmei_tokens']=400;mall.store._commit(state);mall._restore();saved=mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('test disk failure')):
            with self.assertRaises(OSError):market.handle_request(0x37de,request(shelf=7100))
        self.assertEqual(mall.store.path.read_bytes(),saved)
        self.assertEqual(next(r['bought']for r in market.limit_rows()if r['shelf_id']==7100),0)
    def test_coordinator_combines_personal_limits_for_all_supported_shops(self):
        import test_career_session_integration as integration
        from native_role_store import save_roles
        case=integration.CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
        role=case.session.roles.roles[0];role['level']=31
        save_roles(case.session.roles.store,case.session.roles.roles);case.select(case.session,role);actor=role['actor_id']
        mall=case.session.active[2];state=copy.deepcopy(mall.store.state);state.wallets['qingmei_tokens']=10000
        mall.store._commit(state);mall._restore()
        expected={row['shelf_id'] for owner in (case.session.market,case.session.fitting_lottery.shop,
                  case.session.fashion_encore.shop) for row in owner.limit_rows()}
        rows=limits.limit_rows(case.session.handle_request(0x37de,request(1,actor=actor)));self.assertEqual(rows.keys(),expected)
        for sid in(7100,8598):
            result=case.session.handle_request(0x37de,request(shelf=sid,sequence=sid,actor=actor))
            self.assertEqual(error(result),0);rows=limits.limit_rows(result);self.assertEqual(rows.keys(),expected)
        self.assertEqual((rows[7100][0],rows[8598][0]),(1,1))
        import test_native_market as market_test
        for shop in(4403,4415,4226,6001,4278):
            packets=case.session.handle_request(0x37de,market_test.group([shop],sequence=shop,actor=actor))
            rows=limits.limit_rows(packets);self.assertEqual(rows.keys(),expected)
            self.assertEqual((rows[7100][0],rows[8598][0]),(1,1))
            self.assertEqual((rows[16230][0],rows[16500][0],rows[17186][0]),(0,0,0))
            self.assertTrue(all(rows[sid][0]==0 and rows[sid][1]>0 for sid in (16231,16327,40487,42833)))
    def test_all_29_purchases_on_104_slot_role_copy_preserve_every_other_system(self):
        original=ROOT/'deployment_backups/calendar_20261111_1794405890/role_inventory_281475032260659.mall.json'
        raw=original.read_bytes()
        (self.case.root/'full.mall.json').write_bytes(raw);mall,market=self.attach('full')
        state=copy.deepcopy(mall.store.state);state.wallets['qingmei_tokens']=1000000
        mall.store._commit(state);mall._restore();before=copy.deepcopy(mall.store.state)
        for sid in market.catalog['shops']['6001']['shelf_ids']:
            self.assertEqual(error(market.handle_request(0x37de,request(shelf=sid,sequence=sid))),0)
        cold,market=self.attach('full');after=cold.store.state;self.assertEqual((after.bag_slots,len(after.installed_bags)),(104,4))
        for key,value in asdict(before).items():
            if key not in('items','wallets','receipts','next_guid','weekly_calendar'):self.assertEqual(asdict(after)[key],value,key)
        self.assertEqual(after.weekly_calendar['week'],week_start(self.now))
        self.assertEqual(after.weekly_calendar['statistics'],{'7094':29})
        old={i.guid:asdict(i)for i in before.items};self.assertEqual({i.guid:asdict(i)for i in after.items if i.guid in old},old)
        self.assertEqual({k:v for k,v in after.wallets.items()if k!='qingmei_tokens'},
                         {k:v for k,v in before.wallets.items()if k!='qingmei_tokens'})
        self.assertEqual(original.read_bytes(),raw)


if __name__=='__main__':unittest.main()
