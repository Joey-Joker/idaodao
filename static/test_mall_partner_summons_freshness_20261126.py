"""伙伴持久状态到出战实体绑定边界；角色和事务仅写系统临时目录。"""
from copy import deepcopy
import hashlib
import json
import mmap
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'static'))
# 六成员并行时不为解码器整份复制大型历史转储；只读映射保留原字节。
DUMP_PATH = ROOT.parents[1] / 'analysis/protect/out/client_text_nr2.bin'
read_bytes = Path.read_bytes


def fixture_bytes(path):
    if path == DUMP_PATH:
        with path.open('rb') as stream:
            return mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
    return read_bytes(path)


with patch.object(Path, 'read_bytes', new=fixture_bytes):
    import test_mall_partner_receipt_freshness_20261126 as receipt
import native_inventory_store
import native_purchase_store as saves
from native_local_server import LocalServer
from native_partner_summons import Packet, PartnerSummons, PARTNER_RECOVERY_SECONDS
from native_purchase_store import PurchaseStore
from npc_protocol import NPC_ENTER_DECODER
import partner_state
from test_partner_protocol import decode, OUTPUT

EVIDENCE = {}


def external_commit(path, actor, action, pending):
    store = PurchaseStore(path, actor, receipt.MallCatalog().policies, wall_clock=lambda: receipt.STAMP)
    before = store.path.read_bytes()
    proposed = deepcopy(store.state)
    if action == 'select':
        proposed.partners['infight'] = 2
    elif action == 'level':
        proposed.partners['owned']['1']['level'] += 1
    elif action == 'remove':
        proposed.partners['infight'] = 0
        proposed.partners['owned'].pop('1')
        proposed.partners['skills'].pop('1', None)
        proposed.partners['battle_array'] = [0 if pid == 1 else pid for pid in proposed.partners['battle_array']]
    else:
        raise AssertionError(action)
    if pending:
        replace = native_inventory_store.atomic_replace

        def fail_role(source, target):
            if Path(target) == store.path:
                raise OSError('partner summons external role write failure')
            return replace(source, target)

        with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
            try:
                with saves.purchase_save_guard:
                    saves.commit_family_saves(store.path.parent, [(store, proposed)])
            except saves.FamilySavePending:
                pass
            else:
                raise AssertionError('expected durable pending transaction')
        assert store.path.read_bytes() == before
    else:
        store._commit(proposed)
    journal = store.path.parent / saves._FAMILY_JOURNAL
    assert journal.exists() == pending
    print(json.dumps(dict(action=action, pending=pending,
        before_sha256=hashlib.sha256(before).hexdigest(), committed_sha256=store.persisted_sha256,
        committed_infight=proposed.partners['infight'], committed_owned=sorted(proposed.partners['owned']),
        journal_sha256=hashlib.sha256(journal.read_bytes()).hexdigest() if pending else None,
        system_temp_only_enforced=True, write_destination_count=len(receipt.WRITES))))


