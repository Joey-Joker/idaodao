"""四种师妹补给：原残页、精要自选、梅蕊和青梅令的实际消费者。"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

import child_protocol as child_wire
from child_skill_progression import rules as child_rules
from gift_catalog import load_catalog
from gift_simple_rules import apply_simple_rules, compile_simple
from money_protocol import build_money_sync
from native_items import build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from static import test_campaign_coin_exchange as exchange
from static import test_native_market as market
from static import test_phase58_growth_bundles as growth
from static import test_phase73_child_golden_bundles as golden
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_phase57_craft_bundles import totals

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase74_child_supplement_bundles_baseline_20261201.json'
SELECT, SCROLL, PAGE, TOY = 1801508, 1083004, 1084401, 1090113


class ChildSupplementRules(unittest.TestCase):
    setUp = growth.GrowthBundleTests.setUp
    connect = growth.GrowthBundleTests.connect
    test_four_source_write_failures_and_same_request_retry = growth.GrowthBundleTests.test_all_92_failed_saves_roll_back_then_same_request_retries
    test_original_source_level_batch_slots_and_cooldowns = growth.GrowthBundleTests.test_all_original_level_batch_bag_slot_and_cooldown_boundaries
    test_eight_wallet_exact_capacity_and_one_over_cases = growth.GrowthBundleTests.test_aggregate_duplicate_currency_exact_capacity_and_one_over_are_atomic

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_four_exact_rules_13_original_records_and_all_3634_prior_hashes(self):
        self.assertEqual(len(self.baseline['original_rows']), 13)
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (3638, 2774))
        additions = set(map(str, self.baseline['candidate_ids']))
        self.assertEqual(set(self.rules['items']) - set(self.baseline['existing_rule_sha256']), additions)
        self.assertEqual(set(self.rules['unsupported']), set(self.baseline['prior_unsupported_ids']) - additions)
        for key, expected in self.baseline['expected_rules'].items():
            self.assertEqual(self.rules['items'][key], {k: v for k, v in expected.items() if k != 'wallets'})
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)
        self.assertEqual(self.rules['items'][str(SELECT)], self.baseline['original_selection'])
        self.assertEqual(self.rules['items']['1083401'], self.baseline['original_book'])
        ranks, rolls = child_rules()
        self.assertEqual(rolls, self.baseline['original_rolls'])
        for key, value in self.baseline['original_training_ranks'].items():
            self.assertEqual(ranks[int(key)], value)

    def test_sixteen_bindings_default_single_exact_rewards_38_wallet_wire_and_cold_replay(self):
        cases = 0
        for box in self.baseline['candidate_ids']:
            rule = self.baseline['expected_rules'][str(box)]
            for flags in (0, 1):
                for batch in (0, 1):
                    with self.subTest(box=box, flags=flags, batch=batch):
                        label = f'{box}-{flags}-{batch}'
                        mall, gifts, _ = self.connect(box, flags=flags, label=label)
                        mall.money_template = build_money_sync(mall.actor, range(1000, 1038), negative=range(38),
                            weekly=[(i, i+1, i+2, i+3, i+4, i+5) for i in range(38)],
                            accumulated=[(i, i+6, 0, i+7, 0) for i in range(38)])
                        before, wire = deepcopy(mall.store.state), bytearray(mall.money())
                        raw = request(slot=7, actor=mall.actor, batch=batch, indices=(), amounts=())
                        self.assertEqual(result(packets := gifts.handle_request(0x3E80, raw)), 0, self.events[-2:])
                        self.assertEqual(totals(mall.store.state), Counter({g['template_id']: g['count'] for g in rule['grants']}))
                        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items))
                        self.assertIn(build_used(box, 1, int(bool(flags) or rule['binding'] in (1, 2))), packets)
                        expected = dict(before.wallets)
                        for grant in rule['wallet_grants']:
                            currency = grant['currency']
                            expected[currency] = expected.get(currency, 0) + grant['count']
                            struct.pack_into('>Q', wire, 20 + {'bound_silver': 1, 'qingmei_tokens': 15}[currency] * 8, expected[currency])
                        self.assertEqual(mall.store.state.wallets, expected)
                        self.assertEqual(mall.store.state.achievements, before.achievements)
                        self.assertEqual([p for p in packets if int.from_bytes(p[4:8], 'big') == 0x6CD], [bytes(wire)])
                        for field, value in vars(before).items():
                            if field not in {'items', 'wallets', 'receipts', 'gift_ready_at', 'next_guid'}:
                                self.assertEqual(getattr(mall.store.state, field), value, field)
                        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                        self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                        self.assertEqual((mall.store.state, mall.store.path.read_bytes()), (after, saved))
                        cold, handler, _ = self.connect(box, flags=flags, label=label)
                        self.assertEqual(cold.store.state, after)
                        self.assertEqual(result(handler.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(cold.store.path.read_bytes(), saved)
                        cases += 1
        self.assertEqual(cases, 16)

    def test_strict_scripts_all_seven_source_reward_lifetimes_and_unknown_guards(self):
        bindings = {int(k): v['binding'] for k, v in self.policies.items()}
        for box in self.baseline['candidate_ids']:
            row = self.rows[str(box)]
            for change in (dict(other_effect=row['other_effect'] + 'UnknownCall()'), dict(condition='return IsVIP()'),
                           dict(cost_item=1), dict(other_batch_effect='UnknownCall()')):
                with self.subTest(box=box, change=change), self.assertRaises(ValueError):
                    compile_simple(dict(row, **change), self.mall_catalog.items, bindings, money_limits=self.limits)
        path = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        read = Path.read_bytes
        checks = 0
        for tid in self.baseline['source_reward_lifetime_ids']:
            affected = [key for key, rule in self.baseline['expected_rules'].items() if int(key) == tid or any(g['template_id'] == tid for g in rule['grants'])]
            for source in affected:
                changed, document = deepcopy(self.policies), deepcopy(self.rules)
                changed[str(tid)]['expire_type'] = 1
                raw = json.dumps(changed).encode()
                del document['items'][source]
                with patch.object(Path, 'read_bytes', lambda p: raw if p == path else read(p)):
                    apply_simple_rules(document)
                self.assertNotIn(source, document['items'], (tid, source))
                checks += 1
        self.assertEqual(checks, 11)
        for key in ('182447', '2100208', '2400150', '2490114', '2490548'):
            self.assertIn(key, self.rules['unsupported'])


class ChildSupplementSessions(unittest.TestCase):
    packet = golden.ChildGoldenBundleSessions.packet
    enter = golden.ChildGoldenBundleSessions.enter
    cold = golden.ChildGoldenBundleSessions.cold
    unchanged = golden.ChildGoldenBundleSessions.unchanged
    skill_error = golden.ChildGoldenBundleSessions.skill_error
    skill_raw = golden.ChildGoldenBundleSessions.skill_raw
    gift_raw = golden.ChildGoldenBundleSessions.gift_raw

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def make_fixture(self, *, learned=True):
        fixture, session, mall, _ = golden.ChildGoldenBundleSessions.make_fixture(self, learned=learned)
        draft = deepcopy(mall.store.state)
        # 既有心法和1000万银两是明确的修炼前置，不是本批礼包奖励。
        draft.wallets.update(silver=10000000, bound_silver=0, qingmei_tokens=0)
        mall.store._commit(draft)
        mall._restore()
        session, mall = self.cold(fixture, session, mall)
        return fixture, session, mall, deepcopy(mall.store.state)

    def use_gift(self, fixture, session, mall, tid, *, batch=1, choice=None, item=None, raw=None):
        fixture.mono[0] += 1
        before = deepcopy(mall.store.state)
        item = item or next(i for i in before.items if i.template_id == tid)
        raw = raw or self.gift_raw(fixture, item, batch, indices=() if choice is None else (choice,),
            amounts=() if choice is None else (batch or 1,))
        rule = self.baseline['original_selection'] if tid == SELECT else self.baseline['expected_rules'][str(tid)]
        grants = rule['choices'][choice]['grants'] if tid == SELECT else rule['grants']
        amount = batch or 1
        expected = totals(before) - Counter({tid: amount}) + Counter({g['template_id']: g['count'] * amount for g in grants})
        self.assertEqual(result(replies := session.handle_request(0x3E80, raw)), 0, fixture.case.events[-2:])
        self.assertEqual(totals(mall.store.state), expected)
        wallets = dict(before.wallets)
        for grant in rule.get('wallet_grants', []):
            wallets[grant['currency']] = wallets.get(grant['currency'], 0) + grant['count'] * amount
        self.assertEqual(mall.store.state.wallets, wallets)
        self.assertIn(build_used(tid, amount, int(bool(item.flags & 1) or rule['binding'] in (1, 2))), replies)
        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items if i.template_id in {g['template_id'] for g in grants}))
        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, after, saved)
        return raw

    def open_source(self, fixture, session, mall, base, box, flags=1, *, count=1):
        from gm_core import execute
        mall.store._commit(deepcopy(base))
        mall._restore()
        execute(mall, dict(action='grant', template_id=box, count=count, bound=flags), f'{box * 10 + flags:032x}')
        for _ in range(count):
            self.use_gift(fixture, session, mall, box)

    def consume(self, fixture, session, mall, skill, *, raw=None):
        mid, raw = self.skill_raw(fixture, skill) if raw is None else raw
        before, expected = deepcopy(mall.store.state), deepcopy(mall.store.state)
        rank = self.baseline['original_training_ranks'][str(skill)]
        (material, quantity), = rank[5] if skill == 30220 else rank[4]
        cost = 0 if skill == 30220 else rank[3]
        self.assertEqual(quantity, 1)
        entry, = [row for row in expected.children['skills']['entries'] if row[0] == skill]
        entry[2 if skill == 30220 else 1] = 1
        expected.wallets['silver'] -= cost
        item = next(i for i in expected.items if i.template_id == material)
        expected.items.remove(item)
        if item.count > 1:
            expected.items.append(replace(item, count=item.count - 1))
        if cost:
            from achievement_state import ensure
            counters = ensure(expected)['counters']
            counters['256'] = counters.get('256', 0) + cost
        operation = 'break' if skill == 30220 else 'upgrade'
        offer = Offer(f'child.skill.{operation}.{skill}', material, quantity, 'silver', cost, min(mall.store.policies[material].allowed_flags))
        expected.receipts['child.skill.' + sha256(raw).hexdigest()] = dict(lines=[dict(asdict(offer), quantity=1)])
        with patch('native_children.randbelow', return_value=0) as draw:
            replies = session.handle_request(mid, raw)
        if cost:
            draw.assert_called_once_with(10000)
            response = child_wire.build_skill_upgrade(0, [(0, skill, 1, skill, 1)])
        else:
            draw.assert_not_called()
            response = child_wire.build_skill_break(0, skill)
        self.assertIn(response, replies)
        self.assertEqual(mall.store.state, expected)
        saved = mall.store.path.read_bytes()
        with patch('native_children.randbelow', side_effect=AssertionError('重放不得再次抽取')):
            self.assertEqual(self.skill_error(session.handle_request(mid, raw), mid), 0)
        self.unchanged(mall, expected, saved)
        return mid, raw

    def purchase_toys(self, fixture, session, mall, *, failure=False):
        opened = session.handle_request(0x37DE, exchange.request(fixture.actor, 1, 6001))
        self.assertEqual(struct.unpack_from('>BQIi', opened[0], 12), (1, 0, 6001, 0))
        fixture.tick += 1
        raw = exchange.request(fixture.actor, 2, 6001, shelf=7111, count=20, sequence=fixture.tick)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        if failure:
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase74 isolated toy purchase failure')):
                with self.assertRaisesRegex(OSError, 'phase74 isolated toy purchase failure'):
                    session.handle_request(0x37DE, raw)
            self.unchanged(mall, before, saved)
        self.assertEqual(market.error(session.handle_request(0x37DE, raw)), 0, fixture.case.events[-2:])
        self.assertEqual(totals(mall.store.state), totals(before) + Counter({TOY: 20}))
        self.assertEqual(mall.store.state.wallets, dict(before.wallets, qingmei_tokens=before.wallets['qingmei_tokens'] - 1000))
        self.assertTrue(all(i.flags == 1 for i in mall.store.state.items if i.template_id == TOY))
        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertEqual(market.error(session.handle_request(0x37DE, raw)), 0)
        self.unchanged(mall, after, saved)
        return raw

    def raise_toy(self, fixture, session, mall, *, failure=False):
        before = deepcopy(mall.store.state)
        item = next(i for i in before.items if i.template_id == TOY)
        owner, = before.children['children']
        raw = self.packet(fixture, child_wire.RAISE_REQ, struct.pack('>3i', owner['index'], 2, item.position))
        expected = deepcopy(before)
        expected.items.remove(item)
        if item.count > 1:
            expected.items.append(replace(item, count=item.count - 1))
        target, = expected.children['children']
        previous = target['powers'][10][0]
        target['powers'][10][0] += 10
        record = next((row for row in target['limits'] if row[2] == 4), None)
        if record is None:
            target['limits'].append([int(fixture.wall[0]), 1, 4])
        else:
            record[1] += 1
        marker = Offer(f'child.raise.v2.{target["rid"]}.{TOY}', TOY, 1, 'points', 0, item.flags)
        expected.receipts['child.raise.' + sha256(raw).hexdigest()] = dict(lines=[dict(asdict(marker), quantity=1)])
        saved = mall.store.path.read_bytes()
        if failure:
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase74 isolated toy gift failure')):
                failed = session.handle_request(child_wire.RAISE_REQ, raw)
            self.assertIn(child_wire.build_raise(-120008, owner['index'], 2, item.position, TOY), failed)
            self.unchanged(mall, before, saved)
        replies = session.handle_request(child_wire.RAISE_REQ, raw)
        self.assertIn(child_wire.build_raise(0, owner['index'], 2, item.position, TOY), replies)
        self.assertIn(child_wire.build_power_change(owner['index'], 10, previous, previous + 10), replies)
        self.assertEqual(mall.store.state, expected)
        saved = mall.store.path.read_bytes()
        self.assertIn(child_wire.build_raise(0, owner['index'], 2, item.position, TOY), session.handle_request(child_wire.RAISE_REQ, raw))
        self.unchanged(mall, expected, saved)
        return raw

    def test_eight_source_binding_flows_all_original_choices_training_breakthrough_toy_and_cold_replays(self):
        fixture, session, mall, base = self.make_fixture()
        cases = 0
        for box in self.baseline['candidate_ids']:
            for flags in (0, 1):
                with self.subTest(box=box, flags=flags):
                    self.open_source(fixture, session, mall, base, box, flags)
                    session, mall = self.cold(fixture, session, mall)
                    if box in (1801511, 1801545):
                        for choice in range(5):
                            self.use_gift(fixture, session, mall, SELECT, choice=choice)
                        actions = [self.consume(fixture, session, mall, skill) for skill in (40101, 40201, 40301, 40401, 30101, 30220)]
                        self.purchase_toys(fixture, session, mall)
                        toy_raw = self.raise_toy(fixture, session, mall)
                    else:
                        actions = [self.consume(fixture, session, mall, 40101)]
                        if box == 1002149:
                            actions.append(self.consume(fixture, session, mall, 30220))
                        toy_raw = None
                    session, mall = self.cold(fixture, session, mall)
                    expected, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    with patch('native_children.randbelow', side_effect=AssertionError('冷重放不得抽取')):
                        for mid, raw in actions:
                            self.assertEqual(self.skill_error(session.handle_request(mid, raw), mid), 0)
                            self.unchanged(mall, expected, saved)
                    if toy_raw is not None:
                        session.handle_request(child_wire.RAISE_REQ, toy_raw)
                        self.unchanged(mall, expected, saved)
                    cases += 1
        self.assertEqual(cases, 8)
        session.close()

    def test_two_page_sources_three_actual_boxes_exchange_learn_then_train_and_preserve_bound_wallet(self):
        fixture, session, mall, base = self.make_fixture(learned=False)
        for box in (1002149, 1002167):
            with self.subTest(box=box):
                self.open_source(fixture, session, mall, base, box, count=3)
                session, mall = self.cold(fixture, session, mall)
                session.handle_request(0x37DE, exchange.request(fixture.actor, 1, 6003))
                fixture.tick += 1
                raw = exchange.request(fixture.actor, 2, 6003, shelf=8506, sequence=fixture.tick)
                before = deepcopy(mall.store.state)
                self.assertEqual(market.error(session.handle_request(0x37DE, raw)), 0)
                self.assertEqual(totals(mall.store.state), totals(before) - Counter({PAGE: 200}) + Counter({1083401: 1}))
                self.assertEqual(mall.store.state.wallets, before.wallets)
                book = next(i for i in mall.store.state.items if i.template_id == 1083401)
                raw = self.gift_raw(fixture, book)
                self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
                self.assertIn([40101, 0, 0], mall.store.state.children['skills']['entries'])
                self.assertEqual(mall.store.state.children['skills']['collect_value'], base.children['skills']['collect_value'] + 39)
                self.consume(fixture, session, mall, 40101)
                self.assertEqual(totals(mall.store.state)[PAGE], 99)
                self.assertEqual(mall.store.state.wallets['bound_silver'], self.baseline['expected_rules'][str(box)]['wallet_grants'][0]['count'] * 3)
                session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_all_four_source_funded_training_scroll_and_shop_toy_save_failure_retries(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            with self.subTest(box=box):
                self.open_source(fixture, session, mall, base, box)
                if box in (1801511, 1801545):
                    self.use_gift(fixture, session, mall, SELECT, choice=0)
                for skill in ((40101,) if box == 1002167 else (40101, 30220)):
                    mid, raw = self.skill_raw(fixture, skill)
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    with patch('native_children.randbelow', return_value=0), patch('native_purchase_store.os.replace', side_effect=OSError('phase74 isolated training save failure')):
                        self.assertLess(self.skill_error(session.handle_request(mid, raw), mid), 0)
                    self.unchanged(mall, before, saved)
                    self.consume(fixture, session, mall, skill, raw=(mid, raw))
                if box in (1801511, 1801545):
                    self.purchase_toys(fixture, session, mall, failure=True)
                    self.raise_toy(fixture, session, mall, failure=True)
                session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_source_funded_five_weekly_toys_sixth_reject_and_cold_replay(self):
        fixture, session, mall, base = self.make_fixture()
        for box in (1801511, 1801545):
            with self.subTest(box=box):
                self.open_source(fixture, session, mall, base, box)
                self.purchase_toys(fixture, session, mall)
                actions = [self.raise_toy(fixture, session, mall) for _ in range(5)]
                self.assertEqual(totals(mall.store.state)[TOY], 15)
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                item = next(i for i in before.items if i.template_id == TOY)
                raw = self.packet(fixture, child_wire.RAISE_REQ, struct.pack('>3i', 1, 2, item.position))
                self.assertIn(child_wire.build_raise(-120008, 1, 2, item.position, TOY), session.handle_request(child_wire.RAISE_REQ, raw))
                self.unchanged(mall, before, saved)
                session, mall = self.cold(fixture, session, mall)
                expected, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                for raw in actions:
                    session.handle_request(child_wire.RAISE_REQ, raw)
                    self.unchanged(mall, expected, saved)
        session.close()

    def test_five_actual_growth_sources_max99_selection_in_full_bag_then_train_and_cold(self):
        from native_items import NormalItem
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, 1801545, count=5)
        self.assertEqual(totals(mall.store.state)[SELECT], 100)
        self.use_gift(fixture, session, mall, SELECT, choice=0)
        self.assertEqual(totals(mall.store.state)[SELECT], 99)
        draft = deepcopy(mall.store.state)
        occupied = {i.position for i in draft.items if i.container == 2 and i.position < draft.bag_slots}
        for position in range(draft.bag_slots):
            if position not in occupied:
                guid = mall.store.allocate_guid(draft, {i.guid for i in draft.items})
                draft.items.append(NormalItem(2002018, guid, 9999, position))
        mall.store._commit(draft)
        mall._restore()
        session, mall = self.cold(fixture, session, mall)
        self.assertEqual(sum(i.container == 2 and i.position < mall.store.state.bag_slots for i in mall.store.state.items), mall.store.state.bag_slots)
        item = next(i for i in mall.store.state.items if i.template_id == SELECT)
        raw = self.gift_raw(fixture, item, 100, indices=(4,), amounts=(100,))
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, before, saved)
        self.use_gift(fixture, session, mall, SELECT, batch=99, choice=4)
        self.assertEqual(totals(mall.store.state)[1083002], 792)
        self.assertEqual(totals(mall.store.state)[SELECT], 0)
        self.assertEqual(totals(mall.store.state)[SCROLL], 5)
        self.assertEqual(mall.store.state.wallets['qingmei_tokens'], 5000)
        self.assertEqual(sum(i.container == 2 and i.position < mall.store.state.bag_slots for i in mall.store.state.items), mall.store.state.bag_slots)
        self.consume(fixture, session, mall, 30101)
        self.assertEqual(totals(mall.store.state)[1083002], 791)
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_source_selection_nonfirst_guid_partial_default_invalid_and_save_retry(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, 1801545)
        draft = deepcopy(mall.store.state)
        first = next(i for i in draft.items if i.template_id == SELECT)
        draft.items.remove(first)
        draft.items.append(replace(first, count=2))
        guid = mall.store.allocate_guid(draft, {i.guid for i in draft.items})
        position = next(p for p in range(draft.bag_slots) if p not in {i.position for i in draft.items})
        selected = replace(first, count=18, guid=guid, position=position)
        draft.items.append(selected)
        mall.store._commit(draft)
        mall._restore()
        session, mall = self.cold(fixture, session, mall)
        raw = self.gift_raw(fixture, selected, 3, indices=(4,), amounts=(3,))
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('phase74 isolated selection save failure')):
            self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, before, saved)
        self.use_gift(fixture, session, mall, SELECT, batch=3, choice=4, item=selected, raw=raw)
        self.assertEqual(next(i for i in mall.store.state.items if i.guid == first.guid), replace(first, count=2))
        self.assertEqual(next(i for i in mall.store.state.items if i.guid == selected.guid), replace(selected, count=15))
        self.assertEqual(totals(mall.store.state)[1083002], 24)
        session, mall = self.cold(fixture, session, mall)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        for change in (dict(batch=100), dict(batch=16), dict(indices=(5,)), dict(indices=(4, 4), amounts=(1, 1)), dict(amounts=(0,)), dict(amounts=(2,))):
            fixture.tick += 1
            bad = request(**(dict(tick=fixture.tick, slot=selected.position, actor=fixture.actor, batch=1, indices=(4,), amounts=(1,)) | change))
            self.assertLess(result(session.handle_request(0x3E80, bad)), 0)
            self.unchanged(mall, before, saved)
        self.use_gift(fixture, session, mall, SELECT, batch=0, choice=4, item=replace(selected, count=15))
        self.assertEqual(totals(mall.store.state)[1083002], 32)
        session, mall = self.cold(fixture, session, mall)
        session.close()


if __name__ == '__main__':
    unittest.main()
