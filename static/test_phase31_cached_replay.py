"""Phase31三源精确回执、独立组结果持久化及提交冲突后的同请求重试。"""
from collections import Counter
import copy
from dataclasses import replace
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gift_catalog import load_catalog
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from static.test_native_select_gifts import request


ACTOR = 281475032260659
NONCE = 'phase31-cached-replay'
CALLBACK = 317
SOURCES = {1801200: (9980, 0), 1001234: (30074, 200), 2490380: (9883, 200)}
BONUS = 1082001


class Phase31CachedReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.rules = load_catalog()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now = 100.
        self.events = []

    def attach(self, source, name, *, count=1, flags=0, cold=False):
        self.assertTrue(str(source) in self.rules['items'], f'{source}尚未接入最终目录')
        rule = self.rules['items'][str(source)]
        self.assertEqual((rule['mode'], rule['batch_max'], rule['cooldown_ms']),
                         ('native_cached_random', 1, SOURCES[source][1]))
        self.assertEqual(rule['cached_pools'][0]['pool_id'], SOURCES[source][0])
        initial = {} if cold else {(2, 7): NormalItem(source, 5, count, 7, flags=flags)}
        effect = NS(powers={0: (280, 280), 1: (500, 500)},
                    ready_at={}, clock=lambda: self.now)
        owner = NS(actor=ACTOR, save_path=self.root / f'{name}.json',
                   bag=NS(items=initial, effect_handler=effect),
                   transfers=NS(stack_limits={}))
        role = dict(actor_id=ACTOR, career=5, level=140, model='00000001')
        emit = lambda event, **details: self.events.append((event, details))

        def store(*args, **kwargs):
            return PurchaseStore(*args, wall_clock=lambda: 1795838400., **kwargs)

        with patch('native_mall.PurchaseStore', side_effect=store):
            mall = Mall(owner, NONCE, emit, catalog=self.catalog, role=role)
        gifts = Gifts(mall, role, NONCE, emit, catalog=self.rules, clock=lambda: self.now)
        if not cold:
            mall.store._commit(copy.deepcopy(mall.store.state))
        return mall, gifts

    def draw_fixture(self, source, *, last=False, bonus=False):
        rule = self.rules['items'][str(source)]
        pool, = rule['cached_pools']
        base = pool['groups'][0]
        choice = base['choices'][-1 if last else 0]
        tickets = [base['total_weight'] - 1 if last else 0]
        calls = [call(base['total_weight'])]
        grants = [*rule['grants'], *choice['grants']]
        if source == 2490380:
            self.assertEqual(len(pool['groups']), 2)
            independent = pool['groups'][1]
            self.assertEqual(independent['probability'],
                             dict(numerator=13421773, denominator=134217728))
            probability = independent['probability']
            # 恰好位于原float精确分数两侧，不用近似百分比代替资源阈值。
            tickets.append(probability['numerator'] - 1 if bonus else probability['numerator'])
            calls.append(call(probability['denominator']))
            if bonus:
                tickets.append(0)
                calls.append(call(independent['total_weight']))
                extra, = independent['choices']
                self.assertEqual([(g['template_id'], g['count']) for g in extra['grants']],
                                 [(BONUS, 50)])
                grants.extend(extra['grants'])
        else:
            self.assertEqual(len(pool['groups']), 1)
        return Mock(side_effect=tickets), calls, grants

    def assert_success_wire(self, packets, mall, source):
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in packets],
                         [0x6f5, 0x3e82, 0x3e84, 0x3e81])
        for packet in packets:
            length, mid, mirror = struct.unpack_from('>III', packet)
            self.assertEqual((length, mirror), (len(packet), mid))
        self.assertEqual(packets[-2][12:], struct.pack('>iiB', source, 1, 1))
        self.assertEqual(packets[-1][12:], struct.pack('>BiIi', 3, 0, source, CALLBACK))
        packet = packets[1]
        quiet, count = struct.unpack_from('>BI', packet, 12)
        self.assertEqual(quiet, 1)
        offset, occupied, cleared = 17, {}, set()
        for _ in range(count):
            position, container = struct.unpack_from('>HB', packet, offset)
            offset += 3
            key = container, position
            self.assertNotIn(key, occupied)
            self.assertNotIn(key, cleared)
            if packet[offset] == 0:
                self.assertEqual(packet[offset:offset + 40], bytes(40))
                cleared.add(key)
                offset += 40
                continue
            self.assertEqual(packet[offset], 2)
            common = struct.unpack_from('>BBIQIIBBiHiiB', packet, offset)
            offset += 39
            amount, subtype, creator, param, extra, reserved, fish = struct.unpack_from('>HBQiBii', packet, offset)
            offset += 24
            self.assertEqual((subtype, creator, param, extra, reserved), (0, 0, 0, 0, 0))
            occupied[key] = (common[2], common[3], amount, common[1],
                             common[4], common[5], subtype, common[9], fish)
        self.assertEqual(offset, len(packet))
        expected = {(item.container, item.position):
                    (item.template_id, item.guid, item.count, item.flags,
                     item.expire_time, item.expire_duration, item.subtype,
                     item.use_count, item.fish_weight) for item in mall.store.state.items}
        self.assertEqual(occupied, expected)
        self.assertEqual(mall.items.bag.items,
                         {(item.container, item.position): item for item in mall.store.state.items})

    def assert_rejected(self, packets, source, *, callback=CALLBACK):
        self.assertEqual(len(packets), 1)
        self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), 0x3e81)
        self.assertEqual(packets[0][12:], struct.pack('>BiIi', 3, -120008, source, callback))

    def assert_committed_result(self, mall, gifts, source, exact, packets, grants, *, remaining=0, flags=0):
        self.assert_success_wire(packets, mall, source)
        expected = Counter()
        for grant in grants:
            self.assertIs(grant['bound'], True)
            expected[grant['template_id'], 1] += grant['count']
        if remaining:
            expected[source, flags] += remaining
        actual = Counter()
        for item in mall.store.state.items:
            actual[item.template_id, item.flags] += item.count
        self.assertEqual(actual, expected)
        token = gifts._request_token(exact)
        self.assertEqual(set(mall.store.state.receipts), {token})
        lines = mall.store._receipt_lines(mall.store.state.receipts[token])
        self.assertEqual([(line['template_id'], line['pack_count'], line['quantity'], line['flags'])
                          for line in lines],
                         [(g['template_id'], g['count'], 1, 1) for g in grants])
        self.assertEqual([line['product_id'] for line in lines],
                         [f'use.{source}.1.{i}' for i in range(len(grants))])
        saved = json.loads(mall.store.path.read_bytes())
        self.assertEqual(saved['receipts'], mall.store.state.receipts)
        self.assertEqual(Counter((item['template_id'], item['flags'], item['count'])
                                 for item in saved['items']),
                         Counter((item.template_id, item.flags, item.count)
                                 for item in mall.store.state.items))
        if SOURCES[source][1]:
            self.assertAlmostEqual(gifts.ready_at[source], self.now + SOURCES[source][1] / 1000)
        else:
            self.assertNotIn(source, gifts.ready_at)

    def open_once(self, source, name, *, last=False, bonus=False, count=1, flags=0):
        mall, gifts = self.attach(source, name, count=count, flags=flags)
        gifts.randbelow, calls, grants = self.draw_fixture(source, last=last, bonus=bonus)
        exact = request(tick=41, indices=(), amounts=(), callback=CALLBACK)
        packets = gifts.handle_request(0x3e80, exact)
        self.assertEqual(gifts.randbelow.call_args_list, calls)
        self.assert_committed_result(mall, gifts, source, exact, packets, grants,
                                     remaining=count - 1, flags=flags)
        return mall, gifts, exact, packets

    def assert_idle(self, mall, gifts, source, exact, original, *, rejected=False,
                    direct=True, byte_identical=False, callback=CALLBACK):
        state = copy.deepcopy(mall.store.state)
        bag = copy.deepcopy(mall.items.bag.items)
        saved = mall.store.path.read_bytes()
        mtime = mall.store.path.stat().st_mtime_ns
        opened = sum(event == 'gift_opened' for event, _ in self.events)
        gifts.randbelow = Mock(side_effect=AssertionError('回执重放/冲突拒绝不得再次随机'))
        with (patch.object(mall.store, '_commit', side_effect=AssertionError('不得提交')) as commit,
              patch.object(mall.store, '_deliver', side_effect=AssertionError('不得再次交付')) as deliver,
              patch.object(mall, 'persist', side_effect=AssertionError('不得保存背包')) as persist,
              patch.object(mall, '_restore', side_effect=AssertionError('不得重建live背包')) as restore,
              patch('native_purchase_store._replace_purchase_bytes',
                    side_effect=AssertionError('不得替换存档')) as replace_file,
              patch('native_inventory_store.atomic_replace',
                    side_effect=AssertionError('不得原子写盘')) as atomic):
            for replay_api in ((False, True) if direct else (False,)):
                packets = gifts.replay_request(exact) if replay_api else gifts.handle_request(0x3e80, exact)
                if rejected:
                    self.assert_rejected(packets, source, callback=callback)
                else:
                    self.assert_success_wire(packets, mall, source)
                    self.assertEqual(packets[-2:], original[-2:])
                    if byte_identical:
                        self.assertEqual(packets, original)
            for guarded in (gifts.randbelow, commit, deliver, persist, restore, replace_file, atomic):
                guarded.assert_not_called()
        self.assertEqual(mall.store.state, state)
        self.assertEqual(mall.items.bag.items, bag)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.path.stat().st_mtime_ns, mtime)
        self.assertEqual(sum(event == 'gift_opened' for event, _ in self.events), opened)

    def cold_read(self, source, name, previous):
        saved = previous.store.path.read_bytes()
        mtime = previous.store.path.stat().st_mtime_ns
        mall, gifts = self.attach(source, name, cold=True)
        normalize = lambda state: replace(state, items=sorted(state.items, key=lambda item: item.guid))
        self.assertEqual(normalize(mall.store.state), normalize(previous.store.state))
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.path.stat().st_mtime_ns, mtime)
        return mall, gifts

    def test_three_sources_hot_exact_replay_never_draws_consumes_delivers_or_writes_again(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, gifts, exact, packets = self.open_once(source, f'hot-{source}')
                self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)

    def test_three_sources_cold_replay_preserves_exact_bonus_hit_and_miss_receipts(self):
        for source in SOURCES:
            for bonus in ((False, True) if source == 2490380 else (False,)):
                with self.subTest(source=source, independent_hit=bonus):
                    name = f'cold-{source}-{bonus}'
                    mall, gifts, exact, packets = self.open_once(source, name, last=True, bonus=bonus, flags=1)
                    self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)
                    loaded, retry = self.cold_read(source, name, mall)
                    self.assertEqual(sum(item.count for item in loaded.store.state.items
                                         if item.template_id == BONUS), 50 if bonus else 0)
                    self.assert_idle(loaded, retry, source, exact, packets)

    def test_same_tick_conflicting_batch_body_cannot_replay_a_success_receipt(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, gifts, exact, packets = self.open_once(source, f'body-conflict-{source}', count=2)
                conflict = request(tick=41, batch=2, indices=(), amounts=(), callback=CALLBACK + 1)
                self.assertNotEqual(gifts._request_token(exact), gifts._request_token(conflict))
                self.assertIsNone(gifts.replay_request(conflict))
                self.assert_idle(mall, gifts, source, conflict, None, rejected=True, direct=False,
                                 callback=CALLBACK + 1)
                self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)

    def test_stale_receipt_hit_rejects_without_side_effects_then_cold_replays(self):
        for source in SOURCES:
            with self.subTest(source=source):
                name = f'save-conflict-{source}'
                mall, gifts, exact, packets = self.open_once(source, name, bonus=source == 2490380)
                writer, _ = self.cold_read(source, name, mall)
                proposed = copy.deepcopy(writer.store.state)
                proposed.wallets['points'] += 1
                writer.store._commit(proposed)
                self.assertNotEqual(mall.store.persisted_sha256, writer.store.persisted_sha256)
                self.assert_idle(mall, gifts, source, exact, None, rejected=True)
                loaded, retry = self.cold_read(source, name, writer)
                self.assert_idle(loaded, retry, source, exact, packets)

    def conflict_then_retry(self, source, name, *, failed_bonus=False, retry_bonus=False):
        mall, gifts = self.attach(source, name)
        exact = request(tick=71, indices=(), amounts=(), callback=CALLBACK)
        before = copy.deepcopy(mall.store.state)
        bag = copy.deepcopy(mall.items.bag.items)
        opened = sum(event == 'gift_opened' for event, _ in self.events)
        gifts.randbelow, failed_calls, _ = self.draw_fixture(source, bonus=failed_bonus)
        current_save_check = mall.store.assert_current_save
        competing = []

        def competing_commit():
            # 在最终提交检查边界插入真实同store提交；不制造磁盘写失败。
            proposed = copy.deepcopy(mall.store.state)
            proposed.wallets['points'] += 1
            mall.store._commit(proposed)
            competing.append((copy.deepcopy(mall.store.state), mall.store.path.read_bytes(),
                              mall.store.path.stat().st_mtime_ns))
            current_save_check()

        with patch.object(mall.store, 'assert_current_save', side_effect=competing_commit) as check:
            failed = gifts.handle_request(0x3e80, exact)
        check.assert_called_once_with()
        self.assert_rejected(failed, source)
        self.assertEqual(gifts.randbelow.call_args_list, failed_calls)
        self.assertEqual(len(competing), 1)
        expected, saved, mtime = competing[0]
        self.assertEqual(mall.store.state, expected)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.path.stat().st_mtime_ns, mtime)
        self.assertEqual(mall.items.bag.items, bag)
        self.assertEqual(mall.store.state.items, before.items)
        self.assertEqual(mall.store.state.next_guid, before.next_guid)
        self.assertEqual(mall.store.state.receipts, before.receipts)
        self.assertEqual(mall.store.state.gift_ready_at, before.gift_ready_at)
        self.assertEqual(sum(event == 'gift_opened' for event, _ in self.events), opened)
        self.assertEqual(self.events[-1][0], 'gift_use_rejected')
        self.assertEqual(self.events[-1][1]['reason'], '礼包使用期间角色存档已更新。')
        self.assertIsNone(gifts.replay_request(exact))
        gifts.randbelow, retry_calls, grants = self.draw_fixture(source, last=True, bonus=retry_bonus)
        packets = gifts.handle_request(0x3e80, exact)
        self.assertEqual(gifts.randbelow.call_args_list, retry_calls)
        self.assert_committed_result(mall, gifts, source, exact, packets, grants)
        self.assertEqual(mall.store.state.wallets, expected.wallets)
        self.assertEqual(sum(event == 'gift_opened' for event, _ in self.events), opened + 1)
        self.assert_idle(mall, gifts, source, exact, packets, byte_identical=True)
        loaded, retry = self.cold_read(source, name, mall)
        self.assert_idle(loaded, retry, source, exact, packets)

    def test_same_packet_retries_after_commit_identity_conflict_without_pinning_failed_draw(self):
        for source in SOURCES:
            with self.subTest(source=source):
                self.conflict_then_retry(source, f'retry-{source}', retry_bonus=source == 2490380)

    def test_failed_bonus_hit_can_retry_as_miss_without_persisting_the_discarded_award(self):
        self.conflict_then_retry(2490380, 'retry-bonus-hit-to-miss', failed_bonus=True, retry_bonus=False)


if __name__ == '__main__':
    unittest.main()