class SocketChecks:
    def sockets(self):
        sender, receiver = socket.socketpair()
        self.addCleanup(sender.close)
        self.addCleanup(receiver.close)
        receiver.settimeout(0.05)
        return sender, receiver

    def note(self, label, packets=()):
        journal = self.store.path.parent / saves._FAMILY_JOURNAL
        try:
            digest = hashlib.sha256(self.store.path.read_bytes()).hexdigest() if self.store.path.exists() else None
            read_error = None
        except OSError as error:
            digest, read_error = None, str(error)
        fact = dict(label=label, pending=[p.kind for p in self.summons.pending],
            returned=[p.kind for p in packets if type(p) is Packet],
            entity_partner=self.summons.entity['partner'] if self.summons.entity else None,
            npc_rids=dict(self.c.partners.npc_rids), in_memory_infight=self.store.state.partners['infight'],
            in_memory_owned=sorted(self.store.state.partners['owned']), persisted_sha256=self.store.persisted_sha256,
            saved_sha256=digest, evidence_read_error=read_error,
            journal_exists=journal.exists(), now=self.now)
        EVIDENCE.setdefault(self.id(), []).append(fact)
        return packets

    def external(self, action='remove', pending=False):
        process = subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()), '--external',
            str(self.store.path), str(self.store.actor), action, 'pending' if pending else 'complete'],
            capture_output=True, text=True, check=True)
        fact = json.loads(process.stdout)
        EVIDENCE.setdefault(self.id(), []).append(dict(external_process=fact))
        self.assertNotEqual(fact['committed_sha256'], self.store.persisted_sha256)
        return fact

    def send(self, packet):
        LocalServer._send_response(None, self.c.connection, packet, self.c)
        self.note('after_send_' + packet.kind)

    def receive(self):
        def read(size):
            data = bytearray()
            while len(data) < size:
                block = self.receiver.recv(size - len(data))
                self.assertTrue(block)
                data.extend(block)
            return bytes(data)
        raw = read(struct.unpack('<I', read(4))[0])
        EVIDENCE.setdefault(self.id(), []).append(dict(socket_hex=raw.hex(), opcode=hex(int.from_bytes(raw[4:8], 'big'))))
        return raw

    def silence(self):
        try:
            unexpected = self.receiver.recv(65536)
        except socket.timeout:
            return
        EVIDENCE.setdefault(self.id(), []).append(dict(unexpected_socket_hex=unexpected.hex()))
        self.fail('old partner bytes reached socket')

    def spawn(self, partner=1):
        spawn, = self.summons.poll()
        self.assertEqual((spawn.kind, spawn.entity['partner']), ('spawn', partner))
        self.send(spawn)
        raw = self.receive()
        self.assertEqual(raw, spawn)
        cpu, status, consumed = decode(NPC_ENTER_DECODER, raw[12:])
        self.assertEqual((status, consumed), (0, len(raw) - 12))
        self.assertEqual(cpu.read(OUTPUT + 0x132, 8), spawn.entity['actor'])
        self.assertEqual(cpu.read(OUTPUT + 0x53d6, 8), self.role['actor_id'])
        listed, = self.summons.poll()
        self.assertEqual(listed.kind, 'list')
        self.send(listed)
        raw = self.receive()
        _, status, consumed = decode(0x3B9D970, raw[8:])
        self.assertEqual((status, consumed), (0, len(raw) - 8))
        self.assertEqual(self.c.partners.npc_rids, {partner: spawn.entity['actor']})
        return spawn.entity

    def assert_cleared(self):
        self.assertIsNone(self.summons.entity)
        self.assertEqual(self.c.partners.npc_rids, {})
        self.assertTrue(all(p.kind == 'leave' for p in self.summons.pending))


