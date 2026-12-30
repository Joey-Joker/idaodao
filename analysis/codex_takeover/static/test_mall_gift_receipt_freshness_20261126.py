"""礼包成功回执须先核实存档；所有角色写入仅限系统临时目录。"""
from copy import deepcopy
from pathlib import Path
import os
import struct
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
import native_inventory_store
import native_purchase_store as saves
from native_purchase_store import Offer, PurchaseStore
from role_appearance_store import store_path
from static.test_native_gifts import ACTOR, ROLE, request, op

TEMP_ROOT = Path(tempfile.gettempdir()).resolve()
SOURCE, REWARD, CALLBACK = 1410008, 180932, 73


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
            raise PermissionError('礼包回执测试禁止写系统临时目录外：' + str(path))


def stage_pending(path):
    peer = PurchaseStore(path, ACTOR, MallCatalog().policies)
    proposed = deepcopy(peer.state)
    proposed.wallets['bound_points'] += 13
    peer._deliver(proposed, Offer('gift.external', 1001305, 1, 'points', 0, 1), 1)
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


class GiftReceiptFreshnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='gift_receipt_freshness_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now = time.time()
        self.events = []
        self.open()
        self.store._commit(deepcopy(self.store.state))
        self.raw = request(tick=601, slot=7, batch=1)[:-4] + struct.pack('>i', CALLBACK)

    def open(self):
        source = NormalItem(SOURCE, 5, 3, 7, flags=1)
        effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=lambda: 100.)
        owner = SimpleNamespace(actor=ACTOR, save_path=Path(str(store_path(self.root, ACTOR)).replace('.mall.json', '.json')),
            bag=SimpleNamespace(items={(2, 7): source}, effect_handler=effect),
            transfers=SimpleNamespace(stack_limits={}))
        self.mall = Mall(owner, 'gift-freshness', lambda *a, **kw: None, catalog=self.catalog)
        self.store = self.mall.store
        self.store.wall_clock = lambda: self.now
        self.store.mono_clock = lambda: 100.
        self.handler = Gifts(self.mall, ROLE, 'gift-freshness',
            lambda kind, **fields: self.events.append((kind, fields)), clock=lambda: 100.)

    def send(self, entry):
        if entry == 'handle_request':
            return self.handler.handle_request(0x3e80, self.raw)
        return self.handler.replay_request(self.raw)

    def live(self):
        return deepcopy(self.store.state), deepcopy(self.mall.items.bag.items), self.store.persisted_sha256

    def files(self):
        return {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}

    def assert_result(self, packets, error):
        response, = [p for p in packets if op(p) == 0x3e81]
        self.assertEqual(struct.unpack_from('>BiIi', response, 12), (3, error, SOURCE, CALLBACK))

    def assert_rejected(self, packets):
        self.assert_result(packets, -120008)
        self.assertEqual([op(p) for p in packets], [0x3e81])

    def opened(self):
        self.assert_result(self.send('handle_request'), 0)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == SOURCE), 2)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == REWARD), 1)

    def peer_commit(self):
        peer = PurchaseStore(self.store.path, ACTOR, self.catalog.policies,
                             wall_clock=lambda: self.now, mono_clock=lambda: 100.)
        proposed = deepcopy(peer.state)
        proposed.wallets['bound_points'] += 13
        peer._deliver(proposed, Offer('gift.peer', 1001305, 1, 'points', 0, 1), 1)
        peer._commit(proposed)

    def pending(self):
        subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()), '--stage-pending', str(self.store.path)],
                       check=True, capture_output=True, text=True, timeout=30)

    def test_current_replays_and_cold_reload_return_current_inventory_without_consumption(self):
        self.opened()
        draft = deepcopy(self.store.state)
        draft.wallets['bound_points'] += 7
        self.store._commit(draft)
        self.mall._restore()
        for cold in (False, True):
            if cold:
                self.open()
            before = self.live(), self.files()
            with patch.object(self.store, '_commit', side_effect=AssertionError('replay must not write')):
                for entry in ('handle_request', 'replay_request'):
                    with self.subTest(cold=cold, entry=entry):
                        packets = self.send(entry)
                        self.assert_result(packets, 0)
                        self.assertTrue(all(p in packets for p in self.mall.snapshot_packets()))
                        self.assertEqual((self.live(), self.files()), before)

    def test_peer_update_rejects_both_replay_entries_without_old_snapshot(self):
        self.opened()
        self.peer_commit()
        before = self.live(), self.files()
        for entry in ('handle_request', 'replay_request'):
            with self.subTest(entry=entry):
                self.assert_rejected(self.send(entry))
                self.assertEqual((self.live(), self.files()), before)
        self.open()
        self.assert_result(self.send('replay_request'), 0)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 1001305), 1)

    def test_role_read_failure_rejects_both_entries_without_snapshot(self):
        self.opened()
        original = Path.open

        def fail_role(path, *args, **kwargs):
            if path == self.store.path:
                raise OSError('injected gift role read failure')
            return original(path, *args, **kwargs)

        before = self.live(), self.files()
        for entry in ('handle_request', 'replay_request'):
            with self.subTest(entry=entry), patch.object(Path, 'open', new=fail_role):
                self.assert_rejected(self.send(entry))
            self.assertEqual((self.live(), self.files()), before)

    def test_pending_transaction_recovers_before_replay_and_cold_reload_sees_peer_item(self):
        self.opened()
        self.pending()
        before = self.live()
        for entry in ('handle_request', 'replay_request'):
            with self.subTest(entry=entry):
                self.assert_rejected(self.send(entry))
                self.assertEqual(self.live(), before)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.open()
        before = self.live(), self.files()
        self.assert_result(self.send('replay_request'), 0)
        self.assertEqual((self.live(), self.files()), before)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 1001305), 1)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == REWARD), 1)

    def test_pending_recovery_io_failure_keeps_journal_and_rejects_both_entries(self):
        self.opened()
        self.pending()
        before = self.live(), self.files()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('injected gift recovery failure')):
            for entry in ('handle_request', 'replay_request'):
                with self.subTest(entry=entry):
                    self.assert_rejected(self.send(entry))
                    self.assertEqual((self.live(), self.files()), before)
        self.assert_rejected(self.send('replay_request'))
        self.open()
        self.assert_result(self.send('handle_request'), 0)

    def test_complete_career_session_replay_rejects_stale_receipt(self):
        from static import test_career_session_integration as fixture
        from native_local_server import ReplaySession
        base = fixture.CareerSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        session = base.session
        self.addCleanup(session.close)
        role = session.roles.roles[0]
        base.select(session, role)
        mall = session.active[2]
        store = mall.store
        store.wall_clock = lambda: self.now
        draft = deepcopy(store.state)
        draft.items = [i for i in draft.items if i.template_id != SOURCE]
        store._deliver(draft, Offer('gift.full-session', SOURCE, 1, 'points', 0, 0), 3)
        store._commit(draft)
        mall._restore()
        source, = [i for i in store.state.items if i.template_id == SOURCE]
        raw = request(tick=911, slot=source.position, actor=role['actor_id'], batch=1)[:-4] + struct.pack('>i', CALLBACK)
        replay = ReplaySession(fixture.CANDIDATE, handlers=[session])
        self.assert_result(replay.respond(raw), 0)
        session.advance_ranking()
        peer = PurchaseStore(store.path, role['actor_id'], mall.catalog.policies)
        draft = deepcopy(peer.state)
        draft.wallets['bound_points'] += 13
        peer._commit(draft)
        before = (deepcopy(store.state), deepcopy(mall.items.bag.items), store.path.read_bytes())
        with patch.object(session.gifts, '_receipt_reply', wraps=session.gifts._receipt_reply) as receipt:
            self.assert_rejected(replay.respond(raw))
        self.assertEqual(receipt.call_count, 1)
        self.assertEqual((store.state, mall.items.bag.items, store.path.read_bytes()), before)


if __name__ == '__main__':
    sys.addaudithook(temp_writes_only)
    if len(sys.argv) == 3 and sys.argv[1] == '--stage-pending':
        stage_pending(Path(sys.argv[2]))
    else:
        unittest.main()
