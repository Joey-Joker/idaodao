from collections import Counter
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from achievement_events import record_changes
from gift_catalog import load_catalog
from gm_core import execute
from money_protocol import build_money_sync
from native_gifts import Gifts
from native_items import NormalItem, EquipmentItem, build_used
from native_mall_catalog import MallCatalog
from native_market import Market
from native_purchase_store import Offer
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion
from role_appearance_protocol import encode_avatar, decode_avatar
import native_market
from static import test_phase58_growth_bundles as growth
from static import test_phase99_affix_fashion_bundles as previous
from static import test_phase102_renown_items as renown
from static import test_native_market as market_fixture
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT/'phase103_xiaoye_renown_bundle_baseline_20261202.json'
BOX, SELECT, FAME, PILL = 1001801, 18041314, 2500009, 150021
MATERIALS = (1080104,1080204,1080304,1080404,1080504)


class XiaoyeRules(unittest.TestCase):
    setUp = previous.AffixFashionRules.setUp
    connect = previous.AffixFashionRules.connect
    test_source_failed_saves_same_bytes_retry = previous.AffixFashionRules.test_both_source_failed_saves_same_bytes_retry
    test_original_level_batch_bag_slots_and_exact200ms = previous.AffixFashionRules.test_source_levels_single_bag_slots_exact200ms
    test_source_and_direct_reward_lifetimes_strict_scripts = previous.AffixFashionRules.test_strict_scripts_all_nine_source_reward_lifetimes

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules,cls.mall_catalog = load_catalog(),MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_exact_one_addition_all3821_previous_rules_and_original_selection_and_five_costs(self):
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3822,2631))
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),{str(BOX)})
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-{str(BOX)})
        self.assertEqual(self.rules['items'][str(BOX)],self.baseline['expected_rules'][str(BOX)])
        self.assertEqual(self.rules['items'][str(SELECT)],self.baseline['original_selection'])
        for key,value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        self.assertEqual(tuple(c['grants'][0]['template_id'] for c in self.rules['items'][str(SELECT)]['choices']),MATERIALS)
        for tid in MATERIALS:
            plan = self.baseline['original_shenbing_plans'][str(tid)]['plan']
            self.assertEqual(plan['materials'],[dict(template_id=tid,count=1),dict(template_id=1082001,count=20)])
            self.assertEqual(plan['costs'],dict(silver_total=200000,shenbing_soul=0))

    def test_both_flags_default_single_full38_currency6_wire_replay_and_cold(self):
        for flags in (0,1):
            for batch in (0,1):
                label = f'{flags}-{batch}'
                mall,gifts,_ = self.connect(BOX,flags=flags,label=label)
                mall.money_template = build_money_sync(mall.actor,range(1000,1038),negative=range(38),
                    weekly=[(i,i+1,i+2,i+3,i+4,i+5) for i in range(38)],accumulated=[(i,i+6,0,i+7,0) for i in range(38)])
                before = deepcopy(mall.store.state); wire = bytearray(mall.money())
                raw = request(actor=mall.actor,batch=batch,indices=(),amounts=())
                replies = gifts.handle_request(0x3E80,raw)
                self.assertEqual(result(replies),0)
                self.assertEqual(Counter({i.template_id:i.count for i in mall.store.state.items}),Counter({PILL:2,FAME:12,SELECT:5}))
                self.assertTrue(all((i.flags,i.expire_time,i.expire_duration)==(1,0,0) for i in mall.store.state.items))
                expected = dict(before.wallets,native_money_6=before.wallets.get('native_money_6',0)+500)
                self.assertEqual(mall.store.state.wallets,expected)
                struct.pack_into('>Q',wire,20+6*8,expected['native_money_6']); self.assertIn(bytes(wire),replies)
                expected_state = deepcopy(before); expected_state.wallets = expected
                record_changes(before,expected_state,mall.store)
                self.assertEqual(expected_state.achievements['counters'],dict(before.achievements.get('counters',{}),**{'1763':before.achievements.get('counters',{}).get('1763',0)+500}))
                for field,value in vars(expected_state).items():
                    if field not in {'items','wallets','receipts','gift_ready_at','next_guid'}:
                        self.assertEqual(getattr(mall.store.state,field),value,field)
                after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
                self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(after,saved))
                cold,handler,_ = self.connect(BOX,flags=flags,label=label)
                after.items.sort(key=lambda i:i.position)
                self.assertEqual(cold.store.state,after)
                self.assertEqual(result(handler.handle_request(0x3E80,raw)),0); self.assertEqual(cold.store.path.read_bytes(),saved)

    def test_original50000_win_balance_exact_capacity_and_one_over(self):
        for extra in (0,1):
            mall,gifts,_ = self.connect(BOX,label=f'cap-{extra}')
            state = deepcopy(mall.store.state); state.wallets['native_money_6'] = 49500+extra
            mall.store._commit(state); mall._restore()
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            replies = gifts.handle_request(0x3E80,request(actor=mall.actor,indices=(),amounts=()))
            if extra:
                self.assertLess(result(replies),0); self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
            else:
                self.assertEqual(result(replies),0); self.assertEqual(mall.store.state.wallets['native_money_6'],50000)


