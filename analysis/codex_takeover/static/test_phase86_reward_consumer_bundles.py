"""七种礼包：师妹蓝精要、天魁币、子礼包和原星·元消费链。"""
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
from gift_simple_rules import apply_simple_rules, compile_additional_money
from money_protocol import build_money_sync
from native_items import build_used, build_result
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from static import test_phase58_growth_bundles as growth
from static import test_phase68_jingwei_bundles as chess
from static import test_phase73_child_golden_bundles as child_wire
from static import test_phase74_child_supplement_bundles as child
from static import test_phase85_growth_reward_bundles as previous
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase86_reward_consumer_bundles_baseline_20261201.json'
COIN = 20160010


def pay(test, mall, handler, gifts, raw, item, batch, now, *, failure=False):
    from achievement_events import record_changes
    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
    amount = batch or 1
    expected = deepcopy(before)
    expected.items.remove(item)
    if item.count > amount:
        expected.items.append(replace(item, count=item.count-amount))
    expected.wallets['tiankui'] = expected.wallets.get('tiankui', 0) + 20*amount
    marker = Offer(f'use.{COIN}.1.0', COIN, 1, 'points', 0, 1)
    expected.receipts['gift.' + gifts.nonce + '.' + sha256(raw).hexdigest()] = dict(lines=[dict(asdict(marker), quantity=amount)])
    expected.gift_ready_at = {tid: end for tid, end in before.gift_ready_at.items() if end > now}
    expected.gift_ready_at[COIN] = now + .05
    record_changes(before, expected, mall.store)
    wire = bytearray(mall.money())
    struct.pack_into('>Q', wire, 20+9*8, expected.wallets['tiankui'])
    if failure:
        with patch('native_purchase_store.os.replace', side_effect=OSError('phase86 coin save')) as failed:
            replies = handler.handle_request(0x3E80, raw)
        test.assertTrue(failed.called)
        test.assertLess(result(replies), 0)
        test.assertEqual(mall.store.state, before)
        test.assertEqual(mall.store.path.read_bytes(), saved)
    replies = handler.handle_request(0x3E80, raw)
    test.assertEqual(result(replies), 0)
    test.assertIn(bytes(wire), replies)
    test.assertIn(build_used(COIN, amount, 1), replies)
    test.assertEqual(mall.store.state, expected)
    saved = mall.store.path.read_bytes()
    test.assertEqual(result(handler.handle_request(0x3E80, raw)), 0)
    test.assertEqual(mall.store.state, expected)
    test.assertEqual(mall.store.path.read_bytes(), saved)


