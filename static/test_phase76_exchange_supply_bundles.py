"""实际补给来源到琅纹/词缀原兑换、装配、属性和完整冷状态。"""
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
from gift_simple_rules import apply_simple_rules, compile_simple
from money_protocol import build_money_sync
from native_items import NormalItem, build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
import native_affix as affix
import native_langwen as langwen
import native_longzhu as longzhu
from static import test_campaign_coin_exchange as exchange
from static import test_native_market as market
from static import test_phase58_growth_bundles as growth
from static import test_phase63_affix_bundles as cold_fixture
from static import test_phase75_partner_supply_bundles as shared
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_phase57_craft_bundles import totals

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase76_exchange_supply_bundles_baseline_20261201.json'
RUNE_BOX, AFFIX_BOX, FRAGMENT, VOUCHER = 1002146, 1002179, 432340002, 2490335


class ExchangeSupplyRules(unittest.TestCase):
    setUp = growth.GrowthBundleTests.setUp
    connect = growth.GrowthBundleTests.connect
    test_two_source_write_failures_and_same_request_retry = growth.GrowthBundleTests.test_all_92_failed_saves_roll_back_then_same_request_retries
    test_original_source_level_batch_slots_and_cooldowns = growth.GrowthBundleTests.test_all_original_level_batch_bag_slot_and_cooldown_boundaries
    test_four_wallet_exact_capacity_and_one_over_cases = growth.GrowthBundleTests.test_aggregate_duplicate_currency_exact_capacity_and_one_over_are_atomic

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_two_exact_rules_38_original_records_and_all_3644_prior_hashes(self):
        self.assertEqual(len(self.baseline['original_rows']), 38)
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (3646, 2766))
        additions = set(map(str, self.baseline['candidate_ids']))
        self.assertEqual(set(self.rules['items']) - set(self.baseline['existing_rule_sha256']), additions)
        self.assertEqual(set(self.rules['unsupported']), set(self.baseline['prior_unsupported_ids']) - additions)
        for key, expected in self.baseline['expected_rules'].items():
            self.assertEqual(self.rules['items'][key], {k: v for k, v in expected.items() if k != 'wallets'})
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)
        self.assertEqual(len(self.baseline['original_langwen']), 4)
        self.assertEqual(len(self.baseline['original_affix']), 30)
        for key, row in self.baseline['original_affix'].items():
            self.assertEqual(affix.attribute_sources(dict(slots={f'{row["equip"]}:{row["slot"]}': int(key)})), row['attribute_sources'])

    def test_eight_bindings_default_single_exact_rewards_wallet_metadata_achievement_and_cold_replay(self):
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
                        self.assertEqual(totals(mall.store.state), Counter({g['template_id']: g['count'] for g in rule['grants']}))
                        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items))
                        expected = deepcopy(before)
                        grant, = rule['wallet_grants']
                        currency, credit = grant['currency'], grant['count']
                        expected.wallets[currency] = expected.wallets.get(currency, 0) + credit
                        if currency == 'silver':
                            ensure(expected)['counters']['3'] = before.achievements.get('counters', {}).get('3', 0) + credit
                        self.assertEqual(mall.store.state.wallets, expected.wallets)
                        self.assertEqual(mall.store.state.achievements, expected.achievements)
                        struct.pack_into('>Q', money, 20 + 8 * {'silver': 0, 'bound_silver': 1}[currency], expected.wallets[currency])
                        self.assertEqual([p for p in replies if int.from_bytes(p[4:8], 'big') == 0x6CD], [bytes(money)])
                        self.assertIn(build_used(box, 1, 1), replies)
                        for field, value in vars(before).items():
                            if field not in {'items', 'wallets', 'achievements', 'receipts', 'gift_ready_at', 'next_guid'}:
                                self.assertEqual(getattr(mall.store.state, field), value, field)
                        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                        self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                        self.assertEqual((mall.store.state, mall.store.path.read_bytes()), (after, saved))
                        cold, handler, _ = self.connect(box, flags=flags, label=label)
                        self.assertEqual(cold.store.state, after)
                        self.assertEqual(result(handler.handle_request(0x3E80, raw)), 0)
                        self.assertEqual((cold.store.state, cold.store.path.read_bytes()), (after, saved))
                        cases += 1
        self.assertEqual(cases, 8)

    def test_strict_scripts_four_source_reward_lifetime_guards_and_unrelated_pending(self):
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
            affected = [k for k, rule in self.baseline['expected_rules'].items() if int(k) == tid or any(g['template_id'] == tid for g in rule['grants'])]
            for source in affected:
                changed, document = deepcopy(self.policies), deepcopy(self.rules)
                changed[str(tid)]['expire_type'] = 1
                raw = json.dumps(changed).encode()
                del document['items'][source]
                with patch.object(Path, 'read_bytes', lambda p: raw if p == path else read(p)):
                    apply_simple_rules(document)
                self.assertNotIn(source, document['items'], (tid, source))
                checks += 1
        self.assertEqual(checks, 4)
        for key in ('182447', '2100208', '2400150', '2490114', '2490548'):
            self.assertIn(key, self.rules['unsupported'])


