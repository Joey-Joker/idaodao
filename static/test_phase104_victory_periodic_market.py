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
import child_adoption
import child_care
import child_protocol as child_wire
from gm_core import execute
from money_protocol import build_money_sync
import native_market
from native_market import Market
from native_items import NormalItem
from native_purchase_store import Offer, PurchaseError
from mall_period_policy import LOCAL_TIME
from weekly_calendar_events import record as weekly_record
from static import test_native_market as market_fixture
from static import test_phase58_growth_bundles as growth
from static import test_phase66_lianwu_bundles as lianwu
from static import test_phase73_child_golden_bundles as children
from static import test_phase79_ordinary_langwen_bundles as langwen
from static import test_phase103_xiaoye_renown_bundle as previous
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
PROOF = OUT/'phase104_victory_periodic_market_candidate_proof_20261202.json'
RULES = {8523:(1083001,20,50,90,3),24060:(150261,50,5,0,3),24061:(1083004,600,4,0,4),24063:(20251037,200,15,80,3)}


def purchase(case, market, raw, shelf, count=1, *, failure=False, dispatch=None):
    mall = market.mall
    if dispatch is None: dispatch=market.handle_request
    before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
    offer,_ = market.quote(market.catalog['shelves'][str(shelf)])
    expected = deepcopy(before)
    expected.wallets['native_money_6'] -= offer.unit_price*count
    mall.store._deliver(expected,offer,count)
    expected.receipts['market:'+market.nonce+':'+sha256(raw).hexdigest()] = dict(lines=[dict(asdict(offer),quantity=count)])
    if market.role is not None: weekly_record(expected,7094,1,market.role['level'],mall.store.wall_clock())
    record_changes(before,expected,mall.store)
    wire = bytearray(mall.money());struct.pack_into('>Q',wire,20+6*8,expected.wallets['native_money_6'])
    if failure:
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase104 purchase save')) as failed:
            with case.assertRaises(OSError): dispatch(0x37DE,raw)
        case.assertTrue(failed.called);case.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
    replies = dispatch(0x37DE,raw)
    case.assertEqual(market_fixture.error(replies),0)
    case.assertEqual(mall.store.state,expected);case.assertIn(bytes(wire),replies)
    limits=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x37DD and p[12]==7)
    rows=[dict(zip(('shelf_id','bought','refresh','last_refresh','stock'),struct.unpack_from('>iIiii',limits,17+20*i))) for i in range(struct.unpack_from('>i',limits,13)[0])]
    case.assertTrue(all(r in rows for r in market.limit_rows()))
    after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
    case.assertEqual(market_fixture.error(dispatch(0x37DE,raw)),0)
    case.assertEqual((mall.store.state,mall.store.path.read_bytes()),(after,saved))
    return raw


