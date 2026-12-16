from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gm_core import execute
from native_gifts import Gifts
from native_items import build_used
from native_mall_catalog import MallCatalog
import alliance_protocol
import family_contribution_item
import native_market
from static import test_phase87_essence_bundles as fixed
from static import test_phase95_family_title_bundles as family
from static import test_phase99_affix_fashion_bundles as previous
from static import test_phase102_renown_items as renown
from static import test_native_market as market_fixture
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase107_territory_bundles_baseline_20261202.json'
COIN, FAME, FAMILY = 20160010, 2500009, 3000008


class TerritoryRules(unittest.TestCase):
    setUp = fixed.EssenceBundleRules.setUp
    connect = fixed.EssenceBundleRules.connect
    test_source_failed_save_and_same_bytes_retry = fixed.EssenceBundleRules.test_every_source_save_failure_and_same_request_retry
    test_source_exact_wallet_capacity_and_one_over = fixed.EssenceBundleRules.test_every_wallet_exact_cap_and_one_over
    test_source_level_batch_bag_capacity_and_exact200ms = fixed.EssenceBundleRules.test_original_level_batch_aggregated_bag_slots_and_exact_cooldowns
    test_source_both_bindings_default_single_full38_wire_and_cold_replay = fixed.EssenceBundleRules.test_both_flags_default_single_duplicate_grants_money_wire_replay_and_cold
    test_strict_scripts_and_five_original_item_lifetimes = fixed.EssenceBundleRules.test_strict_scripts_and_every_source_reward_lifetime

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_only_two_parents_added_all3822_prior_rules_and_stock_guards_preserved(self):
        expected = self.baseline['expected_rules']
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (3824, 2629))
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']), set(expected))
        self.assertEqual(set(self.rules['unsupported']), set(self.baseline['prior_unsupported_ids'])-set(expected))
        for key, value in expected.items():
            self.assertEqual(self.rules['items'][key], value)
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)
        self.assertEqual(len(self.baseline['original_rows']), 5)
        self.assertEqual(family_contribution_item.rule(), self.baseline['original_contribution_rule'])
        market_case = market_fixture.MarketTests()
        market_case.setUpClass()
        market_case.setUp()
        self.addCleanup(market_case.tearDown)
        market = market_case.market
        for shelf in (11106, 11107, 11108, 24062):
            self.assertNotIn(shelf, market.offers)
            self.assertIn(shelf, market.rejected)


