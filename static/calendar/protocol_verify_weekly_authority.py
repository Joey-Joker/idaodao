"""离线解释原 IsDynamicBP getter；不读取进程、网络或角色存档。"""
from pathlib import Path
import json
import sys

STATIC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(STATIC.parent), str(STATIC / 'mall'), str(STATIC)]
import calendar_protocol
from emulate_empty_actor import CPU, OUTPUT


def original_is_dynamic(default, flag, listed):
    cpu = CPU(b'')
    goal_id = 20831
    manager = OUTPUT
    buckets, goal_node, row = OUTPUT + 0x2000, OUTPUT + 0x3000, OUTPUT + 0x4000
    quest_buckets, quest_node = OUTPUT + 0x5000, OUTPUT + 0x6000
    sentinel, quest_sentinel = OUTPUT + 0x7000, OUTPUT + 0x7100
    cpu.write(manager + 0x18, buckets, 8)
    cpu.write(manager + 0x20, 1, 4)
    cpu.write(buckets, goal_node, 8)
    cpu.write(buckets + 8, sentinel, 8)
    cpu.write(goal_node, goal_id, 4)
    cpu.write(goal_node + 8, row, 8)
    cpu.write(row, goal_id, 4)
    cpu.write(row + 8, int(default), 1)
    cpu.write(row + 0x70, flag, 4)
    cpu.write(manager + 0xf00, quest_buckets, 8)
    cpu.write(manager + 0xf08, 1, 4)
    cpu.write(quest_buckets, quest_node if listed else quest_sentinel, 8)
    cpu.write(quest_buckets + 8, quest_sentinel, 8)
    cpu.write(quest_node, goal_id, 4)
    cpu.write(quest_node + 4, 1803582, 4)
    cpu.reg['rcx'] = manager
    cpu.reg['rdx'] = goal_id
    start = 0x3012920
    while True:
        try:
            result, consumed = cpu.run(start)
            break
        except ValueError as error:
            # 原 decoder 解释器缺少无符号 div；只补本 getter 两条已核指令。
            known = {
                ('unknown', '0x3012938', 'div', 'r10', 0): ('r10', 0x301293b),
                ('unknown', '0x3012983', 'div', 'r8', 0): ('r8', 0x3012986),
            }
            if error.args[0] not in known:
                raise
            register, start = known[error.args[0]]
            quotient, remainder = divmod((cpu.get('rdx') << 64) | cpu.get('rax'), cpu.get(register))
            cpu.put('rax', quotient)
            cpu.put('rdx', remainder)
    assert consumed == 0
    return bool(result & 0xff)


def main():
    count = 0
    for default in (False, True):
        for flag in (0, 1):
            for listed in (False, True):
                actual = original_is_dynamic(default, flag, listed)
                assert actual == bool(flag and listed), (default, flag, listed, actual)
                count += 1
    print(f'PASS original 3012920: {count} combinations; IsWeeklyDefault does not bypass received quests map')
    catalog = json.loads((STATIC / 'calendar/resources_weekly_catalog.json').read_text(encoding='utf8'))
    defaults = sorted((row['iId'], row['iCommonReward']) for row in catalog['goals'].values() if row['IsWeeklyDefault'])
    assert defaults == [(20771, 1803102), (20811, 1803110), (20831, 1803582), (20841, 1803108)]
    packet = calendar_protocol.build_weekly([(identity, 0) for identity, _ in defaults], [],
        level_min=146, level_max=150, through_time=0, active_limit=1500,
        updated=1, experience=0, last_experience=0, request_time=2, quests=defaults)
    cpu = CPU(packet[12:])
    assert cpu.run(0x3abb3e0) == (0, len(packet) - 12)
    assert cpu.read(OUTPUT + 0xdd4, 4) == 4
    for index, (identity, reward) in enumerate(defaults):
        assert cpu.read(OUTPUT + 0xdd8 + index * 8, 4) == identity
        assert cpu.read(OUTPUT + 0xddc + index * 8, 4) == reward
    assert cpu.read(OUTPUT + 0xe18, 1) == 0
    print('PASS original 3ABB3E0: four configured default goal/reward pairs at DD4/DD8/E18')


if __name__ == '__main__':
    main()
