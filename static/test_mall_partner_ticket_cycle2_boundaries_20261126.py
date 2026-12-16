"""原行侠券期限字段与现有绝对期限券的跨日/领奖/重放边界。"""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
for directory in (ROOT, ROOT / 'static/mall'):
    sys.path.insert(0, str(directory))

from decode_common_reward_ptt_20261112 import Reader
from gift_catalog import load_catalog
from native_gifts import Gifts
import native_item_lifetime as lifetime
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_partners import NativePartners
import native_partner_catalog as catalog
import native_purchase_store
import partner_protocol as protocol

ACTOR = 0x10000034FA033
LOCAL = timezone(timedelta(hours=8))
MIDNIGHT = int(datetime(2026, 11, 30, tzinfo=LOCAL).timestamp())
FIELDS = ('enumExpireType', 'nExpireDuration', 'ExpireCronArray', 'nCronCycle',
          'enumExpireType2', 'nExpireDuration2', 'ExpireCron2Array', 'nCronCycle2',
          'bIsInMailBeginExpire', 'bIsInMailBeginExpire2')
EVIDENCE = {}


class OriginalFields(unittest.TestCase):
    def test_serialized_original_fields_include_cycle2(self):
        resource = ROOT / 'static/mall/general_item_resources_20261112'
        raw = (resource / 'ItemTable_Retail_plain.bin').read_bytes()
        index = json.loads((resource / 'normal_item_policy_rows.json').read_bytes())['3330300']
        fields = json.loads((ROOT / 'static/equipment/timed_weapon_resources_20261112/item233_candidate_fields.json').read_bytes())
        reader = Reader(raw)
        reader.pos = index['source_offset']
        self.assertEqual(reader.number('<H'), len(fields))
        row, spans = {}, {}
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
            spans[name] = dict(offset=start, size=reader.pos - start, hex=raw[start:reader.pos].hex())
        self.assertEqual(row['dwStringID'], 3330300)
        self.assertEqual(reader.pos, index['source_offset'] + index['source_size'])
        values = {key: row[key] for key in FIELDS}
        self.assertEqual(list(values.values()), [1, 0, ['0', '0', '0', '1', '00', '00'], 2,
                                               0, 0, [], 1, False, False])
        self.assertEqual(spans['ExpireCronArray']['size'], 18)
        EVIDENCE['original_fields'] = dict(values=values, spans={key: spans[key] for key in FIELDS},
            row_offset=index['source_offset'], row_size=index['source_size'],
            algorithm_recovered=False, native_object_span_96_is_serialized_length=False)

    def test_ticket_and_wines_expire_on_second_monday(self):
        observations = []
        for stamp, deadline in (('2026-11-29T23:59:59', '2026-12-07'),
                                ('2026-11-30T00:00:00', '2026-12-14'),
                                ('2026-11-30T00:00:01', '2026-12-14'),
                                ('2026-12-06T23:59:59', '2026-12-14'),
                                ('2026-12-07T00:00:00', '2026-12-21'),
                                ('2026-12-07T00:00:01', '2026-12-21'),
                                ('2026-12-31T23:59:59', '2027-01-11'),
                                ('2027-01-01T00:00:00', '2027-01-11')):
            epoch = int(datetime.fromisoformat(stamp).replace(tzinfo=LOCAL).timestamp())
            expected = int(datetime.fromisoformat(deadline).replace(tzinfo=LOCAL).timestamp())
            for item in (3330300, 1083006, 1083010):
                with self.subTest(item=item, stamp=stamp):
                    self.assertEqual(lifetime.initial_fields(item, epoch), (expected, 0))
            observations.append(dict(input_time=stamp + '+08:00', epoch=epoch,
                expected_deadline=expected))
        EVIDENCE['grant_deadline_vectors'] = observations