class RewardConsumerRules(unittest.TestCase):
    setUp = previous.GrowthRewardRules.setUp
    connect = previous.GrowthRewardRules.connect
    test_all_new_rules_and_every_old_rule_preserved = previous.GrowthRewardRules.test_eight_original_rules_and_every_existing_rule_preserved
    test_source_saves_rollback_and_same_request_retry = previous.GrowthRewardRules.test_failed_source_saves_rollback_and_same_request_retries
    test_original_source_level_batch_slots_and_cooldowns = previous.GrowthRewardRules.test_original_level_batch_slots_and_exact_cooldowns

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_both_flags_default_single_exact_rewards_money_metadata_and_cold(self):
        slots = {'silver': 0, 'bound_silver': 1, 'bound_points': 2, 'shenbing_soul': 13, 'tiankui': 9}
        for key, rule in self.baseline['expected_rules'].items():
            for flags in (0, 1):
                for batch in (0, 1):
                    with self.subTest(source=key, flags=flags, batch=batch):
                        label = f'{key}-{flags}-{batch}'
                        mall, gifts, _ = self.connect(int(key), flags=flags, label=label)
                        mall.money_template = build_money_sync(mall.actor, range(1000, 1038), negative=range(38),
                            weekly=[(i, i+1, i+2, i+3, i+4, i+5) for i in range(38)])
                        before = deepcopy(mall.store.state)
                        wire = bytearray(mall.money())
                        replies = gifts.handle_request(0x3E80, request(batch=batch, slot=7, actor=mall.actor, indices=(), amounts=()))
                        self.assertEqual(result(replies), 0, self.events[-2:])
                        self.assertEqual(Counter({i.template_id: sum(j.count for j in mall.store.state.items if j.template_id == i.template_id) for i in mall.store.state.items}), Counter({g['template_id']: g['count'] for g in rule['grants']}))
                        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items))
                        expected = dict(before.wallets)
                        for grant in rule['wallet_grants']:
                            currency = grant['currency']
                            expected[currency] = expected.get(currency, 0) + grant['count']
                            struct.pack_into('>Q', wire, 20+slots[currency]*8, expected[currency])
                        self.assertEqual(mall.store.state.wallets, expected)
                        self.assertIn(bytes(wire), replies)
                        cold, _, _ = self.connect(int(key), flags=flags, label=label)
                        self.assertEqual(cold.store.state, mall.store.state)

    def test_wallet_exact_caps_and_one_over_include_999_original_tiankui_items(self):
        for key, rule in self.baseline['expected_rules'].items():
            amounts = Counter()
            batch = 999 if int(key) == COIN else 1
            for grant in rule['wallet_grants']:
                amounts[grant['currency']] += grant['count']*batch
            for capacity in rule.get('wallet_capacity_checks', []):
                for extra in (0, 1):
                    with self.subTest(source=key, currency=capacity['currency'], extra=extra):
                        mall, gifts, _ = self.connect(int(key), count=batch, label=f'cap-{key}-{capacity["currency"]}-{extra}')
                        state = deepcopy(mall.store.state)
                        state.wallets[capacity['currency']] = capacity['maximum']-amounts[capacity['currency']]+extra
                        mall.store._commit(state); mall._restore()
                        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                        replies = gifts.handle_request(0x3E80, request(batch=batch, slot=7, actor=mall.actor, indices=(), amounts=()))
                        if extra:
                            self.assertLess(result(replies), 0)
                            self.assertEqual(mall.store.state, before)
                            self.assertEqual(mall.store.path.read_bytes(), saved)
                            if int(key) == COIN:
                                from native_system_chat import build_system_chat
                                self.assertIn(build_system_chat(capacity['notice'], server_time=int(self.wall[0])), replies)
                        else:
                            self.assertEqual(result(replies), 0)
                            self.assertEqual(mall.store.state.wallets[capacity['currency']], capacity['maximum'])

    def test_coin_both_flags_default_partial_max_full_bag_save_retry_and_cold(self):
        for flags in (0, 1):
            for batch in (0, 1, 3, 999):
                with self.subTest(flags=flags, batch=batch):
                    label = f'coin-{flags}-{batch}'
                    mall, gifts, _ = self.connect(COIN, flags=flags, count=1000, free=[], label=label)
                    mall.persist()
                    item = next(i for i in mall.store.state.items if i.template_id == COIN)
                    raw = request(batch=batch, slot=item.position, actor=mall.actor, indices=(), amounts=())
                    pay(self, mall, gifts, gifts, raw, item, batch, self.mono[0], failure=True)
                    cold, _, _ = self.connect(COIN, flags=flags, count=1000, free=[], label=label)
                    expected = deepcopy(mall.store.state)
                    expected.items.sort(key=lambda i: i.position)
                    self.assertEqual(cold.store.state, expected)

    def test_coin_original_ten_level_999_batch_and_exact50ms_cold_boundary(self):
        mall, gifts, _ = self.connect(COIN, count=1000, level=9, label='low')
        mall.persist()
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        raw = request(slot=7, actor=mall.actor, indices=(), amounts=())
        self.assertLess(result(gifts.handle_request(0x3E80, raw)), 0)
        self.assertEqual(mall.store.state, before); self.assertEqual(mall.store.path.read_bytes(), saved)
        mall, gifts, _ = self.connect(COIN, count=1000, level=10, label='ready')
        mall.persist()
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        over = request(batch=1000, slot=7, actor=mall.actor, indices=(), amounts=())
        self.assertLess(result(gifts.handle_request(0x3E80, over)), 0)
        self.assertEqual(mall.store.state, before); self.assertEqual(mall.store.path.read_bytes(), saved)
        item = next(i for i in mall.store.state.items if i.template_id == COIN)
        pay(self, mall, gifts, gifts, raw, item, 1, 100.)
        mall, gifts, _ = self.connect(COIN, count=1000, level=10, label='ready')
        self.mono[0] = 100.049
        raw = request(tick=2, slot=7, actor=mall.actor, indices=(), amounts=())
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertLess(result(gifts.handle_request(0x3E80, raw)), 0)
        self.assertEqual(mall.store.state, before); self.assertEqual(mall.store.path.read_bytes(), saved)
        self.mono[0] = 100.05
        item = next(i for i in mall.store.state.items if i.template_id == COIN)
        pay(self, mall, gifts, gifts, raw, item, 1, self.mono[0])

    def test_coin_script_condition_and_all_source_reward_lifetimes_are_strict(self):
        row = self.rows[str(COIN)]
        bindings = {int(k): v['binding'] for k, v in self.policies.items()}
        for change in (dict(condition='return true'), dict(other_effect=row['other_effect']+'UnknownCall()'), dict(batch_max=1000)):
            with self.assertRaises(ValueError):
                compile_additional_money(dict(row, **change), self.mall_catalog.items, bindings, self.limits)
        path = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        read = Path.read_bytes
        for tid in [*self.baseline['candidate_ids'], COIN, 1083001, 45002801]:
            changed = deepcopy(self.policies); changed[str(tid)]['expire_type'] = 1
            raw = json.dumps(changed).encode()
            document = deepcopy(self.rules)
            for key in self.baseline['expected_rules']:
                del document['items'][key]
            with patch.object(Path, 'read_bytes', lambda p: raw if p == path else read(p)):
                apply_simple_rules(document)
            for key, rule in self.baseline['expected_rules'].items():
                affected = tid == int(key) or tid in {g['template_id'] for g in rule['grants']}
                self.assertEqual(key in document['items'], not affected, (tid, key))


