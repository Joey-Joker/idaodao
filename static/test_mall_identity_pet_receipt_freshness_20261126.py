"""口粮/续命丹成功回执新鲜度；所有角色和日志仅写系统Temp。"""
from copy import deepcopy
import hashlib
import json
import mmap
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'static'))
DUMP_PATH = ROOT.parents[1] / 'analysis/protect/out/client_text_nr2.bin'
read_bytes = Path.read_bytes


def fixture_bytes(path):
    if path == DUMP_PATH:
        with path.open('rb') as stream:
            return mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
    return read_bytes(path)


with patch.object(Path, 'read_bytes', new=fixture_bytes):
    import test_mall_partner_receipt_freshness_20261126 as receipt
    from static.identity import test_native_identity_pet_items as fixtures

import native_inventory_store
import native_purchase_store as saves
from native_purchase_store import PurchaseStore
from identity_pet_management_protocol import info_sync
from role_appearance_store import store_path

EVIDENCE = {}
ACTOR = fixtures.ACTOR


def external_commit(path, rid, tid, pending):
    store = PurchaseStore(path, ACTOR, receipt.MallCatalog().policies, wall_clock=lambda: 1700000100)
    before = store.path.read_bytes()
    proposed = deepcopy(store.state)
    row = proposed.identity['activities']['pets']['owned'][str(rid)]
    row['name'] = '外部已提交'
    row['vitality']['current'] = 12
    row['birth_time'] -= 123
    proposed.items = [item for item in proposed.items if item.template_id != tid]
    if pending:
        replace = native_inventory_store.atomic_replace

        def fail_role(source, target):
            if Path(target) == store.path:
                raise OSError('pet receipt external role write failure')
            return replace(source, target)

        with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
            try:
                with saves.purchase_save_guard:
                    saves.commit_family_saves(store.path.parent, [(store, proposed)])
            except saves.FamilySavePending:
                pass
            else:
                raise AssertionError('expected durable pending journal')
        assert store.path.read_bytes() == before
    else:
        store._commit(proposed)
    journal = store.path.parent / saves._FAMILY_JOURNAL
    assert journal.exists() == pending
    print(json.dumps(dict(before_sha256=hashlib.sha256(before).hexdigest(),
        committed_sha256=store.persisted_sha256, pending=pending, pet_name=row['name'],
        pet_vitality=row['vitality']['current'], birth_time=row['birth_time'], stock_count=0,
        journal_sha256=hashlib.sha256(journal.read_bytes()).hexdigest() if pending else None,
        system_temp_only_enforced=True, write_destination_count=len(receipt.WRITES)), ensure_ascii=False))


