"""师妹基础补给实际来源、五种旧残页转换和紫金心法消耗链。"""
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
from gift_simple_rules import apply_simple_rules, compile_simple
from money_protocol import build_money_sync
from native_items import NormalItem, build_used
from native_mall_catalog import MallCatalog
from static import test_campaign_coin_exchange as exchange
from static import test_native_market as market
from static import test_phase58_growth_bundles as growth
from static import test_phase62_child_essence_bundles as essence
from static import test_phase73_child_golden_bundles as golden
from static import test_phase74_child_supplement_bundles as supplement
from static import test_phase75_partner_supply_bundles as shared
from static import test_phase76_exchange_supply_bundles as runes
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_phase57_craft_bundles import totals

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase78_child_basic_bundle_baseline_20261201.json'
BOX, PURPLE, GOLD, BOOK = 1002148, 1083002, 1084401, 1083401
CONVERTERS = (1084301, 1084302, 1084304, 1084305, 1090232)


class ChildBasicRules(unittest.TestCase):
    setUp = growth.GrowthBundleTests.setUp
    connect = growth.GrowthBundleTests.connect
    test_source_write_failure_and_same_byte_retry = growth.GrowthBundleTests.test_all_92_failed_saves_roll_back_then_same_request_retries
    test_original_level_single_batch_bag_slots_and_200ms_cooldown = growth.GrowthBundleTests.test_all_original_level_batch_bag_slot_and_cooldown_boundaries
    test_bound_silver_exact_original_capacity_and_one_over = growth.GrowthBundleTests.test_aggregate_duplicate_currency_exact_capacity_and_one_over_are_atomic

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_exact_source_nine_original_rows_five_conversions_and_3647_prior_hashes(self):
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (3648, 2764))
        self.assertEqual(len(self.baseline['original_rows']), 9)
        self.assertEqual(set(self.rules['items']) - set(self.baseline['existing_rule_sha256']), {str(BOX)})
        self.assertEqual(set(self.rules['unsupported']), set(self.baseline['prior_unsupported_ids']) - {str(BOX)})
        self.assertEqual(self.rules['items'][str(BOX)], {k: v for k, v in self.baseline['expected_rules'][str(BOX)].items() if k != 'wallets'})
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)
        for key, row in self.baseline['original_conversion_rules'].items():
            self.assertEqual(self.rules['items'][key], row)
        self.assertEqual(self.rules['items'][str(BOOK)], self.baseline['original_book_rule'])

    def test_four_flags_default_single_exact_seven_rewards_money_metadata_and_cold_replay(self):
        for flags in (0, 1):
            for batch in (0, 1):
                with self.subTest(flags=flags, batch=batch):
                    label = f'{BOX}-{flags}-{batch}'
                    mall, gifts, _ = self.connect(BOX, flags=flags, label=label)
                    mall.money_template = build_money_sync(mall.actor, range(1000, 1038), negative=range(38),
                        weekly=[(i, i+1, i+2, i+3, i+4, i+5) for i in range(38)],
                        accumulated=[(i, i+6, 0, i+7, 0) for i in range(38)])
                    before, money = deepcopy(mall.store.state), bytearray(mall.money())
                    raw = request(slot=7, actor=mall.actor, batch=batch, indices=(), amounts=())
                    self.assertEqual(result(replies := gifts.handle_request(0x3E80, raw)), 0)
                    self.assertEqual(totals(mall.store.state), Counter({t: 100 if t == GOLD else 300 for t in self.baseline['direct_reward_ids']}))
                    self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items))
                    self.assertEqual(mall.store.state.wallets, dict(before.wallets, bound_silver=before.wallets.get('bound_silver', 0) + 100000000))
                    struct.pack_into('>Q', money, 20 + 8, before.wallets.get('bound_silver', 0) + 100000000)
                    self.assertEqual([p for p in replies if int.from_bytes(p[4:8], 'big') == 0x6CD], [bytes(money)])
                    self.assertIn(build_used(BOX, 1, 1), replies)
                    for field, value in vars(before).items():
                        if field not in {'items', 'wallets', 'receipts', 'gift_ready_at', 'next_guid'}:
                            self.assertEqual(getattr(mall.store.state, field), value, field)
                    after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                    self.assertEqual((mall.store.state, mall.store.path.read_bytes()), (after, saved))
                    cold, handler, _ = self.connect(BOX, flags=flags, label=label)
                    self.assertEqual(cold.store.state, after)
                    self.assertEqual(result(handler.handle_request(0x3E80, raw)), 0)
                    self.assertEqual((cold.store.state, cold.store.path.read_bytes()), (after, saved))

    def test_strict_script_eight_lifetime_guards_and_unrelated_pending(self):
        bindings = {int(k): v['binding'] for k, v in self.policies.items()}
        row = self.rows[str(BOX)]
        for change in (dict(other_effect=row['other_effect'] + 'UnknownCall()'), dict(condition='return IsVIP()'),
                       dict(cost_item=1), dict(other_batch_effect='UnknownCall()')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                compile_simple(dict(row, **change), self.mall_catalog.items, bindings, money_limits=self.limits)
        path = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        read = Path.read_bytes
        for tid in self.baseline['source_reward_lifetime_ids']:
            changed, document = deepcopy(self.policies), deepcopy(self.rules)
            changed[str(tid)]['expire_type'] = 1
            raw = json.dumps(changed).encode()
            del document['items'][str(BOX)]
            with patch.object(Path, 'read_bytes', lambda p: raw if p == path else read(p)):
                apply_simple_rules(document)
            self.assertNotIn(str(BOX), document['items'], tid)
        for key in ('182447', '2100208', '2400150', '2490114', '2490548'):
            self.assertIn(key, self.rules['unsupported'])


class ChildBasicSessions(unittest.TestCase):
    packet = shared.PartnerSupplySessions.packet
    enter = shared.PartnerSupplySessions.enter
    cold = shared.PartnerSupplySessions.cold
    unchanged = shared.PartnerSupplySessions.unchanged
    gift_raw = shared.PartnerSupplySessions.gift_raw
    open_source = supplement.ChildSupplementSessions.open_source
    skill_raw = golden.ChildGoldenBundleSessions.skill_raw
    skill_error = golden.ChildGoldenBundleSessions.skill_error
    consume = supplement.ChildSupplementSessions.consume
    open_shop = runes.ExchangeSupplySessions.open_shop

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def make_fixture(self, *, learned=True):
        fixture, session, mall, _ = essence.ChildEssenceBundleSessions.make_fixture(self)
        draft = deepcopy(mall.store.state)
        # 收养师妹、既有紫色心法、可选已学金色心法和银两均是明确前置。
        if learned:
            draft.children['skills']['entries'].append([40101, 0, 0])
            draft.children['skills']['collect_value'] += 39
        draft.wallets.update(silver=10000000, bound_silver=0)
        _, draft.powers = session.prepare_identity_profile(draft)
        mall.store._commit(draft)
        mall._restore()
        session, mall = self.cold(fixture, session, mall)
        self.assertFalse(set(totals(mall.store.state)) & {BOX, *CONVERTERS, PURPLE, GOLD, BOOK})
        return fixture, session, mall, deepcopy(mall.store.state)

    def use_gift(self, fixture, session, mall, tid, *, item=None, batch=1, raw=None, clock_step=1):
        fixture.mono[0] += clock_step
        before = deepcopy(mall.store.state)
        item = item or next(i for i in before.items if i.template_id == tid)
        raw = raw or self.gift_raw(fixture, item, batch)
        rule = session.gifts.catalog['items'][str(tid)]
        count = batch or 1
        expected = totals(before) - Counter({tid: count}) + Counter({g['template_id']: g['count'] * count for g in rule['grants']})
        self.assertEqual(result(replies := session.handle_request(0x3E80, raw)), 0, fixture.case.events[-2:])
        self.assertEqual(totals(mall.store.state), expected)
        wallets = dict(before.wallets)
        for grant in rule.get('wallet_grants', []):
            wallets[grant['currency']] = wallets.get(grant['currency'], 0) + grant['count'] * count
        self.assertEqual(mall.store.state.wallets, wallets)
        self.assertIn(build_used(tid, count, int(bool(item.flags & 1) or rule['binding'] in (1, 2))), replies)
        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items if i.template_id in {g['template_id'] for g in rule['grants']}))
        for field, value in vars(before).items():
            if field not in {'items', 'wallets', 'receipts', 'gift_ready_at', 'next_guid'}:
                self.assertEqual(getattr(mall.store.state, field), value, field)
        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, after, saved)
        return raw

    def fill_bag(self, mall):
        draft = deepcopy(mall.store.state)
        occupied = {i.position for i in draft.items if i.container == 2 and i.position < draft.bag_slots}
        for position in range(draft.bag_slots):
            if position not in occupied:
                guid = mall.store.allocate_guid(draft, {i.guid for i in draft.items})
                draft.items.append(NormalItem(2002018, guid, 9999, position))
        mall.store._commit(draft)
        mall._restore()
        self.assertEqual(sum(i.container == 2 and i.position < mall.store.state.bag_slots for i in mall.store.state.items), mall.store.state.bag_slots)

    def test_both_flags_five_actual_300_conversions_1800_essence_purple_gold_training_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        for flags in (0, 1):
            self.open_source(fixture, session, mall, base, BOX, flags)
            for tid in CONVERTERS:
                self.use_gift(fixture, session, mall, tid, batch=300)
            self.assertEqual(totals(mall.store.state), totals(base) + Counter({PURPLE: 1800, GOLD: 100}))
            session, mall = self.cold(fixture, session, mall)
            actions = [self.consume(fixture, session, mall, skill) for skill in (30101, 40101)]
            self.assertEqual(totals(mall.store.state), totals(base) + Counter({PURPLE: 1799, GOLD: 99}))
            self.assertEqual(mall.store.state.wallets, dict(base.wallets, silver=9350000, bound_silver=100000000))
            session, mall = self.cold(fixture, session, mall)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch('native_children.randbelow', side_effect=AssertionError('冷重放不得再次抽取')):
                for mid, raw in actions:
                    self.assertEqual(self.skill_error(session.handle_request(mid, raw), mid), 0)
                    self.unchanged(mall, before, saved)
        session.close()

    def test_four_actual_sources_all_five_999_plus201_1000_reject_and_exact50ms(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, BOX, count=4)
        for tid in CONVERTERS:
            fixture.mono[0] += 1
            item = next(i for i in mall.store.state.items if i.template_id == tid)
            self.assertEqual(item.count, 1200)
            raw = self.gift_raw(fixture, item, 1000)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
            self.unchanged(mall, before, saved)
            self.use_gift(fixture, session, mall, tid, batch=999)
            opened_at = fixture.mono[0]
            item = next(i for i in mall.store.state.items if i.template_id == tid)
            self.assertEqual(item.count, 201)
            raw = self.gift_raw(fixture, item, 201)
            fixture.mono[0] = opened_at + .049
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
            self.unchanged(mall, before, saved)
            fixture.mono[0] = opened_at + .05
            self.use_gift(fixture, session, mall, tid, batch=201, raw=raw, clock_step=0)
        self.assertEqual(totals(mall.store.state), totals(base) + Counter({PURPLE: 7200, GOLD: 400}))
        self.assertEqual(mall.store.state.wallets, dict(base.wallets, bound_silver=400000000))
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_five_conversion_and_two_training_write_failures_same_byte_retry_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, BOX)
        for tid in CONVERTERS:
            fixture.mono[0] += 1
            raw = self.gift_raw(fixture, next(i for i in mall.store.state.items if i.template_id == tid), 300)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase78 conversion failure')) as failed:
                self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
            failed.assert_called_once()
            self.unchanged(mall, before, saved)
            self.use_gift(fixture, session, mall, tid, batch=300, raw=raw)
        for skill in (30101, 40101):
            mid, raw = self.skill_raw(fixture, skill)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch('native_children.randbelow', return_value=0), patch('native_purchase_store.os.replace', side_effect=OSError('phase78 training failure')) as failed:
                self.assertLess(self.skill_error(session.handle_request(mid, raw), mid), 0)
            failed.assert_called_once()
            self.unchanged(mall, before, saved)
            self.consume(fixture, session, mall, skill, raw=(mid, raw))
        self.assertEqual(totals(mall.store.state), totals(base) + Counter({PURPLE: 1799, GOLD: 99}))
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_both_flags_three_sources_real200_page_book_exchange_learning_and_training(self):
        fixture, session, mall, base = self.make_fixture(learned=False)
        for flags in (0, 1):
            self.open_source(fixture, session, mall, base, BOX, flags, count=3)
            for tid in CONVERTERS:
                self.use_gift(fixture, session, mall, tid, batch=900)
            self.assertEqual(totals(mall.store.state), totals(base) + Counter({PURPLE: 5400, GOLD: 300}))
            self.open_shop(fixture, session, 6003)
            fixture.tick += 1
            raw = exchange.request(fixture.actor, 2, 6003, shelf=8506, sequence=fixture.tick)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('phase78 book exchange failure')) as failed:
                with self.assertRaisesRegex(OSError, 'phase78 book exchange failure'):
                    session.handle_request(0x37DE, raw)
            failed.assert_called_once()
            self.unchanged(mall, before, saved)
            self.assertEqual(market.error(session.handle_request(0x37DE, raw)), 0)
            self.assertEqual(totals(mall.store.state), totals(before) - Counter({GOLD: 200}) + Counter({BOOK: 1}))
            self.assertEqual(mall.store.state.wallets, before.wallets)
            book = next(i for i in mall.store.state.items if i.template_id == BOOK)
            self.assertEqual((book.flags, book.expire_time, book.expire_duration), (1, 0, 0))
            after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertEqual(market.error(session.handle_request(0x37DE, raw)), 0)
            self.unchanged(mall, after, saved)
            fixture.mono[0] += 1
            raw = self.gift_raw(fixture, book)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase78 learning failure')) as failed:
                self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
            failed.assert_called_once()
            self.unchanged(mall, before, saved)
            self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
            self.assertIn([40101, 0, 0], mall.store.state.children['skills']['entries'])
            self.assertEqual(mall.store.state.children['skills']['collect_value'], before.children['skills']['collect_value'] + 39)
            self.assertEqual(totals(mall.store.state), totals(before) - Counter({BOOK: 1}))
            self.assertEqual(mall.store.state.wallets, before.wallets)
            after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
            self.unchanged(mall, after, saved)
            self.consume(fixture, session, mall, 30101)
            self.consume(fixture, session, mall, 40101)
            self.assertEqual(totals(mall.store.state), totals(base) + Counter({PURPLE: 5399, GOLD: 99}))
            self.assertEqual(mall.store.state.wallets, dict(base.wallets, silver=9350000, bound_silver=300000000))
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_nonfirst_source_and_actual_split_converter_partial_default_invalid_requests(self):
        from gm_core import execute
        fixture, session, mall, base = self.make_fixture()
        execute(mall, dict(action='grant', template_id=BOX, count=2, bound=1), '78' * 16)
        draft = deepcopy(mall.store.state)
        source, = [i for i in draft.items if i.template_id == BOX]
        draft.items.remove(source)
        first = replace(source, count=1)
        free = next(p for p in range(draft.bag_slots) if p not in {i.position for i in draft.items} | {first.position})
        second = replace(source, guid=draft.next_guid, count=1, position=free)
        draft.next_guid += 1
        draft.items.extend([first, second])
        mall.store._commit(draft)
        mall._restore()
        self.use_gift(fixture, session, mall, BOX, item=second, batch=0)
        self.assertIn(first, mall.store.state.items)
        self.assertFalse(any(i.guid == second.guid for i in mall.store.state.items))
        for tid in CONVERTERS:
            draft = deepcopy(mall.store.state)
            source, = [i for i in draft.items if i.template_id == tid]
            draft.items.remove(source)
            head = replace(source, count=3)
            free = next(p for p in range(draft.bag_slots) if p not in {i.position for i in draft.items} | {head.position})
            tail = replace(source, count=297, guid=draft.next_guid, position=free)
            draft.next_guid += 1
            draft.items.extend([head, tail])
            mall.store._commit(draft)
            mall._restore()
            self.use_gift(fixture, session, mall, tid, item=tail, batch=2)
            fixture.mono[0] += 1
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            for change in (dict(batch=296), dict(actor=fixture.actor+1), dict(container=1), dict(indices=(0,), amounts=(1,))):
                fixture.tick += 1
                raw = request(**(dict(tick=fixture.tick, slot=tail.position, actor=fixture.actor, batch=1, indices=(), amounts=()) | change))
                replies = session.handle_request(0x3E80, raw)
                if 'actor' in change:
                    self.assertEqual(replies, [])
                elif 'container' in change:
                    self.assertIsNone(replies)
                else:
                    self.assertLess(result(replies), 0)
                self.unchanged(mall, before, saved)
            self.use_gift(fixture, session, mall, tid, item=replace(tail, count=295), batch=0)
            self.assertIn(head, mall.store.state.items)
            self.assertIn(replace(tail, count=294), mall.store.state.items)
            self.assertIn(first, mall.store.state.items)
        self.assertEqual(totals(mall.store.state)[PURPLE], 315)
        self.assertEqual(totals(mall.store.state)[GOLD], 100)
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_full_bag_merges_real_reward_and_rejects_new_stack_until_source_slot_frees(self):
        from gm_core import execute
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, BOX)
        self.fill_bag(mall)
        self.use_gift(fixture, session, mall, CONVERTERS[0])
        self.assertEqual(totals(mall.store.state)[PURPLE], 301)
        self.assertEqual(sum(i.container == 2 and i.position < mall.store.state.bag_slots for i in mall.store.state.items), mall.store.state.bag_slots)
        self.use_gift(fixture, session, mall, CONVERTERS[0], batch=299)
        self.assertEqual(totals(mall.store.state)[PURPLE], 600)
        self.open_source(fixture, session, mall, base, BOX)
        # 9699份紫色精要是明确已有库存，用于把实际300份奖励所在栈填至9999。
        execute(mall, dict(action='grant', template_id=PURPLE, count=9699, bound=1), '79' * 16)
        self.assertEqual(totals(mall.store.state)[PURPLE], 9999)
        self.fill_bag(mall)
        fixture.mono[0] += 1
        item = next(i for i in mall.store.state.items if i.template_id == CONVERTERS[0])
        raw = self.gift_raw(fixture, item)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, before, saved)
        self.use_gift(fixture, session, mall, CONVERTERS[0], batch=300)
        self.assertEqual(totals(mall.store.state)[PURPLE], 10299)
        self.assertEqual(sum(i.container == 2 and i.position < mall.store.state.bag_slots for i in mall.store.state.items), mall.store.state.bag_slots)
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_actual_rewards_respect_existing_silver_and_learned_skill_contracts(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, BOX)
        opened = deepcopy(mall.store.state)
        for skill in (30101, 40101):
            for mode in ('silver', 'missing_skill'):
                draft = deepcopy(opened)
                if mode == 'silver':
                    draft.wallets['silver'] = self.baseline['original_training_ranks'][str(skill)][3] - 1
                else:
                    draft.children['skills']['entries'] = [e for e in draft.children['skills']['entries'] if e[0] != skill]
                mall.store._commit(draft)
                mall._restore()
                mid, raw = self.skill_raw(fixture, skill)
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                with patch('native_children.randbelow', side_effect=AssertionError('拒绝不能抽取')):
                    self.assertLess(self.skill_error(session.handle_request(mid, raw), mid), 0)
                self.unchanged(mall, before, saved)
                self.assertEqual(mall.store.state.wallets['bound_silver'], 100000000)
        session, mall = self.cold(fixture, session, mall)
        session.close()


if __name__ == '__main__':
    unittest.main()
