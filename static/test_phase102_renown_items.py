from copy import deepcopy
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
from native_purchase_store import Offer
from renown_protocol import FIELDS, build_sync
import renown_items as consumer
import renown_state
import alliance_protocol
from static import test_phase58_growth_bundles as growth
from static import test_phase99_affix_fashion_bundles as previous
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT/'phase102_renown_items_baseline_20261202.json'
BOX, TOKEN, HERO = 1001129, 2500009, 3000015


class RenownRules(unittest.TestCase):
    setUp = previous.AffixFashionRules.setUp
    connect = previous.AffixFashionRules.connect
    test_both_flags_default_single_exact_items38_wallet_wire_and_cold = growth.GrowthBundleTests.test_every_flag_default_single_and_original_max_batch_items_all_money_metadata_and_cold_replay
    test_source_failed_saves_same_bytes_retry = previous.AffixFashionRules.test_both_source_failed_saves_same_bytes_retry
    test_both_wallet_original_caps_exact_and_one_over = previous.AffixFashionRules.test_source_wallet_original_condition_exact_cap_one_over
    test_source_reward_lifetimes_and_strict_literal_scripts = previous.AffixFashionRules.test_strict_scripts_all_nine_source_reward_lifetimes

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_one_original_parent_added_all3820_previous_rules_and_two_exact_token_contracts(self):
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3821,2632))
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),{str(BOX)})
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-{str(BOX)})
        self.assertEqual(self.rules['items'][str(BOX)],self.baseline['expected_rules'][str(BOX)])
        for k,v in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][k],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),v,k)
        for tid in (TOKEN,HERO):
            self.assertEqual(consumer.rule(tid),self.baseline['original_use_rules'][str(tid)])
        self.assertEqual(consumer.ITEMS,{TOKEN:50,HERO:200})
        self.assertEqual(renown_state.POLICY,self.baseline['bank_policy'])
        self.assertEqual(self.baseline['original_policies'][str(TOKEN)]['binding'],2)
        self.assertEqual(self.baseline['original_policies'][str(HERO)]['binding'],0)

    def test_original_token_scripts_conditions_and_additional_effects_fail_closed(self):
        read = Path.read_bytes; path = ROOT/'static/gifts/item_gift_rows.json'
        original = json.loads(read(path))
        for tid in (TOKEN,HERO):
            for field,value in (('other_effect','ActorIncFameValue(51*GetItemBatchUseCount())'),
                    ('condition','return true'),('min_level',50),('cooldown',0),('batch_max',1000),
                    ('skill',1),('other_batch_effect','extra()'),('reward_id',1),('cost_item_id',1)):
                changed = deepcopy(original); changed['items'][str(tid)][field] = value
                raw = json.dumps(changed).encode(); consumer.rule.cache_clear()
                with patch.object(Path,'read_bytes',lambda p:raw if p==path else read(p)):
                    with self.assertRaisesRegex(ValueError,'原名望道具合同'): consumer.rule(tid)
        consumer.rule.cache_clear()

    def test_original_level_batch_full_bag_and_exact200ms(self):
        for label,level,batch in (('level',30,1),('batch',150,2)):
            mall,gifts,_ = self.connect(BOX,label=label,level=level); mall.persist()
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            raw = request(batch=batch,actor=mall.actor,indices=(),amounts=())
            self.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
            self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
        mall,gifts,_ = self.connect(BOX,label='last-parent-slot',free=[]); mall.persist()
        self.assertEqual(len(mall.store.state.items),32)
        self.assertEqual(result(gifts.handle_request(0x3E80,request(actor=mall.actor,indices=(),amounts=()))),0)
        self.assertEqual(len(mall.store.state.items),32)
        mall,gifts,_ = self.connect(BOX,label='stack-full',count=2,free=[]); mall.persist()
        raw = request(actor=mall.actor,indices=(),amounts=())
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
        self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
        state = deepcopy(before); state.items = [i for i in state.items if i.position!=3]
        mall.store._commit(state); mall._restore()
        self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
        self.assertEqual(len(mall.store.state.items),32)
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
        self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(after,saved))
        second = request(tick=2,actor=mall.actor,indices=(),amounts=())
        self.mono[0] = 100.199
        self.assertLess(result(gifts.handle_request(0x3E80,second)),0)
        self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(after,saved))
        self.mono[0] = 100.2
        self.assertEqual(result(gifts.handle_request(0x3E80,second)),0)
        self.assertFalse(any(i.template_id==BOX for i in mall.store.state.items))
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==TOKEN),60)
        self.assertEqual(len(mall.store.state.items),31)


