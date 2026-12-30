"""离线解释保存的原 0F3D 解码器；不访问游戏进程。"""
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'mall'), str(HERE.parent)]
from emulate_empty_actor import CPU, OUTPUT
from skills.native_names import lookup


def body(history):
    return (struct.pack('>5iIBi', 701, 502, 303, 204, 105, 1731391200, 5, len(history))
            + b''.join(struct.pack('>ii', *row) for row in history)
            + struct.pack('>iBiii', 20261113, 3, 109, 1731391300, 1731391400))


def verify(history, mux):
    wire = body(history)
    cpu = CPU(struct.pack('>I', 0xF3D) + wire if mux else wire)
    assert cpu.run(0x3C3C6F0 if mux else 0x3ADFE70) == (0, len(wire) + (4 if mux else 0))
    base = OUTPUT + (4 if mux else 0)
    expected = {0: (701, 4), 4: (502, 4), 8: (303, 4), 12: (204, 4),
                16: (105, 4), 20: (1731391200, 4), 24: (5, 1),
                25: (len(history), 4), 0x9D: (20261113, 4),
                0xA1: (3, 1), 0xA2: (109, 4), 0xA6: (1731391300, 4),
                0xAA: (1731391400, 4)}
    for offset, (value, size) in expected.items():
        assert cpu.read(base + offset, size) == value, (hex(offset), value)
    for index, row in enumerate(history):
        for field, value in enumerate(row):
            assert cpu.read(base + 0x1D + index * 8 + field * 4, 4) == value
    if mux:
        assert any(call[1] == '0x3adfe70' for call in cpu.calls)


def main():
    assert lookup(0xF3D) == 'SCENE_MSGID_ACTOR_ACTIVE_SYNC'
    for rows in ([], [(20261111, 501), (20261112, 502)],
                 [(20261100 + i, 400 + i) for i in range(16)]):
        verify(rows, False)
        verify(rows, True)
    for count, result in ((-1, 0xFFFFFFFA), (17, 0xFFFFFFF9)):
        wire = body([])
        wire = wire[:25] + struct.pack('>i', count) + wire[29:]
        cpu = CPU(wire)
        assert cpu.run(0x3ADFE70)[0] == result
    cpu = CPU(body([])[:-1])
    assert cpu.run(0x3ADFE70)[0] != 0
    print('原 0F3D 解码器通过：空/两条/16 条历史的 direct+mux，逐字段、越界与截断。')


if __name__ == '__main__':
    main()
