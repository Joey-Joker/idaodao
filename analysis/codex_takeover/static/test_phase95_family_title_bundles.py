"""三种江湖礼包、永久称号与实际群侠令个人帮贡链；角色只写系统Temp。"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gm_core import execute
from money_protocol import build_money_sync
from native_items import NormalItem, build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_MONEY, Offer
from native_social import _family_contribution
import family_contribution_item as contribution
import family_protocol
from static import test_phase58_growth_bundles as growth
from static import test_phase87_essence_bundles as fixed
from static import test_phase93_fashion_bundles as titles
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT/'phase95_family_title_bundles_baseline_20261202.json'
LEAF = 3000008


class FamilyTitleRules(unittest.TestCase):
    setUp = fixed.EssenceBundleRules.setUp
    connect = fixed.EssenceBundleRules.connect
    test_every_source_save_failure_and_same_request_retry = fixed.EssenceBundleRules.test_every_source_save_failure_and_same_request_retry
    test_original_levels_batch_bag_slots_and_exact_cooldowns = fixed.EssenceBundleRules.test_original_level_batch_aggregated_bag_slots_and_exact_cooldowns
    test_strict_source_scripts_all_lifetimes_and_protected_title_definitions = titles.FashionBundleRules.test_strict_scripts_all_lifetimes_and_both_title_resource_guards

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules,cls.mall_catalog = load_catalog(),MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_exact_six_additions_all3799_previous_rules_original_eight_rows_and_contribution_contract(self):
        expected = self.baseline['expected_rules']|self.baseline['original_title_rules']
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3805,2645))
        self.assertEqual(len(self.baseline['original_rows']),8)
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),set(expected))
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-set(self.baseline['expected_rules']))
        for key,value in expected.items():self.assertEqual(self.rules['items'][key],value,key)
        for key,value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        self.assertEqual(contribution.rule(),self.baseline['original_contribution_rule'])
        self.assertEqual((contribution.TOKENS[LEAF],contribution.RESTRICTED_BUFFS),((50,50),(30001,30002,3401)))
        products = json.loads((ROOT/'static/mall/catalog.json').read_bytes())['products']
        self.assertFalse(any(i['template_id'] in self.baseline['registration_ids'] for p in products for i in p['items']))

    def test_all_three_both_flags_default_single_exact_two_wallets_38_slot_wire_replay_and_cold(self):
        for key,rule in self.baseline['expected_rules'].items():
            for flags in (0,1):
                for batch in (0,1):
                    with self.subTest(source=key,flags=flags,batch=batch):
                        label = f'{key}-{flags}-{batch}'
                        mall,gifts,_ = self.connect(int(key),flags=flags,label=label)
                        mall.money_template = build_money_sync(mall.actor,range(1000,1038),negative=range(38),
                            weekly=[(i,i+1,i+2,i+3,i+4,i+5) for i in range(38)])
                        before = deepcopy(mall.store.state);wire = bytearray(mall.money())
                        raw = request(batch=batch,slot=7,actor=mall.actor,indices=(),amounts=())
                        replies = gifts.handle_request(0x3E80,raw)
                        self.assertEqual(result(replies),0)
                        self.assertEqual(fixed.totals(mall.store.state.items),Counter({g['template_id']:g['count'] for g in rule['grants']}))
                        self.assertTrue(all((i.flags,i.expire_time,i.expire_duration)==(1,0,0) for i in mall.store.state.items))
                        wallets = dict(before.wallets)
                        for grant in rule['wallet_grants']:
                            currency = grant['currency']
                            wallets[currency] = wallets.get(currency,0)+grant['count']
                            struct.pack_into('>Q',wire,20+{'bound_silver':1,'bound_points':2}[currency]*8,wallets[currency])
                        self.assertEqual(mall.store.state.wallets,wallets);self.assertIn(bytes(wire),replies)
                        self.assertIn(build_used(int(key),1,1),replies)
                        for field,value in vars(before).items():
                            if field not in {'items','wallets','receipts','gift_ready_at','next_guid'}:
                                self.assertEqual(getattr(mall.store.state,field),value,field)
                        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                        self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
                        self.assertEqual(mall.store.state,after);self.assertEqual(mall.store.path.read_bytes(),saved)
                        cold,handler,_ = self.connect(int(key),flags=flags,label=label)
                        after.items.sort(key=lambda i:i.position)
                        self.assertEqual(cold.store.state,after)
                        self.assertEqual(result(handler.handle_request(0x3E80,raw)),0)
                        self.assertEqual(cold.store.path.read_bytes(),saved)

    def test_every_source_both_wallet_exact_caps_and_one_over(self):
        for key,rule in self.baseline['expected_rules'].items():
            for grant in rule['wallet_grants']:
                currency,credit = grant['currency'],grant['count']
                maximum = MAX_MONEY if currency=='bound_points' else 500000000000
                for extra in (0,1):
                    with self.subTest(source=key,currency=currency,extra=extra):
                        mall,gifts,_ = self.connect(int(key),label=f'{key}-{currency}-{extra}')
                        state = deepcopy(mall.store.state);state.wallets[currency] = maximum-credit+extra
                        mall.store._commit(state);mall._restore()
                        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                        code = result(gifts.handle_request(0x3E80,request(slot=7,actor=mall.actor,indices=(),amounts=())))
                        if extra:
                            self.assertLess(code,0);self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
                        else:
                            self.assertEqual(code,0);self.assertEqual(mall.store.state.wallets[currency],maximum)


class FamilyPermanentTitleRules(unittest.TestCase):
    setUpClass = classmethod(FamilyTitleRules.setUpClass.__func__)
    setUp = fixed.EssenceBundleRules.setUp
    connect = fixed.EssenceBundleRules.connect
    test_all_three_titles_both_flags_default_single_full_state_io_retry_wire_and_cold = titles.FashionTitleRules.test_all9_titles_both_flags_default_single_full_state_io_retry_wire_and_cold
    test_all_three_existing_titles_duplicate_batch_and_level_rejection_keep_items = titles.FashionTitleRules.test_all9_existing_titles_duplicate_batch_and_level_rejection_keep_items


class FamilyTitleSessions(unittest.TestCase):
    enter = titles.FashionBundleSessions.enter
    packet = fixed.EssenceBundleSessions.packet
    unchanged = fixed.EssenceBundleSessions.unchanged
    title = titles.FashionBundleSessions.title
    use_request = titles.FashionBundleSessions.use_request

    @classmethod
    def setUpClass(cls):cls.baseline = json.loads(BASELINE.read_bytes())

    def make_fixture(self,*,family=True):
        return growth.GrowthBundleSessionTests.make_fixture(self,family=family)

    def cold(self,fixture,session,mall):
        from vitality_state import advance
        from identity_vitality_policy import player_schedule
        from achievement_state import record_login
        expected = deepcopy(mall.store.state)
        record_login(expected,fixture.wall[0])
        expected.identity['vitality'] = advance(expected.identity['vitality'],int(fixture.wall[0]),
            player_schedule(expected,session.identity._base_schedule))
        expected.items.sort(key=lambda i:i.position);expected.equipped.sort(key=lambda i:i.position)
        remaining = {tid:round((end-fixture.mono[0])*1000) for tid,end in expected.gift_ready_at.items()}
        expected.gift_ready_at = {tid:fixture.mono[0]+ms/1000 for tid,ms in remaining.items() if ms>0}
        nonce = session.session_nonce
        session.close();session,mall = self.enter(fixture)
        self.assertNotEqual(session.session_nonce,nonce);self.assertEqual(mall.store.state,expected)
        return session,mall

    def source(self,fixture,session,mall,base,box,flags):
        mall.store._commit(deepcopy(base));mall._restore()
        execute(mall,dict(action='grant',template_id=box,count=1,bound=flags),f'{box*10+flags:032x}')
        fixture.mono[0] += 1;fixture.use(session,mall,box)
        rule = self.baseline['expected_rules'][str(box)]
        self.assertEqual(fixed.totals(mall.store.state.items),fixed.totals(base.items)+Counter({g['template_id']:g['count'] for g in rule['grants']}))
        wallets = dict(base.wallets)
        for grant in rule['wallet_grants']:wallets[grant['currency']] += grant['count']
        self.assertEqual(mall.store.state.wallets,wallets)
        self.assertTrue(all(i.flags&1 for i in mall.store.state.items if i.template_id in {g['template_id'] for g in rule['grants']}))

    def use_token(self,fixture,session,mall,item,quantity,*,failure=False):
        raw = self.use_request(fixture,item,quantity)
        amount = quantity or 1
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        family = deepcopy(session.social.family_for(fixture.actor));key = f"{family['id']:016x}"
        expected = deepcopy(before);expected.items.remove(item)
        if item.count>amount:expected.items.append(replace(item,count=item.count-amount))
        expected.social['item_contributions'][key] = expected.social['item_contributions'].get(key,0)+50*amount
        expected.gift_ready_at[LEAF] = fixture.mono[0]+0.05
        bound = int(bool(item.flags&1));offer = Offer(f'familycont.{LEAF}',LEAF,1,'points',0,bound)
        token = 'familycont.'+session.session_nonce+'.'+sha256(raw).hexdigest()
        expected.receipts[token] = dict(lines=[dict(asdict(offer),quantity=amount)])
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase95 contribution save')) as failed:
                with self.assertRaises(OSError):session.handle_request(0x3E80,raw)
            self.assertTrue(failed.called);self.unchanged(mall,before,saved)
        replies = session.handle_request(0x3E80,raw)
        self.assertEqual(result(replies),0);self.assertEqual(mall.store.state,expected)
        total = _family_contribution(before.social,key)+50*amount
        self.assertIn(family_protocol.build_self_contribution(total,notify=True),replies)
        self.assertIn(build_used(LEAF,amount,bound),replies)
        projected = deepcopy(family)
        member = next(m for m in projected['members'] if m['id']==fixture.actor);member['contribution'] = total
        self.assertEqual(session.social.family_for(fixture.actor),projected)
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80,raw)),0);self.unchanged(mall,after,saved)
        query = self.packet(fixture,family_protocol.SELF_CONT_REQ,bytes(1))
        self.assertEqual(session.handle_request(family_protocol.SELF_CONT_REQ,query),[family_protocol.build_self_contribution(total)])
        self.unchanged(mall,after,saved)
        return raw

    def recover_receipt(self,fixture,session,mall,nonce,raw):
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertIsNone(contribution.handle(session,0x3E80,raw,replay_only=True))
        original = SimpleNamespace(social=session.social,session_nonce=nonce)
        self.assertEqual(result(contribution.handle(original,0x3E80,raw,replay_only=True)),0)
        self.unchanged(mall,before,saved)

    def test_all_three_actual_sources_both_flags_title_and_all_tokens_io_replay_and_complete_cold(self):
        fixture,session,mall,base = self.make_fixture()
        seen = set()
        for box in self.baseline['candidate_ids']:
            for flags in (0,1):
                with self.subTest(source=box,flags=flags):
                    self.source(fixture,session,mall,base,box,flags)
                    session,mall = self.cold(fixture,session,mall)
                    self.title(fixture,session,mall,failure=bool(flags))
                    fixture.mono[0] += 1
                    item = next(i for i in mall.store.state.items if i.template_id==LEAF)
                    raw = self.use_token(fixture,session,mall,item,item.count,failure=bool(flags));nonce = session.session_nonce
                    self.assertEqual(fixed.totals(mall.store.state.items)[LEAF],0)
                    seen.update(g['template_id'] for g in self.baseline['expected_rules'][str(box)]['grants'])
                    session,mall = self.cold(fixture,session,mall)
                    self.recover_receipt(fixture,session,mall,nonce,raw)
        self.assertEqual(seen,set(self.baseline['direct_reward_ids']))
        session.close()

    def test_every_actual_source_both_flags_split_second_guid_consumes_in_full_bag_and_cold(self):
        fixture,session,mall,base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            for flags in (0,1):
                self.source(fixture,session,mall,base,box,flags)
                state = deepcopy(mall.store.state);first = next(i for i in state.items if i.template_id==LEAF)
                state.items.remove(first);state.items.append(replace(first,count=1))
                free = next(p for p in range(state.bag_slots) if p not in {i.position for i in state.items})
                second = replace(first,count=first.count-1,position=free,guid=mall.store.allocate_guid(state,{i.guid for i in state.items}))
                state.items.append(second)
                for pos in range(state.bag_slots):
                    if pos not in {i.position for i in state.items}:
                        guid = mall.store.allocate_guid(state,{i.guid for i in state.items});state.items.append(NormalItem(2002018,guid,9999,pos))
                mall.store._commit(state);mall._restore()
                self.assertEqual(len(state.items),state.bag_slots)
                fixture.mono[0] += 1
                self.use_token(fixture,session,mall,second,second.count,failure=True)
                self.assertIn(replace(first,count=1),mall.store.state.items)
                self.assertFalse(any(i.guid==second.guid for i in mall.store.state.items))
                self.assertEqual(len(mall.store.state.items),state.bag_slots-1)
                session,mall = self.cold(fixture,session,mall)
        session.close()

    def test_actual_sources_missing_family_original_buffs_duel_and_request_guards_preserve_everything(self):
        fixture,session,mall,base = self.make_fixture(family=False)
        for box in self.baseline['candidate_ids']:
            self.source(fixture,session,mall,base,box,1)
            item = next(i for i in mall.store.state.items if i.template_id==LEAF)
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            replies = session.handle_request(0x3E80,self.use_request(fixture,item,item.count))
            self.assertLess(result(replies),0);self.assertIn('加入帮派后'.encode(),b''.join(replies))
            self.unchanged(mall,before,saved)
        session.close()
        fixture,session,mall,base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            self.source(fixture,session,mall,base,box,1)
            item = next(i for i in mall.store.state.items if i.template_id==LEAF)
            entry = session.active[0].entry_skills
            for buff in contribution.RESTRICTED_BUFFS:
                before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                state = {'buffs':{str(fixture.actor):{str(buff):{'until':entry.clock()+10}}}}
                with patch.object(entry,'state',state):
                    self.assertLess(result(session.handle_request(0x3E80,self.use_request(fixture,item,1))),0)
                self.unchanged(mall,before,saved)
            owner = SimpleNamespace(lease=SimpleNamespace(token='phase95-duel'),manager=SimpleNamespace(relations=SimpleNamespace(members={'phase95-duel'})))
            context = SimpleNamespace(social=session.social,session_nonce=session.session_nonce,player_combat=owner,active=session.active)
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            replies = contribution.handle(context,0x3E80,self.use_request(fixture,item,1))
            self.assertLess(result(replies),0);self.assertIn('决斗'.encode(),b''.join(replies));self.unchanged(mall,before,saved)
            for batch in (item.count+1,1000):
                self.assertLess(result(session.handle_request(0x3E80,self.use_request(fixture,item,batch))),0)
                self.unchanged(mall,before,saved)
            for raw in (self.use_request(fixture,item,1,actor=fixture.actor+1),self.use_request(fixture,item,1,container=3)):
                self.assertIsNone(contribution.handle(session,0x3E80,raw));self.unchanged(mall,before,saved)
            raw = bytearray(self.use_request(fixture,item,1));raw[28] = 7
            self.assertLess(result(contribution.handle(session,0x3E80,bytes(raw))),0);self.unchanged(mall,before,saved)
        session.close()

    def test_every_actual_source_total_contribution_exact_int31_cap_one_over_io_and_cold(self):
        fixture,session,mall,base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            for flags in (0,1):
                for extra in (0,1):
                    self.source(fixture,session,mall,base,box,flags)
                    item = next(i for i in mall.store.state.items if i.template_id==LEAF)
                    key = f"{session.social.family_for(fixture.actor)['id']:016x}"
                    state = deepcopy(mall.store.state);state.social['item_contributions'][key] = 2**31-1-50*item.count+extra
                    mall.store._commit(state);mall._restore()
                    before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                    fixture.mono[0] += 1
                    fixture.wall[0] += 1
                    if extra:
                        self.assertLess(result(session.handle_request(0x3E80,self.use_request(fixture,item,item.count))),0)
                        self.unchanged(mall,before,saved)
                    else:
                        self.use_token(fixture,session,mall,item,item.count,failure=True)
                        self.assertEqual(_family_contribution(mall.store.state.social,key),2**31-1)
                    session,mall = self.cold(fixture,session,mall)
        session.close()

    def test_actual_sources_both_flags_default_single_and_cold49ms_reject50ms_accept(self):
        fixture,session,mall,base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            for flags in (0,1):
                for batch in (0,1):
                    self.source(fixture,session,mall,base,box,flags)
                    fixture.mono[0] += 1
                    item = next(i for i in mall.store.state.items if i.template_id==LEAF)
                    raw = self.use_token(fixture,session,mall,item,batch);nonce = session.session_nonce
                    due,wall = mall.store.state.gift_ready_at[LEAF],fixture.wall[0]
                    fixture.mono[0] = due-.001;fixture.wall[0] = wall+.049
                    session,mall = self.cold(fixture,session,mall)
                    self.recover_receipt(fixture,session,mall,nonce,raw)
                    item = next(i for i in mall.store.state.items if i.template_id==LEAF)
                    before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                    self.assertLess(result(session.handle_request(0x3E80,self.use_request(fixture,item,item.count))),0)
                    self.unchanged(mall,before,saved)
                    fixture.mono[0] = due;fixture.wall[0] = wall+.05
                    session,mall = self.cold(fixture,session,mall)
                    self.use_token(fixture,session,mall,next(i for i in mall.store.state.items if i.template_id==LEAF),item.count,failure=True)
                    session,mall = self.cold(fixture,session,mall)
        session.close()

    def test_each_source_actual50_63_100_copies_produce999_stack_batch1000_reject999_commit_and_cold(self):
        fixture,session,mall,base = self.make_fixture()
        for box,copies in ((1001841,50),(1001842,63),(1001843,100)):
            mall.store._commit(deepcopy(base));mall._restore()
            execute(mall,dict(action='grant',template_id=box,count=copies,bound=1),f'{box+950000000:032x}')
            for _ in range(copies):
                fixture.mono[0] += .25;fixture.wall[0] += .25;fixture.use(session,mall,box)
            rule = self.baseline['expected_rules'][str(box)]
            per = next(g['count'] for g in rule['grants'] if g['template_id']==LEAF)
            self.assertEqual(fixed.totals(mall.store.state.items)[LEAF],per*copies)
            for grant in rule['wallet_grants']:
                self.assertEqual(mall.store.state.wallets[grant['currency']],base.wallets[grant['currency']]+copies*grant['count'])
            item, = [i for i in mall.store.state.items if i.template_id==LEAF and i.count==999]
            self.assertTrue(item.flags&1)
            fixture.mono[0] += 1;fixture.wall[0] += 1
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertLess(result(session.handle_request(0x3E80,self.use_request(fixture,item,1000))),0);self.unchanged(mall,before,saved)
            raw = self.use_token(fixture,session,mall,item,999,failure=True);nonce = session.session_nonce
            self.assertEqual(fixed.totals(mall.store.state.items)[LEAF],per*copies-999)
            key = f"{session.social.family_for(fixture.actor)['id']:016x}"
            self.assertEqual(_family_contribution(mall.store.state.social,key),49950)
            session,mall = self.cold(fixture,session,mall);self.recover_receipt(fixture,session,mall,nonce,raw)
        session.close()
