"""保存的原 Quest decoder 逐字段验证；不读取进程或角色存档。"""
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'mall')]
from emulate_empty_actor import CPU, OUTPUT


def pack(fmt, *values):
    return struct.pack('>' + fmt, *values)


def row(grt=b'', deco=b''):
    return (pack('4IBB8iB', 44001, 1800, 1760000000, 123, 0, 1,
                 *range(11, 19), int(bool(grt))) + grt
            + pack('ii', 150, int(bool(deco))) + deco
            + pack('QQ', 456789, 0x1000000012345))


def main():
    for kind, size in enumerate((16, 16, 4, 8, 8, 4, 13, 4, 4, 8)):
        wire = row(bytes([kind]) + bytes(size))
        cpu = CPU(wire)
        assert cpu.run(0x3a83fd0) == (0, len(wire)), ('grt', kind)
        assert cpu.read(OUTPUT + 0x32, 1) == 1
        assert cpu.read(OUTPUT + 0x33, 1) == kind
        assert cpu.read(OUTPUT + 0x118, 8) == 456789
    for kind, size in enumerate((4, 4, 4, 8, 8, 16)):
        wire = row(deco=bytes([kind]) + bytes(size))
        cpu = CPU(wire)
        assert cpu.run(0x3a83fd0) == (0, len(wire)), ('deco', kind)
        assert cpu.read(OUTPUT + 0xbf, 4) == 1
        assert cpu.read(OUTPUT + 0xc3, 1) == kind
        assert cpu.read(OUTPUT + 0x120, 8) == 0x1000000012345
    mask = bytearray(8192)
    mask[44000 // 8] |= 1 << (44000 % 8)
    group_mask = bytearray(256)
    group_mask[200 // 8] |= 1 << (200 % 8)
    # 两种真实 group union：type1=random（含type6 daily_menghui），type2=cycle。
    random_data = pack('8iB', *range(21, 29), 6)
    random_data += pack('Bi2IiIi', 1, 2, 31, 32, 1, 33, 150)
    random_data += pack('i', 34)
    random_group = pack('IBi2IiI', 1800, 1, 2, 44001, 44002, 1, 44000) + random_data
    cycle_group = pack('IBii5i', 1900, 2, 0, 0, 41, 42, 43, 44, 45)
    wire = (pack('QI', 0x1000000012345, 1760000123)
            + pack('i', 1) + row() + mask + group_mask
            + pack('B', 2) + random_group + cycle_group
            + pack('BIi', 1, 1800, 1760000999)
            + pack('iB2I', 1800, 2, 44001, 44002)
            + pack('BIB', 1, 1800, 2)
            + pack('BIi', 1, 44001, 1760000998)
            + pack('Bi', 1, 12345)
            + pack('BBiB', 1, 2, 1760000997, 3))
    cpu = CPU(wire)
    assert cpu.run(0x3ace3a0) == (0, len(wire))
    assert cpu.read(OUTPUT, 8) == 0x1000000012345
    assert cpu.read(OUTPUT + 8, 4) == 1760000123
    q = OUTPUT + 12
    assert cpu.read(q, 4) == 1
    r = q + 4
    for offset, size, value in ((0, 4, 44001), (4, 4, 1800), (8, 4, 1760000000),
                                (12, 4, 123), (16, 1, 0), (17, 1, 1),
                                (0xbb, 4, 150), (0x118, 8, 456789),
                                (0x120, 8, 0x1000000012345)):
        assert cpu.read(r + offset, size) == value, hex(offset)
    for i in range(8):
        assert cpu.read(r + 0x12 + i * 4, 4) == i + 11
    assert cpu.bytes(q + 0x73a4, 8192) == mask
    g = q + 0x93a4
    assert cpu.bytes(g, 256) == group_mask
    assert cpu.read(g + 0x100, 1) == 2
    first = g + 0x101
    assert cpu.read(first, 4) == 1800
    assert cpu.read(first + 4, 1) == 1
    assert cpu.read(first + 5, 4) == 2
    assert cpu.read(first + 9, 4) == 44001
    assert cpu.read(first + 0x49, 4) == 1
    assert cpu.read(first + 0x4d, 4) == 44000
    assert cpu.read(first + 0x8d, 4) == 21
    assert cpu.read(first + 0x8d + 0x20, 1) == 6
    assert cpu.read(first + 0x8d + 0xae, 4) == 34
    second = first + 0x13f
    assert cpu.read(second, 4) == 1900
    assert cpu.read(second + 4, 1) == 2
    assert [cpu.read(second + 0x8d + i * 4, 4) for i in range(5)] == list(range(41, 46))
    assert cpu.read(g + 0x3f4f, 1) == 1
    assert cpu.read(g + 0x3f50, 4) == 1800
    assert cpu.read(g + 0x3f54, 4) == 1760000999
    for offset, size, value in ((0xd484, 4, 1800), (0xd488, 1, 2),
            (0xd489, 4, 44001), (0xd48d, 4, 44002), (0xd499, 1, 1),
            (0xd49a, 4, 1800), (0xd49e, 1, 2), (0xd4ae, 1, 1),
            (0xd4af, 4, 44001), (0xd4b3, 4, 1760000998), (0xd68f, 1, 1),
            (0xd690, 4, 12345), (0xd694, 1, 1), (0xd695, 1, 2),
            (0xd696, 4, 1760000997), (0xd735, 1, 3)):
        assert cpu.read(q + offset, size) == value, hex(offset)
    empty = CPU(bytes(8480))
    assert empty.run(0x3ace3a0) == (0, 8480)
    print('Quest6C3完整非空快照逐字段通过：任务8计数、10种GRT、6种deco、两种分组、全部尾字段；空快照8480字节')


if __name__ == '__main__':
    main()
