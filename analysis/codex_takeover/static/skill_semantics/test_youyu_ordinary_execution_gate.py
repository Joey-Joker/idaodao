"""真实有鱼 owner 的普通执行门禁；事件只验证并行边界，不作耗时测量。"""
from contextlib import contextmanager, ExitStack
from pathlib import Path
from types import SimpleNamespace
import concurrent.futures
import sys
import threading
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static/learning')]

import test_fashion_youyu_cast as cast_fixture
import test_youyu_tail_leave_transaction as tail_fixture
from fashion_youyu_effects import JOIN, LEAVE
from skill_protocol import decode_cast_request


def cleanup_fixture(case):
    # 组合夹具未调用 TestCase.run；直接 doCleanups 会吞掉清理异常。
    with ExitStack() as cleanup:
        for callback, args, kwargs in case._cleanups:
            if getattr(callback, '__func__', None) is unittest.TestCase.doCleanups:
                cleanup.callback(cleanup_fixture, callback.__self__)
            else:
                cleanup.callback(callback, *args, **kwargs)
        case._cleanups.clear()


def submit(owner, callback):
    future = concurrent.futures.Future()
    owner.inbox.put((callback, future))
    return future


@contextmanager
def held_gameplay(owner, run, manager):
    entered = threading.Event()
    release = threading.Event()
    observed = {}

    def callback():
        observed['depth'] = manager.ordinary_depth[owner.lease.token]
        observed['lock_owned'] = manager.registry.lock._is_owned()
        entered.set()
        if not release.wait(10):
            raise AssertionError('普通回调未收到测试释放事件')
        return []

    future = submit(owner, lambda: run(callback))
    try:
        if not entered.wait(5):
            if future.done():
                future.result()
            raise AssertionError('真实 owner 未进入普通回调')
        yield observed
    finally:
        release.set()
        future.result(timeout=5)


class YouyuOrdinaryExecutionGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cast_fixture.YouyuCastTests.setUpClass()

    def setUp(self):
        self.case = cast_fixture.YouyuCastTests()
        self.addCleanup(cleanup_fixture, self.case)
        self.case.setUp()
        self.a, self.b = self.case.a, self.case.b
        for owner in (self.a, self.b):
            owner.speed_owner.c.fashion_summons = SimpleNamespace(sheyue_flight=None, clock=owner.e.clock)
        self.manager = self.case.casts.transactions

    def assert_unreserved(self):
        self.assertEqual(self.manager.reserved, {})
        self.assertEqual(self.manager.groups.reserved, {})
        self.assertIsNone(self.a.tx.tx.active)
        self.assertIsNone(self.b.tx.tx.active)

    def test_nested_raw_callbacks_balance_depth_and_release_after_exception(self):
        raw = self.a.tx.tx
        token = self.a.lease.token
        seen = []

        def inner():
            seen.append(self.manager.ordinary_depth[token])
            self.assertFalse(self.manager.registry.lock._is_owned())
            raise RuntimeError('inner ordinary failure')

        def outer():
            seen.append(self.manager.ordinary_depth[token])
            with self.assertRaisesRegex(RuntimeError, 'inner ordinary failure'):
                raw.run_gameplay(inner)
            seen.append(self.manager.ordinary_depth[token])
            return 'outer result'

        self.assertEqual(self.a.call(lambda: raw.run_gameplay(outer)), 'outer result')
        self.assertEqual(seen, [1, 2, 1])
        self.assertNotIn(token, self.manager.ordinary_depth)
        with self.assertRaisesRegex(RuntimeError, 'inner ordinary failure'):
            self.a.call(lambda: raw.run_gameplay(inner))
        self.assertNotIn(token, self.manager.ordinary_depth)
        self.assertEqual(self.b.call(lambda: self.b.tx.run_gameplay(lambda: 'still usable')), 'still usable')

    def test_each_callback_path_allows_another_owner_to_execute(self):
        owner = self.a.tx

        def iterator(callback):
            callback()
            yield from ()

        def factory(callback):
            callback()
            return iter(())

        paths = (
            ('transaction', owner.tx.run_gameplay),
            ('cast', owner.run_gameplay),
            ('dispatch', owner.dispatch),
            ('run_steps', lambda callback: list(owner.run_steps(iterator(callback)))),
            ('ordinary_factory', lambda callback: list(owner.ordinary_replies(lambda: factory(callback)))),
            ('ordinary_replies', lambda callback: list(owner.ordinary_replies(lambda: iterator(callback)))),
        )
        for name, run in paths:
            with self.subTest(path=name):
                finished = threading.Event()
                other = None
                try:
                    with held_gameplay(self.a, run, self.manager) as observed:
                        self.assertGreater(observed['depth'], 0)
                        self.assertFalse(observed['lock_owned'])

                        def other_callback():
                            self.assertGreater(self.manager.ordinary_depth[self.b.lease.token], 0)
                            self.assertFalse(self.manager.registry.lock._is_owned())
                            finished.set()
                            return 'other result'

                        other = submit(self.b, lambda: self.b.tx.run_gameplay(other_callback))
                        self.assertTrue(finished.wait(2), 'B 普通执行仍被 A 的普通回调阻塞')
                        self.assertEqual(other.result(timeout=2), 'other result')
                        self.assertIn(self.a.lease.token, self.manager.ordinary_depth)
                finally:
                    if other is not None:
                        other.result(timeout=5)
                self.assertEqual(self.manager.ordinary_depth, {})
                self.assertEqual(self.manager.reply_busy, set())

    def test_start_rejects_busy_source_without_creating_reservations(self):
        effects = self.case.joined_draft()
        before = self.case.bytes()
        raw = self.a.tx.tx

        def attempt():
            self.assertNotIn(self.a.lease.token, self.manager.reply_busy)
            with self.assertRaisesRegex(ValueError, 'ordinary'):
                raw.start(effects)
            self.assert_unreserved()
            self.assertEqual(self.manager.ordinary_depth[self.a.lease.token], 1)

        self.a.call(lambda: raw.run_gameplay(attempt))
        self.assertEqual(self.manager.ordinary_depth, {})
        self.assertEqual(self.case.bytes(), before)
        self.assertIs(self.a.call(lambda: self.case.service.approval(self.a.lease, self.b.actor)), effects.approval)
        # 此处有意走 raw start，不创建 Cast 出站帧，先由同层 owner 收尾。
        self.addCleanup(self.a.call, raw.close)
        self.addCleanup(self.b.call, self.b.tx.tx.close)
        token = self.a.call(lambda: raw.start(effects))
        self.assertEqual(set(self.manager.reserved), {self.a.lease.token, self.b.lease.token})
        self.assertEqual(self.manager.reserved[self.a.lease.token].token, token)

    def test_start_rejects_busy_target_without_creating_reservations(self):
        effects = self.case.joined_draft()
        before = self.case.bytes()
        with held_gameplay(self.b, self.b.tx.tx.run_gameplay, self.manager):
            self.assertNotIn(self.b.lease.token, self.manager.reply_busy)
            with self.assertRaisesRegex(ValueError, 'ordinary'):
                self.a.call(lambda: self.a.tx.tx.start(effects))
            self.assert_unreserved()
            self.assertEqual(self.case.bytes(), before)
        self.assertEqual(self.manager.ordinary_depth, {})
        self.assertIs(self.a.call(lambda: self.case.service.approval(self.a.lease, self.b.actor)), effects.approval)
        self.addCleanup(self.a.call, self.a.tx.tx.close)
        self.addCleanup(self.b.call, self.b.tx.tx.close)
        self.a.call(lambda: self.a.tx.tx.start(effects))
        self.assertEqual(set(self.manager.reserved), {self.a.lease.token, self.b.lease.token})

    def test_join_and_leave_wait_for_source_and_join_waits_for_target(self):
        join = decode_cast_request(cast_fixture.request(self.a.actor, self.b.actor, sid=JOIN))
        leave = decode_cast_request(cast_fixture.request(self.a.actor, 0, sid=LEAVE))
        for request in (join, leave):
            with self.subTest(skill=request['spell_id']):
                self.assertFalse(self.a.call(lambda: self.a.tx._waiting_for_replies(request)))

                def while_busy():
                    self.assertNotIn(self.a.lease.token, self.manager.reply_busy)
                    self.assertTrue(self.a.tx._waiting_for_replies(request))

                self.a.call(lambda: self.a.tx.tx.run_gameplay(while_busy))
                self.assertFalse(self.a.call(lambda: self.a.tx._waiting_for_replies(request)))
        with held_gameplay(self.b, self.b.tx.tx.run_gameplay, self.manager):
            self.assertNotIn(self.b.lease.token, self.manager.reply_busy)
            self.assertTrue(self.a.call(lambda: self.a.tx._waiting_for_replies(join)))
            self.assertFalse(self.a.call(lambda: self.a.tx._waiting_for_replies(leave)))
            self.assert_unreserved()
        self.assertFalse(self.a.call(lambda: self.a.tx._waiting_for_replies(join)))

    def test_nested_dispatch_close_and_unregister_keeps_depth_until_finally(self):
        token = self.a.lease.token
        depth = []

        def close():
            depth.append(self.manager.ordinary_depth[token])
            self.a.tx.close('ordinary callback returns to role list')
            self.assertIn(token, self.manager.ordinary_depth)
            self.case.registry.unregister(self.a.lease)
            depth.append(self.manager.ordinary_depth[token])
            return []

        def nested():
            depth.append(self.manager.ordinary_depth[token])
            result = self.a.tx.run_gameplay(close)
            self.assertIn(token, self.manager.ordinary_depth)
            return result

        self.assertEqual(self.a.call(lambda: self.a.tx.dispatch(nested)), [])
        self.assertGreater(depth[0], 0)
        self.assertGreater(depth[1], depth[0])
        self.assertEqual(depth[1], depth[2])
        self.assertNotIn(token, self.manager.ordinary_depth)
        self.assertNotIn(token, self.manager.reply_busy)
        self.assertFalse(self.a.tx._reply_call)
        self.assertTrue(self.a.tx.closed)
        self.assertEqual(self.b.call(lambda: self.b.tx.run_gameplay(lambda: 17)), 17)

    def test_dispatch_exception_releases_execution_and_reply_markers(self):
        def failure():
            self.assertGreater(self.manager.ordinary_depth[self.a.lease.token], 0)
            self.assertIn(self.a.lease.token, self.manager.reply_busy)
            raise RuntimeError('ordinary dispatch failed')

        with self.assertRaisesRegex(RuntimeError, 'ordinary dispatch failed'):
            self.a.call(lambda: self.a.tx.dispatch(failure))
        self.assertEqual(self.manager.ordinary_depth, {})
        self.assertEqual(self.manager.reply_busy, set())
        self.assertFalse(self.a.tx._reply_call)
        self.assertEqual(self.a.call(lambda: self.a.tx.dispatch(lambda: [])), [])

    def test_nested_dispatch_keeps_the_outer_reply_marker(self):
        token = self.a.lease.token
        depths = []

        def inner():
            depths.append(self.manager.ordinary_depth[token])
            self.assertIn(token, self.manager.reply_busy)
            return []

        def outer():
            depths.append(self.manager.ordinary_depth[token])
            self.assertEqual(self.a.tx.dispatch(inner), [])
            self.assertIn(token, self.manager.reply_busy)
            self.assertTrue(self.a.tx._reply_call)
            depths.append(self.manager.ordinary_depth[token])
            return []

        self.assertEqual(self.a.call(lambda: self.a.tx.dispatch(outer)), [])
        self.assertGreater(depths[1], depths[0])
        self.assertEqual(depths[2], depths[0])
        self.assertEqual(self.manager.ordinary_depth, {})
        self.assertEqual(self.manager.reply_busy, set())
        self.assertFalse(self.a.tx._reply_call)


class YouyuTailOrdinaryExecutionGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tail_fixture.YouyuTailLeaveTests.setUpClass()

    def test_tail_leave_waits_for_real_predecessor_ordinary_work(self):
        case = tail_fixture.YouyuTailLeaveTests()
        self.addCleanup(cleanup_fixture, case)
        case.setUp()
        casts = case.cast_owners()
        predecessor, head, tail = case.f.a, case.f.b, case.c
        manager = casts.transactions
        request = decode_cast_request(cast_fixture.request(tail.actor, 0, sid=LEAVE))
        self.assertEqual(manager.groups.leave_participants(tail.lease), (tail.lease, predecessor.lease))
        self.assertFalse(tail.call(lambda: tail.tail_cast._waiting_for_replies(request)))
        before = case.f.bytes()
        with held_gameplay(predecessor, predecessor.tail_cast.tx.run_gameplay, manager):
            self.assertNotIn(predecessor.lease.token, manager.reply_busy)
            self.assertTrue(tail.call(lambda: tail.tail_cast._waiting_for_replies(request)))
            self.assertEqual(manager.reserved, {})
            self.assertEqual(manager.groups.reserved, {})
            self.assertIs(manager.groups.current(tail.lease), case.group)
            self.assertEqual(case.f.bytes(), before)
        self.assertFalse(tail.call(lambda: tail.tail_cast._waiting_for_replies(request)))
        with held_gameplay(head, head.tail_cast.tx.run_gameplay, manager):
            self.assertFalse(tail.call(lambda: tail.tail_cast._waiting_for_replies(request)))
        self.assertEqual(manager.ordinary_depth, {})


if __name__ == '__main__':
    unittest.main()
