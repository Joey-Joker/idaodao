"""Source-backed route and scene data for the local 羽林宫 runtime."""
import json
from functools import cache
from pathlib import Path


# 四角小统领来自原营地 UI，最高难度大统领沿用原赛季表的节点。
COMMANDER_ACHIEVEMENT_NODES = {
    42001104: 8,
    42001105: 12,
    42001106: 20,
    42001107: 16,
    42001108: 21,
    42001110: 113,
    42001111: 117,
    42001112: 125,
    42001113: 121,
    42001126: 3410,
}


@cache
def resources():
    return json.loads((Path(__file__).parent / 'static/yulingong/runtime.json').read_text('utf8'))


def scene(route_id, plane_id):
    return resources()['maps'].get(str(route_id), {}).get(str(plane_id))


def wood_event(plane_id):
    return resources()['wood_events'].get(str(plane_id))


def is_outpost(node_id):
    node = resources()['node_catalog'].get(str(node_id))
    return bool(node and node['strImg'] == 'YLG_JuDian' and wood_event(node['PlaneId']) is None)


def route_level(route_id):
    return resources()['route_levels'].get(str(route_id))


def master_node_ids(level):
    catalog = resources()
    return [next(node_id for node_id in reversed(catalog['level_nodes'][route_id]) if node_id)
            for route_id, route_ordinal in catalog['route_levels'].items()
            if route_ordinal == level]


def node_at(route_id, camp_pos, node_pos):
    slots = resources()['level_nodes'].get(str(route_id))
    if (slots is None or type(camp_pos) is not int or type(node_pos) is not int
            or not 1 <= camp_pos <= 6 or not 1 <= node_pos <= 5):
        return None
    index = (camp_pos - 1) * 5 + node_pos - 1
    if not 0 <= index < len(slots) or not slots[index]:
        return None
    return resources()['node_catalog'][str(slots[index])]


def campaign_nodes(route_id):
    slots = resources()['level_nodes'][str(route_id)]
    nodes = [node for node in slots if node]
    leaders = [next(node for node in reversed(slots[camp * 5:camp * 5 + 5]) if node)
               for camp in range(5)]
    return nodes, nodes[-1], leaders


def challenge_node(level, camp_pos, node_pos, cleared_nodes, *, round_nodes=None):
    node = node_at(level, camp_pos, node_pos)
    if node is None:
        return None
    target = scene(level, node['PlaneId'])
    if target is None or target['node_id'] != int(node['Id']):
        return None
    ordinal = route_level(level)
    if ordinal > 1 and not any(node_id in cleared_nodes for node_id in master_node_ids(ordinal - 1)):
        return None
    current_nodes = cleared_nodes if round_nodes is None else round_nodes
    if node['Locked'] == '1':
        if camp_pos == 6 and node_pos == 5:
            _, _, required = campaign_nodes(level)
            if any(node_id not in current_nodes for node_id in required):
                return None
        else:
            previous = node_at(level, camp_pos, node_pos - 1) if node_pos > 1 else None
            if previous is None or int(previous['Id']) not in current_nodes:
                return None
    return node, target


def node_status(route_id, camp_pos, node_pos, cleared_nodes, *, round_nodes=None):
    # 原 UI iLockedState=1、iUndergoingState=2、iAchievedState=3。
    node = node_at(route_id, camp_pos, node_pos)
    if node is None:
        return 0
    current_nodes = cleared_nodes if round_nodes is None else round_nodes
    if int(node['Id']) in current_nodes:
        return 3
    return 2 if challenge_node(route_id, camp_pos, node_pos, cleared_nodes,
                               round_nodes=round_nodes) else 1
