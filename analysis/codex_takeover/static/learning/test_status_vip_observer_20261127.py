"""验证观察器行为，并单独用保存的原字节核对内部 hook 作用域。"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from capstone import Cs, CS_ARCH_X86, CS_MODE_64


LEARNING = Path(__file__).resolve().parent
ROOT = LEARNING.parents[3]
READER = LEARNING / 'status_vip_observer_20261127.js'
DUMP = ROOT / 'analysis/protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
DUMP_SHA = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
MAP_SHA = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'
RANGES = {
    'tick_to_clock_success': (0x38e2270, 0x38e335d),
    'dispatcher_to_direct_callback': (0x38e3e20, 0x38e3f25),
    'DA3_to_VIP36_copy_success': (0x1d15dd0, 0x1d1797f),
    'dispatcher_direct_caller': (0x38e3df0, 0x38e3e00),
}
HOOKS = [0x38e2270, 0x38e3e20, 0x38e3f10, 0x1d15dd0, 0x1d17978,
         0x38e2c37, 0x38e32d9, 0x38e3345, 0x38e32eb, 0x38e3357]


def sha(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


class VipObserverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        node = shutil.which('node')
        if node is None:
            raise RuntimeError('node is required')
        result = subprocess.run([node, str(LEARNING / 'test_status_vip_observer_20261127.js')],
                                cwd=ROOT, text=True, capture_output=True, timeout=20, check=True)
        cls.node = json.loads(result.stdout)
        cls.mapping = json.loads(MAP.read_text('utf-8'))
        cls.cs = Cs(CS_ARCH_X86, CS_MODE_64)
        cls.cs.detail = True
        cls.windows = []
        cls.instructions = {}
        cls.original_sha = sha(READER)
        for name, (start, end) in RANGES.items():
            raw, offset = cls.mapped(start, end - start)
            instructions = list(cls.cs.disasm(raw, start))
            if sum(i.size for i in instructions) != len(raw):
                raise AssertionError('incomplete disassembly: ' + name)
            cls.instructions[name] = instructions
            cls.windows.append({
                'id': name, 'start_va': hex(start), 'end_va_exclusive': hex(end),
                'size': len(raw), 'dump_offset': offset,
                'sha256': hashlib.sha256(raw).hexdigest(), 'raw_hex': raw.hex(),
                'instruction_count': len(instructions),
            })

    @classmethod
    def mapped(cls, va, size):
        regions = [r for r in cls.mapping['regions']
                   if r['va'] <= va and va + size <= r['va'] + r['size']]
        if len(regions) != 1:
            raise AssertionError(f'missing saved bytes: {va:#x}..{va + size:#x}')
        region = regions[0]
        offset = region['off'] + va - region['va']
        with DUMP.open('rb') as handle:
            handle.seek(offset)
            raw = handle.read(size)
        if len(raw) != size:
            raise AssertionError(f'short saved window: {va:#x}')
        return raw, offset

    def instruction(self, group, va, mnemonic, operands):
        matches = [i for i in self.instructions[group] if i.address == va]
        self.assertEqual(len(matches), 1, hex(va))
        self.assertEqual((matches[0].mnemonic, matches[0].op_str), (mnemonic, operands))
        return matches[0]

    def test_node_behavior(self):
        self.assertEqual(self.node['suite'], 'status_vip_observer')
        self.assertEqual(self.node['cases'], 130)
        self.assertEqual(self.node['limits'], {
            'max_bytes': 16384, 'max_reads': 512, 'max_nodes': 64,
            'max_scope_depth': 16, 'max_threads': 32, 'max_ms': 25,
        })
        self.assertIn('synthetic', self.node['proof_scope'])

    def test_dump_and_guard_identity(self):
        self.assertEqual(sha(DUMP), DUMP_SHA)
        self.assertEqual(sha(MAP), MAP_SHA)
        self.assertEqual(self.mapping['base'], 0x400000)
        self.assertEqual(len(self.node['guards']), 12)
        for va, encoded in self.node['guards']:
            with self.subTest(guard=hex(va)):
                self.assertEqual(self.mapped(va, len(encoded) // 2)[0].hex(), encoded)

    def test_stack_deltas_from_continuous_original_ranges(self):
        for group, adjust_va, allocation, expected_delta in [
            ('tick_to_clock_success', 0x38e2284, 0x178, 0x1b8),
            ('dispatcher_to_direct_callback', 0x38e3e28, 0x40, 0x68),
            ('DA3_to_VIP36_copy_success', 0x1d15de4, 0x2a0, 0x2d8),
        ]:
            with self.subTest(scope=group):
                instructions = self.instructions[group]
                pushes = [i for i in instructions if i.address < adjust_va and i.mnemonic == 'push']
                self.assertEqual(len(pushes) * 8 + allocation, expected_delta)
                self.instruction(group, adjust_va, 'sub', f'rsp, {allocation:#x}')
                # Calls restore RSP on return; every other explicit RSP write must be the prologue.
                writes = [i.address for i in instructions
                          if i.mnemonic not in ('push', 'call') and
                          'rsp' in [self.cs.reg_name(r) for r in i.regs_access()[1]]]
                self.assertEqual(writes, [adjust_va])

    def test_dispatch_this_arguments_and_direct_call(self):
        g = 'dispatcher_to_direct_callback'
        for va, mnemonic, operands in [
            (0x38e3e40, 'mov', 'r15, r8'), (0x38e3e43, 'movsxd', 'rsi, edx'),
            (0x38e3e46, 'mov', 'rbp, rcx'),
            (0x38e3f1a, 'jne', '0x38e3f25'), (0x38e3f1c, 'mov', 'edx, r14d'),
            (0x38e3f1f, 'mov', 'rcx, r15'),
        ]:
            self.instruction(g, va, mnemonic, operands)
        call = self.instruction(g, 0x38e3f22, 'call', 'qword ptr [rbx + 8]')
        self.assertEqual(call.address + call.size, 0x38e3f25)
        self.assertEqual(0x68 + 8, 0x70)
        self.instruction('dispatcher_direct_caller', 0x38e3df8, 'mov', 'rcx, rbx')
        self.instruction('dispatcher_direct_caller', 0x38e3dfb, 'call', '0x38e3e20')

    def test_DA3_entry_switch_and_completed_stores(self):
        g = 'DA3_to_VIP36_copy_success'
        for va, mnemonic, operands in [
            (0x1d15dfe, 'lea', 'r14, [rcx + 4]'),
            (0x1d15e07, 'mov', 'rdx, qword ptr [r14]'), (0x1d15e0a, 'mov', 'ecx, 1'),
            (0x1d15e0f, 'call', '0x19d58f0'), (0x1d15e14, 'mov', 'r15, rax'),
            (0x1d15eb0, 'imul', 'rax, r8, 0x4d85'),
            (0x1d15eb7, 'lea', 'rdi, [r14 + 0xb]'), (0x1d15ebb, 'add', 'rdi, rax'),
            (0x1d15ebe, 'movsx', 'eax, byte ptr [rax + r14 + 0xa]'),
            (0x1d15ec4, 'dec', 'eax'),
            (0x1d178fd, 'lea', 'rax, [r15 + 0x1278]'),
            (0x1d17904, 'mov', 'ecx, 2'),
            (0x1d17955, 'lea', 'rdi, [rdi + 0x80]'),
            (0x1d17960, 'jne', '0x1d17910'),
            (0x1d17974, 'movups', 'xmmword ptr [rax + 0x20], xmm0'),
        ]:
            self.instruction(g, va, mnemonic, operands)
        final_store = next(i for i in self.instructions[g] if i.address == 0x1d17974)
        self.assertEqual(final_store.address + final_store.size, 0x1d17978)
        self.assertEqual(2 * 0x80 + 3 * 16, 0x130)
        switch_rva = int.from_bytes(self.mapped(0x1d17b58 + (36 - 1) * 4, 4)[0], 'little')
        self.assertEqual(switch_rva + 0x400000, 0x1d178fd)

    def test_clock_this_packet_stability_and_post_store_boundaries(self):
        g = 'tick_to_clock_success'
        self.instruction(g, 0x38e22bb, 'mov', 'r15, rcx')
        writes = [(i.address, i.op_str) for i in self.instructions[g]
                  if 'r15' in [self.cs.reg_name(r) for r in i.regs_access()[1]]]
        self.assertEqual(writes, [(0x38e22bb, 'r15, rcx')])
        self.instruction(g, 0x38e2a3a, 'shl', 'r13, 5')
        self.instruction(g, 0x38e2a42, 'add', 'r13, qword ptr [rax]')
        self.assertFalse([i for i in self.instructions[g] if i.address >= 0x38e2c37 and
                          'r13' in [self.cs.reg_name(r) for r in i.regs_access()[1]]])
        self.instruction(g, 0x38e2c37, 'mov', 'ecx, dword ptr [r13]')
        self.instruction(g, 0x38e2c43, 'je', '0x38e333b')
        for call_va, returned, stored, done in [
            (0x38e32d3, 0x38e32d9, 0x38e32e4, 0x38e32eb),
            (0x38e333f, 0x38e3345, 0x38e3350, 0x38e3357),
        ]:
            call = next(i for i in self.instructions[g] if i.address == call_va)
            self.assertEqual(call.address + call.size, returned)
            self.assertEqual(call.address + call.size + call.operands[0].mem.disp, 0x4eb2538)
            store = self.instruction(g, stored, 'mov', 'qword ptr [r15 + 0xa8], rax')
            self.assertEqual(store.address + store.size, done)
            self.assertIn(done, [i.address for i in self.instructions[g]])
        self.assertEqual(0x50 + 0xa8, 0xf8)

    def test_original_VIP0_two_time_calls_in_order(self):
        guard = dict(self.node['guards'])[0x20cb230]
        instructions = {i.address: i for i in self.cs.disasm(bytes.fromhex(guard), 0x20cb230)}
        for va in (0x20cb282, 0x20cb2a5):
            i = instructions[va]
            self.assertEqual(i.mnemonic, 'call')
            self.assertEqual(i.address + i.size + i.operands[0].mem.disp, 0x4eb2538)
        self.assertEqual((instructions[0x20cb297].mnemonic, instructions[0x20cb297].op_str),
                         ('jle', '0x20cb2bc'))
        self.assertEqual((instructions[0x20cb2ba].mnemonic, instructions[0x20cb2ba].op_str),
                         ('jl', '0x20cb2df'))
        # The two global loads and +f8 address exactly the primary +a8 store.
        for va in (0x20cb276, 0x20cb299):
            i = instructions[va]
            self.assertEqual(i.address + i.size + i.operands[1].mem.disp, 0x67efa28)

    def test_hook_sites_are_instruction_boundaries_and_source_unchanged(self):
        boundaries = {i.address for items in self.instructions.values() for i in items}
        self.assertTrue(set(HOOKS) <= boundaries)
        self.assertEqual(sha(READER), self.original_sha)


def evidence():
    cls = VipObserverTests
    return {
        'phase': 9, 'date': '2026-11-27',
        'source': {'path': str(DUMP), 'sha256': DUMP_SHA, 'map_sha256': MAP_SHA,
                   'reads': 'saved mapped dump only; no live process, native calls, or REA session'},
        'observer': {'path': str(READER), 'sha256': sha(READER), 'size': READER.stat().st_size},
        'tests': {p.name: {'sha256': sha(p), 'size': p.stat().st_size} for p in [
            Path(__file__).resolve(), LEARNING / 'test_status_vip_observer_20261127.js']},
        'node': cls.node,
        'scope_windows': cls.windows,
        'guards': [{'va': hex(va), 'size': len(raw) // 2,
                    'sha256': hashlib.sha256(bytes.fromhex(raw)).hexdigest(), 'raw_hex': raw}
                   for va, raw in cls.node['guards']],
        'hooks': [hex(va) for va in HOOKS],
        'scope_contract': {
            'dispatcher': 'entry RCX=this, R8=payload, EDX=opcode; RSP delta -0x68; RBP=this/R15=payload/RSI=opcode',
            'handler': 'same-thread direct call RA=0x38e3f25 and entry RSP=dispatcher entry-0x70; copy RSP=handler entry-0x2d8',
            'copy': 'R15 is category1 full-RID value; RDI=source+0x100 after 0x130-byte stores; final store ends 0x1d17978',
            'clock': 'tick RCX=this -> R15; R13 decoded queue element stable across selector/call/store; RSP delta -0x1b8',
            'time': '0x4eb2538 observed return at 32d9/3345, +a8 store complete at 32eb/3357; no native invocation',
            'callback_ABI': 'direct Interceptor.attach; invocation context unchanged; lastError saved/restored in finally',
        },
        'proof_boundaries': {
            'static': 'continuous original-byte disassembly proves native register/stack layout and instruction boundaries',
            'synthetic': 'Node supplies contexts to exported callbacks; it tests implementation, not Frida context correctness',
            'live': 'not performed; no game process started or attached',
            'independent_Hilbert_review': 'not claimed; no multi_agent tool is available in this agent tool inventory',
        },
    }


if __name__ == '__main__':
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(VipObserverTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.wasSuccessful():
        document = evidence()
        document['python_tests'] = {'run': result.testsRun, 'failures': 0, 'errors': 0}
        output = LEARNING / 'status_vip_observer_20261127.evidence.json'
        output.write_text(json.dumps(document, ensure_ascii=False, indent=2) + '\n', 'utf-8')
        print(json.dumps({'node_cases': document['node']['cases'], 'python_tests': result.testsRun,
                          'observer_sha256': document['observer']['sha256'], 'evidence': str(output)}))
    raise SystemExit(0 if result.wasSuccessful() else 1)