class PetReceiptChecks:
    def setUp(self):
        self.fixture = fixtures.PetItemTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.seed(tid=self.tid, age=fixtures.MONTH if self.tag == 11 else 0)
        self.f, self.rid = self.fixture.f, self.fixture.rid
        canonical = store_path(self.f.path.parent, ACTOR)
        canonical.write_bytes(self.f.path.read_bytes())
        self.store = PurchaseStore(canonical, ACTOR, self.f.policies, wall_clock=self.f.clock)
        self.f.path, self.f.store, self.f.host.mall.store = canonical, self.store, self.store
        self.raw = fixtures.item_request(self.tag, self.rid, self.tid, flow=1600 + self.tag)
        self.command = fixtures.decode_request(0x48db, self.raw, ACTOR)
        packets = self.f.host.handle_request(0x48db, self.raw)
        self.assertEqual(self.fixture.error(packets), 0)
        self.token = self.f.host.tx.token(self.command['action'], self.raw)
        self.assertIn(self.token, self.store.state.identity['history'])
        self.assertEqual(self.stock(), 1)
        self.old_pet = deepcopy(self.fixture.row())
        self.old_bag = self.f.host.mall.snapshot_packets()
        self.note('original_success', packets)

    def stock(self):
        return sum(item.count for item in self.store.state.items if item.template_id == self.tid)

    def note(self, label, packets, *, checks=None, raised=None):
        journal = self.store.path.parent / saves._FAMILY_JOURNAL
        ack = next((packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x48dc), None)
        fact = dict(label=label, request_hex=self.raw.hex(), token=self.token,
            result=struct.unpack_from('>i', ack, 12)[0] if ack else None, raised=raised,
            opcodes=[hex(int.from_bytes(packet[4:8], 'big')) for packet in packets],
            packets_hex=[packet.hex() for packet in packets],
            contains_old_pet=info_sync(self.old_pet) in packets,
            contains_old_bag=all(packet in packets for packet in self.old_bag),
            authoritative_check_calls=checks, in_memory_pet=deepcopy(self.fixture.row()), in_memory_stock=self.stock(),
            persisted_sha256=self.store.persisted_sha256, saved_sha256=hashlib.sha256(self.store.path.read_bytes()).hexdigest(),
            journal_exists=journal.exists(), receipt_count=len(self.store.state.identity['history']))
        EVIDENCE.setdefault(self.id(), []).append(fact)
        return fact

    def replay(self, label='replay'):
        trace = None
        with patch.object(self.store, 'assert_current_save', wraps=self.store.assert_current_save) as check:
            try:
                packets = self.f.host.handle_request(0x48db, self.raw)
                error = None
            except OSError as exception:
                packets, error = [], str(exception)
                trace = traceback.format_exc()
        fact = self.note(label, packets, checks=check.call_count, raised=error)
        fact['exception_traceback'] = trace
        return packets, fact

    def external(self, pending=False):
        process = subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()), '--external',
            str(self.store.path), str(self.rid), str(self.tid), 'pending' if pending else 'complete'],
            capture_output=True, text=True, encoding='utf-8', check=True)
        fact = json.loads(process.stdout)
        self.assertNotEqual(fact['committed_sha256'], self.store.persisted_sha256)
        EVIDENCE.setdefault(self.id(), []).append(dict(external_process=fact))
        return fact

    def authoritative_probe(self):
        try:
            self.store.assert_current_save()
        except saves.PurchaseError as error:
            rejection = str(error)
        else:
            self.fail('authoritative save check accepted stale session')
        loaded = PurchaseStore(self.store.path, ACTOR, self.f.policies, wall_clock=self.f.clock)
        latest = loaded.state.identity['activities']['pets']['owned'][str(self.rid)]
        EVIDENCE.setdefault(self.id(), []).append(dict(authoritative_probe_rejection=rejection,
            latest_pet=deepcopy(latest), latest_stock=sum(item.count for item in loaded.state.items if item.template_id == self.tid),
            loaded_sha256=loaded.persisted_sha256, journal_exists=(self.store.path.parent / saves._FAMILY_JOURNAL).exists()))
        self.assertEqual((latest['name'], latest['vitality']['current']), ('外部已提交', 12))

    def assert_rejected_without_old_snapshots(self, packets, fact):
        self.assertTrue(fact['raised'] is not None or fact['result'] is not None and fact['result'] != 0,
                        'stale/read-failed success receipt must not be returned')
        self.assertFalse({0x48dd, 0x3e82, 0x3e83, 0x3e84} & {int.from_bytes(p[4:8], 'big') for p in packets})

    def assert_native_io_failure(self, packets, fact):
        self.assertIsNone(fact['raised'], 'IO failure must return the native pet-item failure')
        self.assertEqual(packets, [fixtures.reply(self.tag, self.rid, error=-120008)])

    def test_current_success_replay_is_write_free_and_does_not_consume_twice(self):
        before, state = self.store.path.read_bytes(), deepcopy(self.store.state)
        packets, fact = self.replay()
        self.assertEqual(fact['result'], 0)
        self.assertIn(info_sync(self.old_pet), packets)
        self.assertEqual(self.stock(), 1)
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_external_commit_replay_must_reject_old_pet_and_bag(self):
        self.external()
        before, state = self.store.path.read_bytes(), deepcopy(self.store.state)
        packets, fact = self.replay('after_external_commit')
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.authoritative_probe()
        self.assert_rejected_without_old_snapshots(packets, fact)

    def test_external_pending_replay_must_recover_and_reject_old_pet_and_bag(self):
        self.external(pending=True)
        packets, fact = self.replay('after_external_pending')
        self.authoritative_probe()
        self.assert_rejected_without_old_snapshots(packets, fact)
        self.assertFalse(fact['journal_exists'])

    def test_read_io_failure_must_not_return_old_success_pet_or_bag(self):
        original = Path.open

        def open_path(path, *args, **kwargs):
            if path == self.store.path:
                raise OSError('pet receipt role read failure')
            return original(path, *args, **kwargs)

        with patch.object(Path, 'open', new=open_path):
            with patch.object(self.store, 'assert_current_save', wraps=self.store.assert_current_save) as check:
                try:
                    packets = self.f.host.handle_request(0x48db, self.raw)
                    error = None
                except OSError as exception:
                    packets, error = [], str(exception)
                    trace = traceback.format_exc()
                else:
                    trace = None
        fact = self.note('during_role_read_io_failure', packets, checks=check.call_count, raised=error)
        fact['exception_traceback'] = trace
        self.assert_rejected_without_old_snapshots(packets, fact)
        self.assert_native_io_failure(packets, fact)

    def test_reloaded_store_same_receipt_namespace_uses_current_pet_and_bag(self):
        self.external()
        self.store = PurchaseStore(self.store.path, ACTOR, self.f.policies, wall_clock=self.f.clock)
        self.f.store = self.f.host.mall.store = self.store
        saved = self.store.path.read_bytes()
        packets, fact = self.replay('reloaded_store_same_nonce')
        self.assertEqual(fact['result'], 0)
        self.assertIn(info_sync(self.fixture.row()), packets)
        self.assertNotIn(info_sync(self.old_pet), packets)
        self.assertEqual(self.stock(), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_registered_live_pending_recovers_and_allows_current_receipt(self):
        peer = PurchaseStore(self.store.path, ACTOR, self.f.policies, wall_clock=self.f.clock)
        proposed = deepcopy(peer.state)
        proposed.wallets['bound_points'] = 7
        before = self.store.path.read_bytes()
        replace = native_inventory_store.atomic_replace

        def fail_role(source, target):
            if Path(target) == self.store.path:
                raise OSError('pet receipt registered pending write failure')
            return replace(source, target)

        with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
            with self.assertRaises(saves.FamilySavePending):
                with saves.purchase_save_guard:
                    saves.commit_family_saves(self.store.path.parent, [(peer, proposed)])
        self.assertEqual(self.store.persisted_sha256, peer.persisted_sha256)
        self.assertNotEqual(hashlib.sha256(before).hexdigest(), self.store.persisted_sha256)
        packets, fact = self.replay('registered_live_pending')
        self.assertEqual(fact['result'], 0)
        self.assertIn(info_sync(self.fixture.row()), packets)
        self.assertFalse(fact['journal_exists'])
        self.assertEqual(fact['saved_sha256'], self.store.persisted_sha256)

    def test_pending_recovery_io_failure_keeps_journal_without_old_success(self):
        self.external(pending=True)
        saved = self.store.path.read_bytes()
        journal = self.store.path.parent / saves._FAMILY_JOURNAL
        journal_before = journal.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('pet receipt recovery IO failure')):
            packets, fact = self.replay('pending_recovery_io_failure')
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(journal.read_bytes(), journal_before)
        self.assert_rejected_without_old_snapshots(packets, fact)
        self.assert_native_io_failure(packets, fact)

    def test_encoding_and_configuration_errors_remain_visible(self):
        saved, state = self.store.path.read_bytes(), deepcopy(self.store.state)
        with patch('native_identity_pet_items.protocol.reply', side_effect=struct.error('pet reply encoding fixture')):
            with self.assertRaisesRegex(struct.error, 'pet reply encoding fixture'):
                self.f.host.handle_request(0x48db, self.raw)
        raw = fixtures.item_request(self.tag, self.rid, self.tid, flow=1900 + self.tag)
        with patch('native_identity_pet_items.rules', side_effect=KeyError('pet rules fixture')):
            with self.assertRaisesRegex(KeyError, 'pet rules fixture'):
                self.f.host.handle_request(0x48db, raw)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state, state)
        EVIDENCE[self.id()] = [dict(encoding_error='struct.error', configuration_error='KeyError',
                                   both_propagated=True, state_and_save_unchanged=True)]


