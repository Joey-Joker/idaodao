"""只复核离线次数证据；不执行客户端、不改生产或旧报告。"""
import ast
import hashlib
import json
from pathlib import Path
import re
import sys

import capstone
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_REG_RIP


root = Path(sys.argv[1]).resolve()
out = root / 'static/yulingong'
image = (root / 'tmp/ylg_runtime_image.bin').read_bytes()
image_hash = hashlib.sha256(image).hexdigest()
assert image_hash == 'f895a66e9952932d5ca2470227db61479f5d01046b15ec99db73c323a4b07ffd'
assert len(image) == 143314944

# 此业务代码区由既有 sender 导出逐条字节核对；不外推镜像全局映射。
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
md.detail = True
sender = (root / 'tmp/ylg-native-sender.txt').read_text(encoding='utf-8')
sender_lines = re.findall(r'^(031c88[0-9a-f]{2}|031c89[0-4][0-9a-f]) ([0-9a-f]+)\s', sender, re.M)
assert len(sender_lines) == 52
for address, raw in sender_lines:
    pos = int(address, 16) - 0x400000
    expected = bytes.fromhex(raw)
    assert image[pos:pos + len(expected)] == expected

asm_paths = [root.parent / 'static/fn_1d51050.asm',
             root.parents[1] / '_pkg_stage/tianya_re_assets/disasm/analysis/static/fn_1d51050.asm']
asm_bytes = [path.read_bytes() for path in asm_paths]
assert asm_bytes[0] == asm_bytes[1]
assert hashlib.sha256(asm_bytes[0]).hexdigest() == 'fbb617ddd21c635d127ecae9a7b8c4a63a576be17bb9b404a6d68a04f842b2d2'
asm_lines = asm_bytes[0].decode('utf-8').splitlines()
registrations = [(0x4396, 0x1d5c3d7, 0x31c8590), (0x4398, 0x1d5c3eb, 0x31c8710),
                 (0x439a, 0x1d5c3ff, 0x31c8950), (0x439b, 0x1d5c413, 0x31c8960),
                 (0x43b2, 0x1d5d48f, 0x31c8ff0), (0x43b4, 0x1d5d4a3, 0x31c9000),
                 (0x43b6, 0x1d5d4b7, 0x31c9010), (0x43b7, 0x1d5d4cb, 0x31c9090)]
summary = {'image_sha256': image_hash, 'sender_anchor_instructions': len(sender_lines),
           'registrations': [], 'functions': []}
lines = ['羽林宫次数接收路径原字节复核（2026-11-27）',
         '静态历史混合镜像；下列每条同时列 VA 与物理文件偏移；不代表当前客户端执行。',
         '镜像 SHA256=' + image_hash, '', '注册表（两份原导出一致）']
for opcode, address, target in registrations:
    index = next(i for i, line in enumerate(asm_lines) if line.startswith(f'{address:012x} '))
    chunk = list(md.disasm(image[address - 0x400000:address - 0x400000 + 20], address))
    assert len(chunk) == 4 and sum(i.size for i in chunk) == 20
    assert chunk[0].mnemonic == 'lea'
    assert address + chunk[0].size + chunk[0].operands[1].mem.disp == target
    assert chunk[1].op_str == f'edx, {opcode:#x}'
    assert chunk[3].mnemonic == 'call' and chunk[3].operands[0].imm == 0x1d507e0
    for ins, source in zip(chunk, asm_lines[index:index + 4]):
        assert source.split()[1] == ins.bytes.hex()
    record = {'opcode': hex(opcode), 'asm_line': index + 1, 'lea_va': hex(address),
              'callback_va': hex(target), 'callback_file_offset': hex(target - 0x400000)}
    summary['registrations'].append(record)
    lines.append(json.dumps(record, ensure_ascii=False))

ranges = [
    ('query_4396', 0x31c8590, 0x31c8702),
    ('recon_4398', 0x31c8710, 0x31c8878),
    ('challenge_439a_thunk', 0x31c8950, 0x31c8960),
    ('finish_439b_thunk', 0x31c8960, 0x31c8970),
    ('imprint_get_43b2_thunk', 0x31c8ff0, 0x31c9000),
    ('imprint_select_43b4_thunk', 0x31c9000, 0x31c9010),
    ('imprint_reset_43b6', 0x31c9010, 0x31c9086),
    ('team_confirm_43b7', 0x31c9090, 0x31c92af),
    ('challenge_handoff', 0x318eb80, 0x318ee6a),
    ('finish_handoff', 0x318ee70, 0x318f696),
    ('imprint_get_handoff', 0x31a9ff0, 0x31aa262),
    ('imprint_select_handoff', 0x31aa270, 0x31aa5ac),
    ('imprint_insert', 0x31a5770, 0x31a583f),
    ('result_set_data', 0x31aadb0, 0x31aaee3),
    ('level_display_data', 0x31a4170, 0x31a4350),
]
decoded = {}
for name, start, end in ranges:
    raw = image[start - 0x400000:end - 0x400000]
    instructions = list(md.disasm(raw, start))
    assert instructions and sum(ins.size for ins in instructions) == len(raw)
    assert instructions[0].address == start
    assert instructions[-1].address + instructions[-1].size == end
    assert instructions[-1].mnemonic in ('ret', 'jmp')
    boundaries = {ins.address for ins in instructions}
    for ins in instructions:
        if ins.group(capstone.CS_GRP_JUMP) and ins.operands[0].type == X86_OP_IMM:
            target = ins.operands[0].imm
            assert target in boundaries or ins.mnemonic == 'jmp', (name, hex(ins.address))
    record = {'name': name, 'va_start': hex(start), 'va_end_exclusive': hex(end),
              'file_offset_start': hex(start - 0x400000), 'bytes': len(raw),
              'instructions': len(instructions), 'sha256': hashlib.sha256(raw).hexdigest()}
    summary['functions'].append(record)
    lines.extend(['', json.dumps(record, ensure_ascii=False)])
    for ins in instructions:
        decoded[ins.address] = ins
        tail = ''
        for operand in ins.operands:
            if operand.type == X86_OP_MEM and operand.mem.base == X86_REG_RIP:
                target = ins.address + ins.size + operand.mem.disp
                tail += f' ; RIP_VA={target:#x},file={target - 0x400000:#x}'
                if ins.mnemonic == 'lea':
                    text = image[target - 0x400000:target - 0x400000 + 128].split(b'\0', 1)[0]
                    if text and all(32 <= byte < 127 for byte in text):
                        tail += ' ' + repr(text.decode('ascii'))
        lines.append(f'VA {ins.address:#010x} file {ins.address - 0x400000:#010x} '
                     f'{ins.bytes.hex():24s} {ins.mnemonic} {ins.op_str}{tail}')

