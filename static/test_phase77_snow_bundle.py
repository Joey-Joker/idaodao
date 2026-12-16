"""时光吹雪礼二到原琅纹、八紫色伙伴与五种金色师妹心法。"""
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
from native_items import build_used
from native_mall_catalog import MallCatalog
import native_longzhu as longzhu
import native_partner_catalog as partners
import native_partner_growth as projection
import partner_protocol as wire
from static import test_campaign_coin_exchange as exchange
from static import test_native_market as market
from static import test_phase56_fixed_bundles as fixed
from static import test_phase58_growth_bundles as growth
from static import test_phase73_child_golden_bundles as golden
from static import test_phase74_child_supplement_bundles as supplement
from static import test_phase75_partner_supply_bundles as shared
from static import test_phase76_exchange_supply_bundles as runes
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_phase57_craft_bundles import totals

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase77_snow_bundle_baseline_20261201.json'
BOX, FRAGMENT, COMMON, SELECT = 1002278, 432340002, 3330210, 1801551
SKILLS = tuple(range(40101, 40502, 100))


class SnowBundleRules(unittest.TestCase):
    setUp = growth.GrowthBundleTests.setUp
    connect = growth.GrowthBundleTests.connect
    test_source_write_failure_and_same_byte_retry = growth.GrowthBundleTests.test_all_92_failed_saves_roll_back_then_same_request_retries
    test_original_level_batch_bag_slots_and_200ms_cooldown = growth.GrowthBundleTests.test_all_original_level_batch_bag_slot_and_cooldown_boundaries
    test_bound_points_exact_maximum_and_one_over = fixed.FixedBundleTests.test_all_new_wallet_exact_capacity_and_overflow_cases_are_atomic

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_exact_new_rule_26_original_rows_and_all_3646_prior_rule_hashes(self):
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (3647, 2765))
        self.assertEqual(len(self.baseline['original_rows']), 26)
        self.assertEqual(set(self.rules['items']) - set(self.baseline['existing_rule_sha256']), {str(BOX)})
        self.assertEqual(set(self.rules['unsupported']), set(self.baseline['prior_unsupported_ids']) - {str(BOX)})
        self.assertEqual(self.rules['items'][str(BOX)], {k: v for k, v in self.baseline['expected_rules'][str(BOX)].items() if k != 'wallets'})
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)
        self.assertEqual(self.rules['items'][str(SELECT)], self.baseline['original_selection'])
        self.assertTrue(all(g['bound'] is None for g in self.rules['items'][str(BOX)]['grants']))
        self.assertEqual(set(self.baseline['original_partners']), set(map(str, [1, 2, 3, 4, 5, 7, 8, 11])))

    def test_four_source_flags_default_single_exact_bound_rewards_money_wire_and_cold_replay(self):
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
                    self.assertEqual(totals(mall.store.state), Counter({FRAGMENT: 20, COMMON: 150, SELECT: 100}))
                    self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items))
                    self.assertEqual(mall.store.state.wallets, dict(before.wallets, bound_points=before.wallets['bound_points'] + 6666))
                    struct.pack_into('>Q', money, 20 + 2 * 8, before.wallets['bound_points'] + 6666)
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

    def test_strict_scripts_four_source_reward_lifetime_guards_and_unrelated_pending(self):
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