class NativeBoundaries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mall_catalog, cls.gift_catalog = MallCatalog(), load_catalog()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='partner_ticket_cycle2_role_')
        self.addCleanup(temporary.cleanup)
        self.base_path = Path(temporary.name) / 'role.json'
        self.now, self.sequence, self.events = MIDNIGHT - 1800, 10000, []
        self.role = dict(actor_id=ACTOR, name='行侠券跨日隔离', career=5, level=200)

    def attach(self, initial=()):
        effect = SimpleNamespace(powers={0: (280, 280), 1: (500, 500)}, ready_at={}, clock=lambda: self.now)
        items = SimpleNamespace(actor=ACTOR, save_path=self.base_path,
            bag=SimpleNamespace(items={(item.container, item.position): item for item in initial}, effect_handler=effect),
            transfers=SimpleNamespace(stack_limits={}))
        emit = lambda event, **fields: self.events.append(dict(event=event, **fields))
        self.mall = Mall(items, 'partner-ticket-cycle2-boundaries', emit, catalog=self.mall_catalog, role=self.role)
        self.store = self.mall.store
        self.path = self.store.path
        self.store.wall_clock = lambda: self.now
        self.partners = NativePartners(self.mall, self.role, emit)
        self.gifts = Gifts(self.mall, self.role, 'partner-ticket-cycle2-boundaries', emit,
                           catalog=self.gift_catalog, clock=lambda: self.now)

    def raw(self, mid, body=b''):
        self.sequence += 1
        return struct.pack('>IIQQI', 28 + len(body), mid, self.sequence, ACTOR, mid) + body

    def call(self, mid, body=b'', raw=None):
        raw = self.raw(mid, body) if raw is None else raw
        packets = self.partners.handle_request(mid, raw)
        reply, = [packet for packet in packets if int.from_bytes(packet[4:8], 'big') == mid + 1]
        self.assertEqual(int.from_bytes(reply[:4], 'big'), len(reply))
        return struct.unpack_from('>i', reply, 12)[0], raw, reply

    def prepare(self, deadline, count=5):
        self.attach((NormalItem(3330221, 1, 30, 0, flags=1),
                     NormalItem(3330300, 2, count, 1, flags=1, expire_time=deadline)))
        self.mall.persist()
        self.assertEqual(self.call(protocol.UNLOCK_REQ, struct.pack('>i', 1))[0], 0)
        draft = deepcopy(self.store.state)
        draft.partners['owned']['1']['level'] = 60
        self.store._commit(draft)
        self.mall._restore()

    def remaining(self):
        raw = self.raw(protocol.DISPATCH_INFO_REQ, struct.pack('>i', 0))
        reply, = self.partners.handle_request(protocol.DISPATCH_INFO_REQ, raw)
        self.assertEqual(int.from_bytes(reply[4:8], 'big'), protocol.DISPATCH_INFO_RSP)
        rows = struct.unpack_from('>i', reply, 12)[0]
        offset = 16 + rows * 16
        count = struct.unpack_from('>i', reply, offset)[0]
        values = list(struct.unpack_from('>' + 'i' * count, reply, offset + 4))
        self.assertEqual(offset + 4 + count * 4, len(reply))
        return values

    def frozen_replay(self, mid, raw):
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        status, _, reply = self.call(mid, raw=raw)
        self.assertEqual(status, 0)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        return reply

    def test_midnight_preserves_deadline_and_paid_dispatch_can_be_claimed_once(self):
        self.prepare(MIDNIGHT, count=3)
        rule = catalog.dispatches()[1001]
        limit, cost = int(rule['nFirstModuleLimit']), int(rule['nCostItemCount'])
        status, dispatch, _ = self.call(protocol.DISPATCH_REQ, struct.pack('>iiB', 1, 1001, 0))
        self.assertEqual(status, 0)
        ready = self.store.state.partners['dispatches']['1001']['ready_at']
        self.assertGreater(ready, MIDNIGHT)
        self.now = MIDNIGHT - 1
        self.assertEqual(self.remaining()[0], limit - int(rule['nDispatchCount']))
        self.now = MIDNIGHT
        self.attach()
        self.assertEqual(self.remaining()[0], limit)
        ticket, = [item for item in self.store.state.items if item.template_id == 3330300]
        self.assertEqual((ticket.expire_time, ticket.count), (MIDNIGHT, 3 - cost))
        self.frozen_replay(protocol.DISPATCH_REQ, dispatch)
        self.now = ready - 1
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        self.assertEqual(self.call(protocol.DISPATCH_REWARD_REQ, struct.pack('>ii', 1, 1001))[0], -120008)
        self.assertEqual((self.store.state, self.path.read_bytes()), (before, saved))
        self.now = ready
        self.assertEqual(self.call(protocol.DISPATCH_REWARD_REQ, struct.pack('>ii', 1, 1001))[0], 0)
        reward = self.raw(protocol.DISPATCH_REWARD_REQ, struct.pack('>ii', 1, 1001))
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        self.assertEqual(self.call(protocol.DISPATCH_REWARD_REQ, raw=reward)[0], -120008)
        self.assertEqual(self.call(protocol.DISPATCH_REQ, struct.pack('>iiB', 1, 1001, 0))[0], -120008)
        self.assertEqual(self.events[-1]['reason'], 'Insufficient exchange items')
        self.assertEqual((self.store.state, self.path.read_bytes()), (before, saved))
        self.now += 86400
        self.attach()
        ticket, = [item for item in self.store.state.items if item.template_id == 3330300]
        self.assertEqual(ticket.expire_time, MIDNIGHT)
        EVIDENCE['cross_midnight'] = dict(fixture_deadline=MIDNIGHT, fixture_is_original_algorithm_output=False,
            started_at=MIDNIGHT - 1800, ready_at=ready, remaining_before=limit - 1, remaining_after=limit,
            expiry_preserved_on_reload=True, claim_at_ready_after_ticket_expiry=0,
            fresh_duplicate_claim=-120008, reuse_expired_ticket=-120008, save_unchanged_on_failures=True)

    def test_reuse_then_old_dispatch_and_reward_replay_do_not_rewind_or_duplicate(self):
        self.now = MIDNIGHT + 8 * 3600
        self.prepare(MIDNIGHT + 3 * 86400)
        status, old_dispatch, old_reply = self.call(protocol.DISPATCH_REQ, struct.pack('>iiB', 1, 1001, 0))
        self.assertEqual(status, 0)
        self.now = self.store.state.partners['dispatches']['1001']['ready_at']
        status, old_reward, _ = self.call(protocol.DISPATCH_REWARD_REQ, struct.pack('>ii', 1, 1001))
        self.assertEqual(status, 0)
        self.assertEqual(self.call(protocol.DISPATCH_REQ, struct.pack('>iiB', 1, 1001, 0))[0], 0)
        current = deepcopy(self.store.state.partners['dispatches']['1001'])
        self.assertGreater(current['ready_at'], struct.unpack_from('>i', old_reply, 24)[0])
        expected_remaining = int(catalog.dispatches()[1001]['nFirstModuleLimit']) - 2
        self.assertEqual(self.remaining()[0], expected_remaining)
        self.now += 1
        self.attach()
        replay_reply = self.frozen_replay(protocol.DISPATCH_REQ, old_dispatch)
        self.assertEqual(replay_reply, old_reply)
        self.frozen_replay(protocol.DISPATCH_REWARD_REQ, old_reward)
        self.assertEqual(self.store.state.partners['dispatches']['1001'], current)
        self.assertEqual(self.remaining()[0], expected_remaining)
        self.now = current['ready_at']
        status, second_reward, _ = self.call(protocol.DISPATCH_REWARD_REQ, struct.pack('>ii', 1, 1001))
        self.assertEqual(status, 0)
        self.now += 86400
        self.attach()
        for mid, raw in ((protocol.DISPATCH_REQ, old_dispatch), (protocol.DISPATCH_REWARD_REQ, old_reward),
                         (protocol.DISPATCH_REWARD_REQ, second_reward)):
            self.frozen_replay(mid, raw)
        self.assertEqual(self.store.state.partners['dispatches']['1001']['claimed'], 1)
        self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == 3330300), 3)
        for tid in (3330601, 3330602, 3330603, 3330897):
            self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == tid), 2)
        EVIDENCE['repeated_task_and_replays'] = dict(dispatch_commits=2, reward_commits=2, ticket_count=3,
            rewards_each=2, daily_remaining_after_two=expected_remaining, old_receipts_preserved=True,
            replays_after_reload_and_next_day_unchanged=True,
            dispatch_receipt_returns_original_end_time=struct.unpack_from('>i', replay_reply, 24)[0],
            later_dispatch_end_time=current['ready_at'],
            acknowledgement_scope='原请求回执保留原结束时间；完整伙伴列表来自当前状态，未回滚后续任务。')

    def test_gifts_opened_across_week_boundary_keep_distinct_ticket_deadlines(self):
        self.attach((NormalItem(3000375, 1, 2, 0, flags=1),))
        self.mall.persist()
        body = struct.pack('>BBHBIHHHi', 3, 2, 0, 0, 0, 0, 0, 0, 0)

        def open_gift(raw):
            reply, = [p for p in self.gifts.handle_request(0x3e80, raw) if int.from_bytes(p[4:8], 'big') == 0x3e81]
            self.assertEqual(struct.unpack_from('>i', reply, 13)[0], 0)

        self.now = MIDNIGHT - 1
        sunday_request = self.raw(0x3e80, body)
        open_gift(sunday_request)
        self.now = MIDNIGHT
        self.attach()
        saved = self.path.read_bytes()
        open_gift(sunday_request)
        self.assertEqual(self.path.read_bytes(), saved)
        monday_request = self.raw(0x3e80, body)
        open_gift(monday_request)
        tickets = sorted((item.expire_time, item.count, item.flags) for item in self.store.state.items
                         if item.template_id == 3330300)
        self.assertEqual(tickets, [(MIDNIGHT + 7 * 86400, 1, 1), (MIDNIGHT + 14 * 86400, 1, 1)])
        self.assertFalse(any(item.template_id == 3000375 for item in self.store.state.items))

        self.attach()
        saved = self.path.read_bytes()
        open_gift(monday_request)
        self.assertEqual(self.path.read_bytes(), saved)
        EVIDENCE['gift_grants_across_weeks'] = dict(tickets=tickets, cold_replays_preserve_save=True)


