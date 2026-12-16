"""真实双角色赠送在等待保存锁时跨周：先冻结旧统计，再提交赠送。"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from copy import deepcopy
from pathlib import Path
import struct
import threading
import unittest
from unittest.mock import patch

import native_cold_firework as fireworks
import native_flower_gifts as flowers
import native_inventory_store
from native_purchase_store import purchase_save_guard
from native_ranking_snapshots import RankingSnapshots
from static.mall import test_flower_gifts as fixtures
from static.mall.test_rally_session import packet
from static.test_native_gifts import error
from weekly_calendar_state import week_start


class FlowerSettlementTests(unittest.TestCase):
    def setUp(self):
        self.gifts = fixtures.FlowerGiftTests()
        self.addCleanup(self.gifts.doCleanups)
        self.gifts.setUp()
        gifts = self.gifts
        self.boundary = week_start(gifts.now) + 7 * 86400
        gifts.now = self.boundary - 1
        replies = gifts.left.handle_request(flowers.SEND, gifts.send([(40103050, 1)], tick=910))
        self.assertEqual(struct.unpack_from('>BiQ', packet(replies, flowers.SENT), 12)[1], 0)
        self.assertIsNone(gifts.left.ranking.latest(61))
        self.assertIsNone(gifts.left.ranking.latest(63))

    def _wait_across_boundary(self, module, deliver):
        waiting = threading.Event()
        locked = threading.Event()

        @contextmanager
        def observed_guard():
            waiting.set()
            with purchase_save_guard:
                yield

        def hold_save():
            with purchase_save_guard:
                locked.set()
                self.assertTrue(waiting.wait(10), '赠送事务未到达保存锁')
                self.gifts.now = self.boundary

        refresh = (patch.object(self.gifts.left.team, 'refresh_effects')
                   if module is fireworks else nullcontext())
        with refresh, patch.object(module, 'purchase_save_guard', observed_guard()):
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending = pool.submit(hold_save)
                self.assertTrue(locked.wait(10), '测试线程未取得保存锁')
                replies = deliver()
                pending.result(timeout=30)
                return replies

    def _delivery(self, cold):
        gifts = self.gifts
        if cold:
            tid = 2410325
            gifts.seed_fireworks(tid)
            raw = gifts.firework(tid, 911)
            module = fireworks
            deliver = lambda: fireworks.use_owned(gifts.left, raw)
            result = error
            popularity = fireworks.rules()[tid][1]['iValue']
        else:
            tid = 40103050
            raw = gifts.send([(tid, 1)], tick=911)
            module = flowers
            deliver = lambda: gifts.left.flower_gifts.handle(flowers.SEND, raw)
            result = lambda replies: struct.unpack_from('>BiQ', packet(replies, flowers.SENT), 12)[1]
            popularity = flowers.rules()[tid]['iValue']
        return tid, module, deliver, result, popularity

    def _exercise_delivery(self, *, cold=False, failure=None):
        gifts = self.gifts
        tid, module, deliver, result, popularity = self._delivery(cold)
        gifts.left.advance_ranking()
        stores = (gifts.source, gifts.dest)
        before = [deepcopy(store.state) for store in stores]
        saved = [store.path.read_bytes() for store in stores]
        snapshots = gifts.left.ranking
        old_doc = deepcopy(snapshots.doc)
        old_file = snapshots.path.read_bytes()
        journal = gifts.root / 'offline_family_leadership.pending.json'

        def fail_journal(source, destination):
            if Path(destination) == journal:
                raise OSError('赠送事务记录保存失败')
            return replace_file(source, destination)

        replace_file = native_inventory_store.atomic_replace
        if failure == 'snapshot':
            failed_save = patch('native_ranking_snapshots.atomic_replace',
                                side_effect=OSError('结算快照保存失败'))
        elif failure == 'journal':
            failed_save = patch.object(native_inventory_store, 'atomic_replace',
                                       side_effect=fail_journal)
        else:
            failed_save = nullcontext()
        with failed_save:
            replies = self._wait_across_boundary(module, deliver)
        if failure is not None:
            self.assertLess(result(replies), 0)
            self.assertEqual([store.state for store in stores], before)
            self.assertEqual([store.path.read_bytes() for store in stores], saved)
            self.assertFalse(journal.exists())
            if failure == 'snapshot':
                self.assertEqual(snapshots.doc, old_doc)
                self.assertEqual(snapshots.path.read_bytes(), old_file)
                self.assertIsNone(snapshots.latest(61))
                self.assertIsNone(snapshots.latest(63))
            else:
                frozen_file = snapshots.path.read_bytes()
            self.assertEqual(result(deliver()), 0)
            if failure == 'journal':
                self.assertEqual(snapshots.path.read_bytes(), frozen_file)
        else:
            self.assertEqual(result(replies), 0)

        for board, actor, old, direction, store in (
                (61, gifts.src, before[0], 'sent', gifts.source),
                (63, gifts.dst, before[1], 'received', gifts.dest)):
            with self.subTest(board=board):
                prior = old.social['flowers'][direction]
                build = snapshots.latest(board)
                self.assertIsNotNone(build)
                self.assertEqual(build['time'], self.boundary)
                self.assertEqual(build['boards'][str(board)], [[actor, prior[1], {}]])
                self.assertEqual(store.state.social['flowers'][direction],
                                 [prior[0] + popularity, popularity, self.boundary,
                                  popularity, self.boundary])
        quantity_before = sum(item.count for item in before[0].items if item.template_id == tid)
        self.assertEqual(gifts.count(gifts.source, tid), quantity_before - 1)
        frozen_doc = deepcopy(snapshots.doc)
        frozen_file = snapshots.path.read_bytes()
        gifts.now += 1
        gifts.left.advance_ranking()
        gifts.right.advance_ranking()
        self.assertEqual(snapshots.doc, frozen_doc)
        self.assertEqual(snapshots.path.read_bytes(), frozen_file)
        restored = RankingSnapshots(snapshots.path)
        for board in (61, 63):
            self.assertEqual(restored.latest(board), snapshots.latest(board))

    def _exercise_single_clock_sample(self, cold):
        gifts = self.gifts
        _, module, deliver, result, popularity = self._delivery(cold)
        before = [deepcopy(store.state) for store in (gifts.source, gifts.dest)]
        advance_ranking = gifts.left.advance_ranking

        def cross_boundary(*, now):
            self.assertEqual(now, self.boundary - 1)
            gifts.now = self.boundary
            advance_ranking(now=now)

        with patch.object(gifts.left, 'advance_ranking', side_effect=cross_boundary) as advance, \
                patch.object(module, 'record_delivery', wraps=module.record_delivery) as record:
            self.assertEqual(result(deliver()), 0)
        advance.assert_called_once_with(now=self.boundary - 1)
        self.assertEqual(record.call_count, 1)
        self.assertEqual(record.call_args.args[4], self.boundary - 1)
        snapshots = gifts.left.ranking
        for store, old, direction in ((gifts.source, before[0], 'sent'),
                                      (gifts.dest, before[1], 'received')):
            expected = list(old.social['flowers'][direction])
            for index in (0, 1, 3):
                expected[index] += popularity
            self.assertEqual(store.state.social['flowers'][direction], expected)
        for board in (61, 63):
            self.assertIsNone(snapshots.latest(board))
        gifts.left.poll_replies()
        for board, actor, old, direction in ((61, gifts.src, before[0], 'sent'),
                                             (63, gifts.dst, before[1], 'received')):
            with self.subTest(board=board):
                build = snapshots.latest(board)
                self.assertIsNotNone(build)
                self.assertEqual(build['time'], self.boundary)
                self.assertEqual(build['boards'][str(board)],
                                 [[actor, old.social['flowers'][direction][1] + popularity, {}]])
        frozen_file = snapshots.path.read_bytes()
        gifts.right.poll_replies()
        self.assertEqual(snapshots.path.read_bytes(), frozen_file)

    def test_flower_wait_across_week_freezes_both_old_statistics(self):
        self._exercise_delivery()

    def test_cold_firework_wait_across_week_freezes_both_old_statistics(self):
        self._exercise_delivery(cold=True)

    def test_flower_snapshot_save_failure_preserves_statistics_and_can_retry(self):
        self._exercise_delivery(failure='snapshot')

    def test_cold_firework_snapshot_save_failure_preserves_statistics_and_can_retry(self):
        self._exercise_delivery(cold=True, failure='snapshot')

    def test_flower_transfer_save_failure_keeps_snapshot_clean_and_can_retry(self):
        self._exercise_delivery(failure='journal')

    def test_cold_firework_transfer_save_failure_keeps_snapshot_clean_and_can_retry(self):
        self._exercise_delivery(cold=True, failure='journal')

    def test_flower_old_second_sample_is_included_in_next_poll_settlement(self):
        self._exercise_single_clock_sample(cold=False)

    def test_cold_firework_old_second_sample_is_included_in_next_poll_settlement(self):
        self._exercise_single_clock_sample(cold=True)


if __name__ == '__main__':
    unittest.main()
