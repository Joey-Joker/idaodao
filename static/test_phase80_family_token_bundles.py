"""三种原礼包到帮贡、精工/琢磨、师妹精要和修为的真实临时消费链。"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import family_contribution_item as contribution
from family_protocol import build_self_contribution
from gift_catalog import load_catalog
from gift_simple_rules import apply_simple_rules, compile_simple
from gm_core import execute
from native_items import NormalItem, build_result, build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from native_social import _family_contribution
from static.mall import test_contribution_five_agents_20261125 as legacy
from static import test_phase58_growth_bundles as growth
from static import test_phase73_child_golden_bundles as golden
from static import test_phase74_child_supplement_bundles as child
from static import test_phase75_partner_supply_bundles as shared
from static import test_phase76_exchange_supply_bundles as prior
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_phase57_craft_bundles import totals

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase80_family_token_bundles_baseline_20261201.json'
TOKENS = {3000008: (50, 50), 2002047: (1, 200), 2002052: (5, 200)}


class FamilyBundleRules(unittest.TestCase):
    setUp = growth.GrowthBundleTests.setUp
    connect = growth.GrowthBundleTests.connect
    test_three_source_write_failures_same_byte_retry = growth.GrowthBundleTests.test_all_92_failed_saves_roll_back_then_same_request_retries
    test_original_levels_single_batch_slots_and_200ms = growth.GrowthBundleTests.test_all_original_level_batch_bag_slot_and_cooldown_boundaries
    test_six_bound_silver_exact_capacity_and_one_over = growth.GrowthBundleTests.test_aggregate_duplicate_currency_exact_capacity_and_one_over_are_atomic
    test_twelve_source_flags_default_single_rewards_wallet_wire_and_cold = growth.GrowthBundleTests.test_every_flag_default_single_and_original_max_batch_items_all_money_metadata_and_cold_replay

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_three_rules_nine_decoded_original_rows_and_every3650_old_hash(self):
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (3691, 2721))
        self.assertEqual(len(self.baseline['original_rows']), 9)
        additions = set(map(str, self.baseline['candidate_ids'])) | {'1001706','40103331','40103332','20261094',
            '1001847','1801034','1801043','2490269','2490658','2490659','2491135','2491181','2491407','2491408',
            '2491409','3000353','20271056','20271057','20271058','20271059','40103322','40103333','40103334',
            '1001118','1001376','1001408','1001409','1001415','1001837','1001838','1001839','1001840','1001848',
            '1801435','2400221','2490982','3000137','3000344'}
        self.assertEqual(set(self.rules['items']) - set(self.baseline['existing_rule_sha256']), additions)
        self.assertEqual(set(self.rules['unsupported']), set(self.baseline['prior_unsupported_ids']) - additions)
        for key, row in self.baseline['expected_rules'].items():
            self.assertEqual(self.rules['items'][key], {k: v for k, v in row.items() if k != 'wallets'})
        for key, digest in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), digest, key)
        self.assertEqual((contribution.ITEM, contribution.POINTS), (3000008, 50))
        self.assertEqual(contribution.rule(), self.rows['3000008'])
        for tid in TOKENS:
            self.assertEqual(contribution.rule(tid), self.baseline['token_contracts'][str(tid)]['row'])

    def test_strict_scripts_ten_lifetime_edges_and_unknown_contracts_stay_guarded(self):
        bindings = {int(k): v['binding'] for k, v in self.policies.items()}
        for tid in self.baseline['candidate_ids']:
            row = self.rows[str(tid)]
            for change in (dict(other_effect=row['other_effect'] + 'UnknownCall()'), dict(condition='return IsVIP()'),
                    dict(cost_item=1), dict(other_batch_effect='UnknownCall()')):
                with self.assertRaises(ValueError):
                    compile_simple(dict(row, **change), self.mall_catalog.items, bindings, money_limits=self.limits)
        path = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        read, checks = Path.read_bytes, 0
        for tid in self.baseline['source_reward_lifetime_ids']:
            sources = [key for key, row in self.baseline['expected_rules'].items() if int(key) == tid or any(g['template_id'] == tid for g in row['grants'])]
            for source in sources:
                policies, document = deepcopy(self.policies), deepcopy(self.rules)
                policies[str(tid)]['expire_type'] = 1
                raw = json.dumps(policies).encode()
                del document['items'][source]
                with patch.object(Path, 'read_bytes', lambda p: raw if p == path else read(p)):
                    apply_simple_rules(document)
                self.assertNotIn(source, document['items'], (tid, source))
                checks += 1
        self.assertEqual(checks, 10)
        for key in ('182447', '2100208', '2400150', '2490114', '2490548'):
            self.assertIn(key, self.rules['unsupported'])


class FamilyTokenConsumers(unittest.TestCase):
    setUp = legacy.ContributionTests.setUp
    fixture = legacy.ContributionTests.fixture

    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def raw(self, mall, *, position=0, tick=1, batch=1, **kwargs):
        return request(actor=mall.actor, slot=position, tick=tick, batch=batch, indices=(), amounts=(), **kwargs)

    def unchanged(self, mall, before, saved):
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def paid(self, owner, mall, raw, item, quantity):
        before = deepcopy(mall.store.state)
        expected = deepcopy(before)
        points, cooldown = TOKENS[item.template_id]
        expected.social['item_contributions'][legacy.KEY] = expected.social['item_contributions'].get(legacy.KEY, 0) + points * quantity
        expected.items.remove(item)
        if item.count > quantity:
            expected.items.append(replace(item, count=item.count - quantity))
        token = f'familycont.{owner.session_nonce}.{sha256(raw).hexdigest()}'
        offer = Offer(f'familycont.{item.template_id}', item.template_id, 1, 'points', 0, item.flags & 1)
        expected.receipts[token] = dict(lines=[dict(asdict(offer), quantity=quantity)])
        expected.gift_ready_at[item.template_id] = mall.store.mono_clock() + cooldown / 1000
        packets = contribution.handle(owner, 0x3e80, raw)
        self.assertEqual(mall.store.state, expected)
        self.assertIn(build_result(3, 0, item.template_id, 99), packets)
        self.assertIn(build_used(item.template_id, quantity, item.flags & 1), packets)
        self.assertIn(build_self_contribution(_family_contribution(expected.social, legacy.KEY), notify=True), packets)
        saved = mall.store.path.read_bytes()
        self.assertEqual(contribution.handle(owner, 0x3e80, raw), packets)
        self.unchanged(mall, expected, saved)
        return packets

    def test_three_tiers_both_flags_default_single_and999_exact_complete_state(self):
        for tid in TOKENS:
            for flags in (0, 1):
                for batch in (0, 1, 999):
                    with self.subTest(tid=tid, flags=flags, batch=batch):
                        item = NormalItem(tid, 100, 999, 0, flags=flags)
                        mall, owner, _ = self.fixture([item], name=f'{tid}-{flags}-{batch}')
                        self.paid(owner, mall, self.raw(mall, batch=batch), item, batch or 1)

    def test_invalid_counts_actions_targets_choices_and_malformed_preserve_full_state(self):
        for tid in TOKENS:
            mall, owner, _ = self.fixture([NormalItem(tid, 100, 2, 0, flags=1)], name=str(tid))
            mall.persist()
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            for opts in (dict(batch=3), dict(batch=1000), dict(action=7), dict(action=8), dict(reward=1)):
                replies = contribution.handle(owner, 0x3e80, self.raw(mall, **opts))
                self.assertEqual(result(replies), -120008)
                self.assertEqual(int.from_bytes(replies[-1][17:21], 'big'), tid)
                self.unchanged(mall, before, saved)
            raw = self.raw(mall)
            target = bytearray(raw); target[36] = 1
            choices = request(actor=mall.actor, slot=0, indices=(0,), amounts=(1,))
            for rejected in (bytes(target), choices):
                self.assertEqual(result(contribution.handle(owner, 0x3e80, rejected)), -120008)
                self.unchanged(mall, before, saved)
            for malformed in (raw[:-1], raw + b'x', raw[:36]):
                with self.assertRaises(ValueError):
                    contribution.handle(owner, 0x3e80, malformed)
                self.unchanged(mall, before, saved)
            self.assertIsNone(contribution.handle(owner, 0x3e80, self.raw(mall, container=9)))
            self.assertIsNone(contribution.handle(owner, 0x3e80, self.raw(mall, position=31)))
            foreign = raw[:16] + (mall.actor + 1).to_bytes(8, 'big') + raw[24:]
            self.assertIsNone(contribution.handle(owner, 0x3e80, foreign))
            self.unchanged(mall, before, saved)

    def test_no_guild_duel_and_each_original_restricted_buff_reject_atomically(self):
        for tid in TOKENS:
            mall, owner, _ = self.fixture([NormalItem(tid, 100, 1, 0, flags=1)], name=str(tid))
            mall.persist()
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            owner.social.family_for = lambda actor: None
            self.assertEqual(result(contribution.handle(owner, 0x3e80, self.raw(mall))), -120008)
            owner.social.family_for = lambda actor: dict(id=legacy.FAMILY)
            owner.player_combat = SimpleNamespace(lease=SimpleNamespace(token='phase80-duel'),
                manager=SimpleNamespace(relations=SimpleNamespace(members={'phase80-duel'})))
            self.assertEqual(result(contribution.handle(owner, 0x3e80, self.raw(mall))), -120008)
            owner.player_combat = None
            for restricted in (30001, 30002, 3401):
                buff = Mock(side_effect=lambda state, actor, tid, now: tid == restricted)
                owner.active[0].entry_skills = SimpleNamespace(state={}, clock=lambda: 100., _buff=buff)
                self.assertEqual(result(contribution.handle(owner, 0x3e80, self.raw(mall))), -120008)
                self.assertIn(restricted, [call.args[2] for call in buff.call_args_list])
                self.unchanged(mall, before, saved)
            owner.active[0].entry_skills = None
            self.paid(owner, mall, self.raw(mall), before.items[0], 1)

    def test_new_original9999_stacks_reject1000_then_accept999_and_keep_one(self):
        for tid in (2002047, 2002052):
            self.assertEqual(self.catalog.policies[tid].stack_limit, 9999)
            item = NormalItem(tid, 100, 1000, 0, flags=1)
            mall, owner, _ = self.fixture([item], name=str(tid))
            mall.persist()
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertEqual(result(contribution.handle(owner, 0x3e80, self.raw(mall, batch=1000))), -120008)
            self.unchanged(mall, before, saved)
            self.paid(owner, mall, self.raw(mall, batch=999), item, 999)
            self.assertEqual(mall.store.state.items, [replace(item, count=1)])

    def test_independent50_and200ms_cooldowns_exact_boundary_and_reload(self):
        items = [NormalItem(tid, 100 + n, 3, n, flags=1) for n, tid in enumerate(TOKENS)]
        mall, owner, _ = self.fixture(items)
        for item in items:
            self.paid(owner, mall, self.raw(mall, position=item.position, tick=item.position + 1), item, 1)
        loaded, cold, _ = self.fixture(nonce='phase80-cold')
        self.assertEqual(loaded.store.state, mall.store.state)
        for n, (tid, (_, cooldown)) in enumerate(TOKENS.items()):
            self.now[1] = 100. + cooldown / 1000 - .001
            self.now[0] = 1795579200. + cooldown / 1000 - .001
            before, saved = deepcopy(loaded.store.state), loaded.store.path.read_bytes()
            raw = self.raw(loaded, position=n, tick=100+n)
            self.assertEqual(result(contribution.handle(cold, 0x3e80, raw)), -120008)
            self.unchanged(loaded, before, saved)
            self.now[1] = 100. + cooldown / 1000
            self.now[0] = 1795579200. + cooldown / 1000
            item = next(i for i in loaded.store.state.items if i.template_id == tid)
            self.paid(cold, loaded, raw, item, 1)

    def test_combined_personal_int32_exact_cap_and_one_over_without_seniority(self):
        for tid, (points, _) in TOKENS.items():
            for extra in (0, 1):
                mall, owner, _ = self.fixture([NormalItem(tid, 100, 1, 0, flags=1)], name=f'{tid}-{extra}')
                draft = deepcopy(mall.store.state)
                from actor_activity_state import day_start
                draft.social['salary_day'] = day_start(self.now[0])
                draft.social['salary_contributions'][legacy.KEY] = 12
                draft.social['item_contributions'][legacy.KEY] = 2**31 - 1 - 12 - points + extra
                mall.store._commit(draft); mall._restore()
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                if extra:
                    self.assertEqual(result(contribution.handle(owner, 0x3e80, self.raw(mall))), -120008)
                    self.unchanged(mall, before, saved)
                else:
                    self.paid(owner, mall, self.raw(mall), before.items[0], 1)
                    self.assertEqual(_family_contribution(mall.store.state.social, legacy.KEY), 2**31 - 1)

    def test_all_three_write_failures_stale_new_and_replay_template_identity(self):
        import native_inventory_store
        for tid in TOKENS:
            name = str(tid)
            mall, owner, _ = self.fixture([NormalItem(tid, 100, 2, 0, flags=1)], name=name)
            mall.persist()
            stale, other, _ = self.fixture(name=name, nonce='stale')
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            raw = self.raw(mall)
            with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('phase80 contribution failure')) as fail:
                with self.assertRaisesRegex(OSError, 'phase80 contribution failure'):
                    contribution.handle(owner, 0x3e80, raw)
            fail.assert_called_once()
            self.unchanged(mall, before, saved)
            self.paid(owner, mall, raw, before.items[0], 1)
            latest = mall.store.path.read_bytes()
            self.assertEqual(result(replies := contribution.handle(other, 0x3e80, raw)), -120008)
            self.assertIn(build_result(3, -120008, tid, 99), replies)
            self.assertEqual(stale.store.path.read_bytes(), latest)
            # A stale receipt still carries its own template even after the old bag slot changes.
            reader, replay_owner, _ = self.fixture(name=name, nonce=owner.session_nonce)
            draft = deepcopy(mall.store.state)
            draft.items = [replace(i, template_id=9554005) if i.template_id == tid else i for i in draft.items]
            mall.store._commit(draft); mall._restore()
            snapshot = deepcopy(reader.store.state)
            replies = contribution.handle(replay_owner, 0x3e80, raw, replay_only=True)
            self.assertIn(build_result(3, -120008, tid, 99), replies)
            self.assertEqual(reader.store.state, snapshot)
            self.assertEqual(reader.store.path.read_bytes(), mall.store.path.read_bytes())

    def test_receipt_capacity_only_replay_and_sparse_selected_stack_in_full_bag(self):
        for tid in TOKENS:
            mall, owner, _ = self.fixture([NormalItem(tid, 100, 2, 0, flags=1), NormalItem(tid, 101, 3, 31, flags=1)], name=str(tid))
            draft = deepcopy(mall.store.state)
            for position in range(1, 31):
                draft.items.append(NormalItem(150241, 200 + position, 1, position, flags=1))
            mall.store._commit(draft); mall._restore()
            self.assertEqual(len(mall.store.state.items), 32)
            raw = self.raw(mall, position=31, batch=3)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertIsNone(contribution.handle(owner, 0x3e80, raw, replay_only=True))
            with patch.object(contribution, 'MAX_RECEIPTS', 0):
                self.assertEqual(result(contribution.handle(owner, 0x3e80, raw)), -120008)
            self.unchanged(mall, before, saved)
            self.paid(owner, mall, raw, next(i for i in before.items if i.guid == 101), 3)
            self.assertIn(before.items[0], mall.store.state.items)
            after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch.object(contribution, 'MAX_RECEIPTS', 0):
                self.assertEqual(result(contribution.handle(owner, 0x3e80, raw, replay_only=True)), 0)
            self.unchanged(mall, after, saved)


class FamilyBundleSessions(unittest.TestCase):
    packet = shared.PartnerSupplySessions.packet
    enter = shared.PartnerSupplySessions.enter
    cold = shared.PartnerSupplySessions.cold
    unchanged = shared.PartnerSupplySessions.unchanged
    gift_raw = shared.PartnerSupplySessions.gift_raw
    use_gift = shared.PartnerSupplySessions.use_gift
    open_source = shared.PartnerSupplySessions.open_source
    skill_raw = golden.ChildGoldenBundleSessions.skill_raw
    skill_error = child.ChildSupplementSessions.skill_error
    consume = child.ChildSupplementSessions.consume

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def make_fixture(self, *, family=True):
        import child_adoption
        import child_care
        from child_skill_progression import rules
        fixture, session, mall, _ = growth.GrowthBundleSessionTests.make_fixture(self, family=family)
        draft = deepcopy(mall.store.state)
        owner = child_adoption.new_child(dict(name='帮贡礼包验收', nickname='师兄', trend=3, powers=[6, 9]),
            slot=1, rid=0x100000020080, now=int(fixture.wall[0]), career=5)
        draft.children['children'] = [owner]
        child_care.settle(draft.children, int(fixture.wall[0]))
        ranks, _ = rules()
        draft.children['skills'].update(entries=[[30101, 0, 0]], collect_value=ranks[30101][6])
        _, draft.powers = session.prepare_identity_profile(draft)
        mall.store._commit(draft); mall._restore()
        session, mall = self.cold(fixture, session, mall)
        return fixture, session, mall, deepcopy(mall.store.state)

    def use_token(self, fixture, session, mall, item, *, batch=1, raw=None, failure=False):
        fixture.mono[0] += 1
        raw = raw or self.gift_raw(fixture, item, batch)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        profile = deepcopy(session.profile)
        family = session.social.family_for(fixture.actor)
        expected_family = deepcopy(family)
        expected = deepcopy(before)
        quantity = batch or 1
        points, cooldown = TOKENS[item.template_id]
        key = f"{family['id']:016x}"
        expected.social['item_contributions'][key] = expected.social['item_contributions'].get(key, 0) + points * quantity
        member, = [m for m in expected_family['members'] if m['id'] == fixture.actor]
        member['contribution'] += points * quantity
        expected.items.remove(item)
        if item.count > quantity:
            expected.items.append(replace(item, count=item.count-quantity))
        marker = Offer(f'familycont.{item.template_id}', item.template_id, 1, 'points', 0, item.flags & 1)
        expected.receipts[f'familycont.{session.session_nonce}.{sha256(raw).hexdigest()}'] = dict(lines=[dict(asdict(marker), quantity=quantity)])
        expected.gift_ready_at[item.template_id] = fixture.mono[0] + cooldown / 1000
        if failure:
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('phase80 token disk failure')) as failed:
                with self.assertRaisesRegex(OSError, 'phase80 token disk failure'):
                    session.handle_request(0x3e80, raw)
            failed.assert_called_once()
            self.unchanged(mall, before, saved)
        replies = session.handle_request(0x3e80, raw)
        self.assertEqual(result(replies), 0, fixture.case.events[-2:])
        self.assertIn(build_used(item.template_id, quantity, item.flags & 1), replies)
        self.assertIn(build_self_contribution(_family_contribution(expected.social, key), notify=True), replies)
        self.assertEqual(mall.store.state, expected)
        self.assertEqual(session.profile, profile)
        self.assertEqual(session.social.family_for(fixture.actor), expected_family)
        saved = mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3e80, raw)), 0)
        self.unchanged(mall, expected, saved)
        return raw

    def material(self, fixture, session, mall, action, count, *, failure=False):
        import native_equipment_growth as equipment_growth
        from achievement_events import record, record_changes
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        item = next(i for i in before.items if i.template_id == 10701024)
        command = dict(action=action, slot=0, material_container=2, material_position=item.position, count=count)
        role = dict(fixture.role, inventory=[asdict(i) for i in before.items])
        plan = equipment_growth.quote(role, before.cultivation['longzhu'], command, fixture.wall[0])
        self.assertEqual(plan['growth_result']['used'], count)
        mid = 0x4330 if action == 'jinggong' else 0x4336
        raw = self.packet(fixture, mid, struct.pack('>HBHH', 0, 2, item.position, count))
        expected = deepcopy(before)
        expected.cultivation['longzhu'] = plan['progress']
        expected.items.remove(item)
        if item.count > count:
            expected.items.append(replace(item, count=item.count-count))
        cost = plan['costs']['silver_total']
        bound = min(cost, before.wallets['bound_silver'])
        expected.wallets['bound_silver'] -= bound
        expected.wallets['silver'] -= cost - bound
        if action == 'jinggong':
            record(expected, 155)
        record_changes(before, expected, mall.store)
        profile, expected.powers = session.prepare_identity_profile(expected)
        token = 'cv_' + sha256(session.cultivation.nonce.encode() + b'\0longzhu\0' + raw).hexdigest()
        expected.cultivation_history[token] = dict(system='longzhu', command=command, response=[plan['response'].hex()])
        if failure:
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase80 growth disk failure')) as failed:
                rejected = session.handle_request(mid, raw)
            self.assertTrue(failed.called)
            self.assertNotIn(plan['response'], rejected)
            self.unchanged(mall, before, saved)
        replies = session.handle_request(mid, raw)
        self.assertIn(plan['response'], replies)
        self.assertEqual(mall.store.state, expected)
        self.assertEqual(session.profile, profile)
        saved = mall.store.path.read_bytes()
        self.assertIn(plan['response'], session.handle_request(mid, raw))
        self.unchanged(mall, expected, saved)
        return cost

    def test_all_three_sources_both_flags_consume_all_rewards_and_full_cold_state(self):
        for box in self.baseline['candidate_ids']:
            for flags in (0, 1):
                with self.subTest(box=box, flags=flags):
                    fixture, session, mall, base = self.make_fixture()
                    self.open_source(fixture, session, mall, base, box, flags)
                    token = next(i for i in mall.store.state.items if i.template_id in TOKENS)
                    points = TOKENS[token.template_id][0] * token.count
                    self.assertEqual(points, {1001374: 20, 1001375: 30, 2490705: 10}[box])
                    self.use_token(fixture, session, mall, token, batch=token.count)
                    session, mall = self.cold(fixture, session, mall)
                    if box in (1001374, 1001375):
                        quantity = {1001374: 10, 1001375: 20}[box]
                        costs = [self.material(fixture, session, mall, action, quantity // 2) for action in ('jinggong', 'zhuomo')]
                        money = {1001374: 500000, 1001375: 750000}[box]
                        self.assertEqual(mall.store.state.wallets['bound_silver'], max(0, money-sum(costs)))
                        self.assertEqual(mall.store.state.wallets['silver'], base.wallets['silver']-max(0, sum(costs)-money))
                    if box == 1001375:
                        self.consume(fixture, session, mall, 30101)
                        self.assertEqual(mall.store.state.wallets['silver'], base.wallets['silver']-max(0, sum(costs)-750000)-50000)
                    if box == 2490705:
                        self.use_gift(fixture, session, mall, 150020)
                        self.assertEqual(mall.store.state.wallets, dict(base.wallets, bound_silver=150000, xiuwei=100000))
                    self.assertEqual(totals(mall.store.state), totals(base))
                    session, mall = self.cold(fixture, session, mall)
                    family = session.social.family_for(fixture.actor)
                    self.assertEqual(_family_contribution(mall.store.state.social, f"{family['id']:016x}"), points)
                    session.close()

    def test_all_three_receipts_win_empty_recovery_and_other_token_slot_reuse(self):
        fixture, session, mall, base = self.make_fixture()
        for tid in TOKENS:
            mall.store._commit(deepcopy(base)); mall._restore()
            execute(mall, dict(action='grant', template_id=tid, count=1, bound=1), f'{tid:032x}')
            item = next(i for i in mall.store.state.items if i.template_id == tid)
            raw = self.use_token(fixture, session, mall, item)
            expected, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertEqual(result(session.handle_request(0x3e80, raw)), 0)
            self.unchanged(mall, expected, saved)
            execute(mall, dict(action='grant', template_id=9554005, count=1, bound=1), f'{tid+1:032x}')
            medicine = next(i for i in mall.store.state.items if i.template_id == 9554005)
            self.assertEqual(medicine.position, item.position)
            expected, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            replies = session.handle_request(0x3e80, raw)
            self.assertIn(build_used(tid, 1, 1), replies)
            self.assertIn(build_result(3, 0, tid, 99), replies)
            self.assertNotIn(build_used(9554005, 1, 1), replies)
            self.unchanged(mall, expected, saved)
            # A new request still reaches the medicine consumer.
            new_raw = self.gift_raw(fixture, medicine)
            self.assertEqual(result(session.handle_request(0x3e80, new_raw)), 0)
            self.assertEqual(totals(mall.store.state)[9554005], 0)
            other = 2002052 if tid != 2002052 else 2002047
            execute(mall, dict(action='grant', template_id=other, count=1, bound=1), f'{tid+2:032x}')
            replacement = next(i for i in mall.store.state.items if i.template_id == other)
            self.assertEqual(replacement.position, item.position)
            expected, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            replies = session.handle_request(0x3e80, raw)
            self.assertIn(build_used(tid, 1, 1), replies)
            self.assertIn(build_result(3, 0, tid, 99), replies)
            self.unchanged(mall, expected, saved)
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_actual_sources_selected_second_guid_split_tokens_and_full_bag_consumption(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            mall.store._commit(deepcopy(base)); mall._restore()
            execute(mall, dict(action='grant', template_id=box, count=2, bound=1), f'{box:032x}')
            draft = deepcopy(mall.store.state)
            sources = [i for i in draft.items if i.template_id == box]
            if len(sources) == 1:
                first, = sources
                draft.items.remove(first)
                second_guid = mall.store.allocate_guid(draft, {i.guid for i in draft.items} | {first.guid})
                occupied = {i.position for i in draft.items} | {first.position}
                second = replace(first, guid=second_guid, count=1, position=next(n for n in range(32) if n not in occupied))
                sources = [replace(first, count=1), second]
                draft.items.extend(sources)
            self.assertEqual(len(sources), 2)
            mall.store._commit(draft); mall._restore()
            self.use_gift(fixture, session, mall, box, item=sources[1], batch=0)
            self.assertIn(sources[0], mall.store.state.items)
            draft = deepcopy(mall.store.state)
            token = next(i for i in draft.items if i.template_id in TOKENS)
            draft.items.remove(token)
            first = replace(token, count=1)
            guid = mall.store.allocate_guid(draft, {i.guid for i in draft.items} | {token.guid})
            occupied = {i.position for i in draft.items} | {token.position}
            second = replace(token, guid=guid, count=token.count-1, position=next(n for n in range(32) if n not in occupied))
            draft.items.extend([first, second])
            for position in range(32):
                if position not in {i.position for i in draft.items}:
                    guid = mall.store.allocate_guid(draft, {i.guid for i in draft.items})
                    draft.items.append(NormalItem(150241, guid, 1, position, flags=1))
            mall.store._commit(draft); mall._restore()
            self.assertEqual(len(mall.store.state.items), 32)
            self.use_token(fixture, session, mall, second, batch=second.count)
            self.assertIn(first, mall.store.state.items)
            self.assertIn(sources[0], mall.store.state.items)
            self.assertNotIn(second, mall.store.state.items)
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_actual_source_consumer_save_failures_same_byte_retry_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            self.open_source(fixture, session, mall, base, box)
            token = next(i for i in mall.store.state.items if i.template_id in TOKENS)
            self.use_token(fixture, session, mall, token, batch=token.count, failure=True)
            if box in (1001374, 1001375):
                for action in ('jinggong', 'zhuomo'):
                    self.material(fixture, session, mall, action, 1, failure=True)
            if box == 1001375:
                mid, raw = self.skill_raw(fixture, 30101)
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('phase80 child failure')):
                    self.assertLess(self.skill_error(session.handle_request(mid, raw), mid), 0)
                self.unchanged(mall, before, saved)
                self.consume(fixture, session, mall, 30101, raw=(mid, raw))
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_full_session_no_family_foreign_and_malformed_requests_preserve_state(self):
        fixture, session, mall, base = self.make_fixture(family=False)
        for box in self.baseline['candidate_ids']:
            self.open_source(fixture, session, mall, base, box)
            token = next(i for i in mall.store.state.items if i.template_id in TOKENS)
            raw = self.gift_raw(fixture, token)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertEqual(result(session.handle_request(0x3e80, raw)), -120008)
            self.unchanged(mall, before, saved)
            for malformed in (raw[:-1], raw + b'x'):
                with self.assertRaises(ValueError):
                    session.handle_request(0x3e80, malformed)
                self.unchanged(mall, before, saved)
            foreign = raw[:16] + (fixture.actor+1).to_bytes(8, 'big') + raw[24:]
            self.assertEqual(session.handle_request(0x3e80, foreign), [])
            self.unchanged(mall, before, saved)
        session.close()


if __name__ == '__main__':
    unittest.main()
