"""两种原自选礼包的真实消费、钱包和回执；角色数据仅系统Temp。"""
from collections import Counter
from copy import copy, deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from achievement_events import record_changes
from gift_catalog import load_catalog
from jingmai_protocol import build_xiuwei_sync
from money_protocol import build_money_sync
from native_gifts import Gifts
from native_items import NormalItem, build_used
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer, PurchaseError, PurchaseStore
from static import test_phase114_batch as common
from static import test_phase142_batch as sessions
from static import test_phase54_mixed_gender_gift as mixed
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
ORACLE = OUT / 'phase206_shared_batch_20261205/candidate/static/gifts/select_bound_silver_resources_20261205.json'
ORACLE_SHA = '3a827ace6c84276a355899f22f7e1c876c4556fdd1643b493a5d397fbb3ec7fa'
ACTOR = 281475032260659
CAP = 500000000000
SOURCES = (2460139, 3000384)
MAX_BATCH = {2460139: 999, 3000384: 99}


class ChoiceChecks:
    setUp = common.BatchRules.setUp

    @classmethod
    def setUpClass(cls):
        raw = ORACLE.read_bytes()
        if sha256(raw).hexdigest() != ORACLE_SHA:
            raise AssertionError('phase206 frozen CommonReward oracle changed')
        cls.original = json.loads(raw)
        cls.original_rewards = cls.original['resources']['rewards']
        # 原CommonReward字段是期望来源；不调用select编译器生成oracle。
        known = {
            1803490: ([1000929], [1], [1], [], []),
            1803491: ([], [], [], [1], [2500000]),
            1803492: ([150020], [3], [1], [], []),
            1803493: ([180901], [40], [1], [], []),
            1902344: ([], [], [], [1], [100]),
            1902345: ([3330203], [1], [1], [], []),
        }
        for rid, values in known.items():
            row = cls.original_rewards[str(rid)]
            if tuple(row[k] for k in ('item_ids', 'item_counts', 'item_bind', 'money_types', 'money_counts')) != values:
                raise AssertionError(('original CommonReward fields changed', rid))
            if struct.unpack_from('<I', bytes.fromhex(row['raw_hex']))[0] != rid:
                raise AssertionError(('original CommonReward identity changed', rid))
            if any(row[k] for k in ('title_ids', 'achievement_ids', 'force_ids', 'force_points',
                                    'score_types', 'score_counts', 'friendly_value', 'friendly_op_type',
                                    'friendly_op_id', 'xiuwei', 'tongxin_exp', 'mentor_points', 'need_notify')):
                raise AssertionError(('unexpected original additional reward', rid))
        cls.rules = load_catalog()
        cls.mall_catalog = MallCatalog()

    def options(self, tid):
        return self.original['source_rows'][str(tid)]['use_rewards']

    def seed(self, mall, tid, *, flags=0, count=1, silver=None, free=None):
        draft = deepcopy(mall.store.state)
        draft.items = []
        if silver is not None:
            draft.wallets['bound_silver'] = silver
        guids = mall.store.inventory_guids(draft)
        guid = mall.store.allocate_guid(draft, guids)
        source = NormalItem(tid, guid, count, 7, flags=flags)
        draft.items.append(source)
        if free is not None:
            for slot in range(draft.bag_slots):
                if slot in {7, *free}:
                    continue
                guids = mall.store.inventory_guids(draft)
                guid = mall.store.allocate_guid(draft, guids)
                draft.items.append(NormalItem(2002018, guid, 9999, slot))
        mall.store._commit(draft)
        mall._restore()
        return source

    def expected(self, mall, gifts, source, raw, allocations):
        before = mall.store.state
        draft = deepcopy(before)
        batch = sum(n for _, n in allocations)
        draft.items.remove(source)
        if source.count > batch:
            draft.items.append(replace(source, count=source.count - batch))
        policy = self.original['resources']['item_policies'][str(source.template_id)]
        source_bound = int(bool(source.flags & 1) or policy['binding'] in (1, 2))
        entries = []
        line_index = 0
        for index, quantity in allocations:
            if not quantity:
                continue
            reward = self.original_rewards[str(self.options(source.template_id)[index])]
            for tid, count, bound in zip(reward['item_ids'], reward['item_counts'], reward['item_bind']):
                binding = self.original['resources']['item_policies'][str(tid)]['binding']
                offer = Offer(f'use.{source.template_id}.{source_bound}.{line_index}',
                              tid, count, 'points', 0, int(bool(bound) or binding == 2))
                mall.store._deliver(draft, offer, quantity)
                entries.append(dict(asdict(offer), quantity=quantity))
                line_index += 1
            for money_type, count in zip(reward['money_types'], reward['money_counts']):
                self.assertEqual(money_type, 1)
                draft.wallets['bound_silver'] = draft.wallets.get('bound_silver', 0) + count * quantity
        marker = dict(asdict(Offer(f'use.{source.template_id}.{source_bound}.0',
                                  source.template_id, 1, 'points', 0, source_bound)), quantity=batch)
        draft.receipts[gifts._request_token(raw)] = dict(lines=entries or [marker])
        draft.gift_ready_at = {tid: end for tid, end in draft.gift_ready_at.items() if end > gifts.clock()}
        draft.gift_ready_at[source.template_id] = gifts.clock() + .5
        record_changes(before, draft, mall.store)
        return draft

    def live(self, mall):
        effect = mall.items.bag.effect_handler
        return deepcopy((mall.items.bag.items, effect.powers, effect.ready_at, mall._restored_items))

    def same(self, mall, before, saved, live=None):
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        if live is not None:
            self.assertEqual(self.live(mall), live)

    def money_template(self, mall):
        mall.money_template = build_money_sync(
            mall.actor, range(1000, 1038), negative=range(38),
            weekly=[(i, i + 1, i + 2, i + 3, i + 4, i + 5) for i in range(38)],
            accumulated=[(i, i + 6, 0, i + 7, 0) for i in range(38)])

    def money(self, packets, before_wire, credit=0, *, required=True):
        expected = bytearray(before_wire)
        balance = struct.unpack_from('>Q', expected, 28)[0]
        struct.pack_into('>Q', expected, 28, balance + credit)
        frames = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x6CD]
        if required:
            self.assertTrue(frames, 'missing original 0x6CD wallet snapshot')
        for frame in frames:
            self.assertEqual(frame, bytes(expected))

    def acquired(self, before, after, source, allocations):
        expected = Counter()
        for index, quantity in allocations:
            reward = self.original_rewards[str(self.options(source.template_id)[index])]
            expected.update({tid: count * quantity for tid, count in zip(reward['item_ids'], reward['item_counts'])})
        actual = Counter()
        prior = Counter()
        for item in before.items:
            if item.template_id != source.template_id:
                prior[item.template_id] += item.count
        for item in after.items:
            if item.template_id != source.template_id:
                actual[item.template_id] += item.count
                if item.template_id in expected:
                    self.assertIs(type(item), NormalItem)
                    self.assertEqual((item.flags, item.expire_time, item.expire_duration), (1, 0, 0))
        self.assertEqual(actual, prior + expected)


