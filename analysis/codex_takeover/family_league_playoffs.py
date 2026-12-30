"""天地风云天阶赛的分组与原生 260A 榜单。"""
import struct

from build_create_role_probe import cs
from family_league import LOCAL_WORLD
from skill_protocol import response


SYNC = 0x260a
QUALIFIER_ZONE, QUALIFIER_STAGES = 1, 6


def groups_from(last_draw):
    seeds = sorted((row for group in last_draw
                    if group['zone'] == QUALIFIER_ZONE and group['stage'] < QUALIFIER_STAGES
                    for row in group['guilds']), key=lambda row: (-row['top_power'], row['id']))
    return tuple(group for index in range(2) if (group := tuple(seeds[index::2])))


def fixtures(guilds, leg):
    """FamilyTourmentPlayoffMatchTable 的循环配对，空位只用于奇数队轮空。"""
    slots = [row['id'] for row in guilds]
    slots += [0] * (len(slots) % 2)
    moving = len(slots) - 1
    if leg >= moving:
        return ()
    half = len(slots) // 2
    anchor = leg * half % moving
    head = (slots[anchor], slots[-1])
    return (head[::-1] if leg % 2 and head[1] else head,
            *((slots[(anchor + i) % moving], slots[(anchor - i) % moving]) for i in range(1, half)))


def build_sync(groups, group_weeks, table, *, qualified, week_index, week, zone=QUALIFIER_ZONE):
    body = struct.pack('>ii', 0, len(groups))
    for guilds, weeks in zip(groups, group_weeks, strict=True):
        ranked = sorted(guilds, key=lambda row: (-table[row['id']][0], -table[row['id']][1]))
        body += struct.pack('>i', len(ranked))
        for row in ranked:
            body += struct.pack('>iQ', LOCAL_WORLD, row['id']) + cs(row['name'].encode('utf-8'))
            body += struct.pack('>i', row['logo']) + cs(row['word'].encode('utf-8'))
            body += struct.pack('>ii', *table[row['id']][:2])
        body += struct.pack('>i', len(weeks))
        for index, start, rounds in weeks:
            body += struct.pack('>iii', index, start, len(rounds))
            for matches in rounds:
                body += struct.pack('>i', len(matches))
                body += b''.join(struct.pack('>QQi', *row[:3]) for row in matches)
    body += struct.pack('>BiiB', qualified, week_index, week, zone)
    return response(SYNC, body)
