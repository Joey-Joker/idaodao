"""伙伴补给原奖励、真实通用碎片突破、专属碎片获取和冷重登。"""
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
import native_partner_catalog as partners
import native_partner_growth as projection
import partner_protocol as wire
from static import test_phase58_growth_bundles as growth
from static import test_phase63_affix_bundles as sessions
from static.test_native_mall import request as buy_request
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_phase57_craft_bundles import totals
from static.companions.test_partner_protocol import decode

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase75_partner_supply_bundles_baseline_20261201.json'
COMMON = 3330211


class PartnerSupplyRules(unittest.TestCase):
    setUp = growth.GrowthBundleTests.setUp
    connect = growth.GrowthBundleTests.connect
    test_six_source_write_failures_and_same_request_retry = growth.GrowthBundleTests.test_all_92_failed_saves_roll_back_then_same_request_retries
    test_original_source_level_batch_slots_and_cooldowns = growth.GrowthBundleTests.test_all_original_level_batch_bag_slot_and_cooldown_boundaries
    test_twelve_wallet_exact_capacity_and_one_over_cases = growth.GrowthBundleTests.test_aggregate_duplicate_currency_exact_capacity_and_one_over_are_atomic

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_six_exact_rules_twelve_original_records_and_all_3638_prior_hashes(self):
        self.assertEqual(len(self.baseline['original_rows']), 12)
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (3644, 2768))
        additions = set(map(str, self.baseline['candidate_ids']))
        self.assertEqual(set(self.rules['items']) - set(self.baseline['existing_rule_sha256']), additions)
        self.assertEqual(set(self.rules['unsupported']), set(self.baseline['prior_unsupported_ids']) - additions)
        for key, expected in self.baseline['expected_rules'].items():
            self.assertEqual(self.rules['items'][key], {k: v for k, v in expected.items() if k != 'wallets'})
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)
        for key, base in self.baseline['original_partners'].items():
            self.assertEqual(partners.partners()[int(key)], base)
            actual = [[list(k), r] for k, r in sorted(partners.advancement_rows().items()) if k[0] == int(base['levelupcfg'])]
            self.assertEqual(actual, self.baseline['original_advancement'][key])
        self.assertEqual(self.rules['items']['1001994'], self.baseline['original_acquisition_selection'])
        self.assertEqual(self.rules['items']['2491279'], self.baseline['original_acquisition_box'])

    def test_strict_scripts_twelve_source_reward_lifetime_guards_and_unrelated_pending(self):
        bindings = {int(k): v['binding'] for k, v in self.policies.items()}
        for box in self.baseline['candidate_ids']:
            row = self.rows[str(box)]
            for change in (dict(other_effect=row['other_effect'] + 'UnknownCall()'), dict(condition='return IsVIP()'),
                           dict(cost_item=1), dict(other_batch_effect='UnknownCall()')):
                with self.subTest(box=box, change=change), self.assertRaises(ValueError):
                    compile_simple(dict(row, **change), self.mall_catalog.items, bindings, money_limits=self.limits)
        path = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        read, checks = Path.read_bytes, 0
        for tid in self.baseline['source_reward_lifetime_ids']:
            affected = self.baseline['candidate_ids'] if tid == COMMON else [tid]
            for source in affected:
                changed, document = deepcopy(self.policies), deepcopy(self.rules)
                changed[str(tid)]['expire_type'] = 1
                raw = json.dumps(changed).encode()
                del document['items'][str(source)]
                with patch.object(Path, 'read_bytes', lambda p: raw if p == path else read(p)):
                    apply_simple_rules(document)
                self.assertNotIn(str(source), document['items'], (tid, source))
                checks += 1
        self.assertEqual(checks, 12)
        for key in ('182447', '2100208', '2400150', '2490114', '2490548'):
            self.assertIn(key, self.rules['unsupported'])

    def test_twentyfour_bindings_default_single_exact_rewards_wallet_wire_and_cold_replay(self):
        from achievement_state import ensure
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
                        before, money = deepcopy(mall.store.state), bytearray(mall.money())
                        raw = request(slot=7, actor=mall.actor, batch=batch, indices=(), amounts=())
                        self.assertEqual(result(replies := gifts.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(totals(mall.store.state), Counter({COMMON: rule['grants'][0]['count']}))
                        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items))
                        expected = deepcopy(before)
                        credit = rule['wallet_grants'][0]['count']
                        expected.wallets['silver'] = expected.wallets.get('silver', 0) + credit
                        ensure(expected)['counters']['3'] = before.achievements.get('counters', {}).get('3', 0) + credit
                        self.assertEqual(mall.store.state.wallets, expected.wallets)
                        self.assertEqual(mall.store.state.achievements, expected.achievements)
                        struct.pack_into('>Q', money, 20, expected.wallets['silver'])
                        self.assertEqual([p for p in replies if int.from_bytes(p[4:8], 'big') == 0x6CD], [bytes(money)])
                        self.assertIn(build_used(box, 1, 1), replies)
                        for field, value in vars(before).items():
                            if field not in {'items', 'wallets', 'achievements', 'receipts', 'gift_ready_at', 'next_guid'}:
                                self.assertEqual(getattr(mall.store.state, field), value, field)
                        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                        self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                        self.unchanged_state(mall, after, saved)
                        cold, handler, _ = self.connect(box, flags=flags, label=label)
                        self.assertEqual(cold.store.state, after)
                        self.assertEqual(result(handler.handle_request(0x3E80, raw)), 0)
                        self.unchanged_state(cold, after, saved)
                        cases += 1
        self.assertEqual(cases, 24)

    def unchanged_state(self, mall, after, saved):
        self.assertEqual(mall.store.state, after)
        self.assertEqual(mall.store.path.read_bytes(), saved)


