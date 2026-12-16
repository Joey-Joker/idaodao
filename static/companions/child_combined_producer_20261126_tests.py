"""原字节和合成内存分支专项；不导入生产会话，不启动原客户端。"""
import base64
import hashlib
import json
from pathlib import Path
import struct
import unittest

import child_combined_producer_20261126_audit as audit


class ProducerEvidenceTests(unittest.TestCase):
    def test_packet_flag_table_all_2048_combinations(self):
        mapping = (1, 2, 4, 0x20, 0x400, 0x800, 8, 0x10, 0x40, 0x80, 0x100)
        for packet in range(2048):
            expected = sum(flag for bit, flag in enumerate(mapping) if packet & (1 << bit))
            if expected & 2 and expected & 0x58:
                expected &= ~2
            if expected & 0x81 == 0x81:
                expected = 0x200
            actual, cpu = audit.packet_flags(packet)
            self.assertEqual(actual, expected, hex(packet))
            self.assertEqual(cpu.external_calls, [])

    def test_pending_initialization_has_exact_flow_spell_and_append(self):
        cpu, record, owner, vector = audit.enqueue_initialization(12401201, 0xffff)
        self.assertEqual(cpu.read(record, 2), 0xffff)
        self.assertEqual(cpu.read(record + 4, 4), 12401201)
        self.assertEqual(cpu.read(record + 8, 4), 0)
        self.assertEqual(cpu.read(owner + 8, 8), vector)
        self.assertEqual(cpu.read(owner + 0x10, 8), vector + 8)
        self.assertEqual(cpu.read(vector, 8), record)
        self.assertEqual(cpu.read(record + 0x38, 24), 0)
        self.assertEqual(cpu.external_calls, [])

    def test_only_type2_aggregates_root_pending(self):
        for group_type in (2, 6, 7):
            cpu, record = audit.group_aggregation(group_type, 1, 1001, last_spell=1002)
            self.assertEqual(len(cpu.external_calls), 2 if group_type == 2 else 0)
            self.assertEqual(cpu.read(record + 8, 4), 1 if group_type == 2 else 0)
            self.assertEqual(0x3718dcb in cpu.executed, group_type == 2)

    def test_type2_last_stage_marks_100_from_original_vector_predicate(self):
        cpu, record = audit.group_aggregation(2, 2, 1002, last_spell=1002)
        self.assertEqual(cpu.read(record + 8, 4), 0x100)
        self.assertIn(0x49e6c13, cpu.executed)
        cpu, record = audit.group_aggregation(2, 2, 1001, last_spell=1002)
        self.assertEqual(cpu.read(record + 8, 4), 0)

    def test_pending_cleanup_uses_terminal_mask_and_explicit_force(self):
        for flags in (0, 1, 2, 0x40, 0x80, 0x100, 0x180, 0x200, 0x800):
            for force in (0, 1):
                decision, cpu = audit.cleanup_decision(flags, force)
                self.assertEqual(decision, bool(force or flags & 0x180), (flags, force))
                self.assertEqual(cpu.external_calls, [])

    def test_accumulate_path_type6_type7_reset_and_exit(self):
        for group_type in (4, 6, 7):
            cpu = audit.accumulate_type_gate(group_type)
            if group_type == 4:
                self.assertEqual(cpu.stopped_at, 0x1a79f5d)
                self.assertEqual(cpu.external_calls, [])
            else:
                self.assertEqual(cpu.stopped_at, 0x1a79fcd)
                self.assertEqual([c['target'] for c in cpu.external_calls], ['0x1a83e20'])

    def test_accumulate_selects_bucket_at_boundaries_without_dispatch(self):
        entries = [(9001, 1.0), (9002, 3.0), (9003, 4.0)]
        for elapsed, expected in ((0, 9001), (.99, 9001), (1, 9002), (2.99, 9002),
                                  (3, 9003), (4, 9003), (100, 9003)):
            selected, cpu = audit.accumulated_selection(elapsed, entries)
            self.assertEqual(selected, expected, elapsed)
            self.assertEqual(cpu.external_calls, [])
        self.assertEqual(audit.accumulated_selection(0, [])[0], 9000)

    def test_recent_type6_gate_returns_true_without_changing_spell(self):
        cpu = audit.recent_request_gate(6)
        self.assertEqual(cpu.stopped_at, 0x1a75a36)
        self.assertIn(0x49e6bc0, cpu.executed)
        self.assertEqual(cpu.read(audit.OUTPUT + 0x78, 4), 6)
        self.assertEqual(audit.recent_request_gate(6, last=True).stopped_at, 0x1a757bc)
        self.assertEqual(audit.recent_request_gate(6, same_root=False).stopped_at, 0x1a757bc)
        self.assertEqual(audit.recent_request_gate(7).stopped_at, 0x1a757bc)

    def test_saved_manifest_rereads_boundaries_and_call_edges(self):
        manifest = json.loads((audit.HERE / (audit.PREFIX + '_evidence.json')).read_text(encoding='utf-8'))
        records = manifest['code'] + manifest['data']
        records += [row['next_instruction'] for row in manifest['code']]
        for record in records:
            raw = base64.b64decode(record['bytes_base64'], validate=True)
            self.assertEqual(len(raw), record['length'])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), record['sha256'])
            with Path(record['source']).open('rb') as stream:
                stream.seek(record['offset'])
                self.assertEqual(stream.read(len(raw)), raw, record['label'])
        instructions = {row['va']: row for block in manifest['code'] for row in block['instructions']}
        for site, target in manifest['direct_edges']:
            raw = bytes.fromhex(instructions[site]['bytes'])
            self.assertEqual(raw[0], 0xe8)
            self.assertEqual(int(site, 16) + 5 + struct.unpack('<i', raw[1:])[0], int(target, 16))
        for edge in manifest['indirect_edges']:
            target = audit.native.rd(int(edge['table'], 16) + int(edge['slot'], 16), 8)
            self.assertEqual(struct.unpack('<Q', target)[0], int(edge['target'], 16))
        self.assertEqual(audit.native.rd(0x582fd98, 4), struct.pack('<f', 1000.0))
        self.assertEqual(audit.native.rd(0x69bcd0, 3), bytes.fromhex('c20000'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
