"""行侠券原Cron字段、双周发券以及已有券的消费边界。"""
from copy import deepcopy
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for directory in (ROOT, ROOT / 'static/mall', ROOT / 'static/companions', ROOT / 'static'):
    sys.path.insert(0, str(directory))

from Crypto.Cipher import AES
from compression import zstd
from decode_common_reward_ptt_20261112 import Reader, path_hash
from gift_catalog import load_catalog
import native_item_lifetime as lifetime
from native_gifts import Gifts
from native_items import NormalItem, item_wire
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_partners import NativePartners
import native_partner_catalog as partner_catalog
import native_purchase_store
from native_purchase_store import Offer
import partner_protocol as protocol
from static.test_native_gifts import request as gift_request
from test_partner_protocol import decode
import emulate_empty_actor as historical_decoder
from emulate_empty_actor import CPU, OUTPUT
from weekly_calendar_state import LOCAL_TIME

HERE = ROOT / 'static/mall/general_item_resources_20261112'
ACTOR = 0x10000034FA033
STAMP = 1795579200
CUTOFF = STAMP + 3600  # 已有背包券的人造截止时刻，仅验证消费边界。
ISSUED_DEADLINE = int(datetime(2026, 12, 7, tzinfo=LOCAL_TIME).timestamp())
CRON = ['0', '0', '0', '1', '00', '00']
EVIDENCE = {}
VECTORS = (('2026-11-23T00:00:00', '2026-12-07'), ('2026-11-25T12:00:00', '2026-12-07'),
           ('2026-11-29T23:59:59', '2026-12-07'), ('2026-11-30T00:00:00', '2026-12-14'),
           ('2026-11-30T00:00:01', '2026-12-14'), ('2026-12-31T23:59:59', '2027-01-11'),
           ('2027-01-01T00:00:00', '2027-01-11'), ('2028-02-29T12:00:00', '2028-03-13'))


def read_row(template):
    raw = (HERE / 'ItemTable_Retail_plain.bin').read_bytes()
    policy = json.loads((HERE / 'normal_item_policy_rows.json').read_bytes())[str(template)]
    fields = json.loads((ROOT / 'static/equipment/timed_weapon_resources_20261112/item233_candidate_fields.json').read_bytes())
    reader = Reader(raw)
    reader.pos = policy['source_offset']
    assert reader.number('<H') == len(fields) == 233
    row, positions = {}, {}
    for field in fields:
        name, start = field['name'], reader.pos
        if name in ('ExpireCronArray', 'ExpireCron2Array'):
            value = [reader.field('qstring') for _ in range(reader.number('<I'))]
        elif field['kind'] == 'f32':
            value = reader.number('<f')
        elif field['kind'] == 'fvector':
            value = [reader.number('<f') for _ in range(reader.number('<I'))]
        else:
            value = reader.field(field['kind'])
        row[name] = value
        positions[name] = dict(offset=start, size=reader.pos - start, raw_hex=raw[start:reader.pos].hex())
    assert row['dwStringID'] == template
    assert reader.pos == policy['source_offset'] + policy['source_size']
    return row, positions


