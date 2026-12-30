"""四种时装礼包、原永久称号、修为丹、四种七天足迹的来源消费链。"""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gm_core import execute
from native_items import build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from static import test_phase93_fashion_bundles as prior
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT/'phase94_remaining_fashion_bundles_baseline_20261202.json'


class RemainingFashionRules(unittest.TestCase):
    setUp = prior.FashionBundleRules.setUp
    connect = prior.FashionBundleRules.connect
    test_both_flags_default_single_rewards_money_wire_replay_and_cold = prior.FashionBundleRules.test_all_flags_default_single_rewards_money_wire_replay_and_cold
    test_every_source_save_failure_and_same_request_retry = prior.FashionBundleRules.test_every_source_save_failure_and_same_request_retry
    test_original_wallet_exact_caps_and_one_over = prior.FashionBundleRules.test_original_wallet_exact_caps_and_one_over
    test_original_levels_batch_bag_slots_and_exact_cooldowns = prior.FashionBundleRules.test_original_levels_batch_bag_slots_and_exact_cooldowns
    test_strict_scripts_lifetimes_and_protected_title_resources = prior.FashionBundleRules.test_strict_scripts_all_lifetimes_and_both_title_resource_guards

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules,cls.mall_catalog = load_catalog(),MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_exact8_additions_all3791_prior_rules_and21_original_rows(self):
        expected = self.baseline['expected_rules']|self.baseline['original_title_rules']
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3799,2648))
        self.assertEqual(len(self.baseline['original_rows']),21)
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),set(expected))
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-set(self.baseline['expected_rules']))
        for key,value in expected.items():
            self.assertEqual(self.rules['items'][key],value,key)
        for key,value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        for key,value in self.baseline['existing_consumer_rules'].items():
            self.assertEqual(self.rules['items'][key],value,key)
        products = json.loads((ROOT/'static/mall/catalog.json').read_bytes())['products']
        self.assertFalse(any(i['template_id'] in self.baseline['registration_ids'] for p in products for i in p['items']))
        for tid in (1801322,1801324):
            self.assertEqual(self.rules['items'][str(tid)]['wallet_capacity_checks'][0]['required'],3000000)
            self.assertEqual(self.rules['items'][str(tid)]['wallet_grants'],[dict(currency='bound_silver',count=5500000)])


class RemainingFashionTitleRules(unittest.TestCase):
    setUpClass = classmethod(RemainingFashionRules.setUpClass.__func__)
    setUp = prior.FashionTitleRules.setUp
    connect = prior.FashionTitleRules.connect
    test_all4_titles_both_flags_default_single_full_state_io_retry_wire_and_cold = prior.FashionTitleRules.test_all9_titles_both_flags_default_single_full_state_io_retry_wire_and_cold
    test_all4_existing_titles_duplicate_batch_and_level_rejection_keep_items = prior.FashionTitleRules.test_all9_existing_titles_duplicate_batch_and_level_rejection_keep_items


