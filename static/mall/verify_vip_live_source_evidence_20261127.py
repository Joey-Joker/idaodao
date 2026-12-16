"""只读核对 VIP 同步/校时证据；解释保存指令，不执行游戏代码。"""
from functools import lru_cache
import hashlib
import importlib
import json
from pathlib import Path
import struct
import sys
import types
import unittest

from capstone import Cs, CS_ARCH_X86, CS_MODE_64

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
REPORT = HERE / 'vip_live_source_evidence_20261127.json'
DATA = json.loads(REPORT.read_text(encoding='utf8'))
DUMP = ROOT / 'analysis/protect/out/client_text_nr2.bin'
REGIONS = json.loads(DUMP.with_suffix('.map.json').read_text())['regions']
MD = Cs(CS_ARCH_X86, CS_MODE_64)
MD.detail = True


def read_saved(va, size):
    region = next((r for r in REGIONS
                   if r['va'] <= va and va + size <= r['va'] + r['size']), None)
    if region is None:
        raise ValueError(f'saved_dump_missing:{va:#x}..{va + size:#x}')
    with DUMP.open('rb') as stream:
        stream.seek(region['off'] + va - region['va'])
        raw = stream.read(size)
    if len(raw) != size:
        raise ValueError(f'saved_dump_short_read:{va:#x}:{size}')
    return raw


# 防止复用解释器导入 current_listen_static 的 EXE fallback；仅提供保存 dump。
sys.modules['current_listen_static'] = types.SimpleNamespace(rd=read_saved, MD=MD)
sys.path.insert(0, str(HERE))
CODEC = importlib.import_module('emulate_empty_actor')
CPU, OUTPUT, STREAM = CODEC.CPU, CODEC.OUTPUT, CODEC.STREAM


@lru_cache(None)
def saved_instruction(va):
    return next(MD.disasm(read_saved(va, 15), va, count=1))


CODEC.instruction = saved_instruction


def decode(wire, opcode=None):
    cpu = CPU(wire)
    if opcode is None:
        entry = 0x3a59ff0
    else:
        cpu.put('rdx', opcode)
        cpu.put('r8', STREAM)
        cpu.put('r9d', 0x358)
        entry = 0x3ce90c0
    result, consumed = cpu.run(entry)
    return cpu, result, consumed


ACTOR = 0x00010000034fa031


def vip_wire(count, actor=ACTOR):
    return (struct.pack('>IQi', 123, actor, count)
            + b''.join(struct.pack('>hiII', -i, i % 2, 1700000000 + i, 1000 + i)
                       for i in range(max(0, count)))
            + bytes(range(64)))


def gate(start, charged, epoch, offset, lower=False):
    # 仅在解释器地址空间加测试返回标记；不改 dump 或目标进程。
    overlays = {0x20cb2bc: bytes.fromhex('31c0c3'),
                (0x20cb2df if lower else 0x20cb299): bytes.fromhex('b801000000c3')}

    def instruction(va):
        for address, raw in overlays.items():
            if address <= va < address + len(raw):
                return next(MD.disasm(raw[va-address:], va, count=1))
        return saved_instruction(va)

    cpu = CPU(b'')
    cpu.put('rbx', OUTPUT + 0x100)
    cpu.put('rdi', OUTPUT + 0x200)
    cpu.put('rax', epoch)
    cpu.write(OUTPUT + 0x100, start, 4)
    cpu.write(OUTPUT + 0x104, charged, 4)
    cpu.write(OUTPUT + 0x2f8, offset, 8)
    CODEC.instruction = instruction
    try:
        result, _ = cpu.run(0x20cb2ab if lower else 0x20cb288)
    finally:
        CODEC.instruction = saved_instruction
    return bool(result)


