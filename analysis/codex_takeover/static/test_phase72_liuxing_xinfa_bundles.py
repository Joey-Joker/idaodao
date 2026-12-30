"""六种裂宇流星心法补给包；临时角色实际潜修兑换、修为丹和经脉消费。"""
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
from money_protocol import build_money_sync
from native_items import build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from static import test_phase58_growth_bundles as growth
from static import test_phase64_purple_xinfa_bundles as purple
from static import test_phase68_jingwei_bundles as sessions
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_phase57_craft_bundles import totals

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase72_liuxing_xinfa_bundles_baseline_20261201.json'
PAGE, PILL = 16339, 18023000


class LiuxingBundleRules(unittest.TestCase):
    setUp = growth.GrowthBundleTests.setUp
    connect = growth.GrowthBundleTests.connect
    test_six_source_write_failures_and_same_request_retry = growth.GrowthBundleTests.test_all_92_failed_saves_roll_back_then_same_request_retries
    test_original_source_level_batch_slots_and_cooldowns = growth.GrowthBundleTests.test_all_original_level_batch_bag_slot_and_cooldown_boundaries
    test_silver_exact_capacity_and_one_over = growth.GrowthBundleTests.test_aggregate_duplicate_currency_exact_capacity_and_one_over_are_atomic
    test_original_scripts_and_all_eight_source_reward_lifetimes = growth.GrowthBundleTests.test_strict_scripts_all_110_source_reward_lifetimes_and_unknown_guards

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_six_original_rules_eight_decoded_rows_and_all_3621_prior_hashes(self):
        self.assertEqual(len(self.baseline['original_rows']), 8)
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (3627, 2785))
        additions = set(map(str, self.baseline['candidate_ids']))
        self.assertEqual(set(self.rules['items']) - set(self.baseline['existing_rule_sha256']), additions)
        self.assertEqual(set(self.rules['unsupported']), set(self.baseline['prior_unsupported_ids']) - additions)
        for key, expected in self.baseline['expected_rules'].items():
            self.assertEqual(self.rules['items'][key], {k: v for k, v in expected.items() if k != 'wallets'})
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)
        self.assertEqual(self.rules['items'][str(PILL)], self.baseline['original_pill'])
        self.assertEqual(self.baseline['matching_mall_products'], [])

    def test_twenty_four_bindings_default_single_exact_items_money_wire_achievement_and_cold_replay(self):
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
                        before, wire = deepcopy(mall.store.state), bytearray(mall.money())
                        raw = request(slot=7, actor=mall.actor, batch=batch, indices=(), amounts=())
                        self.assertEqual(result(packets := gifts.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(totals(mall.store.state), Counter({g['template_id']: g['count'] for g in rule['grants']}))
                        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items))
                        expected, credit = deepcopy(before), rule['wallet_grants'][0]['count']
                        expected.wallets['silver'] = expected.wallets.get('silver', 0) + credit
                        counters = ensure(expected)['counters']
                        counters['3'] = counters.get('3', 0) + credit
                        self.assertEqual(mall.store.state.wallets, expected.wallets)
                        self.assertEqual(mall.store.state.achievements, expected.achievements)
                        struct.pack_into('>Q', wire, 20, expected.wallets['silver'])
                        self.assertEqual([p for p in packets if int.from_bytes(p[4:8], 'big') == 0x6CD], [bytes(wire)])
                        for field, value in vars(before).items():
                            if field not in {'items', 'wallets', 'achievements', 'receipts', 'gift_ready_at', 'next_guid'}:
                                self.assertEqual(getattr(mall.store.state, field), value, field)
                        saved, after = mall.store.path.read_bytes(), deepcopy(mall.store.state)
                        self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(mall.store.state, after)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                        cold, handler, _ = self.connect(box, flags=flags, label=label)
                        self.assertEqual(cold.store.state, after)
                        self.assertEqual(result(handler.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(cold.store.path.read_bytes(), saved)
                        cases += 1
        self.assertEqual(cases, 24)


class LiuxingBundleSessions(unittest.TestCase):
    packet = sessions.JingweiBundleSessions.packet
    cold = sessions.JingweiBundleSessions.cold
    enter = sessions.JingweiBundleSessions.enter
    unchanged = sessions.JingweiBundleSessions.unchanged
    exchange_request = purple.PurpleXinfaBundleSessions.exchange_request
    ack = purple.PurpleXinfaBundleSessions.ack
    error = purple.PurpleXinfaBundleSessions.error

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def make_fixture(self):
        from gm_core import execute
        from static.test_phase54_mixed_gender_gift import MixedGenderConsumers
        fixture = MixedGenderConsumers()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        session, mall = self.enter(fixture)
        execute(mall, dict(action='grant', template_id=6339, count=1, bound=1), '72' * 16)
        fixture.use(session, mall, 6339)
        self.assertEqual(mall.store.state.cultivation['xinfa']['bag']['0']['id'], 522)
        base = deepcopy(mall.store.state)
        base.wallets.update(silver=0, bound_silver=0, xiuwei=0)
        mall.store._commit(base)
        mall._restore()
        session, mall = self.cold(fixture, session, mall)
        return fixture, session, mall, deepcopy(mall.store.state)

    def open_source(self, fixture, session, mall, base, box, flags=1, batch=1):
        from gm_core import execute
        mall.store._commit(deepcopy(base))
        mall._restore()
        execute(mall, dict(action='grant', template_id=box, count=1, bound=flags), f'{box * 10 + flags:032x}')
        fixture.mono[0] += 1
        item = next(i for i in mall.store.state.items if i.template_id == box)
        fixture.tick += 1
        raw = request(tick=fixture.tick, slot=item.position, actor=fixture.actor, batch=batch, indices=(), amounts=())
        before = deepcopy(mall.store.state)
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0, fixture.case.events[-2:])
        rule = self.baseline['expected_rules'][str(box)]
        self.assertEqual(totals(mall.store.state), totals(before) - Counter({box: 1})
            + Counter({g['template_id']: g['count'] for g in rule['grants']}))
        self.assertEqual(mall.store.state.wallets['silver'], before.wallets['silver'] + rule['wallet_grants'][0]['count'])
        self.assertTrue(all(i.flags == 1 and i.expire_time == i.expire_duration == 0
            for i in mall.store.state.items if i.template_id in (PAGE, PILL)))

    def exchange(self, fixture, session, mall, *, raw=None, item=None, count=None):
        from xinfa_protocol import decode_request, exchange_response, bag_update
        before = deepcopy(mall.store.state)
        item = item or next(i for i in before.items if i.template_id == PAGE)
        count = item.count if count is None else count
        raw = raw or self.exchange_request(fixture, item_id=PAGE, items=[(item.position, count)])
        command = decode_request(0x459F, raw, fixture.actor)
        self.assertEqual(command['items'], [dict(position=item.position, count=count)])
        expected = deepcopy(before)
        expected.items.remove(item)
        if count < item.count:
            expected.items.append(replace(item, count=item.count-count))
        target = expected.cultivation['xinfa']['bag']['0']
        target['peiyang_value'] = target.get('peiyang_value', 0) + count * 50
        response = exchange_response(0, count * 50)
        token = 'cv_' + sha256(session.cultivation.nonce.encode() + b'\0xinfa\0' + raw).hexdigest()
        expected.cultivation_history[token] = dict(system='xinfa', command=command, response=[response.hex()])
        primary = deepcopy(session.profile['primary_cache'])
        replies = session.handle_request(0x459F, raw)
        self.assertEqual(self.ack(replies, 0x45A0), response, fixture.case.events[-2:])
        self.assertIn(bag_update(0, target, 0), replies)
        self.assertEqual(mall.store.state, expected)
        self.assertEqual(session.profile['primary_cache'], primary)
        saved = mall.store.path.read_bytes()
        self.assertEqual(self.ack(session.handle_request(0x459F, raw), 0x45A0), response)
        self.unchanged(mall, expected, saved)

    def use_pill(self, fixture, session, mall, *, batch=None, item=None, raw=None):
        fixture.mono[0] += 1
        before = deepcopy(mall.store.state)
        item = item or next(i for i in before.items if i.template_id == PILL)
        batch = item.count if batch is None else batch
        if raw is None:
            fixture.tick += 1
            raw = request(tick=fixture.tick, slot=item.position, actor=fixture.actor, batch=batch, indices=(), amounts=())
        amount = batch or 1
        expected = deepcopy(before)
        expected.items.remove(item)
        if item.count > amount:
            expected.items.append(replace(item, count=item.count-amount))
        expected.wallets['xiuwei'] += amount * 3000000
        token = 'gift.' + session.gifts.nonce + '.' + sha256(raw).hexdigest()
        offer = Offer(f'use.{PILL}.1.0', PILL, 1, 'points', 0, 1)
        expected.receipts[token] = {'lines': [dict(asdict(offer), quantity=amount)]}
        expected.gift_ready_at = {k: end for k, end in before.gift_ready_at.items() if end > fixture.mono[0]}
        expected.gift_ready_at[PILL] = fixture.mono[0] + .2
        replies = session.handle_request(0x3E80, raw)
        self.assertEqual(result(replies), 0, fixture.case.events[-2:])
        self.assertEqual(mall.store.state, expected)
        self.assertIn(build_used(PILL, amount, 1), replies)
        self.assertEqual([struct.unpack_from('>Q', p, 12)[0] for p in replies if int.from_bytes(p[4:8], 'big') == 0xD39],
            [expected.wallets['xiuwei']])
        saved = mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, expected, saved)

    def test_twenty_four_source_binding_cycle_flows_all_rewards_and_native_jingmai(self):
        fixture, session, mall, base = self.make_fixture()
        cases = 0
        for box in self.baseline['candidate_ids']:
            for cycle in (0, 1):
                for flags in (0, 1):
                    with self.subTest(box=box, cycle=cycle, flags=flags):
                        start = deepcopy(base)
                        start.cultivation['xinfa']['bag']['0']['cycle'] = cycle
                        self.open_source(fixture, session, mall, start, box, flags, (cycle + flags) % 2)
                        session, mall = self.cold(fixture, session, mall)
                        page = next(i for i in mall.store.state.items if i.template_id == PAGE)
                        self.exchange(fixture, session, mall)
                        self.assertEqual(mall.store.state.cultivation['xinfa']['bag']['0']['peiyang_value'], page.count * 50)
                        session, mall = self.cold(fixture, session, mall)
                        pill = next(i for i in mall.store.state.items if i.template_id == PILL)
                        self.use_pill(fixture, session, mall)
                        self.assertEqual(mall.store.state.wallets['xiuwei'], pill.count * 3000000)
                        before = deepcopy(mall.store.state)
                        raw = self.packet(fixture, 0x458C, struct.pack('>BBBBH', 0, 3, 0, 0, 0))
                        replies = session.handle_request(0x458C, raw)
                        self.assertEqual(self.error(replies, 0x458D), 0)
                        self.assertEqual(mall.store.state.wallets['xiuwei'], before.wallets['xiuwei'] - 1)
                        self.assertEqual(mall.store.state.cultivation['jingmai']['nodes'], [dict(channel=3, position=0, level=1)])
                        session, mall = self.cold(fixture, session, mall)
                        cases += 1
        self.assertEqual(cases, 24)
        session.close()

    def test_each_source_exchange_and_pill_write_failure_retry_and_xiuwei_exact_over(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            for extra in (0, 1):
                with self.subTest(box=box, extra=extra):
                    self.open_source(fixture, session, mall, base, box)
                    page = next(i for i in mall.store.state.items if i.template_id == PAGE)
                    raw = self.exchange_request(fixture, item_id=PAGE, items=[(page.position, page.count)])
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    with patch('native_purchase_store.os.replace', side_effect=OSError('phase72 isolated exchange write failure')):
                        self.assertLess(self.error(session.handle_request(0x459F, raw), 0x45A0), 0)
                    self.unchanged(mall, before, saved)
                    self.exchange(fixture, session, mall, raw=raw)
                    draft = deepcopy(mall.store.state)
                    pill = next(i for i in draft.items if i.template_id == PILL)
                    draft.wallets['xiuwei'] = 30000000000 - pill.count * 3000000 + extra
                    mall.store._commit(draft)
                    mall._restore()
                    fixture.tick += 1
                    raw = request(tick=fixture.tick, slot=pill.position, actor=fixture.actor, batch=pill.count, indices=(), amounts=())
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    if extra:
                        self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
                        self.unchanged(mall, before, saved)
                    else:
                        with patch('native_purchase_store.os.replace', side_effect=OSError('phase72 isolated pill write failure')):
                            self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
                        self.unchanged(mall, before, saved)
                        self.use_pill(fixture, session, mall, raw=raw)
                        self.assertEqual(mall.store.state.wallets['xiuwei'], 30000000000)
                    session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_source_rewards_split_selected_guids_partial_default_and_invalid_requests(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, self.baseline['candidate_ids'][0])
        draft = deepcopy(mall.store.state)
        page = next(i for i in draft.items if i.template_id == PAGE)
        pill = next(i for i in draft.items if i.template_id == PILL)
        draft.items.remove(page)
        draft.items.remove(pill)
        draft.items.extend((replace(page, count=2), replace(pill, count=10)))
        free = [p for p in range(draft.bag_slots) if p not in {i.position for i in draft.items}]
        selected_page = replace(page, guid=draft.next_guid, position=free[0], count=2)
        selected_pill = replace(pill, guid=draft.next_guid+1, position=free[1], count=40)
        draft.next_guid += 2
        draft.items.extend((selected_page, selected_pill))
        mall.store._commit(draft)
        mall._restore()
        invalid = [self.exchange_request(fixture, item_id=PAGE, items=[(selected_page.position, 3)]),
            self.exchange_request(fixture, item_id=PAGE, position=1, items=[(selected_page.position, 1)]),
            self.exchange_request(fixture, item_id=16340, items=[(selected_page.position, 1)])]
        for raw in invalid:
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertLess(self.error(session.handle_request(0x459F, raw), 0x45A0), 0)
            self.unchanged(mall, before, saved)
        for kwargs in (dict(batch=41), dict(batch=501), dict(batch=1, container=1), dict(batch=1, actor=fixture.actor+1),
                       dict(batch=1, indices=(0,), amounts=(1,))):
            fixture.tick += 1
            raw = request(tick=fixture.tick, slot=selected_pill.position,
                **(dict(actor=fixture.actor, indices=(), amounts=()) | kwargs))
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            replies = session.handle_request(0x3E80, raw)
            self.assertTrue(not replies or result(replies) < 0)
            self.unchanged(mall, before, saved)
        self.exchange(fixture, session, mall, item=selected_page, count=1)
        self.assertIn(replace(page, count=2), mall.store.state.items)
        self.assertIn(replace(selected_page, count=1), mall.store.state.items)
        self.use_pill(fixture, session, mall, item=selected_pill, batch=3)
        self.assertIn(replace(pill, count=10), mall.store.state.items)
        rest = next(i for i in mall.store.state.items if i.guid == selected_pill.guid)
        self.use_pill(fixture, session, mall, item=rest, batch=0)
        self.assertEqual(mall.store.state.wallets['xiuwei'], 12000000)
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_original_500_pill_batch_from_five_actual_boxes_with_full_bag(self):
        from gm_core import execute
        from native_items import NormalItem
        fixture, session, mall, base = self.make_fixture()
        box = self.baseline['candidate_ids'][1]
        execute(mall, dict(action='grant', template_id=box, count=5, bound=1), '73' * 16)
        for _ in range(5):
            fixture.mono[0] += 1
            fixture.use(session, mall, box)
        self.assertEqual(totals(mall.store.state)[PILL], 500)
        self.assertEqual(totals(mall.store.state)[PAGE], 50)
        self.assertEqual(mall.store.state.wallets['silver'], 350000000)
        draft = deepcopy(mall.store.state)
        occupied = {i.position for i in draft.items if i.container == 2 and i.position < draft.bag_slots}
        free = [p for p in range(draft.bag_slots) if p not in occupied]
        draft.items.extend(NormalItem(2002018, draft.next_guid+i, 9999, p) for i, p in enumerate(free))
        draft.next_guid += len(free)
        mall.store._commit(draft)
        mall._restore()
        pill = next(i for i in draft.items if i.template_id == PILL)
        self.assertEqual(sum(i.container == 2 and i.position < draft.bag_slots for i in draft.items), draft.bag_slots)
        fixture.tick += 1
        raw = request(tick=fixture.tick, slot=pill.position, actor=fixture.actor, batch=501, indices=(), amounts=())
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, before, saved)
        self.use_pill(fixture, session, mall, batch=500)
        self.assertEqual(mall.store.state.wallets['xiuwei'], 1500000000)
        session, mall = self.cold(fixture, session, mall)
        session.close()


if __name__ == '__main__':
    unittest.main()