class BatchRules(ChoiceChecks, unittest.TestCase):
    def mall(self, label='choices', *, level=200):
        effect = NS(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=lambda: self.mono[0])
        owner = NS(actor=ACTOR, save_path=self.root / (label + '.json'),
                   bag=NS(items={}, effect_handler=effect), transfers=NS(stack_limits={}))
        with patch('native_mall.PurchaseStore', side_effect=lambda *a, **kw: PurchaseStore(
                *a, **(kw | dict(wall_clock=lambda: self.wall[0], mono_clock=lambda: self.mono[0])))):
            mall = Mall(owner, 'phase208', lambda *a, **kw: None, catalog=self.mall_catalog)
        role = dict(actor_id=ACTOR, career=5, level=level, model=struct.pack('>I', 0).hex())
        gifts = Gifts(mall, role, 'phase208', lambda e, **kw: self.events.append((e, kw)),
                      catalog=self.rules, clock=lambda: self.mono[0])
        mall.persist()
        return mall, gifts, role

    def test_all6_options_two_flags_three_batches_full_store_atomic_retry_hot_cold(self):
        m, g, _ = self.mall()
        cases = 0
        for tid in SOURCES:
            for index in range(len(self.options(tid))):
                for flags in (0, 1):
                    for batch in (0, 1, MAX_BATCH[tid]):
                        with self.subTest(tid=tid, index=index, flags=flags, batch=batch):
                            self.mono[0] += 1
                            quantity = batch or 1
                            source = self.seed(m, tid, flags=flags, count=quantity + 1, silver=0)
                            self.money_template(m)
                            before, saved, live = deepcopy(m.store.state), m.store.path.read_bytes(), self.live(m)
                            raw = request(tick=208000 + cases, actor=m.actor, batch=batch,
                                          indices=(index,), amounts=(quantity,))
                            want = self.expected(m, g, source, raw, [(index, quantity)])
                            credit = want.wallets.get('bound_silver', 0) - before.wallets.get('bound_silver', 0)
                            wire = m.money()
                            with patch.object(g, 'randbelow', side_effect=AssertionError('self-choice drew RNG')):
                                with patch.object(m.store, '_commit', side_effect=PurchaseError('phase208 store rejected')) as fail:
                                    self.assertLess(result(g.handle_request(0x3E80, raw)), 0)
                                self.assertTrue(fail.called)
                                self.same(m, before, saved, live)
                                opened = sum(e == 'gift_opened' for e, _ in self.events)
                                with patch('native_purchase_store.os.replace', side_effect=OSError('phase208 disk failure')) as fail:
                                    self.assertLess(result(g.handle_request(0x3E80, raw)), 0)
                                self.assertTrue(fail.called)
                                self.same(m, before, saved, live)
                                self.assertEqual(sum(e == 'gift_opened' for e, _ in self.events), opened)
                                packets = g.handle_request(0x3E80, raw)
                                self.assertEqual(result(packets), 0, self.events[-3:])
                            self.assertEqual(m.store.state, want)
                            self.assertIn(build_used(tid, quantity, 1), packets)
                            self.acquired(before, want, source, [(index, quantity)])
                            self.money(packets, wire, credit, required=bool(credit))
                            saved = m.store.path.read_bytes()
                            self.money(replay := g.handle_request(0x3E80, raw), m.money())
                            self.assertEqual(result(replay), 0)
                            self.same(m, want, saved)
                            cold, handler, _ = self.mall()
                            cold_want = deepcopy(want)
                            cold_want.items.sort(key=lambda item: item.position)
                            self.assertEqual(cold.store.state, cold_want)
                            self.assertEqual(result(replay := handler.handle_request(0x3E80, raw)), 0)
                            self.money(replay, cold.money())
                            self.same(cold, cold_want, saved)
                            cases += 1
        self.assertEqual(cases, 36)
        print('PHASE208_MALL_OPTIONS_ATOMIC_HOT_COLD', cases)

    def test_selected_wallet_exact_capacity_over_one_and_items_at_full_wallet(self):
        m, g, _ = self.mall('wallet-capacity')
        checks = 0
        for tid in SOURCES:
            for index, rid in enumerate(self.options(tid)):
                row = self.original_rewards[str(rid)]
                for flags in (0, 1):
                    for batch in (0, 1, MAX_BATCH[tid]):
                        quantity = batch or 1
                        credit = sum(row['money_counts']) * quantity
                        for extra in ((0, 1) if credit else (0,)):
                            self.mono[0] += 1
                            source = self.seed(m, tid, flags=flags, count=quantity + 1, silver=CAP - credit + extra)
                            before, saved, live = deepcopy(m.store.state), m.store.path.read_bytes(), self.live(m)
                            raw = request(tick=210000 + checks, actor=m.actor, batch=batch, indices=(index,), amounts=(quantity,))
                            want = self.expected(m, g, source, raw, [(index, quantity)])
                            packets = g.handle_request(0x3E80, raw)
                            if extra:
                                self.assertLess(result(packets), 0)
                                self.same(m, before, saved, live)
                            else:
                                self.assertEqual(result(packets), 0, (tid, index, flags, batch))
                                self.assertEqual(m.store.state, want)
                                self.assertEqual(m.store.state.wallets['bound_silver'], CAP)
                            checks += 1
        self.assertEqual(checks, 48)
        print('PHASE208_SELECTED_WALLET_CAPACITY_AND_FULL_WALLET_ITEMS', checks)

    def test_all4_item_options_exact_slots_and_one_less_with_source_remaining(self):
        m, g, _ = self.mall('bag-capacity')
        checks = 0
        for tid in SOURCES:
            for index, rid in enumerate(self.options(tid)):
                row = self.original_rewards[str(rid)]
                if not row['item_ids']:
                    continue
                for flags in (0, 1):
                    for batch in (0, 1, MAX_BATCH[tid]):
                        quantity = batch or 1
                        slots = sum((count * quantity + 9998) // 9999 for count in row['item_counts'])
                        for free_count in (slots - 1, slots):
                            self.mono[0] += 1
                            free = [slot for slot in range(32) if slot != 7][:free_count]
                            source = self.seed(m, tid, flags=flags, count=quantity + 1, silver=CAP, free=free)
                            before, saved, live = deepcopy(m.store.state), m.store.path.read_bytes(), self.live(m)
                            raw = request(tick=220000 + checks, actor=m.actor, batch=batch, indices=(index,), amounts=(quantity,))
                            packets = g.handle_request(0x3E80, raw)
                            if free_count < slots:
                                self.assertLess(result(packets), 0)
                                self.same(m, before, saved, live)
                            else:
                                self.assertEqual(result(packets), 0)
                                self.assertEqual(next(i for i in m.store.state.items if i.guid == source.guid).count, 1)
                                self.acquired(before, m.store.state, source, [(index, quantity)])
                                self.assertEqual(m.store.state.wallets, before.wallets)
                            checks += 1
        self.assertEqual(checks, 48)
        print('PHASE208_REAL_ITEM_BAG_BOUNDARIES', checks)

    def test_original_selection_allocation_level_batch_cooldown_and_choose2_guards(self):
        m, g, role = self.mall('guards')
        checks = 0
        for tid in SOURCES:
            invalid = [dict(indices=(), amounts=()), dict(indices=(len(self.options(tid)),)),
                       dict(indices=(0, 0), amounts=(1, 0)), dict(indices=(0, 1), amounts=(1, 1)),
                       dict(indices=(0, 1), amounts=(0, 0)), dict(indices=(0,), amounts=(2,)),
                       dict(reward=1), dict(batch=MAX_BATCH[tid] + 1, amounts=(MAX_BATCH[tid] + 1,)),
                       dict(action=7), dict(action=8)]
            for changes in invalid:
                self.mono[0] += 1
                self.seed(m, tid, count=MAX_BATCH[tid] + 2)
                before, saved, live = deepcopy(m.store.state), m.store.path.read_bytes(), self.live(m)
                raw = request(**(dict(tick=230000 + checks, actor=m.actor) | changes))
                self.assertLess(result(g.handle_request(0x3E80, raw)), 0, (tid, changes))
                self.same(m, before, saved, live)
                checks += 1
            self.mono[0] += 1
            self.seed(m, tid, count=1)
            before, saved = deepcopy(m.store.state), m.store.path.read_bytes()
            self.assertLess(result(g.handle_request(0x3E80, request(actor=m.actor, batch=2, amounts=(2,)))), 0)
            self.same(m, before, saved)
            role['level'] = 0
            self.assertLess(result(g.handle_request(0x3E80, request(actor=m.actor))), 0)
            self.same(m, before, saved)
            role['level'] = 1
            self.assertEqual(result(g.handle_request(0x3E80, request(tick=240000 + tid, actor=m.actor))), 0)
            self.mono[0] += 1
            self.seed(m, tid, count=2)
            start = self.mono[0]
            self.assertEqual(result(g.handle_request(0x3E80, request(tick=250000 + tid, actor=m.actor))), 0)
            before, saved, live = deepcopy(m.store.state), m.store.path.read_bytes(), self.live(m)
            raw = request(tick=260000 + tid, actor=m.actor)
            self.mono[0] = start + .5 - .000001
            self.assertLess(result(g.handle_request(0x3E80, raw)), 0)
            self.same(m, before, saved, live)
            self.mono[0] = start + .5
            self.assertEqual(result(g.handle_request(0x3E80, raw)), 0)
            self.mono[0] += 1
            self.seed(m, tid)
            before, saved = deepcopy(m.store.state), m.store.path.read_bytes()
            self.assertIsNone(g.handle_request(0x3E80, request(actor=m.actor, container=1)))
            self.same(m, before, saved)
            with self.assertRaisesRegex(ValueError, 'foreign gift'):
                g.handle_request(0x3E80, request(actor=m.actor + 1))
            with self.assertRaises(ValueError):
                g.handle_request(0x3E80, request(actor=m.actor, indices=tuple(range(21)), amounts=(1,) + (0,) * 20))
            targeted = bytearray(request(actor=m.actor));targeted[33] = 1
            self.assertLess(result(g.handle_request(0x3E80, bytes(targeted))), 0)
            self.same(m, before, saved)
        self.mono[0] += 1
        self.seed(m, 1801151)
        before, saved = deepcopy(m.store.state), m.store.path.read_bytes()
        self.assertNotIn('1801151', self.rules['items'])
        self.assertLess(result(g.handle_request(0x3E80, request(actor=m.actor, indices=(0, 1), amounts=(1, 1)))), 0)
        self.same(m, before, saved)
        self.assertEqual(checks, 20)

    def test_mixed_allocations_zero_placeholders_atomic_receipt_and_current_wallet_replay(self):
        m, g, _ = self.mall('mixed')
        plans = [(2460139, [(0, 1), (1, 1), (2, 0), (3, 0)]),
                 (2460139, [(3, 10), (1, 200), (0, 789), (2, 0)]),
                 (3000384, [(1, 1), (0, 1)]),
                 (3000384, [(1, 49), (0, 50)])]
        checks = 0
        for tid, allocations in plans:
            for flags in (0, 1):
                self.mono[0] += 1
                quantity = sum(n for _, n in allocations)
                source = self.seed(m, tid, count=quantity, flags=flags, silver=123)
                raw = request(tick=270000 + checks, actor=m.actor, batch=quantity,
                              indices=tuple(i for i, _ in allocations), amounts=tuple(n for _, n in allocations))
                before, saved = deepcopy(m.store.state), m.store.path.read_bytes()
                want = self.expected(m, g, source, raw, allocations)
                wire = m.money()
                credit = want.wallets['bound_silver'] - before.wallets['bound_silver']
                with patch('native_purchase_store.os.replace', side_effect=OSError('phase208 mixed atomic')):
                    self.assertLess(result(g.handle_request(0x3E80, raw)), 0)
                self.same(m, before, saved)
                self.assertEqual(result(packets := g.handle_request(0x3E80, raw)), 0)
                self.assertEqual(m.store.state, want)
                self.acquired(before, want, source, allocations)
                self.money(packets, wire, credit)
                self.assertEqual(set(want.receipts) - set(before.receipts), {g._request_token(raw)})
                # 后续余额改变后，旧回执只同步当前绝对值，不能再次发奖励。
                changed = deepcopy(m.store.state);changed.wallets['bound_silver'] += 7
                m.store._commit(changed);m._restore()
                saved = m.store.path.read_bytes()
                self.assertEqual(result(packets := g.handle_request(0x3E80, raw)), 0)
                self.money(packets, m.money())
                self.same(m, changed, saved)
                checks += 1
        self.assertEqual(checks, 8)


class BatchSessions(ChoiceChecks, unittest.TestCase):
    enter = sessions.BatchSessions.enter
    cold = sessions.BatchSessions.cold

    def fixture(self, *, level=200):
        fixture = mixed.MixedGenderConsumers()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.role['level'] = level
        return fixture

    def receipt(self, session, mall, nonce, raw):
        before, saved, live = deepcopy(mall.store.state), mall.store.path.read_bytes(), self.live(mall)
        handler = copy(session.gifts)
        handler.nonce = nonce
        with patch.object(handler, 'randbelow', side_effect=AssertionError('durable receipt drew RNG')):
            self.assertEqual(result(packets := handler.handle_request(0x3E80, raw)), 0)
        self.money(packets, mall.money())
        self.same(mall, before, saved, live)

    def test_all6_options_two_flags_three_batches_real_session_disk_retry_hot_and_cold(self):
        f = self.fixture()
        s, m = self.enter(f)
        cases = 0
        try:
            for tid in SOURCES:
                for index in range(len(self.options(tid))):
                    for flags in (0, 1):
                        for batch in (0, 1, MAX_BATCH[tid]):
                            with self.subTest(tid=tid, index=index, flags=flags, batch=batch):
                                f.mono[0] += 1;f.wall[0] += 1
                                quantity = batch or 1
                                source = self.seed(m, tid, count=quantity + 1, flags=flags)
                                self.money_template(m)
                                f.tick += 1
                                raw = request(tick=f.tick, slot=source.position, actor=f.actor, batch=batch,
                                              indices=(index,), amounts=(quantity,))
                                before, saved, live = deepcopy(m.store.state), m.store.path.read_bytes(), self.live(m)
                                want = self.expected(m, s.gifts, source, raw, [(index, quantity)])
                                credit = want.wallets.get('bound_silver', 0) - before.wallets.get('bound_silver', 0)
                                wire = m.money()
                                nonce = s.gifts.nonce
                                with patch.object(s.gifts, 'randbelow', side_effect=AssertionError('real self-choice drew RNG')):
                                    with patch('native_purchase_store.os.replace', side_effect=OSError('phase208 real session save')) as fail:
                                        self.assertLess(result(s.handle_request(0x3E80, raw)), 0)
                                    self.assertTrue(fail.called)
                                    self.same(m, before, saved, live)
                                    self.assertEqual(result(packets := s.handle_request(0x3E80, raw)), 0, f.case.events[-3:])
                                self.assertEqual(m.store.state, want)
                                self.assertIn(build_used(tid, quantity, 1), packets)
                                self.acquired(before, want, source, [(index, quantity)])
                                self.money(packets, wire, credit, required=bool(credit))
                                saved = m.store.path.read_bytes()
                                self.assertEqual(result(packets := s.handle_request(0x3E80, raw)), 0)
                                self.money(packets, m.money())
                                self.same(m, want, saved)
                                s, m = self.cold(f, s, m)
                                # cold helper允许真实login计时；只对冷登后的重放要求全State/字节不变。
                                self.assertEqual(m.store.state.items, sorted(want.items, key=lambda i: i.position))
                                self.assertEqual(m.store.state.wallets, want.wallets)
                                self.assertEqual(m.store.state.receipts, want.receipts)
                                self.receipt(s, m, nonce, raw)
                                cases += 1
        finally:
            s.close()
        self.assertEqual(cases, 36)
        print('PHASE208_REAL_SESSION_OPTIONS_AND_COLD', cases)

    def test_real_session_capacity_level_cooldown_invalid_allocation_and_choose2(self):
        f = self.fixture(level=1)
        s, m = self.enter(f)
        checks = 0
        try:
            for tid, index, amount in ((2460139, 1, 2500000), (3000384, 0, 100)):
                for extra in (1, 0):
                    f.mono[0] += 1;f.wall[0] += 1
                    source = self.seed(m, tid, count=2, silver=CAP - amount + extra)
                    f.tick += 1
                    raw = request(tick=f.tick, actor=f.actor, slot=source.position, indices=(index,))
                    before, saved, live = deepcopy(m.store.state), m.store.path.read_bytes(), self.live(m)
                    packets = s.handle_request(0x3E80, raw)
                    if extra:
                        self.assertLess(result(packets), 0)
                        self.same(m, before, saved, live)
                    else:
                        self.assertEqual(result(packets), 0)
                        self.assertEqual(m.store.state.wallets['bound_silver'], CAP)
                    checks += 1
                f.mono[0] += 1;f.wall[0] += 1
                self.seed(m, tid, count=2, silver=0)
                start = f.mono[0]
                f.tick += 1
                raw = request(tick=f.tick, actor=f.actor, indices=(index,))
                self.assertEqual(result(s.handle_request(0x3E80, raw)), 0)
                f.tick += 1
                again = request(tick=f.tick, actor=f.actor, indices=(index,))
                before, saved, live = deepcopy(m.store.state), m.store.path.read_bytes(), self.live(m)
                f.mono[0] = start + .5 - .000001
                self.assertLess(result(s.handle_request(0x3E80, again)), 0)
                self.same(m, before, saved, live)
                f.mono[0] = start + .5
                self.assertEqual(result(s.handle_request(0x3E80, again)), 0)
                f.mono[0] += 1
                self.seed(m, tid, count=2)
                for args in (dict(indices=(0, 0), amounts=(1, 0)),
                             dict(indices=(0, 1), amounts=(1, 1)), dict(action=7)):
                    f.tick += 1
                    before, saved, live = deepcopy(m.store.state), m.store.path.read_bytes(), self.live(m)
                    self.assertLess(result(s.handle_request(0x3E80, request(tick=f.tick, actor=f.actor, **args))), 0)
                    self.same(m, before, saved, live)
            self.seed(m, 1801151)
            before, saved = deepcopy(m.store.state), m.store.path.read_bytes()
            f.tick += 1
            self.assertLess(result(s.handle_request(0x3E80, request(tick=f.tick, actor=f.actor, indices=(0, 1), amounts=(1, 1)))), 0)
            self.same(m, before, saved)
        finally:
            s.close()
        self.assertEqual(checks, 4)

    def test_real_selected_child_gifts_complete_wallet_xiuwei_retry_receipts_and_cold(self):
        f = self.fixture()
        s, m = self.enter(f)
        cases = 0
        try:
            for index, child_tid, currency, credit, cooldown in ((0, 1000929, 'bound_silver', 1000000, 200),
                                                                 (2, 150020, 'xiuwei', 100000, 50)):
                for flags in (0, 1):
                    f.mono[0] += 1;f.wall[0] += 1
                    source = self.seed(m, 2460139, flags=flags, silver=0)
                    f.tick += 1
                    opening = request(tick=f.tick, actor=f.actor, slot=source.position, indices=(index,))
                    nonce = s.gifts.nonce
                    self.assertEqual(result(s.handle_request(0x3E80, opening)), 0)
                    child, = [i for i in m.store.state.items if i.template_id == child_tid]
                    self.assertEqual((child.flags, child.expire_time, child.expire_duration), (1, 0, 0))
                    f.tick += 1
                    raw = request(tick=f.tick, actor=f.actor, slot=child.position, indices=(), amounts=())
                    before, saved, live = deepcopy(m.store.state), m.store.path.read_bytes(), self.live(m)
                    wallet = [dict(currency=currency, count=credit)]
                    want = common.expected_gift(m, s.gifts, dict(binding=2, cooldown_ms=cooldown), child, raw, 1, [], wallet)
                    wire = m.money()
                    with patch('native_purchase_store.os.replace', side_effect=OSError('phase208 child save')) as fail:
                        self.assertLess(result(s.handle_request(0x3E80, raw)), 0)
                    self.assertTrue(fail.called)
                    self.same(m, before, saved, live)
                    self.assertEqual(result(packets := s.handle_request(0x3E80, raw)), 0, f.case.events[-3:])
                    self.assertEqual(m.store.state, want)
                    if currency == 'xiuwei':
                        self.assertIn(build_xiuwei_sync(want.wallets['xiuwei']), packets)
                    self.money(packets, wire, credit if currency == 'bound_silver' else 0)
                    self.assertEqual(want.wallets.get(currency, 0) - before.wallets.get(currency, 0), credit)
                    saved = m.store.path.read_bytes()
                    self.assertEqual(result(s.handle_request(0x3E80, raw)), 0)
                    self.same(m, want, saved)
                    s, m = self.cold(f, s, m)
                    self.receipt(s, m, nonce, opening)
                    self.receipt(s, m, nonce, raw)
                    self.assertEqual(m.store.state.wallets, want.wallets)
                    self.assertEqual(m.store.state.receipts, want.receipts)
                    cases += 1
        finally:
            s.close()
        self.assertEqual(cases, 4)
        print('PHASE208_REAL_SELECTED_CHILD_CONSUMERS', cases)


if __name__ == '__main__':
    unittest.main()
