"""词缀真实consumer查询/回执新鲜度回归；角色和journal写入仅系统临时目录。"""
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace as NS
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import affix_protocol as protocol
import native_affix
import native_inventory_store
import native_purchase_store as saves
from native_cultivation import Cultivation
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from role_appearance_store import store_path
from static.test_mall_key_box_receipt_freshness_20261126 import temp_writes_only

ACTOR = 281475032260659
NONCE = 'affix-snapshot-local-20261126'
OBSERVATIONS = []
SOURCES = ('native_affix.py', 'native_affix_refine.py', 'native_cultivation.py',
           'native_purchase_store.py', 'native_items.py',
           'affix_protocol.py', 'native_mall.py', 'native_fashion_dye.py')


def source_hashes():
    return {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in SOURCES}


def request(mid, body, tick=1):
    return struct.pack('>IIIIQI', 28+len(body), mid, 0, tick, ACTOR, mid)+body


def load(tick=1):
    return request(0x45dd, struct.pack('>iiii', 2, 9, 0, 0), tick)


def unload(tick=50):
    return request(0x45e3, struct.pack('>ii', 0, 0), tick)


def single(position=7, tick=2):
    return request(0x4342, struct.pack('>BH', 2, position), tick)


def confirm(position, tick=51):
    return request(0x4344, struct.pack('>BHB', 2, position, 0), tick)


def repeated(position=7, guid=5, count=2, tick=2):
    return request(0x4377, struct.pack('>BHQi', 2, position, guid, count), tick)


def discard(batch, position, tick=51):
    return request(0x4379, struct.pack('>BHQiB', 2, position, batch['guid'], 0, 0), tick)


def queries():
    return [request(0x45e1, b'\0', 81), request(0x4346, bytes(4), 82),
            request(0x437b, bytes(4), 83)]


def packet_id(raw):
    return int.from_bytes(raw[4:8], 'big')


def wire(reply, mid):
    return next(raw for raw in reply if packet_id(raw) == mid)


def card_rows(store):
    return [asdict(item) for item in store.state.items]


def pending_card(store):
    return next(item for item in store.state.items if item.subtype == 15)


class Tickets:
    def __init__(self, *values):
        self.values = iter(values)

    def randrange(self, limit):
        value = next(self.values)
        if not 0 <= value < limit:
            raise AssertionError((value, limit))
        return value


def attach(root, nonce=NONCE, events=None):
    path = store_path(root, ACTOR)
    initial = [NormalItem(500010020, 5, 3, 7), NormalItem(150241, 6, 12, 8, flags=1),
               NormalItem(500010010, 9, 1, 9)]
    effect = NS(powers={0: (100, 280), 1: (100, 500)}, ready_at={}, clock=lambda: 100.)
    owner = NS(actor=ACTOR, save_path=path.with_name(path.name.removesuffix('.mall.json')+'.json'),
               bag=NS(items={(i.container, i.position): i for i in initial}, effect_handler=effect),
               transfers=NS(stack_limits={}))
    emit = lambda kind, **fields: events.append((kind, fields)) if events is not None else None
    mall = Mall(owner, nonce, emit, catalog=MallCatalog())
    if not path.exists():
        mall.persist()
    role = dict(actor_id=ACTOR, career=5, level=200)
    engine = Cultivation(mall, role, nonce, emit, adapters={'affix': native_affix.adapter(role)})
    return mall, engine


def send(engine, raw):
    return engine.handle_request(packet_id(raw), raw)


def checked(engine, raw, reply_mid):
    reply = send(engine, raw)
    if struct.unpack_from('>i', wire(reply, reply_mid), 12)[0] != 0:
        raise AssertionError('real affix request rejected: '+str(reply_mid))
    return reply


