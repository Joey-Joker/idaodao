"""定点复核 mixed 镜像印记 codec；可新建 encoder 报告或追加 decoder 证据。"""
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
DIGEST = 'f895a66e9952932d5ca2470227db61479f5d01046b15ec99db73c323a4b07ffd'
REPORT = ROOT / 'static/yulingong/imprint_encoder_contract_20261128.txt'
RANGES = (('43B2_encoder', 0x3B8BF80, 0x3B8C049),
          ('43B4_encoder', 0x3B8C430, 0x3B8C49D),
          ('i32_network_writer', 0x38E81A0, 0x38E81FF))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write-report', action='store_true')
    parser.add_argument('--decoder', action='store_true')
    parser.add_argument('--append-decoder-report', action='store_true')
    args = parser.parse_args()
    if args.decoder or args.append_decoder_report:
        assert not args.write_report
        decoder_main(args.append_decoder_report)
        return
    assert IMAGE.stat().st_size == 143314944
    with IMAGE.open('rb') as stream:
        assert hashlib.file_digest(stream, 'sha256').hexdigest() == DIGEST
        chunks = {}
        for name, start, end in RANGES:
            stream.seek(start - 0x400000 - 1)
            block = stream.read(end - start + 2)
            assert block[:1] == block[-1:] == b'\xcc', name
            chunks[name] = block[1:-1]

    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    decoded = {}
    functions = []
    for name, start, end in RANGES:
        raw = chunks[name]
        instructions = list(md.disasm(raw, start))
        assert sum(ins.size for ins in instructions) == end - start
        assert instructions[-1].address + instructions[-1].size == end
        assert instructions[-1].mnemonic == 'ret'
        boundaries = {ins.address for ins in instructions}
        for ins in instructions:
            if ins.group(capstone.CS_GRP_JUMP):
                assert ins.operands[0].type == X86_OP_IMM
                assert ins.operands[0].imm in boundaries
            if ins.mnemonic == 'call':
                assert ins.operands[0].type == X86_OP_IMM
                assert ins.operands[0].imm == 0x38E81A0
            decoded[ins.address] = ins
        functions.append(dict(name=name, va_start=hex(start), va_end_exclusive=hex(end),
                              file_start=hex(start - 0x400000), bytes=len(raw),
                              instructions=len(instructions),
                              sha256=hashlib.sha256(raw).hexdigest()))

    # 与既有完整 writer 导出逐条核对，独立确认这个局部地址映射。
    anchor_path = ROOT / 'tmp/ylg_scripts/ylg_wire_nested.txt'
    anchor = anchor_path.read_text(encoding='utf-8').split(
        'TARGET 038e81a0..038e8270 FUNCTION null\n', 1)[1].split('TARGET ', 1)[0]
    def normalized(line):
        import re
        line = re.sub(r'0x[0-9a-f]+', lambda match: str(int(match[0], 16)), line.lower())
        return ''.join(line.split()).replace('*1', '').replace('jnc', 'jae')
    actual = [normalized(ins.mnemonic + ' ' + ins.op_str)
              for ins in md.disasm(chunks['i32_network_writer'], 0x38E81A0)]
    expected = [normalized(line) for line in anchor.splitlines() if line.strip()]
    assert actual == expected

    anchors = {
        0x3B8BFD3: ('mov', 'eax, dword ptr [rbx + 0xc]'),
        0x3B8BFD8: ('jns', '0x3b8bfea'),
        0x3B8BFEA: ('cmp', 'eax, 3'),
        0x3B8BFED: ('jle', '0x3b8bfff'),
        0x3B8C004: ('jle', '0x3b8c03c'),
        0x3B8C006: ('lea', 'r10, [rbx + 0x10]'),
        0x3B8C032: ('add', 'r10, 8'),
        0x3B8C03C: ('xor', 'eax, eax'),
        0x3B8C478: ('mov', 'edx, dword ptr [r11 + 0x10]'),
        0x3B8C488: ('mov', 'edx, dword ptr [r11 + 0x14]'),
        0x38E81B1: ('cmp', 'rax, 4'),
        0x38E81C3: ('shr', 'ecx, 0x18'),
        0x38E81D3: ('shr', 'edx, 0x10'),
        0x38E81E4: ('shr', 'edx, 8'),
        0x38E81F9: ('add', 'qword ptr [r8 + 8], 4'),
    }
    for address, expected in anchors.items():
        ins = decoded[address]
        assert (ins.mnemonic, ins.op_str) == expected

    # 只提取现有解释器类；不运行其 import、main 或生成文件逻辑。
    cpu_path = ROOT / 'static/mall/emulate_empty_actor.py'
    cpu_source = cpu_path.read_bytes()
    tree = ast.parse(cpu_source, filename=str(cpu_path))
    nodes = [node for node in tree.body
             if (isinstance(node, ast.ClassDef) and node.name in ('CPU', 'NeedString'))
             or (isinstance(node, ast.Assign) and len(node.targets) == 1
                 and isinstance(node.targets[0], ast.Name)
                 and node.targets[0].id in ('INPUT', 'OUTPUT', 'STACK', 'STREAM'))]
    def rd(address, size):
        for name, start, end in RANGES:
            if start <= address and address + size <= end:
                return chunks[name][address - start:address - start + size]
        raise AssertionError(('read outside selected image ranges', hex(address), size))
    env = dict(X86_OP_REG=X86_OP_REG, X86_OP_IMM=X86_OP_IMM, X86_OP_MEM=X86_OP_MEM,
               m=SimpleNamespace(rd=rd), instruction=decoded.__getitem__)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(cpu_path), 'exec'), env)
    CPU, OUTPUT, STREAM = env['CPU'], env['OUTPUT'], env['STREAM']
    source_address, buffer_address = OUTPUT + 0x10000, OUTPUT + 0x100000

    class EncodingCPU(CPU):
        def bytes(self, address, size):
            if source_address <= address < source_address + 0x1000:
                assert address + size <= source_address + self.source_size
                self.source_reads.append((address - source_address, size))
            return super().bytes(address, size)

        def write(self, address, value, size):
            if buffer_address <= address < buffer_address + 0x10000:
                assert address + size <= buffer_address + self.capacity
            super().write(address, value, size)

    cases = []
    def run_case(label, entry, fields, capacity, result, output):
        cpu = EncodingCPU(b'')
        cpu.source_size = len(fields) * 4
        cpu.source_reads = []
        cpu.capacity = capacity
        for index, value in enumerate(fields):
            cpu.write(source_address + index * 4, value, 4)
        cpu.write(STREAM, buffer_address, 8)
        cpu.write(STREAM + 16, capacity, 8)
        cpu.reg.update(rcx=source_address, rdx=STREAM)
        ret, cursor = cpu.run(entry)
        actual = cpu.bytes(buffer_address, cursor)
        assert (ret, cursor, actual) == (result & 0xffffffff, len(output), output), label
        assert cpu.steps < 1000
        cases.append(dict(label=label, entry=hex(entry), fields=fields, capacity=capacity,
                          return_u32=hex(ret), written=cursor, output_hex=actual.hex(),
                          source_reads=cpu.source_reads, steps=cpu.steps))

    prefix = (102, 5, -1)
    pairs = (0x01020304, -7, 0x11223344, -2147483648, 2147483647, -1)
    for count in range(4):
        fields = prefix + (count,) + pairs[:count * 2]
        expected = struct.pack('>' + 'i' * len(fields), *fields)
        run_case('43B2_count_' + str(count), 0x3B8BF80, fields, len(expected), 0, expected)
    for count, error in ((-1, -6), (4, -7)):
        fields = prefix + (count,)
        run_case('43B2_invalid_count_' + str(count), 0x3B8BF80, fields, 16, error,
                 struct.pack('>4i', *fields))
    for label, fields in (('43B4_zero_pair', (102, 5, 2, -1, 0, 0)),
                          ('43B4_signed_pair', (0x01020304, -7, 2, -1, 0x11223344, -2147483648))):
        run_case(label, 0x3B8C430, fields, 24, 0, struct.pack('>6i', *fields))
    run_case('43B2_capacity_15', 0x3B8BF80, prefix + (0,), 15, -1, struct.pack('>3i', *prefix))
    select = (102, 5, 2, -1, 0, 0)
    run_case('43B4_capacity_16', 0x3B8C430, select, 16, -1, struct.pack('>4i', *select[:4]))
    run_case('43B4_capacity_23', 0x3B8C430, select, 23, -1, struct.pack('>5i', *select[:5]))
    assert max(offset + size for offset, size in cases[0]['source_reads']) == 16

    summary = dict(image_sha256=DIGEST, capstone=capstone.__version__,
                   writer_export_matched_instructions=len(actual),
                   cpu_source=str(cpu_path.relative_to(ROOT)),
                   cpu_source_sha256=hashlib.sha256(cpu_source).hexdigest(),
                   functions=functions, cases=cases, case_count=len(cases))
    if args.write_report:
        with REPORT.open('x', encoding='utf-8', newline='\n') as stream:
            stream.write(report_text(summary, decoded))
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def report_text(summary, decoded):
    lines = [
        '印记 43B2/43B4 encoder 原始指令契约核验（2026-11-28）',
        '',
        '结论',
        '43B2 body = 四个大端 int32 + count 组两大端 int32；count 合法范围 0..3。',
        'count=0 接受：只需四个字段共16字节，跳过数组读取并返回0。',
        '43B4 body = 六个大端 int32，恒为24字节；末两字段为内联印记项，不需要独立嵌套 encoder。',
        'iRet=-1 仍完整写出所有字段，encoder 不根据业务 iRet 截断 body。',
        '解释器运行这里的返回0仅指编码完成，不是业务成功，也不是原生接收器执行证据。',
        '',
        '来源与范围',
        '仅读取 tmp/ylg_runtime_image.bin；历史 mixed-diagnostic 镜像，不代表当前运行客户端。',
        '镜像长度143314944；SHA256=' + DIGEST,
        '局部坐标 VA -> file = VA-0x400000；既有 i32 writer 导出逐条匹配，两个 encoder 的',
        '每条相对 CALL 也实际落到该 writer 的文件偏移0x034e81a0；不外推镜像全局映射。',
        'opcode 到 encoder 的既有来源为 tmp/ylg_scripts/ylg_network_codec.txt:170-180；',
        '字段名来源为 ylg_handler_decomp.txt:686-792、ylg_nested_more.txt:123-134。',
        '正式核验覆盖下列三个完整函数的405字节代码及两端CC边界；另流式计算整镜像身份哈希。',
        '首次定点预览读取VA窗口[0x3B8BF80,0x3B8C210)、[0x3B8C430,0x3B8C610)、',
        '[0x390D540,0x390D5B0)、[0x38E81A0,0x38E8200)，遇CC停止列指令；',
        '0x390D540预览不是所需的独立encoder证据，最终不依赖该窗口。两响应的印记项实际均内联。',
        '',
        '字段、指令与分支',
        '43B2 四标量源偏移 +0/+4/+8/+0xC；取值指令0x3B8BF90/0x3B8BFA2/',
        '0x3B8BFB5/0x3B8BFC4，分别在0x3B8BF95/0x3B8BFA8/0x3B8BFBB/0x3B8BFCA调用 writer。',
        '0x3B8BFD3读取count；0x3B8BFD6 TEST、0x3B8BFD8 JNS到0x3B8BFEA：',
        '负数返回0xFFFFFFFA(-6)；0x3B8BFEA CMP EAX,3、0x3B8BFED JLE到0x3B8BFFF：',
        '大于3返回0xFFFFFFF9(-7)。count已被写出后才作此检查。',
        '0x3B8C002 TEST EAX,EAX；0x3B8C004 JLE到0x3B8C03C。合法count=0走该分支，',
        '0x3B8C03C XOR EAX,EAX，0x3B8C048 RET；不经过0x3B8C006的数组起址计算。',
        '正count：数组源+0x10，0x3B8C010/+0与0x3B8C01F/+4取两DWORD，',
        '0x3B8C016/0x3B8C026调用writer，0x3B8C032指针+=8，0x3B8C036/03A按count循环。',
        '因此43B2 body_len=16+8*count；空数组没有额外长度或固定三项。',
        '43B4 在0x3B8C43A/448/458/468/478/488取源+0/+4/+8/+0xC/+0x10/+0x14，',
        '于0x3B8C43F/44F/45F/46F/47F/48F逐次调用writer。最后两DWORD内联，',
        '没有嵌套数量前缀；没有检查iRet内容的分支，TEST检查的是writer的返回EAX。',
        'writer：0x38E81B1检查剩余容量>=4，否则返回0xFFFFFFFF(-1)，不推进该字段。',
        '0x38E81C3/0x38E81D3/0x38E81E4依次右移24/16/8位；',
        '0x38E81C6/0x38E81D6/0x38E81E7/0x38E81F2依次写偏移0/1/2/3的BYTE；',
        '0x38E81F9将游标增加4，0x38E81F7将返回码清零。即高字节在前、每字段恰4字节。',
        '',
        '可交接的完整失败body',
        '43B2: >4i (L,C,-1,0)，16字节；既有packet头后28字节，外层长度后32字节。',
        '43B4: >6i (L,C,I,-1,0,0)，24字节；既有packet头后36字节，外层长度后40字节。',
        '末两零只用于补齐失败结构，不据此赋予业务空值语义；L/C/I沿用原请求值。',
        '例L=102,C=5,I=2：',
        '43B2 body hex: 0000006600000005ffffffff00000000',
        '43B4 body hex: 000000660000000500000002ffffffff0000000000000000',
        '本次新增证明为body编码；包头来自既有yulingong_protocol.py:62-67和native_local_server.py:47-52，',
        '没有新增检查43B6，也没有检查0x2660440、原生接收decoder或业务状态。',
        '',
        '核验命令与实际结果',
        "在 D:/天涯明月刀/analysis/codex_takeover 执行：",
        "& 'E:/Python315/python.exe' -B static/yulingong/probe_imprint_encoder_contract_20261128.py --write-report",
        '复跑核验省略--write-report；只有该开关使用排他创建方式写本报告，不覆盖已有文件。',
        '复用现有static/mall/emulate_empty_actor.py中的CPU类和常量，AST提取后解释上述原始指令。',
        '不执行该模块的import/main/generate；所有指令取址受限于上述三个函数，所有写入在Python内存。',
        '源结构读取检查实际长度；count=0仅提供16字节，无候选存储；输出容量为精确body长度。',
        'count=0/1/2/3输出16/24/32/40字节并返回0；count=-1/4返回-6/-7且已写16字节前缀。',
        '43B4零项及有符号项各写24字节，精确匹配独立大端向量。',
        '短缓冲：43B2容量15返回-1/已写12；43B4容量16返回-1/已写16，容量23返回-1/已写20。',
        '共11个定点解释案例通过；未启动客户端、Ghidra或大型分析会话，未运行生产/测试套件。',
        '',
        '未闭合边界',
        '本报告闭合该历史镜像内的encoder宽度、字节序、完整字段与count=0接受路径。',
        '不将编码器返回0表述为客户端收包成功或业务成功；错误入口结论由独立任务负责。',
        '',
        '核验摘要与每例结果',
        json.dumps({key: value for key, value in summary.items() if key != 'cases'},
                   ensure_ascii=False, indent=2),
        *[json.dumps(case, ensure_ascii=False) for case in summary['cases']],
        '',
        '完整原始指令（不含两端CC填充）',
    ]
    for name, start, end in RANGES:
        lines.extend(('', f'{name}: VA [{start:#x},{end:#x}) file [{start-0x400000:#x},{end-0x400000:#x})'))
        for address, ins in decoded.items():
            if start <= address < end:
                lines.append(f'VA {address:#010x} file {address-0x400000:#010x} '
                             f'{ins.bytes.hex():24s} {ins.mnemonic} {ins.op_str}')
    return '\n'.join(lines) + '\n'