# 减一的唯一直接目的地是 EDI；此处不把结果展示视为节点写入。
anchors = {
    0x318ef7f: ('cmp', 'dword ptr [rsi + 0xc], 0'),
    0x318efdd: ('cmp', 'dword ptr [rsi + 4], 5'),
    0x318efe7: ('cmp', 'dword ptr [rsi + 8], 4'),
    0x318f03b: ('mov', 'edi, dword ptr [rcx + rax + 0x8c]'),
    0x318f042: ('sub', 'edi, 1'),
    0x318f05c: ('jne', '0x318f0f1'),
    0x318eddd: ('lea', 'rcx, [rbx + 0x3d40]'),
    0x31c91ab: ('lea', 'rcx, [rsi + 0x3d40]'),
    0x31c91b7: ('movups', 'xmmword ptr [rcx], xmm0'),
    0x31c9138: ('mov', 'edx, 0x43b8'),
    0x31c903e: ('mov', 'rax, qword ptr [rbx + 0x3c58]'),
    0x31c9051: ('mov', 'byte ptr [rax + 4], 0'),
    0x31aa2af: ('mov', 'dword ptr [rdx + 4], esi'),
    0x31aa2c4: ('dec', 'byte ptr [rax + r14 + 0x3c51]'),
}
for address, expected in anchors.items():
    ins = decoded[address]
    assert (ins.mnemonic, ins.op_str) == expected, (hex(address), ins.op_str)
for address, expected in [(0x56fab78, b"<font color='#FF0000'>0</font>/3"),
                          (0x56fadd4, b'%d/3'), (0x5640630, b'count_'),
                          (0x56fab70, b'close_'), (0x56faddc, b'boss_')]:
    pos = address - 0x400000
    assert image[pos:pos + len(expected) + 1] == expected + b'\0'
summary['instruction_anchors'] = len(anchors)

# 原表结果文字将 0x439B 的零结果分支连接到失败，而非只按 result_ 名字猜测。
rows = [(1657316289, 81, '31ffcd63124ec5a21d5e9f2171a4481b2876837af16760e242f4f25efd6b6754'),
        (1657316384, 66, 'd27430b640eabda1bf0dd477cc9a6a53d9130d13eb5cf17af8e17f957fc3b43b'),
        (1657316464, 80, '33d8b6205fd86537b1c7e732ed439247c2c63ad644bcaae123a67cfd013fc8df'),
        (1657316558, 70, '20fdbae501b5f12a18f59debd67109c04ac1d416972003076c3cba54b6cd7f2f')]
summary['result_game_strings'] = []
with (root.parent / 'server_build/out/tablebin_decomp.bin').open('rb') as stream:
    for offset, size, digest in rows:
        stream.seek(offset)
        raw = stream.read(size)
        assert hashlib.sha256(raw).hexdigest() == digest
        summary['result_game_strings'].append(
            {'offset': offset, 'size': size, 'sha256': digest, 'xml': raw.decode('utf-8')})

summary['local_source_locations'] = {}
for filename in ['native_yulingong.py', 'yulingong_protocol.py', 'yulingong_state.py', 'travel_state.py']:
    tree = ast.parse((root / filename).read_text(encoding='utf-8-sig'))
    wanted = {'_snapshot', '_enter', 'prepare_death', 'prepare_victory',
              '_map_info', 'recon', 'initial', 'validate', 'validate_instance', 'migrate_progress'}
    summary['local_source_locations'][filename] = {
        node.name: node.lineno for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name in wanted}

(out / 'node_count_config_writer_disassembly_20261127.txt').write_text(
    '\n'.join(lines) + '\n', encoding='utf-8')
(out / 'node_count_config_writer_evidence_20261127.json').write_text(
    json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(f'PASS: 两份注册导出、8个回调、{len(ranges)}个连续函数/跳板、'
      f'{len(anchors)}处关键指令、4条原始结果GameString；只作静态证据核验。')