class ExchangeSupplySessions(unittest.TestCase):
    packet = shared.PartnerSupplySessions.packet
    enter = shared.PartnerSupplySessions.enter
    cold = cold_fixture.AffixBundleSessions.cold
    unchanged = shared.PartnerSupplySessions.unchanged
    gift_raw = shared.PartnerSupplySessions.gift_raw
    use_gift = shared.PartnerSupplySessions.use_gift
    open_source = shared.PartnerSupplySessions.open_source

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def make_fixture(self, *, level=160):
        from static.test_phase54_mixed_gender_gift import MixedGenderConsumers
        fixture = MixedGenderConsumers()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.role['level'] = level
        session, mall = self.enter(fixture)
        draft = deepcopy(mall.store.state)
        draft.wallets.update(silver=0, bound_silver=0)
        draft.cultivation['longzhu'] = longzhu.normalize(draft.cultivation['longzhu'], fixture.role['career'])
        _, draft.powers = session.prepare_identity_profile(draft)
        mall.store._commit(draft)
        mall._restore()
        session.close()
        session, mall = self.enter(fixture)
        return fixture, session, mall, deepcopy(mall.store.state)

    def open_shop(self, fixture, session, shop):
        fixture.tick += 1
        replies = session.handle_request(0x37DE, exchange.request(fixture.actor, 1, shop, sequence=fixture.tick))
        self.assertEqual(struct.unpack_from('>BQIi', replies[0], 12), (1, 0, shop, 0))

    def buy(self, fixture, session, mall, shelf, *, count=1, raw=None, failure=False):
        from weekly_calendar_events import record
        row = self.baseline['original_shelves'][str(shelf)]
        shop, = row['source']['shop_ids']
        self.open_shop(fixture, session, shop)
        fixture.tick += 1
        raw = raw or exchange.request(fixture.actor, 2, shop, shelf=shelf, count=count, sequence=fixture.tick)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        if failure:
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase76 isolated exchange save failure')):
                with self.assertRaisesRegex(OSError, 'phase76 isolated exchange save failure'):
                    session.handle_request(0x37DE, raw)
            self.unchanged(mall, before, saved)
        self.assertEqual(market.error(replies := session.handle_request(0x37DE, raw)), 0, fixture.case.events[-2:])
        expected = deepcopy(before)
        cost = row['costs'][0]
        material, = cost['cost_param2']
        remaining = cost['cost_param1'] * count
        for item in sorted((i for i in before.items if i.template_id == material), key=lambda i: (not bool(i.flags & 1), i.position)):
            take = min(remaining, item.count)
            expected.items.remove(item)
            if take < item.count:
                expected.items.append(replace(item, count=item.count - take))
            remaining -= take
            if not remaining:
                break
        self.assertEqual(remaining, 0)
        offer = Offer('market.shelf.' + str(shelf), row['item_id'], 1, 'item.' + str(material), cost['cost_param1'], 1)
        mall.store._deliver(expected, offer, count)
        expected.receipts['market:' + session.market.nonce + ':' + sha256(raw).hexdigest()] = dict(lines=[dict(asdict(offer), quantity=count)])
        record(expected, 7094, 1, fixture.role['level'], fixture.wall[0])
        self.assertEqual(mall.store.state, expected)
        self.assertEqual(totals(expected), totals(before) - Counter({material: cost['cost_param1'] * count}) + Counter({row['item_id']: count}))
        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in expected.items if i.template_id == row['item_id']))
        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertEqual(market.error(session.handle_request(0x37DE, raw)), 0)
        self.unchanged(mall, after, saved)
        return next(i for i in after.items if i.template_id == row['item_id']), raw

    def transact(self, fixture, session, mall, system, command, mid, body, *, failure=False):
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        role = dict(fixture.role, inventory=[asdict(i) for i in before.items], next_guid=before.next_guid, bag_slots=before.bag_slots)
        plan = (affix if system == 'affix' else longzhu).quote(role, before.cultivation[system], command, fixture.wall[0])
        raw = self.packet(fixture, mid, body)
        if failure:
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase76 isolated mount save failure')) as failed_write:
                rejected = session.handle_request(mid, raw)
            failed_write.assert_called_once()
            ack, = [p for p in rejected if int.from_bytes(p[4:8], 'big') == mid + 1]
            self.assertLess(struct.unpack_from('>i', ack, 12)[0], 0)
            self.assertNotIn(plan['response'], rejected)
            self.unchanged(mall, before, saved)
        expected = deepcopy(before)
        expected.cultivation[system] = deepcopy(plan['progress'])
        for consume in plan.get('consumes', []):
            item, = [i for i in expected.items if i.guid == consume['guid']]
            expected.items.remove(item)
            if item.count > consume['count']:
                expected.items.append(replace(item, count=item.count - consume['count']))
        for g in plan.get('grants', []):
            mall.store._deliver(expected, Offer('cultivation.' + str(g['template_id']), g['template_id'], 1, 'points', 0, g['flags']), g['count'])
        profile, expected.powers = session.prepare_identity_profile(expected)
        token = 'cv_' + sha256(session.cultivation.nonce.encode() + bytes([0]) + system.encode() + bytes([0]) + raw).hexdigest()
        expected.cultivation_history[token] = dict(system=system, command=command, response=[plan['response'].hex()])
        replies = session.handle_request(mid, raw)
        self.assertIn(plan['response'], replies)
        self.assertEqual(mall.store.state, expected)
        self.assertEqual(session.profile, profile)
        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertIn(plan['response'], session.handle_request(mid, raw))
        self.unchanged(mall, after, saved)
        return raw

    def rune(self, fixture, session, mall, item, *, kind=0, managed=False, failure=False):
        row = self.baseline['original_langwen'][str(item.template_id)]
        slot, position = row['target']
        if position not in dict(mall.store.state.cultivation['longzhu']['slots'][slot].get('langwen', [])):
            self.transact(fixture, session, mall, 'longzhu', dict(action='langwen_unlock', slot=slot, position=position), 0x4356, struct.pack('>ii', slot, position))
        operations = [dict(type=kind, slot=slot, position=position, id=item.template_id, source_id=0)]
        costs = [] if kind == 1 else [dict(position=item.template_id if managed else item.position, count=1, in_bag=int(not managed))]
        body = struct.pack('>i5ii', 1, kind, slot, position, item.template_id, 0, len(costs))
        if costs:
            body += struct.pack('>iiB', costs[0]['position'], 1, costs[0]['in_bag'])
        raw = self.transact(fixture, session, mall, 'longzhu', dict(action='langwen_operation', operations=operations, costs=costs), 0x4358, body, failure=failure)
        if kind != 1:
            self.assertEqual(langwen.base_attribute_ids(mall.store.state.cultivation['longzhu']), [int(row['item']['nAttribId'])])
        return raw

    def card(self, fixture, session, mall, item, *, unload=False, failure=False):
        row = self.baseline['original_affix'][str(item.template_id)]
        equip, slot = row['equip'], row['slot']
        command = dict(action='unload' if unload else 'load', equip=equip, slot=slot)
        if not unload:
            command.update(bag=2, position=item.position)
        mid = 0x45E3 if unload else 0x45DD
        body = struct.pack('>ii', equip, slot) if unload else struct.pack('>4i', 2, item.position, equip, slot)
        raw = self.transact(fixture, session, mall, 'affix', command, mid, body, failure=failure)
        if not unload:
            self.assertEqual(affix.attribute_sources(mall.store.state.cultivation['affix']), row['attribute_sources'])
        return raw

    def test_both_bindings_four_original_rune_exchanges_mount_unmount_managed_remount_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        for flags in (0, 1):
            self.open_source(fixture, session, mall, base, RUNE_BOX, flags)
            profile = deepcopy(session.profile)
            for shelf in range(14168, 14172):
                item, _ = self.buy(fixture, session, mall, shelf)
                self.rune(fixture, session, mall, item)
                self.rune(fixture, session, mall, item, kind=1)
                self.rune(fixture, session, mall, item, managed=True)
                self.rune(fixture, session, mall, item, kind=1)
                for field in ('primary_cache', 'primary', 'fight'):
                    self.assertEqual(session.profile[field], profile[field])
            self.assertEqual(totals(mall.store.state)[FRAGMENT], 21)
            self.assertEqual(mall.store.state.wallets['bound_silver'], 8600000)
            self.assertEqual(dict(langwen.state(mall.store.state.cultivation['longzhu'])['bag']), {int(k): 1 for k in self.baseline['original_langwen']})
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_all_thirty_affix_shelves_actual_source_exchange_mount_unmount_profile_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        cases = 0
        for shelf in range(16403, 16433):
            with self.subTest(shelf=shelf):
                self.open_source(fixture, session, mall, base, AFFIX_BOX, shelf % 2)
                item, _ = self.buy(fixture, session, mall, shelf)
                self.assertEqual(totals(mall.store.state)[VOUCHER], 0)
                session, mall = self.cold(fixture, session, mall)
                profile = deepcopy(session.profile)
                self.card(fixture, session, mall, item)
                self.assertFalse(any(i.guid == item.guid for i in mall.store.state.items))
                self.card(fixture, session, mall, item, unload=True)
                self.assertEqual(totals(mall.store.state)[item.template_id], 1)
                self.assertEqual(mall.store.state.wallets['silver'], 1000000)
                for field in ('primary_cache', 'primary', 'fight'):
                    self.assertEqual(session.profile[field], profile[field])
                session, mall = self.cold(fixture, session, mall)
                cases += 1
        self.assertEqual(cases, 30)
        session.close()

    def test_both_sources_exchange_and_mount_save_failures_same_request_retry_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        for box, shelf in ((RUNE_BOX, 14168), (AFFIX_BOX, 16403)):
            self.open_source(fixture, session, mall, base, box)
            item, _ = self.buy(fixture, session, mall, shelf, failure=True)
            if box == RUNE_BOX:
                self.rune(fixture, session, mall, item, failure=True)
            else:
                self.card(fixture, session, mall, item, failure=True)
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_actual_source_material_exhaustion_full_bag_and_unopened_shop_reject_atomically(self):
        from gm_core import execute
        fixture, session, mall, base = self.make_fixture()
        for box, shelf, material, count in ((RUNE_BOX, 14168, FRAGMENT, 25), (AFFIX_BOX, 16403, VOUCHER, 1)):
            self.open_source(fixture, session, mall, base, box)
            shop = 4226 if box == RUNE_BOX else 4127
            session, mall = self.cold(fixture, session, mall)
            fixture.tick += 1
            unopened = exchange.request(fixture.actor, 2, shop, shelf=shelf, sequence=fixture.tick)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertLess(market.error(session.handle_request(0x37DE, unopened)), 0)
            self.unchanged(mall, before, saved)
            # 词缀兑换会花完10券并释放槽；以第二个真实来源保留余券来核对满包失败。
            if box == AFFIX_BOX:
                execute(mall, dict(action='grant', template_id=box, count=1, bound=1), '76a' + '0' * 29)
                self.use_gift(fixture, session, mall, box)
            filled = deepcopy(mall.store.state)
            used = {i.position for i in filled.items}
            for position in range(filled.bag_slots):
                if position not in used:
                    filled.items.append(NormalItem(2002018, filled.next_guid, 9999, position, flags=1))
                    filled.next_guid += 1
            mall.store._commit(filled)
            mall._restore()
            self.open_shop(fixture, session, shop)
            fixture.tick += 1
            raw = exchange.request(fixture.actor, 2, shop, shelf=shelf, sequence=fixture.tick)
            before_full, saved_full = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertLess(market.error(session.handle_request(0x37DE, raw)), 0)
            self.unchanged(mall, before_full, saved_full)
            mall.store._commit(before)
            mall._restore()
            self.buy(fixture, session, mall, shelf, count=count)
            self.assertEqual(totals(mall.store.state)[material], 0)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            fixture.tick += 1
            raw = exchange.request(fixture.actor, 2, shop, shelf=shelf, sequence=fixture.tick)
            self.assertLess(market.error(session.handle_request(0x37DE, raw)), 0)
            self.unchanged(mall, before, saved)
        session.close()

    def test_actual_source_material_split_bound_first_and_selected_nonfirst_source_guid(self):
        from gm_core import execute
        fixture, session, mall, base = self.make_fixture()
        for box, shelf, material, amount, buy_count in ((RUNE_BOX, 14168, FRAGMENT, 25, 5), (AFFIX_BOX, 16403, VOUCHER, 10, 1)):
            mall.store._commit(deepcopy(base))
            mall._restore()
            execute(mall, dict(action='grant', template_id=box, count=2, bound=1), f'{box:032x}')
            draft = deepcopy(mall.store.state)
            source, = [i for i in draft.items if i.template_id == box]
            draft.items.remove(source)
            first = replace(source, count=1)
            position = next(p for p in range(draft.bag_slots) if p not in {i.position for i in draft.items} | {first.position})
            second = replace(source, guid=draft.next_guid, position=position, count=1)
            draft.next_guid += 1
            draft.items.extend([first, second])
            mall.store._commit(draft)
            mall._restore()
            self.use_gift(fixture, session, mall, box, item=second, batch=0)
            self.assertIn(first, mall.store.state.items)
            draft = deepcopy(mall.store.state)
            reward, = [i for i in draft.items if i.template_id == material]
            draft.items.remove(reward)
            head = replace(reward, count=3)
            position = next(p for p in range(draft.bag_slots) if p not in {i.position for i in draft.items} | {head.position})
            tail = replace(reward, guid=draft.next_guid, position=position, count=amount - 3)
            draft.next_guid += 1
            draft.items.extend([head, tail])
            mall.store._commit(draft)
            mall._restore()
            # 额外两个不绑定兑换材料为明确已有库存，礼包原绑定数量不变。
            execute(mall, dict(action='grant', template_id=material, count=2, bound=0), f'{material:032x}')
            unbound, = [i for i in mall.store.state.items if i.template_id == material and i.flags == 0]
            self.buy(fixture, session, mall, shelf, count=buy_count)
            self.assertIn(unbound, mall.store.state.items)
            self.assertIn(first, mall.store.state.items)
            self.assertFalse(any(i.guid == head.guid for i in mall.store.state.items))
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_original_81_rune_socket_and_31_affix_level_gates_use_persisted_characters(self):
        for box, shelf, levels in ((RUNE_BOX, 14168, (80, 81)), (AFFIX_BOX, 16403, (30, 31))):
            for level in levels:
                fixture, session, mall, base = self.make_fixture(level=level)
                self.assertEqual(session.role['level'], level)
                self.open_source(fixture, session, mall, base, box)
                item, _ = self.buy(fixture, session, mall, shelf)
                if level == levels[0]:
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    if box == RUNE_BOX:
                        mid, body = 0x4356, struct.pack('>ii', 0, 0)
                    else:
                        mid, body = 0x45DD, struct.pack('>4i', 2, item.position, 0, 1)
                    replies = session.handle_request(mid, self.packet(fixture, mid, body))
                    packet, = [p for p in replies if int.from_bytes(p[4:8], 'big') == mid + 1]
                    self.assertLess(struct.unpack_from('>i', packet, 12)[0], 0)
                    self.unchanged(mall, before, saved)
                elif box == RUNE_BOX:
                    self.rune(fixture, session, mall, item)
                else:
                    self.card(fixture, session, mall, item)
                session, mall = self.cold(fixture, session, mall)
                session.close()


if __name__ == '__main__':
    unittest.main()