class RewardConsumerSessions(unittest.TestCase):
    enter = growth.GrowthBundleSessionTests.enter
    packet = growth.GrowthBundleSessionTests.packet
    cold = previous.GrowthRewardSessions.cold
    material = previous.GrowthRewardSessions.material
    skill_raw = child_wire.ChildGoldenBundleSessions.skill_raw
    skill_error = child.ChildSupplementSessions.skill_error
    consume = child.ChildSupplementSessions.consume
    use_request = chess.JingweiBundleSessions.use_request
    import_star = chess.JingweiBundleSessions.import_star
    unchanged = chess.JingweiBundleSessions.unchanged

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def make_fixture(self):
        import child_adoption
        import child_care
        from child_skill_progression import rules
        fixture, session, mall, _ = growth.GrowthBundleSessionTests.make_fixture(self)
        draft = deepcopy(mall.store.state)
        owner = child_adoption.new_child(dict(name='蓝精要礼包验收', nickname='师兄', trend=3, powers=[6, 9]),
            slot=1, rid=0x100000020086, now=int(fixture.wall[0]), career=5)
        draft.children['children'] = [owner]
        child_care.settle(draft.children, int(fixture.wall[0]))
        draft.children['skills'].update(entries=[[20101, 0, 0]], collect_value=rules()[0][20101][6])
        draft.wallets['tiankui'] = 0
        _, draft.powers = session.prepare_identity_profile(draft)
        mall.store._commit(draft); mall._restore()
        session, mall = self.cold(fixture, session, mall)
        return fixture, session, mall, deepcopy(mall.store.state)

    def open_source(self, fixture, session, mall, base, box, flags):
        from gm_core import execute
        mall.store._commit(deepcopy(base)); mall._restore()
        execute(mall, dict(action='grant', template_id=box, count=1, bound=flags), f'{box*10+flags:032x}')
        fixture.mono[0] += 1
        fixture.use(session, mall, box)

    def test_all_seven_sources_both_flags_actual_consumers_full_state_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            for flags in (0, 1):
                with self.subTest(source=box, flags=flags):
                    self.open_source(fixture, session, mall, base, box, flags)
                    session, mall = self.cold(fixture, session, mall)
                    if box in self.baseline['source_groups']['tiankui']:
                        item = next(i for i in mall.store.state.items if i.template_id == COIN)
                        fixture.mono[0] += 1
                        raw = self.use_request(fixture, item, item.count)
                        pay(self, mall, session, session.gifts, raw, item, item.count, fixture.mono[0])
                    elif box in self.baseline['source_groups']['child']:
                        self.consume(fixture, session, mall, 20101)
                    elif box == 2490192:
                        fixture.mono[0] += 1
                        fixture.use(session, mall, 2490193)
                    else:
                        self.assertEqual(box, 20271061)
                        self.import_star(fixture, session, mall, 1)
                        self.assertEqual(mall.store.state.cultivation['jingwei']['bag']['2801'], 1)
                    if box != 20271061:
                        item = next(i for i in mall.store.state.items if i.template_id in (10701019, 10701024))
                        self.material(fixture, session, mall, item, 'jinggong', 1)
                    session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_actual_source_coins_capacity_save_failure_retry_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['source_groups']['tiankui']:
            for extra in (0, 1):
                self.open_source(fixture, session, mall, base, box, 1)
                item = next(i for i in mall.store.state.items if i.template_id == COIN)
                draft = deepcopy(mall.store.state); draft.wallets['tiankui'] = 50000-item.count*20+extra
                mall.store._commit(draft); mall._restore()
                raw = self.use_request(fixture, item, item.count)
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                if extra:
                    self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
                    self.unchanged(mall, before, saved)
                else:
                    pay(self, mall, session, session.gifts, raw, item, item.count, fixture.mono[0], failure=True)
                session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_actual_blue_training_save_failure_retries_without_redrawing(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['source_groups']['child']:
            self.open_source(fixture, session, mall, base, box, 1)
            mid, raw = self.skill_raw(fixture, 20101)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase86 blue training save')) as failed:
                with patch('native_children.randbelow', return_value=0):
                    replies = session.handle_request(mid, raw)
            self.assertTrue(failed.called)
            self.assertLess(self.skill_error(replies, mid), 0)
            self.unchanged(mall, before, saved)
            self.consume(fixture, session, mall, 20101, raw=(mid, raw))
            session, mall = self.cold(fixture, session, mall)
        session.close()