class VictoryMarketTests(unittest.TestCase):
    setUpClass = classmethod(market_fixture.MarketTests.setUpClass.__func__)
    tearDown = market_fixture.MarketTests.tearDown
    open = market_fixture.MarketTests.open
    buy = market_fixture.MarketTests.buy

    def setUp(self):
        market_fixture.MarketTests.setUp(self)
        self.wall = [1796011200.]
        self.mall.store.wall_clock = lambda:self.wall[0]
        self.market.role = dict(level=150)
        state = deepcopy(self.mall.store.state);state.items=[];state.wallets['native_money_6']=50000
        self.mall.store._commit(state);self.mall._restore()
        self.mall.money_template = build_money_sync(self.mall.actor,range(1000,1038),negative=range(38),
            weekly=[(i,i+1,i+2,i+3,i+4,i+5) for i in range(38)],accumulated=[(i,i+6,0,i+7,0) for i in range(38)])

    def test_four_original_fixed_periodic_rows_old_quotes_and_remaining_guards_preserved(self):
        proof = json.loads(PROOF.read_bytes())
        self.assertEqual({sid:native_market.VICTORY_RULES[sid] for sid in RULES},RULES)
        for shelf,rule in RULES.items():
            row = self.catalog['shelves'][str(shelf)];self.assertEqual(row,proof['original_shelves'][str(shelf)])
            offer,_ = self.market.quote(row)
            self.assertEqual((offer.template_id,offer.unit_price,offer.purchase_limit,offer.currency,offer.flags),(rule[0],rule[1],rule[2],'native_money_6',1))
        with patch.object(native_market,'VICTORY_RULES',{}):
            old = Market(self.mall,'before-phase104',lambda *a,**k:None,catalog=self.catalog)
        self.assertEqual(set(self.market.offers)-set(old.offers),set(RULES)|{11258,11259,11277,11278,11104})
        for shelf,offer in old.offers.items():self.assertEqual(self.market.quote(self.market.catalog['shelves'][str(shelf)])[0],offer,shelf)
        pending=set(map(int,proof['deferred_shelves']))-{11258,11259,11277,11278,11104}
        self.assertEqual(len(pending),4);self.assertTrue(pending<=set(self.market.rejected))

    def test_all_four_exact_limits_full38_wire_same_period_retry_and_cold_quota(self):
        self.open(4065)
        for shelf,rule in RULES.items():
            raw = market_fixture.req(2,0,4065,shelf,rule[2],sequence=shelf)
            purchase(self,self.market,raw,shelf,rule[2],failure=True)
            self.assertEqual(next(r for r in self.market.limit_rows() if r['shelf_id']==shelf)['bought'],rule[2])
            before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
            self.assertLess(market_fixture.error(self.buy(4065,shelf,sequence=shelf+1)),0)
            self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
            self.base.make();cold=self.base.mall;cold.store.wall_clock=lambda:self.wall[0]
            recovered=Market(cold,self.market.nonce,lambda *a,**k:None,catalog=self.catalog,role=dict(level=150))
            recovered.handle_request(0x37DE,market_fixture.group([4065]))
            self.assertEqual(recovered.limit_rows(),self.market.limit_rows())
            self.assertEqual(market_fixture.error(recovered.handle_request(0x37DE,raw)),0)
            self.assertEqual(cold.store.state,before);self.assertEqual(cold.store.path.read_bytes(),saved)
        self.assertTrue(all((i.flags,i.expire_time,i.expire_duration)==(1,0,0) for i in self.mall.store.state.items))

    def test_natural_week_and_month_exact00_01_old_receipts_retained_and_new_window(self):
        for shelf,when in ((24060,(2026,11,30,0,0,59)),(24061,(2026,12,1,0,0,59))):
            self.wall[0]=datetime(*when,tzinfo=LOCAL_TIME).timestamp();self.market.opened.add(4065)
            quota=RULES[shelf][2];raw=market_fixture.req(2,0,4065,shelf,quota,sequence=shelf)
            purchase(self,self.market,raw,shelf,quota)
            row=next(r for r in self.market.limit_rows() if r['shelf_id']==shelf)
            self.assertEqual((row['bought'],row['refresh']),(quota,int(self.wall[0])+1))
            old_receipts=deepcopy(self.mall.store.state.receipts)
            self.wall[0]+=1
            self.assertEqual(next(r for r in self.market.limit_rows() if r['shelf_id']==shelf)['bought'],0)
            before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
            self.assertEqual(market_fixture.error(self.market.handle_request(0x37DE,raw)),0)
            self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
            fresh=market_fixture.req(2,0,4065,shelf,quota,sequence=shelf+1)
            purchase(self,self.market,fresh,shelf,quota)
            self.assertTrue(all(self.mall.store.state.receipts[k]==v for k,v in old_receipts.items()))
            self.assertEqual(next(r for r in self.market.limit_rows() if r['shelf_id']==shelf)['bought'],quota)

    def test_original89_90_and79_80_levels_no_role_reject_without_consuming_then_same_bytes_success(self):
        self.open(4065)
        for shelf,minimum in ((8523,90),(24063,80)):
            raw=market_fixture.req(2,0,4065,shelf,1,sequence=shelf)
            before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
            for role in (None,dict(level=minimum-1)):
                self.market.role=role
                self.assertLess(market_fixture.error(self.market.handle_request(0x37DE,raw)),0)
                self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
            self.market.role=dict(level=minimum);purchase(self,self.market,raw,shelf)

    def test_all_four_short_wallet_full_bag_free_one_same_bytes_retry_and_atomic_io(self):
        base=deepcopy(self.mall.store.state);self.open(4065)
        for shelf,(tid,price,*_) in RULES.items():
            state=deepcopy(base);state.wallets['native_money_6']=price-1
            self.mall.store._commit(state);self.mall._restore()
            raw=market_fixture.req(2,0,4065,shelf,1,sequence=shelf)
            before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
            self.assertLess(market_fixture.error(self.market.handle_request(0x37DE,raw)),0)
            self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
            state=deepcopy(before);state.wallets['native_money_6']=price
            state.items=[NormalItem(2002018,5000+p,9999,p) for p in range(state.bag_slots)]
            self.mall.store._commit(state);self.mall._restore()
            before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
            self.assertLess(market_fixture.error(self.market.handle_request(0x37DE,raw)),0)
            self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
            state=deepcopy(before);state.items.pop();self.mall.store._commit(state);self.mall._restore()
            purchase(self,self.market,raw,shelf,failure=True)
            self.assertEqual(self.mall.store.state.wallets['native_money_6'],0)
            self.assertEqual(next(i for i in self.mall.store.state.items if i.template_id==tid).position,state.bag_slots-1)

    def test_original_metadata_guards_and_stale_second_store_do_not_overwrite_quota_or_balance(self):
        for shelf in RULES:
            row=self.catalog['shelves'][str(shelf)]
            for field,value in (('buy_condition','return true'),('refresh_parameter','1-00:00'),('personal_limit',999),('personal_inventory_max',1),('bound',0)):
                changed=deepcopy(row);changed['source'][field]=value
                with self.assertRaises(PurchaseError):self.market.quote(changed)
        self.open(4065);before=deepcopy(self.mall.store.state)
        self.base.make();current=self.base.mall;state=deepcopy(current.store.state);state.wallets['native_money_6']-=1
        current.store._commit(state);saved=current.store.path.read_bytes()
        self.assertLess(market_fixture.error(self.buy(4065,24060,sequence=9000)),0)
        self.assertEqual(self.mall.store.state,before);self.assertEqual(current.store.path.read_bytes(),saved)
        self.assertEqual(current.store.state,state)


