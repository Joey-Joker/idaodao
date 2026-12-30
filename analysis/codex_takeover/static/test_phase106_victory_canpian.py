from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import random
import struct
import unittest
from unittest.mock import patch

import canpian_protocol as wire
from gm_core import execute
from mall_period_policy import LOCAL_TIME
import native_canpian
from native_gifts import Gifts
from native_items import NormalItem
import native_market
from native_market import Market
from native_purchase_store import PurchaseError
import xinfa_fragment_item as fragment
from static import test_native_market as market_fixture
from static import test_phase104_victory_periodic_market as prior

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
PROOF=OUT/'phase106_victory_canpian_original_probe_20261202.json'
QUALITIES=((450021001,30000),(450022001,300000),(450023001,3000000))


def error(replies):
    return int.from_bytes(next(p for p in replies if int.from_bytes(p[4:8],'big')==0x4369)[-4:],'big',signed=True)


class VictoryCanpianMarketTests(unittest.TestCase):
    setUpClass=classmethod(prior.VictoryMarketTests.setUpClass.__func__)
    setUp=prior.VictoryMarketTests.setUp
    tearDown=prior.VictoryMarketTests.tearDown
    open=prior.VictoryMarketTests.open
    buy=prior.VictoryMarketTests.buy

    def test_original_fixed_shelf_all_prior_quotes_and_four_remaining_personal_stock_guards(self):
        proof=json.loads(PROOF.read_bytes());row=self.catalog['shelves']['11104']
        self.assertEqual(row,proof['normalized_shelf'])
        self.assertEqual(native_market.VICTORY_RULES[11104],(450031001,200,20,110,3))
        offer,_=self.market.quote(row)
        self.assertEqual((offer.template_id,offer.currency,offer.unit_price,offer.purchase_limit,offer.flags),(450031001,'native_money_6',200,20,1))
        fixed=dict(native_market.VICTORY_RULES);del fixed[11104]
        with patch.object(native_market,'VICTORY_RULES',fixed):
            old=Market(self.mall,'before-phase106',lambda *a,**k:None,catalog=self.catalog)
        self.assertEqual(set(self.market.offers)-set(old.offers),{11104})
        for shelf in old.offers:self.assertEqual(self.market.quote(self.market.catalog['shelves'][str(shelf)])[0],old.quote(old.catalog['shelves'][str(shelf)])[0])
        self.assertTrue({11106,11107,11108,24062}<=set(self.market.rejected))
        self.assertIn(11104,{s.shelf_id for s in self.market.stocks(4065)})
        for field,value in (('buy_condition','return true'),('refresh_parameter','1-00:00'),('personal_limit',21),('personal_inventory_max',1),('bound',0)):
            changed=deepcopy(row);changed['source'][field]=value
            with self.assertRaises(PurchaseError):self.market.quote(changed)

    def test_original109_110_no_role_wallet199_200_full_bag_exact20_limit_atomic_retry_and_cold(self):
        self.open(4065);base=deepcopy(self.mall.store.state)
        raw=market_fixture.req(2,0,4065,11104,1,sequence=106)
        for role in (None,dict(level=109)):
            self.market.role=role;before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
            self.assertLess(market_fixture.error(self.market.handle_request(0x37DE,raw)),0)
            self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
        self.market.role=dict(level=110)
        state=deepcopy(base);state.wallets['native_money_6']=199;self.mall.store._commit(state);self.mall._restore()
        before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
        self.assertLess(market_fixture.error(self.market.handle_request(0x37DE,raw)),0)
        self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
        state=deepcopy(before);state.wallets['native_money_6']=200
        state.items=[NormalItem(2002018,7000+p,9999,p) for p in range(state.bag_slots)]
        self.mall.store._commit(state);self.mall._restore();before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
        self.assertLess(market_fixture.error(self.market.handle_request(0x37DE,raw)),0)
        self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
        state=deepcopy(before);state.items.pop();self.mall.store._commit(state);self.mall._restore()
        prior.purchase(self,self.market,raw,11104,failure=True)
        item=next(i for i in self.mall.store.state.items if i.template_id==450031001)
        self.assertEqual((item.count,item.flags,item.position,item.expire_time,item.expire_duration,self.mall.store.state.wallets['native_money_6']),(1,1,state.bag_slots-1,0,0,0))
        self.mall.store._commit(deepcopy(base));self.mall._restore()
        whole=market_fixture.req(2,0,4065,11104,20,sequence=107)
        prior.purchase(self,self.market,whole,11104,20,failure=True)
        before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
        self.assertEqual(before.wallets['native_money_6'],46000)
        self.assertLess(market_fixture.error(self.buy(4065,11104,1,108)),0)
        self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
        self.base.make();cold=self.base.mall;cold.store.wall_clock=lambda:self.wall[0]
        restored=Market(cold,self.market.nonce,lambda *a,**k:None,catalog=self.catalog,role=self.market.role);restored.opened.add(4065)
        self.assertEqual(cold.store.state,before)
        self.assertEqual(market_fixture.error(restored.handle_request(0x37DE,whole)),0)
        self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(before,saved))
        self.assertEqual(next(r['bought'] for r in restored.limit_rows() if r['shelf_id']==11104),20)

    def test_concurrent_final_unit_exact_week00_01_old_receipt_and_stale_store(self):
        self.wall[0]=datetime(2026,11,30,0,0,59,tzinfo=LOCAL_TIME).timestamp();self.open(4065)
        first=market_fixture.req(2,0,4065,11104,19,sequence=110)
        prior.purchase(self,self.market,first,11104,19)
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs=[pool.submit(self.buy,4065,11104,1,n) for n in (111,112)]
            self.assertEqual(sorted(market_fixture.error(job.result()) for job in jobs),[-1,0])
        self.assertEqual(self.mall.store.state.wallets['native_money_6'],46000)
        self.assertEqual(sum(i.count for i in self.mall.store.state.items if i.template_id==450031001),20)
        self.wall[0]+=1;self.assertEqual(next(r['bought'] for r in self.market.limit_rows() if r['shelf_id']==11104),0)
        before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
        self.assertEqual(market_fixture.error(self.market.handle_request(0x37DE,first)),0)
        self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
        prior.purchase(self,self.market,market_fixture.req(2,0,4065,11104,20,sequence=113),11104,20)
        before=deepcopy(self.mall.store.state);self.base.make();other=self.base.mall
        state=deepcopy(other.store.state);state.wallets['native_money_6']-=1;other.store._commit(state);saved=other.store.path.read_bytes()
        self.assertLess(market_fixture.error(self.buy(4065,11104,1,114)),0)
        self.assertEqual(self.mall.store.state,before);self.assertEqual((other.store.state,other.store.path.read_bytes()),(state,saved))


