"""原Force任务分配/信息codec离线逐字段验证，不操作游戏。"""
from pathlib import Path
import struct
import sys
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'mall')]
from emulate_empty_actor import CPU, OUTPUT


def pack(fmt, *values):
    return struct.pack('>' + fmt, *values)


def main():
    ids = [201, 203, 205]
    expiries = [1760256000, 1760256001, 1760256002]
    body = pack('ii', 1760083200, len(ids)) + pack('3i', *ids) + pack('3i', *expiries)
    body += pack('i', 1760170000) + bytes([1, 2, 2, 1])
    cpu = CPU(body)
    assert cpu.run(0x3ab5310) == (0, len(body))
    assert len(body) == 16 + 8 * len(ids)
    for offset, size, value in ((0, 4, 1760083200), (4, 4, 3), (0x148, 4, 1760170000)):
        assert cpu.read(OUTPUT + offset, size) == value
    for i, value in enumerate(ids):
        assert cpu.read(OUTPUT + 8 + i * 4, 4) == value
        assert cpu.read(OUTPUT + 0xa8 + i * 4, 4) == expiries[i]
    assert cpu.bytes(OUTPUT + 0x14c, 4) == bytes([1, 2, 2, 1])
    # INFO_NTF与INFO_UPDATE经原mux共同选择3ab4cd0。附加summary不得省略。
    body = pack('B', 2) + pack('iBi', 1, 2, 1234) + pack('iBi', 3, 4, 5678)
    body += pack('iB2i', 1760083200, 2, 11021, 11147)
    summary = pack('BiB', 1, 1760000000, 2)
    summary += pack('iBi', 201, 1, 1760256000) + pack('iBi', 203, 2, 1760256001)
    summary += pack('iBBiBBiBBi', 1801, 1, 0, 44015, 2, 1, 44009, 3, 4, -1)
    body += summary
    cpu = CPU(body)
    assert cpu.run(0x3ab4cd0) == (0, len(body))
    for offset, size, value in ((0, 1, 2), (1, 4, 1), (5, 1, 2), (6, 4, 1234),
          (10, 4, 3), (14, 1, 4), (15, 4, 5678), (0x37, 4, 1760083200),
          (0x3b, 1, 2), (0x3c, 4, 11021), (0x40, 4, 11147)):
        assert cpu.read(OUTPUT + offset, size) == value, hex(offset)
    base = OUTPUT + 0xb4
    for offset, size, value in ((0, 1, 1), (1, 4, 1760000000), (5, 1, 2),
          (6, 4, 201), (10, 1, 1), (11, 4, 1760256000),
          (15, 4, 203), (19, 1, 2), (20, 4, 1760256001),
          (0x16e, 4, 1801), (0x172, 1, 1), (0x173, 1, 0),
          (0x174, 4, 44015), (0x178, 1, 2), (0x179, 1, 1),
          (0x17a, 4, 44009), (0x17e, 1, 3), (0x17f, 1, 4),
          (0x180, 4, 0xffffffff)):
        assert cpu.read(base + offset, size) == value, hex(offset)
    assert CPU(bytes(16)).run(0x3ab5310) == (0, 16)
    assert CPU(bytes(34)).run(0x3ab4cd0) == (0, 34)
    for count, error in ((-1, 0xfffffffa), (41, 0xfffffff9)):
        c = CPU(pack('ii', 0, count))
        assert c.run(0x3ab5310)[0] == error
    c = CPU(bytes([7]))
    assert c.run(0x3ab4cd0)[0] == 0xfffffff9
    # complete_event<=30，非40；Usual_force_task<=40。
    c = CPU(pack('BiB', 0, 0, 31))
    assert c.run(0x3ab4cd0)[0] == 0xfffffff9
    print('Force189C/189D/189E原codec通过：分离ID/expiry数组、固定2x2联盟、信息与完整summary逐字段、40/6/30边界')


if __name__ == '__main__':
    main()