def peer_action(root, action, pending):
    mall, engine = attach(root, 'affix-snapshot-external-20261126')
    store = mall.store
    if action.startswith('advance_'):
        checked(engine, unload(), 0x45e4)
    if action.endswith('single'):
        active = pending_card(store)
        raw, mid = confirm(active.position), 0x4345
        if action.startswith('advance_'):
            checked(engine, raw, mid)
            raw, mid = single(tick=52), 0x4343
    else:
        batch = store.state.cultivation['affix']['repeated']
        source = next(item for item in store.state.items if item.guid == batch['guid'])
        raw, mid = discard(batch, source.position), 0x437a
        if action.startswith('advance_'):
            raw, mid = repeated(count=1, tick=52), 0x4378
    writer = native_inventory_store.atomic_replace

    def fail_role(source, target):
        if Path(target).resolve() == store.path.resolve():
            raise OSError('injected affix role write failure after durable journal')
        return writer(source, target)

    def journal_commit(proposed):
        with saves.purchase_save_guard:
            saves.commit_family_saves(root, [(store, proposed)])

    with patch('native_affix_refine.random.Random', return_value=Tickets(0, 0, 9)):
        if pending:
            with patch.object(store, '_commit', side_effect=journal_commit), patch(
                    'native_inventory_store.atomic_replace', side_effect=fail_role):
                reply = send(engine, raw)
            if struct.unpack_from('>i', wire(reply, mid), 12)[0] != -120008:
                raise AssertionError('durable pending request must return the original failure response')
            if not (root/saves._FAMILY_JOURNAL).is_file():
                raise AssertionError('pending journal missing')
        else:
            checked(engine, raw, mid)
    return dict(action=action, pending=pending)


class AffixSnapshotFreshnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.addaudithook(temp_writes_only)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='mall_affix_snapshot_')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.events = []
        self.mall, self.engine = attach(self.root, events=self.events)
        self.store = self.mall.store
        self.path = self.store.path

    def warm(self, mode='single'):
        self.mode = mode
        self.load_raw = load()
        checked(self.engine, self.load_raw, 0x45de)
        self.draw_raw = single() if mode == 'single' else repeated()
        draws = Tickets(0, 0, 0) if mode == 'single' else Tickets(0, 0, 0, 0, 0, 0)
        with patch('native_affix_refine.random.Random', return_value=draws):
            checked(self.engine, self.draw_raw, 0x4343 if mode == 'single' else 0x4378)

    def snapshot(self):
        return (deepcopy(self.store.state), deepcopy(self.mall.items.bag.items),
                self.path.read_bytes(), self.store.persisted_sha256)

    def external(self, action, pending=False):
        result = subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()),
                                 '--peer', str(self.root), action, str(int(pending))],
                                check=True, capture_output=True, text=True)
        return json.loads(result.stdout)

    def old_packets(self):
        return [send(self.engine, raw) for raw in [*queries(), self.load_raw, self.draw_raw]]

    def assert_local_snapshots(self, replies):
        progress = self.store.state.cultivation['affix']
        info, luck = native_affix.initial(ACTOR, progress)
        from native_affix_refine import pending_notification, repeated_snapshot
        role = dict(inventory=card_rows(self.store))
        batch = repeated_snapshot(role, progress)
        self.assertEqual(replies[0], [info, luck])
        self.assertEqual(replies[1], [luck])
        self.assertEqual(replies[2], [batch])
        for replay in replies[3:]:
            self.assertEqual(wire(replay, 0x45e2), info)
            self.assertEqual(wire(replay, 0x4347), luck)
            for raw in self.mall.snapshot_packets():
                self.assertIn(raw, replay)
        self.assertEqual(struct.unpack_from('>i', wire(replies[3], 0x45de), 12)[0], 0)
        if self.mode == 'single':
            for notification in pending_notification(role, progress):
                self.assertIn(notification, replies[4])
        else:
            self.assertEqual(wire(replies[4], 0x437c), batch)

    def assert_rejected_snapshots(self, replies):
        self.assertEqual(replies[0], [protocol.info([], error=-120008)])
        self.assertEqual(replies[1:3], [[], []])
        self.assertEqual(replies[3], [protocol.result('load', -120008)])
        if self.mode == 'single':
            expected = protocol.refine_result(0, 0, {}, error=-120008)
        else:
            expected = protocol.repeated_refine_result([], 5, 2, 7, {}, error=-120008)
        self.assertEqual(replies[4], [expected])

    def record(self, **fields):
        OBSERVATIONS.append(dict(test=self._testMethodName, **fields))

    def test_current_layout_and_replay_do_not_commit_or_redraw(self):
        self.warm()
        before = self.snapshot()
        with patch.object(self.store, '_commit', side_effect=AssertionError('unexpected commit')), patch(
                'native_affix_refine.random.Random', side_effect=AssertionError('unexpected redraw')):
            replies = self.old_packets()
        self.assert_local_snapshots(replies)
        self.assertEqual([len(raw) for raw in replies[0]], [282, 412])
        self.assertEqual(len(replies[2][0]), 27)
        self.assertEqual(len(wire(replies[4], 0x4343)), 428)
        self.assertEqual(self.snapshot(), before)
        self.record(status='healthy_control', lengths=[282, 412, 27, 428])

    def test_external_single_commit_rejects_old_info_luck_candidate_and_bag(self):
        self.warm()
        old_card = pending_card(self.store)
        self.external('advance_single')
        disk = json.loads(self.path.read_bytes())
        latest = disk['cultivation']['affix']
        self.assertEqual(latest['slots'], {})
        self.assertEqual(latest['luck']['1:2'], 2)
        self.assertEqual(self.store.state.cultivation['affix']['luck']['1:2'], 1)
        disk_card = next(row for row in disk['items'] if row['subtype'] == 15)
        self.assertNotEqual(disk_card['guid'], old_card.guid)
        before = self.snapshot()
        with patch.object(self.store, '_commit', side_effect=AssertionError('query/replay committed')):
            replies = self.old_packets()
        self.assert_rejected_snapshots(replies)
        self.assertEqual(self.snapshot(), before)
        self.record(status='fixed_real_owner', old_slots={'0:0': 500010010}, new_slots={},
                    luck_old=1, luck_disk=2, old_candidate_guid=old_card.guid,
                    disk_candidate_guid=disk_card['guid'],
                    rejected_stale_messages=['45E2', '4347', '4343', '3E82'])

    def test_external_batch_commit_rejects_old_437c(self):
        self.warm('repeated')
        old_batch = deepcopy(self.store.state.cultivation['affix']['repeated'])
        self.external('advance_repeated')
        latest = json.loads(self.path.read_bytes())['cultivation']['affix']
        self.assertNotEqual(latest['repeated']['guid'], old_batch['guid'])
        self.assertEqual(len(latest['repeated']['candidates']), 1)
        self.assertEqual(len(old_batch['candidates']), 2)
        before = self.snapshot()
        replies = self.old_packets()
        self.assert_rejected_snapshots(replies)
        self.assertEqual(self.snapshot(), before)
        self.record(status='fixed_real_owner', old_count=2, disk_count=1,
                    old_guid=old_batch['guid'], disk_guid=latest['repeated']['guid'], rejected_stale_messages=['437C'])

    def pending_recovers_before_response(self, mode):
        self.warm(mode)
        self.external('discard_'+mode, pending=True)
        journal = self.root/saves._FAMILY_JOURNAL
        before_state, before_bag, before_disk, before_digest = self.snapshot()
        self.assert_rejected_snapshots(self.old_packets())
        self.assertFalse(journal.exists())
        self.assertNotEqual(self.path.read_bytes(), before_disk)
        self.assertEqual((self.store.state, self.mall.items.bag.items, self.store.persisted_sha256),
                         (before_state, before_bag, before_digest))
        cold, engine = attach(self.root)
        self.assertFalse(any(row.subtype == 15 for row in cold.store.state.items))
        self.assertNotIn('repeated', cold.store.state.cultivation['affix'])
        self.assertNotIn(0x4343, [packet_id(raw) for raw in send(engine, self.draw_raw)])
        self.record(status='fixed_real_owner', mode=mode,
                    recovered_before_query_or_receipt=True, old_session_rejected=True, cold_reload_fresh=True)

    def test_single_pending_journal_recovers_before_query_and_replay(self):
        self.pending_recovers_before_response('single')

    def test_batch_pending_journal_recovers_before_query_and_replay(self):
        self.pending_recovers_before_response('repeated')

    def test_role_read_failure_rejects_queries_and_receipts(self):
        self.warm()
        before = self.snapshot()
        original = Path.open
        attempts = []

        def fail_role(path, *args, **kwargs):
            if path.resolve() == self.path.resolve():
                attempts.append(str(path))
                raise OSError('injected affix role read failure')
            return original(path, *args, **kwargs)

        with patch.object(Path, 'open', new=fail_role):
            self.assert_rejected_snapshots(self.old_packets())
        self.assertEqual(len(attempts), 5)
        self.assertEqual(self.snapshot(), before)
        self.record(status='fixed_real_owner', rejected_query_and_replay_role_reads=5)

    def test_pending_recovery_failure_rejects_and_preserves_journal(self):
        self.warm()
        self.external('discard_single', pending=True)
        journal = self.root/saves._FAMILY_JOURNAL
        pending = journal.read_bytes()
        before = self.snapshot()
        writer = native_inventory_store.atomic_replace
        attempts = []

        def fail_role(source, target):
            self.assertTrue(Path(target).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()))
            if Path(target).resolve() == self.path.resolve():
                attempts.append(str(target))
                raise OSError('injected affix pending recovery failure')
            return writer(source, target)

        with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
            self.assert_rejected_snapshots(self.old_packets())
        self.assertEqual(len(attempts), 5)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(journal.read_bytes(), pending)
        self.record(status='fixed_real_owner', rejected_query_and_replay_recovery_attempts=5,
                    journal_preserved=True)

    def test_previously_guarded_new_mutations_still_reject_external_commit(self):
        self.warm()
        active = pending_card(self.store)
        self.external('advance_single')
        before = self.snapshot()
        with patch.object(self.store, 'assert_current_save', wraps=self.store.assert_current_save) as guard, patch.object(
                self.store, '_commit', side_effect=AssertionError('stale mutation committed')):
            for raw, mid in [(unload(tick=91), 0x45e4), (confirm(active.position, tick=92), 0x4345)]:
                reply = send(self.engine, raw)
                self.assertEqual([packet_id(row) for row in reply], [mid])
                self.assertEqual(struct.unpack_from('>i', reply[0], 12)[0], -120008)
            self.assertEqual(guard.call_count, 2)
        self.assertEqual(self.snapshot(), before)
        self.record(status='excluded_already_guarded', actions=['unload', 'confirm_refine'],
                    now_rejected_at_entry_guard_calls=2, commits=0, stale_snapshots=0)

    def test_cold_reload_and_receipt_replay_reflect_external_saved_state(self):
        self.warm()
        self.external('advance_single')
        mall, engine = attach(self.root)
        before = mall.store.path.read_bytes()
        self.assertEqual(mall.store.state.cultivation['affix']['slots'], {})
        self.assertEqual(mall.store.state.cultivation['affix']['luck']['1:2'], 2)
        with patch.object(mall.store, '_commit', side_effect=AssertionError('cold replay wrote')), patch(
                'native_affix_refine.random.Random', side_effect=AssertionError('cold replay drew')):
            reply = send(engine, self.draw_raw)
        active = pending_card(mall.store)
        self.assertEqual(struct.unpack_from('>Q', wire(reply, 0x4343), 20)[0], active.guid)
        self.assertEqual(mall.store.path.read_bytes(), before)
        self.record(status='healthy_control', cold_luck=2, replay_candidate_guid=active.guid, writes=0)

    def test_all_ten_affix_mids_read_check_before_quote_and_keep_error_layouts(self):
        self.warm()
        active = pending_card(self.store)
        batch = dict(guid=5)
        rows = [
            (single(), [protocol.refine_result(0, 0, {}, error=-120008)]),
            (confirm(active.position), [protocol.confirm_result(False, -120008)]),
            (queries()[1], []),
            (repeated(), [protocol.repeated_refine_result([], 5, 2, 7, {}, error=-120008)]),
            (discard(batch, 7), [protocol.repeated_operation_result([], 5, 2, 7, False, error=-120008)]),
            (queries()[2], []),
            (request(0x45db, struct.pack('>iii', 2, 7, 0)), [protocol.upgrade_result(2, 7, -120008)]),
            (load(), [protocol.result('load', -120008)]),
            (queries()[0], [protocol.info([], error=-120008)]),
            (unload(), [protocol.result('unload', -120008)]),
        ]
        self.assertEqual({packet_id(raw) for raw, _ in rows}, protocol.REQUESTS)
        before = self.snapshot()
        original_open = Path.open
        attempts = []

        def fail_role(path, *args, **kwargs):
            if path.resolve() == self.path.resolve():
                attempts.append(str(path))
                raise OSError('injected affix role read failure')
            return original_open(path, *args, **kwargs)

        with patch.object(Path, 'open', new=fail_role), patch.object(
                self.engine.adapters['affix'], 'quote', side_effect=AssertionError('quote before read guard')):
            for raw, expected in rows:
                with self.subTest(mid=f'{packet_id(raw):04X}'):
                    self.assertEqual(send(self.engine, raw), expected)
        self.assertEqual(len(attempts), 10)
        self.assertEqual(self.snapshot(), before)
        self.record(status='fixed_real_owner', checked_mids=[f'{packet_id(raw):04X}' for raw, _ in rows],
                    role_read_attempts=10, quote_calls=0, original_error_layouts_preserved=True,
                    query_luck_and_repeated_no_fabricated_response=True)

    def test_late_successful_single_and_confirm_receipts_send_current_candidate(self):
        self.warm()
        old = pending_card(self.store)
        confirmed = confirm(old.position, tick=90)
        checked(self.engine, confirmed, 0x4345)
        with patch('native_affix_refine.random.Random', return_value=Tickets(0, 0, 9)):
            checked(self.engine, single(tick=91), 0x4343)
        active = pending_card(self.store)
        self.assertNotEqual(active.guid, old.guid)
        before = self.snapshot()
        with patch.object(self.store, '_commit', side_effect=AssertionError('late receipt wrote')), patch(
                'native_affix_refine.random.Random', side_effect=AssertionError('late receipt drew')):
            self.assert_local_snapshots(self.old_packets())
            confirm_reply = send(self.engine, confirmed)
        self.assertEqual(struct.unpack_from('>Q', wire(confirm_reply, 0x4343), 20)[0], active.guid)
        self.assertEqual(self.snapshot(), before)
        self.record(status='healthy_control', old_guid=old.guid, current_guid=active.guid,
                    late_draw_and_confirm_receipts_current=True, commits=0, redraws=0)


if __name__ == '__main__':
    sys.addaudithook(temp_writes_only)
    if len(sys.argv) > 1 and sys.argv[1] == '--peer':
        print(json.dumps(peer_action(Path(sys.argv[2]), sys.argv[3], bool(int(sys.argv[4])))))
    else:
        before = source_hashes()
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(AffixSnapshotFreshnessTests)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        print(json.dumps(dict(tests=result.testsRun, failures=len(result.failures), errors=len(result.errors),
                              observations=OBSERVATIONS, sources_before=before, sources_after=source_hashes()),
                         ensure_ascii=False))
        sys.exit(not result.wasSuccessful())
