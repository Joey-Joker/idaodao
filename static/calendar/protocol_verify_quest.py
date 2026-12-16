"""仅解释保存的原生任务 decoder，不连接游戏或角色存档。"""
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'mall')]
from emulate_empty_actor import CPU, OUTPUT


def main():
    for kind, data in ((0, b''), (1, struct.pack('>Q', 0x1000000012345)),
                       (2, struct.pack('>Bi', 1, 7)), (3, struct.pack('>I', 123)),
                       (4, b''), (5, b''), (6, b''), (7, struct.pack('>ii', 11, 22))):
        body = struct.pack('>IB', 44001, kind) + data
        cpu = CPU(body)
        assert cpu.run(0x3a8a680) == (0, len(body))
        assert cpu.read(OUTPUT, 4) == 44001
        assert cpu.read(OUTPUT + 4, 1) == kind
        body += struct.pack('>I', 0x1234)
        cpu = CPU(body)
        assert cpu.run(0x3a8b150) == (0, len(body))
        assert cpu.read(OUTPUT, 4) == 44001
        assert cpu.read(OUTPUT + 4, 1) == kind
        assert cpu.read(OUTPUT + 13, 4) == 0x1234
    # bNew_state=2 在这里只验证无损传输，不为其赋予“完成”的业务语义。
    body = (struct.pack('>i', 2) + struct.pack('>BIBiB', 1, 44001, 0, 10, 0)
            + struct.pack('>BIB', 2, 44001, 2))
    cpu = CPU(body)
    assert cpu.run(0x3a89e10) == (0, len(body))
    assert cpu.read(OUTPUT, 4) == 2
    first = OUTPUT + 4
    assert cpu.read(first, 1) == 1
    assert cpu.read(first + 1, 4) == 44001
    assert cpu.read(first + 5, 1) == 0
    assert cpu.read(first + 6, 4) == 10
    assert cpu.read(first + 10, 1) == 0
    second = first + 0x1e2
    assert cpu.read(second, 1) == 2
    assert cpu.read(second + 1, 4) == 44001
    assert cpu.read(second + 5, 1) == 2
    cpu = CPU(struct.pack('>iB', 119, 7))
    assert cpu.run(0x38f4dd0) == (0, 5)
    assert cpu.read(OUTPUT, 4) == 119
    assert cpu.read(OUTPUT + 4, 1) == 7
    print('原生任务：接取/提交8种entry、计数/状态通知逐字段及189F形状验证通过；未推断未知操作枚举')


if __name__ == '__main__':
    main()
