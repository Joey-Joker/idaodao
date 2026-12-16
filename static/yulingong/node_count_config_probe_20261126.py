import hashlib
import pathlib
import sys

import capstone
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_OP_REG, X86_REG_RCX, X86_REG_RDX, X86_REG_RIP

root = pathlib.Path(sys.argv[1])
image = (root / 'tmp/ylg_runtime_image.bin').read_bytes()
expected_sha256 = 'f895a66e9952932d5ca2470227db61479f5d01046b15ec99db73c323a4b07ffd'
assert len(image) == 143314944
assert hashlib.sha256(image).hexdigest() == expected_sha256

# 物理文件偏移：YulingongMapNodeTable 字段注册函数，入口到 RET 的完整边界。
start, end = 0x4967960, 0x49697f2
assert image[start - 1] == 0xcc and image[end] == 0xcc
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
md.detail = True
instructions = list(md.disasm(image[start:end], start))
assert instructions and instructions[0].address == start
position = start
for ins in instructions:
    assert ins.address == position, (hex(position), hex(ins.address))
    position += ins.size
assert position == end
assert instructions[-1].address == end - 1 and instructions[-1].mnemonic == 'ret'
assert sum(ins.mnemonic == 'ret' for ins in instructions) == 1
boundaries = {ins.address for ins in instructions}
jumps = [ins for ins in instructions if ins.group(capstone.CS_GRP_JUMP)]
for ins in jumps:
    if ins.operands and ins.operands[0].type == X86_OP_IMM:
        assert ins.operands[0].imm in boundaries, (hex(ins.address), hex(ins.operands[0].imm))

def rip_string(ins):
    for operand in ins.operands:
        if operand.type == X86_OP_MEM and operand.mem.base == X86_REG_RIP:
            address = ins.address + ins.size + operand.mem.disp
            return address, image[address:address + 160].split(b'\0', 1)[0]
    return None, b''

def refs(name):
    target = name.encode('ascii')
    return [(index, ins, *rip_string(ins)) for index, ins in enumerate(instructions)
            if ins.mnemonic == 'lea' and len(ins.operands) == 2
            and ins.operands[0].type == X86_OP_REG and ins.operands[0].reg == X86_REG_RDX
            and rip_string(ins)[1] == target]

table_refs = refs('YulingongMapNodeTable')
node_refs = refs('YulingongMapNode')
cnt_refs = refs('Cnt')
first_pass_refs = refs('FirstPassForgeScore')
assert len(table_refs) == len(node_refs) == len(cnt_refs) == len(first_pass_refs) == 1
table_items = [(ins, *rip_string(ins)) for ins in instructions
               if ins.mnemonic == 'lea' and ins.address == 0x4967a59]
node_items = [(ins, *rip_string(ins)) for ins in instructions
              if ins.mnemonic == 'lea' and ins.address == 0x4967b04]
assert len(table_items) == len(node_items) == 1
assert table_items[0][1:] == (0x4ec5490, b'mItems')
assert node_items[0][1:] == (0x4ec54b0, b'mItems')

def preceding_member_offset(reference, reg):
    index, ins, *_ = reference
    candidates = []
    for prior in instructions[max(0, index - 16):index]:
        if prior.mnemonic == 'add' and len(prior.operands) == 2 \
                and prior.operands[0].type == X86_OP_REG \
                and prior.operands[0].reg == reg \
                and prior.operands[1].type == X86_OP_IMM:
            candidates.append(prior)
    assert candidates
    return candidates[-1]

cnt = cnt_refs[0]
add_rcx = preceding_member_offset(cnt, X86_REG_RCX)
add_rdx = preceding_member_offset(cnt, X86_REG_RDX)
assert add_rcx.operands[1].imm == add_rdx.operands[1].imm == 0x18
assert add_rcx.address == 0x4968050 and add_rdx.address == 0x4968061
assert instructions[instructions.index(add_rcx) - 1].op_str == 'rcx, qword ptr [rsp + 0x30]'
assert instructions[instructions.index(add_rdx) - 1].op_str == 'rdx, qword ptr [rsp + 0x30]'

first_pass = first_pass_refs[0]
assert preceding_member_offset(first_pass, X86_REG_RCX).operands[1].imm == 0x168

# 检查 Cnt 的描述符准备：取字段名、传输偏移、4 字节宽度并调用同一注册 helper。
site_index = cnt[0]
site = cnt[1]
window = instructions[site_index - 7:site_index + 24]
assert any(ins.mnemonic == 'call' and ins.op_str == '0x314ea0' for ins in window)
assert any(ins.mnemonic == 'mov' and ins.op_str == 'r8d, 4' for ins in window)
assert any(ins.mnemonic == 'call' and ins.op_str == '0x30bf50' for ins in window)

out = root / 'static/yulingong/node_count_config_extractor_20261126.txt'
lines = [
    '# YulingongMapNodeTable 字段注册器核验（物理文件偏移）',
    '',
    f'镜像：tmp/ylg_runtime_image.bin；长度 {len(image)}；SHA256 {expected_sha256}',
    f'完整函数范围：[0x{start:x}, 0x{end:x})；{len(instructions)} 条指令；{end-start} 字节连续解码；唯一 RET=0x{end-1:x}；入口/出口相邻字节均为 CC。',
    f'直接跳转：{len(jumps)} 条；所有直接目标均落在本函数已解码指令边界。',
    '',
]
for label, group in [('YulingongMapNodeTable', table_refs), ('YulingongMapNode', node_refs), ('Cnt', cnt_refs), ('FirstPassForgeScore', first_pass_refs)]:
    _, ins, address, raw = group[0]
    lines.append(f'{label}: 指令 0x{ins.address:x} {ins.bytes.hex()} {ins.mnemonic} {ins.op_str} -> 字符串物理偏移 0x{address:x} ({raw.decode()})')
for label, item in [('table mItems', table_items[0]), ('row mItems', node_items[0])]:
    ins, address, raw = item
    lines.append(f'{label}: 指令 0x{ins.address:x} {ins.bytes.hex()} {ins.mnemonic} {ins.op_str} -> 字符串物理偏移 0x{address:x} ({raw.decode()})')
lines += ['', '## Cnt 注册指令上下文', '']
for ins in window:
    address, raw = rip_string(ins)
    tail = f' ; 字符串物理偏移 0x{address:x}: {raw.decode()}' if raw else ''
    lines.append(f'0x{ins.address:x} {ins.bytes.hex():24s} {ins.mnemonic} {ins.op_str}{tail}')
lines += ['', '## 字段偏移判定', '',
          f'Cnt 字符串引用为 0x{site.address:x}，目标字符串物理偏移 0x{cnt[2]:x}。',
          f'其前同一字段注册序列从共享字段偏移基址 [rsp+0x30] 分别执行 `add rcx, 0x18`（0x{add_rcx.address:x}）和 `add rdx, 0x18`（0x{add_rdx.address:x}）；后续注册调用参数含 4 字节宽度，调用 0x30bf50。',
          f'同一完整函数引用 YulingongMapNodeTable 与 YulingongMapNode；FirstPassForgeScore 的同模式偏移为 0x{preceding_member_offset(first_pass, X86_REG_RCX).operands[1].imm:x}，作为字段注册模式交叉检查。',
          '', '本工件是离线静态解码；地址均为镜像物理文件偏移。']
out.write_text('\n'.join(lines) + '\n', encoding='utf-8')
print(out)
print(f'PASS: {len(instructions)} instructions, full function boundary and direct branch targets validated; Cnt offset=0x18')