class FoodReceiptFreshness(PetReceiptChecks, unittest.TestCase):
    tag, tid = 10, fixtures.FOOD


class LifeReceiptFreshness(PetReceiptChecks, unittest.TestCase):
    tag, tid = 11, fixtures.LIFE


class PetItemDiskFailureReplies(unittest.TestCase):
    setUp = fixtures.PetItemTests.setUp
    row = fixtures.PetItemTests.row
    seed = fixtures.PetItemTests.seed
    ack = fixtures.PetItemTests.ack
    error = fixtures.PetItemTests.error
    reload = fixtures.PetItemTests.reload

    def test_both_disk_failures_preserve_item_pet_clock_receipt_then_retry(self):
        for tag, tid, age in ((10, fixtures.FOOD, 0), (11, fixtures.LIFE, fixtures.MONTH)):
            with self.subTest(tag=tag):
                self.seed(age=age, tid=tid)
                before, saved = deepcopy(self.f.store.state), self.f.path.read_bytes()
                raw = fixtures.item_request(tag, self.rid, tid, flow=1000 + tag)
                with patch('native_purchase_store.os.replace', side_effect=OSError('fixture disk full')):
                    packets = self.rt.handle_request(0x48db, raw)
                self.assertEqual(packets, [fixtures.reply(tag, self.rid, error=-120008)])
                self.assertEqual(self.f.store.state, before)
                self.assertEqual(self.f.path.read_bytes(), saved)
                self.assertEqual(self.error(self.rt.handle_request(0x48db, raw)), 0)
                committed = deepcopy(self.f.store.state)
                self.assertEqual(self.error(self.rt.handle_request(0x48db, raw)), 0)
                self.assertEqual(self.f.store.state, committed)
                EVIDENCE.setdefault(self.id(), []).append(dict(tag=tag, result=-120008,
                    state_and_save_unchanged=True, retry_success=True, replay_no_second_debit=True))

    def test_life_extension_keeps_the_reached_old_age_achievement(self):
        resource = fixtures.catalog()[self.pet['type_id']]['original']
        age = int(resource['iLifeTime']) * int(resource['iAdultPercent']) // 100
        self.seed(age=age, tid=fixtures.LIFE)
        self.assertEqual(self.f.store.state.achievements['counters']['784'], 1)
        raw = fixtures.item_request(11, self.rid, fixtures.LIFE, flow=1400)
        before, saved = deepcopy(self.f.store.state), self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('extension disk failure')):
            packets = self.rt.handle_request(0x48db, raw)
        self.assertEqual(packets, [fixtures.reply(11, self.rid, error=-120008)])
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertEqual(self.error(self.rt.handle_request(0x48db, raw)), 0)
        self.assertEqual(fixtures.pet_lifetime.elapsed(self.row(), int(self.f.clock())), age - fixtures.MONTH)
        self.assertEqual(self.f.store.state.achievements['counters']['784'], 1)
        self.assertNotIn('785', self.f.store.state.achievements['counters'])
        saved = self.f.path.read_bytes()
        self.rt.handle_request(0x48db, raw)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.reload()
        self.assertEqual(self.f.store.state.achievements['counters']['784'], 1)
        EVIDENCE[self.id()] = [dict(result=-120008, state_and_save_unchanged=True,
                                  retry_and_replay_passed=True, achievement_784_preserved_after_reload=True)]