class SummonsFreshness(SocketChecks, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = receipt.MallCatalog()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='partner_summons_role_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now, self.events = receipt.STAMP, []
        self.role = dict(actor_id=receipt.ACTOR, name='伙伴出战隔离', career=5, level=200)
        receipt.ReceiptChecks.attach(self)
        proposed = deepcopy(self.store.state)
        proposed.partners['owned'] = {str(pid): dict(partner_state.new_partner(), level=60) for pid in (1, 2)}
        proposed.partners['infight'] = 1
        proposed.powers[0] = (100, 100)
        self.store._commit(proposed)
        self.mall._restore()
        connection, self.receiver = self.sockets()
        self.c = SimpleNamespace(scene_ready=True, partners=self.partners, role=self.role,
            npcs=SimpleNamespace(map_id=10012, scene=5213), active=(None, None, self.mall),
            session_nonce='summons-freshness', instance_id=2**63 + 17, connection=connection)
        self.sample = dict(position=(1000, 1000, 100, 0))
        self.summons = PartnerSummons(self.c, SimpleNamespace(player_sample=lambda *args: self.sample),
            lambda event, **fields: self.events.append(dict(event=event, **fields)), clock=lambda: self.now)
        self.c.send_owned_response = self.summons.send
        self.c.response_sent = lambda *args: None

    def poll(self):
        return self.note('after_poll', self.summons.poll())

    def fail_role_read(self):
        original = Path.open

        def open_path(path, *args, **kwargs):
            if path == self.store.path:
                raise OSError('partner summons role read failure')
            return original(path, *args, **kwargs)
        return patch.object(Path, 'open', new=open_path)

    def queue(self, kind):
        if kind == 'spawn':
            packet, = self.summons.poll()
        elif kind == 'list':
            packet, = self.summons.poll()
            self.send(packet)
            self.receive()
            packet, = self.summons.poll()
        else:
            self.spawn()
            if kind in ('leave', 'empty-list'):
                self.partners.set_infight(0)
                packet, = self.summons.poll()
                if kind == 'empty-list':
                    self.send(packet)
                    self.receive()
                    packet, = self.summons.poll()
            else:
                self.now += 1
                self.sample['position'] = (1600, 1000, 100, 0)
                packet, = self.summons.poll()
        self.assertEqual(packet.kind, 'list' if kind == 'empty-list' else kind)
        return packet

    def test_current_spawn_and_exact_recovery_boundary_are_write_free(self):
        saved = self.store.path.read_bytes()
        entity = self.spawn()
        self.summons.receive_hit(entity, (0, entity['hp'][1]))
        leave, = self.summons.pending
        self.send(leave)
        self.assertEqual(self.receive(), leave)
        listed, = self.summons.poll()
        self.send(listed)
        self.receive()
        self.now += PARTNER_RECOVERY_SECONDS - 0.001
        self.assertEqual(self.poll(), [])
        self.now += 0.001
        self.assertNotEqual(self.spawn()['actor'], entity['actor'])
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_idle_poll_validates_save_once_and_clears_unpublished_rids(self):
        self.partners.set_infight(0)
        self.assertEqual(self.summons.poll(), [])
        self.partners.npc_rids[1] = (2 << 48) | 42
        saved = self.store.path.read_bytes()
        with patch.object(self.store, 'assert_current_save', wraps=self.store.assert_current_save) as validate:
            self.assertEqual(self.summons.poll(), [])
        validate.assert_called_once_with()
        self.assert_cleared()
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_external_remove_prevents_first_spawn_and_cold_login_uses_latest(self):
        self.external()
        saved = self.store.path.read_bytes()
        self.assertEqual(self.poll(), [])
        self.assert_cleared()
        receipt.ReceiptChecks.attach(self)
        self.c.partners, self.c.active = self.partners, (None, None, self.mall)
        self.assertEqual(self.poll(), [])
        self.assertNotIn('1', self.store.state.partners['owned'])
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_external_selection_change_prevents_old_spawn_and_cold_login_spawns_two(self):
        self.external('select')
        self.assertEqual(self.poll(), [])
        receipt.ReceiptChecks.attach(self)
        self.c.partners, self.c.active = self.partners, (None, None, self.mall)
        self.spawn(2)

    def test_external_level_change_prevents_old_projection(self):
        self.external('level')
        self.assertEqual(self.poll(), [])
        receipt.ReceiptChecks.attach(self)
        self.c.partners, self.c.active = self.partners, (None, None, self.mall)
        self.assertEqual(self.spawn()['revision'][0], 61)

    def test_queued_spawn_is_canceled_after_external_commit(self):
        self.check_queued('spawn')

    def test_queued_move_is_canceled_after_external_commit(self):
        self.check_queued('move')

    def test_queued_list_with_entity_is_canceled_after_external_commit(self):
        self.check_queued('list')

    def test_queued_list_without_entity_is_canceled_after_external_commit(self):
        self.check_queued('empty-list')

    def check_queued(self, kind):
        packet = self.queue(kind)
        self.external()
        self.send(packet)
        self.silence()
        self.assert_cleared()
        for leave in list(self.summons.pending):
            self.send(leave)
            self.assertEqual(self.receive(), leave)
        self.assertEqual(self.poll(), [])

    def test_delivered_entity_leaves_without_publishing_stale_list(self):
        entity = self.spawn()
        self.external()
        packets = self.poll()
        self.assertEqual([p.kind for p in packets], ['leave'])
        self.assertEqual(packets[0].entity['actor'], entity['actor'])
        self.send(packets[0])
        self.assertEqual(self.receive(), packets[0])
        self.assertEqual(self.poll(), [])
        self.assert_cleared()

    def test_queued_leave_can_finish_after_external_commit_without_stale_list(self):
        leave = self.queue('leave')
        self.external()
        self.send(leave)
        self.assertEqual(self.receive(), leave)
        self.assertEqual(self.poll(), [])
        self.assert_cleared()

    def test_external_update_during_recovery_prevents_old_resurrection(self):
        entity = self.spawn()
        self.summons.receive_hit(entity, (0, entity['hp'][1]))
        for packet in list(self.summons.pending):
            self.send(packet)
            self.receive()
        listed, = self.summons.poll()
        self.send(listed)
        self.receive()
        self.external()
        self.now += PARTNER_RECOVERY_SECONDS
        self.assertEqual(self.poll(), [])
        self.assert_cleared()

    def test_combat_entity_binding_rejects_external_update_before_poll(self):
        self.spawn()
        self.external()
        entity = self.summons.combat_entity()
        self.note('after_combat_binding')
        self.assertIsNone(entity)
        self.assert_cleared()

    def test_read_io_failure_cancels_queued_spawn_and_retry_can_spawn(self):
        spawn = self.queue('spawn')
        saved = self.store.path.read_bytes()
        with self.fail_role_read():
            self.send(spawn)
        self.silence()
        self.assert_cleared()
        self.spawn()
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_read_io_failure_clears_delivered_entity_and_retry_can_spawn(self):
        self.spawn()
        with self.fail_role_read():
            packets = self.poll()
            self.assertEqual([p.kind for p in packets], ['leave'])
            self.send(packets[0])
            self.assertEqual(self.receive(), packets[0])
            self.assertEqual(self.poll(), [])
        self.spawn()

    def test_missing_save_cancels_queued_spawn_without_recreating_file(self):
        spawn = self.queue('spawn')
        self.store.path.unlink()
        self.send(spawn)
        self.silence()
        self.assert_cleared()
        self.assertFalse(self.store.path.exists())

    def test_external_pending_recovers_before_first_spawn_then_rejects_old_session(self):
        fact = self.external(pending=True)
        memory = deepcopy(self.store.state)
        self.assertEqual(self.poll(), [])
        self.assertEqual(self.store.state, memory)
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), fact['committed_sha256'])
        self.assert_cleared()

    def test_pending_recovery_io_failure_cancels_queue_without_old_spawn(self):
        spawn = self.queue('spawn')
        fact = self.external(pending=True)
        before = self.store.path.read_bytes()
        journal = self.root / saves._FAMILY_JOURNAL
        journal_before = journal.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('partner summons recovery IO failure')):
            self.send(spawn)
        self.silence()
        self.assert_cleared()
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(journal.read_bytes(), journal_before)
        self.assertEqual(self.poll(), [])
        self.assertFalse(journal.exists())
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), fact['committed_sha256'])

    def test_registered_live_pending_recovers_and_allows_current_spawn(self):
        peer = PurchaseStore(self.store.path, self.store.actor, self.catalog.policies, wall_clock=lambda: self.now)
        proposed = deepcopy(peer.state)
        proposed.wallets['bound_points'] += 7
        replace = native_inventory_store.atomic_replace

        def fail_role(source, target):
            if Path(target) == self.store.path:
                raise OSError('partner summons registered role write failure')
            return replace(source, target)
        with patch('native_inventory_store.atomic_replace', side_effect=fail_role):
            with self.assertRaises(saves.FamilySavePending):
                with saves.purchase_save_guard:
                    saves.commit_family_saves(self.root, [(peer, proposed)])
        self.assertEqual(self.store.persisted_sha256, peer.persisted_sha256)
        self.spawn()
        self.assertFalse((self.root / saves._FAMILY_JOURNAL).exists())
        self.assertEqual(hashlib.sha256(self.store.path.read_bytes()).hexdigest(), self.store.persisted_sha256)

    def test_external_commit_during_socket_write_is_retired_before_rid_publication(self):
        connection = self.c.connection
        owner = self

        class UpdatingSocket:
            def sendall(self, data):
                connection.sendall(data)
                owner.external()
        self.c.connection = UpdatingSocket()
        spawn, = self.summons.poll()
        self.send(spawn)
        self.assertEqual(self.receive(), spawn)
        self.assert_cleared()
        self.assertEqual([p.kind for p in self.summons.pending], ['leave'])
        self.assertFalse(any(event.get('event') == 'partner_summoned' for event in self.events))