class WinningMarket(unittest.TestCase):
    setUpClass = classmethod(market_fixture.MarketTests.setUpClass.__func__)
    setUp = market_fixture.MarketTests.setUp
    tearDown = market_fixture.MarketTests.tearDown
    open = market_fixture.MarketTests.open
    buy = market_fixture.MarketTests.buy

    def test_one_currency_mapping_adds_original_victory_shelves_and_preserves_remaining_guards(self):
        old = dict(native_market.CURRENCIES); del old[16]
        with patch.object(native_market,'CURRENCIES',old):
            previous_market = Market(self.mall,'before-cost16',lambda *a,**k:None,catalog=self.catalog)
        self.assertEqual(set(self.market.offers)-set(previous_market.offers),{46666,46667,8523,24060,24061,24063,11258,11259,11277,11278,11104})
        for key,value in previous_market.offers.items(): self.assertEqual(self.market.offers[key],value,key)
        shelves = {int(k) for k,v in self.catalog['shelves'].items() if any(c['money_type']==16 for c in v['costs'])}
        self.assertEqual(len(shelves),15)
        self.assertTrue((shelves-{46666,46667,8523,24060,24061,24063,11258,11259,11277,11278,11104})<=set(self.market.rejected))
        for shelf,tid in ((46667,8102218),(46666,8102219)):
            offer = self.market.offers[shelf]
            self.assertEqual((offer.template_id,offer.currency,offer.unit_price,offer.flags,offer.purchase_limit),(tid,'native_money_6',500,1,None))

    def test_both_shelves_short_wallet_full_bag_save_failure_same_bytes_retry38_wire_and_cold(self):
        base = deepcopy(self.mall.store.state)
        for shelf,tid in ((46667,8102218),(46666,8102219)):
            state = deepcopy(base); state.items = []; state.wallets['native_money_6'] = 499
            self.mall.store._commit(state); self.mall._restore(); self.open(4065)
            before,saved = deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
            self.assertLess(market_fixture.error(self.buy(4065,shelf,sequence=shelf)),0)
            self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
            state = deepcopy(before); state.wallets['native_money_6'] = 500
            state.items = [NormalItem(2002018,5000+p,9999,p) for p in range(32)]
            self.mall.store._commit(state); self.mall._restore()
            before,saved = deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
            self.assertLess(market_fixture.error(self.buy(4065,shelf,sequence=shelf)),0)
            self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
            state = deepcopy(before); state.items.pop()
            self.mall.store._commit(state); self.mall._restore()
            self.mall.money_template = build_money_sync(self.mall.actor,range(1000,1038),negative=range(38),weekly=[(i,i+1,i+2,i+3,i+4,i+5) for i in range(38)])
            before,saved = deepcopy(self.mall.store.state),self.mall.store.path.read_bytes(); wire = bytearray(self.mall.money())
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase103 market save')) as failed:
                with self.assertRaises(OSError): self.buy(4065,shelf,sequence=shelf)
            self.assertTrue(failed.called); self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(before,saved))
            replies = self.buy(4065,shelf,sequence=shelf)
            self.assertEqual(market_fixture.error(replies),0)
            self.assertEqual(self.mall.store.state.wallets,dict(before.wallets,native_money_6=0))
            item, = [i for i in self.mall.store.state.items if i.template_id==tid]
            self.assertIs(type(item),EquipmentItem); self.assertEqual((item.flags,item.position),(1,31))
            struct.pack_into('>Q',wire,20+6*8,0); self.assertIn(bytes(wire),replies)
            after,saved = deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
            self.assertEqual(market_fixture.error(self.buy(4065,shelf,sequence=shelf)),0)
            self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(after,saved))
            self.base.make(); cold = self.base.mall
            self.assertEqual(cold.store.state.wallets,after.wallets); self.assertEqual(cold.store.state.items,after.items)


