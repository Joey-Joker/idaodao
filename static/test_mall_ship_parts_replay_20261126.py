"""船只配件入库回执新鲜度；全部角色写入限定系统临时目录。"""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_items import build_update
from native_purchase_store import Offer, PurchaseStore
import native_inventory_store
import native_purchase_store as saves
import native_ship_parts
from role_appearance_store import store_path
from static.test_native_gifts import ACTOR, op, request

TEMP_ROOT = Path(tempfile.gettempdir()).resolve()
PART, PEER_ITEM, CALLBACK = 9100012, 1001305, 73
NONCE = 'ship-parts-replay-20261126'
OBSERVATIONS = {}
WRITE_TARGETS = set()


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
    for value in paths:
        if isinstance(value, (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(value)).resolve()
            if not path.is_relative_to(TEMP_ROOT):
                raise PermissionError('船只配件测试禁止写系统临时目录外：' + str(path))
            WRITE_TARGETS.add(str(path))


def external_proposal(peer):
    draft = deepcopy(peer.state)
    draft.wallets['bound_points'] += 13
    peer._deliver(draft, Offer('ship.parts.external', PEER_ITEM, 1, 'points', 0, 1), 1)
    return draft


def stage_pending(path, actor):
    peer = PurchaseStore(path, actor, MallCatalog().policies)
    original = native_inventory_store.atomic_replace

    def fail_role(source, target):
        if Path(target) == path:
            raise OSError('ship parts fixture interrupted after durable family journal')
        return original(source, target)

    with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
        try:
            with saves.purchase_save_guard:
                saves.commit_family_saves(path.parent, [(peer, external_proposal(peer))])
        except saves.FamilySavePending:
            pass
        else:
            raise AssertionError('Expected a real durable FamilySavePending')
    journal = path.parent / saves._FAMILY_JOURNAL
    rows = json.loads(journal.read_bytes())
    assert len(rows) == 1 and rows[0][0] == actor
    return dict(actor=actor, before_sha256=rows[0][1], after_sha256=rows[0][2],
                journal_sha256=hashlib.sha256(journal.read_bytes()).hexdigest(),
                write_targets=sorted(WRITE_TARGETS))


class ShipPartsReplayContract:
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def seed(self):
        draft = deepcopy(self.store.state)
        for flags in (0, 1):
            self.store._deliver(draft, Offer('ship.parts.source.' + str(flags), PART, 1, 'points', 0, flags), 1)
        self.store._commit(draft)
        self.mall._restore()
        self.sources = sorted((i for i in self.store.state.items if i.template_id == PART), key=lambda i: i.flags)
        self.assertEqual([i.flags for i in self.sources], [0, 1])
        self.raw = self.use_request(self.sources[0].position, 601)
        self.assertTrue(self.store.path.resolve().is_relative_to(TEMP_ROOT))

    def use_request(self, position, tick):
        return request(tick=tick, slot=position, actor=self.store.actor, batch=1)[:-4] + struct.pack('>i', CALLBACK)

    def live(self):
        return deepcopy(self.store.state), deepcopy(self.mall.items.bag.items), self.store.persisted_sha256

    def files(self):
        journal = self.store.path.parent / saves._FAMILY_JOURNAL
        return self.store.path.read_bytes(), journal.read_bytes() if journal.exists() else None

    def send(self, label, raw=None):
        before = self.live()
        fact = {'entry': self.ENTRY}
        OBSERVATIONS[self.id() + '.' + label] = fact
        try:
            if self.ENTRY == 'consumer':
                replies = native_ship_parts.handle(self.coordinator, self.raw if raw is None else raw)
            else:
                with patch.object(native_ship_parts, 'handle', wraps=native_ship_parts.handle) as consumer:
                    replies = self.replay.respond(self.raw if raw is None else raw)
                fact['production_consumer_calls'] = consumer.call_count
                self.assertEqual(consumer.call_count, 1)
            fact.update(opcodes=[hex(op(p)) for p in replies],
                        results=[list(struct.unpack_from('>BiIi', p, 12)) for p in replies if op(p) == 0x3e81],
                        result_hex=[p.hex() for p in replies if op(p) == 0x3e81],
                        absolute_inventory_sent=any(op(p) in (0x6f5, 0x3e82) for p in replies),
                        warehouse_snapshot_sent=build_update(self.store.state.ship_parts) in replies)
            for packet in replies:
                self.assertEqual(int.from_bytes(packet[:4], 'big'), len(packet))
            return replies
        except (ValueError, OSError) as error:
            fact.update(raised=type(error).__name__, message=str(error))
            raise
        finally:
            fact.update(in_memory_unchanged=self.live() == before,
                        journal_exists=(self.store.path.parent / saves._FAMILY_JOURNAL).exists())

    def assert_result(self, packets, error):
        result, = [p for p in packets if op(p) == 0x3e81]
        self.assertEqual(struct.unpack_from('>BiIi', result, 12), (3, error, PART, CALLBACK))

    def assert_rejected(self, packets):
        self.assert_result(packets, native_ship_parts.REJECTED)
        self.assertEqual([op(p) for p in packets], [0x1343, 0x3e81])

    def deposit(self):
        self.assert_result(self.send('deposit'), 0)
        self.assertEqual(len(self.store.state.ship_parts), 1)
        self.assertEqual((self.store.state.ship_parts[0].guid, self.store.state.ship_parts[0].flags),
                         (self.sources[0].guid, self.sources[0].flags))

    def peer_commit(self):
        peer = PurchaseStore(self.store.path, self.store.actor, self.catalog.policies)
        peer._commit(external_proposal(peer))
        return peer

    def pending(self):
        process = subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()),
                                  '--stage-pending', str(self.store.path), str(self.store.actor)],
                                 check=True, capture_output=True, text=True, encoding='utf-8', timeout=45)
        fact = json.loads(process.stdout)
        journal = self.store.path.parent / saves._FAMILY_JOURNAL
        self.assertEqual(hashlib.sha256(journal.read_bytes()).hexdigest(), fact['journal_sha256'])
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), fact['before_sha256'])
        OBSERVATIONS[self.id() + '.pending'] = dict(external_process=True, **fact)
        return journal

    def fail_reads(self):
        original = Path.open
        self.read_attempts = 0

        def fail_role(path, *args, **kwargs):
            if path == self.store.path:
                self.read_attempts += 1
                raise OSError('ship parts authoritative role read failure')
            return original(path, *args, **kwargs)
        return patch.object(Path, 'open', new=fail_role)

    def test_current_deposit_exact_replay_and_cold_load(self):
        self.deposit()
        bound = self.sources[1]
        self.assert_result(self.send('bound_deposit', self.use_request(bound.position, 602)), 0)
        self.assertEqual([(i.guid, i.flags) for i in self.store.state.ship_parts],
                         [(i.guid, i.flags) for i in self.sources])
        draft = deepcopy(self.store.state)
        self.store._deliver(draft, Offer('ship.parts.reused', PART, 1, 'points', 0, 1), 1)
        self.store._commit(draft)
        self.mall._restore()
        reused = self.mall.items.bag.items[(2, self.sources[0].position)]
        before = self.live(), self.files()
        with patch.object(self.store, '_commit', side_effect=AssertionError('receipt replay must not commit')):
            replies = self.send('exact_replay_reused_slot')
        self.assert_result(replies, 0)
        self.assertIn(build_update(self.store.state.ship_parts), replies)
        self.assertEqual((self.live(), self.files()), before)
        warehouse = deepcopy(self.store.state.ship_parts)
        self.cold_load()
        self.assertEqual(self.store.state.ship_parts, warehouse)
        self.assertEqual(self.mall.items.bag.items[(2, reused.position)], reused)
        if self.ENTRY == 'consumer':
            before = self.live(), self.files()
            self.assert_result(self.send('cold_same_nonce_exact_replay'), 0)
            self.assertEqual((self.live(), self.files()), before)
        else:
            from static.test_career_session_integration import partner_request
            role = self.session.role
            ready = partner_request(0xd47, self.store.actor, struct.pack('>III', role['map_id'], 0, 0))
            self.assertIn(build_update(warehouse), self.session.handle_request(0xd47, ready))

    def test_external_commit_replay_rejects_without_old_snapshot(self):
        self.deposit()
        peer = self.peer_commit()
        before = self.live(), self.files()
        self.assert_rejected(self.send('stale_replay'))
        self.assertEqual((self.live(), self.files()), before)
        self.assertNotEqual(self.store.state.wallets, peer.state.wallets)
        self.cold_load()
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == PEER_ITEM), 1)
        self.assertEqual(len(self.store.state.ship_parts), 1)

    def test_pending_replay_recovers_then_rejects_without_old_snapshot(self):
        self.deposit()
        journal = self.pending()
        before = self.live()
        self.assert_rejected(self.send('pending_replay'))
        self.assertEqual(self.live(), before)
        self.assertFalse(journal.exists())
        self.cold_load()
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == PEER_ITEM), 1)
        self.assertEqual(len(self.store.state.ship_parts), 1)

    def test_role_read_failure_replay_rejects_without_old_snapshot(self):
        self.deposit()
        before = self.live(), self.files()
        with self.fail_reads():
            replies = self.send('read_failure_replay')
        OBSERVATIONS[self.id() + '.read_failure_replay']['authoritative_read_attempts'] = self.read_attempts
        self.assert_rejected(replies)
        self.assertGreater(self.read_attempts, 0)
        self.assertEqual((self.live(), self.files()), before)
        self.assert_result(self.send('read_restored_replay'), 0)

    def test_pending_recovery_failure_keeps_journal_until_retry(self):
        self.deposit()
        journal = self.pending()
        before = self.live(), self.files()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('ship parts journal recovery interrupted')):
            self.assert_rejected(self.send('recovery_failure_replay'))
        self.assertEqual((self.live(), self.files()), before)
        self.assertTrue(journal.exists())
        self.assert_rejected(self.send('recovery_restored_stale_replay'))
        self.assertFalse(journal.exists())
        self.cold_load()
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == PEER_ITEM), 1)
        self.assertEqual(len(self.store.state.ship_parts), 1)

    def test_new_deposit_read_and_write_failures_preserve_source_and_retry(self):
        before = self.live(), self.files()
        with self.fail_reads():
            replies = self.send('new_request_read_failure')
        self.assert_rejected(replies)
        self.assertGreater(self.read_attempts, 0)
        self.assertEqual((self.live(), self.files()), before)
        original = native_inventory_store.atomic_replace

        def fail_role(source, target):
            if Path(target) == self.store.path:
                raise OSError('ship parts new request write failure')
            return original(source, target)
        with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
            self.assert_rejected(self.send('new_request_write_failure'))
        self.assertEqual((self.live(), self.files()), before)
        self.assert_result(self.send('new_request_retry'), 0)
        self.assertEqual(len(self.store.state.ship_parts), 1)


