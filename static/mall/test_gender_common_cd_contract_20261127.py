"""核验照性公共CD证据与线包；不模拟生产注册或宣称照性已成功。"""
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from cooldown_protocol import CooldownRow, build_cooldown_all, build_cooldown_instance, decode_cooldown
from native_item_cooldowns import ITEM_CD


class GenderCommonCooldownEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = json.loads(Path(__file__).with_name('gender_common_cd_contract_20261127.json').read_bytes())

    def test_runtime_override_capture_is_complete_and_excludes_both_costs(self):
        runtime = self.evidence['runtime']
        source = Path(runtime['path']).read_bytes()
        self.assertEqual(hashlib.sha256(source).hexdigest(), runtime['sha256'])
        captured = source.splitlines()
        override = runtime['override_table']
        raw = captured[override['line']-1]
        self.assertEqual(hashlib.sha256(raw).hexdigest(), override['line_sha256'])
        table = json.loads(raw)['payload']
        self.assertEqual(table, override['payload'])
        self.assertEqual(table['count'], len(table['rows']))
        self.assertEqual(table['count'], 2)
        self.assertEqual({r['itemId'] for r in table['rows']}, {33350001, 33350002})
        for tid, selected in runtime['items'].items():
            raw = captured[selected['line']-1]
            self.assertEqual(hashlib.sha256(raw).hexdigest(), selected['line_sha256'])
            payload = json.loads(raw)['payload']
            self.assertEqual(payload['id'], int(tid))
            for key,value in selected['payload'].items():
                self.assertEqual(payload[key], value)

    def test_cost_to_getter_and_consumer_use_the_same_unmodified_item_key(self):
        windows = self.evidence['client']['windows']
        instructions = {}
        for window in windows.values():
            self.assertEqual(hashlib.sha256(bytes.fromhex(window['raw_hex'])).hexdigest(), window['sha256'])
            instructions.update({int(i['va'],16): i for i in window['instructions']})
        expected = {
            0x1b94d06: ('mov', 'edx, r11d'),
            0x1b94d0c: ('call', '0x1b27460'),
            0x1b27488: ('mov', 'r10d, edx'),
            0x1b274c2: ('cmp', 'dword ptr [r11 + rcx*8], r10d'),
            0x1b274f2: ('cmp', 'r10d, dword ptr [rcx]'),
            0x1b274e3: ('mov', 'r9, qword ptr [r15 + 0x40]'),
            0x1d1bb13: ('cmp', 'eax, 2'),
            0x1d1bb18: ('mov', 'eax, dword ptr [rdi - 4]'),
            0x1d1bb22: ('lea', 'rcx, [rsi + 0x38]'),
            0x1d1bb68: ('movss', 'dword ptr [rcx + 4], xmm3'),
            0x1d1bb77: ('movss', 'dword ptr [rcx + 8], xmm3'),
        }
        for va, pair in expected.items():
            with self.subTest(va=hex(va)):
                self.assertEqual((instructions[va]['mnemonic'], instructions[va]['operands']), pair)
        self.assertAlmostEqual(self.evidence['client']['scale'], .001, places=9)
        self.assertEqual(instructions[0x1b27756]['operands'], 'r15, [r10 + 0x158]')
        self.assertEqual(instructions[0x1b27770]['operands'], 'r12, [r10 + 0x188]')

    def test_runtime_cost_durations_and_empty_groups_match_original_item_rows(self):
        original_source = self.evidence['original_item_evidence']
        raw = Path(original_source['path']).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), original_source['sha256'])
        original = json.loads(raw)['tables']['item_rows']
        runtime = self.evidence['runtime']['items']
        for tid, duration in ((2490231,1800000), (2490232,200)):
            with self.subTest(template=tid):
                row = runtime[str(tid)]['payload']
                self.assertEqual(row['cooldown'], duration)
                self.assertEqual(row['skillEffect'], 0)
                self.assertEqual(row['useNum'], 1)
                self.assertEqual([(v['offset'],v['count'],v['values']) for v in row['cooldownVectors']],
                                 [(0x158,0,[]),(0x170,0,[]),(0x188,0,[])])
                self.assertEqual(original[str(tid)]['fields']['fCDLength'], duration)
                for field in ('nGCDGroupIDArray','fGCDLengthArray','fGCDFactorArray'):
                    self.assertEqual(original[str(tid)]['fields'][field], [])
        for tid in (2002018,2220250):
            row = runtime[str(tid)]['payload']
            self.assertEqual(row['cooldown'], ITEM_CD[tid]['individual_ms'])
            self.assertEqual(row['skillEffect'], ITEM_CD[tid]['skill_id'])
            self.assertEqual(tuple(zip(*(v['values'] for v in row['cooldownVectors']))), ITEM_CD[tid]['groups'])

    def test_existing_cd_codecs_encode_exact_cost_and_no_group_without_new_fields(self):
        for tid, duration in ((2490231,1800000), (2490232,200)):
            for remaining in (duration, duration//2, 0):
                with self.subTest(template=tid,remaining=remaining):
                    rows = [CooldownRow(2,tid,remaining,duration)]
                    self.assertEqual(decode_cooldown(build_cooldown_instance(rows)), (None,rows))
                    self.assertEqual(decode_cooldown(build_cooldown_all(0x1000000001,rows)), (0x1000000001,rows))


if __name__ == '__main__':
    unittest.main(verbosity=2)