DECODER_RANGES = (('43B2_decoder', 0x3B8C050, 0x3B8C20E),
                  ('43B4_decoder', 0x3B8C4A0, 0x3B8C603),
                  ('two_i32_reader', 0x38F3320, 0x38F33D3))
DISPATCH_RANGES = (('decoder_dispatch_head', 0x3B900A0, 0x3B900CF),
                   ('43B2_decode_case', 0x3B9037C, 0x3B90397),
                   ('43B4_decode_case', 0x3B903B2, 0x3B903CD),
                   ('decoder_dispatch_tail', 0x3B90822, 0x3B9082A),
                   ('decoder_opcode_union', 0x3B921D0, 0x3B9223D))
DECODER_SECTION = '追加：43B2/43B4 接收 decoder 原始指令核验（2026-11-28）'


def decoder_main(append_report):
    assert IMAGE.stat().st_size == 143314944
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    chunks, decoded, functions, entries = {}, {}, [], []
    with IMAGE.open('rb') as stream:
        assert hashlib.file_digest(stream, 'sha256').hexdigest() == DIGEST
        def take(name, start, end):
            stream.seek(start - 0x400000)
            raw = stream.read(end - start)
            assert len(raw) == end - start
            instructions = list(md.disasm(raw, start))
            assert sum(ins.size for ins in instructions) == len(raw)
            chunks[name] = raw
            decoded.update((ins.address, ins) for ins in instructions)
            functions.append(dict(name=name, va_start=hex(start), va_end_exclusive=hex(end),
                                  file_start=hex(start - 0x400000), bytes=len(raw),
                                  instructions=len(instructions),
                                  sha256=hashlib.sha256(raw).hexdigest()))

        # 先核对既有通用接收 decoder 的分派，确认 CALL 目标后才读取具体 decoder。
        for row in DISPATCH_RANGES:
            take(*row)
        assert chunks['decoder_dispatch_head'].hex() == (
            '40534883ec2033db4881c26bbcffff4c8bc94883fa540f8766070000'
            '488d0d3dff86fc8b84912c0879034803c1ffe0')
        for opcode, address, call, target in ((0x43B2, 0x3B908A0, 0x3B90382, 0x3B8C050),
                                               (0x43B4, 0x3B908A8, 0x3B903B8, 0x3B8C4A0)):
            assert address == 0x3B9082C + (opcode - 0x4395) * 4
            stream.seek(address - 0x400000)
            raw = stream.read(4)
            case = 0x400000 + struct.unpack('<I', raw)[0]
            assert case == call - 6
            assert (decoded[case].mnemonic, decoded[case].op_str) == ('mov', 'rdx, r8')
            assert (decoded[case + 3].mnemonic, decoded[case + 3].op_str) == ('mov', 'rcx, r9')
            ins = decoded[call]
            assert ins.mnemonic == 'call' and ins.operands[0].imm == target
            entries.append(dict(opcode=hex(opcode), table_va=hex(address),
                                table_file=hex(address - 0x400000), raw_hex=raw.hex(),
                                case_va=hex(case), call_va=hex(call),
                                call_hex=ins.bytes.hex(), decoder_va=hex(target)))
            chunks['table_' + hex(opcode)] = raw
        assert decoded[0x3B92232].operands[0].imm == 0x3B900A0
        assert decoded[0x3B92226].op_str == 'rcx, [r10 + 4]'
        for name, start, end in DECODER_RANGES:
            stream.seek(start - 0x400000 - 1)
            block = stream.read(end - start + 2)
            assert block[:1] == block[-1:] == b'\xcc', name
            take(name, start, end)

    assert decoded[0x3B8C1EB].operands[0].imm == 0x38F3320
    assert decoded[0x3B8C5F8].mnemonic == 'jmp'
    assert decoded[0x3B8C5F8].operands[0].imm == 0x38F3320
    for ins in decoded.values():
        if ins.mnemonic == 'call' or (ins.group(capstone.CS_GRP_JUMP)
                                     and ins.operands[0].type == X86_OP_IMM):
            assert ins.operands[0].imm in decoded, hex(ins.address)

    # 原 helper 导出有逐条原始字节，另作局部映射锚点，不导入 PE 回退读取器。
    anchor_path = ROOT / 'static/protocol/header_decode.txt'
    matches = re.findall(r'^([0-9a-f]{8})\s+([0-9a-f]+)\s+',
                         anchor_path.read_text(encoding='utf-8'), re.M)
    matched = [(int(address, 16), bytes.fromhex(raw)) for address, raw in matches
               if 0x38F3320 <= int(address, 16) < 0x38F33D3]
    assert len(matched) == 47
    assert all(bytes(decoded[address].bytes) == raw for address, raw in matched)

    cpu_path = ROOT / 'static/mall/emulate_empty_actor.py'
    cpu_source = cpu_path.read_bytes()
    tree = ast.parse(cpu_source, filename=str(cpu_path))
    nodes = [node for node in tree.body
             if (isinstance(node, ast.ClassDef) and node.name in ('CPU', 'NeedString'))
             or (isinstance(node, ast.Assign) and len(node.targets) == 1
                 and isinstance(node.targets[0], ast.Name)
                 and node.targets[0].id in ('INPUT', 'OUTPUT', 'STACK', 'STREAM'))]
    def rd(address, size):
        for name, start, end in DISPATCH_RANGES + DECODER_RANGES:
            if start <= address and address + size <= end:
                return chunks[name][address - start:address - start + size]
        for item in entries:
            start = int(item['table_va'], 16)
            if start <= address and address + size <= start + 4:
                raw = chunks['table_' + item['opcode']]
                return raw[address - start:address - start + size]
        raise AssertionError(('read outside selected ranges', hex(address), size))
    trace = []
    def instruction(address):
        trace.append(address)
        return decoded[address]
    env = dict(X86_OP_REG=X86_OP_REG, X86_OP_IMM=X86_OP_IMM, X86_OP_MEM=X86_OP_MEM,
               m=SimpleNamespace(rd=rd), instruction=instruction)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(cpu_path), 'exec'), env)
    CPU, INPUT, OUTPUT = env['CPU'], env['INPUT'], env['OUTPUT']
    class DecodingCPU(CPU):
        def bytes(self, address, size):
            if INPUT <= address < INPUT + 0x100000:
                assert address + size <= INPUT + len(self.wire)
                self.input_reads.append((address - INPUT, size))
            if OUTPUT <= address < OUTPUT + 0x200000:
                assert address + size <= OUTPUT + self.output_limit
            return super().bytes(address, size)

        def write(self, address, value, size):
            if OUTPUT <= address < OUTPUT + 0x200000:
                assert address + size <= OUTPUT + self.output_limit
                self.output_writes.append((address - OUTPUT, size))
            super().write(address, value, size)

    cases = []
    def run_case(label, opcode, fields, wire, result=0, consumed=None, union=False):
        trace.clear()
        cpu = DecodingCPU(wire)
        expected_fields = ((opcode,) if union else ()) + fields
        cpu.output_limit = 4 * len(expected_fields)
        cpu.input_reads, cpu.output_writes = [], []
        for offset in range(cpu.output_limit):
            cpu.write(OUTPUT + offset, 0xA5, 1)
        cpu.output_writes.clear()
        entry = 0x3B921D0 if union else (0x3B8C050 if opcode == 0x43B2 else 0x3B8C4A0)
        ret, cursor = cpu.run(entry)
        assert (ret, cursor) == (result & 0xffffffff, consumed), label
        assert cpu.steps < 1000
        actual = cpu.bytes(OUTPUT, cpu.output_limit)
        if result == 0 or result in (-6, -7):
            assert actual == struct.pack('<' + 'i' * len(expected_fields), *expected_fields), label
        # 每个输入字节恰读一次；完整字段之外的后缀和截短字段没有被读取。
        read_offsets = sorted(offset + index for offset, size in cpu.input_reads for index in range(size))
        assert read_offsets == list(range(cursor)), label
        wrote_offsets = sorted(offset + index for offset, size in cpu.output_writes for index in range(size))
        assert wrote_offsets == list(range(cursor)), label
        if opcode == 0x43B2 and fields[3] == 0:
            assert 0x3B8C1EB not in trace and 0x38F3320 not in trace
            if result == 0:
                assert 0x3B8C1FD in trace
        if opcode == 0x43B4:
            assert 0x3B8C5F8 in trace and 0x38F3320 in trace
        cases.append(dict(label=label, entry=hex(entry), opcode=hex(opcode), fields=fields,
                          input_hex=wire.hex(), input_length=len(wire), return_u32=hex(ret),
                          consumed=cursor, remaining=len(wire) - cursor,
                          decoded_memory_hex=actual.hex(), output_write_bytes=len(wrote_offsets),
                          input_read_bytes=len(read_offsets), calls=cpu.calls, steps=cpu.steps,
                          visited_functions=[name for name, start, end in DISPATCH_RANGES + DECODER_RANGES
                                             if start in trace]))

    get = (102, 5, -1, 0)
    select = (102, 5, 2, -1, 0, 0)
    for opcode, fields in ((0x43B2, get), (0x43B4, select)):
        wire = struct.pack('>' + 'i' * len(fields), *fields)
        tag = f'{opcode:04X}'
        run_case(tag + '_complete_minus1_body', opcode, fields, wire, consumed=len(wire))
        run_case(tag + '_complete_minus1_opcode_union', opcode, fields,
                 struct.pack('>I', opcode) + wire, consumed=len(wire) + 4, union=True)
        run_case(tag + '_one_byte_short', opcode, fields, wire[:-1],
                 result=-2, consumed=len(wire) - 4)
        run_case(tag + '_trailing_sentinel', opcode, fields, wire + b'\xde\xad\xbe\xef',
                 consumed=len(wire))
    for count, error in ((-1, -6), (4, -7)):
        fields = get[:3] + (count,)
        run_case('43B2_invalid_count_' + str(count), 0x43B2, fields,
                 struct.pack('>4i', *fields), result=error, consumed=16)
    fields = get[:3] + (1, 0x01020304, -7)
    run_case('43B2_minus1_still_reads_one_pair', 0x43B2, fields,
             struct.pack('>6i', *fields), consumed=24)
    summary = dict(mode='decoder', image_sha256=DIGEST, capstone=capstone.__version__,
                   registration_entries=entries, reader_export_matched_instructions=len(matched),
                   cpu_source=str(cpu_path.relative_to(ROOT)),
                   cpu_source_sha256=hashlib.sha256(cpu_source).hexdigest(),
                   functions=functions, cases=cases, case_count=len(cases))
    if append_report:
        assert DECODER_SECTION not in REPORT.read_text(encoding='utf-8')
        with REPORT.open('a', encoding='utf-8', newline='\n') as stream:
            stream.write(decoder_report_text(summary, decoded))
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def decoder_report_text(summary, decoded):
    lines = [
        '', DECODER_SECTION, '',
        '结论：本历史镜像的原始 decoder 指令接受完整 iRet=-1 的43B2/count=0与43B4 body。',
        '离线指令解释返回0、body游标分别精确推进16/24；opcode+body经原通用分派返回0、',
        '游标分别推进20/28。iRet字段在输出内存保留FFFFFFFF；返回0指解码完成。',
        '本轮只追加本报告与独占probe；没有修改生产、测试、原件或共享修复记录。',
        '',
        '先确认网络接收解码分派，再读取目标',
        '既有定位来源：static/yulingong/native_node_cache_contract_20261126.txt:13-14，',
        '其已定位通用decoder 0x3B921D0和switch 0x3B900A0。',
        '0x3B921D0逐字节逆序解码opcode；0x3B92226将具体body目标设为消息+4，',
        '0x3B9222A游标+=4，0x3B9222F取opcode，0x3B92232直接JMP 0x3B900A0。',
        'switch：0x3B900A8将opcode减0x4395；0x3B900B2/B6作0x54上界检查；',
        '0x3B900BC的RIP LEA得基址0x400000；0x3B900C3取表项，',
        'table_VA=0x3B9082C+4*(opcode-0x4395)，0x3B900CA/CD加基址并间接JMP。',
        '43B2：表项VA0x3B908A0/file0x37908A0，7c037903 -> case0x3B9037C；',
        '0x3B90382 e8c9bcffff CALL 0x3B8C050。',
        '43B4：表项VA0x3B908A8/file0x37908A8，b2037903 -> case0x3B903B2；',
        '0x3B903B8 e8e3c0ffff CALL 0x3B8C4A0。两个case都传RCX=body目标、RDX=stream。',
        '具体地址来自上述实际表项和CALL，而非encoder相邻坐标推断；',
        'ylg_network_codec.txt里的encoder/formatter映射没有被当成decoder注册。',
        '',
        '原始指令与消费长度',
        '43B2：[0x3B8C050,0x3B8C20E)；四字段逐字节解码到目标+0/+4/+8/+0xC。',
        'iRet wire[8:12]在0x3B8C11A/12A/13A/14A取BYTE，',
        '0x3B8C11F/12F/13F/14E写目标+8..+0xB，0x3B8C152游标+=4。',
        '接着继续读count，0x3B8C1A7完成第四字段推进，游标=16；没有按iRet分支。',
        '0x3B8C1AC取count、0x3B8C1B0 TEST、0x3B8C1B2 JNS ->0x3B8C1BE；',
        '负count返回-6。0x3B8C1BE CMP EAX,3、0x3B8C1C1 JLE ->0x3B8C1CD；',
        '>3返回-7。0x3B8C1D0 TEST、0x3B8C1D2 JLE ->0x3B8C1FD；count=0到',
        '0x3B8C1FD XOR EAX,EAX、0x3B8C203 RET，跳过0x3B8C1EB候选helper CALL。',
        '四字段游标推进指令：0x3B8C0A8/0FD/152/1A7，各+=4。',
        '43B4：[0x3B8C4A0,0x3B8C603)；前四字段包括iRet逐字节解码。',
        'iRet wire[12:16]在0x3B8C5B7/5C7/5D7/5E7取BYTE，',
        '0x3B8C5BC/5CC/5DC/5EB写目标+0xC..+0xF；没有检查其值。',
        '0x3B8C5EF LEA RCX,[R9+0x10]；0x3B8C5F3游标+=4到16；',
        '0x3B8C5F8 e9236dd6ff直接尾跳两整数reader 0x38F3320。',
        'reader [0x38F3320,0x38F33D3)：0x38F3374与0x38F33C5分别游标+=4，',
        '0x38F33CA XOR EAX,EAX、0x38F33CC RET；故两整数均读完后消费24。',
        'reader的47条指令字节与既有static/protocol/header_decode.txt:3-49全部匹配。',
        '所有标量都由输入+3/+2/+1/+0写目标+0/+1/+2/+3，高字节在前、宽度4；',
        'FFFFFFFF保留为32位-1，不被decoder当成自己的错误返回码。',
        '不足4字节：B2跳0x3B8C204返回-2；B4跳0x3B8C5FD，',
        '或末两整数reader跳0x38F33CD返回-2；不会将截短字段报成解码成功。',
        '',
        '核验方式与实际范围',
        '镜像身份、历史mixed性质、局部VA-file映射沿用前文；本轮重新核对完整镜像SHA256。',
        '没有开启客户端、Ghidra或大型会话；没有访问0x2660440，没有重跑encoder或路由/golden测试。',
        '实际读取：既有通用decoder/switch定位报告、helper导出、CPU源码和独占probe/报告；',
        '镜像只取本节列出的5段分派代码、两个4字节表项、两个decoder及直接callee；',
        '首次预览decoder窗口分别止于0x3B8C210/0x3B8C610，reader窗口止于0x38F3420，',
        '均在首个CC停止列指令。正式执行范围见摘要；不按猜测坐标扩大扫描。',
        '另对已有有限文本索引做关键词定位；未命中不作为行为不存在的证据。',
        '复用CPU类的AST，仅解释选定原始指令；未知取指/越界输入读取/越界输出写入即失败。',
        '输出预填A5，每个已消费字节须恰读一次、恰写一次；count=0输出上限16字节，',
        '不会用默认零内存掩盖未解码字段或候选越界。所有写入发生在Python内存。',
        '实际命令（cwd D:/天涯明月刀/analysis/codex_takeover）：',
        "& 'E:/Python315/python.exe' -B static/yulingong/probe_imprint_encoder_contract_20261128.py --append-decoder-report",
        '只复核则用--decoder；追加模式先核验全部案例通过，并拒绝重复章节。',
        '11例：两完整-1 body、两opcode union、两短1字节、两末尾哨兵、',
        'count=-1/4、iRet=-1但count=1仍读完整pair。结果逐例列在下方。',
        '完整body各返回0/消费16与24；union返回0/消费20与28；',
        '短body长度15/23返回-2/消费12与20；尾部4字节哨兵均保留。',
        '',
        '边界',
        '证明此历史镜像接收decoder的结构接受和游标消费；不代表真实客户端执行或业务成功。',
        '这里的opcode union包含4字节opcode，不含外层包头或长度前缀；不把20/28称为完整TCP帧长。',
        '解码产物后续业务handler交接与错误文案由既有独立任务负责，本轮不扩大检查。',
        '',
        '核验摘要与每例结果',
        json.dumps({key: value for key, value in summary.items() if key != 'cases'},
                   ensure_ascii=False, indent=2),
        *[json.dumps(case, ensure_ascii=False) for case in summary['cases']],
        '', '本轮选定范围的全部原始指令',
    ]
    for name, start, end in DISPATCH_RANGES + DECODER_RANGES:
        lines.extend(('', f'{name}: VA [{start:#x},{end:#x}) file [{start-0x400000:#x},{end-0x400000:#x})'))
        for address in sorted(decoded):
            if start <= address < end:
                ins = decoded[address]
                lines.append(f'VA {address:#010x} file {address-0x400000:#010x} '
                             f'{ins.bytes.hex():24s} {ins.mnemonic} {ins.op_str}')
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    main()
