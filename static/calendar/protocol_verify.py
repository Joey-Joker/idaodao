"""用保存的原生解码指令验证日历回复；不执行游戏，不连接存档。"""
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / 'mall')]
import calendar_protocol as p
from emulate_empty_actor import CPU, OUTPUT


def main():
    settings = [(1, 2, 3, 4, 5), (11, 12, 13, 14, 15)]
    dates = (26, 11, 11, 3, 20, 30)
    rows = [(1, 2, 3, 4, dates, dates, 0), (3, 0, 1, 1, dates, dates, 320),
            (4, 3, 4, 1, dates, dates, 1001)]
    for packet, decoder in (
        (p.build_info(rows), 0x3ab0090),
        (p.build_set_time(-1), 0x38f24d0),
        (p.build_time_notice(1, 3, 20, 30), 0x39d9cc0),
        (p.build_times([(1, 1, 3, 20, 30)]), 0x3ab0600),
        (p.build_settings(settings), 0x3ab0980),
        (p.build_settings(settings, setting=True), 0x3ab0bd0),
    ):
        cpu = CPU(packet[12:])
        assert cpu.run(decoder) == (0, len(packet) - 12), hex(decoder)
    packet = p.build_weekly([(101, 0), (102, 1)], [(1, 0), (2, 1)],
                           level_min=1, level_max=2, through_time=123,
                           active_limit=1800, updated=456, experience=77,
                           last_experience=66, request_time=789,
                           quests=[(1001, 2001)], alliance_claimed=2)
    cpu = CPU(packet[12:])
    assert cpu.run(0x3abb3e0) == (0, len(packet) - 12)
    assert cpu.read(OUTPUT, 4) == 2
    assert cpu.read(OUTPUT + 4, 4) == 101
    assert cpu.read(OUTPUT + 9, 4) == 102
    assert cpu.read(OUTPUT + 13, 1) == 1
    assert cpu.read(OUTPUT + 0x9c8, 4) == 2
    assert [cpu.read(OUTPUT + 0xdb4 + i * 4, 4) for i in range(8)] == [1, 2, 123, 1800, 456, 77, 66, 789]
    assert [cpu.read(OUTPUT + 0xdd4 + i * 4, 4) for i in range(3)] == [1, 1001, 2001]
    assert cpu.read(OUTPUT + 0xe18, 1) == 2
    packet = p.build_challenge_states([(1001, 1), (1002, 2)], [(2001, 1)])
    cpu = CPU(packet[12:])
    assert cpu.run(0x39575f0) == (0, len(packet) - 12)
    assert [cpu.read(OUTPUT + i * 4, 4) for i in range(5)] == [2, 1001, 1, 1002, 2]
    assert [cpu.read(OUTPUT + 0x3844 + i * 4, 4) for i in range(3)] == [1, 2001, 1]
    for mid, identity in ((p.WEEKLY_COMPLETE_RSP, 20021), (p.WEEKLY_REWARD_RSP, 2110)):
        for error in (0, -1):
            packet = p.build_weekly_result(mid, identity, error)
            cpu = CPU(packet[12:])
            assert cpu.run(0x38f3320) == (0, len(packet) - 12)
            assert cpu.read(OUTPUT, 4) == identity
            assert cpu.read(OUTPUT + 4, 4) == error & 0xffffffff
    actor = 281475032260659
    body = struct.pack('>i', len(settings)) + b''.join(struct.pack('>5i', *row) for row in settings)
    request = struct.pack('>IIIIQI', 28 + len(body), p.SET_SETTINGS_REQ, 0, 0, actor, p.SET_SETTINGS_REQ) + body
    assert p.decode_request(request, actor) == (p.SET_SETTINGS_REQ, tuple(settings))
    for wrong in (request[:-1], request + b'\0', request[:16] + struct.pack('>Q', actor + 1) + request[24:]):
        try:
            p.decode_request(wrong, actor)
        except ValueError:
            pass
        else:
            raise AssertionError('非法长度或身份被接受')
    print('活动日历：10种原生响应解码与每周目标/挑战状态/领取结果字段核对、提醒请求边界通过')


if __name__ == '__main__':
    main()