class XiaoyeSessions(unittest.TestCase):
    packet = previous.AffixFashionSessions.packet
    cold = previous.AffixFashionSessions.cold
    unchanged = previous.AffixFashionSessions.unchanged
    advance = previous.AffixFashionSessions.advance
    fashion_action = previous.AffixFashionSessions.fashion_action
    shenbing = previous.AffixFashionSessions.shenbing
    spend = previous.AffixFashionSessions.spend
    raw = renown.RenownSessions.raw
    use_fame = renown.RenownSessions.use
    join = renown.RenownSessions.join

    def enter(self,fixture):
        session,mall = previous.AffixFashionSessions.enter(self,fixture)
        session.shenbing.wall_clock = lambda:fixture.wall[0]
        return session,mall

    def make_fixture(self):
        fixture,session,mall,_ = growth.GrowthBundleSessionTests.make_fixture(self)
        execute(mall,dict(action='grant',template_id=1082001,count=100,bound=1),'103'*10+'00')
        state = deepcopy(mall.store.state); state.wallets['native_money_6'] = 0
        state.shenbing['rows'] = {sid:dict(level=16,zhiliao={sid*100+1:dict(level=16,timestamp=0)},zhuhun=1) for sid in range(1,6)}
        mall.store._commit(state); mall._restore(); session.close()
        session,mall = self.enter(fixture)
        return fixture,session,mall,deepcopy(mall.store.state)

    def source(self,fixture,session,mall,base,flags):
        mall.store._commit(deepcopy(base)); mall._restore()
        execute(mall,dict(action='grant',template_id=BOX,count=1,bound=flags),f'{103000+flags:032x}')
        self.advance(fixture); before = deepcopy(mall.store.state); raw = fixture.use(session,mall,BOX)
        self.assertEqual(mall.store.state.wallets,dict(before.wallets,native_money_6=500))
        for tid,count in ((PILL,2),(FAME,12),(SELECT,5)):
            items = [i for i in mall.store.state.items if i.template_id==tid]
            self.assertEqual(sum(i.count for i in items),count); self.assertTrue(all(i.flags==1 for i in items))
        return raw

    def select(self,fixture,session,mall,index,*,failure=False,raw=None):
        item, = [i for i in mall.store.state.items if i.template_id==SELECT]
        if raw is None: raw = self.raw(fixture,item,1,indices=(index,),amounts=(1,))
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        expected = deepcopy(before); expected.items.remove(item)
        if item.count>1: expected.items.append(replace(item,count=item.count-1))
        offer = Offer(f'use.{SELECT}.1.0',MATERIALS[index],1,'points',0,1)
        mall.store._deliver(expected,offer,1)
        expected.receipts['gift.'+session.gifts.nonce+'.'+sha256(raw).hexdigest()] = dict(lines=[dict(asdict(offer),quantity=1)])
        expected.gift_ready_at = {tid:end for tid,end in before.gift_ready_at.items() if end>fixture.mono[0]}
        expected.gift_ready_at[SELECT] = fixture.mono[0]+0.2
        record_changes(before,expected,mall.store)
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase103 selected save')) as failed:
                self.assertLess(result(session.handle_request(0x3E80,raw)),0)
            self.assertTrue(failed.called); self.unchanged(mall,before,saved)
        self.assertEqual(result(session.handle_request(0x3E80,raw)),0)
        self.assertEqual(mall.store.state,expected)
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80,raw)),0); self.unchanged(mall,after,saved)
        return raw

    def pills(self,fixture,session,mall,*,failure=False):
        item, = [i for i in mall.store.state.items if i.template_id==PILL]
        self.assertEqual(item.count,2); self.advance(fixture); raw = self.raw(fixture,item,2)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        expected = deepcopy(before); expected.items.remove(item); expected.wallets['xiuwei'] += 1000000
        offer = Offer('use.150021.1.0',PILL,1,'points',0,1)
        expected.receipts['gift.'+session.gifts.nonce+'.'+sha256(raw).hexdigest()] = dict(lines=[dict(asdict(offer),quantity=2)])
        expected.gift_ready_at = {tid:end for tid,end in before.gift_ready_at.items() if end>fixture.mono[0]}; expected.gift_ready_at[PILL] = fixture.mono[0]+0.2
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase103 pill save')) as failed:
                self.assertLess(result(session.handle_request(0x3E80,raw)),0)
            self.assertTrue(failed.called); self.unchanged(mall,before,saved)
        self.assertEqual(result(session.handle_request(0x3E80,raw)),0); self.assertEqual(mall.store.state,expected)
        self.assertIn(build_used(PILL,2,1),session.gifts.replay_request(raw))
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80,raw)),0); self.unchanged(mall,after,saved)
        return raw

    def test_both_source_flags_actual_all_five_options17th_chapters_fame_pills_win_purchase_wardrobe_and_full_cold(self):
        fixture,session,mall,base = self.make_fixture()
        for flags,shelf,tid,fashion in ((0,46667,8102218,3992),(1,46666,8102219,3993)):
            opening = self.source(fixture,session,mall,base,flags); nonce = session.gifts.nonce
            replays = [opening]
            for index,material in enumerate(MATERIALS):
                self.advance(fixture); replays.append(self.select(fixture,session,mall,index,failure=bool(flags)))
                before = deepcopy(mall.store.state)
                self.assertEqual(sum(i.count for i in before.items if i.template_id==material),1)
                self.shenbing(fixture,session,mall,dict(action='levelup_zhiliao',value=(index+1)*100+1),failure=bool(flags))
                self.assertFalse(any(i.template_id==material for i in mall.store.state.items))
                self.assertEqual(mall.store.state.shenbing['rows'][index+1]['zhiliao'][(index+1)*100+1]['level'],17)
            self.assertFalse(any(i.template_id in (*MATERIALS,1082001,SELECT) for i in mall.store.state.items))
            self.assertEqual(mall.store.state.wallets['silver'],base.wallets['silver']-1000000)
            replays.append(self.pills(fixture,session,mall,failure=bool(flags))); self.spend(fixture,session,mall,failure=bool(flags))
            self.assertEqual(mall.store.state.wallets['xiuwei'],999999)
            self.join(fixture,session,mall,5+flags)
            item, = [i for i in mall.store.state.items if i.template_id==FAME]
            self.advance(fixture); fame_raw = self.use_fame(fixture,session,mall,item,12,failure=bool(flags))
            self.assertEqual(mall.store.state.renown['dwFame_cur_value'],base.renown['dwFame_cur_value']+600)
            session.handle_request(0x37DE,self.packet(fixture,0x37DE,struct.pack('>BQI',1,0,4065)))
            raw = self.packet(fixture,0x37DE,struct.pack('>BQIiI',2,0,4065,shelf,1))
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            if flags:
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase103 real win purchase')) as failed:
                    with self.assertRaises(OSError): session.handle_request(0x37DE,raw)
                self.assertTrue(failed.called); self.unchanged(mall,before,saved)
            replies = session.handle_request(0x37DE,raw); self.assertEqual(market_fixture.error(replies),0)
            self.assertEqual(mall.store.state.wallets,dict(before.wallets,native_money_6=0))
            equipment, = [i for i in mall.store.state.items if i.template_id==tid]
            self.assertIs(type(equipment),EquipmentItem); self.assertEqual(equipment.flags,1)
            after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertEqual(market_fixture.error(session.handle_request(0x37DE,raw)),0); self.unchanged(mall,after,saved)
            self.fashion_action(fixture,session,mall,3,struct.pack('>Bi',0,1029))
            self.fashion_action(fixture,session,mall,1,struct.pack('>BHi',2,equipment.position,1030),failure=bool(flags))
            ids = [0]*35; ids[2] = fashion
            self.fashion_action(fixture,session,mall,2,bytes([1])+build_set_wire(ids)+struct.pack('>i',1031),failure=bool(flags))
            self.fashion_action(fixture,session,mall,3,struct.pack('>Bi',1,1032),failure=bool(flags))
            projected = project_role_fashion(mall.store.state,now=fixture.wall[0])['equipment']
            self.assertEqual(projected[18],tid); self.assertEqual(decode_avatar(encode_avatar(projected))['equipment'],tuple(projected))
            session,mall = self.cold(fixture,session,mall)
            self.assertEqual(project_role_fashion(mall.store.state,now=fixture.wall[0])['equipment'],projected)
            recovered = Gifts(mall,fixture.role,nonce,session.gifts.emit,catalog=session.gifts.catalog)
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            for replay in replays:
                self.assertIsNone(session.gifts.replay_request(replay)); self.assertEqual(result(recovered.handle_request(0x3E80,replay)),0)
                self.unchanged(mall,before,saved)
            renown.RenownSessions.recover(self,session,mall,nonce,fame_raw)
        session.close()

    def test_actual_selected_boxes139_reject140_accept_choice_overuse_full_bag_and_same_bytes_retry(self):
        fixture,session,mall,base = self.make_fixture(); self.source(fixture,session,mall,base,1)
        item, = [i for i in mall.store.state.items if i.template_id==SELECT]
        raw = self.raw(fixture,item,1,indices=(0,),amounts=(1,))
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        low = Gifts(mall,dict(fixture.role,level=139),session.gifts.nonce,session.gifts.emit,catalog=session.gifts.catalog)
        self.assertLess(result(low.handle_request(0x3E80,raw)),0); self.unchanged(mall,before,saved)
        for changes in (dict(batch=6),dict(batch=100),dict(indices=(5,),amounts=(1,)),dict(indices=(0,),amounts=(6,))):
            bad = dict(batch=1,indices=(0,),amounts=(1,)); bad.update(changes)
            self.assertLess(result(session.handle_request(0x3E80,self.raw(fixture,item,**bad))),0); self.unchanged(mall,before,saved)
        high = Gifts(mall,dict(fixture.role,level=140),session.gifts.nonce,session.gifts.emit,catalog=session.gifts.catalog)
        self.assertEqual(result(high.handle_request(0x3E80,raw)),0)
        self.advance(fixture); item, = [i for i in mall.store.state.items if i.template_id==SELECT]
        state = deepcopy(mall.store.state); used = {i.position for i in state.items if i.container==2}
        for position in range(state.bag_slots):
            if position not in used: state.items.append(NormalItem(2002018,mall.store.allocate_guid(state,mall.store.inventory_guids(state)),9999,position))
        mall.store._commit(state); mall._restore(); raw = self.raw(fixture,item,1,indices=(1,),amounts=(1,))
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertLess(result(session.handle_request(0x3E80,raw)),0); self.unchanged(mall,before,saved)
        state = deepcopy(before); state.items.remove(next(i for i in state.items if i.template_id==2002018))
        mall.store._commit(state); mall._restore(); self.select(fixture,session,mall,1,raw=raw,failure=True)
        session,mall = self.cold(fixture,session,mall); session.close()

    def test_actual_tier4_material_zhuhun_short_secondary_material_and_silver_guards_keep_rewards(self):
        fixture,session,mall,base = self.make_fixture(); self.source(fixture,session,mall,base,1)
        self.advance(fixture); self.select(fixture,session,mall,0)
        original = deepcopy(mall.store.state); command = dict(action='levelup_zhiliao',value=101)
        plan = session.shenbing.catalog.quote(fixture.role,original.shenbing,command,fixture.wall[0])
        success = session.shenbing._response(command,plan['response'])
        raw = self.packet(fixture,0x76C7,struct.pack('>i',101))
        for kind in ('zhuhun','secondary','silver'):
            state = deepcopy(original)
            if kind=='zhuhun': state.shenbing['rows'][1]['zhuhun'] = 0
            if kind=='secondary':
                item = next(i for i in state.items if i.template_id==1082001); state.items[state.items.index(item)] = replace(item,count=19)
            if kind=='silver': state.wallets.update(silver=199999,bound_silver=0)
            mall.store._commit(state); mall._restore()
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertNotIn(success,session.handle_request(0x76C7,raw)); self.unchanged(mall,before,saved)
        mall.store._commit(deepcopy(original)); mall._restore()
        self.assertIn(success,session.handle_request(0x76C7,raw))
        self.assertEqual(mall.store.state.shenbing['rows'][1]['zhiliao'][101]['level'],17)
        self.assertFalse(any(i.template_id==MATERIALS[0] for i in mall.store.state.items))
        session,mall = self.cold(fixture,session,mall); session.close()