class OriginalCronTests(unittest.TestCase):
    def test_original_sfc_reextract_matches_plain_table(self):
        progress = json.loads((HERE / 'item_table_crypto_progress.json').read_bytes())
        with (ROOT.parents[1] / 'SFC/TableBin.sfc').open('rb') as source:
            self.assertEqual(source.read(4), b'SFC\x1a')
            version, count = struct.unpack('<II', source.read(8))
            self.assertEqual(version, 4)
            index = source.read(count * 12)
            target = path_hash(progress['logical_path'])
            offsets = [offset for key, offset in struct.iter_unpack('<QI', index) if key == target]
            self.assertEqual(offsets, [progress['offset']])
            source.seek(offsets[0])
            size, = struct.unpack('<I', source.read(4))
            compressed = source.read(size)
        self.assertEqual(hashlib.sha256(compressed).hexdigest(), progress['compressed_sha256'])
        encoded = zstd.ZstdDecompressor().decompress(compressed, max_length=32 * 1024 * 1024)
        self.assertEqual(hashlib.sha256(encoded).hexdigest(), progress['encoded_sha256'])
        prefix = b'\x09ItemTable'
        self.assertTrue(encoded.startswith(prefix))
        encrypted = encoded[len(prefix) + 384:]
        plain = AES.new(bytes.fromhex('ff1225f177f19236f266af72abf355bf'), AES.MODE_CBC,
                        iv=bytes.fromhex(progress['iv_hex'])).decrypt(encrypted)
        padding = plain[-1]
        self.assertTrue(1 <= padding <= 16)
        self.assertEqual(plain[-padding:], bytes([padding]) * padding)
        plain = plain[:-padding]
        self.assertEqual(plain, (HERE / 'ItemTable_Retail_plain.bin').read_bytes())
        self.assertEqual(hashlib.sha256(plain).hexdigest(), progress['plain_sha256'])
        EVIDENCE['original_sfc'] = dict(logical_path=progress['logical_path'], sfc_offset=offsets[0],
            compressed_size=size, compressed_sha256=progress['compressed_sha256'],
            encoded_sha256=progress['encoded_sha256'], plain_sha256=progress['plain_sha256'],
            reextracted_plain_equal=True, signature_verified=False)

    def test_exact_fields_and_serialized_bytes(self):
        rows = {}
        for template in (3330300, 3000375, 1083006, 1083010, 1001407, 88143):
            row, fields = read_row(template)
            names = ('enumExpireType', 'nExpireDuration', 'ExpireCronArray', 'nCronCycle',
                     'enumExpireType2', 'nExpireDuration2', 'ExpireCron2Array', 'nCronCycle2',
                     'bIsInMailBeginExpire', 'bIsInMailBeginExpire2')
            rows[str(template)] = dict(values={key: row[key] for key in names},
                                       fields={key: fields[key] for key in names})
        ticket = rows['3330300']
        self.assertEqual(ticket['values']['ExpireCronArray'], CRON)
        self.assertEqual(ticket['values']['nCronCycle'], 2)
        self.assertEqual(ticket['fields']['ExpireCronArray'],
                         dict(offset=17016680, size=18, raw_hex='06000000c130c130c130c131c23030c23030'))
        self.assertEqual(ticket['fields']['nCronCycle'], dict(offset=17016658, size=4, raw_hex='02000000'))
        for template in ('1083006', '1083010'):
            self.assertEqual(rows[template]['values'], ticket['values'])
        gift, _ = read_row(3000375)
        self.assertEqual(gift['OtherEffect'], 'AddGoods(3330300,1,true);')
        self.assertEqual(gift['nLimitLVMin'], 50)
        EVIDENCE['decoded_rows'] = rows

    def test_96_is_object_span_not_serialized_cron_length(self):
        row, positions = read_row(3330300)
        rule = lifetime.rules()['3330300']
        self.assertEqual(rule['expire_cron_bytes'], 16 * len(row['ExpireCronArray']))
        self.assertEqual(rule['expire_cron_bytes'], 96)
        self.assertEqual(positions['ExpireCronArray']['size'], 18)
        EVIDENCE['cron_lengths'] = dict(elements=6, native_object_span=96, serialized_bytes=18,
            native_element_size=16, provenance='原表vector<QString>与现有原生快照长度交叉核对')

    def test_cycle_cannot_be_discarded_by_matching_cron_strings(self):
        policies = json.loads((HERE / 'normal_item_policy_rows.json').read_bytes())
        equal = [row for row in policies.values() if row['expire_cron'] == CRON]
        self.assertEqual({row['cron_cycle'] for row in equal}, {1, 2})
        self.assertEqual(sum(row['cron_cycle'] == 1 for row in equal), 8)
        self.assertEqual(sum(row['cron_cycle'] == 2 for row in equal), 15)
        EVIDENCE['same_text_different_cycles'] = [dict(template_id=row['id'], name=row['name'],
            cron_cycle=row['cron_cycle']) for row in equal]

    def test_issue_time_vectors_resolve_to_second_monday(self):
        observed = []
        for value, deadline in VECTORS:
            now = int(datetime.fromisoformat(value).replace(tzinfo=LOCAL_TIME).timestamp())
            expected = int(datetime.fromisoformat(deadline).replace(tzinfo=LOCAL_TIME).timestamp())
            with self.subTest(local_time=value):
                self.assertEqual(lifetime.initial_fields(3330300, now), (expected, 0))
                observed.append(dict(local_time=value + '+08:00', epoch=now, expected_deadline=expected))
        EVIDENCE['time_vectors'] = observed


