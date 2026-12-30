"""flag 回调取证专项：原赋值/链接/跳转指令与原字节回读，不计业务测试。"""
import base64
import hashlib
import json
import struct
from pathlib import Path
import unittest

import child_combined_flag_callbacks_20261126_audit as audit


class FlagCallbackEvidenceTests(unittest.TestCase):
    def test_initializer_recovers_all_seven_original_bindings(self):
        rows, cpu = audit.recover_registration()
        self.assertEqual({int(r['flag'], 16): int(r['callback'], 16) for r in rows}, audit.EXPECTED)
        self.assertEqual([r['callback_write_va'] for r in rows],
                         ['0x62e472', '0x62e491', '0x62e4b0', '0x62e4cf',
                          '0x62e4ee', '0x62e50d', '0x62e52c'])
        self.assertEqual(len(cpu.external_calls), 7)

    def test_real_new_node_links_key_callback_and_next(self):
        for key in (1, 0x80, 0x100):
            with self.subTest(key=key):
                previous = audit.OUTPUT + 0x4000
                cpu, node, buckets = audit.insert_native_node(key, previous)
                self.assertEqual(cpu.read(node, 4), key)
                self.assertEqual(cpu.read(node + 8, 8), 0)
                self.assertEqual(cpu.read(node + 16, 8), previous)
                self.assertEqual(cpu.read(buckets, 8), node)
                self.assertEqual(cpu.get('rax'), node + 8)
                self.assertIn(0x2cc8dcd, cpu.executed)

    def test_existing_node_returns_same_callback_slot(self):
        cpu = audit.CPU([(0x2cc8df5, 0x2cc8df9)])
        cpu.put('rax', audit.OUTPUT)
        cpu.run(0x2cc8df5, (0x2cc8df9,))
        self.assertEqual(cpu.get('rax'), audit.OUTPUT + 8)

    def test_real_thunks_preserve_actor_and_descriptor_for_six_targets(self):
        expected = {
            'ManPlayer': {1: 0x1a7b7f0, 0x80: 0x1a7c390, 0x100: 0x1a7c530},
            'ManPuppet': {1: 0x1a29390, 0x80: 0x1a29750, 0x100: 0x1a29800},
        }
        for kind, table in audit.TABLES.items():
            for flag in audit.SLOTS:
                with self.subTest(actor=kind, flag=flag):
                    cpu, target, actor, descriptor = audit.dispatch_thunk(flag, table)
                    self.assertEqual(target, expected[kind][flag])
                    self.assertEqual(cpu.stopped_at, target)
                    self.assertEqual(cpu.get('rcx'), actor)
                    self.assertEqual(cpu.get('rdx'), descriptor)
                    self.assertEqual(len(cpu.executed), 2)

    def test_terminal_preprocessor_requires_matching_spell_and_flow(self):
        for flag in (0x80, 0x100):
            for spell in (False, True):
                for flow in (False, True):
                    with self.subTest(flag=flag, spell=spell, flow=flow):
                        cpu, preproc = audit.terminal_preprocessor(flag, spell, flow)
                        self.assertEqual(len(cpu.external_calls), int(spell and flow))
                        if cpu.external_calls:
                            self.assertEqual(cpu.external_calls[0]['rcx'], hex(preproc))
                            self.assertEqual(cpu.external_calls[0]['va'],
                                '0x1a7c4a6' if flag == 0x80 else '0x1a7c659')

    def test_flag80_interrupt_edge_uses_preprocessor_flags_and_outer_actor(self):
        for flags in (0, 2, 8, 10):
            with self.subTest(flags=flags):
                cpu, _ = audit.terminal_preprocessor(0x80, preproc_flags=flags)
                if flags == 2:
                    self.assertEqual(cpu.stopped_at, 0x1a7dac0)
                    self.assertIn(0x1a7c48e, cpu.executed)
                    self.assertEqual(cpu.get('rcx'), audit.OUTPUT - 0x20)
                    self.assertFalse(cpu.external_calls)
                else:
                    self.assertEqual(cpu.stopped_at, 0x1a7c4a9)
                    self.assertEqual(cpu.external_calls[0]['va'], '0x1a7c4a6')

    def test_constructed_preprocessor_tables_close_three_slots(self):
        for table in audit.PREPROCESSOR_TABLES:
            with self.subTest(table=hex(table)):
                for offset, target in ((0x18, 0x3717010), (0x30, 0x3717050),
                    (0x28, 0x3717b10 if table == 0x579f0f0 else 0x3717090)):
                    self.assertEqual(struct.unpack('<Q', audit.native.rd(table + offset, 8))[0], target)

    def test_active_finish_interrupt_markers_preserve_other_state(self):
        for start, end, mask in ((0x3717016, 0x371701a, 6),
                (0x3717056, 0x371705a, 8), (0x3717096, 0x371709a, 8),
                (0x3717b1a, 0x3717b1e, 8)):
            for flags in (0, 1, 2, 6, 8, 10, 0x80000001):
                with self.subTest(start=hex(start), flags=flags):
                    cpu = audit.CPU([(start, end)])
                    cpu.put('rcx', audit.OUTPUT)
                    cpu.write(audit.OUTPUT + 0x10, 19121401, 4)
                    cpu.write(audit.OUTPUT + 0x14, 65535, 2)
                    cpu.write(audit.OUTPUT + 0x20, flags, 4)
                    cpu.run(start, (end,))
                    self.assertEqual(cpu.read(audit.OUTPUT + 0x20, 4), flags | mask)
                    self.assertEqual(cpu.read(audit.OUTPUT + 0x10, 4), 19121401)
                    self.assertEqual(cpu.read(audit.OUTPUT + 0x14, 2), 65535)

    def test_evidence_raw_boundaries_hashes_and_next_instruction(self):
        evidence = json.loads((audit.HERE / (audit.PREFIX + '_evidence.json')).read_text(encoding='utf-8'))
        rows = evidence['code'] + evidence['data']
        rows += [r['next_instruction']['evidence'] for r in evidence['code']]
        for row in rows:
            with self.subTest(label=row['label']):
                raw = base64.b64decode(row['bytes_base64'])
                self.assertEqual(len(raw), row['length'])
                self.assertEqual(int(row['end'], 16) - int(row['start'], 16), len(raw))
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
                with Path(row['source']).open('rb') as stream:
                    stream.seek(row['offset'])
                    self.assertEqual(stream.read(len(raw)), raw)
                if 'instructions' in row:
                    self.assertEqual(sum(len(bytes.fromhex(i['bytes'])) for i in row['instructions']), len(raw))
                    self.assertEqual(row['next_instruction']['va'], row['end'])
        for source in evidence['sources']:
            with Path(source['path']).open('rb') as stream:
                self.assertEqual(hashlib.file_digest(stream, 'sha256').hexdigest(), source['sha256'])

    def test_evidence_records_constructor_entry_and_complete_callback_ranges(self):
        evidence = json.loads((audit.HERE / (audit.PREFIX + '_evidence.json')).read_text(encoding='utf-8'))
        entry = next(r for r in evidence['data'] if r['label'] == 'initializer_array_entry')
        self.assertEqual(int.from_bytes(base64.b64decode(entry['bytes_base64']), 'little'), 0x62e440)
        code = {r['label']: r for r in evidence['code']}
        for label in ('player_flag1', 'player_flag80', 'player_flag100',
                      'puppet_flag1', 'puppet_flag80', 'puppet_flag100'):
            self.assertEqual(code[label]['instructions'][-1]['instruction'].strip(), 'ret')
            # 只证明已保存的第一层没有直接 sender；未把间接/更深层当作阴性。
            self.assertNotIn('0x1d4f150',
                [edge.get('direct_target') for edge in code[label]['calls_and_tail_jumps']])
        self.assertEqual(code['player_flag1']['end'], '0x1a7bcc8')
        self.assertEqual(code['player_flag100']['end'], '0x1a7c92e')


if __name__ == '__main__':
    unittest.main(verbosity=2)
