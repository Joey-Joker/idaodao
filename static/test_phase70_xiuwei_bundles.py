"""四种修为礼包及1万点原修为丹消费者；仅用系统Temp角色档。"""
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
from native_items import NormalItem, build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from shenbing_state import result_from_packet
from static import test_phase58_growth_bundles as growth_fixture
from static import test_phase68_jingwei_bundles as jingwei_fixture
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_phase57_craft_bundles import totals

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase70_xiuwei_bundles_baseline_20261201.json'
PILL = 150200
GUILD = 1001061


class XiuweiBundleRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules = load_catalog()

    def test_five_rules_original_rows_and_every_prior_rule_hash(self):
        self.assertEqual(len(self.baseline['original_rows']), 7)
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (3618, 2794))
        self.assertEqual(set(self.rules['items']) - set(self.baseline['existing_rule_sha256']),
                         set(map(str, self.baseline['registration_ids'])))
        self.assertEqual(set(self.rules['unsupported']),
                         set(map(str, self.baseline['prior_unsupported_ids'])) - set(map(str, self.baseline['candidate_ids'])))
        for key, expected in self.baseline['expected_rules'].items():
            self.assertEqual(self.rules['items'][key], {k: v for k, v in expected.items() if k != 'wallets'})
        self.assertEqual(self.rules['items'][str(PILL)], self.baseline['original_xiuwei_rule'])
        for key, value in self.baseline['existing_rule_sha256'].items():
            actual = sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            self.assertEqual(actual, value, key)
        products = json.loads((ROOT / 'static/mall/catalog.json').read_bytes())['products']
        self.assertFalse(any(item['template_id'] in self.baseline['registration_ids']
                             for product in products for item in product['items']))
        pool = self.rules['items']['1000725']['cached_pools'][0]['groups'][0]
        self.assertEqual((pool['rounds'], pool['total_weight'], len(pool['choices'])), (1, 16, 16))
        self.assertEqual([choice['weight'] for choice in pool['choices']], [1] * 16)