class VipLiveSourceEvidenceTests(unittest.TestCase):
    def test_source_hashes(self):
        for source in DATA['sources']:
            with self.subTest(source=source['path']):
                raw = (ROOT / source['path']).read_bytes()
                self.assertEqual(len(raw), source['size'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), source['sha256'])

    def test_exact_saved_windows(self):
        for window in DATA['windows']:
            with self.subTest(window=window['id']):
                raw = read_saved(int(window['va'], 16), window['size'])
                self.assertEqual(raw.hex(), window['raw_hex'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), window['sha256'])

    def test_registration_and_selectors(self):
        for address, opcode, target in ((0x1d53aa7, 0xda3, 0x1d15dd0),
                                        (0x1d57a2b, 0x1f5f, 0x1d214c0),
                                        (0x1d57a3f, 0x1f55, 0x1d21500)):
            ins = list(MD.disasm(read_saved(address, 20), address))
            self.assertEqual(ins[0].mnemonic, 'lea')
            self.assertEqual(ins[0].address + ins[0].size + ins[0].operands[1].mem.disp, target)
            self.assertEqual(ins[1].operands[1].imm, opcode)
            self.assertEqual(ins[-1].op_str, '0x1d507e0')
        self.assertEqual(0x400000 + struct.unpack('<I', read_saved(0x1d17b58+35*4, 4))[0], 0x1d178fd)
        self.assertEqual(0x400000 + struct.unpack('<I', read_saved(0x3add33c+35*4, 4))[0], 0x3add0b0)
        self.assertEqual(saved_instruction(0x3add0b6).op_str, '0x3a59ff0')

    def test_network_primary_owner_and_calibration(self):
        self.assertEqual(saved_instruction(0x1c9ae02).op_str, '0x1d4dc80')
        created = saved_instruction(0x1c9ae0c)
        self.assertEqual(created.address + created.size + created.operands[0].mem.disp,
                         0x67efa28)
        self.assertEqual(created.reg_name(created.operands[1].reg), 'rax')
        self.assertEqual(saved_instruction(0x1d4dcce).op_str, 'r13, [rcx + 0x50]')
        self.assertEqual(saved_instruction(0x1d4dcd5).op_str, '0x38e1340')
        self.assertEqual(saved_instruction(0x1d5fc73).op_str, 'rcx, [rdi + 0x50]')
        self.assertEqual(saved_instruction(0x1d5fc7a).op_str, '0x38e2270')
        self.assertEqual(saved_instruction(0x38e22bb).op_str, 'r15, rcx')
        self.assertEqual(saved_instruction(0x38e185f).op_str, 'qword ptr [rdi + 0xa8], r15')
        self.assertEqual(saved_instruction(0x38e32e4).op_str, 'qword ptr [r15 + 0xa8], rax')
        self.assertEqual(saved_instruction(0x38e3350).op_str, 'qword ptr [r15 + 0xa8], rax')
        for address in (0x38e32d3, 0x38e333f):
            ins = saved_instruction(address)
            self.assertEqual(ins.address + ins.size + ins.operands[0].mem.disp, 0x4eb2538)
        self.assertEqual(saved_instruction(0x38e2c3d).op_str, 'edx, 0x1f55')
        self.assertEqual(saved_instruction(0x38e2c43).op_str, '0x38e333b')
        self.assertEqual(saved_instruction(0x38e2c49).op_str, 'edx, 0xa')
        self.assertEqual(saved_instruction(0x38e2c4c).op_str, '0x38e3219')
        self.assertEqual(0x50 + 0xa8, 0xf8)

    def test_last_opcode_and_filter_are_not_sync_ready(self):
        self.assertEqual(saved_instruction(0x38e13c1).op_str,
                         'dword ptr [rdi + 0xe8], r15d')
        self.assertEqual(saved_instruction(0x38e3e43).op_str, 'rsi, edx')
        self.assertEqual(saved_instruction(0x38e3edd).op_str,
                         'dword ptr [rbp + 0xe8], esi')
        # 同一字段写入任意分发 opcode，且发生在 handler 回调前。
        self.assertEqual(saved_instruction(0x38e3ef1).op_str, 'rcx, [rbp + 0xf0]')
        self.assertEqual(saved_instruction(0x38e3ef8).op_str, '0x7ca450')
        self.assertEqual(saved_instruction(0x38e3f1a).op_str, '0x38e3f25')
        self.assertEqual(saved_instruction(0x38e3f22).op_str, 'qword ptr [rbx + 8]')
        lookup = list(MD.disasm(read_saved(0x7ca450, 0xf8), 0x7ca450))
        self.assertEqual(lookup[-1].mnemonic, 'ret')
        self.assertEqual([i.op_str for i in lookup if i.mnemonic == 'call'],
                         ['0x7a05a0', '0x7eab40', '0x7a05a0', '0x7eab40',
                          '0x780730', '0x780730'])
        # 此直接路径是集合查找/过滤，不是成功同步计数或 ready 状态。

    def test_disconnect_does_not_establish_new_generation_readiness(self):
        self.assertEqual(saved_instruction(0x1d4f0c6).op_str,
                         'rbx, qword ptr [rip + 0x4aa095b]')
        owner = saved_instruction(0x1d4f0c6)
        self.assertEqual(owner.address + owner.size + owner.operands[1].mem.disp,
                         0x67efa28)
        self.assertEqual(saved_instruction(0x1d4f0fa).op_str,
                         'dword ptr [rbx + 0x90], 2')
        self.assertEqual(saved_instruction(0x1d4f146).op_str, '0x1d50ee0')
        # 直接清理函数保留 owner；间接 socket 方法/下层清理未还原，不能据此
        # 宣称所有重连路径都不重置。已知字节只足以排除“指针稳定=新代次就绪”。
        direct = list(MD.disasm(read_saved(0x1d4f0c0, 0x8b), 0x1d4f0c0))
        self.assertFalse(any(i.mnemonic == 'mov' and i.op_str.startswith(
            ('qword ptr [rbx + 0xf8]', 'dword ptr [rbx + 0x138]')) for i in direct))
        self.assertEqual(saved_instruction(0x1c9b11d).op_str, 'ebp, ebp')
        cleared = saved_instruction(0x1c9b1c7)
        self.assertEqual(cleared.address + cleared.size + cleared.operands[0].mem.disp,
                         0x67efa28)
        self.assertEqual(cleared.reg_name(cleared.operands[1].reg), 'rbp')

    def test_original_vip_copy_has_no_extra_ready_write_before_event(self):
        cpu = CPU(b'')
        actor, source = OUTPUT + 0x10000, OUTPUT + 0x20000
        before = bytes([0xa5]) * 0x1400
        payload = bytes((i * 17 + 3) & 0xff for i in range(0x130))
        for i, value in enumerate(before):
            cpu.write(actor + i, value, 1)
        for i, value in enumerate(payload):
            cpu.write(source + i, value, 1)
        cpu.put('r15', actor)
        cpu.put('rdi', source)

        def instruction(va):
            if va == 0x1d17978:
                return next(MD.disasm(b'\xc3', va, count=1))
            return saved_instruction(va)

        CODEC.instruction = instruction
        try:
            cpu.run(0x1d178fd)
        finally:
            CODEC.instruction = saved_instruction
        self.assertEqual(cpu.bytes(actor, 0x1400),
                         before[:0x1278] + payload + before[0x13a8:])
        self.assertEqual(cpu.calls, [])

    def test_original_vip_decoder_counts_and_fields(self):
        for count in (0, 1, 16):
            with self.subTest(count=count):
                wire = vip_wire(count)
                cpu, result, consumed = decode(wire)
                self.assertEqual((result, consumed), (0, len(wire)))
                self.assertEqual(cpu.read(OUTPUT, 4), 123)
                self.assertEqual(cpu.read(OUTPUT+4, 8), ACTOR)
                self.assertEqual(cpu.read(OUTPUT+12, 4), count)
                self.assertEqual(cpu.bytes(OUTPUT+0xf0, 64), bytes(range(64)))
                for i in range(count):
                    p = OUTPUT + 16 + i*14
                    self.assertEqual(cpu.read(p, 2), (-i)&0xffff)
                    self.assertEqual(cpu.read(p+2, 4), i%2)
                    self.assertEqual(cpu.read(p+6, 4), 1700000000+i)
                    self.assertEqual(cpu.read(p+10, 4), 1000+i)

    def test_original_vip_decoder_rejects_count_and_truncation(self):
        for count in (-1, 17):
            self.assertNotEqual(decode(vip_wire(count))[1], 0)
        wire = vip_wire(1)
        for end in range(len(wire)):
            with self.subTest(end=end):
                self.assertNotEqual(decode(wire[:end])[1], 0)
        _, result, consumed = decode(wire+b'x')
        self.assertEqual(result, 0)
        self.assertNotEqual(consumed, len(wire)+1)  # 接收边界须另做完整消费检查。

    def test_original_da3_vip_route_and_full_rids(self):
        for inner in (ACTOR, ACTOR+(1<<32)):
            wire = struct.pack('>IQBBB', 0xda3, ACTOR, 1, 0, 36) + vip_wire(1, inner)
            cpu, result, consumed = decode(wire, 0xda3)
            self.assertEqual((result, consumed), (0, len(wire)))
            self.assertEqual(cpu.read(OUTPUT, 4), 0xda3)
            self.assertEqual(cpu.read(OUTPUT+4, 8), ACTOR)
            self.assertEqual(cpu.read(OUTPUT+12, 1), 1)
            self.assertEqual(cpu.read(OUTPUT+14, 1), 36)
            self.assertEqual(cpu.read(OUTPUT+19, 8), inner)
            self.assertIn('0x3adcbf0', [c[1] for c in cpu.calls])
            self.assertIn('0x3a59ff0', [c[1] for c in cpu.calls])
        # 原解码器保留不相等的内外RID；接收契约必须显式拒绝，不能靠它代验归属。

    def test_original_time_sync_routes(self):
        for opcode in (0x1f55, 0x1f5f):
            wire = struct.pack('>IIIiii', opcode, 10, 20, -30, 40, 1700000000)
            cpu, result, consumed = decode(wire, opcode)
            self.assertEqual((result, consumed), (0, 24))
            self.assertEqual([cpu.read(OUTPUT+i*4, 4) for i in range(6)],
                             [opcode, 10, 20, (-30)&0xffffffff, 40, 1700000000])
            self.assertIn('0x3c02070', [c[1] for c in cpu.calls])
            self.assertEqual(cpu.read(OUTPUT+0x14, 4), 1700000000)

    def test_historical_time64_identity_not_a_default(self):
        capture = json.loads((ROOT / DATA['clock_capture']).read_text(encoding='utf8'))
        self.assertEqual(capture['exe_sha256'], DATA['exe_sha256'])
        self.assertEqual(capture['native_calls'], 0)
        self.assertEqual(capture['process_writes'], 0)
        slot = capture['iat']['0x4eb2538']
        self.assertEqual(slot['exports'], [{'name': '_time64', 'ordinal': 1860}])
        self.assertTrue(slot['module']['path'].lower().endswith('ucrtbase.dll'))
        self.assertEqual(struct.unpack('<q', bytes.fromhex(capture['raw_hex'])[:8])[0],
                         capture['offset_f8_i64'])
        self.assertIn('clock_sync_not_observed', DATA['receiver_contract']['unknown_reasons'])

    def test_original_expiry_and_start_gates(self):
        cases = [(100,100,t,0) for t in (99,100,101,199,200,201)]
        cases += [(100,100,130,-30),(100,100,131,-30),(100,100,99,30),
                  (0xfffffff0,32,0xfffffff5,0),(0,10,0,0),(0,10,1,0),
                  (0,10,10,-1),(0,10,10,0),(100,100,100,-200)]
        for start, charged, epoch, offset in cases:
            with self.subTest(start=start, charged=charged, epoch=epoch, offset=offset):
                now = epoch+offset
                self.assertEqual(gate(start,charged,epoch,offset), ((start+charged)&0xffffffff)>now)
                self.assertEqual(gate(start,charged,epoch,offset,True), start<now)

    def test_original_calibration_signed_32bit_subtract(self):
        for source, epoch in ((1700000000,1700000030),(1700000030,1700000000),
                              (0x80000010,0x7fffffff),(0x7fffffff,0x80000010),(0,0)):
            class CalibrationCPU(CPU):
                def bytes(self, address, size):
                    if address == 0x7ece81c and size == 4:
                        return struct.pack('<I', source)
                    return super().bytes(address, size)

            def instruction(va):
                if va == 0x38e32eb:
                    return next(MD.disasm(b'\xc3', va, count=1))
                return saved_instruction(va)

            cpu = CalibrationCPU(b'')
            cpu.put('r15', OUTPUT)
            cpu.put('rax', epoch)
            CODEC.instruction = instruction
            try:
                cpu.run(0x38e32d9)
            finally:
                CODEC.instruction = saved_instruction
            expected = struct.unpack('<i', struct.pack('<I', (source-epoch)&0xffffffff))[0]
            self.assertEqual(struct.unpack('<q',cpu.bytes(OUTPUT+0xa8,8))[0], expected)

    def test_outside_dump_is_not_exe_fallback(self):
        for address in (0x4eb2538, 0x67efa28, 0x7ece81c):
            with self.assertRaisesRegex(ValueError, 'saved_dump_missing'):
                read_saved(address, 8)


if __name__ == '__main__':
    unittest.main(verbosity=2)