class SessionFreshness(SocketChecks, unittest.TestCase):
    def fresh(self):
        return self.integration.CareerSessionTests.fresh(self)

    def login(self, session):
        return self.integration.CareerSessionTests.login(self, session)

    def select(self, session, role):
        return self.integration.CareerSessionTests.select(self, session, role)

    def setUp(self):
        import static.test_career_session_integration as integration
        self.integration = integration
        integration.CareerSessionTests.setUp(self)
        self.addCleanup(integration.CareerSessionTests.tearDown, self)
        self.c = self.session
        self.role = self.c.roles.roles[0]
        self.select(self.c, self.role)
        self.store = self.c.active[2].store
        proposed = deepcopy(self.store.state)
        proposed.partners['owned'] = {str(pid): partner_state.new_partner() for pid in (1, 2)}
        proposed.partners['infight'] = 1
        self.store._commit(proposed)
        sender, self.receiver = self.sockets()
        self.c.bind_connection(sender)
        self.c.scene_ready = True
        self.now = receipt.STAMP
        self.summons = self.c.partner_summons
        self.summons.clock = lambda: self.now
        self.summons.terrain = SimpleNamespace(player_sample=lambda *args: dict(position=(1000, 1000, 100, 0)))

    def test_real_coordinator_does_not_disconnect_before_partner_poll(self):
        self.external()
        returned = []
        original = self.summons.poll

        class ReachedPartnerPoll(Exception):
            pass

        def observed_poll():
            returned.extend(original())
            raise ReachedPartnerPoll
        with patch.object(self.summons, 'poll', side_effect=observed_poll):
            with self.assertRaises(ReachedPartnerPoll):
                list(self.c.iter_replies())
        self.note('real_coordinator_reached_partner_poll', returned)
        self.assertIsNotNone(self.c.connection)
        self.assertEqual(returned, [])
        self.assert_cleared()

    def test_real_server_delivery_blocks_queued_spawn_after_external_commit(self):
        spawn, = self.summons.poll()
        self.external()
        self.send(spawn)
        self.silence()
        self.assert_cleared()