class VictoryConsumerSessions(unittest.TestCase):
    enter=previous.XiaoyeSessions.enter
    cold=previous.XiaoyeSessions.cold
    unchanged=previous.XiaoyeSessions.unchanged
    packet=previous.XiaoyeSessions.packet
    advance=previous.XiaoyeSessions.advance
    skill_raw=children.ChildGoldenBundleSessions.skill_raw
    skill_error=children.ChildGoldenBundleSessions.skill_error
    exchange=lianwu.LianwuBundleSessions.exchange
    exchange_request=lianwu.LianwuBundleSessions.exchange_request
    ack=lianwu.LianwuBundleSessions.ack
    body=langwen.OrdinaryLangwenSessions.body
    operate=langwen.OrdinaryLangwenSessions.operate
    transact=langwen.OrdinaryLangwenSessions.transact
    unlock=langwen.OrdinaryLangwenSessions.unlock
    gold_batch=langwen.OrdinaryLangwenSessions.gold_batch

    @classmethod
    def setUpClass(cls):cls.baseline=json.loads(PROOF.read_bytes())

    def make_fixture(self):
        fixture,session,mall,_=growth.GrowthBundleSessionTests.make_fixture(self)
        execute(mall,dict(action='grant',template_id=6333,count=1,bound=1),'104'*10+'00')
        self.advance(fixture);fixture.use(session,mall,6333)
        state=deepcopy(mall.store.state)
        owner=child_adoption.new_child(dict(name='胜负令消费验收',nickname='师兄',trend=3,powers=[6,9]),slot=1,rid=0x100000020104,now=int(fixture.wall[0]),career=5)
        state.children['children']=[owner];child_care.settle(state.children,int(fixture.wall[0]))
        state.children['skills'].update(entries=[[20101,0,0],[30220,14,0]],collect_value=100)
        state.wallets['native_money_6']=0
        _,state.powers=session.prepare_identity_profile(state)
        mall.store._commit(state);mall._restore();session.close();session,mall=self.enter(fixture)
        self.assertFalse(any(i.template_id in {r[0] for r in RULES.values()} for i in mall.store.state.items))
        return fixture,session,mall,deepcopy(mall.store.state)

    def source(self,fixture,session,mall,flags,count=5):
        execute(mall,dict(action='grant',template_id=1001801,count=count,bound=flags),f'{104000+flags:032x}')
        for _ in range(count):
            self.advance(fixture);fixture.use(session,mall,1001801)
        self.assertEqual(mall.store.state.wallets['native_money_6'],500*count)

    def buy_real(self,fixture,session,mall,shelf,count=1,*,failure=False):
        session.market.opened.add(4065)
        raw=self.packet(fixture,0x37DE,struct.pack('>BQIiI',2,0,4065,shelf,count))
        return purchase(self,session.market,raw,shelf,count,failure=failure,dispatch=session.handle_request)

    def child(self,fixture,session,mall,skill,*,failure=False,raw=None):
        mid,raw=self.skill_raw(fixture,skill) if raw is None else raw
        before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes();expected=deepcopy(before)
        tid,cost=(1083004,0) if skill==30220 else (1083001,5000)
        item=next(i for i in expected.items if i.template_id==tid);expected.items.remove(item)
        if item.count>1:expected.items.append(replace(item,count=item.count-1))
        entry=next(r for r in expected.children['skills']['entries'] if r[0]==skill);entry[2 if skill==30220 else 1]=1
        expected.wallets['silver']-=cost
        offer=Offer(f'child.skill.{"break" if skill==30220 else "upgrade"}.{skill}',tid,1,'silver',cost,min(mall.store.policies[tid].allowed_flags))
        expected.receipts['child.skill.'+sha256(raw).hexdigest()]=dict(lines=[dict(asdict(offer),quantity=1)])
        record_changes(before,expected,mall.store)
        if failure:
            with patch('native_children.randbelow',return_value=0):
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase104 child save')) as failed:
                    self.assertLess(self.skill_error(session.handle_request(mid,raw),mid),0)
            self.assertTrue(failed.called);self.unchanged(mall,before,saved)
        with patch('native_children.randbelow',return_value=0):self.assertEqual(self.skill_error(session.handle_request(mid,raw),mid),0)
        self.assertEqual(mall.store.state,expected)
        after,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
        with patch('native_children.randbelow',side_effect=AssertionError('成功重放不得再次抽取')):
            self.assertEqual(self.skill_error(session.handle_request(mid,raw),mid),0)
        self.unchanged(mall,after,saved);return mid,raw

    def test_both_source_flags_actual_four_purchases_all_consumers_io_replay_full_cold_and_old_market_nonce(self):
        for flags in (0,1):
            fixture,session,mall,base=self.make_fixture();self.source(fixture,session,mall,flags)
            nonce=session.market.nonce;buys=[]
            for shelf,count in ((8523,1),(24060,5),(24061,1),(24063,2)):
                buys.append((shelf,self.buy_real(fixture,session,mall,shelf,count,failure=bool(flags))))
            self.assertEqual(mall.store.state.wallets['native_money_6'],1230)
            child_history=[self.child(fixture,session,mall,20101,failure=bool(flags)),self.child(fixture,session,mall,30220,failure=bool(flags))]
            position=next(int(p) for p,r in mall.store.state.cultivation['xinfa']['bag'].items() if r['id']==516)
            page=next(i for i in mall.store.state.items if i.template_id==150261)
            raw=self.exchange_request(fixture,position=position,item_id=150261,items=[(page.position,5)])
            before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase104 actual lianwu save')) as failed:
                replies=session.handle_request(0x459F,raw)
            self.assertTrue(failed.called);self.unchanged(mall,before,saved)
            self.exchange(fixture,session,mall,position=position,raw=raw)
            self.assertEqual(mall.store.state.cultivation['xinfa']['bag'][str(position)]['peiyang_value'],5)
            for index,tid in enumerate((432130101,432230101)):
                self.advance(fixture);box=next(i for i in mall.store.state.items if i.template_id==20251037)
                fixture.tick+=1;use=request(actor=fixture.actor,tick=fixture.tick,slot=box.position,batch=1,indices=(index,),amounts=(1,))
                before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase104 actual gold selection')) as failed:
                    self.assertLess(result(session.handle_request(0x3E80,use)),0)
                self.assertTrue(failed.called);self.unchanged(mall,before,saved)
                self.assertEqual(result(session.handle_request(0x3E80,use)),0)
                self.gold_batch(fixture,session,mall,tid,targets=self.baseline['original_langwen'][str(tid)]['allowed_first_sockets'][:1],failure=bool(flags))
            self.assertFalse(any(i.template_id in {r[0] for r in RULES.values()}|{432130101,432230101} for i in mall.store.state.items))
            self.assertEqual(mall.store.state.wallets['silver'],base.wallets['silver']-5000)
            self.assertEqual({i.template_id:i.count for i in mall.store.state.items if i.template_id in {150021,2500009,18041314}},{150021:10,2500009:60,18041314:25})
            session,mall=self.cold(fixture,session,mall)
            recovered=Market(mall,nonce,session.market.emit,catalog=session.market.catalog,role=fixture.role);recovered.opened.add(4065)
            before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
            for shelf,raw in buys:
                self.assertEqual(market_fixture.error(recovered.handle_request(0x37DE,raw)),0);self.unchanged(mall,before,saved)
            for mid,raw in child_history:
                with patch('native_children.randbelow',side_effect=AssertionError('冷重放不得抽取')):self.assertEqual(self.skill_error(session.handle_request(mid,raw),mid),0)
                self.unchanged(mall,before,saved)
            session.close()

    def test_actual_purchased_blue_missing_skill_short_silver_and_original_request_retry(self):
        fixture,session,mall,_=self.make_fixture();self.source(fixture,session,mall,1,count=1)
        self.buy_real(fixture,session,mall,8523);original=deepcopy(mall.store.state)
        mid,raw=self.skill_raw(fixture,20101)
        for kind in ('skill','silver'):
            state=deepcopy(original)
            if kind=='skill':state.children['skills']['entries']=[r for r in state.children['skills']['entries'] if r[0]!=20101]
            else:state.wallets.update(silver=4999,bound_silver=0)
            mall.store._commit(state);mall._restore();before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertLess(self.skill_error(session.handle_request(mid,raw),mid),0);self.unchanged(mall,before,saved)
        mall.store._commit(deepcopy(original));mall._restore();self.child(fixture,session,mall,20101,failure=True,raw=(mid,raw))
        session,mall=self.cold(fixture,session,mall);session.close()
