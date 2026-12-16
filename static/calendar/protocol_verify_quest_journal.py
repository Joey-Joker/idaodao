"""只解释保存的原 QMI decoder；不连接游戏、进程或角色存档。"""
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'mall')]
from emulate_empty_actor import CPU, OUTPUT, STREAM


def pack(fmt, *values):
    return struct.pack('>' + fmt, *values)


def entry(kind, group_type=1):
    if kind in (1, 2):
        if group_type == 1:
            values = [41, 42, 43, 44, 45]
            data = pack('IB5i', 1800, 1, *values)
            expected = [(0, 4, 1800), (4, 1, 1)] + [(5+i*4, 4, x) for i, x in enumerate(values)]
        else:
            values = list(range(21, 29))
            data = pack('IB8iBi', 1800, 2, *values, 0, 34)
            expected = [(0, 4, 1800), (4, 1, 2)] + [(5+i*4, 4, x) for i, x in enumerate(values)]
            expected += [(5+0x20, 1, 0), (5+0xae, 4, 34)]
    elif kind in (3, 4):
        data, expected = pack('I', 1800), [(0, 4, 1800)]
    elif 5 <= kind <= 10:
        data, expected = b'', []
    elif kind in (11, 16):
        data, expected = pack('iI', 2, 123456), [(0, 4, 2), (4, 4, 123456)]
    elif kind in (13, 17, 23, 24):
        data, expected = pack('iI', 9554049, 3), [(0, 4, 9554049), (4, 4, 3)]
    elif kind == 15:
        data, expected = pack('Bh', 2, -123), [(0, 1, 2), (1, 2, (-123)&0xffff)]
    elif kind == 19:
        data, expected = pack('HB', 1234, 2), [(0, 2, 1234), (2, 1, 2)]
    elif kind == 21:
        data, expected = pack('QI', 0x1000000012345, 44001), [(0, 8, 0x1000000012345), (8, 4, 44001)]
    elif kind == 29:
        data, expected = pack('Ii', 44001, 150), [(0, 4, 44001), (4, 4, 150)]
    else:
        value = 44001 if kind in (28, 30) else 123456
        data, expected = pack('I', value), [(0, 4, value)]
    return bytes([kind]) + data, expected


def decode(mid, rows, reason=0):
    prefix = pack('Ii', 44001, 0) + (pack('B', reason) if mid == 0x1b95 else b'')
    wire = prefix + pack('i', len(rows)) + b''.join(x[0] for x in rows)
    cpu = CPU(wire)
    cpu.reg['rdx'] = mid
    cpu.reg['r8'] = STREAM
    assert cpu.run(0x3a8c960) == (0, len(wire)), hex(mid)
    assert cpu.read(OUTPUT, 4) == 44001
    assert cpu.read(OUTPUT + 4, 4) == 0
    count_offset = 9 if mid == 0x1b95 else 8
    if mid == 0x1b95:
        assert cpu.read(OUTPUT + 8, 1) == reason
    assert cpu.read(OUTPUT + count_offset, 4) == len(rows)
    for i, (wire_row, expected) in enumerate(rows):
        base = OUTPUT + count_offset + 4 + i * 0xb8
        assert cpu.read(base, 1) == wire_row[0]
        for offset, size, value in expected:
            assert cpu.read(base + 1 + offset, size) == value, (hex(mid), wire_row[0], hex(offset))
    return cpu


def main():
    rows = [entry(k) for k in range(1, 33)]
    for mid in (0x1b6d, 0x1b81, 0x1b95):
        decode(mid, rows[:20])
        decode(mid, rows[20:])
        decode(mid, [entry(1, 2), entry(2, 2)])
    # 请求取消成功后，需要30号 journal使原consumer退出pending7并转未接取3。
    cpu = decode(0x1b95, [entry(30)], reason=0)
    assert any(target == '0x3a8b330' for _, target, *_ in cpu.calls)
    # 普通接取/提交响应原codec共享3a8a7c0；合法空明细不等于后端事务已完成。
    for mid in (0x1b6d, 0x1b81):
        cpu = decode(mid, [])
        assert any(target == '0x3a8a7c0' for _, target, *_ in cpu.calls)
    for count, error in ((-1, 0xfffffffa), (21, 0xfffffff9)):
        cpu = CPU(pack('i', count))
        assert cpu.run(0x3a885b0)[0] == error
    print('原QMI mux验证通过：接取/提交/取消三响应、32种journal逐字段、20条边界、两种group union及取消kind30；prestige为i16')


if __name__ == '__main__':
    main()