class RenownSessions(unittest.TestCase):
    enter = previous.AffixFashionSessions.enter
    make_fixture = growth.GrowthBundleSessionTests.make_fixture
    packet = previous.AffixFashionSessions.packet
    cold = previous.AffixFashionSessions.cold
    unchanged = previous.AffixFashionSessions.unchanged
    advance = previous.AffixFashionSessions.advance
    shenbing = previous.AffixFashionSessions.shenbing

    def raw(self,fixture,item,batch=0,**changes):
        fixture.tick += 1
        args = dict(tick=fixture.tick,slot=item.position,actor=fixture.actor,batch=batch,indices=(),amounts=())
        args.update(changes)
        return request(**args)

    def join(self,fixture,session,mall,alliance=5):
        raw = self.packet(fixture,alliance_protocol.JOIN_REQUEST,bytes([0,alliance]))
        session.handle_request(alliance_protocol.JOIN_REQUEST,raw)
        self.assertEqual(session.social.membership(fixture.actor)['alliance_id'],alliance)
        self.assertEqual(mall.store.state.social['family_id'],0)

    def source(self,fixture,session,mall,base,flags,count=1):
        mall.store._commit(deepcopy(base)); mall._restore()
        execute(mall,dict(action='grant',template_id=BOX,count=count,bound=flags),f'{102000+flags+count*10:032x}')
        for _ in range(count):
            self.advance(fixture); fixture.use(session,mall,BOX)
        tokens = [i for i in mall.store.state.items if i.template_id==TOKEN]
        self.assertEqual(sum(i.count for i in tokens),30*count)
        self.assertTrue(all(i.flags==1 and not i.expire_time and not i.expire_duration for i in tokens))
        self.assertEqual(mall.store.state.wallets,dict(base.wallets,bound_silver=base.wallets['bound_silver']+10000000*count,
            shenbing_soul=base.wallets['shenbing_soul']+500*count))

    def use(self,fixture,session,mall,item,batch=0,*,failure=False,raw=None):
        if raw is None: raw = self.raw(fixture,item,batch)
        quantity = batch or 1
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        expected = deepcopy(before); expected.items.remove(item)
        if item.count>quantity: expected.items.append(replace(item,count=item.count-quantity))
        expected.renown['dwFame_cur_value'] += 50*quantity
        expected.gift_ready_at[item.template_id] = fixture.mono[0]+consumer.ITEMS[item.template_id]/1000
        bound = int(bool(item.flags&1))
        marker = Offer(f'renownitem.{item.template_id}',item.template_id,1,'points',0,bound)
        token = 'renownitem.'+session.session_nonce+'.'+sha256(raw).hexdigest()
        expected.receipts[token] = dict(lines=[dict(asdict(marker),quantity=quantity)])
        record_changes(before,expected,mall.store)
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase102 renown save')) as failed:
                with self.assertRaises(OSError): session.handle_request(0x3E80,raw)
            self.assertTrue(failed.called); self.unchanged(mall,before,saved)
        replies = session.handle_request(0x3E80,raw)
        self.assertEqual(result(replies),0,fixture.case.events[-2:])
        self.assertEqual(mall.store.state,expected)
        self.assertIn(build_sync(expected.renown),replies)
        self.assertIn(build_used(item.template_id,quantity,bound),replies)
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80,raw)),0); self.unchanged(mall,after,saved)
        return raw

    def recover(self,session,mall,nonce,raw):
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertIsNone(consumer.handle(session,0x3E80,raw,replay_only=True))
        original = SimpleNamespace(social=session.social,session_nonce=nonce)
        replies = consumer.handle(original,0x3E80,raw,replay_only=True)
        self.assertEqual(result(replies),0); self.assertIn(build_sync(before.renown),replies)
        self.unchanged(mall,before,saved)

    def test_actual_parent_both_flags30_tokens_both_alliances_full13_fields_io_replay_and_cold(self):
        fixture,session,mall,base = self.make_fixture()
        for flags,alliance in ((0,5),(1,6)):
            self.source(fixture,session,mall,base,flags)
            item, = [i for i in mall.store.state.items if i.template_id==TOKEN]
            raw = self.raw(fixture,item,30)
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertLess(result(session.handle_request(0x3E80,raw)),0); self.unchanged(mall,before,saved)
            self.join(fixture,session,mall,alliance)
            state = deepcopy(mall.store.state)
            state.renown = {field:100+index for index,field in enumerate(FIELDS)}
            state.renown['bFame_exceed_daily_limit'] = 2
            mall.store._commit(state); mall._restore()
            original = deepcopy(state.renown)
            self.advance(fixture)
            raw = self.use(fixture,session,mall,item,30,failure=True,raw=raw); nonce = session.session_nonce
            self.assertFalse(any(i.template_id==TOKEN for i in mall.store.state.items))
            self.assertEqual(mall.store.state.renown,dict(original,dwFame_cur_value=original['dwFame_cur_value']+1500))
            session,mall = self.cold(fixture,session,mall); self.recover(session,mall,nonce,raw)
        session.close()

    def test_both_tokens50_reject51_accept_original_alliance_difference_and_binding(self):
        fixture,session,mall,base = self.make_fixture()
        for tid in (TOKEN,HERO):
            for flags in (0,1):
                mall.store._commit(deepcopy(base)); mall._restore()
                execute(mall,dict(action='grant',template_id=tid,count=2,bound=flags),f'{tid*10+flags:032x}')
                item, = [i for i in mall.store.state.items if i.template_id==tid]
                self.assertEqual(item.flags,flags)
                raw = self.raw(fixture,item)
                before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                boundary = SimpleNamespace(social=session.social,session_nonce=session.session_nonce,role=dict(session.role,level=50))
                self.assertLess(result(consumer.handle(boundary,0x3E80,raw)),0); self.unchanged(mall,before,saved)
                boundary.role['level'] = 51
                if tid==TOKEN:
                    self.assertLess(result(consumer.handle(boundary,0x3E80,raw)),0); self.unchanged(mall,before,saved)
                    self.join(fixture,session,mall)
                else:
                    self.assertEqual(session.social.membership(fixture.actor)['alliance_id'],0)
                self.assertEqual(result(consumer.handle(boundary,0x3E80,raw)),0)
                self.assertEqual(mall.store.state.renown['dwFame_cur_value'],50)
                self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==tid),1)
                session,mall = self.cold(fixture,session,mall)
        session.close()

    def test_both_tokens_default_single_original_cooldown_cold_exact49_50_and199_200ms(self):
        fixture,session,mall,base = self.make_fixture()
        for tid in (TOKEN,HERO):
            for flags in (0,1):
                mall.store._commit(deepcopy(base)); mall._restore()
                execute(mall,dict(action='grant',template_id=tid,count=3,bound=flags),f'{tid*100+flags:032x}')
                if tid==TOKEN: self.join(fixture,session,mall)
                item, = [i for i in mall.store.state.items if i.template_id==tid]
                self.advance(fixture); self.use(fixture,session,mall,item,0)
                due = mall.store.state.gift_ready_at[tid]; wall = fixture.wall[0]; duration = consumer.ITEMS[tid]/1000
                fixture.mono[0] = due-.001; fixture.wall[0] = wall+duration-.001
                session,mall = self.cold(fixture,session,mall)
                item, = [i for i in mall.store.state.items if i.template_id==tid]
                raw = self.raw(fixture,item,1); before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                self.assertLess(result(session.handle_request(0x3E80,raw)),0); self.unchanged(mall,before,saved)
                fixture.mono[0] = due; fixture.wall[0] = wall+duration
                session,mall = self.cold(fixture,session,mall)
                self.use(fixture,session,mall,item,1,raw=raw,failure=True)
                session,mall = self.cold(fixture,session,mall)
        session.close()

    def test_actual30_tokens_exact_usable_u32_cap_one_over_daily_marker_unsynced_and_receipt_capacity(self):
        fixture,session,mall,base = self.make_fixture()
        for kind in ('one_over','daily','unsynced','receipt'):
            self.source(fixture,session,mall,base,1); self.join(fixture,session,mall)
            item, = [i for i in mall.store.state.items if i.template_id==TOKEN]
            state = deepcopy(mall.store.state)
            state.renown['dwFame_cur_value'] = (2**32-2-1500)+(1 if kind=='one_over' else 0)
            if kind=='daily': state.renown['bFame_exceed_daily_limit'] = 1
            if kind=='unsynced': state.renown['dwFame_cur_value'] = 2**32-1
            mall.store._commit(state); mall._restore(); self.advance(fixture)
            raw = self.raw(fixture,item,30); before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            if kind=='receipt':
                with patch.object(consumer,'MAX_RECEIPTS',len(before.receipts)):
                    self.assertLess(result(session.handle_request(0x3E80,raw)),0)
            else: self.assertLess(result(session.handle_request(0x3E80,raw)),0)
            self.unchanged(mall,before,saved)
            fixed = deepcopy(before); fixed.renown['dwFame_cur_value'] = 2**32-2-1500; fixed.renown['bFame_exceed_daily_limit'] = 0
            mall.store._commit(fixed); mall._restore()
            self.use(fixture,session,mall,item,30,raw=raw,failure=True)
            self.assertEqual(mall.store.state.renown['dwFame_cur_value'],2**32-2)
            session,mall = self.cold(fixture,session,mall)
        session.close()

    def test_actual34_parents1020_tokens_reject1000_use999_and21_complete_cold(self):
        fixture,session,mall,base = self.make_fixture()
        self.source(fixture,session,mall,base,1,34); self.join(fixture,session,mall)
        item, = [i for i in mall.store.state.items if i.template_id==TOKEN and i.count==1020]
        raw = self.raw(fixture,item,1000); before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertLess(result(session.handle_request(0x3E80,raw)),0); self.unchanged(mall,before,saved)
        self.use(fixture,session,mall,item,999,failure=True)
        self.assertEqual(mall.store.state.renown['dwFame_cur_value'],49950)
        item, = [i for i in mall.store.state.items if i.template_id==TOKEN]
        self.assertEqual(item.count,21); self.advance(fixture)
        raw = self.use(fixture,session,mall,item,21); nonce = session.session_nonce
        self.assertEqual(mall.store.state.renown['dwFame_cur_value'],51000)
        session,mall = self.cold(fixture,session,mall); self.recover(session,mall,nonce,raw)
        session.close()

    def test_both_actual_hero_bindings_full_bag_second_guid_max999_and_consumed_slot_replay(self):
        fixture,session,mall,base = self.make_fixture()
        for flags in (0,1):
            mall.store._commit(deepcopy(base)); mall._restore()
            execute(mall,dict(action='grant',template_id=HERO,count=10000,bound=flags),f'{102500+flags:032x}')
            items = [i for i in mall.store.state.items if i.template_id==HERO]
            first,second = sorted(items,key=lambda i:i.position)
            self.assertEqual((first.count,second.count),(9999,1))
            state = deepcopy(mall.store.state); used = {i.position for i in state.items if i.container==2}
            for position in range(state.bag_slots):
                if position not in used:
                    state.items.append(NormalItem(2002018,mall.store.allocate_guid(state,mall.store.inventory_guids(state)),9999,position))
            mall.store._commit(state); mall._restore(); self.advance(fixture)
            raw = self.use(fixture,session,mall,second,1,failure=True)
            self.assertIn(first,mall.store.state.items); self.assertNotIn(second,mall.store.state.items)
            execute(mall,dict(action='grant',template_id=HERO,count=1,bound=flags),f'{102600+flags:032x}')
            replacement, = [i for i in mall.store.state.items if i.template_id==HERO and i.guid!=first.guid]
            self.assertEqual(replacement.position,second.position)
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertEqual(result(session.handle_request(0x3E80,raw)),0); self.unchanged(mall,before,saved)
            self.advance(fixture); self.use(fixture,session,mall,first,999)
            self.assertEqual(mall.store.state.renown['dwFame_cur_value'],50000)
            self.assertIn(replacement,mall.store.state.items)
            session,mall = self.cold(fixture,session,mall)
        session.close()

    def test_both_tokens_malformed_choice_target_container_foreign_expired_and_wrong_item_preserve_state(self):
        fixture,session,mall,base = self.make_fixture()
        for tid in (TOKEN,HERO):
            mall.store._commit(deepcopy(base)); mall._restore()
            execute(mall,dict(action='grant',template_id=tid,count=2,bound=1),f'{102000000+tid:032x}')
            if tid==TOKEN: self.join(fixture,session,mall)
            item, = [i for i in mall.store.state.items if i.template_id==tid]
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            for changes in (dict(batch=3),dict(action=7),dict(action=8),dict(reward=1),dict(indices=(0,),amounts=(1,))):
                raw = self.raw(fixture,item,**changes)
                self.assertLess(result(consumer.handle(session,0x3E80,raw)),0); self.unchanged(mall,before,saved)
            target = bytearray(self.raw(fixture,item)); target[33:37] = struct.pack('>I',1)
            self.assertLess(result(consumer.handle(session,0x3E80,bytes(target))),0); self.unchanged(mall,before,saved)
            for changes in (dict(actor=fixture.actor+1),dict(container=3),dict(slot=65535)):
                self.assertIsNone(consumer.handle(session,0x3E80,self.raw(fixture,item,**changes))); self.unchanged(mall,before,saved)
            raw = self.raw(fixture,item)
            self.assertIsNone(consumer.handle(session,0x3E81,raw)); self.assertIsNone(consumer.handle(session,0x3E80,b''))
            with self.assertRaises(ValueError): consumer.handle(session,0x3E80,raw[:-1])
            self.unchanged(mall,before,saved)
            state = deepcopy(before); state.items[state.items.index(item)] = replace(item,expire_time=int(fixture.wall[0]))
            mall.store._commit(state); mall._restore()
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertLess(result(consumer.handle(session,0x3E80,self.raw(fixture,item))),0); self.unchanged(mall,before,saved)
        session.close()

    def test_actual_source_bound_silver_market_and15_of500_soul_activate_original_shenbing(self):
        from native_market import Market
        fixture,session,mall,base = self.make_fixture()
        for flags in (0,1):
            self.source(fixture,session,mall,base,flags)
            self.assertEqual(mall.store.state.wallets['shenbing_soul'],500)
            self.shenbing(fixture,session,mall,dict(action='activate_shenbing',value=1),failure=True)
            self.assertEqual(mall.store.state.wallets['shenbing_soul'],485)
            market = Market(mall,'phase102-source-money',lambda *a,**k:None,role=session.role,clock=lambda:fixture.mono[0])
            market.handle_request(0x37DE,self.packet(fixture,0x37DE,struct.pack('>BQI',1,0,4190)))
            before = deepcopy(mall.store.state)
            raw = self.packet(fixture,0x37DE,struct.pack('>BQIiI',2,0,4190,10253,1))
            replies = market.handle_request(0x37DE,raw)
            ack, = [p for p in replies if int.from_bytes(p[4:8],'big')==0x37DD and p[12]==2]
            self.assertEqual(struct.unpack_from('>i',ack,len(ack)-4)[0],0)
            self.assertEqual(mall.store.state.wallets,dict(before.wallets,bound_silver=9990000))
            self.assertTrue(any(i.template_id==4021001 for i in mall.store.state.items))
            after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            market.handle_request(0x37DE,raw); self.unchanged(mall,after,saved)
            session,mall = self.cold(fixture,session,mall)
        session.close()