def main():
    run_dir = Path(tempfile.mkdtemp(prefix='partner_ticket_cycle2_results_'))
    allowed_root, writes, source_before = Path(tempfile.gettempdir()).resolve(), set(), {}
    in_hash = False

    def digest(path):
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()

    def observe(path):
        nonlocal in_hash
        if in_hash or not isinstance(path, (str, bytes, os.PathLike)):
            return
        resolved = Path(os.fsdecode(path)).resolve()
        if resolved.is_relative_to(ROOT) and resolved.is_file() and str(resolved) not in source_before:
            in_hash = True
            try:
                source_before[str(resolved)] = digest(resolved)
            finally:
                in_hash = False

    def allowed(path):
        if isinstance(path, (str, bytes, os.PathLike)):
            resolved = Path(os.fsdecode(path)).resolve()
            if not resolved.is_relative_to(allowed_root):
                raise PermissionError('行侠券专项仅写系统临时目录：' + str(resolved))
            writes.add(str(resolved))

    def guard(event, args):
        if event == 'open':
            path, mode, flags = args
            if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
                allowed(path)
            else:
                observe(path)
        elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
            allowed(args[0])
        elif event in ('os.rename', 'os.replace'):
            allowed(args[0])
            allowed(args[1])

    sys.addaudithook(guard)
    for module in list(sys.modules.values()):
        filename = getattr(module, '__file__', None)
        if filename:
            observe(filename)
    log, started = io.StringIO(), time.monotonic()
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(cls)
                               for cls in (OriginalFields, NativeBoundaries))
    result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    source_after = {path: digest(Path(path)) for path in list(source_before)}
    report = dict(schema='partner-ticket-cycle2-boundaries-20261126-v1',
        generated_at=datetime.now(LOCAL).isoformat(), tests_run=result.testsRun, success=result.wasSuccessful(),
        failures=[dict(test=str(test), traceback=trace) for test, trace in result.failures],
        errors=[dict(test=str(test), traceback=trace) for test, trace in result.errors],
        elapsed_seconds=round(time.monotonic() - started, 3), store_version=native_purchase_store.VERSION,
        production_modified=False, original_algorithm_recovered=False,
        fixture_scope='验证已记录期限的消费边界，以及按双周规则新发行侠券的开盒、分堆和冷读重放。',
        sources_stable=source_before == source_after, source_hashes_before=source_before,
        source_hashes_after=source_after, system_temp_only_enforced=True,
        writes=sorted(writes), evidence=EVIDENCE)
    (run_dir / 'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (run_dir / 'run.log').write_text(log.getvalue(), encoding='utf-8')
    print(log.getvalue())
    print('RESULT_DIRECTORY=' + str(run_dir), flush=True)
    return 0 if result.wasSuccessful() and report['sources_stable'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
