"""核查拍卖协议和原始配置；只读取已保存的客户端指令。"""
from pathlib import Path
import json
import sys
import struct
from capstone.x86 import X86_OP_MEM, X86_REG_RIP

STATIC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STATIC))
import current_listen_static as native
from jingmai.select_codec import select


def instructions(address, size):
    return list(native.MD.disasm(native.rd(address, size), address))


def strings(address, size):
    return [(hex(row.address), native.string(row.address + row.size + op.mem.disp))
            for row in instructions(address, size) for op in row.operands
            if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP
            and native.string(row.address + row.size + op.mem.disp)]


def body(address):
    raw = native.rd(address, 0x4000)
    end = raw.find(b'\xcc\xcc')
    if end < 0:
        raise ValueError(f'No padding after native function {address:x}')
    return address, end


if __name__ == '__main__':
    if len(sys.argv) > 1:
        for value in sys.argv[1:]:
            address = int(value, 0)
            start, size = body(address)
            print(hex(address), hex(start), hex(size), strings(start, size))
            print('CALLS', [(hex(row.address), row.op_str) for row in instructions(start, size) if row.mnemonic == 'call'])
    else:
        rows = []
        for mid in range(0x4990, 0x49aa):
            case = native.IB + int.from_bytes(native.rd(0x3c44520 + 4*(mid - 0x4990), 4), 'little')
            code = instructions(case, 78)
            calls = [row for row in code if row.mnemonic == 'call']
            if not calls:
                continue
            printer = int(calls[-1].op_str, 0)
            try:
                site, target = select(mid, start=0x3c43b60)
            except ValueError:
                target = 0
            start, size = body(printer)
            row = dict(mid=hex(mid), decoder=hex(target), printer=hex(printer), name=strings(case, 54), fields=strings(start, size))
            rows.append(row)
            print(row)
        Path(__file__).with_name('auction_protocol_20261204.json').write_text(json.dumps(rows, indent=2), encoding='utf-8')
