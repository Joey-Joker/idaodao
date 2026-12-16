"""九种时装礼包的原称号、染色、修为、足迹和极乐花完整来源链。"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gm_core import execute
from native_items import NormalItem, build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from static import test_phase87_essence_bundles as prior
from static import test_phase90_dye_title_bundles as dyes
from static import test_phase92_muyu_bundles as muyu
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT/'phase93_fashion_bundles_baseline_20261202.json'


class FashionBundleRules(unittest.TestCase):
    setUp = prior.EssenceBundleRules.setUp
    connect = prior.EssenceBundleRules.connect
    test_all_flags_default_single_rewards_money_wire_replay_and_cold = prior.EssenceBundleRules.test_both_flags_default_single_duplicate_grants_money_wire_replay_and_cold
    test_every_source_save_failure_and_same_request_retry = prior.EssenceBundleRules.test_every_source_save_failure_and_same_request_retry
    test_original_wallet_exact_caps_and_one_over = prior.EssenceBundleRules.test_every_wallet_exact_cap_and_one_over
    test_original_levels_batch_bag_slots_and_exact_cooldowns = prior.EssenceBundleRules.test_original_level_batch_aggregated_bag_slots_and_exact_cooldowns

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules,cls.mall_catalog = load_catalog(),MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_exact18_additions_all3773_old_rules_original37_rows_and_consumers(self):
        expected = self.baseline['expected_rules']|self.baseline['original_title_rules']
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3791,2652))
        self.assertEqual(len(self.baseline['original_rows']),37)
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),set(expected))
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-set(expected))
        for key,value in expected.items():
            self.assertEqual(self.rules['items'][key],value,key)
        for key,value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        for key,value in self.baseline['existing_consumer_rules'].items():
            self.assertEqual(self.rules['items'][key],value,key)
        self.assertEqual(self.rules['items']['1801106']['wallet_capacity_checks'][0]['required'],3000000)
        self.assertEqual(self.rules['items']['1801106']['wallet_grants'],[dict(currency='bound_silver',count=5000000)])
        products = json.loads((ROOT/'static/mall/catalog.json').read_bytes())['products']
        self.assertFalse(any(i['template_id'] in self.baseline['registration_ids'] for p in products for i in p['items']))

    def test_strict_scripts_all_lifetimes_and_both_title_resource_guards(self):
        import charm_reward_items as titles
        dyes.DyeBundleRules.test_strict_parent_scripts_every_item_lifetime_and_title_resource_integrity(self)
        read = Path.read_bytes
        with patch.object(Path,'read_bytes',lambda p:b'{}' if p==titles.FASHION_TITLES else read(p)):
            with self.assertRaisesRegex(ValueError,'Original fashion bundle title definitions changed'):
                titles.apply_rules(deepcopy(self.rules))


class FashionTitleRules(unittest.TestCase):
    setUpClass = classmethod(FashionBundleRules.setUpClass.__func__)
    setUp = prior.EssenceBundleRules.setUp
    connect = prior.EssenceBundleRules.connect
    test_all9_titles_both_flags_default_single_full_state_io_retry_wire_and_cold = dyes.TitleRules.test_all12_titles_both_flags_default_single_full_state_io_retry_wire_and_cold
    test_all9_existing_titles_duplicate_batch_and_level_rejection_keep_items = dyes.TitleRules.test_all12_existing_titles_duplicate_batch_and_level_rejection_keep_items


class FashionBundleSessions(unittest.TestCase):
    enter = muyu.MuyuSessions.enter
    make_fixture = dyes.DyeBundleSessions.make_fixture
    packet = prior.EssenceBundleSessions.packet
    cold = prior.EssenceBundleSessions.cold
    unchanged = prior.EssenceBundleSessions.unchanged
    fashion_action = dyes.DyeBundleSessions.fashion_action
    collect_wear = dyes.DyeBundleSessions.collect_wear
    title = dyes.DyeBundleSessions.title
    dye_raw = dyes.DyeBundleSessions.dye_raw
    dye_error = dyes.DyeBundleSessions.dye_error
    apply_dye = dyes.DyeBundleSessions.apply_dye
    use_request = muyu.MuyuSessions.use_request
    spend = muyu.MuyuSessions.spend

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def source(self,fixture,session,mall,base,box,flags):
        mall.store._commit(deepcopy(base));mall._restore()
        execute(mall,dict(action='grant',template_id=box,count=1,bound=flags),f'{box*10+flags:032x}')
        fixture.mono[0] += 1
        fixture.use(session,mall,box)
        rule = self.baseline['expected_rules'][str(box)]
        self.assertEqual(prior.totals(mall.store.state.items),prior.totals(base.items)+Counter({g['template_id']:g['count'] for g in rule['grants']}))
        self.assertEqual(mall.store.state.wallets['bound_silver'],base.wallets['bound_silver']+sum(w['count'] for w in rule['wallet_grants']))

    def pills(self,fixture,session,mall,*,failure=False):
        item = next(i for i in mall.store.state.items if i.template_id==150021)
        self.assertEqual(item.count,6)
        fixture.mono[0] += 1;raw = self.use_request(fixture,item,item.count)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        expected = deepcopy(before);expected.items.remove(item)
        expected.wallets['xiuwei'] += 500000*item.count
        offer = Offer('use.150021.1.0',150021,1,'points',0,1)
        expected.receipts['gift.'+session.gifts.nonce+'.'+sha256(raw).hexdigest()] = dict(lines=[dict(asdict(offer),quantity=item.count)])
        expected.gift_ready_at = {tid:end for tid,end in before.gift_ready_at.items() if end>fixture.mono[0]}
        expected.gift_ready_at[150021] = fixture.mono[0]+0.2
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase93 pill save')) as failed:
                self.assertLess(result(session.handle_request(0x3E80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(mall,before,saved)
        replies = session.handle_request(0x3E80,raw)
        self.assertEqual(result(replies),0);self.assertEqual(mall.store.state,expected)
        self.assertIn(build_used(150021,6,1),replies)
        self.assertEqual([struct.unpack_from('>Q',p,12)[0] for p in replies if int.from_bytes(p[4:8],'big')==0xD39],[expected.wallets['xiuwei']])
        saved = mall.store.path.read_bytes();session.handle_request(0x3E80,raw);self.unchanged(mall,expected,saved)

    def timed(self,fixture,session,mall,tid,*,failure=False):
        import native_bliss_flower as flower
        item = next(i for i in mall.store.state.items if i.template_id==tid)
        rule = session.gifts.catalog['items'][str(tid)]
        fixture.mono[0] += 1;raw = self.use_request(fixture,item)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        expected = deepcopy(before);expected.items.remove(item)
        if item.count>1:
            expected.items.append(replace(item,count=item.count-1))
        if tid==flower.ITEM:
            self.assertEqual(item.count,5)
            expected.bliss_flower_started_at = int(fixture.wall[0])
            effects = {flower.OPENING:10000,flower.LINGERING:86400000}
        else:
            self.assertEqual(rule['mode'],'native_footprint')
            self.assertEqual(rule['footprint_duration'],604800)
            expected.footprints = {rule['footprint']:int(fixture.wall[0])+604800}
            effects = {rule['footprint']:604800000}
        bound = int(bool(item.flags&1) or rule['binding'] in (1,2))
        offer = Offer(f'use.{tid}.{bound}.0',tid,1,'points',0,bound)
        expected.receipts['gift.'+session.gifts.nonce+'.'+sha256(raw).hexdigest()] = dict(lines=[dict(asdict(offer),quantity=1)])
        expected.gift_ready_at = {t:end for t,end in before.gift_ready_at.items() if end>fixture.mono[0]}
        expected.gift_ready_at[tid] = fixture.mono[0]+rule['cooldown_ms']/1000
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase93 timed appearance save')) as failed:
                self.assertLess(result(session.handle_request(0x3E80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(mall,before,saved)
        replies = session.handle_request(0x3E80,raw)
        self.assertEqual(result(replies),0);self.assertEqual(mall.store.state,expected)
        self.assertIn(build_used(tid,1,bound),replies)
        added = {struct.unpack_from('>I',p,24)[0]:struct.unpack_from('>I',p,41)[0] for p in replies if int.from_bytes(p[4:8],'big')==0x161}
        self.assertEqual(added,effects)
        saved = mall.store.path.read_bytes();session.handle_request(0x3E80,raw);self.unchanged(mall,expected,saved)
        return raw

    def test_all_nine_sources_both_flags_every_reward_io_retry_replay_and_full_cold(self):
        from native_gifts import Gifts
        fixture,session,mall,base = self.make_fixture()
        seen = set()
        for box in self.baseline['candidate_ids']:
            for flags in (0,1):
                with self.subTest(box=box,flags=flags):
                    self.source(fixture,session,mall,base,box,flags)
                    session,mall = self.cold(fixture,session,mall)
                    self.collect_wear(fixture,session,mall,failure=bool(flags))
                    self.title(fixture,session,mall,failure=bool(flags))
                    self.pills(fixture,session,mall,failure=bool(flags))
                    self.spend(fixture,session,mall,failure=bool(flags))
                    self.assertEqual(mall.store.state.wallets['xiuwei'],2999999)
                    replays = []
                    for grant in self.baseline['expected_rules'][str(box)]['grants']:
                        tid = grant['template_id'];seen.add(tid)
                        if str(tid) in self.baseline['original_dye_consumers']:
                            self.apply_dye(fixture,session,mall,tid,save=False,failure=bool(flags))
                            replays.append((0x48A,self.apply_dye(fixture,session,mall,tid,failure=bool(flags))))
                        elif tid==150021 or str(tid) in self.baseline['original_title_items'] or str(tid) in self.baseline['original_fashions']:
                            continue
                        else:
                            replays.append((0x3E80,self.timed(fixture,session,mall,tid,failure=bool(flags))))
                    gift_nonce = session.gifts.nonce
                    session,mall = self.cold(fixture,session,mall)
                    recovered = Gifts(mall,fixture.role,gift_nonce,session.gifts.emit,
                        catalog=session.gifts.catalog,timed_appearance=session.timed_appearance)
                    after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                    for mid,raw in replays:
                        if mid==0x3E80:
                            self.assertIsNone(session.gifts.replay_request(raw))
                        replies = session.handle_request(mid,raw) if mid==0x48A else recovered.replay_request(raw)
                        self.assertEqual(self.dye_error(replies) if mid==0x48A else result(replies),0)
                        self.unchanged(mall,after,saved)
        self.assertEqual(seen,set(self.baseline['direct_reward_ids']))
        session.close()

    def test_actual_four_dyes_shortage_wrong_color_unowned_full_bag_and_bound_first(self):
        fixture,session,mall,base = self.make_fixture()
        for box,tid in ((1801106,2490093),(2490581,2490152),(3000241,3000173),(3000242,2490092)):
            self.source(fixture,session,mall,base,box,1)
            self.collect_wear(fixture,session,mall)
            opened = deepcopy(mall.store.state)
            for mode in ('shortage','unowned','wrong_color'):
                state = deepcopy(opened)
                if mode=='shortage':
                    state.items = [i for i in state.items if i.template_id!=tid]
                elif mode=='unowned':
                    del state.fashion_owned[386];state.fashion_sets = {};state.fashion_active = 0
                mall.store._commit(state);mall._restore()
                wire = struct.pack('>Bi',2,4)+bytes(33) if mode=='wrong_color' else None
                raw = self.dye_raw(fixture,tid,wire=wire)
                before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                self.assertLess(self.dye_error(session.handle_request(0x48A,raw)),0)
                self.unchanged(mall,before,saved)
            mall.store._commit(deepcopy(opened));mall._restore()
            if tid!=2490092:
                execute(mall,dict(action='grant',template_id=tid,count=3,bound=0),f'{box+930000000:032x}')
            state = deepcopy(mall.store.state)
            unbound = [i for i in state.items if i.template_id==tid and not i.flags&1]
            self.assertEqual(bool(unbound),tid!=2490092)
            for pos in range(state.bag_slots):
                if pos not in {i.position for i in state.items}:
                    guid = mall.store.allocate_guid(state,{i.guid for i in state.items})
                    state.items.append(NormalItem(2002018,guid,9999,pos))
            mall.store._commit(state);mall._restore()
            self.assertEqual(len(mall.store.state.items),state.bag_slots)
            self.apply_dye(fixture,session,mall,tid,failure=True)
            self.assertTrue(all(i in mall.store.state.items for i in unbound))
            session,mall = self.cold(fixture,session,mall)
        session.close()

    def test_actual_flower_source_duplicate_and_cold_replay_never_renews_opening(self):
        import native_bliss_flower as flower
        from native_gifts import Gifts
        from vitality_state import advance
        from identity_vitality_policy import player_schedule
        from achievement_state import record_login

        def cold_at_wall(session,mall):
            expected = deepcopy(mall.store.state)
            record_login(expected,fixture.wall[0])
            expected.identity['vitality'] = advance(expected.identity['vitality'],int(fixture.wall[0]),
                player_schedule(expected,session.identity._base_schedule))
            expected.items.sort(key=lambda i:i.position);expected.equipped.sort(key=lambda i:i.position)
            expected.gift_ready_at = {tid:end for tid,end in expected.gift_ready_at.items() if end>fixture.mono[0]}
            nonce = session.gifts.nonce
            session.close();session,mall = self.enter(fixture)
            self.assertNotEqual(session.gifts.nonce,nonce)
            self.assertEqual(mall.store.state,expected)
            return session,mall

        fixture,session,mall,base = self.make_fixture()
        for flags in (0,1):
            self.source(fixture,session,mall,base,2490580,flags)
            session,mall = cold_at_wall(session,mall)
            raw = self.timed(fixture,session,mall,flower.ITEM,failure=True)
            started = mall.store.state.bliss_flower_started_at
            self.assertEqual(prior.totals(mall.store.state.items)[flower.ITEM],4)
            fixture.mono[0] += 1
            item = next(i for i in mall.store.state.items if i.template_id==flower.ITEM)
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertLess(result(session.handle_request(0x3E80,self.use_request(fixture,item))),0)
            self.unchanged(mall,before,saved)
            fixture.wall[0] += 13;fixture.mono[0] += 13
            gift_nonce = session.gifts.nonce
            session,mall = cold_at_wall(session,mall)
            session.timed_appearance.published.clear()
            recovered = Gifts(mall,fixture.role,gift_nonce,session.gifts.emit,
                catalog=session.gifts.catalog,timed_appearance=session.timed_appearance)
            after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertIsNone(session.gifts.replay_request(raw))
            replies = recovered.replay_request(raw)
            self.assertEqual(result(replies),0)
            self.unchanged(mall,after,saved)
            self.assertEqual(mall.store.state.bliss_flower_started_at,started)
            added = {struct.unpack_from('>I',p,24)[0]:struct.unpack_from('>I',p,41)[0] for p in replies if int.from_bytes(p[4:8],'big')==0x161}
            self.assertEqual(added,{flower.LINGERING:(86400-13)*1000})
        session.close()
