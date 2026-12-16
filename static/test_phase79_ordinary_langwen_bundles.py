"""普通金/紫琅纹补给到实际原兑换、镶嵌、管理库存和完整冷状态。"""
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
from native_items import NormalItem
from native_mall_catalog import MallCatalog
import native_langwen as langwen
from static import test_campaign_coin_exchange as exchange
from static import test_native_market as market
from static import test_phase58_growth_bundles as growth
from static import test_phase75_partner_supply_bundles as shared
from static import test_phase76_exchange_supply_bundles as prior
from static.test_phase57_craft_bundles import totals

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase79_ordinary_langwen_bundles_baseline_20261201.json'
GOLD_BOX, PURPLE_BOX, MATERIAL = 1002168, 20261048, 432340006
GOLD_IDS = (432130101, 432230101)


class OrdinaryLangwenRules(unittest.TestCase):
    setUp = growth.GrowthBundleTests.setUp
    connect = growth.GrowthBundleTests.connect
    test_two_source_write_failures_and_same_byte_retry = growth.GrowthBundleTests.test_all_92_failed_saves_roll_back_then_same_request_retries
    test_original_levels_single_batch_bag_slots_and_200ms_cooldown = growth.GrowthBundleTests.test_all_original_level_batch_bag_slot_and_cooldown_boundaries
    test_four_bound_silver_exact_original_capacity_and_one_over = growth.GrowthBundleTests.test_aggregate_duplicate_currency_exact_capacity_and_one_over_are_atomic
    test_eight_flags_default_single_exact_rewards_wallet_wire_and_cold_replay = prior.ExchangeSupplyRules.test_eight_bindings_default_single_exact_rewards_wallet_metadata_achievement_and_cold_replay

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_two_new_rules_eleven_original_rows_eight_runes_and_all3648_old_hashes(self):
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (3691, 2721))
        self.assertEqual(len(self.baseline['original_rows']), 11)
        self.assertEqual(len(self.baseline['original_langwen']), 8)
        self.assertEqual(len(self.baseline['original_shelves']), 6)
        additions = set(map(str, self.baseline['candidate_ids'])) | {'1001374','1001375','2490705',
            '1001706','40103331','40103332','20261094','1001847','1801034','1801043','2490269','2490658','2490659',
            '2491135','2491181','2491407','2491408','2491409','3000353','20271056','20271057','20271058','20271059',
            '40103322','40103333','40103334','1001118','1001376','1001408','1001409','1001415','1001837','1001838',
            '1001839','1001840','1001848','1801435','2400221','2490982','3000137','3000344'}
        self.assertEqual(set(self.rules['items']) - set(self.baseline['existing_rule_sha256']), additions)
        self.assertEqual(set(self.rules['unsupported']), set(self.baseline['prior_unsupported_ids']) - additions)
        for key, expected in self.baseline['expected_rules'].items():
            self.assertEqual(self.rules['items'][key], {k: v for k, v in expected.items() if k != 'wallets'})
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)
        self.assertEqual(self.baseline['native_operation_limits'], dict(max_operations=8, max_cost_rows=16))

    def test_strict_scripts_five_source_reward_lifetime_guards_and_unrelated_pending(self):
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
            sources = [key for key, row in self.baseline['expected_rules'].items() if int(key) == tid or any(g['template_id'] == tid for g in row['grants'])]
            for source in sources:
                changed, document = deepcopy(self.policies), deepcopy(self.rules)
                changed[str(tid)]['expire_type'] = 1
                raw = json.dumps(changed).encode()
                del document['items'][source]
                with patch.object(Path, 'read_bytes', lambda p: raw if p == path else read(p)):
                    apply_simple_rules(document)
                self.assertNotIn(source, document['items'], (tid, source))
                checks += 1
        self.assertEqual(checks, 5)
        for key in ('182447', '2100208', '2400150', '2490114', '2490548'):
            self.assertIn(key, self.rules['unsupported'])


