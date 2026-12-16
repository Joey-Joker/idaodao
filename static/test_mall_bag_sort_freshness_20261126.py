"""背包整理的旧会话、成功回执和持久化失败边界。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from native_cultivation import Cultivation
from static import test_mall_key_box_receipt_freshness_20261126 as fixture

ACTOR = fixture.ACTOR


def sort_request(tick=1, swaps=((7, 9),), callback=73):
    body = bytes([5, 2]) + struct.pack('>II', 0, len(swaps))
    body += b''.join(struct.pack('>HH', *pair) for pair in swaps) + struct.pack('>i', callback)
    return struct.pack('>IIIIQI', 28 + len(body), 0x3e80, 0, tick, ACTOR, 0x3e80) + body


class BagSortFreshnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.KeyBoxReceiptFreshnessTests.setUpClass()

    def setUp(self):
        self.fixture = fixture.KeyBoxReceiptFreshnessTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.connect()
        self.raw = sort_request()

    def connect(self):
        self.mall = self.fixture.mall
        self.store = self.mall.store
        self.engine = Cultivation(self.mall, dict(actor_id=ACTOR, career=5, level=200),
            'sort-freshness', lambda *a, **kw: None,
            adapters={'equipment': SimpleNamespace(REQUESTS=set())})

    def send(self, raw=None):
        return self.engine.handle_request(0x3e80, self.raw if raw is None else raw)

    def assert_result(self, packets, code):
        reply, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3e81]
        self.assertEqual(struct.unpack_from('>BiIi', reply, 12), (5, code, 0, 73))
        if code:
            self.assertEqual(packets, [reply])

    def cold(self):
        self.fixture.open()
        self.connect()

    def test_current_sort_replay_and_cold_login_do_not_repeat_swap(self):
        self.assert_result(self.send(), 0)
        self.assertEqual(next(i.position for i in self.store.state.items if i.guid == 5), 9)
        for cold in (False, True):
            with self.subTest(cold=cold):
                if cold:
                    self.cold()
                before = self.fixture.snapshot()
                with patch.object(self.store, '_commit', side_effect=AssertionError('replay must not write')):
                    self.assert_result(self.send(), 0)
                self.assertEqual(self.fixture.snapshot(), before)

    def test_stale_new_sort_cannot_overwrite_peer_inventory_or_wallet(self):
        self.fixture.peer_commit()
        before = self.fixture.snapshot()
        self.assert_result(self.send(), -117003)
        self.assertEqual(self.fixture.snapshot(), before)
        self.cold()
        self.assert_result(self.send(), 0)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 1001305), 1)

    def test_stale_committed_sort_cannot_send_old_snapshot(self):
        self.assert_result(self.send(), 0)
        self.fixture.peer_commit()
        before = self.fixture.snapshot()
        self.assert_result(self.send(), -117003)
        self.assertEqual(self.fixture.snapshot(), before)
        self.cold()
        before = self.fixture.snapshot()
        self.assert_result(self.send(), 0)
        self.assertEqual(self.fixture.snapshot(), before)

    def test_read_failure_rejects_new_and_committed_requests(self):
        original = Path.open

        def fail_role(path, *args, **kwargs):
            if path == self.store.path:
                raise OSError('injected sort role read failure')
            return original(path, *args, **kwargs)

        for committed in (False, True):
            with self.subTest(committed=committed):
                if committed:
                    self.assert_result(self.send(), 0)
                before = self.fixture.snapshot()
                with patch.object(Path, 'open', new=fail_role):
                    self.assert_result(self.send(), -117003)
                self.assertEqual(self.fixture.snapshot(), before)

    def test_write_failure_has_failure_reply_and_is_retryable(self):
        before = self.fixture.snapshot()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('injected sort write failure')):
            self.assert_result(self.send(), -117003)
        self.assertEqual(self.fixture.snapshot(), before)
        self.assert_result(self.send(), 0)

    def test_pending_recovery_precedes_replay_and_requires_cold_login(self):
        self.assert_result(self.send(), 0)
        self.fixture.pending()
        before = deepcopy(self.store.state), deepcopy(self.mall.items.bag.items)
        self.assert_result(self.send(), -117003)
        self.assertEqual((self.store.state, self.mall.items.bag.items), before)
        self.cold()
        before = self.fixture.snapshot()
        self.assert_result(self.send(), 0)
        self.assertEqual(self.fixture.snapshot(), before)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 1001305), 1)


if __name__ == '__main__':
    sys.addaudithook(fixture.temp_writes_only)
    unittest.main()