class PurchasedCanpianSessions(unittest.TestCase):
    enter=prior.VictoryConsumerSessions.enter
    cold=prior.VictoryConsumerSessions.cold
    unchanged=prior.VictoryConsumerSessions.unchanged
    packet=prior.VictoryConsumerSessions.packet
    advance=prior.VictoryConsumerSessions.advance

    def make_fixture(self,flags,parents,count):
        fixture,session,mall,_=prior.growth.GrowthBundleSessionTests.make_fixture(self)
        state=deepcopy(mall.store.state);self.assertEqual(state.xinfa_fragments,[])
        state.wallets['bound_silver']=50000000
        state.cultivation['xinfa']['canpian']=native_canpian.state(state.cultivation['xinfa'])
        resources=fragment.resources()['tables']
        for position,(tid,_) in enumerate(QUALITIES):
            prime=next(r for r in resources['XinfaCanpianPrimeAttrTable']['rows'] if int(r['nItemID'])==tid and int(r['nLevel'])==5)
            pool=sorted(int(r['nAttrID']) for r in resources['XinfaCanpianSubAttrTable']['rows'] if r['nAttrPos']=='0' and any(int(v['v'])==tid for v in r['arrays']['nItemIDArray']))
            payload=fragment.initial(tid);payload.update(prime_attr_id=int(prime['nAttrID']),sub_attr_ids=[pool[0]])
            guid=mall.store.allocate_guid(state,{i.guid for i in [*state.items,*state.equipped,*state.xinfa_fragments]})
            state.xinfa_fragments.append(NormalItem(tid,guid,1,position,container=9,flags=1,subtype=13,xinfa_fragment=payload))
        _,state.powers=session.prepare_identity_profile(state)
        mall.store._commit(state);mall._restore();session,mall=self.cold(fixture,session,mall)
        self.assertFalse(any(i.template_id==450031001 for i in mall.store.state.items))
        execute(mall,dict(action='grant',template_id=1001801,count=parents,bound=flags),f'{106000+flags*100+parents:032x}')
        openings=[]
        for _ in range(parents):
            self.advance(fixture);openings.append(fixture.use(session,mall,1001801))
        self.assertEqual(mall.store.state.wallets['native_money_6'],500*parents)
        session.market.opened.add(4065)
        raw=self.packet(fixture,0x37DE,struct.pack('>BQIiI',2,0,4065,11104,count))
        prior.purchase(self,session.market,raw,11104,count,failure=True,dispatch=session.handle_request)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==450031001),count)
        return fixture,session,mall,openings,raw

    def reset(self,fixture,session,mall,position,*,failure=False,raw=None):
        material,= [i for i in mall.store.state.items if i.template_id==450031001]
        command=dict(mid=0x4368,cont_pos=position,attr_pos=0,cost_items=[dict(position=material.position,count=1)])
        if raw is None:raw=self.packet(fixture,0x4368,struct.pack('>iiiii',position,0,1,material.position,1))
        before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes();expected=deepcopy(before)
        item=next(i for i in expected.xinfa_fragments if i.position==position);tid,money=QUALITIES[position]
        self.assertEqual(item.template_id,tid)
        pool=sorted(int(r['nAttrID']) for r in fragment.resources()['tables']['XinfaCanpianSubAttrTable']['rows'] if r['nAttrPos']=='0' and any(int(v['v'])==tid for v in r['arrays']['nItemIDArray']))
        seed=sha256(session.cultivation.nonce.encode()+raw).digest();selected=pool[random.Random(int.from_bytes(seed,'big')).randrange(len(pool))]
        item.xinfa_fragment['sub_attr_ids'][0]=selected;expected.wallets['bound_silver']-=money
        expected.items.remove(material)
        if material.count>1:expected.items.append(replace(material,count=material.count-1))
        token='cv_'+sha256(session.cultivation.nonce.encode()+b'\0xinfa\0'+raw).hexdigest()
        expected.cultivation_history[token]=dict(system='xinfa',command=command,response=[wire.sub_reset_response(position,0).hex()])
        _,expected.powers=session.prepare_identity_profile(expected)
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase106 actual canpian save')) as failed:
                self.assertLess(error(session.handle_request(0x4368,raw)),0)
            self.assertTrue(failed.called);self.unchanged(mall,before,saved)
        replies=session.handle_request(0x4368,raw);self.assertEqual(error(replies),0)
        self.assertIn(wire.sub_reset_response(position,0),replies);self.assertEqual(mall.store.state,expected)
        after,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
        with patch('canpian_random_policy.Draw.__call__',side_effect=AssertionError('successful replay must not reroll')):
            self.assertEqual(error(session.handle_request(0x4368,raw)),0)
        self.unchanged(mall,after,saved);return raw

    def test_both_source_flags_eight_actual_parents_buy20_all_three_qualities_io_retry_and_full_cold(self):
        for flags in (0,1):
            fixture,session,mall,openings,purchase=self.make_fixture(flags,8,20)
            market_nonce,gift_nonce,cv_nonce=session.market.nonce,session.gifts.nonce,session.cultivation.nonce
            requests=[]
            for position,count in ((0,7),(1,7),(2,6)):
                for _ in range(count):requests.append(self.reset(fixture,session,mall,position,failure=bool(flags)))
            self.assertFalse(any(i.template_id==450031001 for i in mall.store.state.items))
            self.assertEqual((mall.store.state.wallets['native_money_6'],mall.store.state.wallets['bound_silver']),(0,29690000))
            self.assertEqual({i.template_id:i.count for i in mall.store.state.items if i.template_id in {150021,2500009,18041314}},{150021:16,2500009:96,18041314:40})
            session,mall=self.cold(fixture,session,mall)
            recovered=Market(mall,market_nonce,session.market.emit,catalog=session.market.catalog,role=fixture.role);recovered.opened.add(4065)
            gifts=Gifts(mall,fixture.role,gift_nonce,session.gifts.emit,catalog=session.gifts.catalog)
            before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertEqual(market_fixture.error(recovered.handle_request(0x37DE,purchase)),0);self.unchanged(mall,before,saved)
            for raw in openings:
                self.assertEqual(prior.result(gifts.handle_request(0x3E80,raw)),0);self.unchanged(mall,before,saved)
            with patch.object(session.cultivation,'nonce',cv_nonce),patch('canpian_random_policy.Draw.__call__',side_effect=AssertionError('cold successful receipt must not draw')):
                for raw in requests:
                    self.assertEqual(error(session.handle_request(0x4368,raw)),0);self.unchanged(mall,before,saved)
            session.close()

    def test_actual_purchased_three_materials_short_silver_wrong_position_locked_slot_and_same_request(self):
        fixture,session,mall,_,_=self.make_fixture(0,2,3)
        for position,(_,money) in enumerate(QUALITIES):
            material=next(i for i in mall.store.state.items if i.template_id==450031001)
            before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
            for body in (struct.pack('>iiiii',position,1,1,material.position,1),struct.pack('>iiiii',position,0,1,31,1),struct.pack('>iiiii',position,0,1,material.position,2)):
                self.assertLess(error(session.handle_request(0x4368,self.packet(fixture,0x4368,body))),0);self.unchanged(mall,before,saved)
            state=deepcopy(before);state.wallets['bound_silver']=money-1;mall.store._commit(state);mall._restore()
            raw=self.packet(fixture,0x4368,struct.pack('>iiiii',position,0,1,material.position,1))
            before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertLess(error(session.handle_request(0x4368,raw)),0);self.unchanged(mall,before,saved)
            state=deepcopy(before);state.wallets['bound_silver']=money;mall.store._commit(state);mall._restore()
            self.reset(fixture,session,mall,position,failure=True,raw=raw)
            self.assertEqual(mall.store.state.wallets['bound_silver'],0)
            session,mall=self.cold(fixture,session,mall)
        self.assertFalse(any(i.template_id==450031001 for i in mall.store.state.items));session.close()
