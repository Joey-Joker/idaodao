"""薛无眉原保护回调的独立草稿，全部持久状态由XueWumei同Store提交。"""
from functools import lru_cache
from pathlib import Path
import json
import math

from native_dungeon_units import target, position as npc_position


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/juezhi_xuewumei_protection.json').read_bytes())


def initial(at_ms):
    return dict(ready_at=at_ms / 1000, stacks=0, until=0., spawned=False, hole=None)


def covered(p2, at):
    value = p2.saved['protection']
    return value['stacks'] > 0 and at < value['until']


def ground_point(p2, placements):
    yue = next(row for row in placements if int(row['NPCID']) == 20252413)
    x, y = int(yue['PosX']), int(yue['PosY'])
    boss = p2.m.boss['spawn_physical']
    angle = math.atan2(boss[1] - y, boss[0] - x)
    radius = resources()['local']['offset_cm']
    return dict(key='protection:hole', x=round(x + radius * math.cos(angle)),
                y=round(y + radius * math.sin(angle)), layer=p2.m.boss['wire'][3])


def spawn(p2):
    m = p2.m
    now = m.at_ms()
    nodes = []

    def change(draft):
        value = draft.travel['instance']['xuewumei']['p2']
        point = value['ground']['protection:hole']
        node = m.prepare_node(draft, template=20252405, physical=tuple(point['physical']),
            wire=tuple(point['wire']), label='保护能量法阵:' + str(value['cycle']),
            attributes=resources()['npc']['attributes'])
        nodes.append(node)
        value['actors'].append(node['actor'])
        active_ms = now + resources()['local']['warning_ms']
        value['protection'].update(spawned=True, hole=dict(actor=node['actor'], status='active',
            born_ms=now, active_ms=active_ms, next_ms=active_ms,
            until_ms=active_ms + resources()['original']['binding_window_ms']))

    def install():
        return m.install_node(nodes[0]) + p2.r._notice('从越九九处领取保护能量，接近法阵可消耗一层破阵。')

    return m.marker('p2_protection_spawn', change, install)


def retire(p2, draft, status):
    state = draft.travel['instance']['xuewumei']
    value = state['p2']
    hole = value['protection']['hole']
    p2.m.retire_nodes(draft, [hole['actor']])
    value['actors'].remove(hole['actor'])
    hole['status'] = status
    if state['control'] is not None and state['control']['source'] == hole['actor']:
        state['control'] = None


def close(p2, draft):
    value = draft.travel['instance']['xuewumei']['p2']['protection']
    if value['hole'] is not None and value['hole']['status'] == 'active':
        retire(p2, draft, 'cancelled')
    value.update(stacks=0, until=0.)


def deadlines(p2):
    hole = p2.saved['protection']['hole']
    if hole is None or hole['status'] != 'active':
        return []
    # 原来袭期限先结算，同刻法阵到期先于接触。领取仍在所有已到期事件之后。
    return [(hole['until_ms'], 3, 'p2_protection_end', hole['actor']),
            (hole['next_ms'], 4, 'p2_blackhole', hole['actor'])]


def tick(p2, kind):
    m, r = p2.m, p2.r
    if kind == 'p2_protection_end':
        return m.marker(kind, lambda draft: retire(p2, draft, 'expired'))
    sample = r._sample()
    if sample is None:
        return []
    at = r.clock()
    hole = p2.saved['protection']['hole']
    # 延迟poll直接按实际捕获时刻判有效，避免历史due让过期法阵重新命中。
    if at >= hole['until_ms'] / 1000:
        return m.marker('p2_protection_end', lambda draft: retire(p2, draft, 'expired'))
    node = target(r, hole['actor'])
    origin = npc_position(node, at)[0]
    point = sample[0]
    original = resources()['original']
    inside = (point[3] == origin[3] and math.dist(point[:2], origin[:2]) <= original['radius_cm']
              and abs(point[2] - origin[2]) <= original['height_cm'])
    if not inside:
        next_ms = m.at_ms(at) + resources()['local']['scan_ms']
        return m.marker('p2_protection_scan', lambda draft:
            draft.travel['instance']['xuewumei']['p2']['protection']['hole'].update(next_ms=next_ms))
    return m.issue_hit(kind='p2_blackhole', channel='p2', skill_id=235832, ordinary_skill=235832,
        key=str(node['actor']), source=node, position=point, origin=origin,
        direction=0., connected=True, at=at)


def command(p2, command, point):
    m, r = p2.m, p2.r
    at = r.clock()
    value = p2.saved['protection']
    original = resources()['original']
    allowed = (p2.saved['mode'] == 'collect' and p2.saved['cycle'] == p2.command_cycle
               and at >= value['ready_at']
               and p2.near(point, target(r, p2.saved['yue']),
                           original['grant_radius_cm'], original['grant_height_cm']))
    if not allowed:
        p2.finish_command(command, 'rejected', '请靠近越九九，等待保护能量补充。')
        p2.command = p2.command_cycle = None
        return []

    def change(draft):
        shield = draft.travel['instance']['xuewumei']['p2']['protection']
        shield.update(stacks=original['stacks'], until=at + original['duration_ms'] / 1000,
                      ready_at=at + resources()['local']['grant_interval_ms'] / 1000)

    def install():
        p2.finish_command(command, 'executed', '已领取5层保护能量，持续10秒。')
        p2.command = p2.command_cycle = None
        r.emit('xuewumei_protection_granted', actor=r.mall.actor, at=at,
               until=m.saved['p2']['protection']['until'], command_id=command['command_id'])
        return r._notice('已领取5层保护能量，接触法阵消耗1层。')

    return m.marker('p2_protection_grant:' + command['command_id'], change, install)


def operation(p2, point, active):
    value = p2.saved['protection']
    original = resources()['original']
    enabled = (active and p2.r.clock() >= value['ready_at']
               and p2.near(point, target(p2.r, p2.saved['yue']),
                           original['grant_radius_cm'], original['grant_height_cm']))
    return dict(id='xue_protect', label='领取保护能量', enabled=bool(enabled))


def prepare_hit(p2, draft, hit):
    value = draft.travel['instance']['xuewumei']['p2']['protection']
    if covered(p2, hit.at):
        value['stacks'] -= 1
        retire(p2, draft, 'broken')
    else:
        value['hole']['next_ms'] = p2.m.at_ms(hit.at) + resources()['local']['scan_ms']


def source_record_valid(p2, proposal, committed):
    hole = p2.saved['protection']['hole']
    return (hole is not None and hole['actor'] == proposal.source_actor
            and proposal.skill_id == 235832
            and hole['active_ms'] / 1000 <= proposal.at < hole['until_ms'] / 1000
            and hole['status'] in (('active', 'broken', 'cancelled') if committed else ('active',)))
