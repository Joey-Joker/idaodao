"""本次缓存读取边的新专项；不调用旧测试或业务服务。"""
import base64
import hashlib
import json
from pathlib import Path
import struct
import unittest

import child_combined_recent_stage_cache_20261126_audit as audit


class RecentStageCacheTests(unittest.TestCase):
    def test_original_rtti_constructor_and_both_interface_bindings(self):
        primary = audit.decode_type(audit.PRIMARY, 'primary')
        secondary = audit.decode_type(audit.SECONDARY, 'interface')
        self.assertEqual((primary['rtti_name'], primary['object_offset']), ('.?AVManPlayer@@', 0))
        self.assertEqual((secondary['rtti_name'], secondary['object_offset']), ('.?AVManPlayer@@', 0x20))
        cpu = audit.CacheCPU([(0x1a6aaf5, 0x1a6ab0a), (0x1a6b2ba, 0x1a6b2c1)])
        cpu.put('rsi', audit.ACTOR)
        cpu.put('r13d', 0)
        cpu.run(0x1a6aaf5, (0x1a6ab0a,))
        cpu.run(0x1a6b2ba, (0x1a6b2c1,))
        self.assertEqual(cpu.read(audit.ACTOR, 8), audit.PRIMARY)
        self.assertEqual(cpu.read(audit.ACTOR + 0x20, 8), audit.SECONDARY)
        self.assertEqual(cpu.read(audit.ACTOR + 0x3c60, 4), 0)
        self.assertEqual(struct.unpack('<Q', audit.native.rd(audit.SECONDARY + 8, 8))[0], 0x1a6deb0)
        self.assertEqual(struct.unpack('<Q', audit.native.rd(audit.SECONDARY + 0x30, 8))[0], 0x1a7b7f0)

    def test_update_passes_same_primary_this_to_request_owner(self):
        cpu = audit.CacheCPU([(0x1a6df0a, 0x1a6df0d), (0x1a6efdb, 0x1a6efe7)])
        cpu.put('rcx', audit.ACTOR + 0x20)
        cpu.run(0x1a6df0a, (0x1a6df0d,))
        cpu.run(0x1a6efdb, (0x1a74b20,))
        self.assertEqual(cpu.get('rcx'), audit.ACTOR)
        self.assertIn(0x1a6efe2, cpu.executed)
        for a, b, reg, expected in (
                (0x1a6deb0, 0x1a6fc46, 'rsi', ['0x1a6df0a', '0x1a6fc42']),
                (0x1a74b20, 0x1a756a2, 'rdi', ['0x1a74b57', '0x1a7569e']),
                (0x1a756b0, 0x1a75a9e, 'rbx', ['0x1a756d7', '0x1a75a5d'])):
            self.assertEqual([r['va'] for r in audit.register_writers(a, b, reg)], expected)

    def test_interface_writer_and_primary_reader_use_identical_address(self):
        for kind, expected in ((1, 123), (2, 456), (6, 123), (7, 456)):
            with self.subTest(kind=kind):
                cpu = audit.CacheCPU([(0x1a7b8ea, 0x1a7b904)])
                cpu.put('rdi', audit.ACTOR + 0x20)
                cpu.put('r14', audit.FULL)
                cpu.put('rsi', audit.PREVIOUS)
                cpu.write(audit.FULL + 0x78, kind, 4)
                cpu.write(audit.PREVIOUS + 0x88, 456, 4)
                cpu.write(audit.ACTOR + 0x3c60, 123, 4)
                cpu.run(0x1a7b8ea, (0x1a7b904,))
                self.assertEqual(cpu.read(audit.ACTOR + 0x3c60, 4), expected)

    def test_same_root_nonlast_returns_al1_and_allows_existing_request(self):
        for group_type in (1, 6):
            with self.subTest(group_type=group_type):
                cpu = audit.fixture(group_type=group_type)
                before_actor = cpu.bytes(audit.ACTOR, 0x4360)
                before_full = cpu.bytes(audit.FULL, 0xa0)
                cpu.run(0x1a7574b, (0x1a757bc, 0x1a75a55))
                self.assertEqual(cpu.stopped_at, 0x1a75a55)
                self.assertEqual(cpu.get('al'), 1)
                self.assertIn(0x49e6bc0, cpu.executed)
                audit.follow_existing_request(cpu)
                sender_calls = [r for r in cpu.external_calls if r['target'] == '0x1a76bc0']
                self.assertEqual(len(sender_calls), 1)
                self.assertEqual(sender_calls[0]['va'], '0x1a74ef1')
                self.assertEqual(int(sender_calls[0]['rcx'], 16), audit.ACTOR)
                self.assertEqual(cpu.bytes(audit.ACTOR, 0x4360), before_actor)
                self.assertEqual(cpu.bytes(audit.FULL, 0xa0), before_full)
                self.assertEqual(cpu.read(audit.ACTOR + 0x3b78, 4), audit.REQUEST_SPELL)
                self.assertNotEqual(audit.REQUEST_SPELL, audit.CACHE_SPELL)
                self.assertFalse([w for w in cpu.observed_writes
                                  if audit.ACTOR <= w[0] < audit.ACTOR + 0x4360])

    def test_last_or_other_root_falls_through_without_inventing_gate_result(self):
        for args in (dict(last=True), dict(same_root=False)):
            with self.subTest(args=args):
                cpu = audit.consume_cache(**args)
                self.assertEqual(cpu.stopped_at, 0x1a757bc)
                self.assertFalse([r for r in cpu.external_calls if r['target'] == '0x1a76bc0'])
                if args.get('last'):
                    self.assertIn(0x49e6bc0, cpu.executed)
                else:
                    self.assertNotIn(0x49e6bc0, cpu.executed)

    def test_other_request_types_skip_this_cache_and_empty_vector_is_nonlast(self):
        for group_type in (0, 2, 7):
            with self.subTest(group_type=group_type):
                cpu = audit.consume_cache(group_type=group_type)
                self.assertEqual(cpu.stopped_at, 0x1a757bc)
                self.assertNotIn(0x1a75760, cpu.executed)
                self.assertEqual(cpu.external_calls, [])
        cpu = audit.consume_cache(empty_vector=True)
        self.assertEqual(cpu.stopped_at, 0x1a75a55)
        self.assertEqual(cpu.get('al'), 1)

    def test_full_functions_source_hashes_and_next_instruction_reread(self):
        evidence = json.loads((audit.HERE / (audit.PREFIX + '_evidence.json')).read_text(encoding='utf-8'))
        gate = next(r for r in evidence['code'] if r['label'] == 'request_gate_complete')
        self.assertEqual(gate['pdata_parts'], [['0x1a756b0', '0x1a75a9e']])
        self.assertEqual(gate['instructions'][-1]['instruction'].strip(), 'ret')
        self.assertFalse({'0x1a76bc0', '0x1d4f150'} &
                         {r.get('direct_target') for r in gate['control_edges']})
        rows = evidence['code'] + evidence['data']
        rows += [r['next_instruction']['evidence'] for r in evidence['code']]
        for row in rows:
            with self.subTest(label=row['label']):
                raw = base64.b64decode(row['bytes_base64'])
                self.assertEqual(len(raw), row['length'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
                with Path(row['source']).open('rb') as stream:
                    stream.seek(row['offset'])
                    self.assertEqual(stream.read(len(raw)), raw)
                if 'instructions' in row:
                    self.assertEqual(sum(len(bytes.fromhex(i['bytes'])) for i in row['instructions']), len(raw))
                    self.assertEqual(row['end'], row['next_instruction']['va'])
                    self.assertEqual(row['instructions'][-1]['instruction'].strip(), 'ret')
        for row in evidence['sources']:
            with Path(row['path']).open('rb') as stream:
                self.assertEqual(hashlib.file_digest(stream, 'sha256').hexdigest(), row['sha256'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
