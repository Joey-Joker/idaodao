from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import asdict, replace
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from achievement_events import record_changes
from gm_core import execute
from mall_period_policy import LOCAL_TIME
from native_gifts import Gifts
from native_longzhu import normalize
import native_market
from native_market import Market
from native_items import NormalItem
from native_purchase_store import PurchaseError
from native_system_chat import build_system_chat
from weekly_calendar_events import record as weekly_record
from static import test_native_market as market_fixture
from static import test_phase104_victory_periodic_market as prior
from static import test_phase99_affix_fashion_bundles as consumers
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
PROOF=OUT/'phase105_victory_tiered_growth_candidate_proof_20261202.json'
RULES={11258:(10701030,55,'琢磨最低55级以上才能购买'),11259:(10701028,0,''),11277:(10701031,60,'琢磨最低60级以上才能购买'),11278:(10701032,60,'琢磨最低65级以上才能购买')}
TIERS=((200,5),(400,10),(600,20),(2000,40))


def allocation(bought,count):
    counts=Counter(next(i for i,(end,_) in enumerate(TIERS) if index<end) for index in range(bought,bought+count))
    return [(i,quantity,TIERS[i][1]) for i,quantity in sorted(counts.items())]


def buy(case,market,raw,shelf,count,*,failure=False,dispatch=None):
    if dispatch is None:dispatch=market.handle_request
    mall=market.mall;before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
    offer,_=market.quote(market.catalog['shelves'][str(shelf)])
    bought=sum(line['quantity'] for receipt in before.receipts.values() for line in mall.store._receipt_lines(receipt)
               if line['product_id'].partition('.tier.')[0]==offer.product_id)
    lines=[];expected=deepcopy(before)
    for tier,quantity,price in allocation(bought,count):
        previous=TIERS[tier-1][0] if tier else 0
        priced=replace(offer,product_id=offer.product_id+'.tier.'+str(tier+1),unit_price=price,purchase_limit=TIERS[tier][0]-previous)
        lines.append(dict(asdict(priced),quantity=quantity));expected.wallets['native_money_6']-=price*quantity
        mall.store._deliver(expected,priced,quantity)
    expected.receipts['market:'+market.nonce+':'+sha256(raw).hexdigest()]=dict(lines=lines)
    if market.role is not None:weekly_record(expected,7094,1,market.role['level'],mall.store.wall_clock())
    record_changes(before,expected,mall.store)
    wire=bytearray(mall.money());struct.pack_into('>Q',wire,20+6*8,expected.wallets['native_money_6'])
    if failure:
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase105 tier cart save')) as failed:
            with case.assertRaises(OSError):dispatch(0x37DE,raw)
        case.assertTrue(failed.called);case.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
    replies=dispatch(0x37DE,raw);case.assertEqual(market_fixture.error(replies),0)
    case.assertEqual(mall.store.state,expected);case.assertIn(bytes(wire),replies)
    limits=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x37DD and p[12]==7)
    rows=list(struct.iter_unpack('>iIiii',limits[17:]));case.assertEqual(len(rows),struct.unpack_from('>i',limits,13)[0])
    row=next(r for r in market.limit_rows() if r['shelf_id']==shelf)
    case.assertIn((shelf,bought+count,row['refresh'],0,0),rows)
    after,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
    case.assertEqual(market_fixture.error(dispatch(0x37DE,raw)),0)
    case.assertEqual((mall.store.state,mall.store.path.read_bytes()),(after,saved))
    return raw


