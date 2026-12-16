"""琅纹原周限购、自选全奖励链及跨商店完整限购快照。"""
from pathlib import Path
from datetime import datetime
from dataclasses import asdict
from unittest.mock import patch
import copy,json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_native_market as tm
from native_market import Market,WEEKLY_LANGWEN
from native_gifts import Gifts
from native_items import NormalItem
from native_purchase_store import PurchaseError
from mall_period_policy import LOCAL_TIME

ROOT=Path(__file__).resolve().parents[1]


def limit_rows(packets):
    values=[p for p in packets if tm.op(p)==0x37dd and p[12]==7]
    if len(values)!=1:raise AssertionError('exactly one complete shop limit snapshot required')
    packet=values[0];count=struct.unpack_from('>i',packet,13)[0]
    if len(packet)!=17+20*count:raise AssertionError('native limit row length')
    return {row[0]:row[1:]for row in struct.iter_unpack('>iIiii',packet[17:])}


class WeeklyExchangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):tm.MarketTests.setUpClass()
    def setUp(self):
        self.case=tm.MarketTests();self.case.setUp();self.addCleanup(self.case.tearDown)
        self.mall=self.case.mall;self.market=self.case.market
        self.now=datetime(2026,11,10,12,tzinfo=LOCAL_TIME).timestamp()
        self.mall.store.wall_clock=lambda:self.now
        state=copy.deepcopy(self.mall.store.state);state.wallets['langwen_smelt_points']=1000000
        self.mall.store._commit(state);self.mall._restore();self.case.open(4226)
    def buy(self,sid,count=1,sequence=2):return self.case.buy(4226,sid,count,sequence)
    def test_original_two_boxes_and_seven_rewards_have_permanent_zero_use_limit_policies(self):
        d=json.loads((ROOT/'static/mall/langwen_weekly_item_policies_20261111.json').read_bytes())
        self.assertTrue(d['read_only']);self.assertTrue(d['stable']);self.assertEqual(d['missing_items'],[])
        self.assertEqual(len(d['item_policies']),9)
        for key,row in d['item_policies'].items():
            self.assertEqual(row['binding'],2 if int(key)in(2460115,1001803)else 0)
            self.assertTrue(all(row[k]==0 for k in('expire_type','expire_duration','expire_type2','expire_duration2',
                'expire_cron_bytes','expire_cron2_bytes','count_limit_id')))
    def test_both_weekly_quotas_debit_exactly_and_survive_reload_and_new_session(self):
        for sid in(11067,11095):
            with self.subTest(shelf=sid):
                offer=self.market.offers[sid];maximum=WEEKLY_LANGWEN[sid]
                before=self.mall.store.state.wallets['langwen_smelt_points']
                result=self.buy(sid,maximum,sequence=sid)
                self.assertEqual(tm.error(result),0);self.assertEqual(limit_rows(result)[sid],(maximum,0,0,0))
                self.assertEqual(self.mall.store.state.wallets['langwen_smelt_points'],before-offer.unit_price*maximum)
                self.assertEqual(sum(i.count for i in self.mall.store.state.items if i.template_id==offer.template_id),maximum)
                saved=self.mall.store.path.read_bytes();self.assertNotEqual(tm.error(self.buy(sid,sequence=sid+1)),0)
                self.assertEqual(self.mall.store.path.read_bytes(),saved)
        self.case.base.make();mall=self.case.base.mall;mall.store.wall_clock=lambda:self.now
        restored=Market(mall,'new-session',lambda *a,**kw:None)
        self.assertEqual({r['shelf_id']:r['bought']for r in restored.limit_rows()},
                         {sid:WEEKLY_LANGWEN.get(sid,0)for sid in restored.personal_limits})
        self.assertEqual(restored.mall.store.state.wallets,self.mall.store.state.wallets)
    def test_monday_extra_minute_boundary_and_old_retry_never_spend_new_quota(self):
        for sid,maximum in WEEKLY_LANGWEN.items():
            with self.subTest(shelf=sid):
                self.now=datetime(2026,11,15,23,59,tzinfo=LOCAL_TIME).timestamp()
                packet=tm.req(2,0,4226,sid,maximum,sequence=sid)
                self.assertEqual(tm.error(self.market.handle_request(0x37de,packet)),0)
                self.now=datetime(2026,11,16,0,0,59,tzinfo=LOCAL_TIME).timestamp()
                self.assertEqual(next(r['bought']for r in self.market.limit_rows()if r['shelf_id']==sid),maximum)
                self.assertNotEqual(tm.error(self.buy(sid,sequence=sid+1)),0)
                self.now=datetime(2026,11,16,0,1,tzinfo=LOCAL_TIME).timestamp()
                self.assertEqual(next(r['bought']for r in self.market.limit_rows()if r['shelf_id']==sid),0)
                saved=self.mall.store.path.read_bytes();retry=self.market.handle_request(0x37de,packet)
                self.assertEqual(tm.error(retry),0);self.assertEqual(limit_rows(retry)[sid][0],0)
                self.assertEqual(self.mall.store.path.read_bytes(),saved)
                result=self.buy(sid,sequence=sid+2);self.assertEqual(tm.error(result),0)
                self.assertEqual(limit_rows(result)[sid][0],1)
    def test_over_quota_no_money_full_bag_and_disk_failure_never_consume_quota(self):
        baseline=copy.deepcopy(self.mall.store.state)
        for failure in('quota','money','bag','disk'):
            with self.subTest(failure=failure):
                state=copy.deepcopy(baseline)
                if failure=='money':state.wallets['langwen_smelt_points']=1499
                if failure=='bag':state.items=[NormalItem(2002018,500+i,9999,i)for i in range(32)]
                self.mall.store._commit(state);self.mall._restore();saved=self.mall.store.path.read_bytes()
                if failure=='disk':
                    with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
                        with self.assertRaises(OSError):self.buy(11067)
                else:self.assertNotEqual(tm.error(self.buy(11067,11 if failure=='quota'else 1)),0)
                self.assertEqual(self.mall.store.state,state);self.assertEqual(self.mall.store.path.read_bytes(),saved)
                self.assertEqual(next(r['bought']for r in self.market.limit_rows()if r['shelf_id']==11067),0)
    def test_two_purchased_boxes_open_every_original_choice_and_plan_correct_guid_mount(self):
        from test_native_select_gifts import request as select_request
        import native_langwen as lw
        import longzhu_protocol as lp
        tick=100.0
        self.mall.store.mono_clock=lambda:tick
        gifts=Gifts(self.mall,dict(actor_id=tm.OWNER,career=5,level=130),'weekly-chain',lambda *a,**kw:None)
        resources=lw.catalog();sequence=100
        for sid,tid in((11067,2460115),(11095,1001803)):
            row=gifts.catalog['items'][str(tid)]
            for choice in row['choices']:
                with self.subTest(box=tid,index=choice['index']):
                    sequence+=1;self.assertEqual(tm.error(self.buy(sid,sequence=sequence)),0)
                    box=next(i for i in self.mall.store.state.items if i.template_id==tid)
                    tick+=1
                    result=gifts.handle_request(0x3e80,select_request(tick=sequence,slot=box.position,indices=(choice['index'],)))
                    self.assertEqual(struct.unpack_from('>i',result[-1],13)[0],0)
                    grant=choice['grants'][0];rune=next(i for i in self.mall.store.state.items if i.template_id==grant['template_id'])
                    self.assertEqual((rune.count,rune.flags),(1,1));self.assertFalse(any(i.template_id==tid for i in self.mall.store.state.items))
                    item=resources['items'][rune.template_id];kind=resources['groups'][int(item['nGroupId'])]['nTypeId']
                    slot,pos=next(k for k,r in resources['sockets'].items()if kind in r['nAllowLangwenTypeId'].split(';'))
                    role=dict(actor_id=tm.OWNER,career=5,level=130,inventory=[asdict(i)for i in self.mall.store.state.items])
                    progress=lp.read_slot_info(lp.slot_info([dict(jinggong_level=0,zhuomo_level=0,teji_id=0,fumo=[])for _ in range(13)])[12:])
                    progress=lw.quote(role,progress,dict(action='langwen_unlock',slot=slot,position=pos),self.now)['progress']
                    plan=lw.quote(role,progress,dict(action='langwen_operation',operations=[dict(type=0,slot=slot,position=pos,id=rune.template_id,source_id=0)],
                        costs=[dict(position=rune.position,count=1,in_bag=1)]),self.now)
                    self.assertEqual(plan['consumes'],[dict(guid=rune.guid,count=1)])
    def test_changed_weekly_source_never_silently_becomes_unlimited(self):
        row=self.market.catalog['shelves']['11067']
        for change in(dict(personal_limit=0),dict(personal_limit=11),dict(refresh_parameter='2-00:01'),dict(personal_inventory_max=20)):
            with self.subTest(change=change),self.assertRaisesRegex(PurchaseError,'原周限购'):
                self.market.quote(dict(row,source=dict(row['source'],**change)))
    def test_weekly_purchase_on_complete_reported_role_copy_preserves_104_slots_and_other_progress(self):
        self.case.base.path.write_bytes((ROOT/'static/items/reported_discard_input_20261111.json').read_bytes())
        self.case.base.make();mall=self.case.base.mall;mall.store.wall_clock=lambda:self.now
        state=copy.deepcopy(mall.store.state);state.wallets['langwen_smelt_points']=3000
        mall.store._commit(state);mall._restore();before=copy.deepcopy(mall.store.state)
        market=Market(mall,'full-role',lambda *a,**kw:None)
        market.handle_request(0x37de,tm.group([4226]))
        result=market.handle_request(0x37de,tm.req(2,0,4226,11067,1));self.assertEqual(tm.error(result),0)
        after=copy.deepcopy(mall.store.state)
        self.assertEqual(after.bag_slots,104);self.assertEqual(after.installed_bags,before.installed_bags)
        self.assertEqual(after.wallets['langwen_smelt_points'],1500);self.assertEqual(limit_rows(result)[11067][0],1)
        self.assertEqual(len(after.receipts),len(before.receipts)+1)
        decoded=mall.store._decode(json.loads(mall.store.path.read_bytes()))
        self.assertEqual(sorted(decoded.items,key=lambda i:i.guid),sorted(after.items,key=lambda i:i.guid))
        decoded.items=after.items;self.assertEqual(decoded,after)
        after.items=before.items;after.wallets=before.wallets;after.receipts=before.receipts;after.next_guid=before.next_guid
        self.assertEqual(after,before)
    def test_coordinator_replies_replace_all_three_shop_limit_tables_in_one_snapshot(self):
        from test_career_session_integration import CareerSessionTests
        from gm_core import execute
        case=CareerSessionTests();case.setUp()
        try:
            role=case.session.roles.roles[0];role['level']=130;case.select(case.session,role);actor=role['actor_id']
            mall=case.session.active[2];state=copy.deepcopy(mall.store.state);state.wallets['langwen_smelt_points']=50000
            mall.store._commit(state);mall._restore()
            expected_ids={row['shelf_id'] for service in (case.session.market,
                case.session.fitting_lottery.shop,case.session.fashion_encore.shop) for row in service.limit_rows()}
            def buy(shop,sid):
                packet=bytearray(tm.req(2,0,shop,sid,1,sequence=sid));packet[16:24]=actor.to_bytes(8,'big')
                result=case.session.handle_request(0x37de,bytes(packet));self.assertEqual(tm.error(result),0)
                return limit_rows(result)
            counts={}
            for shop,service in((4403,case.session.fitting_lottery.shop),(4415,case.session.fashion_encore.shop)):
                eligible=[sid for sid in service.catalog['shops'][str(shop)]['shelf_ids']
                    if not service.catalog['shelves'][str(sid)]['source']['buy_condition']and service.catalog['shelves'][str(sid)]['source']['personal_limit']]
                sid=eligible[0];offer=service.quote(sid,mall.store.wall_clock());cost_id=int(offer.currency.split('.')[1])
                execute(mall,dict(action='grant',template_id=cost_id,count=offer.unit_price,bound=1),str(shop)*8)
                opened=case.session.handle_request(0x37de,tm.group([shop],actor=actor));self.assertEqual(limit_rows(opened).keys(),expected_ids)
                counts[sid]=1;rows=buy(shop,sid)
                self.assertTrue(all(rows[key][0]==value for key,value in counts.items()))
            opened=case.session.handle_request(0x37de,tm.group([4226],actor=actor));self.assertEqual(limit_rows(opened).keys(),expected_ids)
            counts[11067]=1;rows=buy(4226,11067);self.assertEqual(rows.keys(),expected_ids)
            self.assertTrue(all(rows[key][0]==value for key,value in counts.items()))
            body=struct.pack('>Bi',7,5086);packet=struct.pack('>IIIIQI',28+len(body),0x37de,0,99,actor,0x37de)+body
            saved=mall.store.path.read_bytes();rows=limit_rows(case.session.handle_request(0x37de,packet))
            self.assertEqual(rows.keys(),expected_ids)
            self.assertTrue(set(range(201157,201165))-{201159,201162}<=rows.keys())
            self.assertTrue(all(rows[key][0]==value for key,value in counts.items()))
            self.assertEqual(mall.store.path.read_bytes(),saved)
        finally:case.tearDown()


if __name__=='__main__':unittest.main()
