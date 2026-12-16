"""当前所属会话的周目标显示验证；不发奖，不写角色存档。"""
from pathlib import Path
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import offline_prototype as owned
from gm_core import CommandBus
from calendar_protocol import build_weekly, build_challenge_states, WEEKLY_REQ


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True)
    parser.add_argument('--actor', required=True, type=int)
    args = parser.parse_args()
    record_path = owned.RUNS / (args.session + '.json')
    record = owned.load_record(record_path)
    if record['state'] != 'running' or record['token'] != args.session:
        raise ValueError('活动日历验证要求当前运行会话')
    handle = owned.owned_handle(record['game'])
    if not handle:
        raise ValueError('当前游戏身份已变化')
    owned.close(handle)
    if owned.sha(owned.EXE) != owned.EXPECTED_EXE:
        raise ValueError('活动日历客户端版本不符')
    if CommandBus(HERE.parents[1] / 'gm_commands.sqlite3').active_actor() != str(args.actor):
        raise ValueError('当前角色已变化')
    selected = None
    request_time = 0
    log = record_path.with_suffix('.server.jsonl')
    for line in log.read_text(encoding='utf8').splitlines():
        event = json.loads(line)
        if event.get('kind') == 'local_role_selected':
            selected = event
        if event.get('kind') == 'request' and event.get('mid') == WEEKLY_REQ:
            raw = bytes.fromhex(event['hex'])
            if int.from_bytes(raw[16:24], 'big') == args.actor:
                request_time = int.from_bytes(raw[28:32], 'big', signed=True)
    if selected is None or selected['actor'] != args.actor:
        raise ValueError('当前会话角色不符')
    roles = json.loads((HERE.parents[1] / 'offline_roles.json').read_text(encoding='utf8'))
    role = next(row for row in roles['roles'] if row['actor_id'] == args.actor)
    catalog = json.loads((HERE / 'resources_catalog.json').read_text(encoding='utf8'))
    goals = catalog['weekly_goals']
    levels = [row for row in catalog['weekly_level_rewards']
              if int(row['levelmin']) <= role['level'] <= int(row['levelmax'])]
    local = timezone(timedelta(hours=8))
    now = datetime.now(local)
    week = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    start = datetime(2022, 2, 28, tzinfo=local)
    through = (week - start).days // 7 + 1
    packets = [build_challenge_states([(int(row['iID']), 0) for row in goals],
                                       [(value, 0) for value in sorted({int(row['iGroupId']) for row in goals})]),
               build_weekly([(int(row['iID']), 0) for row in goals],
                            [(int(row['iID']), 0) for row in levels],
                            level_min=int(levels[0]['levelmin']), level_max=int(levels[0]['levelmax']), through_time=through,
                            active_limit=1000, updated=int(week.timestamp()), experience=0,
                            last_experience=0, request_time=request_time)]
    with log.with_suffix('.control.jsonl').open('ab') as stream:
        for packet in packets:
            stream.write((json.dumps(dict(action='send_native', connection_id=selected['connection_id'],
                                         inner_hex=packet.hex())) + '\n').encode())
        stream.flush()
        os.fsync(stream.fileno())
    print(f'已发送周目标显示验证：{len(goals)}项，{len(levels)}档；未发奖、未写角色存档')


if __name__ == '__main__':
    main()
