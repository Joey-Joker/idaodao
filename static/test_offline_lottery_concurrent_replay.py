"""活动14/15同存档并发：精确重放只提交一次，不同请求不丢计数。"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
import hashlib
from pathlib import Path
import struct
import sys
import tempfile
from threading import Event, local
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import native_fitting_lottery as lottery
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore, transaction_lock
from role_appearance_store import store_path
from static import test_offline_lottery_transactions as fixture


class OfflineLotteryConcurrentReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='offline_lottery_concurrent_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def create(self, activity):
        ticket, config = (3000511, 27) if activity == 14 else (3000392, 29)
        store = PurchaseStore(store_path(self.root, fixture.ACTOR), fixture.ACTOR, self.policies,
            initial_items=[NormalItem(ticket, 100, 40, 0, flags=1)],
            initial_wallets=dict(points=1000000, bound_points=1000000, score=0),
            wall_clock=lambda: fixture.NOW, mono_clock=lambda: 100.)
        proposed = deepcopy(store.state)
        pool = dict(count=8, guarantee=[1] * 5, groups={}, special=2, extra=3,
                    day=fixture.DAY, daily=8, offline_misses=3)
        if activity == 15:
            pool['free'] = 1  # 已用掉当日免费，精确观察实际扣券。
        proposed.fitting_lottery['pools'][str(activity)] = pool
        store._commit(proposed)
        service = lottery.FittingLottery(fixture.TemporaryMall(store), fixture.NONCE,
            lambda *args, **kwargs: None, clock=lambda: fixture.NOW,
            randbelow=lambda n: n - 1 if n == 10000 else 0)
        return service, ticket, config

    def concurrent(self, service, first_raw, second_raw):
        store = service.mall.store
        first_in_draw, second_checkpoint = Event(), Event()
        release_first, first_finished = Event(), Event()
        roles = local()
        owner = self

        class ObservedHistory(dict):
            def get(self, key, default=None):
                value = super().get(key, default)
                if roles.name == 'second' and value is None:
                    # 旧实现会在锁外查到不存在，再于首请求提交后复制新状态。
                    second_checkpoint.set()
                    owner.assertTrue(first_finished.wait(30), '首请求未结束')
                return value

            def __deepcopy__(self, memo):
                # 只观测读取时序；实际提交仍使用严格的原生dict存档结构。
                return deepcopy(dict(self), memo)

        store.state.fitting_lottery['history'] = ObservedHistory(
            store.state.fitting_lottery['history'])
        real_draw = service.draw

        @contextmanager
        def observed_lock(target):
            self.assertIs(target, store)
            if roles.name == 'second':
                # 在尝试获取原锁前通知主测试，绝不要求第二线程进入draw。
                second_checkpoint.set()
            with transaction_lock(target):
                yield

        def observed_draw(*args):
            if roles.name == 'first':
                first_in_draw.set()
                self.assertTrue(release_first.wait(30), '首请求未获准继续')
            return real_draw(*args)

        def run(name, raw):
            roles.name = name
            try:
                return service.handle_request(fixture.DRAW_REQ, raw)
            finally:
                if name == 'first':
                    first_finished.set()

        with (patch.object(lottery, 'transaction_lock', side_effect=observed_lock),
              patch.object(service, 'draw', side_effect=observed_draw) as draws,
              patch.object(store, '_commit', wraps=store._commit) as commits,
              patch.object(service, 'randbelow', wraps=service.randbelow) as random):
            with ThreadPoolExecutor(max_workers=2, thread_name_prefix='lottery-replay') as executor:
                first = executor.submit(run, 'first', first_raw)
                try:
                    self.assertTrue(first_in_draw.wait(30), '首请求未进入真实抽取路径')
                    second = executor.submit(run, 'second', second_raw)
                    self.assertTrue(second_checkpoint.wait(30), '第二请求未到达锁或回执检查点')
                finally:
                    release_first.set()
                replies = first.result(timeout=60), second.result(timeout=60)
            counts = draws.call_count, commits.call_count, random.call_count
        return replies, counts

    def receipt(self, packets):
        result, = [packet for packet in packets if fixture.opcode(packet) == fixture.DRAW_RSP]
        self.assertEqual(struct.unpack_from('>i', result, 12), (0,))
        return result

    def check(self, activity, *, duplicate):
        service, ticket, config = self.create(activity)
        store = service.mall.store
        before = deepcopy(store.state)
        first_raw = fixture.request(activity, config, sequence=7701)
        second_raw = first_raw if duplicate else fixture.request(activity, config, sequence=7702)
        replies, (draws, commits, random_calls) = self.concurrent(service, first_raw, second_raw)
        receipts = [self.receipt(packets) for packets in replies]
        transactions = 1 if duplicate else 2
        self.assertEqual((draws, commits), (transactions, transactions))
        self.assertEqual(random_calls, (3 if activity == 14 else 2) * transactions)
        self.assertEqual(fixture.amount(store.state, ticket), fixture.amount(before, ticket) - transactions)
        pool = store.state.fitting_lottery['pools'][str(activity)]
        self.assertEqual(pool['count'], 8 + transactions)
        self.assertEqual(pool['daily'], 8 + transactions)
        self.assertEqual(pool['offline_misses'], 3 + transactions)
        if activity == 14:
            self.assertEqual(len(store.state.fashion_palettes), transactions)
        else:
            self.assertEqual(pool['free'], 1)
        expected = {service.nonce + '.' + hashlib.sha256(raw).hexdigest(): receipt.hex()
                    for raw, receipt in zip((first_raw, second_raw), receipts, strict=True)}
        self.assertEqual(store.state.fitting_lottery['history'], expected)
        if duplicate:
            self.assertEqual(replies[0], replies[1])
            self.assertEqual(receipts[0], receipts[1])
        else:
            self.assertNotEqual(receipts[0], receipts[1])
        saved, progress = store.path.read_bytes(), deepcopy(store.state.fitting_lottery)
        cold = PurchaseStore(store.path, fixture.ACTOR, self.policies,
            wall_clock=lambda: fixture.NOW, mono_clock=lambda: 100.)
        self.assertEqual(cold.state.fitting_lottery, progress)
        self.assertEqual(cold.state.fashion_palettes, store.state.fashion_palettes)
        self.assertEqual(fixture.amount(cold.state, ticket), 40 - transactions)
        self.assertEqual(cold.persisted_sha256, store.persisted_sha256)
        cold_service = lottery.FittingLottery(fixture.TemporaryMall(cold), service.nonce,
            lambda *args, **kwargs: None, clock=lambda: fixture.NOW)
        with (patch.object(cold_service, 'draw', side_effect=AssertionError('冷重放不得再次抽取')),
              patch.object(cold_service, 'randbelow', side_effect=AssertionError('冷重放不得再次随机')),
              patch.object(cold, '_commit', side_effect=AssertionError('冷重放不得再次提交'))):
            for raw, receipt in zip((first_raw, second_raw), receipts, strict=True):
                self.assertEqual(self.receipt(cold_service.handle_request(fixture.DRAW_REQ, raw)), receipt)
        self.assertEqual(cold.path.read_bytes(), saved)
        self.assertEqual(cold.state.fitting_lottery, progress)

    def test_paint_identical_concurrent_requests_debit_and_advance_once(self):
        self.check(14, duplicate=True)

    def test_qizhen_identical_concurrent_requests_debit_and_advance_once(self):
        self.check(15, duplicate=True)

    def test_paint_distinct_concurrent_requests_preserve_both_counts(self):
        self.check(14, duplicate=False)

    def test_qizhen_distinct_concurrent_requests_preserve_both_counts(self):
        self.check(15, duplicate=False)


if __name__ == '__main__':
    unittest.main()