class CareerPetItemIOReplies(unittest.TestCase):
    def setUp(self):
        from static import test_career_session_integration as sessions
        from native_role_store import save_roles
        from static import test_native_gifts as gifts
        self.case = sessions.CareerSessionTests()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        role = dict(self.case.session.roles.roles[0], career=5, level=150)
        self.actor = role['actor_id']
        save_roles(self.case.root / 'offline_roles.json', [role])
        (self.case.root / 'offline_identity_rules.json').write_text(json.dumps(dict(
            version=1, enabled=True, policy='offline-original-cost-identity-v1')), encoding='utf-8')
        self.session = self.case.fresh()
        self.case.login(self.session)
        self.case.select(self.session, role)
        self.store = self.session.active[2].store
        self.assertIsNotNone(self.session.identity)
        self.session.handle_request(0xd47, self.request(0xd47,
            struct.pack('>III', self.session.travel.location['map_id'], 0, 0)))
        proposed = deepcopy(self.store.state)
        proposed.items = [fixtures.NormalItem(30101251, 0x7788, 1, 0, flags=1)]
        self.store._commit(proposed)
        self.session.active[2]._restore()
        packets = self.session.handle_request(0x3e80, gifts.request(5001, 0, self.actor))
        adoption = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3e81)
        self.assertEqual(struct.unpack_from('>i', adoption, 13)[0], 0)
        pet, = self.session.identity.pets.state['owned'].values()
        self.rid = pet['rid']
        self.consumer = self.session.identity.pets.consumables

    def request(self, mid, body):
        return struct.pack('>IIQQI', 28 + len(body), mid, 5000, self.actor, mid) + body

    def seed(self, tag, tid):
        proposed = deepcopy(self.store.state)
        now = int(self.session.identity.clock())
        row = proposed.identity['activities']['pets']['owned'][str(self.rid)]
        row.update(birth_time=now - (fixtures.MONTH if tag == 11 else 0), frozen_time=now)
        row['status_mask'] &= ~32
        row['vitality'].update(current=0, last_update=now, next_restore=2**32 - 1)
        proposed.items = [fixtures.NormalItem(tid, 73333331, 2, 3, flags=1)]
        self.store._commit(proposed)
        self.session.active[2]._restore()

    def capture(self, raw, label):
        trace = None
        try:
            packets = self.session.handle_request(0x48db, raw)
            raised = None
        except OSError as error:
            packets, raised = [], str(error)
            trace = traceback.format_exc()
        fact = dict(label=label, tag=raw[28], request_hex=raw.hex(), raised=raised,
            exception_traceback=trace, opcodes=[hex(int.from_bytes(p[4:8], 'big')) for p in packets],
            packets_hex=[p.hex() for p in packets], result=next((struct.unpack_from('>i', p, 12)[0]
                for p in packets if int.from_bytes(p[4:8], 'big') == 0x48dc), None))
        EVIDENCE.setdefault(self.id(), []).append(fact)
        return packets

    def test_new_request_write_failure_returns_native_ack_and_retry_once(self):
        for tag, tid in ((10, fixtures.FOOD), (11, fixtures.LIFE)):
            with self.subTest(tag=tag):
                self.seed(tag, tid)
                raw = fixtures.item_request(tag, self.rid, tid, flow=5100 + tag, actor=self.actor)
                before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
                consume = self.consumer.handle_request
                def fail_write(mid, inner):
                    with patch('native_inventory_store.atomic_replace', side_effect=OSError('career pet item write failure')):
                        return consume(mid, inner)
                with patch.object(self.consumer, 'handle_request', side_effect=fail_write) as called:
                    packets = self.capture(raw, 'career_new_request_write_io')
                self.assertEqual(called.call_count, 1)
                self.assertEqual(self.store.state, before)
                self.assertEqual(self.store.path.read_bytes(), saved)
                self.assertEqual(packets, [fixtures.reply(tag, self.rid, error=-120008)])
                success = self.session.handle_request(0x48db, raw)
                self.assertEqual(next(struct.unpack_from('>i', p, 12)[0] for p in success
                    if int.from_bytes(p[4:8], 'big') == 0x48dc), 0)
                self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == tid), 1)
                saved = self.store.path.read_bytes()
                self.session.handle_request(0x48db, raw)
                self.assertEqual(self.store.path.read_bytes(), saved)

    def test_paid_replay_read_failure_returns_native_ack_without_snapshots(self):
        for tag, tid in ((10, fixtures.FOOD), (11, fixtures.LIFE)):
            with self.subTest(tag=tag):
                self.seed(tag, tid)
                raw = fixtures.item_request(tag, self.rid, tid, flow=5200 + tag, actor=self.actor)
                success = self.session.handle_request(0x48db, raw)
                self.assertEqual(next(struct.unpack_from('>i', p, 12)[0] for p in success
                    if int.from_bytes(p[4:8], 'big') == 0x48dc), 0)
                before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
                consume, original = self.consumer.handle_request, Path.open
                def fail_open(path, *args, **kwargs):
                    if path == self.store.path:
                        raise OSError('career pet item paid replay read failure')
                    return original(path, *args, **kwargs)
                def fail_read(mid, inner):
                    with patch.object(Path, 'open', new=fail_open):
                        return consume(mid, inner)
                with patch.object(self.consumer, 'handle_request', side_effect=fail_read) as called:
                    packets = self.capture(raw, 'career_paid_replay_read_io')
                self.assertEqual(called.call_count, 1)
                self.assertEqual(self.store.state, before)
                self.assertEqual(self.store.path.read_bytes(), saved)
                self.assertEqual(packets, [fixtures.reply(tag, self.rid, error=-120008)])
                self.session.handle_request(0x48db, raw)
                self.assertEqual(self.store.path.read_bytes(), saved)