class ShipPartsConsumerReplayTests(ShipPartsReplayContract, unittest.TestCase):
    ENTRY = 'consumer'

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='ship_parts_consumer_')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.open()
        self.seed()

    def open(self):
        effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=lambda: 100.)
        owner = SimpleNamespace(actor=ACTOR, save_path=store_path(self.root, ACTOR).with_suffix('').with_suffix('.json'),
                                bag=SimpleNamespace(items={}, effect_handler=effect),
                                transfers=SimpleNamespace(stack_limits={}))
        self.mall = Mall(owner, NONCE, lambda *a, **kw: None, catalog=self.catalog)
        self.store = self.mall.store
        self.coordinator = SimpleNamespace(active=(None, None, self.mall), role={'level': 140})

    def cold_load(self):
        old = self.store
        self.open()
        self.assertIsNot(old, self.store)


class ShipPartsCareerReplayTests(ShipPartsReplayContract, unittest.TestCase):
    ENTRY = 'ReplaySession/CareerSession'

    def setUp(self):
        from static import test_career_session_integration as fixture
        self.fixture = fixture
        self.base = fixture.CareerSessionTests()
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        self.session = self.base.session
        self.addCleanup(lambda: self.session.close())
        self.role = self.session.roles.roles[0]
        self.attach()
        self.seed()

    def attach(self):
        from native_local_server import ReplaySession
        self.base.select(self.session, self.role)
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.root = self.store.path.parent
        self.replay = ReplaySession(self.fixture.CANDIDATE, handlers=[self.session])

    def cold_load(self):
        old = self.store
        self.session.close()
        self.session = self.base.fresh()
        self.base.login(self.session)
        self.attach()
        self.assertIsNot(old, self.store)


if __name__ == '__main__':
    sys.addaudithook(temp_writes_only)
    if len(sys.argv) == 4 and sys.argv[1] == '--stage-pending':
        print(json.dumps(stage_pending(Path(sys.argv[2]), int(sys.argv[3])), ensure_ascii=False))
    else:
        suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        print('SHIP_PARTS_SUMMARY=' + json.dumps(dict(tests=result.testsRun,
              failures=[dict(test=t.id(), traceback=trace) for t, trace in result.failures],
              errors=[dict(test=t.id(), traceback=trace) for t, trace in result.errors],
              skipped=[dict(test=t.id(), reason=reason) for t, reason in result.skipped]), ensure_ascii=False))
        print('SHIP_PARTS_OBSERVATIONS=' + json.dumps(OBSERVATIONS, ensure_ascii=False))
        print('SHIP_PARTS_WRITES=' + json.dumps(sorted(WRITE_TARGETS), ensure_ascii=False))
        raise SystemExit(not result.wasSuccessful())
