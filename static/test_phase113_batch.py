from collections import Counter
from copy import copy, deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from achievement_events import record_changes
from gift_catalog import load_catalog
from gm_core import execute
from native_gifts import Gifts
from native_items import NormalItem, build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer, PurchaseStore
from static import test_phase87_essence_bundles as fixed
from static import test_phase95_family_title_bundles as family
from static import test_phase112_lotus_bundle as lotus
from static import test_phase112_batch as previous
from static import test_phase111_victory_charm as victory
from static import test_phase66_lianwu_bundles as lianwu
from static import test_phase64_purple_xinfa_bundles as purple
from static import test_phase67_retired_appraisal_bundles as retired
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_native_market import error as market_error
from static.test_mall_npc_buyback_20261125 import sale_error

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT/'phase113_batch_baseline_20261202.json'


class BatchRules(unittest.TestCase):
    setUp = fixed.EssenceBundleRules.setUp
    connect = fixed.EssenceBundleRules.connect
    test_nine_sources_both_flags_default_single_max_batch_money_wire_hot_cold = lotus.batch_rules_wire
    test_source_save_failure_same_bytes_retry = fixed.EssenceBundleRules.test_every_source_save_failure_and_same_request_retry
    test_every_currency_exact_cap_one_over = family.FamilyTitleRules.test_every_source_both_wallet_exact_caps_and_one_over
    test_source_level_and_batch_boundaries = previous.BatchRules.test_original_batch_and_level_boundaries_all_twelve_sources
    test_strict_scripts_and_all_source_reward_lifetimes = fixed.EssenceBundleRules.test_strict_scripts_and_every_source_reward_lifetime

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_nine_original_rules_all3841_existing_rules_22_records_and_voucher_prices(self):
        b = self.baseline
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (3850,2606))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']), set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']), set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for key, rule in b['expected_rules'].items(): self.assertEqual(self.rules['items'][key], rule, key)
        for key, digest in b['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(), digest, key)
        self.assertEqual(len(b['original_rows']),22)
        self.assertTrue(all(len(v['row'])==233 for v in b['original_rows'].values()))
        from native_npc_shops import LEGACY_MEMBERSHIP_VOUCHERS
        from native_pet_shop_sales import quote
        self.assertEqual(LEGACY_MEMBERSHIP_VOUCHERS, {9554001,9554002,9554003,9554004})
        for tid,price in ((9554001,315),(9554002,1350)):
            r = b['original_rows'][str(tid)]['row']
            self.assertEqual((r['bSellAble'],r['nSellMoneyType'],r['nSellCost']), (True,3,price))
            self.assertEqual(quote(NormalItem(tid,1,2,0)), (3,2*price))

    def test_exact_original_200ms_cooldown_all_sources(self):
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            if not rule['cooldown_ms']: continue
            with self.subTest(source=tid):
                self.mono[0]=100.
                mall,gifts,_=self.connect(tid,label=f'cd{tid}')
                state=deepcopy(mall.store.state)
                state.items.append(NormalItem(tid,mall.store.allocate_guid(state,{i.guid for i in state.items}),1,8,flags=1))
                mall.store._commit(state);mall._restore()
                self.assertEqual(result(gifts.handle_request(0x3e80,request(slot=7,actor=mall.actor,indices=(),amounts=()))),0)
                before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
                raw=request(tick=2,slot=8,actor=mall.actor,indices=(),amounts=())
                self.mono[0]=100.+rule['cooldown_ms']/1000-.001
                self.assertLess(result(gifts.handle_request(0x3e80,raw)),0)
                self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
                self.mono[0]=100.+rule['cooldown_ms']/1000
                self.assertEqual(result(gifts.handle_request(0x3e80,raw)),0)


class BatchSessions(unittest.TestCase):
    enter = lotus.LotusSessions.enter
    cold = lotus.LotusSessions.cold
    packet = family.FamilyTitleSessions.packet
    unchanged = family.FamilyTitleSessions.unchanged
    use_request = family.FamilyTitleSessions.use_request
    material = lotus.LotusSessions.material
    move_raw = victory.VictorySessions.move_raw
    move = victory.VictorySessions.move
    wardrobe = victory.VictorySessions.wardrobe
    apply_dye = lotus.LotusSessions.apply_dye
    dye_raw = lotus.LotusSessions.dye_raw
    dye_error = lotus.LotusSessions.dye_error
    exchange_request = purple.PurpleXinfaBundleSessions.exchange_request
    mail_request = retired.RetiredAppraisalSessions.mail_request
    ack = purple.PurpleXinfaBundleSessions.ack

    @classmethod
    def setUpClass(cls): cls.baseline=json.loads(BASELINE.read_bytes())

    def make(self):
        f,s,m,_=family.FamilyTitleSessions.make_fixture(self,family=False)
        # These learned hearts and the owned dye outfit are explicit prerequisites.
        for tid in (6304,):
            f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=1),f'{f.tick:032x}')
            f.mono[0]+=1;f.use(s,m,tid)
        state=deepcopy(m.store.state)
        state.cultivation['xinfa']['bag']['1']=dict(id=516,exp=0,level=0,cycle=0,primary=[0]*8)
        m.store._commit(state);m._restore()
        s,m=self.cold(f,s,m)
        self.assertEqual(m.store.state.cultivation['xinfa']['bag']['0']['id'],501)
        return f,s,m

    def use(self,f,s,m,tid,count=1):
        item=next(i for i in m.store.state.items if i.template_id==tid)
        f.mono[0]+=1;raw=self.use_request(f,item,count)
        rule=s.gifts.catalog['items'][str(tid)]
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
        expected.items.remove(item)
        if item.count>count:expected.items.append(replace(item,count=item.count-count))
        lines=[]
        for index,g in enumerate(rule['grants']):
            offer=Offer(f'use.{tid}.1.{index}',g['template_id'],g['count'],'points',0,1)
            m.store._deliver(expected,offer,count);lines.append(dict(asdict(offer),quantity=count))
        for g in rule['wallet_grants']:expected.wallets[g['currency']]=expected.wallets.get(g['currency'],0)+g['count']*count
        if rule.get('xiuwei'):expected.wallets['xiuwei']+=rule['xiuwei']*count
        marker=dict(asdict(Offer(f'use.{tid}.1.0',tid,1,'points',0,1)),quantity=count)
        expected.receipts['gift.'+s.gifts.nonce+'.'+sha256(raw).hexdigest()]=dict(lines=lines or [marker])
        expected.gift_ready_at={t:end for t,end in expected.gift_ready_at.items() if end>f.mono[0]}
        if rule['cooldown_ms']:expected.gift_ready_at[tid]=f.mono[0]+rule['cooldown_ms']/1000
        record_changes(before,expected,m.store)
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase113 gift')) as failed:
            self.assertLess(result(s.handle_request(0x3e80,raw)),0)
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        self.assertEqual(result(replies:=s.handle_request(0x3e80,raw)),0)
        self.assertEqual(m.store.state,expected);self.assertIn(build_used(tid,count,1),replies)
        saved=m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0);self.unchanged(m,expected,saved)
        return s.gifts.nonce,raw

    def source(self,f,s,m,tid,flags,count=1):
        f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=count,bound=flags),f'{tid*1000000+f.tick:032x}')
        return self.use(f,s,m,tid,count)

    def recover(self,s,m,history):
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
        for nonce,mid,raw,kind in history:
            old=copy({'gift':s.gifts,'market':s.market,'cultivation':s.cultivation}[kind]);old.nonce=nonce
            replies=old.handle_request(mid,raw)
            if kind=='gift':self.assertEqual(result(replies),0)
            elif kind=='market':self.assertEqual(market_error(replies),0)
            elif kind=='npc':self.assertEqual(sale_error(replies),0)
            self.unchanged(m,before,saved)

    def exchange(self,f,s,m,tid,count,heart,unit):
        from xinfa_protocol import decode_request,exchange_response,bag_update
        item=next(i for i in m.store.state.items if i.template_id==tid)
        position=next(int(p) for p,r in m.store.state.cultivation['xinfa']['bag'].items() if r['id']==heart)
        raw=self.exchange_request(f,position=position,item_id=tid,items=[(item.position,count)])
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
        expected.items.remove(item)
        if item.count>count:expected.items.append(replace(item,count=item.count-count))
        target=expected.cultivation['xinfa']['bag'][str(position)];target['peiyang_value']=target.get('peiyang_value',0)+count*unit
        response=exchange_response(position,count*unit);command=decode_request(0x459f,raw,f.actor)
        token='cv_'+sha256(s.cultivation.nonce.encode()+b'\0xinfa\0'+raw).hexdigest()
        expected.cultivation_history[token]=dict(system='xinfa',command=command,response=[response.hex()])
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase113 xinfa')) as failed:
            self.assertNotIn(response,s.handle_request(0x459f,raw))
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        replies=s.handle_request(0x459f,raw);self.assertIn(response,replies);self.assertIn(bag_update(position,target,0),replies)
        self.assertEqual(m.store.state,expected)
        saved=m.store.path.read_bytes();s.handle_request(0x459f,raw);self.unchanged(m,expected,saved)
        return s.cultivation.nonce,0x459f,raw,'cultivation'

    def buy_pages(self,f,s,m,count):
        from weekly_calendar_events import record
        s.handle_request(0x37de,self.packet(f,0x37de,struct.pack('>BQI',1,0,4069)))
        self.assertIn(4069,s.market.opened)
        self.assertIn(4393,{r.shelf_id for r in s.market.stocks(4069)})
        raw=self.packet(f,0x37de,struct.pack('>BQIiI',2,0,4069,4393,count))
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
        token=next(i for i in expected.items if i.template_id==150244);expected.items.remove(token)
        if token.count>count:expected.items.append(replace(token,count=token.count-count))
        offer,_=s.market.quote(s.market.catalog['shelves']['4393']);m.store._deliver(expected,offer,count)
        expected.receipts['market:'+s.market.nonce+':'+sha256(raw).hexdigest()]=dict(lines=[dict(asdict(offer),quantity=count)])
        record(expected,7094,1,f.role['level'],f.wall[0]);record_changes(before,expected,m.store)
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase113 exchange shop')) as failed:
            with self.assertRaises(OSError):s.handle_request(0x37de,raw)
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        self.assertEqual(market_error(s.handle_request(0x37de,raw)),0);self.assertEqual(m.store.state,expected)
        saved=m.store.path.read_bytes();s.handle_request(0x37de,raw);self.unchanged(m,expected,saved)
        return s.market.nonce,0x37de,raw,'market'

    def test_five_actual_pursuit_sources_both_flags_all_eight_pages_original_shop_then_potential_growth_cold(self):
        for flags in (0,1):
            f,s,m=self.make();history=[]
            for tid in range(40102026,40102031):
                nonce,raw=self.source(f,s,m,tid,flags);history.append((nonce,0x3e80,raw,'gift'))
            totals=fixed.totals(m.store.state.items);self.assertEqual((totals[150244],totals[10701018],totals[10701019]),(8,200,150))
            s,m=self.cold(f,s,m)
            history.append(self.buy_pages(f,s,m,8));history.append(self.exchange(f,s,m,16304,8,501,5))
            self.assertFalse(any(i.template_id in (150244,16304) for i in m.store.state.items))
            self.assertEqual(m.store.state.cultivation['xinfa']['bag']['0']['peiyang_value'],40)
            for tid in (10701018,10701019):
                for action in ('jinggong','zhuomo'):
                    f.mono[0]+=1;item=next(i for i in m.store.state.items if i.template_id==tid)
                    self.material(f,s,m,item,action,2,failure=True)
            self.assertEqual((fixed.totals(m.store.state.items)[10701018],fixed.totals(m.store.state.items)[10701019]),(196,146))
            s,m=self.cold(f,s,m)
            s.handle_request(0x37de,self.packet(f,0x37de,struct.pack('>BQI',1,0,4069)))
            self.recover(s,m,history);s.close()

    def sell(self,f,s,m,tid,price):
        import native_npc_shops
        from static import test_npc_shops as shop_fixture
        item=next(i for i in m.store.state.items if i.template_id==tid)
        # Original NPC/function binding; range is the declared offline fixture.
        world=SimpleNamespace(scene='phase113-npc',functions=shop_fixture.ShopTests.functions)
        world.interaction_point=lambda actor:dict(template_id=10108085) if actor==shop_fixture.NPC else None
        handler=native_npc_shops.NpcShops(world,m,s.session_nonce,s.gifts.emit,catalog=shop_fixture.ShopTests.catalog)
        handler.handle_request(0x37de,self.packet(f,0x37de,struct.pack('>BQI',1,shop_fixture.NPC,shop_fixture.SHOP)))
        self.assertIsNotNone(handler.opened)
        raw=self.packet(f,0x37de,struct.pack('>BQIIB',3,shop_fixture.NPC,2,item.position,0))
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
        expected.items.remove(item);expected.wallets['bound_points']+=price*item.count
        offer=Offer(f'npc-sale.legacy-membership.{tid}.{item.guid}.{item.flags}',tid,1,'bound_points',0,item.flags)
        expected.receipts['npc-sale:'+handler.nonce+':'+sha256(raw).hexdigest()]=dict(lines=[dict(asdict(offer),quantity=item.count)])
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase113 sale')) as failed:
            self.assertLess(sale_error(handler.handle_request(0x37de,raw)),0)
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        replies=handler.handle_request(0x37de,raw);self.assertEqual(sale_error(replies),0);self.assertEqual(m.store.state,expected)
        self.assertIn(m.money(),replies)
        saved=m.store.path.read_bytes();handler.handle_request(0x37de,raw);self.unchanged(m,expected,saved)
        return handler,raw

    def test_two_actual_voucher_sources_both_flags_original315_and1350_sale_waists_dye_pill_and_cold(self):
        from fashion_protocol import build_set_wire
        from static import test_npc_shops as shop_fixture
        shop_fixture.ShopTests.setUpClass()
        for flags in (0,1):
            f,s,m=self.make();history=[];sales=[]
            for tid in (1001280,1001568):
                nonce,raw=self.source(f,s,m,tid,flags);history.append((nonce,0x3e80,raw,'gift'))
            for tid,price in ((9554001,315),(9554002,1350)):sales.append(self.sell(f,s,m,tid,price))
            self.assertFalse(any(i.template_id in (9554001,9554002) for i in m.store.state.items))
            pill=next(i for i in m.store.state.items if i.template_id==150021)
            nonce,raw=self.use(f,s,m,150021,pill.count);history.append((nonce,0x3e80,raw,'gift'))
            item=next(i for i in m.store.state.items if i.template_id==6100692)
            for container,slot in ((1,20),(8,38)):
                item,_=self.move(f,s,m,item,(container,slot))
                position=next(p for p in range(m.store.state.bag_slots) if p not in {i.position for i in m.store.state.items})
                item,_=self.move(f,s,m,item,(2,position))
            self.wardrobe(f,s,m,1,struct.pack('>BHi',2,item.position,113),item=item)
            self.assertEqual(m.store.state.fashion_owned[2321],0)
            # Outfit350 is an explicit dye prerequisite, separate from source rewards.
            f.tick+=1;execute(m,dict(action='grant',template_id=6018005,count=1,bound=1),f'{11300000+f.tick:032x}')
            outfit=next(i for i in m.store.state.items if i.template_id==6018005)
            lotus.LotusSessions.wardrobe(self,f,s,m,1,struct.pack('>BHi',2,outfit.position,113),item=outfit,fashion=350)
            ids=[0]*35;ids[0]=350
            lotus.LotusSessions.wardrobe(self,f,s,m,3,struct.pack('>Bi',0,113))
            lotus.LotusSessions.wardrobe(self,f,s,m,2,bytes([1])+build_set_wire(ids)+struct.pack('>i',113))
            lotus.LotusSessions.wardrobe(self,f,s,m,3,struct.pack('>Bi',1,113))
            dye=self.apply_dye(f,s,m,2490091,save=False,failure=True)
            self.assertEqual(fixed.totals(m.store.state.items)[2490091],10)
            self.apply_dye(f,s,m,2490091,failure=True)
            self.assertEqual(fixed.totals(m.store.state.items)[2490091],5)
            s,m=self.cold(f,s,m);self.recover(s,m,history)
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            for handler,raw in sales:
                handler.mall=m;self.assertEqual(sale_error(handler.handle_request(0x37de,raw)),0)
            s.handle_request(0x48a,dye);self.unchanged(m,before,saved);s.close()

    def test_actual_guild_source_both_flags_lianwu_potential_growth_and_original_retired_mail_claim(self):
        import family_drunk_mail_protocol as wire
        import meridian_item_compensation as compensation
        for flags in (0,1):
            f,s,m=self.make();nonce,raw=self.source(f,s,m,2490233,flags);history=[(nonce,0x3e80,raw,'gift')]
            history.append(self.exchange(f,s,m,150261,1,516,1))
            for action in ('jinggong','zhuomo'):
                f.mono[0]+=1;item=next(i for i in m.store.state.items if i.template_id==10701020)
                self.material(f,s,m,item,action,2,failure=True)
            before=deepcopy(m.store.state);expected=deepcopy(before)
            expected.items=[i for i in expected.items if i.template_id!=180901]
            expected.meridian_compensation_mail.append(dict(item=180901,count=20,sent=int(f.wall[0]),read_at=0,claimed=False))
            s.handle_request(wire.LIST_REQ,self.mail_request(f,wire.LIST_REQ));self.assertEqual(m.store.state,expected)
            row,=compensation.incoming(m.store.state.meridian_compensation_mail,f.actor)
            self.assertEqual((row['mail_template'],row['money_attachments']),(10001,((1,20000),)))
            claim=self.mail_request(f,wire.CLAIM_REQ,row,wire.CLAIM_MONEY)
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
            expected.wallets['bound_silver']+=20000
            expected.meridian_compensation_mail[row['meridian_compensation_batch']].update(read_at=int(f.wall[0]),claimed=True)
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase113 compensation')) as failed:
                packets=s.handle_request(wire.CLAIM_REQ,claim)
            self.assertTrue(failed.called);self.assertNotIn(wire.claim_result(row['id']),packets);self.unchanged(m,before,saved)
            self.assertIn(wire.claim_result(row['id']),s.handle_request(wire.CLAIM_REQ,claim));self.assertEqual(m.store.state,expected)
            saved=m.store.path.read_bytes();s.handle_request(wire.CLAIM_REQ,claim);self.unchanged(m,expected,saved)
            s,m=self.cold(f,s,m);self.recover(s,m,history)
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.handle_request(wire.CLAIM_REQ,claim);self.unchanged(m,before,saved);s.close()

    def test_actual_luck_coin_batch20_both_flags_40_coins_mix_preview_cold_confirm_and_old_receipts(self):
        from achievement_events import record
        from native_items import EquipmentItem
        from native_lingshi_catalog import RandomStream,tables,enum_quality
        from native_lingshi_gold import identified_draw_reward
        import native_lingshi_mix as mix
        import lingshi_protocol as wire
        qualities={int(r['iEntryId']):enum_quality(r['eEntryQuality'],True) for r in tables()['LingshiEntryTable']}
        for flags in (0,1):
            f,s,m=self.make();nonce,raw=self.source(f,s,m,20251090,flags,20);history=[(nonce,0x3e80,raw,'gift')]
            self.assertEqual(fixed.totals(m.store.state.items)[mix.COIN],40)
            # Two valid original-template parents are declared test prerequisites.
            state=deepcopy(m.store.state);parents=[]
            for index in range(2):
                ext=identified_draw_reward(4020507,RandomStream(f'phase113-parent-{index}'.encode()),s.cultivation.lingshi_item_power)
                self.assertEqual((sum(qualities[e['id']]==5 for e in ext['entries']),sum(qualities[e['id']]==4 for e in ext['entries'])),(0,1))
                position=next(p for p in range(state.bag_slots) if p not in {i.position for i in state.items})
                guid=m.store.allocate_guid(state,{i.guid for i in state.items})
                parent=EquipmentItem(4020507,guid,position,m.store.policies[4020507].durability,flags=1,lingshi=ext)
                state.items.append(parent);parents.append(parent)
            m.store._commit(state);m._restore()
            self.assertEqual(mix.composition_weights((0,1),(0,1),40),(((0,1),0),((0,2),10000)))
            begin=self.packet(f,wire.MIX_REQ,struct.pack('>IIi',parents[0].position,parents[1].position,40))
            command=s.cultivation.adapters['lingshi'].decode_request(begin,f.actor)
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            role=dict(s.cultivation.role,inventory=[asdict(i) for i in before.items],equipped=[asdict(i) for i in before.equipped],
                lingshi_seed=sha256(s.cultivation.nonce.encode()+begin).digest(),lingshi_power_for_item=s.cultivation.lingshi_item_power)
            plan=mix.quote(role,before.cultivation['lingshi'],command,f.wall[0]);expected=deepcopy(before)
            expected.cultivation['lingshi']=plan['progress']
            expected.items=[i for i in expected.items if i.guid not in {p.guid for p in parents} and i.template_id!=mix.COIN]
            record(expected,435);record_changes(before,expected,m.store)
            response=plan['response']
            token='cv_'+sha256(s.cultivation.nonce.encode()+b'\0lingshi\0'+begin).hexdigest()
            expected.cultivation_history[token]=dict(system='lingshi',command=command,response=[response.hex()])
            _,expected.powers=s.prepare_identity_profile(expected)
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase113 mix')) as failed:
                self.assertNotIn(response,s.handle_request(wire.MIX_REQ,begin))
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
            self.assertIn(response,s.handle_request(wire.MIX_REQ,begin));self.assertEqual(m.store.state,expected)
            history.append((s.cultivation.nonce,wire.MIX_REQ,begin,'cultivation'))
            pending=deepcopy(expected.cultivation['lingshi']['pending_mix'])
            self.assertTrue(all(sum(qualities[e['id']]==4 for e in c['entries'])==2 for c in pending['choices']))
            s,m=self.cold(f,s,m);self.assertEqual(m.store.state.cultivation['lingshi']['pending_mix'],pending)
            confirm=self.packet(f,wire.MIX_CFM,struct.pack('>i',1))
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before)
            expected.cultivation['lingshi'].pop('pending_mix')
            offer=Offer('phase113.expected.mix',4020507,1,'points',0,1);m.store._deliver(expected,offer,1)
            created=next(i for i in expected.items if i.guid not in {r.guid for r in before.items})
            expected.items[expected.items.index(created)]=replace(created,lingshi=pending['choices'][1])
            response=wire.mix_result(created.guid);command=s.cultivation.adapters['lingshi'].decode_request(confirm,f.actor)
            token='cv_'+sha256(s.cultivation.nonce.encode()+b'\0lingshi\0'+confirm).hexdigest()
            expected.cultivation_history[token]=dict(system='lingshi',command=command,response=[response.hex()])
            record_changes(before,expected,m.store);_,expected.powers=s.prepare_identity_profile(expected)
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase113 mix confirm')) as failed:
                self.assertNotIn(response,s.handle_request(wire.MIX_CFM,confirm))
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
            self.assertIn(response,s.handle_request(wire.MIX_CFM,confirm));self.assertEqual(m.store.state,expected)
            history.append((s.cultivation.nonce,wire.MIX_CFM,confirm,'cultivation'))
            self.assertEqual(fixed.totals(m.store.state.items)[mix.COIN],0)
            s,m=self.cold(f,s,m);self.recover(s,m,history);s.close()


