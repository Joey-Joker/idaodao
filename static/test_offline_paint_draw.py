"""活动14绘彩：真实临时存档的扣券、保底、绘板与持久回执。"""
import copy
import datetime
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fitting_lottery_protocol import DRAW_REQ, DRAW_RSP, INFO_REQ, INFO_RSP
from mall_period_policy import LOCAL_TIME
from native_fitting_lottery import FittingLottery
from native_hair_palette import SYNC, snapshot
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore

ACTOR = 281475032260659
NONCE = 'd' * 32
TICKET = 3000511


def request(config=27, draws=0, sequence=1, *, activity=14):
    return (struct.pack('>IIIIQI', 40, DRAW_REQ, 0, sequence, ACTOR, DRAW_REQ)
            + struct.pack('>iii', activity, config, draws))


class OfflinePaintDrawTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.source = json.loads(
            (ROOT / 'static/mall/paint_lottery_original_activity14_20261120.json').read_bytes())

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'role.json'
        self.now = datetime.datetime(2026, 11, 28, 12, tzinfo=LOCAL_TIME).timestamp()
        self.events = []
        self.mall = self.attach([NormalItem(TICKET, 100, 1000, 0, flags=1)])
        self.store = self.mall.store
        self.service = self.handler(self.mall)

    def attach(self, initial=()):
        effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)},
                                 ready_at={}, clock=lambda: 100.)
        bag = SimpleNamespace(items={(item.container, item.position): item for item in initial},
                              effect_handler=effect)
        items = SimpleNamespace(actor=ACTOR, save_path=self.path, bag=bag,
                                transfers=SimpleNamespace(stack_limits={}))
        factory = lambda *args, **kwargs: PurchaseStore(
            *args, **kwargs, wall_clock=lambda: self.now)
        with patch('native_mall.PurchaseStore', side_effect=factory):
            return Mall(items, NONCE, lambda *args, **kwargs: None, catalog=self.catalog,
                        role=dict(actor_id=ACTOR, level=150, career=5))

    def handler(self, mall):
        return FittingLottery(
            mall, NONCE, lambda kind, **fields: self.events.append((kind, fields)),
            clock=lambda: self.now, randbelow=lambda n: n - 1)

    def amount(self, template_id, store=None):
        store = self.store if store is None else store
        return sum(item.count for item in store.state.items if item.template_id == template_id)

    def pool(self, store=None):
        store = self.store if store is None else store
        return store.state.fitting_lottery['pools']['14']

    def seed_pool(self, *, count=30, misses=0, guarantee=None, groups=None, daily=0):
        proposed = copy.deepcopy(self.store.state)
        proposed.fitting_lottery['pools']['14'] = dict(
            count=count, guarantee=[0] * 5 if guarantee is None else guarantee,
            groups={} if groups is None else groups, special=0, extra=0,
            offline_misses=misses, day='2026-11-28', daily=daily)
        self.store._commit(proposed)
        self.mall._restore()

    def draw_packet(self, replies):
        packets = [packet for packet in replies if int.from_bytes(packet[4:8], 'big') == DRAW_RSP]
        self.assertEqual(len(packets), 1)
        return packets[0]

    def outputs(self, replies, *, config=27, draws=0):
        packet = self.draw_packet(replies)
        error, activity, actual_config, requested, count = struct.unpack_from('>5i', packet, 12)
        self.assertEqual((error, activity, actual_config, requested),
                         (0, 14, config, draws), self.events[-1:])
        rows, offset = [], 32
        for _ in range(count):
            values = struct.unpack_from('>7i', packet, offset)
            offset += 28
            kind = values[6]
            self.assertIn(kind, (0, 5))
            guid = None
            if kind == 0:
                guid, = struct.unpack_from('>Q', packet, offset)
                offset += 8
            rows.append(dict(zip(
                ('reward', 'index', 'first', 'group', 'quality', 'total', 'kind', 'guid'),
                (*values, guid), strict=True)))
        self.assertEqual(offset, len(packet))
        return rows

    def stable_reject(self, packet):
        self.store._commit(self.store.state)
        before = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        replies = self.service.handle_request(DRAW_REQ, packet)
        self.assertLess(struct.unpack_from('>i', self.draw_packet(replies), 12)[0], 0)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_activity14_single_five_custom_and_ticket_cost(self):
        for config, custom, count, sequence in ((27, 0, 1, 1), (28, 0, 5, 2), (27, 3, 3, 3)):
            with self.subTest(config=config, custom=custom):
                before = self.amount(TICKET)
                replies = self.service.handle_request(DRAW_REQ, request(config, custom, sequence))
                rows = self.outputs(replies, config=config, draws=custom)
                self.assertEqual(len(rows), count)
                self.assertEqual(before - self.amount(TICKET), count)
                self.assertTrue(all(row['quality'] == -1 for row in rows))
                self.assertIn(snapshot(self.store.state), replies)
        self.assertEqual(self.pool()['count'], 9)
        self.assertEqual(self.pool()['daily'], 9)
        self.assertEqual(self.pool()['offline_misses'], 9)
        self.assertEqual(set(self.store.state.fitting_lottery['pools']), {'14'})
        cold = self.attach().store
        self.assertEqual(cold.state.fitting_lottery, self.store.state.fitting_lottery)
        self.assertEqual(self.amount(TICKET, cold), 991)

    def test_config27_28_are_not_same_numbered_activities_or_custom_five(self):
        for sequence, packet in enumerate((request(28, 5), request(27, -1), request(27, 201),
                                           request(27, activity=27), request(28, activity=28)), 1):
            with self.subTest(sequence=sequence):
                self.stable_reject(packet)

    def test_insufficient_tickets_and_daily_limit_are_atomic(self):
        proposed = copy.deepcopy(self.store.state)
        proposed.items[0] = NormalItem(TICKET, 100, 4, 0, flags=1)
        self.store._commit(proposed)
        self.mall._restore()
        self.stable_reject(request(28))
        self.seed_pool(daily=5000)
        self.stable_reject(request(sequence=2))

    def test_five_percent_threshold_and_five_point_increases_use_root_quality(self):
        for sequence, (misses, roll, rare) in enumerate(
                ((0, 499, True), (0, 500, False), (1, 999, True),
                 (1, 1000, False), (18, 9499, True), (18, 9500, False)), 1):
            with self.subTest(misses=misses, roll=roll):
                self.seed_pool(misses=misses)
                self.service.randbelow = Mock(side_effect=lambda n: roll if n == 10000 else n - 1)
                row, = self.outputs(self.service.handle_request(DRAW_REQ, request(sequence=sequence)))
                self.assertEqual(row['quality'] >= 1, rare)
                self.assertEqual(self.pool()['offline_misses'], 0 if rare else misses + 1)
                self.assertEqual(sum(call.args == (10000,) for call in self.service.randbelow.call_args_list), 1)

    def test_custom_batch_twentieth_is_forced_and_next_draw_restarts(self):
        self.seed_pool(misses=18)
        random = Mock(side_effect=lambda n: n - 1)
        self.service.randbelow = random
        rows = self.outputs(self.service.handle_request(DRAW_REQ, request(draws=3)), draws=3)
        self.assertEqual([row['quality'] >= 1 for row in rows], [False, True, False])
        self.assertEqual(self.pool()['offline_misses'], 1)
        self.assertEqual(self.pool()['count'], 33)
        self.assertEqual(self.amount(TICKET), 997)
        self.assertEqual(sum(call.args == (10000,) for call in random.call_args_list), 2)

    def test_original_ten_eighty_two_hundred_quality_guarantees(self):
        for sequence, (threshold, quality) in enumerate(((10, 0), (80, 1), (200, 3)), 1):
            with self.subTest(threshold=threshold, quality=quality):
                counters = [0] * 5
                counters[quality] = threshold - 1
                self.seed_pool(count=threshold - 1, guarantee=counters)
                before = self.amount(TICKET)
                row, = self.outputs(self.service.handle_request(DRAW_REQ, request(sequence=sequence)))
                self.assertGreaterEqual(row['quality'], quality)
                self.assertEqual(self.pool()['guarantee'][:quality + 1], [0] * (quality + 1))
                self.assertEqual(before - self.amount(TICKET), 1)
                if quality >= 1:
                    self.assertEqual(self.pool()['offline_misses'], 0)

    def test_type5_repeat_board_has_distinct_rids_and_cold_persistence(self):
        # 普通根648的首项是type5绘板1048；重复取得仍增加独立RID。
        self.seed_pool(count=100)
        choices = {10000: 9999, 3: 1, 24: 0}
        self.service.randbelow = lambda n: choices[n]
        before_items = copy.deepcopy(self.store.state.items)
        rows = []
        for sequence in (1, 2):
            replies = self.service.handle_request(DRAW_REQ, request(sequence=sequence))
            row, = self.outputs(replies)
            rows.append(row)
            self.assertEqual((row['reward'], row['group'], row['kind']), (632, 612, 5))
            self.assertIn(snapshot(self.store.state), replies)
        self.assertEqual([row['first'] for row in rows], [1, 0])
        palettes = self.store.state.fashion_palettes
        self.assertEqual(len(palettes), 2)
        self.assertEqual(list(palettes.values()), [1048, 1048])
        self.assertEqual(len(set(palettes)), 2)
        self.assertEqual(self.amount(TICKET), 998)
        self.assertEqual([item for item in self.store.state.items if item.template_id != TICKET],
                         [item for item in before_items if item.template_id != TICKET])
        cold = self.attach().store
        self.assertEqual(cold.state.fashion_palettes, palettes)
        self.assertEqual(cold.state.fitting_lottery, self.store.state.fitting_lottery)

    def test_physical_rewards_preserve_original_bound_enum(self):
        for sequence, (rare, root_index, leaf_index, group, template) in enumerate(
                ((True, 0, None, 534, 3000757), (True, 2, 20, 543, 3000736),
                 (False, 2, 5, 641, 3000510), (False, 2, 8, 644, 1001889)), 1):
            with self.subTest(group=group):
                self.seed_pool(count=100)
                rolls = iter((10000, 0 if rare else 9999, 3, root_index)
                             + (() if leaf_index is None else
                                (21 if rare else 9, leaf_index)))
                def random(n):
                    self.assertEqual(n, next(rolls))
                    return next(rolls)
                self.service.randbelow = random
                row, = self.outputs(self.service.handle_request(DRAW_REQ, request(sequence=sequence)))
                self.assertEqual((row['group'], row['kind']), (group, 0))
                item, = [item for item in self.store.state.items if item.guid == row['guid']]
                bound, = self.source['rewards'][str(row['reward'])]['nRewardParam3Array']
                self.assertEqual((item.template_id, item.flags), (template, bound))
                self.assertEqual(list(rolls), [])

    def test_board_hot_and_cold_receipt_replay_does_not_advance_or_debit(self):
        self.seed_pool(count=100)
        self.service.randbelow = lambda n: {10000: 9999, 3: 1, 24: 0}[n]
        packet = request()
        original = self.service.handle_request(DRAW_REQ, packet)
        self.outputs(original)
        before = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        self.service.randbelow = Mock(side_effect=AssertionError('重放不应抽取'))
        replay = self.service.handle_request(DRAW_REQ, packet)
        self.assertEqual(replay, original)
        self.service.randbelow.assert_not_called()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        cold_mall = self.attach()
        cold = self.handler(cold_mall)
        cold.randbelow = Mock(side_effect=AssertionError('冷加载重放不应抽取'))
        self.assertEqual(cold.handle_request(DRAW_REQ, packet), original)
        cold.randbelow.assert_not_called()
        self.assertEqual(cold_mall.store.state.fashion_palettes, before.fashion_palettes)
        self.assertEqual(cold_mall.store.state.fitting_lottery, before.fitting_lottery)
        self.assertEqual(cold_mall.store.path.read_bytes(), saved)

    def test_commit_failure_rolls_back_ticket_palette_and_progress(self):
        self.seed_pool(count=100)
        before = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        self.service.randbelow = lambda n: {10000: 9999, 3: 1, 24: 0}[n]
        with patch.object(self.store, '_commit', side_effect=OSError('paint test disk failure')):
            replies = self.service.handle_request(DRAW_REQ, request())
        self.assertLess(struct.unpack_from('>i', self.draw_packet(replies), 12)[0], 0)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