class SnowBundleSessions(unittest.TestCase):
    packet = shared.PartnerSupplySessions.packet
    enter = shared.PartnerSupplySessions.enter
    cold = shared.PartnerSupplySessions.cold
    unchanged = shared.PartnerSupplySessions.unchanged
    code = shared.PartnerSupplySessions.code
    original_decode = shared.PartnerSupplySessions.original_decode
    gift_raw = shared.PartnerSupplySessions.gift_raw
    use_gift = shared.PartnerSupplySessions.use_gift
    open_source = supplement.ChildSupplementSessions.open_source
    skill_raw = golden.ChildGoldenBundleSessions.skill_raw
    skill_error = golden.ChildGoldenBundleSessions.skill_error
    consume = golden.ChildGoldenBundleSessions.consume
    open_shop = runes.ExchangeSupplySessions.open_shop
    buy = runes.ExchangeSupplySessions.buy
    transact = runes.ExchangeSupplySessions.transact
    rune = runes.ExchangeSupplySessions.rune

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def make_fixture(self, *, learned=True, owned=()):
        from gm_core import execute
        fixture, session, mall, _ = golden.ChildGoldenBundleSessions.make_fixture(self, learned=False)
        draft = deepcopy(mall.store.state)
        # 已收养师妹、既有心法/银两及伙伴专属解锁碎片都是明确前置。
        if learned:
            draft.children['skills']['entries'].extend([[skill, 0, 0] for skill in SKILLS])
            draft.children['skills']['collect_value'] += 5 * 39
        draft.wallets.update(silver=10000000, bound_silver=0, bound_points=0)
        draft.cultivation['longzhu'] = longzhu.normalize(draft.cultivation['longzhu'], fixture.role['career'])
        _, draft.powers = session.prepare_identity_profile(draft)
        mall.store._commit(draft)
        mall._restore()
        for partner in owned:
            base = partners.partners()[partner]
            execute(mall, dict(action='grant', template_id=int(base['frag_id']), count=int(base['frag_count']), bound=1), f'{770000 + partner:032x}')
            raw = self.packet(fixture, wire.UNLOCK_REQ, struct.pack('>i', partner))
            self.assertEqual(self.code(session.handle_request(wire.UNLOCK_REQ, raw), wire.UNLOCK_REQ), 0)
        if owned:
            formation = list(owned[:7]) + [0] * max(0, 7 - len(owned))
            raw = self.packet(fixture, wire.FORMATION_REQ, struct.pack('>7i', *formation))
            self.assertEqual(self.code(session.handle_request(wire.FORMATION_REQ, raw), wire.FORMATION_REQ), 0)
        session, mall = self.cold(fixture, session, mall)
        self.assertFalse(set(totals(mall.store.state)) & {BOX, FRAGMENT, COMMON, SELECT, *range(1084401, 1084406)})
        return fixture, session, mall, deepcopy(mall.store.state)

    def breakthrough(self, fixture, session, mall, partner=1, *, raw=None):
        raw = raw or self.packet(fixture, wire.BREAK_REQ, struct.pack('>iB', partner, 1))
        before, expected = deepcopy(mall.store.state), deepcopy(mall.store.state)
        progress = expected.partners['owned'][str(partner)]
        stages = self.baseline['original_advancement'][str(partner)]
        index = next(i for i, (key, _) in enumerate(stages) if key[1:] == [progress['adv_level'], progress['adv_progress']])
        remaining = int(stages[index][1]['frag_cost'])
        for item in sorted((i for i in before.items if i.template_id == COMMON), key=lambda i: (not bool(i.flags & 1), i.position)):
            take = min(remaining, item.count)
            expected.items.remove(item)
            if take < item.count:
                expected.items.append(replace(item, count=item.count - take))
            remaining -= take
            if not remaining:
                break
        self.assertEqual(remaining, 0)
        progress['adv_level'], progress['adv_progress'] = stages[index + 1][0][1:]
        expected.partners['operations'][sha256(raw).hexdigest()] = dict(action='breakthrough', partner_id=partner, result={})
        profile, expected.powers = session.prepare_identity_profile(expected)
        replies = session.handle_request(wire.BREAK_REQ, raw)
        self.assertEqual(self.code(replies, wire.BREAK_REQ), 0, fixture.case.events[-2:])
        self.assertEqual(mall.store.state, expected)
        self.assertEqual(session.profile, profile)
        record = projection.project_record(partner, progress, expected.partners['equipment'])
        record['npc_rid'] = session.partners.npc_rids.get(partner, 0)
        self.assertIn(wire.build_break(0, [record]), replies)
        self.original_decode(replies)
        saved = mall.store.path.read_bytes()
        self.assertIn(wire.build_break(0, [record]), session.handle_request(wire.BREAK_REQ, raw))
        self.unchanged(mall, expected, saved)
        return raw

    def test_both_source_flags_four_runes_eight_partners_five_page_trainings_and_full_cold(self):
        fixture, session, mall, base = self.make_fixture(owned=tuple(map(int, self.baseline['original_partners'])))
        for flags in (0, 1):
            self.open_source(fixture, session, mall, base, BOX, flags)
            session, mall = self.cold(fixture, session, mall)
            profile = deepcopy(session.profile)
            for shelf in range(14168, 14172):
                item, _ = self.buy(fixture, session, mall, shelf)
                self.rune(fixture, session, mall, item)
                self.rune(fixture, session, mall, item, kind=1)
                self.assertEqual(session.profile, profile)
            session, mall = self.cold(fixture, session, mall)
            actions = [self.breakthrough(fixture, session, mall, partner) for partner in map(int, self.baseline['original_partners'])]
            session, mall = self.cold(fixture, session, mall)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            for raw in actions:
                self.assertEqual(self.code(session.handle_request(wire.BREAK_REQ, raw), wire.BREAK_REQ), 0)
                self.unchanged(mall, before, saved)
            for choice, skill in enumerate(SKILLS):
                self.use_gift(fixture, session, mall, SELECT, batch=20, choice=choice)
                self.consume(fixture, session, mall, skill)
            self.assertEqual({t: totals(mall.store.state)[t] for t in [FRAGMENT, COMMON, SELECT]}, {FRAGMENT: 16, COMMON: 102, SELECT: 0})
            self.assertEqual({t: totals(mall.store.state)[t] for t in range(1084401, 1084406)}, {t: 19 for t in range(1084401, 1084406)})
            self.assertEqual(mall.store.state.wallets, dict(base.wallets, silver=7000000, bound_points=6666))
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_all_five_select_choices_reject_100_then_99_and_default_one_preserve_other_rewards(self):
        fixture, session, mall, base = self.make_fixture(learned=False)
        for choice in range(5):
            self.open_source(fixture, session, mall, base, BOX, choice % 2)
            item = next(i for i in mall.store.state.items if i.template_id == SELECT)
            fixture.mono[0] += 1
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            for batch, indices, amounts in [(100, (choice,), (100,)), (1, (5,), (1,)), (1, (choice,), (2,)), (1, (), ())]:
                fixture.tick += 1
                raw = request(tick=fixture.tick, slot=item.position, actor=fixture.actor, batch=batch, indices=indices, amounts=amounts)
                self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
                self.unchanged(mall, before, saved)
            self.use_gift(fixture, session, mall, SELECT, batch=99, choice=choice)
            self.use_gift(fixture, session, mall, SELECT, batch=0, choice=choice)
            self.assertEqual(totals(mall.store.state), totals(base) + Counter({FRAGMENT: 20, COMMON: 150, 1084401 + choice: 100}))
            self.assertEqual(mall.store.state.wallets, dict(base.wallets, bound_points=6666))
            mid, raw = self.skill_raw(fixture, SKILLS[choice])
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertLess(self.skill_error(session.handle_request(mid, raw), mid), 0)
            self.unchanged(mall, before, saved)
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_three_actual_sources_each_five_books_exchange_learn_train_with_write_failures(self):
        fixture, session, mall, base = self.make_fixture(learned=False)
        for choice, (key, shelf) in enumerate(self.baseline['original_golden_exchange']['shelves'].items()):
            self.open_source(fixture, session, mall, base, BOX, choice % 2, count=3)
            page, book = shelf['item_id'] + 1000, shelf['item_id']
            self.assertEqual(page, 1084401 + choice)
            for count in (99, 99, 3):
                self.use_gift(fixture, session, mall, SELECT, batch=count, choice=choice)
            self.open_shop(fixture, session, 6003)
            fixture.tick += 1
            raw = exchange.request(fixture.actor, 2, 6003, shelf=int(key), sequence=fixture.tick)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('phase77 book exchange failure')) as failed:
                with self.assertRaisesRegex(OSError, 'phase77 book exchange failure'):
                    session.handle_request(0x37DE, raw)
            failed.assert_called_once()
            self.unchanged(mall, before, saved)
            self.assertEqual(market.error(session.handle_request(0x37DE, raw)), 0)
            self.assertEqual(totals(mall.store.state), totals(before) - Counter({page: 200}) + Counter({book: 1}))
            self.assertEqual(mall.store.state.wallets, before.wallets)
            after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertEqual(market.error(session.handle_request(0x37DE, raw)), 0)
            self.unchanged(mall, after, saved)
            fixture.mono[0] += 1
            item = next(i for i in mall.store.state.items if i.template_id == book)
            raw = self.gift_raw(fixture, item)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase77 book learn failure')) as failed:
                self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
            failed.assert_called_once()
            self.unchanged(mall, before, saved)
            self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
            skill = SKILLS[choice]
            self.assertIn([skill, 0, 0], mall.store.state.children['skills']['entries'])
            self.assertEqual(mall.store.state.children['skills']['collect_value'], before.children['skills']['collect_value'] + 39)
            self.assertEqual(totals(mall.store.state)[book], 0)
            after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
            self.unchanged(mall, after, saved)
            mid, raw = self.skill_raw(fixture, skill)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch('native_children.randbelow', return_value=0), patch('native_purchase_store.os.replace', side_effect=OSError('phase77 training failure')) as failed:
                self.assertLess(self.skill_error(session.handle_request(mid, raw), mid), 0)
            failed.assert_called_once()
            self.unchanged(mall, before, saved)
            replay = self.consume(fixture, session, mall, skill, raw=(mid, raw))
            self.assertEqual(totals(mall.store.state), totals(base) + Counter({FRAGMENT: 60, COMMON: 450, SELECT: 99}))
            self.assertEqual(mall.store.state.wallets, dict(base.wallets, silver=9400000, bound_points=19998))
            session, mall = self.cold(fixture, session, mall)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch('native_children.randbelow', side_effect=AssertionError('冷重放不能再次抽取')):
                self.assertEqual(self.skill_error(session.handle_request(*replay), replay[0]), 0)
            self.unchanged(mall, before, saved)
        session.close()

    def test_actual_source_selection_partner_rune_exchange_and_mount_failures_retry(self):
        fixture, session, mall, base = self.make_fixture(owned=(1,))
        self.open_source(fixture, session, mall, base, BOX)
        fixture.mono[0] += 1
        raw = self.gift_raw(fixture, next(i for i in mall.store.state.items if i.template_id == SELECT), choice=0)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('phase77 selection failure')) as failed:
            self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
        failed.assert_called_once()
        self.unchanged(mall, before, saved)
        self.use_gift(fixture, session, mall, SELECT, choice=0, raw=raw)
        raw = self.packet(fixture, wire.BREAK_REQ, struct.pack('>iB', 1, 1))
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('phase77 partner failure')) as failed:
            self.assertLess(self.code(session.handle_request(wire.BREAK_REQ, raw), wire.BREAK_REQ), 0)
        failed.assert_called_once()
        self.unchanged(mall, before, saved)
        self.breakthrough(fixture, session, mall, raw=raw)
        item, _ = self.buy(fixture, session, mall, 14168, failure=True)
        self.rune(fixture, session, mall, item, failure=True)
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_nonfirst_source_guid_actual_split_material_stacks_bound_first_and_cold(self):
        from gm_core import execute
        fixture, session, mall, _ = self.make_fixture(owned=(1,))
        execute(mall, dict(action='grant', template_id=BOX, count=2, bound=1), '77' * 16)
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
        for tid, head_count in ((FRAGMENT, 3), (COMMON, 3), (SELECT, 1)):
            draft = deepcopy(mall.store.state)
            source, = [i for i in draft.items if i.template_id == tid]
            draft.items.remove(source)
            first_reward = replace(source, count=head_count)
            free = next(p for p in range(draft.bag_slots) if p not in {i.position for i in draft.items} | {first_reward.position})
            tail = replace(source, count=source.count - head_count, guid=draft.next_guid, position=free)
            draft.next_guid += 1
            draft.items.extend([first_reward, tail])
            mall.store._commit(draft)
            mall._restore()
        # 额外不绑定材料明确为既有库存；原开包奖励总数保持20/150/100。
        for n, tid in enumerate((FRAGMENT, COMMON)):
            execute(mall, dict(action='grant', template_id=tid, count=2, bound=0), f'{771000 + n:032x}')
        unbound = [i for i in mall.store.state.items if i.template_id in (FRAGMENT, COMMON) and i.flags == 0]
        self.assertEqual(len(unbound), 2)
        item, _ = self.buy(fixture, session, mall, 14168, count=4)
        self.breakthrough(fixture, session, mall)
        tail = next(i for i in mall.store.state.items if i.template_id == SELECT and i.count == 99)
        self.use_gift(fixture, session, mall, SELECT, item=tail, batch=99, choice=0)
        self.assertTrue(all(i in mall.store.state.items for i in unbound))
        self.assertIn(first, mall.store.state.items)
        self.assertEqual({t: totals(mall.store.state)[t] for t in (FRAGMENT, COMMON, SELECT)}, {FRAGMENT: 18, COMMON: 146, SELECT: 1})
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_actual_material_exhaustion_locked_wrong_family_and_training_silver_are_atomic(self):
        fixture, session, mall, base = self.make_fixture(owned=(6,))
        self.open_source(fixture, session, mall, base, BOX)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        for mid, body in [(wire.UNLOCK_REQ, struct.pack('>i', 1)), (wire.BREAK_REQ, struct.pack('>iB', 1, 1)), (wire.BREAK_REQ, struct.pack('>iB', 6, 1))]:
            raw = self.packet(fixture, mid, body)
            self.assertLess(self.code(session.handle_request(mid, raw), mid), 0)
            self.unchanged(mall, before, saved)
        self.buy(fixture, session, mall, 14168, count=20)
        self.assertEqual(totals(mall.store.state)[FRAGMENT], 0)
        fixture.tick += 1
        raw = exchange.request(fixture.actor, 2, 4226, shelf=14168, sequence=fixture.tick)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertLess(market.error(session.handle_request(0x37DE, raw)), 0)
        self.unchanged(mall, before, saved)
        self.use_gift(fixture, session, mall, SELECT, choice=0)
        draft = deepcopy(mall.store.state)
        draft.wallets['silver'] = 0
        mall.store._commit(draft)
        mall._restore()
        mid, raw = self.skill_raw(fixture, SKILLS[0])
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertLess(self.skill_error(session.handle_request(mid, raw), mid), 0)
        self.unchanged(mall, before, saved)
        self.assertEqual(mall.store.state.wallets['bound_points'], 6666)
        session, mall = self.cold(fixture, session, mall)
        session.close()


if __name__ == '__main__':
    unittest.main()