class VoucherSaleBoundaries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.test_npc_shops import ShopTests
        ShopTests.setUpClass()

    def test_original_7day_single315_exact_wallet_cap_one_over_and_closed_shop(self):
        from static.test_mall_npc_buyback_20261125 import NpcBuybackTests
        from native_purchase_store import MAX_MONEY
        for flags in (0,1):
            for extra in (0,1):
                case=NpcBuybackTests();case.setUp();self.addCleanup(case.doCleanups)
                self.assertEqual(case.store.policies[9554001].stack_limit,1)
                case.seed(NormalItem(9554001,0x711113,1,7,flags=flags),bound_points=MAX_MONEY-315+extra)
                raw=case.sell_packet(7);before,saved=deepcopy(case.store.state),case.store.path.read_bytes()
                case.case.handler.opened=None
                self.assertLess(sale_error(case.send(raw)),0);self.assertEqual((case.store.state,case.store.path.read_bytes()),(before,saved))
                case.case.open();replies=case.send(raw)
                if extra:
                    self.assertLess(sale_error(replies),0);self.assertEqual((case.store.state,case.store.path.read_bytes()),(before,saved))
                else:
                    self.assertEqual(sale_error(replies),0);self.assertEqual(case.store.state.wallets['bound_points'],MAX_MONEY)
                    self.assertFalse(any(i.template_id==9554001 for i in case.store.state.items))
                    after,saved=deepcopy(case.store.state),case.store.path.read_bytes()
                    case.reload(case.case.handler.nonce);self.assertEqual(sale_error(case.send(raw)),0)
                    after.items.sort(key=lambda i:i.position);self.assertEqual((case.store.state,case.store.path.read_bytes()),(after,saved))