def source_hashes():
    paths = ('native_identity_pet_items.py', 'identity_transaction.py', 'native_identity.py',
             'native_identity_pets.py', 'native_purchase_store.py', 'native_partner_summons.py', 'career_session.py',
             'static/test_mall_identity_pet_receipt_freshness_20261126.py')
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in paths}


def main():
    sys.addaudithook(receipt.temp_write_guard)
    if len(sys.argv) == 6 and sys.argv[1] == '--external':
        external_commit(Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5] == 'pending')
        return 0
    run_dir = Path(tempfile.mkdtemp(prefix='identity_pet_receipt_freshness_'))
    before, started = source_hashes(), time.monotonic()
    if '--session-io' in sys.argv:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(CareerPetItemIOReplies)
    elif '--io' in sys.argv:
        names = ('test_read_io_failure_must_not_return_old_success_pet_or_bag',
                 'test_pending_recovery_io_failure_keeps_journal_without_old_success',
                 'test_encoding_and_configuration_errors_remain_visible')
        suite = unittest.TestSuite(cls(name) for cls in (FoodReceiptFreshness, LifeReceiptFreshness) for name in names)
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(PetItemDiskFailureReplies))
    elif '--affected' in sys.argv:
        names = ('test_food_unbound_reload_and_replay_returns_current_pet_snapshot',
                 'test_life_exact30day_boundary_and_paused_cold_reload',
                 'test_life_extension_keeps_the_reached_old_age_achievement',
                 'test_actual_identity_router_handles_both_original_item_tags',
                 'test_both_disk_failures_preserve_item_pet_clock_receipt_then_retry')
        suite = unittest.TestSuite((PetItemDiskFailureReplies if name in (
            'test_life_extension_keeps_the_reached_old_age_achievement',
            'test_both_disk_failures_preserve_item_pet_clock_receipt_then_retry') else fixtures.PetItemTests)(name) for name in names)
    elif '--registered' in sys.argv:
        suite = unittest.TestSuite(cls('test_registered_live_pending_recovers_and_allows_current_receipt')
            for cls in (FoodReceiptFreshness, LifeReceiptFreshness))
    elif '--supplement' in sys.argv:
        names = ('test_reloaded_store_same_receipt_namespace_uses_current_pet_and_bag',
                 'test_registered_live_pending_recovers_and_allows_current_receipt',
                 'test_pending_recovery_io_failure_keeps_journal_without_old_success')
        suite = unittest.TestSuite(cls(name) for cls in (FoodReceiptFreshness, LifeReceiptFreshness) for name in names)
    else:
        suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(cls)
            for cls in (FoodReceiptFreshness, LifeReceiptFreshness))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    after = source_hashes()
    from emulate_empty_actor import m
    m.DUMP.close()
    report = dict(schema='identity-pet-receipt-freshness-run-20261126-v1', store_version=saves.VERSION,
        candidate_overlay_only=False,
        tests_run=result.testsRun, success=result.wasSuccessful(), elapsed_seconds=round(time.monotonic() - started, 3),
        failures=[dict(test=str(test), traceback=trace) for test, trace in result.failures],
        errors=[dict(test=str(test), traceback=trace) for test, trace in result.errors],
        sources_stable=before == after, source_hashes_before=before, source_hashes_after=after,
        system_temp_only_enforced=True, write_destinations=sorted(receipt.WRITES),
        fixture_mapping_closed=m.DUMP.closed, evidence=EVIDENCE)
    target = run_dir / 'results.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('RESULT_JSON=' + str(target), flush=True)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