def source_hashes():
    paths = ('native_partner_summons.py', 'native_partners.py', 'native_purchase_store.py', 'career_session.py',
             'static/test_mall_partner_summons_freshness_20261126.py')
    return {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in paths}


def main():
    sys.addaudithook(receipt.temp_write_guard)
    if len(sys.argv) == 6 and sys.argv[1] == '--external':
        external_commit(Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5] == 'pending')
        return 0
    run_dir = Path(tempfile.mkdtemp(prefix='partner_summons_freshness_'))
    before, started = source_hashes(), time.monotonic()
    if '--boundary' in sys.argv:
        suite = unittest.TestSuite([
            SummonsFreshness('test_read_io_failure_cancels_queued_spawn_and_retry_can_spawn'),
            SummonsFreshness('test_read_io_failure_clears_delivered_entity_and_retry_can_spawn'),
            unittest.defaultTestLoader.loadTestsFromTestCase(SessionFreshness)])
    else:
        suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(cls)
            for cls in (SummonsFreshness, SessionFreshness))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    after = source_hashes()
    report = dict(schema='partner-summons-freshness-run-20261126-v1', store_version=saves.VERSION,
        tests_run=result.testsRun, success=result.wasSuccessful(), elapsed_seconds=round(time.monotonic() - started, 3),
        failures=[dict(test=str(test), traceback=trace) for test, trace in result.failures],
        errors=[dict(test=str(test), traceback=trace) for test, trace in result.errors],
        sources_stable=before == after, source_hashes_before=before, source_hashes_after=after,
        system_temp_only_enforced=True, write_destinations=sorted(receipt.WRITES), evidence=EVIDENCE)
    target = run_dir / 'results.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('RESULT_JSON=' + str(target), flush=True)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