class TieredMarketTests(unittest.TestCase):
    setUpClass=classmethod(prior.VictoryMarketTests.setUpClass.__func__)
    tearDown=prior.VictoryMarketTests.tearDown
    open=prior.VictoryMarketTests.open
    purchase=prior.VictoryMarketTests.buy

    def setUp(self):
        prior.VictoryMarketTests.setUp(self)
        self.market.role=dict(level=150,career=5)
        state=deepcopy(self.mall.store.state)
        state.cultivation['longzhu']=normalize(state.cultivation['longzhu'],5)
        for row in state.cultivation['longzhu']['slots']:row['zhuomo_level']=60
        self.mall.store._commit(state);self.mall._restore();self.market.opened.add(4065)

    def test_original14343_rows66_fields_four_tiers_and_old_voucher_prices_and_other_quotes(self):
        proof=json.loads(PROOF.read_bytes())
        self.assertEqual((proof['table_records'],proof['table_fields']),(14343,66))
        self.assertEqual(native_market.VICTORY_ZHUOMO,{shelf:rule[1:] for shelf,rule in RULES.items()})
        self.assertEqual(set(native_market.MARKET_TIERS)-set(native_market.VOUCHER_TIERS),set(RULES))
        for shelf,rule in RULES.items():
            row=proof['original_shop_records'][str(shelf)]['row']
            self.assertEqual((row['nPersonalLimitLevelArray'],row['nPrice1Param1Array']),([200,400,600,2000],[5,10,20,40]))
            self.assertEqual(native_market.MARKET_TIERS[shelf],TIERS)
            self.assertEqual(self.catalog['shelves'][str(shelf)],proof['original_shelves'][str(shelf)])
            self.assertIn(shelf,{s.shelf_id for s in self.market.stocks(4065)})
        for key,v in proof['original_voucher_tier_calibration'].items():
            self.assertEqual(native_market.VOUCHER_TIERS[int(key)],tuple(zip(v['row']['nPersonalLimitLevelArray'],v['row']['nPrice1Param1Array'])))
        fixed={k:v for k,v in native_market.VICTORY_RULES.items() if k not in RULES}
        with patch.object(native_market,'VICTORY_RULES',fixed):
            old=Market(self.mall,'before-phase105',lambda *a,**k:None,catalog=self.catalog)
        self.assertEqual(set(self.market.offers)-set(old.offers),set(RULES))
        for shelf,offer in old.offers.items():self.assertEqual(self.market.quote(self.market.catalog['shelves'][str(shelf)])[0],offer,shelf)
        self.assertTrue({11106,11107,11108,24062}<=set(self.market.rejected))

    def test_all2000_single_positions_and_every_crossed_boundary_match_independent_unit_oracle(self):
        for shelf in RULES:
            offer,_=self.market.quote(self.catalog['shelves'][str(shelf)])
            with patch.object(self.market,'_bought') as counts:
                for bought in range(2000):
                    counts.return_value={shelf:bought}
                    for count in {1,min(31,2000-bought)}:
                        entries=self.market._order(shelf,offer,count)
                        self.assertEqual([(int(o.product_id.rsplit('.',1)[1])-1,q,o.unit_price) for o,q in entries],allocation(bought,count))
                        self.assertEqual(sum(q for _,q in entries),count)
                counts.return_value={shelf:0};self.assertEqual(sum(o.unit_price*q for o,q in self.market._order(shelf,offer,2000)),63000)
                counts.return_value={shelf:1999}
                with self.assertRaises(PurchaseError):self.market._order(shelf,offer,2)

    def test_all_four_original63000_total_cap2000_two_funding_windows_io_hot_and_full_cold_replay(self):
        base=deepcopy(self.mall.store.state)
        for shelf,(tid,*_) in RULES.items():
            self.mall.store._commit(deepcopy(base));self.mall._restore()
            before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
            self.assertLess(market_fixture.error(self.purchase(4065,shelf,2000,sequence=shelf)),0)
            self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
            requests=[]
            for index,count in enumerate((600,1000,400)):
                if index==2:
                    state=deepcopy(self.mall.store.state);state.wallets['native_money_6']=50000
                    self.mall.store._commit(state);self.mall._restore()
                raw=market_fixture.req(2,0,4065,shelf,count,sequence=shelf+index)
                requests.append(buy(self,self.market,raw,shelf,count,failure=True))
            item,=[i for i in self.mall.store.state.items if i.template_id==tid]
            self.assertEqual((item.count,item.flags,item.expire_time,item.expire_duration),(2000,1,0,0))
            before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
            self.assertLess(market_fixture.error(self.purchase(4065,shelf,1,sequence=shelf+9)),0)
            self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
            self.base.make();cold=self.base.mall;cold.store.wall_clock=lambda:self.wall[0]
            restored=Market(cold,self.market.nonce,lambda *a,**k:None,catalog=self.catalog,role=self.market.role);restored.opened.add(4065)
            self.assertEqual(cold.store.state,before)
            for raw in requests:
                self.assertEqual(market_fixture.error(restored.handle_request(0x37DE,raw)),0)
                self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(before,saved))

    def test_each_of13_slots_is_a_real_minimum_and_original60_predicate65_notice_is_preserved(self):
        base=deepcopy(self.mall.store.state)
        for shelf,(tid,minimum,notice) in RULES.items():
            if not minimum:continue
            raw=market_fixture.req(2,0,4065,shelf,1,sequence=shelf)
            for slot in range(13):
                state=deepcopy(base)
                for row in state.cultivation['longzhu']['slots']:row['zhuomo_level']=minimum+1
                state.cultivation['longzhu']['slots'][slot]['zhuomo_level']=minimum-1
                self.mall.store._commit(state);self.mall._restore();before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
                replies=self.market.handle_request(0x37DE,raw)
                self.assertLess(market_fixture.error(replies),0);self.assertIn(build_system_chat(notice,server_time=int(self.wall[0])),replies)
                self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
            state=deepcopy(base)
            for row in state.cultivation['longzhu']['slots']:row['zhuomo_level']=minimum
            self.mall.store._commit(state);self.mall._restore();before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
            self.market.role=None
            self.assertLess(market_fixture.error(self.market.handle_request(0x37DE,raw)),0)
            self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
            self.market.role=dict(level=150,career=5);buy(self,self.market,raw,shelf,1)

    def test_complete_cross_tier_price_short_one_full_bag_free_one_and_same_bytes_io_retry(self):
        base=deepcopy(self.mall.store.state)
        for shelf,(tid,*_) in RULES.items():
            state=deepcopy(base);state.wallets['native_money_6']=1009
            self.mall.store._commit(state);self.mall._restore()
            raw=market_fixture.req(2,0,4065,shelf,201,sequence=shelf)
            before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
            self.assertLess(market_fixture.error(self.market.handle_request(0x37DE,raw)),0)
            self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
            state=deepcopy(before);state.wallets['native_money_6']=1010
            state.items=[NormalItem(2002018,7000+p,9999,p) for p in range(state.bag_slots)]
            self.mall.store._commit(state);self.mall._restore();before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
            self.assertLess(market_fixture.error(self.market.handle_request(0x37DE,raw)),0)
            self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
            state=deepcopy(before);state.items.pop();self.mall.store._commit(state);self.mall._restore()
            buy(self,self.market,raw,shelf,201,failure=True)
            item=next(i for i in self.mall.store.state.items if i.template_id==tid)
            self.assertEqual((item.count,item.position,self.mall.store.state.wallets['native_money_6']),(201,state.bag_slots-1,0))

    def test_concurrent_orders_at_each200_400_600_boundary_share_one_authoritative_counter(self):
        base=deepcopy(self.mall.store.state)
        for shelf in RULES:
            for boundary,prices in ((200,(5,10)),(400,(10,20)),(600,(20,40))):
                self.mall.store._commit(deepcopy(base));self.mall._restore()
                raw=market_fixture.req(2,0,4065,shelf,boundary-1,sequence=1)
                buy(self,self.market,raw,shelf,boundary-1)
                previous=self.mall.store.state.wallets['native_money_6']
                with ThreadPoolExecutor(max_workers=2) as executor:
                    jobs=[executor.submit(self.purchase,4065,shelf,1,sequence) for sequence in (100,101)]
                    self.assertEqual([market_fixture.error(job.result()) for job in jobs],[0,0])
                self.assertEqual(self.mall.store.state.wallets['native_money_6'],previous-sum(prices))
                self.assertEqual(next(r['bought'] for r in self.market.limit_rows() if r['shelf_id']==shelf),boundary+1)

    def test_exact_monday00_01_keeps_old_receipt_and_resets_all_four_tier_price_counters(self):
        self.wall[0]=datetime(2026,11,30,0,0,59,tzinfo=LOCAL_TIME).timestamp()
        for shelf in RULES:
            raw=market_fixture.req(2,0,4065,shelf,600,sequence=shelf)
            buy(self,self.market,raw,shelf,600)
        self.wall[0]+=1
        for shelf in RULES:
            self.assertEqual(next(r['bought'] for r in self.market.limit_rows() if r['shelf_id']==shelf),0)
            before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
            raw=market_fixture.req(2,0,4065,shelf,600,sequence=shelf)
            self.assertEqual(market_fixture.error(self.market.handle_request(0x37DE,raw)),0)
            self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
            buy(self,self.market,market_fixture.req(2,0,4065,shelf,201,sequence=shelf+1),shelf,201)