class OrdinaryLangwenSessions(unittest.TestCase):
    packet = shared.PartnerSupplySessions.packet
    enter = shared.PartnerSupplySessions.enter
    cold = shared.PartnerSupplySessions.cold
    unchanged = shared.PartnerSupplySessions.unchanged
    gift_raw = shared.PartnerSupplySessions.gift_raw
    use_gift = shared.PartnerSupplySessions.use_gift
    open_source = shared.PartnerSupplySessions.open_source
    make_fixture = prior.ExchangeSupplySessions.make_fixture
    open_shop = prior.ExchangeSupplySessions.open_shop
    buy = prior.ExchangeSupplySessions.buy
    transact = prior.ExchangeSupplySessions.transact
    rune = prior.ExchangeSupplySessions.rune

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def body(self, operations, costs=()):
        return (struct.pack('>i', len(operations)) + b''.join(struct.pack('>5i', *[op[k] for k in ('type', 'slot', 'position', 'id', 'source_id')]) for op in operations)
            + struct.pack('>i', len(costs)) + b''.join(struct.pack('>iiB', c['position'], c['count'], c['in_bag']) for c in costs))

    def operate(self, fixture, session, mall, operations, costs=(), *, failure=False):
        command = dict(action='langwen_operation', operations=operations, costs=list(costs))
        return self.transact(fixture, session, mall, 'longzhu', command, 0x4358, self.body(operations, costs), failure=failure)

    def unlock(self, fixture, session, mall, target):
        slot, position = target
        if position not in dict(mall.store.state.cultivation['longzhu']['slots'][slot].get('langwen', [])):
            self.transact(fixture, session, mall, 'longzhu', dict(action='langwen_unlock', slot=slot, position=position),
                0x4356, struct.pack('>ii', slot, position))

    def gold_batch(self, fixture, session, mall, tid, kind=0, *, managed=False, failure=False, targets=None, item=None):
        targets = targets or self.baseline['original_langwen'][str(tid)]['allowed_first_sockets'][:5]
        for target in targets:
            self.unlock(fixture, session, mall, target)
        operations = [dict(type=kind, slot=slot, position=position, id=tid, source_id=0) for slot, position in targets]
        if kind == 1:
            costs = []
        else:
            item = item or (None if managed else next(i for i in mall.store.state.items if i.template_id == tid))
            costs = [dict(position=tid if managed else item.position, count=len(targets), in_bag=int(not managed))]
        return self.operate(fixture, session, mall, operations, costs, failure=failure)

    def assert_attributes(self, mall, counts):
        expected = Counter({int(self.baseline['original_langwen'][str(tid)]['item']['nAttribId']): count for tid, count in counts.items()})
        self.assertEqual(Counter(langwen.base_attribute_ids(mall.store.state.cultivation['longzhu'])), expected)

    def reject(self, fixture, session, mall, mid, body, *, empty=False, foreign=False):
        raw = self.packet(fixture, mid, body)
        if foreign:
            raw = raw[:16] + (fixture.actor + 1).to_bytes(8, 'big') + raw[24:]
        before, saved, profile = deepcopy(mall.store.state), mall.store.path.read_bytes(), deepcopy(session.profile)
        replies = session.handle_request(mid, raw)
        if empty:
            self.assertEqual(replies, [])
        else:
            ack, = [p for p in replies if int.from_bytes(p[4:8], 'big') == mid + 1]
            self.assertLess(struct.unpack_from('>i', ack, 12)[0], 0)
        self.unchanged(mall, before, saved)
        self.assertEqual(session.profile, profile)

    def test_both_gold_source_flags_all_five_plus_five_bag_mount_unmount_managed_remount_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        for flags in (0, 1):
            self.open_source(fixture, session, mall, base, GOLD_BOX, flags)
            profile = deepcopy(session.profile)
            for tid in GOLD_IDS:
                self.gold_batch(fixture, session, mall, tid)
            self.assert_attributes(mall, {tid: 5 for tid in GOLD_IDS})
            self.assertTrue(all(totals(mall.store.state)[tid] == 0 for tid in GOLD_IDS))
            mounted = deepcopy(session.profile)
            session, mall = self.cold(fixture, session, mall)
            for key in ('primary_cache', 'primary', 'fight'):
                self.assertEqual(session.profile[key], mounted[key])
            for tid in GOLD_IDS:
                self.gold_batch(fixture, session, mall, tid, 1)
            self.assert_attributes(mall, {})
            self.assertEqual(dict(langwen.state(mall.store.state.cultivation['longzhu'])['bag']), {tid: 5 for tid in GOLD_IDS})
            for tid in GOLD_IDS:
                self.gold_batch(fixture, session, mall, tid, managed=True)
            self.assert_attributes(mall, {tid: 5 for tid in GOLD_IDS})
            for tid in GOLD_IDS:
                self.gold_batch(fixture, session, mall, tid, 1)
            self.assert_attributes(mall, {})
            self.assertEqual(dict(langwen.state(mall.store.state.cultivation['longzhu'])['bag']), {tid: 5 for tid in GOLD_IDS})
            self.assertEqual(mall.store.state.wallets, dict(base.wallets, bound_silver=10000000))
            for key in ('primary_cache', 'primary', 'fight'):
                self.assertEqual(session.profile[key], profile[key])
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_both_purple_source_flags_all_six_original_shelves_mount_unmount_managed_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        for flags in (0, 1):
            self.open_source(fixture, session, mall, base, PURPLE_BOX, flags)
            profile = deepcopy(session.profile)
            for shelf in self.baseline['original_shelves']:
                item, _ = self.buy(fixture, session, mall, int(shelf))
                self.rune(fixture, session, mall, item)
                self.rune(fixture, session, mall, item, kind=1)
                self.rune(fixture, session, mall, item, managed=True)
                self.rune(fixture, session, mall, item, kind=1)
                for key in ('primary_cache', 'primary', 'fight'):
                    self.assertEqual(session.profile[key], profile[key])
            self.assertEqual(totals(mall.store.state)[MATERIAL], 594)
            self.assertEqual(mall.store.state.wallets, dict(base.wallets, bound_silver=11000000))
            self.assertEqual(dict(langwen.state(mall.store.state.cultivation['longzhu'])['bag']), {row['item_id']: 1 for row in self.baseline['original_shelves'].values()})
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_actual_gold_and_purple_sources_replace_returns_old_inventory_without_extra_award(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, GOLD_BOX)
        self.open_source(fixture, session, mall, deepcopy(mall.store.state), PURPLE_BOX)
        cloud, _ = self.buy(fixture, session, mall, 14948)
        gold = next(i for i in mall.store.state.items if i.template_id == GOLD_IDS[0])
        profile = deepcopy(session.profile)
        self.rune(fixture, session, mall, gold)
        slot, position = self.baseline['original_langwen'][str(gold.template_id)]['target']
        self.operate(fixture, session, mall, [dict(type=2, slot=slot, position=position, id=cloud.template_id, source_id=0)],
            [dict(position=cloud.position, count=1, in_bag=1)])
        self.assert_attributes(mall, {cloud.template_id: 1})
        self.assertEqual(dict(langwen.state(mall.store.state.cultivation['longzhu'])['bag']), {gold.template_id: 1})
        self.assertEqual(totals(mall.store.state)[gold.template_id], 4)
        self.operate(fixture, session, mall, [dict(type=2, slot=slot, position=position, id=gold.template_id, source_id=0)],
            [dict(position=gold.template_id, count=1, in_bag=0)])
        self.assert_attributes(mall, {gold.template_id: 1})
        self.rune(fixture, session, mall, gold, kind=1)
        self.assertEqual(dict(langwen.state(mall.store.state.cultivation['longzhu'])['bag']), {gold.template_id: 1, cloud.template_id: 1})
        self.assertEqual(totals(mall.store.state)[GOLD_IDS[1]], 5)
        self.assertEqual(totals(mall.store.state)[MATERIAL], 599)
        self.assertEqual(mall.store.state.wallets, dict(base.wallets, bound_silver=21000000))
        for key in ('primary_cache', 'primary', 'fight'):
            self.assertEqual(session.profile[key], profile[key])
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_source_funded_bulk_mount_unmount_managed_and_exchange_save_failures_retry(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, GOLD_BOX)
        tid = GOLD_IDS[0]
        self.gold_batch(fixture, session, mall, tid, failure=True)
        self.gold_batch(fixture, session, mall, tid, 1, failure=True)
        self.gold_batch(fixture, session, mall, tid, managed=True, failure=True)
        self.gold_batch(fixture, session, mall, tid, 1)
        session, mall = self.cold(fixture, session, mall)
        self.open_source(fixture, session, mall, base, PURPLE_BOX)
        item, _ = self.buy(fixture, session, mall, 14948, failure=True)
        self.rune(fixture, session, mall, item, failure=True)
        self.rune(fixture, session, mall, item, kind=1, failure=True)
        self.rune(fixture, session, mall, item, managed=True, failure=True)
        self.rune(fixture, session, mall, item, kind=1)
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_actual_gold_wrong_type_locked_costs_source_and_native_operation_limits_reject(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, GOLD_BOX)
        tid, earth = GOLD_IDS
        gold = next(i for i in mall.store.state.items if i.template_id == tid)
        target = self.baseline['original_langwen'][str(tid)]['target']
        earth_target = self.baseline['original_langwen'][str(earth)]['target']
        self.unlock(fixture, session, mall, target)
        self.unlock(fixture, session, mall, earth_target)
        op = dict(type=0, slot=target[0], position=target[1], id=tid, source_id=0)
        cost = dict(position=gold.position, count=1, in_bag=1)
        locked = self.baseline['original_langwen'][str(tid)]['allowed_first_sockets'][1]
        cases = [([dict(op, slot=earth_target[0], position=earth_target[1])], [cost]),
            ([dict(op, slot=locked[0], position=locked[1])], [cost]), ([op], []),
            ([op], [dict(cost, count=6)]), ([op], [cost, cost]), ([op], [dict(cost, in_bag=2)]),
            ([dict(op, source_id=9)], [cost]), ([dict(op, id=99999999)], [cost]), ([dict(op, type=3)], [cost]), ([], [])]
        for operations, costs in cases:
            self.reject(fixture, session, mall, 0x4358, self.body(operations, costs))
        self.reject(fixture, session, mall, 0x4358, self.body([op] * 9, [cost]), empty=True)
        self.reject(fixture, session, mall, 0x4358, self.body([op], [cost] * 17), empty=True)
        self.reject(fixture, session, mall, 0x4358, self.body([op], [cost]) + b'\0', empty=True)
        self.reject(fixture, session, mall, 0x4358, self.body([op], [cost]), empty=True, foreign=True)
        self.assertEqual(totals(mall.store.state)[tid], 5)
        session.close()

    def test_original_80_81_socket_level_gate_uses_persisted_roles_both_source_paths(self):
        for box in (GOLD_BOX, PURPLE_BOX):
            for level in (80, 81):
                fixture, session, mall, base = self.make_fixture(level=level)
                self.assertEqual(session.role['level'], level)
                self.open_source(fixture, session, mall, base, box)
                item = next(i for i in mall.store.state.items if i.template_id == GOLD_IDS[0]) if box == GOLD_BOX else self.buy(fixture, session, mall, 14948)[0]
                if level == 80:
                    self.reject(fixture, session, mall, 0x4356, struct.pack('>ii', 0, 0))
                else:
                    self.rune(fixture, session, mall, item)
                session, mall = self.cold(fixture, session, mall)
                session.close()

    def test_nonfirst_source_guids_split_actual_gold_guid_and_bound_first_purple_material(self):
        from gm_core import execute
        fixture, session, mall, base = self.make_fixture()
        for box in (GOLD_BOX, PURPLE_BOX):
            mall.store._commit(deepcopy(base))
            mall._restore()
            execute(mall, dict(action='grant', template_id=box, count=2, bound=1), f'{box:032x}')
            draft = deepcopy(mall.store.state)
            source, = [i for i in draft.items if i.template_id == box]
            draft.items.remove(source)
            first = replace(source, count=1)
            free = next(p for p in range(draft.bag_slots) if p not in {i.position for i in draft.items} | {first.position})
            second = replace(source, guid=draft.next_guid, count=1, position=free)
            draft.next_guid += 1
            draft.items.extend([first, second])
            mall.store._commit(draft)
            mall._restore()
            self.use_gift(fixture, session, mall, box, item=second, batch=0)
            self.assertIn(first, mall.store.state.items)
            self.assertFalse(any(i.guid == second.guid for i in mall.store.state.items))
            tid, head_count = (GOLD_IDS[0], 2) if box == GOLD_BOX else (MATERIAL, 3)
            draft = deepcopy(mall.store.state)
            reward, = [i for i in draft.items if i.template_id == tid]
            draft.items.remove(reward)
            head = replace(reward, count=head_count)
            free = next(p for p in range(draft.bag_slots) if p not in {i.position for i in draft.items} | {head.position})
            tail = replace(reward, guid=draft.next_guid, count=reward.count - head_count, position=free)
            draft.next_guid += 1
            draft.items.extend([head, tail])
            mall.store._commit(draft)
            mall._restore()
            if box == GOLD_BOX:
                targets = self.baseline['original_langwen'][str(tid)]['allowed_first_sockets'][:3]
                self.gold_batch(fixture, session, mall, tid, targets=targets, item=tail)
                self.assertIn(head, mall.store.state.items)
                self.assertFalse(any(i.guid == tail.guid for i in mall.store.state.items))
                self.assert_attributes(mall, {tid: 3})
                self.gold_batch(fixture, session, mall, tid, 1, targets=targets)
                self.assertEqual(dict(langwen.state(mall.store.state.cultivation['longzhu'])['bag']), {tid: 3})
            else:
                # 另两个不绑定碎片是明确已有库存，真实600绑定碎片仅拆3+597。
                execute(mall, dict(action='grant', template_id=MATERIAL, count=2, bound=0), '79' * 16)
                unbound, = [i for i in mall.store.state.items if i.template_id == MATERIAL and i.flags == 0]
                self.buy(fixture, session, mall, 14948, count=4)
                self.assertIn(unbound, mall.store.state.items)
                self.assertFalse(any(i.guid == head.guid for i in mall.store.state.items))
                self.assertIn(replace(tail, count=596), mall.store.state.items)
            self.assertIn(first, mall.store.state.items)
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_real600_material_unopened_shop_full_bag_and_exhaustion_are_atomic(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, PURPLE_BOX)
        session, mall = self.cold(fixture, session, mall)
        fixture.tick += 1
        raw = exchange.request(fixture.actor, 2, 4226, shelf=14948, sequence=fixture.tick)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertLess(market.error(session.handle_request(0x37DE, raw)), 0)
        self.unchanged(mall, before, saved)
        filled = deepcopy(mall.store.state)
        used = {i.position for i in filled.items}
        for position in range(filled.bag_slots):
            if position not in used:
                filled.items.append(NormalItem(2002018, filled.next_guid, 9999, position, flags=1))
                filled.next_guid += 1
        mall.store._commit(filled)
        mall._restore()
        self.open_shop(fixture, session, 4226)
        fixture.tick += 1
        raw = exchange.request(fixture.actor, 2, 4226, shelf=14948, sequence=fixture.tick)
        full, saved_full = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertLess(market.error(session.handle_request(0x37DE, raw)), 0)
        self.unchanged(mall, full, saved_full)
        mall.store._commit(before)
        mall._restore()
        self.buy(fixture, session, mall, 14948, count=600)
        self.assertEqual(totals(mall.store.state)[MATERIAL], 0)
        self.assertEqual(totals(mall.store.state)[432120101], 600)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        fixture.tick += 1
        raw = exchange.request(fixture.actor, 2, 4226, shelf=14948, sequence=fixture.tick)
        self.assertLess(market.error(session.handle_request(0x37DE, raw)), 0)
        self.unchanged(mall, before, saved)
        session, mall = self.cold(fixture, session, mall)
        session.close()


if __name__ == '__main__':
    unittest.main()