class PartnerSupplySessions(unittest.TestCase):
    packet = growth.GrowthBundleSessionTests.packet
    cold = sessions.AffixBundleSessions.cold

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def unchanged(self, mall, before, saved):
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def enter(self, fixture):
        # 通用会话夹具默认注入固定伙伴属性；本专项使用真正的原表投影。
        with patch('static.test_career_session_integration.partner_record_projection', None):
            return growth.GrowthBundleSessionTests.enter(self, fixture)

    def code(self, replies, mid):
        packet, = [p for p in replies if int.from_bytes(p[4:8], 'big') == mid + 1]
        self.assertTrue(all(int.from_bytes(p[:4], 'big') == len(p) for p in replies))
        return struct.unpack_from('>i', packet, 12)[0]

    def original_decode(self, replies):
        for packet in replies:
            if int.from_bytes(packet[4:8], 'big') in (wire.LIST_RSP, wire.BREAK_RSP, wire.UNLOCK_RSP):
                _, status, consumed = decode(0x3B9D970, packet[8:])
                self.assertEqual((status, consumed), (0, len(packet) - 8))

    def make_fixture(self, *, owned=(6, 9, 10), formation=True):
        from gm_core import execute
        from static.test_phase54_mixed_gender_gift import MixedGenderConsumers
        fixture = MixedGenderConsumers()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        session, mall = self.enter(fixture)
        draft = deepcopy(mall.store.state)
        draft.wallets.update(silver=0, points=1000000)
        mall.store._commit(draft)
        mall._restore()
        # 专属碎片及已解锁伙伴是明确前置，不冒称本批通用碎片礼包授予。
        for partner in owned:
            base = partners.partners()[partner]
            execute(mall, dict(action='grant', template_id=int(base['frag_id']), count=int(base['frag_count']), bound=1), f'{750000 + partner:032x}')
            raw = self.packet(fixture, wire.UNLOCK_REQ, struct.pack('>i', partner))
            self.assertEqual(self.code(session.handle_request(wire.UNLOCK_REQ, raw), wire.UNLOCK_REQ), 0)
        if formation and owned:
            body = struct.pack('>7i', *(list(owned) + [0] * (7 - len(owned))))
            self.assertEqual(self.code(session.handle_request(wire.FORMATION_REQ, self.packet(fixture, wire.FORMATION_REQ, body)), wire.FORMATION_REQ), 0)
        session, mall = self.cold(fixture, session, mall)
        return fixture, session, mall, deepcopy(mall.store.state)

    def gift_raw(self, fixture, item, batch=1, *, choice=None):
        fixture.tick += 1
        return request(tick=fixture.tick, slot=item.position, actor=fixture.actor, batch=batch,
            indices=() if choice is None else (choice,), amounts=() if choice is None else (batch or 1,))

    def use_gift(self, fixture, session, mall, tid, *, item=None, batch=1, choice=None, raw=None):
        fixture.mono[0] += 1
        before = deepcopy(mall.store.state)
        item = item or next(i for i in before.items if i.template_id == tid)
        raw = raw or self.gift_raw(fixture, item, batch, choice=choice)
        rule = session.gifts.catalog['items'][str(tid)]
        grants = rule['grants'] if choice is None else rule['choices'][choice]['grants']
        count = batch or 1
        expected = totals(before) - Counter({tid: count}) + Counter({g['template_id']: g['count'] * count for g in grants})
        self.assertEqual(result(replies := session.handle_request(0x3E80, raw)), 0, fixture.case.events[-2:])
        self.assertEqual(totals(mall.store.state), expected)
        wallets = dict(before.wallets)
        for g in rule.get('wallet_grants', []):
            wallets[g['currency']] = wallets.get(g['currency'], 0) + g['count'] * count
        self.assertEqual(mall.store.state.wallets, wallets)
        self.assertIn(build_used(tid, count, int(bool(item.flags & 1) or rule['binding'] in (1, 2))), replies)
        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items if i.template_id in {g['template_id'] for g in grants}))
        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, after, saved)
        return raw

    def open_source(self, fixture, session, mall, base, box, flags=1):
        from gm_core import execute
        mall.store._commit(deepcopy(base))
        mall._restore()
        execute(mall, dict(action='grant', template_id=box, count=1, bound=flags), f'{box * 10 + flags:032x}')
        return self.use_gift(fixture, session, mall, box)

    def breakthrough(self, fixture, session, mall, partner=6, *, raw=None, decode_reply=False):
        raw = raw or self.packet(fixture, wire.BREAK_REQ, struct.pack('>iB', partner, 1))
        before = deepcopy(mall.store.state)
        expected = deepcopy(before)
        progress = expected.partners['owned'][str(partner)]
        stages = self.baseline['original_advancement'][str(partner)]
        index = next(i for i, (key, _) in enumerate(stages) if key[1:] == [progress['adv_level'], progress['adv_progress']])
        cost = int(stages[index][1]['frag_cost'])
        remaining = cost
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
        self.assertEqual(mall.store.state.wallets, before.wallets)
        if decode_reply:
            self.original_decode(replies)
        saved = mall.store.path.read_bytes()
        replay = session.handle_request(wire.BREAK_REQ, raw)
        self.assertIn(wire.build_break(0, [record]), replay)
        self.unchanged(mall, expected, saved)
        return raw

    def test_twelve_binding_flows_three_owned_partners_native_projection_and_cold_replay(self):
        fixture, session, mall, base = self.make_fixture()
        cases = 0
        for box in self.baseline['candidate_ids']:
            for flags in (0, 1):
                with self.subTest(box=box, flags=flags):
                    gift = self.open_source(fixture, session, mall, base, box, flags)
                    gift_token = session.gifts._request_token(gift)
                    session, mall = self.cold(fixture, session, mall)
                    raws = [self.breakthrough(fixture, session, mall, partner, decode_reply=True) for partner in (6, 9, 10)]
                    reward = self.baseline['expected_rules'][str(box)]
                    self.assertEqual(totals(mall.store.state)[COMMON], reward['grants'][0]['count'] - 18)
                    self.assertEqual(mall.store.state.wallets['silver'], reward['wallet_grants'][0]['count'])
                    session, mall = self.cold(fixture, session, mall)
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    # 开包回执按连接nonce区分；旧位置已是通用碎片，不产生第二次发奖。
                    self.assertIn(gift_token, before.receipts)
                    self.assertNotEqual(session.gifts._request_token(gift), gift_token)
                    self.assertNotIn(session.gifts._request_token(gift), before.receipts)
                    self.assertIsNone(session.handle_request(0x3E80, gift))
                    self.unchanged(mall, before, saved)
                    for raw in raws:
                        self.assertEqual(self.code(session.handle_request(wire.BREAK_REQ, raw), wire.BREAK_REQ), 0)
                        self.unchanged(mall, before, saved)
                    cases += 1
        self.assertEqual(cases, 12)
        session.close()

    def test_six_source_breakthrough_save_failures_same_byte_retry_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            with self.subTest(box=box):
                self.open_source(fixture, session, mall, base, box)
                raw = self.packet(fixture, wire.BREAK_REQ, struct.pack('>iB', 6, 1))
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                with patch('native_purchase_store.os.replace', side_effect=OSError('phase75 isolated breakthrough save failure')):
                    self.assertEqual(self.code(session.handle_request(wire.BREAK_REQ, raw), wire.BREAK_REQ), -120008)
                self.unchanged(mall, before, saved)
                self.breakthrough(fixture, session, mall, raw=raw)
                session, mall = self.cold(fixture, session, mall)
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                self.assertEqual(self.code(session.handle_request(wire.BREAK_REQ, raw), wire.BREAK_REQ), 0)
                self.unchanged(mall, before, saved)
        session.close()

    def test_six_source_common_fragments_do_not_unlock_locked_partners(self):
        fixture, session, mall, base = self.make_fixture(owned=())
        for box in self.baseline['candidate_ids']:
            self.open_source(fixture, session, mall, base, box)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            for partner in (6, 9, 10):
                for mid, body in ((wire.UNLOCK_REQ, struct.pack('>i', partner)), (wire.BREAK_REQ, struct.pack('>iB', partner, 1))):
                    self.assertEqual(self.code(session.handle_request(mid, self.packet(fixture, mid, body)), mid), -120008)
                    self.unchanged(mall, before, saved)
            self.assertEqual(mall.store.state.partners['owned'], {})
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_six_sources_keep_specific_mode_blue_family_and_invalid_requests_rejected(self):
        fixture, session, mall, base = self.make_fixture(owned=(1, 6, 9, 10))
        for box in self.baseline['candidate_ids']:
            self.open_source(fixture, session, mall, base, box)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            for partner, common in ((6, 0), (9, 0), (10, 0), (1, 1), (6, 2)):
                raw = self.packet(fixture, wire.BREAK_REQ, struct.pack('>iB', partner, common))
                self.assertEqual(self.code(session.handle_request(wire.BREAK_REQ, raw), wire.BREAK_REQ), -120008)
                self.unchanged(mall, before, saved)
            good = self.packet(fixture, wire.BREAK_REQ, struct.pack('>iB', 6, 1))
            foreign = bytearray(good)
            struct.pack_into('>Q', foreign, 16, fixture.actor + 1)
            for raw in (bytes(foreign), good[:-1], good + b'\0', self.packet(fixture, wire.BREAK_REQ, struct.pack('>iB', 999, 1))):
                self.assertEqual(session.handle_request(wire.BREAK_REQ, raw), [])
                self.unchanged(mall, before, saved)
            self.breakthrough(fixture, session, mall, raw=good)
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_actual_mall_specific_fragment_acquisition_six_source_unlock_and_breakthrough(self):
        fixture, session, mall, base = self.make_fixture(owned=())
        from gm_core import execute
        for i, box in enumerate(self.baseline['candidate_ids']):
            with self.subTest(box=box):
                mall.store._commit(deepcopy(base))
                mall._restore()
                fixture.tick += 1
                raw = buy_request([(10651, 2, 57600, 0)], tick=fixture.tick, actor=fixture.actor)
                before = deepcopy(mall.store.state)
                self.assertEqual(self.code(session.handle_request(0x3A6B, raw), 0x3A6B), 0, fixture.case.events[-2:])
                self.assertEqual(mall.store.state.wallets['points'], before.wallets['points'] - 57600)
                self.assertEqual(totals(mall.store.state), totals(before) + Counter({2491279: 2, 2491283: 6}))
                self.assertEqual(mall.catalog.promotions[10651], dict(activity=0, bonus_item=2491283, bonus_count=3, first_bonus_item=0, first_bonus_count=0))
                self.use_gift(fixture, session, mall, 2491279)
                self.use_gift(fixture, session, mall, 2491279)
                self.assertEqual(totals(mall.store.state)[1001994], 40)
                self.use_gift(fixture, session, mall, 1001994, batch=30, choice=i % 3)
                partner = (6, 9, 10)[i % 3]
                specific = int(partners.partners()[partner]['frag_id'])
                self.assertEqual(totals(mall.store.state)[specific], 30)
                replies = session.handle_request(wire.UNLOCK_REQ, self.packet(fixture, wire.UNLOCK_REQ, struct.pack('>i', partner)))
                self.assertEqual(self.code(replies, wire.UNLOCK_REQ), 0)
                self.original_decode(replies)
                self.assertEqual((totals(mall.store.state)[specific], totals(mall.store.state)[1001994]), (0, 10))
                self.assertEqual(totals(mall.store.state)[COMMON], 0)
                execute(mall, dict(action='grant', template_id=box, count=1, bound=1), f'{box:032x}')
                self.use_gift(fixture, session, mall, box)
                session, mall = self.cold(fixture, session, mall)
                self.breakthrough(fixture, session, mall, partner, decode_reply=True)
                session, mall = self.cold(fixture, session, mall)
                self.assertEqual(totals(mall.store.state)[1001994], 10)
        session.close()

    def test_six_source_funded_stage_crossings_exhaustion_and_original_terminal_cap(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            self.open_source(fixture, session, mall, base, box)
            steps = self.baseline['original_advancement']['6']
            remaining = totals(mall.store.state)[COMMON]
            index = 0
            while remaining >= int(steps[index][1]['frag_cost']):
                raw = self.breakthrough(fixture, session, mall)
                remaining -= int(steps[index][1]['frag_cost'])
                index += 1
            self.assertEqual(remaining, 0)
            expected_level = 1 if self.baseline['expected_rules'][str(box)]['grants'][0]['count'] == 60 else 2
            progress = mall.store.state.partners['owned']['6']
            self.assertEqual((progress['adv_level'], progress['adv_progress']), (expected_level, 9))
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            new = self.packet(fixture, wire.BREAK_REQ, struct.pack('>iB', 6, 1))
            self.assertEqual(self.code(session.handle_request(wire.BREAK_REQ, new), wire.BREAK_REQ), -120008)
            self.unchanged(mall, before, saved)
            session, mall = self.cold(fixture, session, mall)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertEqual(self.code(session.handle_request(wire.BREAK_REQ, raw), wire.BREAK_REQ), 0)
            self.unchanged(mall, before, saved)
        for box in self.baseline['candidate_ids'][:2]:
            self.open_source(fixture, session, mall, base, box)
            draft = deepcopy(mall.store.state)
            # 原末阶前进度是明确已有前置；本轮只花礼包所得60碎片完成最后一步。
            draft.partners['owned']['6'].update(adv_level=6, adv_progress=8)
            _, draft.powers = session.prepare_identity_profile(draft)
            mall.store._commit(draft)
            mall._restore()
            session, mall = self.cold(fixture, session, mall)
            self.breakthrough(fixture, session, mall, decode_reply=True)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertEqual(self.code(session.handle_request(wire.BREAK_REQ, self.packet(fixture, wire.BREAK_REQ, struct.pack('>iB', 6, 1))), wire.BREAK_REQ), -120008)
            self.unchanged(mall, before, saved)
            self.assertEqual((before.partners['owned']['6']['adv_level'], before.partners['owned']['6']['adv_progress']), (6, 9))
        session.close()

    def test_original_101_operator_level_gate_through_persisted_character_sessions(self):
        for level in (100, 101):
            fixture, session, mall, base = self.make_fixture()
            self.open_source(fixture, session, mall, base, self.baseline['candidate_ids'][0])
            fixture.role['level'] = level
            session.close()
            session, mall = self.enter(fixture)
            self.assertEqual(session.role['level'], level)
            if level == 100:
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                raw = self.packet(fixture, wire.BREAK_REQ, struct.pack('>iB', 6, 1))
                self.assertEqual(self.code(session.handle_request(wire.BREAK_REQ, raw), wire.BREAK_REQ), -120008)
                self.unchanged(mall, before, saved)
            else:
                self.breakthrough(fixture, session, mall)
            session.close()

    def test_nonfirst_source_guid_and_bound_fragment_stack_order(self):
        from gm_core import execute
        fixture, session, mall, base = self.make_fixture()
        box = self.baseline['candidate_ids'][1]
        execute(mall, dict(action='grant', template_id=box, count=2, bound=1), '75' * 16)
        draft = deepcopy(mall.store.state)
        source, = [i for i in draft.items if i.template_id == box]
        draft.items.remove(source)
        first = replace(source, count=1)
        position = next(p for p in range(draft.bag_slots) if p not in {i.position for i in draft.items} | {first.position})
        second = replace(source, guid=draft.next_guid, count=1, position=position)
        draft.next_guid += 1
        draft.items.extend([first, second])
        mall.store._commit(draft)
        mall._restore()
        self.use_gift(fixture, session, mall, box, item=second, batch=0)
        self.assertIn(first, mall.store.state.items)
        self.assertFalse(any(i.guid == second.guid for i in mall.store.state.items))
        draft = deepcopy(mall.store.state)
        granted, = [i for i in draft.items if i.template_id == COMMON]
        draft.items.remove(granted)
        head = replace(granted, count=3)
        free = next(p for p in range(draft.bag_slots) if p not in {i.position for i in draft.items} | {head.position})
        tail = replace(granted, guid=draft.next_guid, count=117, position=free)
        draft.next_guid += 1
        draft.items.extend([head, tail])
        mall.store._commit(draft)
        mall._restore()
        # 另有4个不绑定碎片为明确已有库存，原绑定奖励拆为3+117且总量保持。
        execute(mall, dict(action='grant', template_id=COMMON, count=4, bound=0), '76' * 16)
        unbound, = [i for i in mall.store.state.items if i.template_id == COMMON and i.flags == 0]
        self.breakthrough(fixture, session, mall, decode_reply=True)
        self.assertIn(unbound, mall.store.state.items)
        self.assertFalse(any(i.guid == head.guid for i in mall.store.state.items))
        self.assertIn(replace(tail, count=114), mall.store.state.items)
        self.assertIn(first, mall.store.state.items)
        session, mall = self.cold(fixture, session, mall)
        session.close()


if __name__ == '__main__':
    unittest.main()