class TieredGrowthSessions(unittest.TestCase):
    enter=prior.VictoryConsumerSessions.enter
    cold=prior.VictoryConsumerSessions.cold
    unchanged=prior.VictoryConsumerSessions.unchanged
    packet=prior.VictoryConsumerSessions.packet
    advance=prior.VictoryConsumerSessions.advance
    material=consumers.AffixFashionSessions.material

    def test_both_source_flags_actual60_parents_all_four601_purchases_two_growth_consumers_and_full_cold(self):
        for flags in (0,1):
            fixture,session,mall,_=prior.growth.GrowthBundleSessionTests.make_fixture(self)
            execute(mall,dict(action='grant',template_id=1001801,count=60,bound=flags),f'{105000+flags:032x}')
            nonce=session.market.nonce;gift_nonce=session.gifts.nonce;opening=[]
            for _ in range(60):
                self.advance(fixture);opening.append(fixture.use(session,mall,1001801))
            self.assertEqual(mall.store.state.wallets['native_money_6'],30000)
            market_requests=[]
            for shelf in (11259,11258,11277,11278):
                tid,minimum,_=RULES[shelf]
                if minimum:
                    state=deepcopy(mall.store.state)
                    for row in state.cultivation['longzhu']['slots']:row.update(zhuomo_level=minimum,zhuomo_exp=0)
                    _,state.powers=session.prepare_identity_profile(state)
                    mall.store._commit(state);mall._restore()
                session.market.opened.add(4065)
                for count in (199,2,198,2,198,2):
                    raw=self.packet(fixture,0x37DE,struct.pack('>BQIiI',2,0,4065,shelf,count))
                    market_requests.append(buy(self,session.market,raw,shelf,count,failure=bool(flags),dispatch=session.handle_request))
                self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==tid),601)
                for action in ('jinggong','zhuomo'):
                    self.advance(fixture);item=next(i for i in mall.store.state.items if i.template_id==tid)
                    self.material(fixture,session,mall,item,action,1,failure=bool(flags))
                self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==tid),599)
            self.assertEqual(mall.store.state.wallets['native_money_6'],1840)
            self.assertEqual({i.template_id:i.count for i in mall.store.state.items if i.template_id in {150021,2500009,18041314}},{150021:120,2500009:720,18041314:300})
            session,mall=self.cold(fixture,session,mall)
            recovered=Market(mall,nonce,session.market.emit,catalog=session.market.catalog,role=fixture.role);recovered.opened.add(4065)
            gifts=Gifts(mall,fixture.role,gift_nonce,session.gifts.emit,catalog=session.gifts.catalog)
            before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
            for raw in market_requests:
                self.assertEqual(market_fixture.error(recovered.handle_request(0x37DE,raw)),0);self.unchanged(mall,before,saved)
            for raw in opening:
                self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0);self.unchanged(mall,before,saved)
            session.close()
