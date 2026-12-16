"""钥匙开箱旧会话及保存失败应答；全部角色写入仅限系统临时目录。"""
from copy import deepcopy
from pathlib import Path
import os
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from key_box_catalog import load_catalog
from native_key_boxes import KeyBoxes
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
import native_inventory_store
import native_purchase_store as saves
from native_purchase_store import Offer, PurchaseStore
from role_appearance_store import store_path
from static.test_key_boxes import ACTOR, NOW, error, request

TEMP_ROOT = Path(tempfile.gettempdir()).resolve()


def temp_writes_only(event, args):
    paths = []
    if event == 'open':
        path, mode, flags = args
        if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            paths = [path]
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        paths = args[:1]
    elif event in ('os.rename', 'os.replace'):
        paths = args[:2]
    for path in paths:
        if isinstance(path, (str, bytes, os.PathLike)) and not Path(os.fsdecode(path)).resolve().is_relative_to(TEMP_ROOT):
            raise PermissionError('钥匙开箱测试禁止写系统临时目录外：' + str(path))


def stage_pending(path):
    peer = PurchaseStore(path, ACTOR, MallCatalog().policies)
    proposed = deepcopy(peer.state)
    proposed.wallets['bound_points'] += 13
    peer._deliver(proposed, Offer('keybox.external', 1001305, 1, 'points', 0, 1), 1)
    original = native_inventory_store.atomic_replace

    def fail_role(source, target):
        if Path(target) == path:
            raise OSError('injected role save failure after durable journal')
        return original(source, target)

    with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
        try:
            with saves.purchase_save_guard:
                saves.commit_family_saves(path.parent, [(peer, proposed)])
        except saves.FamilySavePending:
            pass
        else:
            raise AssertionError('expected durable pending transaction')
    assert (path.parent / saves._FAMILY_JOURNAL).is_file()


class KeyBoxReceiptFreshnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.rules = load_catalog()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='key_box_freshness_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.events = []
        self.open()
        self.store._commit(deepcopy(self.store.state))
        self.raw = request()

    def open(self):
        initial = [NormalItem(1001638, 5, 2, 7, flags=1), NormalItem(180960, 6, 2, 8)]
        effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=lambda: 100.)
        owner = SimpleNamespace(actor=ACTOR, save_path=Path(str(store_path(self.root, ACTOR)).replace('.mall.json', '.json')),
            bag=SimpleNamespace(items={(i.container, i.position): i for i in initial}, effect_handler=effect),
            transfers=SimpleNamespace(stack_limits={}))
        self.mall = Mall(owner, 'key-freshness', lambda *a, **kw: None, catalog=self.catalog)
        self.store = self.mall.store
        self.handler = KeyBoxes(self.mall, dict(actor_id=ACTOR, level=200), 'key-freshness',
            lambda kind, **fields: self.events.append((kind, fields)), catalog=self.rules,
            randbelow=lambda total: 0, clock=lambda: NOW)

    def snapshot(self):
        return (deepcopy(self.store.state), deepcopy(self.mall.items.bag.items),
                self.store.path.read_bytes(), self.store.persisted_sha256)

    def send(self, raw=None):
        return self.handler.handle_request(0x7d97, self.raw if raw is None else raw)

    def assert_rejected(self, packets):
        self.assertEqual(error(packets), -120008)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [0x7d98])

    def peer_commit(self):
        peer = PurchaseStore(self.store.path, ACTOR, self.catalog.policies)
        proposed = deepcopy(peer.state)
        proposed.wallets['bound_points'] += 13
        peer._deliver(proposed, Offer('keybox.peer', 1001305, 1, 'points', 0, 1), 1)
        peer._commit(proposed)
        return peer

    def pending(self):
        subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()), '--stage-pending', str(self.store.path)],
                       check=True, capture_output=True, text=True)

    def test_current_replay_and_cold_reload_return_current_inventory_without_draw(self):
        self.assertEqual(error(self.send()), 0)
        proposed = deepcopy(self.store.state)
        proposed.wallets['bound_points'] += 7
        self.store._commit(proposed)
        self.mall._restore()
        for cold in (False, True):
            with self.subTest(cold=cold):
                if cold:
                    self.open()
                before = self.snapshot()
                self.handler.randbelow = lambda _: self.fail('replay must not draw')
                with patch.object(self.store, '_commit', side_effect=AssertionError('replay must not write')):
                    packets = self.send()
                self.assertEqual(error(packets), 0)
                self.assertTrue(all(p in packets for p in self.mall.snapshot_packets()))
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 432130101), 3)

    def test_stale_committed_replay_rejects_without_old_snapshot(self):
        self.assertEqual(error(self.send()), 0)
        self.peer_commit()
        before = self.snapshot()
        self.assert_rejected(self.send())
        self.assertEqual(self.snapshot(), before)
        self.open()
        self.assertEqual(error(self.send()), 0)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 1001305), 1)

    def test_stale_new_open_cannot_overwrite_peer_progress_or_draw(self):
        self.peer_commit()
        before = self.snapshot()
        self.handler.randbelow = lambda _: self.fail('stale new request must not draw')
        self.assert_rejected(self.send())
        self.assertEqual(self.snapshot(), before)
        self.open()
        self.assertEqual(error(self.send()), 0)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 1001305), 1)

    def test_role_read_io_failure_rejects_both_new_and_committed_requests(self):
        original = Path.open

        def fail_role(path, *args, **kwargs):
            if path == self.store.path:
                raise OSError('injected role read failure')
            return original(path, *args, **kwargs)

        for committed in (False, True):
            with self.subTest(committed=committed):
                if committed:
                    self.assertEqual(error(self.send()), 0)
                before = self.snapshot()
                with patch.object(Path, 'open', new=fail_role):
                    self.assert_rejected(self.send())
                self.assertEqual(self.snapshot(), before)

    def test_write_failure_returns_failure_and_preserves_key_box_counter_and_receipt(self):
        before = self.snapshot()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('injected disk failure')):
            self.assert_rejected(self.send())
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(any(kind == 'key_box_opened' for kind, _ in self.events))
        self.assertEqual(error(self.send()), 0)

    def test_pending_commit_recovers_before_replay_and_requires_current_login(self):
        self.assertEqual(error(self.send()), 0)
        self.pending()
        old = deepcopy(self.store.state), deepcopy(self.mall.items.bag.items)
        self.assert_rejected(self.send())
        self.assertEqual((self.store.state, self.mall.items.bag.items), old)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.open()
        before = self.snapshot()
        self.assertEqual(error(self.send()), 0)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 1001305), 1)

    def test_pending_recovery_io_failure_has_no_snapshot_or_duplicate_consumption(self):
        self.assertEqual(error(self.send()), 0)
        self.pending()
        before = self.snapshot()
        journal = self.root / saves._FAMILY_JOURNAL
        journal_before = journal.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('injected recovery failure')):
            self.assert_rejected(self.send())
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(journal.read_bytes(), journal_before)
        self.assert_rejected(self.send())
        self.open()
        self.assertEqual(error(self.send()), 0)


if __name__ == '__main__':
    sys.addaudithook(temp_writes_only)
    if len(sys.argv) == 3 and sys.argv[1] == '--stage-pending':
        stage_pending(Path(sys.argv[2]))
    else:
        unittest.main()
