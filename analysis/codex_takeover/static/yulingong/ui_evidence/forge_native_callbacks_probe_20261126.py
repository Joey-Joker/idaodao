"""核验既有镜像内的冶炼任务虚表、thunk与完整请求体。"""
from pathlib import Path
import hashlib
import json
import struct
import capstone
from capstone.x86 import X86_OP_IMM

ROOT = Path(__file__).resolve().parents[3]
DEST = Path(__file__).resolve().parent


def main():
    raw = (ROOT / 'tmp/ylg_runtime_image.bin').read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    assert len(raw) == 143314944
    assert sha == 'f895a66e9952932d5ca2470227db61479f5d01046b15ec99db73c323a4b07ffd'
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    functions = []
    for name, start, end in (('smelt', 0x2de2a10, 0x2de2d0d),
                             ('give_up', 0x2de2d10, 0x2de2f66),
                             ('keep', 0x2de2f70, 0x2de31c6),
                             ('continue_confirm', 0x2de31d0, 0x2de328c),
                             ('continue_sender', 0x2de3290, 0x2de3510)):
        instructions = list(md.disasm(raw[start:end], start))
        assert sum(i.size for i in instructions) == end - start
        assert instructions[-1].address + instructions[-1].size == end
        assert raw[start - 1] == 0xcc
        boundaries = {i.address for i in instructions}
        for i in instructions:
            if i.group(capstone.CS_GRP_JUMP) and i.operands[0].type == X86_OP_IMM:
                assert i.operands[0].imm in boundaries, (name, hex(i.address))
        filename = f'forge_callback_{name}_disassembly_20261126.txt'
        (DEST / filename).write_text('\n'.join(
            f'{i.address:#010x} {i.bytes.hex():24s} {i.mnemonic} {i.op_str}'
            for i in instructions) + '\n', encoding='utf8')
        functions.append(dict(name=name, start=hex(start), end_exclusive=hex(end),
            bytes=end - start, instructions=len(instructions),
            range_sha256=hashlib.sha256(raw[start:end]).hexdigest(),
            ret_sites=[hex(i.address) for i in instructions if i.mnemonic == 'ret'],
            direct_jump_boundaries_valid=True, file=filename))
    links = []
    for name, vtable, value, thunk, target in (
            ('smelt', 0x5301998, 0x322b270, 0x2e2b270, 0x2de2a10),
            ('give_up', 0x53019d0, 0x322b280, 0x2e2b280, 0x2de2d10),
            ('keep', 0x5301a08, 0x322b290, 0x2e2b290, 0x2de2f70),
            ('continue_sender', 0x53018b8, 0x322b2a0, 0x2e2b2a0, 0x2de3290),
            ('continue_confirm', 0x53018f0, 0x322b2b0, 0x2e2b2b0, 0x2de31d0)):
        assert struct.unpack_from('<Q', raw, vtable + 0x10)[0] == value
        assert value - 0x400000 == thunk
        instructions = list(md.disasm(raw[thunk:thunk + 16], thunk))
        jump = next(i for i in instructions if i.mnemonic == 'jmp')
        assert jump.operands[0].type == X86_OP_IMM and jump.operands[0].imm == target
        prefix = instructions[:instructions.index(jump)]
        assert not prefix or [(i.mnemonic, i.op_str) for i in prefix] == [('add', 'rcx, 8')]
        links.append(dict(name=name, vtable=hex(vtable), slot='+0x10', stored_value=hex(value),
            thunk=hex(thunk), target=hex(target),
            instructions=[f'{i.address:#x}: {i.mnemonic} {i.op_str}' for i in (*prefix, jump)]))
    result = dict(source='tmp/ylg_runtime_image.bin', bytes=len(raw), sha256=sha,
        coordinates='mixed历史镜像物理offset；VA减0x400000仅对列出的五个具体thunk核验。',
        task_callbacks=links, functions=functions,
        boundary='证实任务执行目标与请求发送，不证明服务端扣料、属性随机或积分升级。')
    (DEST / 'forge_callback_verification_20261126.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps(dict(callbacks=len(links), functions=len(functions),
                         verified=True), ensure_ascii=False))


if __name__ == '__main__':
    main()
