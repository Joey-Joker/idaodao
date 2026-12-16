"""解释保存的原生解码指令，核对周目标统计同步的字段与边界。"""
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / 'mall')]
from calendar_statistic_protocol import build_statistic_counter, weekly_statistic_packets
from emulate_empty_actor import CPU, OUTPUT


def main():
    snapshot = json.loads((HERE / 'protocol_statistic_snapshot2.json').read_text(encoding='utf8'))
    for stat, kind, parameter in ((7105, 326, 0), (7094, 340, 0), (7088, 348, 1)):
        row = snapshot['rows'][str(stat)]
        assert row['words'][:5] == [stat, 0, 0, kind, parameter]
    for statistic_id, value in ((4281, 0), (4281, 7), (4278, 3), (7500, 0xffffffff),
                                (7105, 7), (7094, 2), (7088, 800000)):
        packet = build_statistic_counter(statistic_id, value)
        assert int.from_bytes(packet[4:8], 'big') == 0x1d6c
        cpu = CPU(packet[12:])
        assert cpu.run(0x3bf5860) == (0, 12)
        assert [cpu.read(OUTPUT + i * 4, 4) for i in range(3)] == [statistic_id, 0, value]
    packets = weekly_statistic_packets({'4281': 2, '7088': 800000, '7094': 2, '7105': 7})
    assert len(packets) == 8
    assert [int.from_bytes(p[12:16], 'big') for p in packets] == [4278, 4281, 4282, 7088, 7093, 7094, 7105, 7500]
    assert [int.from_bytes(p[20:24], 'big') for p in packets] == [0, 2, 0, 800000, 0, 2, 7, 0]
    assert all(int.from_bytes(p[20:24], 'big') == 0 for p in weekly_statistic_packets({}))
    for stat, value in ((0, 0), (-1, 0), (4281, -1), (4281, 0x100000000), (True, 0), (4281, False)):
        try:
            build_statistic_counter(stat, value)
        except ValueError:
            pass
        else:
            raise AssertionError('非法统计边界被接受')
    print('1d6c 原生统计同步：字段、绝对计数、零值重置与边界核对通过')


if __name__ == '__main__':
    main()