class ClientAbsoluteLifetimeTests(unittest.TestCase):
    """历史解保护代码的离线解释；不等同当前客户端或服务端Cron运算。"""

    def run_slice(self, cpu, start, stop):
        # 只在指定出口提供解释器返回指令，区间内仍读取历史原字节。
        original = historical_decoder.instruction
        terminal = next(historical_decoder.m.MD.disasm(b'\xc3', stop, count=1))
        with patch.object(historical_decoder, 'instruction',
                          side_effect=lambda at: terminal if at == stop else original(at)):
            cpu.run(start)

    def test_original_decoder_reads_server_absolute_fields(self):
        observations = []
        for deadline, duration in ((0, 0), (1, 2), (CUTOFF, 3600), (2**32 - 1, 2**32 - 1)):
            wire = item_wire(NormalItem(3330300, 9, 1, 3, flags=1,
                                       expire_time=deadline, expire_duration=duration))
            cpu, status, consumed = decode(0x392b8e0, wire)
            self.assertEqual((status, consumed), (0, len(wire)))
            self.assertEqual(cpu.read(OUTPUT, 1), 2)
            self.assertEqual(cpu.read(OUTPUT + 2, 4), 3330300)
            self.assertEqual(cpu.read(OUTPUT + 0xe, 4), deadline)
            self.assertEqual(cpu.read(OUTPUT + 0x12, 4), duration)
            observations.append(dict(expire_time=deadline, expire_duration=duration,
                                     decoder_status=status, consumed=consumed))
        EVIDENCE['historical_wire_absolute_fields'] = observations

    def test_normal_constructor_copies_absolute_fields_without_calendar(self):
        start, stop = 0x2476226, 0x2476247  # type2普通物品，type1另走2475980。
        raw = historical_decoder.m.rd(start, stop - start)
        self.assertEqual(raw.hex(), '0fb646018843388b4602894320488b4606488943188b460e89433c8b4612894340')
        observations = []
        for deadline, duration in ((0, 0), (1, 2), (CUTOFF, 3600), (2**32 - 1, 2**32 - 1)):
            cpu = CPU(b'')
            source, instance = OUTPUT + 0x1000, OUTPUT + 0x2000
            cpu.reg.update(rsi=source, rbx=instance)
            for offset, value, width in ((1, 1, 1), (2, 3330300, 4), (6, 9, 8),
                                         (0xe, deadline, 4), (0x12, duration, 4)):
                cpu.write(source + offset, value, width)
            self.run_slice(cpu, start, stop)
            self.assertEqual(cpu.read(instance + 0x20, 4), 3330300)
            self.assertEqual(cpu.read(instance + 0x3c, 4), deadline)
            self.assertEqual(cpu.read(instance + 0x40, 4), duration)
            observations.append(dict(input_deadline=deadline, output_deadline=cpu.read(instance + 0x3c, 4),
                                     output_duration=cpu.read(instance + 0x40, 4)))
        EVIDENCE['historical_normal_constructor'] = dict(start=hex(start), stop=hex(stop),
            sha256=hashlib.sha256(raw).hexdigest(), observations=observations)

    def test_item_timeout_indicator_has_strict_less_than_boundary(self):
        start, stop = 0x1e76fba, 0x1e76fd0
        raw = historical_decoder.m.rd(start, stop - start)
        self.assertEqual(raw.hex(), '85ff740f0386f80000003bf8730541b001eb034533c0')
        observations = []
        for deadline, host_time, correction, expected in (
                (0, CUTOFF, 0, False), (CUTOFF, CUTOFF - 1, 0, False),
                (CUTOFF, CUTOFF, 0, False), (CUTOFF, CUTOFF + 1, 0, True),
                (CUTOFF, CUTOFF - 60, 60, False), (CUTOFF, CUTOFF - 60, 61, True)):
            cpu = CPU(b'')
            clock = OUTPUT + 0x1000
            cpu.reg.update(rdi=deadline, rax=host_time, rsi=clock, r8=1)
            cpu.write(clock + 0xf8, correction, 4)
            self.run_slice(cpu, start, stop)
            self.assertEqual(bool(cpu.get('r8b')), expected)
            observations.append(dict(deadline=deadline, host_time=host_time, correction=correction,
                                     item_timeout=bool(cpu.get('r8b'))))
        EVIDENCE['historical_item_timeout_indicator'] = dict(start=hex(start), stop=hex(stop),
            sha256=hashlib.sha256(raw).hexdigest(), observations=observations,
            scope='仅客户端ItemTimeOut提示；不能推出服务器消费或Cron发券边界。')


class TicketRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mall_catalog = MallCatalog()
        cls.gift_catalog = load_catalog()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='partner_ticket_lifetime_role_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.now, self.sequence, self.events = STAMP, 0, []
        self.role = dict(actor_id=ACTOR, name='行侠券期限隔离', career=5, level=200)

    def attach(self, initial=()):
        effect = SimpleNamespace(powers={0: (280, 280), 1: (500, 500)}, ready_at={}, clock=lambda: self.now)
        items = SimpleNamespace(actor=ACTOR, save_path=self.root / 'role.json',
            bag=SimpleNamespace(items={(item.container, item.position): item for item in initial}, effect_handler=effect),
            transfers=SimpleNamespace(stack_limits={}))
        emit = lambda event, **fields: self.events.append(dict(event=event, **fields))
        self.mall = Mall(items, 'partner-ticket-lifetime', emit, catalog=self.mall_catalog, role=self.role)
        self.store = self.mall.store
        self.store.wall_clock = lambda: self.now
        self.gifts = Gifts(self.mall, self.role, 'partner-ticket-lifetime', emit,
                           catalog=self.gift_catalog, clock=lambda: self.now)
        self.partners = NativePartners(self.mall, self.role, emit)

    def packet(self, mid, body):
        self.sequence += 1
        return struct.pack('>IIQQI', 28 + len(body), mid, self.sequence, ACTOR, mid) + body

    def partner_call(self, mid, body):
        raw = self.packet(mid, body)
        packets = self.partners.handle_request(mid, raw)
        reply = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == mid + 1)
        _, status, consumed = decode(0x3B9D970, reply[8:])
        self.assertEqual((status, consumed), (0, len(reply) - 8))
        return struct.unpack_from('>i', reply, 12)[0], raw

    def fixture(self, *items):
        self.attach(items)
        self.mall.persist()

    def test_direct_grant_prepares_bound_timed_ticket_in_draft(self):
        self.fixture()
        before = deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        proposed = deepcopy(before)
        self.store._deliver(proposed, Offer('ticket.lifetime.probe', 3330300, 1, 'points', 0, 1), 1)
        ticket, = [item for item in proposed.items if item.template_id == 3330300]
        self.assertEqual((ticket.count, ticket.flags, ticket.expire_time), (1, 1, ISSUED_DEADLINE))
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        EVIDENCE['direct_grant'] = dict(result='prepared', expire_time=ticket.expire_time, save_unchanged=True)

    def test_native_gift_issues_timed_ticket_and_cold_replay_reuses_receipt(self):
        self.fixture(NormalItem(3000375, 1, 1, 0, flags=1))
        raw = gift_request(1, 0, ACTOR)

        def open_gift():
            packets = self.gifts.handle_request(0x3E80, raw)
            reply = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x3E81)
            self.assertEqual(struct.unpack_from('>i', reply, 13)[0], 0)

        open_gift()
        self.assertFalse(any(item.template_id == 3000375 for item in self.store.state.items))
        ticket, = [item for item in self.store.state.items if item.template_id == 3330300]
        self.assertEqual((ticket.count, ticket.flags, ticket.expire_time), (1, 1, ISSUED_DEADLINE))
        saved = self.store.path.read_bytes()
        self.now += 60
        self.attach()
        open_gift()
        self.assertEqual(self.store.path.read_bytes(), saved)
        EVIDENCE['native_gift'] = dict(expire_time=ticket.expire_time, cold_replay_preserves_save=True)

    def dispatch_fixture(self):
        self.fixture(NormalItem(3330221, 1, 30, 0, flags=1),
                     NormalItem(3330300, 2, 1, 1, flags=1, expire_time=CUTOFF))
        result, _ = self.partner_call(protocol.UNLOCK_REQ, struct.pack('>i', 1))
        self.assertEqual(result, 0)
        draft = deepcopy(self.store.state)
        draft.partners['owned']['1']['level'] = 60
        self.store._commit(draft)
        self.mall._restore()

    def test_existing_timed_ticket_last_second_consumes_after_reload(self):
        self.dispatch_fixture()
        self.now = CUTOFF - 1
        self.attach()
        ticket, = [item for item in self.store.state.items if item.template_id == 3330300]
        self.assertEqual(ticket.expire_time, CUTOFF)
        result, raw = self.partner_call(protocol.DISPATCH_REQ, struct.pack('>iiB', 1, 1001, 0))
        self.assertEqual(result, 0)
        self.assertFalse(any(item.template_id == 3330300 for item in self.store.state.items))
        saved = self.store.path.read_bytes()
        self.now = CUTOFF
        self.attach()
        packets = self.partners.handle_request(protocol.DISPATCH_REQ, raw)
        reply = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == protocol.DISPATCH_REQ + 1)
        self.assertEqual(struct.unpack_from('>i', reply, 12)[0], 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        EVIDENCE['existing_timed_ticket_live'] = dict(fixture_deadline=CUTOFF, original_deadline_recovered=False,
            consume_at=CUTOFF - 1, result=0, cold_reload_preserved_deadline=True,
            replay_at_deadline_unchanged=True, request_hex=raw.hex())

    def test_existing_timed_ticket_rejects_exact_deadline_after_reload(self):
        self.dispatch_fixture()
        self.now = CUTOFF
        self.attach()
        before, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        rows = []
        for now in (CUTOFF, CUTOFF + 1):
            self.now = now
            result, raw = self.partner_call(protocol.DISPATCH_REQ, struct.pack('>iiB', 1, 1001, 0))
            self.assertEqual(result, -120008)
            self.assertEqual(self.store.state, before)
            self.assertEqual(self.store.path.read_bytes(), saved)
            event = next(row for row in reversed(self.events) if row['event'] == 'partner_operation_rejected')
            self.assertEqual(event['reason'], 'Insufficient exchange items')
            rows.append(dict(now=now, result=result, reason=event['reason'], request_hex=raw.hex(), save_unchanged=True))
        EVIDENCE['existing_timed_ticket_expired'] = dict(fixture_deadline=CUTOFF, original_deadline_recovered=False,
            cold_reload_preserved_deadline=True, observations=rows)


def snapshot():
    paths = ['native_item_lifetime.py', 'native_items.py', 'native_mall.py', 'native_mall_catalog.py',
             'native_purchase_store.py', 'native_gifts.py', 'gift_catalog.py', 'native_partners.py',
             'native_partner_catalog.py', 'native_partner_growth.py', 'partner_gameplay.py', 'partner_protocol.py',
             'static/test_mall_partner_ticket_lifetime_20261125.py',
             'static/mall/emulate_empty_actor.py', 'static/current_listen_static.py',
             'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin',
             'static/mall/general_item_resources_20261112/normal_item_policy_rows.json',
             'static/equipment/timed_weapon_resources_20261112/item233_candidate_fields.json']
    paths.extend('static/companions/' + name for name in partner_catalog.TABLE_FILES.values())
    return {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in paths}


def main():
    run_dir = Path(tempfile.mkdtemp(prefix='partner_ticket_lifetime_original_'))
    allowed_root, writes = Path(tempfile.gettempdir()).resolve(), set()

    def allowed(path):
        if isinstance(path, (str, bytes, os.PathLike)):
            resolved = Path(os.fsdecode(path)).resolve()
            if not resolved.is_relative_to(allowed_root):
                raise PermissionError('行侠券测试只可写系统临时目录：' + str(resolved))
            writes.add(str(resolved))

    def guard(event, args):
        if event == 'open':
            path, mode, flags = args
            if (isinstance(mode, str) and any(character in mode for character in 'wax+')) or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
                allowed(path)
        elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
            allowed(args[0])
        elif event in ('os.rename', 'os.replace'):
            allowed(args[0])
            allowed(args[1])

    sys.addaudithook(guard)
    before, started = snapshot(), time.monotonic()
    call_chain_only = sys.argv[1:] == ['--call-chain-only']
    if sys.argv[1:] and not call_chain_only:
        raise ValueError('Supported option: --call-chain-only')
    classes = ((ClientAbsoluteLifetimeTests,) if call_chain_only else
               (OriginalCronTests, ClientAbsoluteLifetimeTests, TicketRuntimeTests))
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(cls) for cls in classes)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    after = snapshot()
    report = dict(schema='partner-ticket-lifetime-original-test-run-20261125-v2',
        suite='historical-client-call-chain-only' if call_chain_only else 'all-ticket-lifetime-tests',
        original_cron_algorithm_recovered=False,
        store_version=native_purchase_store.VERSION, tests_run=result.testsRun, success=result.wasSuccessful(),
        elapsed_seconds=round(time.monotonic() - started, 3),
        failures=[dict(test=str(test), traceback=trace) for test, trace in result.failures],
        errors=[dict(test=str(test), traceback=trace) for test, trace in result.errors],
        sources_stable=before == after, source_hashes_before=before, source_hashes_after=after,
        system_temp_only_enforced=True, write_destination_count=len(writes), evidence=EVIDENCE)
    target = run_dir / 'results.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('RESULT_JSON=' + str(target), flush=True)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
