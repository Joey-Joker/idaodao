"""Verify the bounded helper-to-request evidence bundle."""
import base64
import hashlib
import json
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
EVIDENCE = json.loads((HERE / 'child_combined_skill_choice_20261126_evidence.json').read_text(encoding='utf-8'))


def instruction(label, va):
    code = next(row for row in EVIDENCE['code'] if row['label'] == label)
    return next(row for row in code['instructions'] if row['va'] == hex(va))


class SkillChoiceEvidenceTests(unittest.TestCase):
    def test_saved_function_bytes_hash_and_decode_are_complete(self):
        self.assertEqual(len(EVIDENCE['code']), 5)
        for row in EVIDENCE['code']:
            raw = base64.b64decode(row['bytes_base64'], validate=True)
            self.assertEqual(len(raw), row['length'], row['label'])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'], row['label'])
            decoded = b''.join(bytes.fromhex(item['bytes']) for item in row['instructions'])
            self.assertEqual(decoded, raw, row['label'])
            self.assertEqual(row['pdata_function'], [row['start'], row['end']])
            self.assertEqual(row['next_instruction']['instruction'].strip(), 'int3')

    def test_requested_writer_callsites_are_direct_and_exact(self):
        self.assertEqual(EVIDENCE['code'][0]['pdata_function'], ['0x1a77a00', '0x1a7a3ef'])
        self.assertEqual(EVIDENCE['direct_callers']['writer_to_skill_helper'], [{
            'va': '0x1a79a2e', 'bytes': 'e8fd430000',
            'instruction': 'call 0x1a7de30', 'target': '0x1a7de30',
        }])
        self.assertEqual(EVIDENCE['direct_callers']['writer_to_expression_override'], [{
            'va': '0x1a79a48', 'bytes': 'e80373dc00',
            'instruction': 'call 0x2840d50', 'target': '0x2840d50',
        }])

    def test_first_helper_receives_the_caller_supplied_skill_and_root(self):
        expected = {
            0x1A77A3B: ('8bf2', 'mov esi, edx'),
            0x1A77A3D: ('4c8bf1', 'mov r14, rcx'),
            0x1A79A29: ('8bd6', 'mov edx, esi'),
            0x1A79A2B: ('498bce', 'mov rcx, r14'),
            0x1A79A2E: ('e8fd430000', 'call 0x1a7de30'),
            0x1A7DE5C: ('8bda', 'mov ebx, edx'),
            0x1A7DE67: ('8bd3', 'mov edx, ebx'),
            0x1A7DE69: ('e882e4c801', 'call 0x370c2f0'),
            0x1A7DF0B: ('e8b0fe0900', 'call 0x1b1ddc0'),
            0x1A7DF1A: ('e801280000', 'call 0x1a80720'),
        }
        labels = {
            0x1A77A3B: 'writer_complete', 0x1A77A3D: 'writer_complete',
            0x1A79A29: 'writer_complete', 0x1A79A2B: 'writer_complete',
            0x1A79A2E: 'writer_complete',
            0x1A7DE5C: 'skill_helper_complete', 0x1A7DE67: 'skill_helper_complete',
            0x1A7DE69: 'skill_helper_complete', 0x1A7DF0B: 'skill_helper_complete',
            0x1A7DF1A: 'skill_helper_complete',
        }
        for va, (raw, text) in expected.items():
            row = instruction(labels[va], va)
            self.assertEqual((row['bytes'], row['instruction']), (raw, text), hex(va))
        return_sites = {
            0x1A7DF18: ('8bf8', 'mov edi, eax'),
            0x1A7DF1A: ('e801280000', 'call 0x1a80720'),
            0x1A7DF21: ('7428', 'je 0x1a7df4b'),
            0x1A7DF23: ('4084ed', 'test bpl, bpl'),
            0x1A7DF26: ('751f', 'jne 0x1a7df47'),
            0x1A7DF42: ('e8c9a9c8fe', 'call 0x708910'),
            0x1A7DF47: ('33c0', 'xor eax, eax'),
            0x1A7DF4B: ('8bc7', 'mov eax, edi'),
        }
        for va, value in return_sites.items():
            row = instruction('skill_helper_complete', va)
            self.assertEqual((row['bytes'], row['instruction']), value, hex(va))
        helper_shape = EVIDENCE['helper_flow']['return_shape']
        self.assertIn('writer supplies r9b=0', helper_shape)
        self.assertIn('0x708910 result', helper_shape)

    def test_conditional_override_maps_the_first_result_without_root_argument(self):
        expected = {
            0x1A79A36: ('80bf1402000000', 'cmp byte ptr [rdi + 0x214], 0'),
            0x1A79A3D: ('7411', 'je 0x1a79a50'),
            0x1A79A3F: ('8bd0', 'mov edx, eax'),
            0x1A79A41: ('488b0d786ed704', 'mov rcx, qword ptr [rip + 0x4d76e78]'),
            0x1A79A48: ('e80373dc00', 'call 0x2840d50'),
            0x1A79A4D: ('448be0', 'mov r12d, eax'),
        }
        for va, value in expected.items():
            row = instruction('writer_complete', va)
            self.assertEqual((row['bytes'], row['instruction']), value, hex(va))
        self.assertEqual(EVIDENCE['override_flow']['input_registers']['rcx'], 'global table pointer')
        self.assertEqual(EVIDENCE['override_flow']['input_registers']['edx'], '0x1A7DE30 result')
        self.assertFalse(EVIDENCE['override_flow']['root_binding'])
        self.assertFalse(EVIDENCE['override_flow']['request_or_castgroup_reads'])

    def test_helper_return_is_copied_to_the_root_request_first_field(self):
        expected = {
            0x1A79A33: ('448be0', 'mov r12d, eax'),
            0x1A79A4D: ('448be0', 'mov r12d, eax'),
            0x1A79C8F: ('4d8dbe783b0000', 'lea r15, [r14 + 0x3b78]'),
            0x1A79E7A: ('458927', 'mov dword ptr [r15], r12d'),
        }
        for va, value in expected.items():
            row = instruction('writer_complete', va)
            self.assertEqual((row['bytes'], row['instruction']), value, hex(va))
        decision = EVIDENCE['decision']
        self.assertTrue(decision['helper_result_bound_to_root_request'])
        self.assertFalse(decision['next_castgroupsn_subskill_selection_proven'])

    def test_cpu_witnesses_only_cover_downstream_storage_branch(self):
        witnesses = EVIDENCE['witnesses']
        self.assertEqual([row['fullskill_b8'] for row in witnesses], [6, 7])
        for row in witnesses:
            self.assertEqual(row['request_after'], row['skill_value'])
        self.assertEqual(witnesses[0]['type_after'], 6)
        self.assertEqual(witnesses[1]['type_after'], 0xAA)
        self.assertIn('不解释helper', EVIDENCE['scope'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