class RemainingFashionSessions(unittest.TestCase):
    enter = prior.FashionBundleSessions.enter
    make_fixture = prior.FashionBundleSessions.make_fixture
    packet = prior.FashionBundleSessions.packet
    cold = prior.FashionBundleSessions.cold
    unchanged = prior.FashionBundleSessions.unchanged
    source = prior.FashionBundleSessions.source
    fashion_action = prior.FashionBundleSessions.fashion_action
    collect_wear = prior.FashionBundleSessions.collect_wear
    title = prior.FashionBundleSessions.title
    dye_raw = prior.FashionBundleSessions.dye_raw
    dye_error = prior.FashionBundleSessions.dye_error
    apply_dye = prior.FashionBundleSessions.apply_dye
    timed = prior.FashionBundleSessions.timed
    use_request = prior.FashionBundleSessions.use_request
    spend = prior.FashionBundleSessions.spend

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def pills(self,fixture,session,mall,*,failure=False):
        item = next(i for i in mall.store.state.items if i.template_id==2500055)
        self.assertEqual(item.count,6)
        fixture.mono[0] += 1;raw = self.use_request(fixture,item,6)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        expected = deepcopy(before);expected.items.remove(item)
        expected.wallets['xiuwei'] += 3000000
        offer = Offer('use.2500055.1.0',2500055,1,'points',0,1)
        expected.receipts['gift.'+session.gifts.nonce+'.'+sha256(raw).hexdigest()] = dict(lines=[dict(asdict(offer),quantity=6)])
        expected.gift_ready_at = {tid:end for tid,end in before.gift_ready_at.items() if end>fixture.mono[0]}
        expected.gift_ready_at[2500055] = fixture.mono[0]+0.05
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase94 pill save')) as failed:
                self.assertLess(result(session.handle_request(0x3E80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(mall,before,saved)
        replies = session.handle_request(0x3E80,raw)
        self.assertEqual(result(replies),0);self.assertEqual(mall.store.state,expected)
        self.assertIn(build_used(2500055,6,1),replies)
        self.assertEqual([struct.unpack_from('>Q',p,12)[0] for p in replies if int.from_bytes(p[4:8],'big')==0xD39],[expected.wallets['xiuwei']])
        saved = mall.store.path.read_bytes();session.handle_request(0x3E80,raw);self.unchanged(mall,expected,saved)
        return raw

    def test_all_four_actual_sources_both_flags_every_consumer_io_replay_and_cold(self):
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
                    replays = []
                    for grant in self.baseline['expected_rules'][str(box)]['grants']:
                        tid = grant['template_id'];seen.add(tid)
                        if str(tid) in self.baseline['original_dye_consumers']:
                            self.apply_dye(fixture,session,mall,tid,save=False,failure=bool(flags))
                            replays.append((0x48A,self.apply_dye(fixture,session,mall,tid,failure=bool(flags))))
                        elif str(tid) in self.baseline['original_title_items'] or str(tid) in self.baseline['original_fashions']:
                            continue
                        elif tid==2500055:
                            replays.append((0x3E80,self.pills(fixture,session,mall,failure=bool(flags))))
                            self.spend(fixture,session,mall,failure=bool(flags))
                            self.assertEqual(mall.store.state.wallets['xiuwei'],2999999)
                        else:
                            replays.append((0x3E80,self.timed(fixture,session,mall,tid,failure=bool(flags))))
                    nonce = session.gifts.nonce
                    session,mall = self.cold(fixture,session,mall)
                    recovered = Gifts(mall,fixture.role,nonce,session.gifts.emit,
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

    def test_actual_pills_original_level_capacity_and_all_four_footprint_exclusions(self):
        import native_footprints
        from vitality_state import advance
        from identity_vitality_policy import player_schedule
        from achievement_state import record_login

        def cold_after_wait(session,mall):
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
        for box in (1001844,1001846):
            for mode in ('level','exact','over'):
                self.source(fixture,session,mall,base,box,1)
                item = next(i for i in mall.store.state.items if i.template_id==2500055)
                if mode=='level':
                    before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                    with patch.object(session.gifts,'role',dict(session.gifts.role,level=50)):
                        self.assertLess(result(session.handle_request(0x3E80,self.use_request(fixture,item,6))),0)
                    self.unchanged(mall,before,saved)
                else:
                    state = deepcopy(mall.store.state)
                    state.wallets['xiuwei'] = 30000000000-3000000+int(mode=='over')
                    mall.store._commit(state);mall._restore()
                    if mode=='exact':
                        self.pills(fixture,session,mall,failure=True)
                        self.assertEqual(mall.store.state.wallets['xiuwei'],30000000000)
                    else:
                        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                        self.assertLess(result(session.handle_request(0x3E80,self.use_request(fixture,item,6))),0)
                        self.unchanged(mall,before,saved)
        for box in self.baseline['candidate_ids']:
            self.source(fixture,session,mall,base,box,1)
            tid, = [g['template_id'] for g in self.baseline['expected_rules'][str(box)]['grants']
                if session.gifts.catalog['items'].get(str(g['template_id']),{}).get('mode')=='native_footprint']
            self.timed(fixture,session,mall,tid,failure=True)
            execute(mall,dict(action='grant',template_id=box,count=1,bound=1),f'{box+940000000:032x}')
            fixture.mono[0] += 1;fixture.use(session,mall,box)
            fixture.mono[0] += 3;fixture.wall[0] += 3
            item = next(i for i in mall.store.state.items if i.template_id==tid)
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            replies = session.handle_request(0x3E80,self.use_request(fixture,item))
            self.assertLess(result(replies),0);self.assertIn(native_footprints.BLOCKED.encode(),b''.join(replies))
            self.unchanged(mall,before,saved)
            session,mall = cold_after_wait(session,mall)
        session.close()
