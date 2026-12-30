"""定点核验历史 mixed 镜像 smelter codec/接收分支；只解释指令，不执行客户端。"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import struct
from types import SimpleNamespace

import capstone
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_OP_REG

ROOT = Path(__file__).resolve().parents[2]
IMAGE = ROOT / 'tmp/ylg_runtime_image.bin'
IMAGE_SHA = 'f895a66e9952932d5ca2470227db61479f5d01046b15ec99db73c323a4b07ffd'
REPORT = Path(__file__).with_name('smelter_codec_receiver_contract_20261128.txt')
# 仅下列局部坐标；不把 VA-file=0x400000 外推到整个 mixed 镜像。
RANGES = (
    ('registration', 0x1D5C503, 0x1D5C52B),
    ('43E5_receiver', 0x31C9740, 0x31C97EA),
    ('43E7_receiver', 0x31C97F0, 0x31C98C6),
    ('43E5_encoder', 0x3B8EEB0, 0x3B8EF22),
    ('43E5_decoder', 0x3B8EF30, 0x3B8F07F),
    ('43E7_shared_encoder', 0x3995E20, 0x3995E6D),
    ('43E7_shared_decoder', 0x3A0D140, 0x3A0D26B),
    ('i32_writer', 0x38E81A0, 0x38E81FF),
    ('u64_writer', 0x38E8200, 0x38E82AA),
    ('u64_reader', 0x38E8430, 0x38E84C4),
    ('encode_union', 0x3B921A0, 0x3B921D0),
    ('decode_union', 0x3B921D0, 0x3B9223D),
    ('encode_dispatch_head', 0x3B8FA80, 0x3B8FAB2),
    ('encode_common_check', 0x3B8FABD, 0x3B8FACB),
    ('encode_dispatch_tail', 0x3B8FF3A, 0x3B8FF42),
    ('43E5_encode_case', 0x3B8FEE1, 0x3B8FEF3),
    ('43E7_encode_case', 0x3B8FF05, 0x3B8FF17),
    ('decode_dispatch_head', 0x3B900A0, 0x3B900CF),
    ('decode_dispatch_tail', 0x3B90822, 0x3B9082A),
    ('43E5_decode_case', 0x3B907B5, 0x3B907CC),
    ('43E7_decode_case', 0x3B907E3, 0x3B907FA),
    ('common_error_complete', 0x2660440, 0x2660790),
)
CODECS = {
    0x43E5: (0x3B8EEB0, 0x3B8EF30, 'iBQii', (4, 1, 8, 4, 4)),
    0x43E7: (0x3995E20, 0x3A0D140, 'iQii', (4, 8, 4, 4)),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write-report', action='store_true', help='全部通过后以 x 模式新增报告')
    args = parser.parse_args()
    if args.write_report and REPORT.exists():
        raise FileExistsError(REPORT)
    assert IMAGE.stat().st_size == 143314944
    sources, chunks, decoded, ranges = [], {}, {}, []

    def source(path):
        raw = path.read_bytes()
        sources.append(dict(path=str(path), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest()))
        return raw

    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    with IMAGE.open('rb') as stream:
        assert hashlib.file_digest(stream, 'sha256').hexdigest() == IMAGE_SHA

        def read_local(va, size):
            stream.seek(va - 0x400000)
            raw = stream.read(size)
            assert len(raw) == size
            return raw

        for name, start, end in RANGES:
            raw = read_local(start, end - start)
            insns = list(md.disasm(raw, start))
            assert insns and sum(ins.size for ins in insns) == len(raw), name
            assert insns[-1].address + insns[-1].size == end, name
            padding = read_local(start - 1, 1).hex(), read_local(end, 1).hex()
            if name.endswith(('receiver', 'encoder', 'decoder', 'writer', 'reader')):
                assert padding == ('cc', 'cc'), (name, padding)
                assert insns[-1].mnemonic == 'ret'
            chunks[start] = raw
            decoded.update((ins.address, ins) for ins in insns)
            ranges.append(dict(name=name, va_start=hex(start), va_end_exclusive=hex(end),
                               file_start=hex(start - 0x400000), file_end_exclusive=hex(end - 0x400000),
                               bytes=len(raw), instructions=len(insns), sha256=hashlib.sha256(raw).hexdigest(),
                               preceding_byte=padding[0], following_byte=padding[1]))

        for ins in decoded.values():
            if ins.group(capstone.CS_GRP_JUMP) and ins.mnemonic != 'jmp':
                assert ins.operands[0].type == X86_OP_IMM and ins.operands[0].imm in decoded, hex(ins.address)

        asm_paths = (ROOT.parent / 'static/fn_1d51050.asm',
                     ROOT.parents[1] / '_pkg_stage/tianya_re_assets/disasm/analysis/static/fn_1d51050.asm')
        originals = [source(path) for path in asm_paths]
        assert originals[0] == originals[1]
        assert hashlib.sha256(originals[0]).hexdigest() == 'fbb617ddd21c635d127ecae9a7b8c4a63a576be17bb9b404a6d68a04f842b2d2'
        asm_lines = originals[0].decode('utf-8').splitlines()
        registrations = []
        for op, va, target in ((0x43E5, 0x1D5C503, 0x31C9740), (0x43E7, 0x1D5C517, 0x31C97F0)):
            index = next(i for i, line in enumerate(asm_lines) if line.startswith(f'{va:012x} '))
            for line in asm_lines[index:index + 4]:
                address, raw = line.split()[:2]
                assert bytes(decoded[int(address, 16)].bytes) == bytes.fromhex(raw)
            lea = decoded[va]
            assert lea.address + lea.size + lea.operands[1].mem.disp == target
            assert decoded[va + 7].op_str == f'edx, {op:#x}'
            assert decoded[va + 15].operands[0].imm == 0x1D507E0
            registrations.append(dict(opcode=hex(op), original_asm_line=index + 1, lea_va=hex(va),
                                      lea_file=hex(va - 0x400000), callback_va=hex(target),
                                      callback_file=hex(target - 0x400000)))

        # 既有原字节锚点分别约束业务代码区和共同错误入口的局部坐标。
        sender = source(ROOT / 'tmp/ylg-native-sender.txt').decode('utf-8')
        anchors = re.findall(r'^(031c88[0-9a-f]{2}|031c89[0-4][0-9a-f]) ([0-9a-f]+)\s', sender, re.M)
        assert len(anchors) == 52
        for address, raw in anchors:
            assert read_local(int(address, 16), len(raw) // 2) == bytes.fromhex(raw)
        error_report = source(ROOT / 'static/yulingong/imprint_error_handler_20261128.txt').decode('utf-8')
        error_anchors = re.findall(r'^VA (0x[0-9a-f]+) file (0x[0-9a-f]+) ([0-9a-f]+)\s', error_report, re.M)
        error_anchors = [(int(va, 16), int(pos, 16), raw) for va, pos, raw in error_anchors
                         if 0x2660440 <= int(va, 16) < 0x2660790]
        assert len(error_anchors) == 231
        for va, pos, raw in error_anchors:
            assert pos == va - 0x400000 and bytes(decoded[va].bytes) == bytes.fromhex(raw)
        assert hashlib.sha256(chunks[0x2660440]).hexdigest() == '845f58d205ebfa7616b7ee051ab9d134944b8c2b8c0e6750b359e2683d78b38b'

        exports = source(ROOT / 'tmp/ylg_scripts/ylg_network_codec.txt').decode('utf-8')
        for op, encoder in ((0x43E5, 0x3B8EEB0), (0x43E7, 0x3995E20)):
            assert re.search(rf'case {op:#x}:\s+uVar\d = func_0x0{encoder:x}\(', exports)
        tables = []
        for mode, table, op, case, call, target in (
            ('encode', 0x3B8FF44, 0x43E5, 0x3B8FEE1, 0x3B8FEE7, 0x3B8EEB0),
            ('encode', 0x3B8FF44, 0x43E7, 0x3B8FF05, 0x3B8FF0B, 0x3995E20),
            ('decode', 0x3B9082C, 0x43E5, 0x3B907B5, 0x3B907BB, 0x3B8EF30),
            ('decode', 0x3B9082C, 0x43E7, 0x3B907E3, 0x3B907E9, 0x3A0D140),
        ):
            address = table + (op - 0x4395) * 4
            raw = read_local(address, 4)
            assert 0x400000 + int.from_bytes(raw, 'little') == case
            ins = decoded[call]
            assert ins.mnemonic == 'call' and ins.operands[0].imm == target
            # 从物理调用点直接算 rel32；不依赖给整个镜像套统一映射。
            physical_target = call - 0x400000 + 5 + int.from_bytes(ins.bytes[1:], 'little', signed=True)
            assert physical_target == target - 0x400000
            chunks[address] = raw
            tables.append(dict(mode=mode, opcode=hex(op), table_va=hex(address), table_file=hex(address - 0x400000),
                               table_hex=raw.hex(), case_va=hex(case), call_va=hex(call), call_hex=ins.bytes.hex(),
                               target_va=hex(target), physical_target=hex(physical_target)))

    for va, expected in {
        0x31C9747: ('mov', 'ecx, dword ptr [rcx + 4]'),
        0x31C974A: ('test', 'ecx, ecx'), 0x31C974C: ('je', '0x31c9757'),
        0x31C9752: ('jmp', '0x2660440'),
        0x31C9774: ('movzx', 'edi, byte ptr [rax + 8]'),
        0x31C97F7: ('mov', 'ecx, dword ptr [rcx + 4]'),
        0x31C97FA: ('test', 'ecx, ecx'), 0x31C97FC: ('je', '0x31c9807'),
        0x31C9802: ('jmp', '0x2660440'),
        0x31C9815: ('cmp', 'qword ptr [rdx + 8], rax'),
        0x3B92226: ('lea', 'rcx, [r10 + 4]'),
        0x3B92232: ('jmp', '0x3b900a0'),
        0x3B921C6: ('jmp', '0x3b8fa80'),
    }.items():
        assert (decoded[va].mnemonic, decoded[va].op_str) == expected, hex(va)
    for start, end in ((0x3B8EEB0, 0x3B8EF22), (0x3B8EF30, 0x3B8F07F),
                       (0x3995E20, 0x3995E6D), (0x3A0D140, 0x3A0D26B)):
        for ins in decoded.values():
            if start <= ins.address < end and (ins.mnemonic == 'call' or ins.mnemonic == 'jmp'):
                assert ins.operands[0].type == X86_OP_IMM and ins.operands[0].imm in decoded

    cpu_path = ROOT / 'static/mall/emulate_empty_actor.py'
    cpu_source = source(cpu_path)
    tree = ast.parse(cpu_source, filename=str(cpu_path))
    nodes = [node for node in tree.body
             if (isinstance(node, ast.ClassDef) and node.name in ('CPU', 'NeedString'))
             or (isinstance(node, ast.Assign) and len(node.targets) == 1
                 and isinstance(node.targets[0], ast.Name)
                 and node.targets[0].id in ('INPUT', 'OUTPUT', 'STACK', 'STREAM'))]
    trace = []

    class ReceiverStop(Exception):
        pass

    def instruction(address):
        trace.append(address)
        if address in (0x2660440, 0x31C9757, 0x31C9807):
            raise ReceiverStop(address)
        return decoded[address]

    def rd(address, size):
        for start, raw in chunks.items():
            if start <= address and address + size <= start + len(raw):
                return raw[address - start:address - start + size]
        raise AssertionError(('outside selected image slices', hex(address), size))

    env = dict(X86_OP_REG=X86_OP_REG, X86_OP_IMM=X86_OP_IMM, X86_OP_MEM=X86_OP_MEM,
               m=SimpleNamespace(rd=rd), instruction=instruction)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(cpu_path), 'exec'), env)
    CPU, INPUT, OUTPUT, STREAM = (env[name] for name in ('CPU', 'INPUT', 'OUTPUT', 'STREAM'))
    buffer = OUTPUT + 0x100000

    class BoundedCPU(CPU):
        def __init__(self, wire, limit, capacity=0):
            self.limit, self.capacity = limit, capacity
            self.input_reads, self.object_reads, self.object_writes, self.buffer_writes = [], [], [], []
            super().__init__(wire)

        def bytes(self, address, size):
            if INPUT <= address < INPUT + 0x100000:
                assert address + size <= INPUT + len(self.wire)
                self.input_reads.extend(range(address - INPUT, address - INPUT + size))
            if OUTPUT <= address < buffer:
                assert address + size <= OUTPUT + self.limit
                self.object_reads.append((address - OUTPUT, size))
            return super().bytes(address, size)

        def write(self, address, value, size):
            if OUTPUT <= address < buffer:
                assert address + size <= OUTPUT + self.limit
                self.object_writes.extend(range(address - OUTPUT, address - OUTPUT + size))
            if buffer <= address < buffer + 0x100000:
                assert address + size <= buffer + self.capacity
                self.buffer_writes.extend(range(address - buffer, address - buffer + size))
            super().write(address, value, size)

    cases = []

    def encode(opcode, fields, union=False, capacity=None, label='encode'):
        entry, _, fmt, widths = CODECS[opcode]
        memory, wire = struct.pack('<' + fmt, *fields), struct.pack('>' + fmt, *fields)
        if union:
            memory, wire, widths = struct.pack('<I', opcode) + memory, struct.pack('>I', opcode) + wire, (4,) + widths
            entry = 0x3B921A0
        capacity = len(wire) if capacity is None else capacity
        cursor = sum(width for n, width in enumerate(widths) if sum(widths[:n + 1]) <= capacity)
        cpu = BoundedCPU(b'', len(memory), capacity)
        for offset, value in enumerate(memory):
            cpu.write(OUTPUT + offset, value, 1)
        cpu.write(STREAM, buffer, 8)
        cpu.write(STREAM + 16, capacity, 8)
        trace.clear()
        ret, consumed = cpu.run(entry)
        assert (ret, consumed) == (0 if capacity >= len(wire) else 0xFFFFFFFF, cursor), label
        assert cpu.bytes(buffer, consumed) == wire[:cursor]
        assert sorted(cpu.buffer_writes) == list(range(cursor))
        assert cpu.steps < 1000
        cases.append(dict(label=label, operation='encode', opcode=hex(opcode), union=union, capacity=capacity,
                          return_u32=hex(ret), written=consumed, wire_hex=wire[:cursor].hex(), steps=cpu.steps))
        return wire

    def decode(opcode, fields, wire, union=False, label='decode'):
        _, entry, fmt, widths = CODECS[opcode]
        memory = struct.pack('<' + fmt, *fields)
        if union:
            memory, widths, entry = struct.pack('<I', opcode) + memory, (4,) + widths, 0x3B921D0
        cursor = sum(width for n, width in enumerate(widths) if sum(widths[:n + 1]) <= len(wire))
        cpu = BoundedCPU(wire, len(memory))
        for offset in range(len(memory)):
            cpu.write(OUTPUT + offset, 0xA5, 1)
        cpu.object_writes.clear()
        trace.clear()
        ret, consumed = cpu.run(entry)
        assert (ret, consumed) == (0 if len(wire) >= len(memory) else 0xFFFFFFFE, cursor), label
        assert sorted(cpu.input_reads) == list(range(cursor))
        assert sorted(cpu.object_writes) == list(range(cursor))
        actual = cpu.bytes(OUTPUT, len(memory))
        assert actual == memory[:cursor] + b'\xA5' * (len(memory) - cursor), label
        assert cpu.steps < 1000
        cases.append(dict(label=label, operation='decode', opcode=hex(opcode), union=union, input_hex=wire.hex(),
                          return_u32=hex(ret), consumed=consumed, remaining=len(wire) - consumed,
                          memory_hex=actual.hex(), steps=cpu.steps))
        return actual

    def receive(opcode, memory, iret, label):
        cpu = BoundedCPU(b'', len(memory))
        for offset, value in enumerate(memory):
            cpu.write(OUTPUT + offset, value, 1)
        cpu.object_writes.clear()
        trace.clear()
        entry, success = ((0x31C9740, 0x31C9757) if opcode == 0x43E5 else (0x31C97F0, 0x31C9807))
        try:
            cpu.run(entry)
        except ReceiverStop as stop:
            destination = stop.args[0]
        else:
            raise AssertionError('receiver did not reach branch boundary')
        assert destination == (0x2660440 if iret else success)
        assert cpu.object_reads == [(4, 4)] and not cpu.object_writes
        assert cpu.get('ecx') == iret & 0xFFFFFFFF
        cases.append(dict(label=label, operation='receiver_prefix', opcode=hex(opcode), iRet=iret,
                          stopped_before_va=hex(destination), ecx_u32=hex(cpu.get('ecx')),
                          object_reads=cpu.object_reads, object_writes=cpu.object_writes,
                          trace=[hex(va) for va in trace], steps=cpu.steps))

    for op in CODECS:
        zero = (-1, 0, 0, 0, 0) if op == 0x43E5 else (-1, 0, 0, 0)
        tail = (1, 0x0123456789ABCDEF, -7, 0x7FFFFFFF) if op == 0x43E5 else (0x0123456789ABCDEF, -7, 0x7FFFFFFF)
        for name, fields in (('minus1_zero', zero), ('minus1_markers', (-1,) + tail),
                             ('zero_success_control', (0,) + tail), ('positive_error', (7,) + tail),
                             ('min_signed_error', (-2147483648,) + tail)):
            for union in (False, True):
                wire = encode(op, fields, union, label=name)
                memory = decode(op, fields, wire, union, label=name)
                if union:
                    receive(op, memory, fields[0], name)
        body = struct.pack('>' + CODECS[op][2], *zero)
        for length in range(len(body)):
            encode(op, zero, capacity=length, label=f'truncated_capacity_{length}')
            decode(op, zero, body[:length], label=f'truncated_input_{length}')
        for union in (False, True):
            wire = (struct.pack('>I', op) if union else b'') + body
            decode(op, zero, wire + b'\xde\xad\xbe\xef', union, label='trailing_sentinel')
        decode(op, zero, struct.pack('>Ii', op, -1), True, label='union_iRet_only_rejected')

    summary = dict(image=str(IMAGE), image_bytes=IMAGE.stat().st_size, image_sha256=IMAGE_SHA,
                   profile='mixed-diagnostic-image; historical static snapshot', capstone=capstone.__version__,
                   python_cpu_source=str(cpu_path), sources=sources, sender_anchor_count=len(anchors),
                   common_error_matched_instructions=len(error_anchors), registrations=registrations,
                   tables=tables, ranges=ranges, case_count=len(cases), cases=cases)
    if args.write_report:
        with REPORT.open('x', encoding='utf-8', newline='\n') as out:
            out.write(report_text(summary, decoded))
    print(json.dumps(dict(image_sha256=IMAGE_SHA, case_count=len(cases),
                          operation_counts={name: sum(case['operation'] == name for case in cases)
                                            for name in ('encode', 'decode', 'receiver_prefix')},
                          report_created=str(REPORT) if args.write_report else None,
                          all_checks_passed=True), ensure_ascii=False, indent=2))


def report_text(summary, decoded):
    lines = [
        '羽林宫 smelter codec / receiver 历史静态契约（2026-11-28）', '',
        '结论：本镜像的 43E5/43E7 均支持完整结构中 iRet=-1、其余字段补零的失败体。',
        '43E5 为 >iBQii 共21字节，43E7 为 >iQii 共20字节；encoder/decoder 均不因 iRet 非零而省略后续字段。',
        'decoder 自身返回0并消费完整body；这里应用层 iRet=-1 与 codec 返回-1/-2 不是同一概念。',
        'opcode union 再加4字节opcode；接收对象+0为opcode，+4为iRet。完整union分别25/24字节。',
        '非零iRet在成功字段读取前尾跳共同错误入口；补零不会把这两条接收路径带入成功分支。',
        '这证明历史镜像结构兼容与接收分支，不证明正式服必须采用-1/清零，也不是当前客户端验收。', '',
        '直接证据：',
        '两份 fn_1d51050.asm 完全相同，注册8条指令逐字节匹配mixed镜像；注册器均为1d507e0。',
        '43E5：1d5c503 LEA→31c9740；31c9747取[RCX+4]；31c974a TEST；31c974c JE 31c9757；',
        '       非零31c9752 JMP 2660440；成功字段bIs_success最早在31c9774取[原对象+8]。',
        '43E7：1d5c517 LEA→31c97f0；31c97f7取[RCX+4]；31c97fa TEST；31c97fc JE 31c9807；',
        '       非零31c9802 JMP 2660440；成功GUID比较在31c9815，成功路径还会清管理对象+1919。',
        '用户线索中的31c9752/31c9802是尾跳地址，非TEST地址；此处按原指令修正。',
        'decoder表3b9082c+(opcode-4395)*4：43E5表3b9096c→case3b907b5→call3b907bb→3b8ef30；',
        '43E7表3b90974→case3b907e3→call3b907e9→3a0d140。',
        'encoder表3b8ff44+(opcode-4395)*4：43E5表3b90084→case3b8fee1→call3b8fee7→3b8eeb0；',
        '43E7表3b9008c→case3b8ff05→call3b8ff0b→3995e20；不是schema formatter 3b8f240。',
        '43E7共享encoder完整[3995e20,3995e6d)，decoder完整[3a0d140,3a0d26b)。',
        '43E5 encoder完整[3b8eeb0,3b8ef22)，decoder完整[3b8ef30,3b8f07f)。',
        '四函数前后均为CC填充；所有连续字节均解码，直接条件跳转在所列指令边界，末条为RET。',
        'encoder尾跳i32_writer、decoder调用u64_reader均纳入完整解释，没有用Python替代标量codec。',
        '标量大端；body packed布局：43E5 iRet+0/bool+4/GUID+5/bag_type+13/bag_pos+17；',
        '43E7 iRet+0/GUID+4/bag_type+12/bag_pos+16；接收对象布局在上述偏移上再加4。', '',
        '共同错误入口：',
        '重新匹配既有imprint_error_handler_20261128.txt中[2660440,2660790)全部231条原指令字节与范围SHA。',
        '入口2660462保存ECX到EDI；-1经过32位加0x1a/比较后进入日志段。',
        '2660508把错误码作为R8D，266050b把RDX改为固定格式串；首次call前没有读取或保存传入RDX。',
        '既有报告进一步核验首callee 6d2470不消费传入body，随后RDX来自全局/常量/本地数据。',
        '本轮复核该报告和入口原字节；未重新展开其下层callee，不宣称完成错误UI全调用图。',
        '由相同入口及错误码数据流，可将既有“不读取调用方body”的结论用于这两个非零分支。', '',
        '方法与范围：',
        '遵循reverse-engineer-anything技能；直接读取用户指定既有离线原像/导出，Capstone定点反汇编。',
        '本轮重新流式核验完整镜像SHA；全镜像读取仅为身份哈希，其余仅局部范围。',
        '局部VA-file=400000由两份注册原字节、52条sender字节、错误入口231条缓存字节锚定；',
        'codec目的地由实际表项及CALL rel32物理目标、现有encoder导出交叉核对，不当作mixed全局映射。',
        '共享函数的其他opcode调用方不在审查范围；这里的共享仅指该路径复用现成完整函数。',
        'AST仅提取static/mall/emulate_empty_actor.py的CPU/NeedString/地址常量，不执行它的imports/main/产物逻辑。',
        '解释原始指令，未知取指/指令/越界输入读取/越界对象写入立即失败；只写Python内存。',
        'decoder对象预填A5，核对已消费字节恰读一次/写一次、未消费输出保持A5。',
        '案例覆盖两opcode：完整-1补零、-1且后续非零标记、iRet=0分支对照、正错误码、最小有符号错误码；',
        '分别走完整body及真实opcode-union encoder/decoder。所有较短body长度逐一测试encode容量与decode输入；',
        '另测body/union后缀哨兵和union仅iRet，避免把错误体可省略字段误当成结论。',
        'receiver解释在共同错误入口或成功入口前停止；iRet各案例均只读对象+4四字节，无对象写入。',
        '未执行成功路径下游或共同错误处理器，只以原始控制流与既有imprint证据说明后续。',
        '实际命令（cwd D:/天涯明月刀/analysis/codex_takeover）：',
        "& 'E:/Python315/python.exe' -X utf8 -B static/yulingong/probe_smelter_codec_receiver_20261128.py --write-report",
        '不带--write-report仅核验；写报告用独占x模式拒绝覆盖。无生产导入、客户端启动、真实存档或深引擎。', '',
        '精确缺口：',
        '- 该输入为历史mixed-diagnostic-image；没有当前磁盘PE/当前运行身份与接收验收。',
        '- 未取得正式服失败抓包或错误枚举证明-1为官方选值；只能判定本镜像对该值的结构/分支兼容。',
        '- -1对应的资源行、实际提示文字/是否显示、错误入口下游全部副作用未闭合，沿用imprint报告限制。',
        '- 未检验外层帧/传输/服务器路由；probe从原始opcode union起，body本身不含opcode。',
        '- 没有据此实现扣料、随机、持久化、交易或成功回执；唯一新增本probe及本报告。', '',
        '机器可核验摘要与逐例结果：', json.dumps(summary, ensure_ascii=False, indent=2), '',
        '完整所选局部指令（VA / file offset / 原字节；非分派函数全文的片段明确命名）：',
    ]
    for item in summary['ranges']:
        lines.extend(['', json.dumps(item, ensure_ascii=False)])
        start, end = int(item['va_start'], 16), int(item['va_end_exclusive'], 16)
        for va, ins in sorted(decoded.items()):
            if start <= va < end:
                lines.append(f'VA {va:#010x} file {va - 0x400000:#010x} {ins.bytes.hex():24} {ins.mnemonic} {ins.op_str}')
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    main()
