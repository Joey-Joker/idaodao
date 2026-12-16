"""四种无双武境礼、10点神魄和原15神魄激活链；仅系统Temp角色。"""
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_simple_rules import apply_simple_rules
from native_items import build_result, build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from shenbing_protocol import build_activate_response
from shenbing_state import decode_progress, result_from_packet
from static import test_phase58_growth_bundles as growth_fixture
from static import test_phase68_jingwei_bundles as previous
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase69_soul_bundles_baseline_20261201.json'
SOUL = 1082013


class SoulBundleRules(unittest.TestCase):
    connect = previous.JingweiBundleRules.connect
    setUp = previous.JingweiBundleRules.setUp
    test_each_failed_open_save_rolls_back_and_retries = previous.JingweiBundleRules.test_each_failed_open_save_rolls_back_and_retries
    test_original_source_level_batch_slots_and_exact_cooldowns = previous.JingweiBundleRules.test_original_level_batch_slots_and_exact_cooldowns
    test_eight_source_wallet_exact_caps_and_one_over = previous.JingweiBundleRules.test_eight_source_silver_exact_caps_and_one_over
    test_strict_scripts_seven_original_lifetimes_and_unrelated_guards = previous.JingweiBundleRules.test_strict_scripts_all_five_lifetimes_and_unrelated_guards
    test_sixteen_binding_default_single_openings_wire_and_cold = previous.JingweiBundleRules.test_sixteen_binding_default_single_openings_wire_and_cold

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_five_rules_seven_original_rows_and_all_3608_existing_hashes(self):
        self.assertEqual(len(self.baseline['original_rows']), 7)
        for key, expected in self.baseline['expected_rules'].items():
            self.assertEqual(self.rules['items'][key], {k: v for k, v in expected.items() if k != 'wallets'})
            self.assertNotIn(key, self.rules['unsupported'])
        self.assertEqual(self.rules['items'][str(SOUL)], self.baseline['original_soul_rule'])
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)

    def test_original_soul_both_bindings_default_single_partial_max_batch_and_full_bag(self):
        for flags in (0, 1):
            for batch in (0, 1, 3, 9999):
                with self.subTest(flags=flags, batch=batch):
                    amount = batch or 1
                    mall, gifts, _ = self.connect(SOUL, flags=flags, count=amount, label=f'soul-{flags}-{batch}', free=[])
                    mall.persist()
                    before = deepcopy(mall.store.state)
                    wire = bytearray(mall.money())
                    struct.pack_into('>Q', wire, 20 + 13 * 8, before.wallets.get('shenbing_soul', 0) + amount * 10)
                    raw = request(batch=batch, indices=(), amounts=())
                    replies = gifts.handle_request(0x3E80, raw)
                    self.assertEqual(result(replies), 0)
                    self.assertEqual(mall.store.state.wallets, before.wallets | {'shenbing_soul': before.wallets.get('shenbing_soul', 0) + amount * 10})
                    self.assertEqual(mall.store.state.items, [i for i in before.items if i.template_id != SOUL])
                    self.assertEqual([p for p in replies if int.from_bytes(p[4:8], 'big') == 0x6CD], [bytes(wire)])
                    self.assertIn(build_used(SOUL, amount, flags), replies)
                    saved = mall.store.path.read_bytes()
                    self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                    cold, handler, _ = self.connect(SOUL, flags=flags, count=amount, label=f'soul-{flags}-{batch}', free=[])
                    self.assertEqual(cold.store.state, mall.store.state)
                    self.assertEqual(result(handler.handle_request(0x3E80, raw)), 0)
                    self.assertEqual(cold.store.path.read_bytes(), saved)
        path = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        read = Path.read_bytes
        changed = deepcopy(self.policies)
        changed[str(SOUL)]['expire_type'] = 1
        raw = json.dumps(changed).encode()
        document = deepcopy(self.rules)
        del document['items'][str(SOUL)]
        with patch.object(Path, 'read_bytes', lambda p: raw if p == path else read(p)):
            apply_simple_rules(document)
        self.assertNotIn(str(SOUL), document['items'])