class TerritorySessions(unittest.TestCase):
    enter = family.FamilyTitleSessions.enter
    make_fixture = family.FamilyTitleSessions.make_fixture
    cold = family.FamilyTitleSessions.cold
    packet = family.FamilyTitleSessions.packet
    unchanged = family.FamilyTitleSessions.unchanged
    use_request = family.FamilyTitleSessions.use_request
    use_token = family.FamilyTitleSessions.use_token
    recover_family = family.FamilyTitleSessions.recover_receipt
    advance = previous.AffixFashionSessions.advance
    raw = renown.RenownSessions.raw
    use_fame = renown.RenownSessions.use
    recover_fame = renown.RenownSessions.recover

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def source(self, fixture, session, mall, box, flags):
        before = deepcopy(mall.store.state)
        execute(mall, dict(action='grant', template_id=box, count=1, bound=flags), f'{box*10+flags:032x}')
        self.advance(fixture)
        raw = fixture.use(session, mall, box)
        rule = self.baseline['expected_rules'][str(box)]
        expected = fixed.totals(before.items)+Counter({g['template_id']:g['count'] for g in rule['grants']})
        self.assertEqual(fixed.totals(mall.store.state.items), expected)
        self.assertEqual(mall.store.state.wallets, dict(before.wallets, bound_silver=before.wallets['bound_silver']+rule['wallet_grants'][0]['count']))
        for item in mall.store.state.items:
            if item.template_id in (COIN, FAME, FAMILY):
                self.assertEqual((item.flags, item.expire_time, item.expire_duration), (1, 0, 0))
        return raw

    def use_coins(self, fixture, session, mall, item, *, failure=False, raw=None):
        if raw is None:
            raw = self.raw(fixture, item, item.count)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        wire = bytearray(mall.money())
        expected_wallets = dict(before.wallets, tiankui=before.wallets.get('tiankui', 0)+20*item.count)
        struct.pack_into('>Q', wire, 20+9*8, expected_wallets['tiankui'])
        if failure:
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase107 coin save')) as failed:
                self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
            self.assertTrue(failed.called)
            self.unchanged(mall, before, saved)
        replies = session.handle_request(0x3E80, raw)
        self.assertEqual(result(replies), 0)
        self.assertEqual(mall.store.state.wallets, expected_wallets)
        self.assertEqual(mall.store.state.items, [i for i in before.items if i.guid != item.guid])
        self.assertIn(bytes(wire), replies)
        self.assertIn(build_used(COIN, item.count, 1), replies)
        achievements = deepcopy(before.achievements)
        achievements['counters']['1619'] = achievements['counters'].get('1619', 0)+20*item.count
        self.assertEqual(mall.store.state.achievements, achievements)
        for field, value in vars(before).items():
            if field not in {'items', 'wallets', 'gift_ready_at', 'receipts', 'achievements'}:
                self.assertEqual(getattr(mall.store.state, field), value, field)
        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, after, saved)
        return raw

    def test_actual_four_sources_all_rewards_consumed_io_hot_cold_and_original_receipts(self):
        for box in self.baseline['candidate_ids']:
            for flags in (0, 1):
                with self.subTest(box=box, flags=flags):
                    fixture, session, mall, base = self.make_fixture(family=box==1001127)
                    opening = self.source(fixture, session, mall, box, flags)
                    opening_nonce = session.gifts.nonce
                    session, mall = self.cold(fixture, session, mall)
                    replays = []
                    self.advance(fixture)
                    coin, = [i for i in mall.store.state.items if i.template_id==COIN]
                    coin_nonce = session.gifts.nonce
                    replays.append(self.use_coins(fixture, session, mall, coin, failure=True))
                    if box==1001128:
                        raw = self.packet(fixture, alliance_protocol.JOIN_REQUEST, bytes([0, 6]))
                        session.handle_request(alliance_protocol.JOIN_REQUEST, raw)
                    fame, = [i for i in mall.store.state.items if i.template_id==FAME]
                    self.advance(fixture)
                    fame_nonce = session.session_nonce
                    fame_raw = self.use_fame(fixture, session, mall, fame, fame.count, failure=True)
                    family_receipt = None
                    if box==1001127:
                        leaf, = [i for i in mall.store.state.items if i.template_id==FAMILY]
                        self.advance(fixture)
                        family_receipt = (session.session_nonce, self.use_token(fixture, session, mall, leaf, leaf.count, failure=True))
                        self.assertEqual(mall.store.state.social['item_contributions'],
                            {f"{session.social.family_for(fixture.actor)['id']:016x}":500})
                    self.assertFalse(any(i.template_id in (COIN, FAME, FAMILY) for i in mall.store.state.items))
                    self.assertEqual(mall.store.state.wallets['tiankui'], base.wallets.get('tiankui', 0)+(100 if box==1001127 else 200))
                    self.assertEqual(mall.store.state.renown['dwFame_cur_value'], base.renown['dwFame_cur_value']+(1500 if box==1001127 else 3000))
                    self.assertEqual(mall.store.state.wallets['bound_silver'], base.wallets['bound_silver']+(1000000 if box==1001127 else 7000000))
                    session, mall = self.cold(fixture, session, mall)
                    for nonce, requests in ((opening_nonce, [opening]), (coin_nonce, replays)):
                        recovered = Gifts(mall, fixture.role, nonce, session.gifts.emit, catalog=session.gifts.catalog)
                        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                        for raw in requests:
                            self.assertIsNone(session.gifts.replay_request(raw))
                            self.assertEqual(result(recovered.handle_request(0x3E80, raw)), 0)
                            self.unchanged(mall, before, saved)
                    self.recover_fame(session, mall, fame_nonce, fame_raw)
                    if family_receipt:
                        self.recover_family(fixture, session, mall, *family_receipt)
                    session.close()

    def test_actual_coin_limit_and_missing_alliance_family_guards_keep_source_rewards(self):
        for box in self.baseline['candidate_ids']:
            fixture, session, mall, _ = self.make_fixture(family=False)
            self.source(fixture, session, mall, box, 1)
            fame, = [i for i in mall.store.state.items if i.template_id==FAME]
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertLess(result(session.handle_request(0x3E80, self.raw(fixture, fame, fame.count))), 0)
            self.unchanged(mall, before, saved)
            if box==1001127:
                leaf, = [i for i in mall.store.state.items if i.template_id==FAMILY]
                self.assertLess(result(session.handle_request(0x3E80, self.use_request(fixture, leaf, leaf.count))), 0)
                self.unchanged(mall, before, saved)
            coin, = [i for i in mall.store.state.items if i.template_id==COIN]
            maximum = session.gifts.catalog['items'][str(COIN)]['wallet_capacity_checks'][0]['maximum']
            state = deepcopy(mall.store.state)
            state.wallets['tiankui'] = maximum-20*coin.count+1
            mall.store._commit(state)
            mall._restore()
            raw = self.raw(fixture, coin, coin.count)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
            self.unchanged(mall, before, saved)
            state.wallets['tiankui'] -= 1
            mall.store._commit(state)
            mall._restore()
            self.use_coins(fixture, session, mall, coin, raw=raw)
            self.assertEqual(mall.store.state.wallets['tiankui'], maximum)
            self.assertIn(fame, mall.store.state.items)
            session.close()
