"""十一种礼包的原精要兑换、PVP装备、帮派上交和衣柜消费链。"""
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
from native_items import EquipmentItem, NormalItem, build_used
from native_mall_catalog import MallCatalog
from static import test_phase58_growth_bundles as growth
from static import test_phase85_growth_reward_bundles as previous
from static.test_native_market import error as market_error
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase87_essence_bundles_baseline_20261202.json'


def totals(items):
    out = Counter()
    for item in items:
        out[item.template_id] += item.count if type(item) is NormalItem else 1
    return out


class EssenceBundleRules(unittest.TestCase):
    setUp = previous.GrowthRewardRules.setUp
    connect = previous.GrowthRewardRules.connect
    test_all_original_rules_and_3707_existing_rules = previous.GrowthRewardRules.test_eight_original_rules_and_every_existing_rule_preserved
    test_every_source_save_failure_and_same_request_retry = previous.GrowthRewardRules.test_failed_source_saves_rollback_and_same_request_retries
    test_every_wallet_exact_cap_and_one_over = previous.GrowthRewardRules.test_aggregate_duplicate_wallet_rewards_exact_caps_and_one_over

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_both_flags_default_single_duplicate_grants_money_wire_replay_and_cold(self):
        for key, rule in self.baseline['expected_rules'].items():
            expected_items = Counter()
            for grant in rule['grants']:
                expected_items[grant['template_id']] += grant['count']
            for flags in (0, 1):
                for batch in (0, 1):
                    with self.subTest(source=key, flags=flags, batch=batch):
                        label = f'{key}-{flags}-{batch}'
                        mall, gifts, _ = self.connect(int(key), flags=flags, label=label)
                        mall.money_template = build_money_sync(mall.actor, range(1000, 1038), negative=range(38),
                            weekly=[(i, i+1, i+2, i+3, i+4, i+5) for i in range(38)])
                        before = deepcopy(mall.store.state)
                        wire = bytearray(mall.money())
                        raw = request(batch=batch, slot=7, actor=mall.actor, indices=(), amounts=())
                        replies = gifts.handle_request(0x3E80, raw)
                        self.assertEqual(result(replies), 0, self.events[-2:])
                        self.assertEqual(totals(mall.store.state.items), expected_items)
                        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items))
                        if int(key) == 1001012:
                            self.assertEqual((expected_items[10701018], expected_items[532304]), (500, 125))
                        if int(key) == 1001026:
                            self.assertIs(type(next(i for i in mall.store.state.items if i.template_id == 6007023)), EquipmentItem)
                        wallets = dict(before.wallets)
                        for grant in rule['wallet_grants']:
                            self.assertEqual(grant['currency'], 'bound_silver')
                            wallets['bound_silver'] = wallets.get('bound_silver', 0) + grant['count']
                        struct.pack_into('>Q', wire, 28, wallets['bound_silver'])
                        self.assertEqual(mall.store.state.wallets, wallets)
                        self.assertIn(bytes(wire), replies)
                        self.assertIn(build_used(int(key), 1, 1), replies)
                        for field, value in vars(before).items():
                            if field not in {'items', 'wallets', 'receipts', 'gift_ready_at', 'next_guid'}:
                                self.assertEqual(getattr(mall.store.state, field), value, field)
                        expected, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                        self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(mall.store.state, expected)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                        cold, handler, _ = self.connect(int(key), flags=flags, label=label)
                        expected.items.sort(key=lambda i: i.position)
                        self.assertEqual(cold.store.state, expected)
                        self.assertEqual(result(handler.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(cold.store.path.read_bytes(), saved)

    def test_original_level_batch_aggregated_bag_slots_and_exact_cooldowns(self):
        for box in self.baseline['candidate_ids']:
            rule = self.rules['items'][str(box)]
            amounts = Counter()
            for grant in rule['grants']:
                amounts[grant['template_id']] += grant['count']
            slots = sum((count + max(1, self.mall_catalog.policies[tid].stack_limit)-1)//max(1, self.mall_catalog.policies[tid].stack_limit) for tid, count in amounts.items())
            for label, level, batch in (('level', rule['min_level']-1, 1), ('batch', 150, rule['batch_max']+1)):
                mall, gifts, _ = self.connect(box, label=f'{box}-{label}', level=level)
                mall.persist()
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                self.assertLess(result(gifts.handle_request(0x3E80, request(batch=batch, slot=7, actor=mall.actor, indices=(), amounts=()))), 0)
                self.assertEqual(mall.store.state, before); self.assertEqual(mall.store.path.read_bytes(), saved)
            for free_count in (slots-2, slots-1):
                mall, gifts, _ = self.connect(box, label=f'{box}-bag-{free_count}', free=[i for i in range(32) if i != 7][:free_count])
                mall.persist()
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                code = result(gifts.handle_request(0x3E80, request(slot=7, actor=mall.actor, indices=(), amounts=())))
                if free_count+1 == slots:
                    self.assertEqual(code, 0, self.events[-2:])
                else:
                    self.assertLess(code, 0)
                    self.assertEqual(mall.store.state, before); self.assertEqual(mall.store.path.read_bytes(), saved)
            self.mono[0] = 100.
            mall, gifts, _ = self.connect(box, label=f'{box}-cooldown')
            state = deepcopy(mall.store.state)
            state.items.append(NormalItem(box, mall.store.allocate_guid(state, {i.guid for i in state.items}), 1, 8, flags=1))
            mall.store._commit(state); mall._restore()
            self.assertEqual(result(gifts.handle_request(0x3E80, request(slot=7, actor=mall.actor, indices=(), amounts=()))), 0)
            self.mono[0] = 100.+rule['cooldown_ms']/1000-.001
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            raw = request(tick=2, slot=8, actor=mall.actor, indices=(), amounts=())
            self.assertLess(result(gifts.handle_request(0x3E80, raw)), 0)
            self.assertEqual(mall.store.state, before); self.assertEqual(mall.store.path.read_bytes(), saved)
            self.mono[0] += .001
            self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)

    def test_strict_scripts_and_every_source_reward_lifetime(self):
        bindings = {int(k): v['binding'] for k, v in self.policies.items()}
        for box in self.baseline['candidate_ids']:
            row = self.rows[str(box)]
            for change in (dict(other_effect=row['other_effect']+'UnknownCall()'), dict(condition='return IsVIP()'), dict(cost_item=1)):
                with self.assertRaises(ValueError):
                    compile_simple(dict(row, **change), self.mall_catalog.items, bindings, money_limits=self.limits)
        path = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        read = Path.read_bytes
        for key in self.baseline['original_policies']:
            changed = deepcopy(self.policies); changed[key]['expire_type'] = 1
            raw = json.dumps(changed).encode()
            document = deepcopy(self.rules)
            for source in self.baseline['expected_rules']:
                del document['items'][source]
            with patch.object(Path, 'read_bytes', lambda p: raw if p == path else read(p)):
                apply_simple_rules(document)
            for source, rule in self.baseline['expected_rules'].items():
                affected = key == source or int(key) in {g['template_id'] for g in rule['grants']}
                self.assertEqual(source in document['items'], not affected, (key, source))


class EssenceBundleSessions(unittest.TestCase):
    enter = growth.GrowthBundleSessionTests.enter
    make_fixture = growth.GrowthBundleSessionTests.make_fixture
    packet = growth.GrowthBundleSessionTests.packet
    material = previous.GrowthRewardSessions.material

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def cold(self, fixture, session, mall):
        expected = deepcopy(mall.store.state)
        expected.items.sort(key=lambda i: i.position)
        expected.equipped.sort(key=lambda i: i.position)
        expected.gift_ready_at = {tid: end for tid, end in expected.gift_ready_at.items() if end > fixture.mono[0]}
        nonce = session.cultivation.nonce
        session.close()
        session, mall = self.enter(fixture)
        self.assertNotEqual(session.cultivation.nonce, nonce)
        self.assertEqual(mall.store.state, expected)
        return session, mall

    def open_source(self, fixture, session, mall, base, box, flags=1):
        from gm_core import execute
        mall.store._commit(deepcopy(base)); mall._restore()
        execute(mall, dict(action='grant', template_id=box, count=1, bound=flags), f'{box*10+flags:032x}')
        fixture.mono[0] += 1
        fixture.use(session, mall, box)

    def unchanged(self, mall, before, saved):
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def open_market(self, fixture, session):
        replies = session.handle_request(0x37DE, self.packet(fixture, 0x37DE, struct.pack('>BQI', 1, 0, 4057)))
        self.assertEqual(len(replies), 1)
        self.assertIn(4057, session.market.opened)

    def market_raw(self, fixture, material, count=1, *, shop=4057):
        shelf = self.baseline['essence_exchanges'][str(material)]['shelf']
        return self.packet(fixture, 0x37DE, struct.pack('>BQIiI', 2, 0, shop, shelf, count))

    def exchange(self, fixture, session, mall, material, count=1, *, failure=False):
        from weekly_calendar_events import record
        row = self.baseline['essence_exchanges'][str(material)]
        raw = self.market_raw(fixture, material, count)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        expected = deepcopy(before)
        remaining = count
        for item in sorted((i for i in before.items if i.template_id == material), key=lambda i: (not bool(i.flags & 1), i.position)):
            take = min(remaining, item.count)
            expected.items.remove(item)
            if item.count > take:
                expected.items.append(replace(item, count=item.count-take))
            remaining -= take
            if not remaining:
                break
        self.assertEqual(remaining, 0)
        gear = []
        for _ in range(count):
            position = next(p for p in range(expected.bag_slots) if p not in {i.position for i in expected.items})
            guid = mall.store.allocate_guid(expected, mall.store.inventory_guids(expected))
            item = EquipmentItem(row['equipment'], guid, position, row['original_equipment']['durability'], flags=1)
            expected.items.append(item); gear.append(item)
        token = 'market:'+session.market.nonce+':'+sha256(raw).hexdigest()
        expected.receipts[token] = dict(lines=[dict(asdict(session.market.offers[row['shelf']]), quantity=count)])
        record(expected, 7094, 1, fixture.role['level'], fixture.wall[0])
        if failure:
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase87 exchange save')) as failed:
                with self.assertRaises(OSError):
                    session.handle_request(0x37DE, raw)
            self.assertTrue(failed.called)
            self.unchanged(mall, before, saved)
        self.assertEqual(market_error(session.handle_request(0x37DE, raw)), 0, fixture.case.events[-2:])
        self.assertEqual(mall.store.state, expected)
        self.assertEqual(mall.store.state.wallets, before.wallets)
        saved = mall.store.path.read_bytes()
        self.assertEqual(market_error(session.handle_request(0x37DE, raw)), 0)
        self.unchanged(mall, expected, saved)
        return gear

    def wear(self, fixture, session, mall, item, *, failure=False):
        raw = self.packet(fixture, 0x3E80, struct.pack('>BBHBHHi', 1, 2, item.position, 8, 0, 0, 0))
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        if failure:
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase87 wear save')) as failed:
                with self.assertRaises(OSError):
                    session.handle_request(0x3E80, raw)
            self.assertTrue(failed.called)
            self.unchanged(mall, before, saved)
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0, fixture.case.events[-2:])
        after = deepcopy(mall.store.state)
        self.assertIn(replace(item, container=8, position=0, flags=1), after.equipped)
        self.assertFalse(any(i.guid == item.guid for i in after.items))
        self.assertEqual(after.wallets, before.wallets)
        self.assertEqual(after.receipts, before.receipts)
        self.assertEqual(after.next_guid, before.next_guid)
        self.assertEqual(len(after.cultivation_history), len(before.cultivation_history)+1)
        expected = deepcopy(before)
        expected.items.remove(item)
        displaced = [i for i in before.equipped if (i.container, i.position) == (8, 0)]
        for old in displaced:
            expected.equipped.remove(old); expected.items.append(replace(old, container=2, position=item.position))
        expected.equipped.append(replace(item, container=8, position=0, flags=1))
        expected.cultivation_history = after.cultivation_history
        from achievement_events import record_changes
        record_changes(before, expected, mall.store)
        _, expected.powers = session.prepare_identity_profile(expected)
        self.assertEqual(after, expected)
        saved = mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, after, saved)

    def test_ten_actual_sources_both_flags_essence_exchange_pvp_wear_growth_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        seen = set()
        for box in self.baseline['candidate_ids'][:-1]:
            for flags in (0, 1):
                with self.subTest(source=box, flags=flags):
                    self.open_source(fixture, session, mall, base, box, flags)
                    material = next(i.template_id for i in mall.store.state.items if str(i.template_id) in self.baseline['essence_exchanges'])
                    session, mall = self.cold(fixture, session, mall)
                    self.open_market(fixture, session)
                    gear, = self.exchange(fixture, session, mall, material)
                    self.wear(fixture, session, mall, gear)
                    pill = next(i for i in mall.store.state.items if i.template_id in (150019, 150020, 150021))
                    fixture.mono[0] += 1
                    before = deepcopy(mall.store.state)
                    fixture.use(session, mall, pill.template_id)
                    self.assertEqual(mall.store.state.wallets['xiuwei'], before.wallets['xiuwei']+{150019:10000, 150020:100000, 150021:500000}[pill.template_id])
                    material_item = next(i for i in mall.store.state.items if i.template_id in (10701018, 10701019))
                    self.material(fixture, session, mall, material_item, 'jinggong', 1)
                    session, mall = self.cold(fixture, session, mall)
                    seen.add(material)
        self.assertEqual(seen, {532304, 532306, 532307})
        session.close()

    def test_ten_real_sources_exchange_and_equipment_failed_saves_retry_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids'][:-1]:
            with self.subTest(source=box):
                self.open_source(fixture, session, mall, base, box)
                material = next(i.template_id for i in mall.store.state.items if str(i.template_id) in self.baseline['essence_exchanges'])
                self.open_market(fixture, session)
                gear, = self.exchange(fixture, session, mall, material, failure=True)
                self.wear(fixture, session, mall, gear, failure=True)
                session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_three_essences_bound_first_actual_split_full_bag_exhaustion_and_guards(self):
        fixture, session, mall, base = self.make_fixture()
        for box in (2490323, 1400080, 1400084):
            with self.subTest(source=box):
                self.open_source(fixture, session, mall, base, box)
                item = next(i for i in mall.store.state.items if str(i.template_id) in self.baseline['essence_exchanges'])
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                self.assertLess(market_error(session.handle_request(0x37DE, self.market_raw(fixture, item.template_id))), 0)
                self.unchanged(mall, before, saved)
                self.open_market(fixture, session)
                for raw in (self.market_raw(fixture, item.template_id, item.count+1), self.market_raw(fixture, item.template_id, shop=4190)):
                    self.assertLess(market_error(session.handle_request(0x37DE, raw)), 0)
                    self.unchanged(mall, before, saved)
                state = deepcopy(before); state.items.remove(item)
                free = [p for p in range(32) if p not in {i.position for i in state.items}]
                state.items.extend((replace(item, count=1, position=free[0]), replace(item, count=item.count-1, position=free[1], guid=mall.store.allocate_guid(state, mall.store.inventory_guids(state) | {item.guid}))))
                unbound = NormalItem(item.template_id, mall.store.allocate_guid(state, mall.store.inventory_guids(state)), 2, free[2])
                state.items.append(unbound)
                for position in range(32):
                    if position not in {i.position for i in state.items}:
                        state.items.append(NormalItem(2002018, mall.store.allocate_guid(state, mall.store.inventory_guids(state)), 9999, position))
                mall.store._commit(state); mall._restore()
                self.exchange(fixture, session, mall, item.template_id, failure=True)
                self.assertIn(unbound, mall.store.state.items)
                # 首个绑定栈恰耗尽释放一个槽；另一绑定栈仍有物品时满包不能继续兑换。
                if item.count > 2:
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    self.assertLess(market_error(session.handle_request(0x37DE, self.market_raw(fixture, item.template_id))), 0)
                    self.unchanged(mall, before, saved)
                session, mall = self.cold(fixture, session, mall)
                self.open_source(fixture, session, mall, base, box)
                self.open_market(fixture, session)
                amount = next(i.count for i in mall.store.state.items if i.template_id == item.template_id)
                # 大礼包有60精要，普通32格无法容纳60件装备；逐件穿戴替换不是额外包位。
                buy = min(amount, 2)
                self.exchange(fixture, session, mall, item.template_id, buy)
                if amount == buy:
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    self.assertLess(market_error(session.handle_request(0x37DE, self.market_raw(fixture, item.template_id))), 0)
                    self.unchanged(mall, before, saved)
                session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_actual_family_gifts_daily_caps_rewards_failures_replay_and_cold(self):
        import family_resource_donation as resources
        from native_social import _family_contribution
        fixture, session, mall, base = self.make_fixture(family=True)
        for box, tid in ((1001012, 3000006), (1001026, 3000007)):
            for flags in (0, 1):
                with self.subTest(source=box, flags=flags):
                    self.open_source(fixture, session, mall, base, box, flags)
                    session, mall = self.cold(fixture, session, mall)
                    item = next(i for i in mall.store.state.items if i.template_id == tid)
                    category = resources.ITEM_KINDS[tid]
                    family = deepcopy(session.social.family_for(fixture.actor))
                    key = f'{family["id"]:016x}'
                    cap, capacity, rate = resources.rules()[category]
                    count = min(item.count, cap, (capacity-family['money' if category == 1 else 'jade'])//resources.UNIT[category])
                    self.assertGreater(count, 0)
                    raw = self.packet(fixture, resources.REQUEST, struct.pack('>BQi', 3, 0, item.position))
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    with patch('native_purchase_store.os.replace', side_effect=OSError('phase87 family save')) as failed:
                        replies = session.handle_request(resources.REQUEST, raw)
                    self.assertTrue(failed.called)
                    ack = next(p for p in replies if int.from_bytes(p[4:8], 'big') == resources.RESULT)
                    self.assertLess(struct.unpack_from('>i', ack, 24)[0], 0)
                    self.unchanged(mall, before, saved)
                    replies = session.handle_request(resources.REQUEST, raw)
                    ack = next(p for p in replies if int.from_bytes(p[4:8], 'big') == resources.RESULT)
                    self.assertEqual(struct.unpack_from('>Qii', ack, 12), (fixture.actor, 3, 0))
                    after = deepcopy(mall.store.state)
                    self.assertEqual(totals(after.items)[tid], item.count-count)
                    self.assertEqual(after.wallets, dict(before.wallets, bound_silver=before.wallets['bound_silver']+count*5000))
                    self.assertEqual(_family_contribution(after.social, key), _family_contribution(before.social, key)+int(count*rate))
                    self.assertEqual(after.social['resource_donation']['spent'][category-1], count)
                    self.assertEqual(after.social['resource_donation']['families'][key][category-1], count*resources.UNIT[category])
                    saved = mall.store.path.read_bytes()
                    session.handle_request(resources.REQUEST, raw)
                    self.unchanged(mall, after, saved)
                    session, mall = self.cold(fixture, session, mall)
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    raw = self.packet(fixture, resources.REQUEST, struct.pack('>BQi', 3, 0, item.position))
                    replies = session.handle_request(resources.REQUEST, raw)
                    ack = next(p for p in replies if int.from_bytes(p[4:8], 'big') == resources.RESULT)
                    self.assertLess(struct.unpack_from('>i', ack, 24)[0], 0)
                    self.unchanged(mall, before, saved)
        session.close()

    def test_actual_daimaoxian_wardrobe_collect_equip_failed_saves_and_cold(self):
        from fashion_protocol import build_set_wire
        from role_fashion_projection import project_role_fashion
        from static.test_native_fashion_advance import wardrobe_request
        fixture, session, mall, base = self.make_fixture()
        for flags in (0, 1):
            self.open_source(fixture, session, mall, base, 1001026, flags)
            fixture.tick += 1
            session.handle_request(0x48A, wardrobe_request(fixture.actor, 3, struct.pack('>Bi', 0, 76), fixture.tick))
            item = next(i for i in mall.store.state.items if i.template_id == 6007023)
            self.assertIs(type(item), EquipmentItem)
            definition = session.fashion.definitions[1416]
            self.assertEqual(definition['item_id'], item.template_id)
            for action, body in ((1, struct.pack('>BHi', 2, item.position, 77)),
                                 (2, bytes([1])+build_set_wire([1416 if n == 5 else 0 for n in range(35)])+struct.pack('>i', 78)),
                                 (3, struct.pack('>Bi', 1, 79))):
                fixture.tick += 1
                raw = wardrobe_request(fixture.actor, action, body, fixture.tick)
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                with patch('native_purchase_store.os.replace', side_effect=OSError('phase87 fashion save')) as failed:
                    if action == 1:
                        replies = session.handle_request(0x48A, raw)
                    else:
                        with self.assertRaises(OSError):
                            session.handle_request(0x48A, raw)
                self.assertTrue(failed.called)
                if action == 1:
                    ack = next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x48B and p[16] == action)
                    self.assertLess(struct.unpack_from('>i', ack, 12)[0], 0)
                self.unchanged(mall, before, saved)
                replies = session.handle_request(0x48A, raw)
                ack = next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x48B and p[16] == action)
                self.assertEqual(struct.unpack_from('>i', ack, 12)[0], 0)
                self.assertEqual(mall.store.state.wallets, before.wallets)
                after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                session.handle_request(0x48A, raw)
                self.unchanged(mall, after, saved)
            self.assertNotIn(item, mall.store.state.items)
            self.assertEqual(mall.store.state.fashion_owned[1416], 0)
            self.assertEqual(project_role_fashion(mall.store.state, now=fixture.wall[0])['equipment'][21], 6007023)
            session, mall = self.cold(fixture, session, mall)
        session.close()
