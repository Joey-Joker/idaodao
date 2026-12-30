"""仅验证本条新闭合边；不运行任何旧专项或业务测试。"""
import base64
import hashlib
import json
from pathlib import Path
import struct
import unittest

import child_combined_finish_actor_callback_20261126_audit as audit


class FinishActorCallbackTests(unittest.TestCase):
    def test_primary_type_and_slot_from_original_constructor_and_rtti(self):
        self.assertEqual(struct.unpack('<Q', audit.native.rd(audit.PRIMARY + 0x3d0, 8))[0],
                         audit.IMPLEMENTATION)
        primary = audit.decode_type(audit.PRIMARY, 'primary')
        secondary = audit.decode_type(audit.SECONDARY, 'secondary')
        self.assertEqual((primary['rtti_name'], secondary['rtti_name']),
                         ('.?AVManPlayer@@', '.?AVManPlayer@@'))
        self.assertEqual((primary['object_offset'], secondary['object_offset']), (0, 0x20))
        cpu = audit.FinishCPU([(0x1a6aaf5, 0x1a6ab0a), (0x1a6b374, 0x1a6b37e)])
        cpu.put('rsi', audit.ACTOR)
        cpu.run(0x1a6aaf5, (0x1a6ab0a,))
        cpu.run(0x1a6b374, (0x1a6b37e,))
        self.assertEqual(cpu.read(audit.ACTOR, 8), audit.PRIMARY)
        self.assertEqual(cpu.read(audit.ACTOR + 0x20, 8), audit.SECONDARY)
        self.assertEqual(cpu.read(audit.ACTOR + 0x3b2c, 4), 0x7fffffff)

    def test_both_real_caller_edges_use_same_typed_implementation(self):
        for kind, callsite in (('ManPlayer', 0x1a7c623), ('ManPuppet', 0x1a298f3)):
            with self.subTest(kind=kind):
                cpu = audit.invoke_caller_edge(kind)
                self.assertIn(callsite, cpu.executed)
                self.assertIn(audit.IMPLEMENTATION, cpu.executed)
                self.assertIn(0x1ab6100, cpu.executed)
                self.assertEqual(cpu.read(audit.ACTOR + 0x3b2c, 4), 5)
                self.assertEqual(cpu.get('r14'), 0)  # callee preserves its caller value.

    def test_local_caster_skips_this_callback_but_remote_caster_calls(self):
        for kind in ('ManPlayer', 'ManPuppet'):
            for caster, expected in ((audit.LOCAL_ID, False), (0, True),
                                     (audit.LOCAL_ID + 1, True)):
                with self.subTest(kind=kind, caster=caster):
                    cpu = audit.invoke_caller_edge(kind, caster=caster)
                    self.assertEqual(audit.IMPLEMENTATION in cpu.executed, expected)
                    self.assertEqual(cpu.read(audit.ACTOR + 0x3b2c, 4), 5 if expected else 4)

    def test_exact_membership_selects_counter_update_without_new_skill(self):
        for members in ((), (1,), (1, 2, 3), (audit.LOCAL_ID,),
                (audit.LOCAL_ID, 2), (1, audit.LOCAL_ID, 3),
                (1, 2, audit.LOCAL_ID), (audit.LOCAL_ID, audit.LOCAL_ID)):
            with self.subTest(members=members):
                cpu = audit.invoke_target(members, count=19)
                self.assertEqual(cpu.read(audit.ACTOR + 0x3b2c, 4),
                                 19 if audit.LOCAL_ID in members else 20)
                self.assertEqual(cpu.read(audit.DESC + 0x88, 4), 19121401)
                self.assertEqual(cpu.read(audit.DESC + 0x90, 2), 0xabcd)
                self.assertFalse({0x1a76bc0, 0x1d4f150} & set(cpu.executed))

    def test_sentinel_disables_count_and_does_not_even_call_getter(self):
        cpu = audit.invoke_target((), 0x7fffffff)
        self.assertEqual(cpu.read(audit.ACTOR + 0x3b2c, 4), 0x7fffffff)
        self.assertNotIn(0x1ab6100, cpu.executed)
        cpu = audit.invoke_target((), 0x7ffffffe)
        self.assertEqual(cpu.read(audit.ACTOR + 0x3b2c, 4), 0x7fffffff)
        cpu.invoke(audit.IMPLEMENTATION, rcx=audit.ACTOR, rdx=audit.DESC)
        self.assertEqual(cpu.read(audit.ACTOR + 0x3b2c, 4), 0x7fffffff)

    def test_only_non_stack_write_is_original_counter_increment(self):
        for members in ((), (audit.LOCAL_ID,), (1, 2, 3)):
            with self.subTest(members=members):
                cpu = audit.fixture(audit.TARGET_RANGES, members)
                descriptor_before = cpu.bytes(audit.DESC, 0xa0)
                vector_before = cpu.bytes(audit.ITEMS, len(members) * 8)
                cpu.invoke(audit.IMPLEMENTATION, rcx=audit.ACTOR, rdx=audit.DESC)
                writes = [(a, n, v) for a, n, v in cpu.observed_writes
                          if audit.OUTPUT <= a < audit.OUTPUT + 0x200000]
                self.assertEqual(writes, [] if audit.LOCAL_ID in members else
                                 [(audit.ACTOR + 0x3b2c, 4, 5)])
                self.assertEqual(cpu.bytes(audit.DESC, 0xa0), descriptor_before)
                self.assertEqual(cpu.bytes(audit.ITEMS, len(members) * 8), vector_before)

    def test_complete_functions_and_evidence_bytes_reread(self):
        evidence = json.loads((audit.HERE / (audit.PREFIX + '_evidence.json')).read_text(encoding='utf-8'))
        target = next(row for row in evidence['code']
                      if row['label'] == 'primary_3d0_implementation_complete')
        self.assertEqual(target['end'], '0x1a7321c')
        self.assertEqual(target['instructions'][-1]['instruction'].strip(), 'ret')
        self.assertEqual(target['pdata_parts'],
            [['0x1a73180', '0x1a731a5'], ['0x1a731a5', '0x1a7320a'],
             ['0x1a7320a', '0x1a7321c']])
        self.assertEqual([edge.get('direct_target') for edge in target['control_edges']],
                         [None, '0x77ed80', '0x77e8d0', '0x77ed80'])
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
        for source in evidence['sources']:
            with Path(source['path']).open('rb') as stream:
                self.assertEqual(hashlib.file_digest(stream, 'sha256').hexdigest(), source['sha256'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
