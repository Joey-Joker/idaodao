"""54D9共享次数的跨会话/真实开箱/pending核对；角色写入仅系统临时目录。"""
from copy import deepcopy
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from key_box_catalog import load_catalog
from native_identity_cook_boxes import COUNT_REQ, CookBoxes
from native_items import NormalItem
from native_key_boxes import KeyBoxes
from native_mall import Mall
from native_mall_catalog import MallCatalog
import native_inventory_store
import native_purchase_store as saves
from role_appearance_store import store_path
from static.test_key_boxes import ACTOR, NOW, error, request
from static.test_mall_key_box_receipt_freshness_20261126 import temp_writes_only


def query(actor=ACTOR):
    return struct.pack('>IIIIQI', 29, COUNT_REQ, 0, 7, actor, COUNT_REQ)+bytes(1)


class CounterHost(NS):
    @property
    def state(self):
        return self.mall.store.state.identity


def attach(path, actor, nonce, events):
    stock = [NormalItem(1001638, 5, 3, 7, flags=1), NormalItem(180960, 6, 3, 8)]
    effect = NS(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=lambda: 100.)
    owner = NS(actor=actor, save_path=path.with_name(path.name.removesuffix('.mall.json')+'.json'),
               bag=NS(items={(i.container, i.position): i for i in stock}, effect_handler=effect),
               transfers=NS(stack_limits={}))
    mall = Mall(owner, nonce, lambda *args, **fields: None, catalog=MallCatalog())
    emit = lambda kind, **fields: events.append((kind, fields))
    key = KeyBoxes(mall, dict(actor_id=actor, level=130), nonce, emit,
                   catalog=load_catalog(), randbelow=lambda total: 0, clock=lambda: NOW)
    host = CounterHost(c=NS(), mall=mall, emit=emit, clock=lambda: NOW)
    return mall, key, CookBoxes(host)


def peer_open(path, actor, pending=False):
    mall, handler, _ = attach(path, actor, 'shared-counter-external-session', [])
    box = next(item for item in mall.store.state.items if item.template_id == 1001638)
    raw = request(box_pos=box.position, tick=22, actor=actor)
    if pending:
        writer = native_inventory_store.atomic_replace

        def fail_role(source, target):
            if Path(target).resolve() == path.resolve():
                raise OSError('injected role write failure after durable counter journal')
            return writer(source, target)

        def journal_commit(proposed):
            with saves.purchase_save_guard:
                saves.commit_family_saves(path.parent, [(mall.store, proposed)])

        with patch.object(mall.store, '_commit', side_effect=journal_commit), patch(
                'native_inventory_store.atomic_replace', side_effect=fail_role):
            packets = handler.handle_request(0x7d97, raw)
        if error(packets) != -120008 or not (path.parent/saves._FAMILY_JOURNAL).is_file():
            raise AssertionError('real key-box proposal must leave durable pending journal')
        print(json.dumps(dict(pending=True, request_result=-120008)))
    else:
        packets = handler.handle_request(0x7d97, raw)
        if error(packets) != 0:
            raise AssertionError('external real key-box open failed')
        weekly = mall.store.state.identity['activities']['vitality_items']['counts']['27']['week_count']
        print(json.dumps(dict(pending=False, request_result=0, weekly=weekly)))


class SharedItemCounterFreshnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # 同时检查atomic_replace源和最终目标；覆盖角色档、journal及全部测试写入。
        sys.addaudithook(temp_writes_only)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='shared_item_counter_freshness_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = store_path(self.root, ACTOR)
        self.events = []
        self.open()
        self.assertEqual(error(self.key.handle_request(0x7d97, request())), 0)
        self.assertEqual(self.weekly(), 1)

    def open(self):
        self.mall, self.key, self.cook = attach(self.path, ACTOR, 'shared-counter-local', self.events)
        self.store = self.mall.store
        self.handlers = {'cook': self.cook, 'key': self.key}

    def weekly(self):
        return self.store.state.identity['activities']['vitality_items']['counts']['27']['week_count']

    def snapshot(self):
        return (deepcopy(self.store.state), deepcopy(self.mall.items.bag.items),
                self.path.read_bytes(), self.store.persisted_sha256)

    def external(self, pending=False, path=None, actor=ACTOR):
        command = [sys.executable, '-B', str(Path(__file__).resolve()),
                   '--pending-open' if pending else '--peer-open', str(path or self.path), str(actor)]
        completed = subprocess.run(command, check=True, capture_output=True, text=True)
        return json.loads(completed.stdout)

    def assert_counter(self, packets, weekly, actor=ACTOR):
        self.assertEqual(len(packets), 1)
        packet = packets[0]
        self.assertEqual(packet[:12], struct.pack('>III', 34, 0x54da, 0x54da))
        self.assertEqual(struct.unpack('>iIIHHHi', packet[12:]), (1, 27, NOW, weekly, weekly, 0, 0))

    def test_current_queries_preserve_exact_54da_layout_and_never_commit(self):
        before = self.snapshot()
        with patch.object(self.store, '_commit', side_effect=AssertionError('query must not commit')):
            for kind, handler in self.handlers.items():
                with self.subTest(handler=kind):
                    self.assert_counter(handler.handle_request(COUNT_REQ, query()), 1)
        self.assertEqual(self.snapshot(), before)

    def test_external_key_open_changes_weekly_count_and_old_queries_reject(self):
        self.assertEqual(self.external()['weekly'], 2)
        disk = json.loads(self.path.read_bytes())
        self.assertEqual(disk['identity']['activities']['vitality_items']['counts']['27']['week_count'], 2)
        self.assertEqual(self.weekly(), 1)
        before = self.snapshot()
        for kind, handler in self.handlers.items():
            with self.subTest(handler=kind):
                self.assertEqual(handler.handle_request(COUNT_REQ, query()), [])
        self.assertEqual(self.snapshot(), before)

    def pending_recovers_before_query(self, kind):
        self.assertTrue(self.external(pending=True)['pending'])
        journal = self.root/saves._FAMILY_JOURNAL
        self.assertTrue(journal.is_file())
        state, bag, _, digest = self.snapshot()
        self.assertEqual(self.handlers[kind].handle_request(COUNT_REQ, query()), [])
        self.assertFalse(journal.exists())
        self.assertEqual((self.store.state, self.mall.items.bag.items, self.store.persisted_sha256), (state, bag, digest))
        self.assertEqual(json.loads(self.path.read_bytes())['identity']['activities']['vitality_items']['counts']['27']['week_count'], 2)
        self.open()
        self.assertEqual(self.weekly(), 2)
        self.assert_counter(self.handlers[kind].handle_request(COUNT_REQ, query()), 2)

    def test_pending_real_open_recovers_before_cook_query_and_cold_reload(self):
        self.pending_recovers_before_query('cook')

    def test_pending_real_open_recovers_before_key_query_and_cold_reload(self):
        self.pending_recovers_before_query('key')

    def test_pending_recovery_write_failure_returns_no_counter_and_preserves_journal(self):
        self.external(pending=True)
        before = self.snapshot()
        journal = self.root/saves._FAMILY_JOURNAL
        pending = journal.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('injected pending recovery failure')):
            for kind, handler in self.handlers.items():
                with self.subTest(handler=kind):
                    self.assertEqual(handler.handle_request(COUNT_REQ, query()), [])
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(journal.read_bytes(), pending)

    def test_role_read_failure_returns_no_fabricated_54da(self):
        before = self.snapshot()
        original = Path.open

        def fail_role(path, *args, **kwargs):
            if path.resolve() == self.path.resolve():
                raise OSError('injected shared-counter role read failure')
            return original(path, *args, **kwargs)

        with patch.object(Path, 'open', new=fail_role):
            for kind, handler in self.handlers.items():
                with self.subTest(handler=kind):
                    self.assertEqual(handler.handle_request(COUNT_REQ, query()), [])
        self.assertEqual(self.snapshot(), before)

    def test_cold_reload_reads_external_count_without_regrant_or_query_write(self):
        self.assertEqual(self.external()['weekly'], 2)
        self.open()
        self.assertEqual(self.weekly(), 2)
        self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == 432130101), 6)
        before = self.snapshot()
        for handler in self.handlers.values():
            self.assert_counter(handler.handle_request(COUNT_REQ, query()), 2)
        self.assertEqual(self.snapshot(), before)

    def test_complete_career_route_uses_identity_cook_first_then_key_fallback(self):
        from static.test_career_session_integration import CareerSessionTests
        from gm_core import execute
        from native_role_store import save_roles
        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        (case.root/'offline_identity_rules.json').write_bytes((ROOT/'offline_identity_rules.json').read_bytes())
        session = case.session
        role = session.roles.roles[0]
        role['level'] = 130
        save_roles(case.root/'offline_roles.json', [role])
        case.select(session, role)
        self.assertIsNotNone(session.identity)
        actor = role['actor_id']
        mall = session.active[2]
        execute(mall, dict(action='grant', template_id=1001638, count=3, bound=1), 'e'*32)
        execute(mall, dict(action='grant', template_id=180960, count=3, bound=0), 'f'*32)
        box = next(item for item in mall.store.state.items if item.template_id == 1001638)
        session.key_boxes.randbelow = lambda total: 0
        session.key_boxes.clock = lambda: NOW
        session.identity.clock = lambda: NOW
        self.assertEqual(error(session.handle_request(0x7d97, request(box_pos=box.position, actor=actor))), 0)
        cook = session.identity.cook_boxes
        with patch.object(cook, 'handle_request', wraps=cook.handle_request) as front, patch.object(
                session.key_boxes, 'handle_request', wraps=session.key_boxes.handle_request) as fallback:
            self.assert_counter(session.handle_request(COUNT_REQ, query(actor)), 1)
            front.assert_called_once()
            fallback.assert_not_called()
        self.assertEqual(self.external(path=mall.store.path, actor=actor)['weekly'], 2)
        with patch.object(session.key_boxes, 'handle_request', wraps=session.key_boxes.handle_request) as fallback:
            self.assertEqual(session.handle_request(COUNT_REQ, query(actor)), [])
            fallback.assert_not_called()
        session.identity = None
        with patch.object(session.key_boxes, 'handle_request', wraps=session.key_boxes.handle_request) as fallback:
            self.assertEqual(session.handle_request(COUNT_REQ, query(actor)), [])
            fallback.assert_called_once()


if __name__ == '__main__':
    sys.addaudithook(temp_writes_only)
    if len(sys.argv) == 4 and sys.argv[1] in ('--peer-open', '--pending-open'):
        peer_open(Path(sys.argv[2]), int(sys.argv[3]), sys.argv[1] == '--pending-open')
    else:
        unittest.main()