class SoulBundleSessions(unittest.TestCase):
    packet = growth_fixture.GrowthBundleSessionTests.packet
    cold = previous.JingweiBundleSessions.cold
    unchanged = previous.JingweiBundleSessions.unchanged
    make_fixture = growth_fixture.GrowthBundleSessionTests.make_fixture

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.growth_rows = json.loads((OUT / 'phase58_growth_bundles_baseline_20261201.json').read_bytes())['original_growth_materials']

    def enter(self, fixture):
        session, mall = growth_fixture.GrowthBundleSessionTests.enter(self, fixture)
        session.shenbing.wall_clock = lambda: fixture.wall[0]
        return session, mall

    def open_source(self, fixture, session, mall, base, box, flags=1, batch=1):
        from gm_core import execute
        mall.store._commit(deepcopy(base))
        mall._restore()
        execute(mall, dict(action='grant', template_id=box, count=1, bound=flags), f'{box * 100 + flags:032x}')
        fixture.mono[0] += 1
        item = next(i for i in mall.store.state.items if i.template_id == box)
        fixture.tick += 1
        raw = request(tick=fixture.tick, slot=item.position, actor=fixture.actor, batch=batch, indices=(), amounts=())
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0, fixture.case.events[-2:])
        return raw

    def use_request(self, fixture, item, batch):
        fixture.tick += 1
        return request(tick=fixture.tick, slot=item.position, actor=fixture.actor, batch=batch, indices=(), amounts=())

    def use_currency(self, fixture, session, mall, tid, *, batch=1, item=None, raw=None):
        fixture.mono[0] += 1
        before = deepcopy(mall.store.state)
        item = item or next(i for i in before.items if i.template_id == tid)
        raw = raw or self.use_request(fixture, item, batch)
        amount = batch or 1
        currency, unit = ('shenbing_soul', 10) if tid == SOUL else ('xiuwei', 100000)
        expected = deepcopy(before)
        expected.items.remove(item)
        if item.count > amount:
            expected.items.append(replace(item, count=item.count - amount))
        expected.wallets[currency] += amount * unit
        token = 'gift.' + session.gifts.nonce + '.' + sha256(raw).hexdigest()
        offer = Offer(f'use.{tid}.{item.flags}.0', tid, 1, 'points', 0, item.flags)
        expected.receipts[token] = {'lines': [dict(asdict(offer), quantity=amount)]}
        expected.gift_ready_at = {k: end for k, end in before.gift_ready_at.items() if end > fixture.mono[0]}
        expected.gift_ready_at[tid] = fixture.mono[0] + session.gifts.catalog['items'][str(tid)]['cooldown_ms'] / 1000
        wire = bytearray(mall.money())
        if tid == SOUL:
            struct.pack_into('>Q', wire, 20 + 13 * 8, expected.wallets[currency])
        replies = session.handle_request(0x3E80, raw)
        self.assertEqual(result(replies), 0, fixture.case.events[-2:])
        self.assertEqual(mall.store.state, expected)
        self.assertIn(build_used(tid, amount, item.flags), replies)
        self.assertIn(build_result(3, 0, tid, 99), replies)
        if tid == SOUL:
            self.assertEqual([p for p in replies if int.from_bytes(p[4:8], 'big') == 0x6CD], [bytes(wire)])
        saved = mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, expected, saved)
        return raw

    def activate(self, fixture, session, mall, *, raw=None):
        from static.test_native_shenbing import req
        if raw is None:
            fixture.tick += 1
            raw = req(0x76C1, 1, tick=fixture.tick, actor=fixture.actor)
        expected = deepcopy(mall.store.state)
        self.assertGreaterEqual(expected.wallets['shenbing_soul'], 15)
        self.assertEqual(expected.shenbing['rows'], {})
        expected.wallets['shenbing_soul'] -= 15
        expected.shenbing = decode_progress(self.baseline['original_activation_quote']['target'])
        command = dict(action='activate_shenbing', value=1)
        ack = build_activate_response(1, error=0)
        token = 'shenbing:' + sha256(session.shenbing.nonce.encode() + bytes([0]) + raw).hexdigest()
        expected.shenbing_history[token] = dict(command=command, result=result_from_packet(command, ack))
        replies = session.handle_request(0x76C1, raw)
        self.assertIn(ack, replies, fixture.case.events[-2:])
        self.assertEqual(mall.store.state, expected)
        saved = mall.store.path.read_bytes()
        self.assertIn(ack, session.handle_request(0x76C1, raw))
        self.unchanged(mall, expected, saved)
        return raw

    def use_growth(self, fixture, session, mall):
        import native_equipment_growth as growth
        before = deepcopy(mall.store.state)
        item = next(i for i in before.items if i.template_id == 10701019)
        slot = self.growth_rows['10701019']['nPosArray'][0]
        command = dict(action='jinggong', slot=slot, material_container=2, material_position=item.position, count=1)
        plan = growth.quote(dict(fixture.role, inventory=[asdict(i) for i in before.items]), before.cultivation['longzhu'], command, fixture.wall[0])
        raw = self.packet(fixture, 0x4330, struct.pack('>HBHH', slot, 2, item.position, 1))
        replies = session.handle_request(0x4330, raw)
        ack = next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x4331)
        self.assertEqual(struct.unpack_from('>i', ack, 12)[0], 0)
        self.assertEqual(mall.store.state.cultivation, before.cultivation | {'longzhu': plan['progress']})
        items = [i for i in before.items if i.guid != item.guid] + [replace(item, count=item.count - 1)]
        self.assertEqual(mall.store.state.items, items)
        cost = plan['costs']['silver_total']
        bound = min(before.wallets['bound_silver'], cost)
        self.assertEqual(mall.store.state.wallets, before.wallets | {
            'bound_silver': before.wallets['bound_silver'] - bound, 'silver': before.wallets['silver'] - (cost - bound)})
        for field, value in vars(before).items():
            if field not in {'cultivation', 'cultivation_history', 'items', 'wallets', 'powers', 'achievements'}:
                self.assertEqual(getattr(mall.store.state, field), value, field)
        self.assertEqual(len(mall.store.state.cultivation_history), len(before.cultivation_history) + 1)
        saved, state = mall.store.path.read_bytes(), deepcopy(mall.store.state)
        session.handle_request(0x4330, raw)
        self.unchanged(mall, state, saved)

    def test_sixteen_source_binding_default_single_flows_all_three_rewards_soul_spending_and_cold(self):
        from static.test_native_shenbing import req
        fixture, session, mall, base = self.make_fixture()
        cases = 0
        for box in self.baseline['candidate_ids']:
            for flags in (0, 1):
                for batch in (0, 1):
                    with self.subTest(box=box, flags=flags, batch=batch):
                        self.open_source(fixture, session, mall, base, box, flags, batch)
                        session, mall = self.cold(fixture, session, mall)
                        self.use_currency(fixture, session, mall, SOUL, batch=0)
                        self.assertEqual(mall.store.state.wallets['shenbing_soul'], 10)
                        fixture.tick += 1
                        rejected = req(0x76C1, 1, tick=fixture.tick, actor=fixture.actor)
                        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                        replies = session.handle_request(0x76C1, rejected)
                        self.assertTrue(any(struct.unpack_from('>i', p, 12)[0] < 0 for p in replies if int.from_bytes(p[4:8], 'big') == 0x76C2))
                        self.unchanged(mall, before, saved)
                        self.use_currency(fixture, session, mall, SOUL)
                        self.activate(fixture, session, mall, raw=rejected)
                        self.assertEqual(mall.store.state.wallets['shenbing_soul'], 5)
                        session, mall = self.cold(fixture, session, mall)
                        self.use_currency(fixture, session, mall, SOUL, batch=8)
                        self.assertEqual(mall.store.state.wallets['shenbing_soul'], 85)
                        self.assertFalse(any(i.template_id == SOUL for i in mall.store.state.items))
                        self.use_currency(fixture, session, mall, 150020, batch=5)
                        self.assertEqual(mall.store.state.wallets['xiuwei'], 500000)
                        self.use_growth(fixture, session, mall)
                        session, mall = self.cold(fixture, session, mall)
                        cases += 1
        self.assertEqual(cases, 16)
        session.close()

    def test_each_source_real_tokens_exact_soul_cap_overflow_and_save_failure_retry(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            for extra in (0, 1):
                with self.subTest(box=box, extra=extra):
                    self.open_source(fixture, session, mall, base, box)
                    draft = deepcopy(mall.store.state)
                    draft.wallets['shenbing_soul'] = self.baseline['soul_capacity'] - 100 + extra
                    mall.store._commit(draft)
                    mall._restore()
                    session, mall = self.cold(fixture, session, mall)
                    item = next(i for i in mall.store.state.items if i.template_id == SOUL)
                    raw = self.use_request(fixture, item, 10)
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    if extra:
                        self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
                        self.unchanged(mall, before, saved)
                    else:
                        self.use_currency(fixture, session, mall, SOUL, batch=10, raw=raw)
                        self.assertEqual(mall.store.state.wallets['shenbing_soul'], 10000000)
                    session, mall = self.cold(fixture, session, mall)
            self.open_source(fixture, session, mall, base, box)
            item = next(i for i in mall.store.state.items if i.template_id == SOUL)
            raw = self.use_request(fixture, item, 2)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase69 isolated soul save failure')):
                self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
            self.unchanged(mall, before, saved)
            self.use_currency(fixture, session, mall, SOUL, batch=2, raw=raw)
            self.activate(fixture, session, mall)
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_actual_split_tokens_use_clicked_stack_only_and_invalid_requests_preserve_state(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, self.baseline['candidate_ids'][0])
        original = next(i for i in mall.store.state.items if i.template_id == SOUL)
        draft = deepcopy(mall.store.state)
        draft.items.remove(original)
        other = replace(original, count=4)
        clicked = replace(original, guid=draft.next_guid, position=original.position + 4, count=6, flags=0)
        draft.next_guid += 1
        draft.items.extend([other, clicked])
        mall.store._commit(draft)
        mall._restore()
        session, mall = self.cold(fixture, session, mall)
        self.assertNotIn(SOUL, mall.store.state.gift_ready_at)
        for changes in (dict(batch=7), dict(batch=10000), dict(container=1), dict(actor=fixture.actor + 1),
                        dict(slot=31), dict(indices=(0,), amounts=(1,))):
            fixture.tick += 1
            raw = request(**(dict(tick=fixture.tick, slot=clicked.position, actor=fixture.actor, indices=(), amounts=()) | changes))
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            replies = session.handle_request(0x3E80, raw)
            self.assertTrue(not replies or result(replies) < 0)
            self.unchanged(mall, before, saved)
        self.use_currency(fixture, session, mall, SOUL, batch=3, item=clicked)
        self.assertIn(other, mall.store.state.items)
        self.assertIn(replace(clicked, count=3), mall.store.state.items)
        session, mall = self.cold(fixture, session, mall)
        session.close()


if __name__ == '__main__':
    unittest.main()