class XiuweiBundleSessions(unittest.TestCase):
    packet = growth_fixture.GrowthBundleSessionTests.packet
    cold = jingwei_fixture.JingweiBundleSessions.cold
    unchanged = jingwei_fixture.JingweiBundleSessions.unchanged
    make_fixture = growth_fixture.GrowthBundleSessionTests.make_fixture

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def enter(self, fixture):
        session, mall = growth_fixture.GrowthBundleSessionTests.enter(self, fixture)
        session.shenbing.wall_clock = lambda: fixture.wall[0]
        return session, mall

    def open_source(self, fixture, session, mall, base, box, flags, batch):
        from gm_core import execute
        mall.store._commit(deepcopy(base))
        mall._restore()
        execute(mall, dict(action='grant', template_id=box, count=1, bound=flags), f'{box * 100 + flags:032x}')
        fixture.mono[0] += 1
        item = next(i for i in mall.store.state.items if i.template_id == box)
        raw = self.use_request(fixture, item, batch)
        before = deepcopy(mall.store.state)
        replies = session.handle_request(0x3E80, raw)
        self.assertEqual(result(replies), 0, fixture.case.events[-2:])
        rule = self.baseline['expected_rules'][str(box)]
        self.assertEqual(totals(mall.store.state), totals(before) - Counter({box: 1})
                         + Counter({g['template_id']: g['count'] for g in rule['grants']}))
        self.assertEqual(mall.store.state.wallets['bound_silver'], before.wallets['bound_silver'] + rule['wallet_grants'][0]['count'])
        for grant in rule['grants']:
            items = [i for i in mall.store.state.items if i.template_id == grant['template_id']]
            self.assertEqual(sum(i.count for i in items), grant['count'])
            self.assertTrue(all(i.flags & 1 and i.expire_time == 0 and i.expire_duration == 0 for i in items))
        return raw

    def use_request(self, fixture, item, batch=0, *, tick=None, actor=None, slot=None, container=2, indices=(), amounts=()):
        if tick is None:
            fixture.tick += 1
            tick = fixture.tick
        return request(tick=tick, slot=item.position if slot is None else slot, actor=fixture.actor if actor is None else actor,
                       batch=batch, container=container, indices=indices, amounts=amounts)

    def assert_rejected(self, replies):
        self.assertTrue(not replies or result(replies) < 0)

    def use_pill(self, fixture, session, mall, *, batch=1, item=None, raw=None):
        fixture.mono[0] += 1
        before = deepcopy(mall.store.state)
        item = item or next(i for i in before.items if i.template_id == PILL)
        raw = raw or self.use_request(fixture, item, batch)
        amount = batch or 1
        expected = deepcopy(before)
        expected.items.remove(item)
        if item.count > amount:
            expected.items.append(replace(item, count=item.count - amount))
        expected.wallets['xiuwei'] = expected.wallets.get('xiuwei', 0) + amount * 10000
        token = 'gift.' + session.gifts.nonce + '.' + sha256(raw).hexdigest()
        offer = Offer(f'use.{PILL}.1.0', PILL, 1, 'points', 0, 1)
        expected.receipts[token] = {'lines': [dict(asdict(offer), quantity=amount)]}
        expected.gift_ready_at = {k: end for k, end in before.gift_ready_at.items() if end > fixture.mono[0]}
        expected.gift_ready_at[PILL] = fixture.mono[0] + 0.05
        replies = session.handle_request(0x3E80, raw)
        self.assertEqual(result(replies), 0, fixture.case.events[-2:])
        self.assertEqual(mall.store.state, expected)
        self.assertIn(build_used(PILL, amount, 1), replies)
        self.assertEqual([struct.unpack_from('>Q', p, 12)[0] for p in replies if int.from_bytes(p[4:8], 'big') == 0xD39],
                         [expected.wallets['xiuwei']])
        saved = mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, expected, saved)
        return raw

    def test_sixteen_source_bind_default_single_flows_and_original_consumers(self):
        fixture, session, mall, base = self.make_fixture()
        cases = 0
        for box in self.baseline['candidate_ids']:
            expected_rule = self.baseline['expected_rules'][str(box)]
            for flags in (0, 1):
                for batch in (0, 1):
                    with self.subTest(box=box, flags=flags, batch=batch):
                        self.open_source(fixture, session, mall, base, box, flags, batch)
                        session, mall = self.cold(fixture, session, mall)
                        pills = next(i for i in mall.store.state.items if i.template_id == PILL)
                        self.assertEqual((pills.count, pills.flags),
                                         (expected_rule['grants'][0]['count'], 1))
                        raw = self.use_pill(fixture, session, mall, batch=pills.count, item=pills)
                        self.assertEqual(mall.store.state.wallets['xiuwei'], pills.count * 10000)
                        # The original first meridian node consumes one point produced by this gift.
                        before = deepcopy(mall.store.state)
                        meridian = self.packet(fixture, 0x458C, struct.pack('>BBBBH', 0, 3, 0, 0, 0))
                        replies = session.handle_request(0x458C, meridian)
                        ack = next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x458D)
                        self.assertEqual(struct.unpack_from('>i', ack, 12)[0], 0)
                        self.assertEqual(mall.store.state.wallets['xiuwei'], before.wallets['xiuwei'] - 1)
                        self.assertEqual(mall.store.state.cultivation['jingmai']['nodes'], [dict(channel=3, position=0, level=1)])
                        if box == GUILD:
                            import jingmai_gems as gems
                            fixture.mono[0] += 1
                            fixture.use(session, mall, 140102)
                            target = before.cultivation['jingmai']['gems'][0]
                            donor, = [g for g in mall.store.state.cultivation['jingmai']['gems'] if g['position'] != target['position']]
                            self.assertTrue(donor['bound'])
                            gem_before = deepcopy(mall.store.state)
                            command = dict(action='gem_upgrade', position=target['position'], gems=[donor['position']], items=[])
                            quote = gems.upgrade_quote(dict(fixture.role, inventory=[asdict(i) for i in gem_before.items]),
                                                       gem_before.cultivation['jingmai'], command, fixture.wall[0])
                            gem_raw = self.packet(fixture, 0x45A7, struct.pack('>4H', target['position'], 1, donor['position'], 0))
                            gem_replies = session.handle_request(0x45A7, gem_raw)
                            gem_ack = next(p for p in gem_replies if int.from_bytes(p[4:8], 'big') == 0x45A8)
                            self.assertEqual(struct.unpack_from('>i', gem_ack, 12)[0], 0)
                            self.assertEqual(mall.store.state.cultivation['jingmai'], quote['progress'])
                            session.gifts.randbelow = lambda n: 0
                            fixture.mono[0] += 1
                            fixture.use(session, mall, 1000725)
                            child, = [i for i in mall.store.state.items if i.template_id == 110602]
                            self.assertEqual((child.count, child.flags), (1, 1))
                            self.assertEqual(self.rules_pool(session.gifts.catalog['items']['1000725']),
                                             self.rules_pool(self.baseline['existing_side_consumers']['1000725']))
                        complete = deepcopy(mall.store.state)
                        complete.items.sort(key=lambda i: i.position)
                        complete.gift_ready_at = {tid: end for tid, end in complete.gift_ready_at.items() if end > fixture.mono[0]}
                        session, mall = self.cold(fixture, session, mall)
                        self.assertEqual(mall.store.state, complete)
                        cases += 1
        self.assertEqual(cases, 16)
        session.close()

    def rules_pool(self, row):
        return row['cached_pools'][0]['groups'][0]

    def test_original_pill_partial_max_selected_guid_cooldown_capacity_and_cold_replay(self):
        from gm_core import execute
        from static.test_phase54_mixed_gender_gift import MixedGenderConsumers
        fixture = MixedGenderConsumers()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        session, mall = self.enter(fixture)
        execute(mall, dict(action='grant', template_id=PILL, count=999, bound=0), '70' * 16)
        original = next(i for i in mall.store.state.items if i.template_id == PILL)
        self.assertEqual(original.count, 999)
        # Preserve all 999 units while splitting the legacy unbound stack; select the second GUID only.
        state = deepcopy(mall.store.state)
        state.items.remove(original)
        first = replace(original, count=400)
        clicked = replace(original, guid=state.next_guid, position=original.position + 2, count=599)
        state.next_guid += 1
        state.items.extend((first, clicked))
        mall.store._commit(state)
        mall._restore()
        for kwargs in (dict(batch=600), dict(batch=1000), dict(container=1), dict(actor=fixture.actor + 1),
                       dict(slot=31), dict(indices=(0,), amounts=(1,))):
            raw = self.use_request(fixture, clicked, **kwargs)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assert_rejected(session.handle_request(0x3E80, raw))
            self.unchanged(mall, before, saved)
        self.use_pill(fixture, session, mall, batch=3, item=clicked)
        self.assertIn(first, mall.store.state.items)
        self.assertIn(replace(clicked, count=596), mall.store.state.items)
        ready_at = mall.store.state.gift_ready_at[PILL]
        fixture.mono[0] = ready_at - 0.001
        too_soon = self.use_request(fixture, first, batch=1)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assert_rejected(session.handle_request(0x3E80, too_soon))
        self.unchanged(mall, before, saved)
        fixture.mono[0] = ready_at
        self.use_pill(fixture, session, mall, batch=1, item=first)
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_original_pill_maximum_999_batch_cold_replay(self):
        from gm_core import execute
        from static.test_phase54_mixed_gender_gift import MixedGenderConsumers
        fixture = MixedGenderConsumers()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        session, mall = self.enter(fixture)
        execute(mall, dict(action='grant', template_id=PILL, count=999, bound=1), '71' * 16)
        item = next(i for i in mall.store.state.items if i.template_id == PILL)
        self.use_pill(fixture, session, mall, batch=999, item=item)
        self.assertEqual(mall.store.state.wallets['xiuwei'], 9990000)
        self.assertFalse(any(i.template_id == PILL for i in mall.store.state.items))
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_original_pill_level_cap_full_bag_and_save_failure_retry(self):
        from gm_core import execute
        from static.test_phase54_mixed_gender_gift import MixedGenderConsumers
        for level, extra in ((9, 0), (10, 0), (160, 0), (160, 1)):
            with self.subTest(level=level, extra=extra):
                fixture = MixedGenderConsumers()
                fixture.setUp()
                self.addCleanup(fixture.doCleanups)
                fixture.role['level'] = level
                session, mall = self.enter(fixture)
                execute(mall, dict(action='grant', template_id=PILL, count=1, bound=1), f'{level + extra + 7000:032x}')
                state = deepcopy(mall.store.state)
                state.wallets['xiuwei'] = 30000000000 - 10000 + extra
                if level == 160 and extra == 0:
                    occupied = {i.position for i in state.items if i.container == 2 and i.position < state.bag_slots}
                    free = [i for i in range(state.bag_slots) if i not in occupied]
                    state.items.extend(NormalItem(2002018, state.next_guid + i, 9999, slot)
                                       for i, slot in enumerate(free))
                    state.next_guid += len(free)
                mall.store._commit(state)
                mall._restore()
                self.assertEqual(session.gifts.role['level'], level)
                if level == 160 and extra == 0:
                    self.assertEqual(sum(i.container == 2 and i.position < mall.store.state.bag_slots
                                         for i in mall.store.state.items), mall.store.state.bag_slots)
                item = next(i for i in mall.store.state.items if i.template_id == PILL)
                raw = self.use_request(fixture, item)
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                if level == 9 or extra:
                    self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
                    self.unchanged(mall, before, saved)
                else:
                    with patch('native_purchase_store.os.replace', side_effect=OSError('phase70 isolated xiuwei save failure')):
                        failed = session.handle_request(0x3E80, raw)
                    self.assertLess(result(failed), 0)
                    self.unchanged(mall, before, saved)
                    self.use_pill(fixture, session, mall, raw=raw)
                    self.assertEqual(mall.store.state.wallets['xiuwei'], 30000000000)
                    self.assertEqual(len(mall.store.state.items), len(before.items) - 1)
                session.close()

    def test_each_source_disk_failure_retry_and_bound_silver_exact_and_overflow(self):
        from gm_core import execute
        for box in self.baseline['candidate_ids']:
            rule = self.baseline['expected_rules'][str(box)]
            maximum = rule['wallet_capacity_checks'][0]['maximum']
            credit = rule['wallet_grants'][0]['count']
            for extra in (0, 1):
                with self.subTest(box=box, extra=extra):
                    fixture, session, mall, base = self.make_fixture()
                    if extra:
                        state = deepcopy(mall.store.state)
                        state.wallets['bound_silver'] = maximum - credit + 1
                        mall.store._commit(state)
                        mall._restore()
                    execute(mall, dict(action='grant', template_id=box, count=1, bound=1), f'{box + extra:032x}')
                    item = next(i for i in mall.store.state.items if i.template_id == box)
                    raw = self.use_request(fixture, item)
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    if extra:
                        self.assert_rejected(session.handle_request(0x3E80, raw))
                        self.unchanged(mall, before, saved)
                    else:
                        with patch('native_purchase_store.os.replace', side_effect=OSError('phase70 isolated source save failure')):
                            self.assert_rejected(session.handle_request(0x3E80, raw))
                        self.unchanged(mall, before, saved)
                        replies = session.handle_request(0x3E80, raw)
                        self.assertEqual(result(replies), 0, fixture.case.events[-2:])
                        self.assertEqual(mall.store.state.wallets['bound_silver'], credit)
                        self.assertFalse(any(i.template_id == box for i in mall.store.state.items))
                        saved = mall.store.path.read_bytes()
                        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                    session.close()

    def test_source_minimum_level_single_batch_and_original_cooldown_boundary(self):
        from gm_core import execute
        for box in self.baseline['candidate_ids']:
            minimum = self.baseline['expected_rules'][str(box)]['min_level']
            with self.subTest(box=box, minimum=minimum):
                fixture, session, mall, _ = self.make_fixture()
                session.close()
                fixture.role['level'] = minimum - 1
                session, mall = self.enter(fixture)
                self.assertEqual(session.gifts.role['level'], minimum - 1)
                execute(mall, dict(action='grant', template_id=box, count=2, bound=1), f'{box + 200000:032x}')
                item = next(i for i in mall.store.state.items if i.template_id == box)
                oversized = self.use_request(fixture, item, batch=2)
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                self.assert_rejected(session.handle_request(0x3E80, oversized))
                self.unchanged(mall, before, saved)
                fixture.role['level'] = minimum
                session.close()
                session, mall = self.enter(fixture)
                self.assertEqual(session.gifts.role['level'], minimum)
                item = next(i for i in mall.store.state.items if i.template_id == box)
                raw = self.use_request(fixture, item)
                self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
                ready_at = mall.store.state.gift_ready_at[box]
                fixture.mono[0] = ready_at - 0.001
                item = next(i for i in mall.store.state.items if i.template_id == box)
                early = self.use_request(fixture, item)
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                self.assert_rejected(session.handle_request(0x3E80, early))
                self.unchanged(mall, before, saved)
                fixture.mono[0] = ready_at
                item = next(i for i in mall.store.state.items if i.template_id == box)
                boundary = self.use_request(fixture, item)
                self.assertEqual(result(session.handle_request(0x3E80, boundary)), 0)
                self.assertFalse(any(i.template_id == box for i in mall.store.state.items))
                complete = deepcopy(mall.store.state)
                complete.items.sort(key=lambda i: i.position)
                session, mall = self.cold(fixture, session, mall)
                self.assertEqual(mall.store.state, complete)
                session.close()

    def test_guild_source_bag_capacity_rejects_atomically_then_opens_at_exact_slots(self):
        from gm_core import execute
        from native_items import NormalItem
        fixture, session, mall, _ = self.make_fixture()
        execute(mall, dict(action='grant', template_id=GUILD, count=1, bound=1), '72' * 16)
        state = deepcopy(mall.store.state)
        occupied = {i.position for i in state.items if i.container == 2 and i.position < state.bag_slots}
        free = [slot for slot in range(state.bag_slots) if slot not in occupied]
        fillers = [NormalItem(2002018, state.next_guid + index, 9999, slot)
                   for index, slot in enumerate(free[:-1])]
        state.items.extend(fillers)
        state.next_guid += len(fillers)
        mall.store._commit(state)
        mall._restore()
        source = next(i for i in mall.store.state.items if i.template_id == GUILD)
        raw = self.use_request(fixture, source)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assert_rejected(session.handle_request(0x3E80, raw))
        self.unchanged(mall, before, saved)
        state = deepcopy(mall.store.state)
        state.items.remove(fillers[-1])
        mall.store._commit(state)
        mall._restore()
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0, fixture.case.events[-2:])
        self.assertFalse(any(i.template_id == GUILD for i in mall.store.state.items))
        expected = {g['template_id']: g['count'] for g in self.baseline['expected_rules'][str(GUILD)]['grants']}
        for tid, count in expected.items():
            self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == tid), count)
        session.close()


if __name__ == '__main__':
    unittest.main()
