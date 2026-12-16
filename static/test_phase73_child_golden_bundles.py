"""六种师妹补给与金色子包；仅用系统Temp角色验证原兑换、学习、修炼和突破。"""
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
from child_skill_books import golden_exchange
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
from static import test_phase62_child_essence_bundles as essence
from static import test_phase68_jingwei_bundles as sessions
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_phase57_craft_bundles import totals

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase73_child_golden_bundles_baseline_20261201.json'
NESTED, SELECT, SCROLL = 2491562, 2491426, 1083004
SKILLS = tuple(range(40101, 40602, 100))


class ChildGoldenBundleRules(unittest.TestCase):
    setUp = growth.GrowthBundleTests.setUp
    connect = growth.GrowthBundleTests.connect
    test_seven_source_write_failures_and_same_request_retry = growth.GrowthBundleTests.test_all_92_failed_saves_roll_back_then_same_request_retries
    test_original_source_level_batch_slots_and_cooldowns = growth.GrowthBundleTests.test_all_original_level_batch_bag_slot_and_cooldown_boundaries
    test_twelve_silver_exact_capacity_and_one_over_cases = growth.GrowthBundleTests.test_aggregate_duplicate_currency_exact_capacity_and_one_over_are_atomic

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_seven_rules_21_original_records_all_3627_prior_hashes_and_consumers(self):
        self.assertEqual(len(self.baseline['original_rows']), 21)
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (3634, 2778))
        additions = set(map(str, self.baseline['candidate_ids']))
        self.assertEqual(set(self.rules['items']) - set(self.baseline['existing_rule_sha256']), additions)
        self.assertEqual(set(self.rules['unsupported']), set(self.baseline['prior_unsupported_ids']) - additions)
        for key, expected in self.baseline['expected_rules'].items():
            self.assertEqual(self.rules['items'][key], {k: v for k, v in expected.items() if k != 'wallets'})
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)
        self.assertEqual(self.rules['items'][str(SELECT)], self.baseline['original_selection'])
        for key, value in self.baseline['existing_book_rules'].items():
            self.assertEqual(self.rules['items'][key], value)
        ranks, rolls = child_rules()
        self.assertEqual(rolls, self.baseline['original_rolls'])
        for key, value in self.baseline['original_training_ranks'].items():
            self.assertEqual(ranks[int(key)], value)
        self.assertEqual(golden_exchange(), self.baseline['original_golden_exchange'])
        self.assertEqual(self.baseline['matching_mall_products'], [])

    def test_thirty_binding_default_single_max_openings_exact_items_money_wire_and_cold_replay(self):
        from achievement_state import ensure
        cases = 0
        for box in self.baseline['candidate_ids']:
            rule = self.baseline['expected_rules'][str(box)]
            for flags in (0, 1):
                for batch in ([0, 1, 999] if box == NESTED else [0, 1]):
                    with self.subTest(box=box, flags=flags, batch=batch):
                        quantity, label = batch or 1, f'{box}-{flags}-{batch}'
                        mall, gifts, _ = self.connect(box, flags=flags, count=quantity, label=label)
                        mall.money_template = build_money_sync(mall.actor, range(1000, 1038), negative=range(38),
                            weekly=[(i, i+1, i+2, i+3, i+4, i+5) for i in range(38)],
                            accumulated=[(i, i+6, 0, i+7, 0) for i in range(38)])
                        before, wire = deepcopy(mall.store.state), bytearray(mall.money())
                        raw = request(slot=7, actor=mall.actor, batch=batch, indices=(), amounts=())
                        self.assertEqual(result(packets := gifts.handle_request(0x3E80, raw)), 0, self.events[-2:])
                        self.assertEqual(totals(mall.store.state), Counter({g['template_id']: g['count'] * quantity for g in rule['grants']}))
                        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items))
                        self.assertIn(build_used(box, quantity, int(bool(flags) or rule['binding'] in (1, 2))), packets)
                        expected = deepcopy(before)
                        if box != NESTED:
                            credit = rule['wallet_grants'][0]['count']
                            expected.wallets['silver'] = before.wallets.get('silver', 0) + credit
                            counters = ensure(expected)['counters']
                            counters['3'] = counters.get('3', 0) + credit
                            struct.pack_into('>Q', wire, 20, expected.wallets['silver'])
                        self.assertEqual(mall.store.state.wallets, expected.wallets)
                        self.assertEqual(mall.store.state.achievements, expected.achievements)
                        self.assertEqual([p for p in packets if int.from_bytes(p[4:8], 'big') == 0x6CD], [bytes(wire)] if box != NESTED else [])
                        for field, value in vars(before).items():
                            if field not in {'items', 'wallets', 'achievements', 'receipts', 'gift_ready_at', 'next_guid'}:
                                self.assertEqual(getattr(mall.store.state, field), value, field)
                        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                        self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                        self.assertEqual((mall.store.state, mall.store.path.read_bytes()), (after, saved))
                        cold, handler, _ = self.connect(box, flags=flags, label=label, count=quantity)
                        self.assertEqual(cold.store.state, after)
                        self.assertEqual(result(handler.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(cold.store.path.read_bytes(), saved)
                        cases += 1
        self.assertEqual(cases, 30)

    def test_strict_scripts_nine_direct_source_reward_lifetime_guards(self):
        bindings = {int(k): v['binding'] for k, v in self.policies.items()}
        for box in self.baseline['candidate_ids']:
            row = self.rows[str(box)]
            for change in (dict(other_effect=row['other_effect'] + 'UnknownCall()'), dict(condition='return IsVIP()'),
                           dict(cost_item=1), dict(other_batch_effect='UnknownCall()')):
                with self.subTest(box=box, change=change), self.assertRaises(ValueError):
                    compile_simple(dict(row, **change), self.mall_catalog.items, bindings, money_limits=self.limits)
        path = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        read = Path.read_bytes
        for tid in self.baseline['source_reward_lifetime_ids']:
            source = str(tid) if tid in self.baseline['candidate_ids'] else str(NESTED)
            changed = deepcopy(self.policies)
            changed[str(tid)]['expire_type'] = 1
            raw, document = json.dumps(changed).encode(), deepcopy(self.rules)
            del document['items'][source]
            with patch.object(Path, 'read_bytes', lambda p: raw if p == path else read(p)):
                apply_simple_rules(document)
            self.assertNotIn(source, document['items'], (tid, source))
        for key in ('182447', '2100208', '2400150', '2490114', '2490548'):
            self.assertIn(key, self.rules['unsupported'])


class ChildGoldenBundleSessions(unittest.TestCase):
    packet = sessions.JingweiBundleSessions.packet
    enter = sessions.JingweiBundleSessions.enter
    cold = sessions.JingweiBundleSessions.cold
    unchanged = sessions.JingweiBundleSessions.unchanged
    skill_error = essence.ChildEssenceBundleSessions.skill_error

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def make_fixture(self, *, learned=True):
        fixture, session, mall, _ = essence.ChildEssenceBundleSessions.make_fixture(self)
        draft = deepcopy(mall.store.state)
        # 已收养师妹及预学心法仅为修炼前置；兑换学习测试不预学金色心法。
        if learned:
            draft.children['skills']['entries'].extend([[skill, 0, 0] for skill in SKILLS])
            draft.children['skills']['collect_value'] += 6 * 39
        draft.wallets['silver'] = 0
        mall.store._commit(draft)
        mall._restore()
        session.close()
        session, mall = self.enter(fixture)
        return fixture, session, mall, deepcopy(mall.store.state)

    def gift_raw(self, fixture, item, batch=1, *, indices=(), amounts=()):
        fixture.tick += 1
        return request(tick=fixture.tick, slot=item.position, actor=fixture.actor, batch=batch, indices=indices, amounts=amounts)

    def open_source(self, fixture, session, mall, base, box, flags=1, *, count=1):
        from gm_core import execute
        mall.store._commit(deepcopy(base))
        mall._restore()
        execute(mall, dict(action='grant', template_id=box, count=count, bound=flags), f'{box * 10 + flags:032x}')
        for _ in range(count):
            self.use_gift(fixture, session, mall, box)
        rule = self.baseline['expected_rules'][str(box)]
        self.assertEqual(totals(mall.store.state)[NESTED], rule['grants'][0]['count'] * count)
        self.assertEqual(mall.store.state.wallets['silver'], base.wallets['silver'] + count * rule['wallet_grants'][0]['count'])

    def use_gift(self, fixture, session, mall, tid, batch=1, *, choice=None, item=None, raw=None):
        fixture.mono[0] += 1
        before = deepcopy(mall.store.state)
        item = item or next(i for i in before.items if i.template_id == tid)
        raw = raw or self.gift_raw(fixture, item, batch,
            indices=() if choice is None else (choice,), amounts=() if choice is None else (batch or 1,))
        quantity = batch or 1
        expected = totals(before) - Counter({tid: quantity})
        if tid == SELECT:
            expected += Counter({1084401 + choice: quantity})
        else:
            expected += Counter({g['template_id']: g['count'] * quantity for g in self.baseline['expected_rules'][str(tid)]['grants']})
        replies = session.handle_request(0x3E80, raw)
        self.assertEqual(result(replies), 0, fixture.case.events[-2:])
        self.assertEqual(totals(mall.store.state), expected)
        source_bound = int(bool(item.flags & 1) or session.gifts.catalog['items'][str(tid)]['binding'] in (1, 2))
        self.assertIn(build_used(tid, quantity, source_bound), replies)
        granted = {1084401 + choice} if tid == SELECT else {g['template_id'] for g in self.baseline['expected_rules'][str(tid)]['grants']}
        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items if i.template_id in granted))
        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, after, saved)
        return raw

    def skill_raw(self, fixture, skill):
        mid = child_wire.SKILL_BREAK_REQ if skill == 30220 else child_wire.SKILL_UPGRADE_REQ
        body = struct.pack('>i', skill) if skill == 30220 else struct.pack('>ii', skill, 1)
        return mid, self.packet(fixture, mid, body)

    def consume(self, fixture, session, mall, skill, *, raw=None):
        mid, raw = self.skill_raw(fixture, skill) if raw is None else raw
        before = deepcopy(mall.store.state)
        material, cost = (SCROLL, 0) if skill == 30220 else (1084401 + SKILLS.index(skill), 600000)
        expected = deepcopy(before)
        entry, = [row for row in expected.children['skills']['entries'] if row[0] == skill]
        entry[2 if skill == 30220 else 1] = 1
        expected.wallets['silver'] -= cost
        candidates = sorted((i for i in expected.items if i.template_id == material), key=lambda i: (not bool(i.flags & 1), i.position))
        item = candidates[0]
        expected.items.remove(item)
        if item.count > 1:
            expected.items.append(replace(item, count=item.count - 1))
        if cost:
            from achievement_state import ensure
            counters = ensure(expected)['counters']
            counters['256'] = counters.get('256', 0) + cost
        operation = 'break' if skill == 30220 else 'upgrade'
        offer = Offer(f'child.skill.{operation}.{skill}', material, 1, 'silver', cost, min(mall.store.policies[material].allowed_flags))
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
        self.assertEqual(self.skill_error(replies, mid), 0)
        self.assertEqual(mall.store.state, expected)
        saved = mall.store.path.read_bytes()
        with patch('native_children.randbelow', side_effect=AssertionError('重放不能再次抽取')):
            self.assertEqual(self.skill_error(session.handle_request(mid, raw), mid), 0)
        self.unchanged(mall, expected, saved)
        return mid, raw

    def test_twelve_outer_binding_flows_nested_all_six_choices_training_breakthrough_and_cold_replay(self):
        fixture, session, mall, base = self.make_fixture()
        cases = 0
        for box in self.baseline['outer_ids']:
            for flags in (0, 1):
                with self.subTest(box=box, flags=flags):
                    self.open_source(fixture, session, mall, base, box, flags)
                    session, mall = self.cold(fixture, session, mall)
                    nested = totals(mall.store.state)[NESTED]
                    self.use_gift(fixture, session, mall, NESTED, nested)
                    self.assertEqual((totals(mall.store.state)[SELECT], totals(mall.store.state)[SCROLL]), (8 * nested, nested))
                    session, mall = self.cold(fixture, session, mall)
                    for choice in range(6):
                        self.use_gift(fixture, session, mall, SELECT, choice=choice)
                    actions = [self.consume(fixture, session, mall, skill) for skill in (*SKILLS, 30220)]
                    self.assertEqual(totals(mall.store.state)[SELECT], 8 * nested - 6)
                    self.assertEqual(totals(mall.store.state)[SCROLL], nested - 1)
                    self.assertFalse(any(totals(mall.store.state)[page] for page in range(1084401, 1084407)))
                    self.assertEqual(mall.store.state.wallets['silver'], self.baseline['expected_rules'][str(box)]['wallet_grants'][0]['count'] - 3600000)
                    session, mall = self.cold(fixture, session, mall)
                    expected, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    with patch('native_children.randbelow', side_effect=AssertionError('冷重登重放不得抽取')):
                        for mid, raw in actions:
                            self.assertEqual(self.skill_error(session.handle_request(mid, raw), mid), 0)
                            self.unchanged(mall, expected, saved)
                    cases += 1
        self.assertEqual(cases, 12)
        session.close()

    def test_three_actual_luxury_sources_select_201_each_exchange_learn_and_train_all_six_books(self):
        fixture, session, mall, base = self.make_fixture(learned=False)
        self.open_source(fixture, session, mall, base, 20261035, count=3)
        self.use_gift(fixture, session, mall, NESTED, 300)
        self.assertEqual(totals(mall.store.state)[SELECT], 2400)
        for choice in range(6):
            for quantity in (99, 99, 3):
                self.use_gift(fixture, session, mall, SELECT, quantity, choice=choice)
        session, mall = self.cold(fixture, session, mall)
        replay = []
        for key, shelf in golden_exchange()['shelves'].items():
            opened = session.handle_request(0x37DE, exchange.request(fixture.actor, 1, 6003))
            self.assertEqual(struct.unpack_from('>BQIi', opened[0], 12), (1, 0, 6003, 0))
            book, page = shelf['item_id'], shelf['item_id'] + 1000
            skill = 40101 + (book - 1083401) * 100
            fixture.tick += 1
            raw = exchange.request(fixture.actor, 2, 6003, shelf=int(key), sequence=fixture.tick)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('phase73 isolated shop write failure')):
                with self.assertRaisesRegex(OSError, 'phase73 isolated shop write failure'):
                    session.handle_request(0x37DE, raw)
            self.unchanged(mall, before, saved)
            self.assertEqual(market.error(session.handle_request(0x37DE, raw)), 0)
            self.assertEqual(totals(mall.store.state), totals(before) - Counter({page: 200}) + Counter({book: 1}))
            self.assertEqual(mall.store.state.wallets, before.wallets)
            self.assertEqual(next(i for i in mall.store.state.items if i.template_id == book).flags, 1)
            after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertEqual(market.error(session.handle_request(0x37DE, raw)), 0)
            self.unchanged(mall, after, saved)
            fixture.mono[0] += 1
            item = next(i for i in mall.store.state.items if i.template_id == book)
            raw = self.gift_raw(fixture, item)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase73 isolated learning write failure')):
                self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
            self.unchanged(mall, before, saved)
            self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
            self.assertIn([skill, 0, 0], mall.store.state.children['skills']['entries'])
            self.assertEqual(mall.store.state.children['skills']['collect_value'], before.children['skills']['collect_value'] + 39)
            self.assertEqual(totals(mall.store.state)[book], 0)
            self.assertEqual(totals(mall.store.state)[page], 1)
            self.assertEqual(mall.store.state.wallets, before.wallets)
            replay.append(self.consume(fixture, session, mall, skill))
            session, mall = self.cold(fixture, session, mall)
        self.assertEqual(totals(mall.store.state)[SELECT], 1194)
        self.assertEqual(totals(mall.store.state)[SCROLL], 300)
        self.assertFalse(any(totals(mall.store.state)[tid] for tid in [*range(1083401, 1083407), *range(1084401, 1084407)]))
        self.assertEqual(sorted(row for row in mall.store.state.children['skills']['entries'] if row[0] in SKILLS),
            [[skill, 1, 0] for skill in SKILLS])
        expected, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        with patch('native_children.randbelow', side_effect=AssertionError('冷重登重放不得抽取')):
            for mid, raw in replay:
                self.assertEqual(self.skill_error(session.handle_request(mid, raw), mid), 0)
                self.unchanged(mall, expected, saved)
        session.close()

    def test_six_source_funded_training_and_scroll_write_failures_retry_and_cold_state(self):
        fixture, session, mall, base = self.make_fixture()
        for choice, box in enumerate(self.baseline['outer_ids']):
            with self.subTest(box=box):
                self.open_source(fixture, session, mall, base, box)
                self.use_gift(fixture, session, mall, NESTED, totals(mall.store.state)[NESTED])
                self.use_gift(fixture, session, mall, SELECT, choice=choice)
                for skill in (SKILLS[choice], 30220):
                    mid, raw = self.skill_raw(fixture, skill)
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    with patch('native_children.randbelow', return_value=0), patch('native_purchase_store.os.replace', side_effect=OSError('phase73 isolated child write failure')):
                        self.assertLess(self.skill_error(session.handle_request(mid, raw), mid), 0)
                    self.unchanged(mall, before, saved)
                    self.consume(fixture, session, mall, skill, raw=(mid, raw))
                session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_real_nested_nonfirst_guid_partial_default_invalid_and_save_retry(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, 20261035)
        draft = deepcopy(mall.store.state)
        first = next(i for i in draft.items if i.template_id == NESTED)
        draft.items.remove(first)
        draft.items.append(replace(first, count=2))
        guid = mall.store.allocate_guid(draft, {i.guid for i in draft.items})
        position = next(p for p in range(draft.bag_slots) if p not in {i.position for i in draft.items})
        selected = replace(first, count=98, guid=guid, position=position)
        draft.items.append(selected)
        mall.store._commit(draft)
        mall._restore()
        session, mall = self.cold(fixture, session, mall)
        raw = self.gift_raw(fixture, selected, 3)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('phase73 isolated nested write failure')):
            self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, before, saved)
        self.use_gift(fixture, session, mall, NESTED, 3, item=selected, raw=raw)
        self.assertEqual(next(i for i in mall.store.state.items if i.guid == first.guid), replace(first, count=2))
        self.assertEqual(next(i for i in mall.store.state.items if i.guid == selected.guid), replace(selected, count=95))
        session, mall = self.cold(fixture, session, mall)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        invalid = [dict(batch=1000), dict(batch=96), dict(indices=(0,), amounts=(1,)), dict(container=1), dict(actor=fixture.actor+1)]
        for change in invalid:
            fixture.tick += 1
            bad = request(**(dict(tick=fixture.tick, slot=selected.position, actor=fixture.actor, batch=1, indices=(), amounts=()) | change))
            replies = session.handle_request(0x3E80, bad)
            if 'container' in change:
                self.assertIsNone(replies)
            elif 'actor' in change:
                self.assertEqual(replies, [])
            else:
                self.assertLess(result(replies), 0)
            self.unchanged(mall, before, saved)
        self.use_gift(fixture, session, mall, NESTED, 0, item=replace(selected, count=95))
        self.assertEqual(next(i for i in mall.store.state.items if i.guid == selected.guid).count, 94)
        session, mall = self.cold(fixture, session, mall)
        session.close()


if __name__ == '__main__':
    unittest.main()
