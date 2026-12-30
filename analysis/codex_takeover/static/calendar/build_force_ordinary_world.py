"""原地图点、原NPC定义与原菜单合并；显式动态点另由实际任务资格控制。"""
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
NPC = HERE.parent / 'npc'
sys.path.insert(0, str(NPC))
sys.path.insert(0, str(HERE.parents[1]))
from extract_npc_function_graph import build as graph
from force_ordinary_npcs import conditional_definition_allowed


def build():
    paths = [HERE / 'resources_force_npc_placement_catalog.json', HERE / 'resources_npc_metadata_catalog.json']
    placements, metadata = [json.loads(p.read_text('utf-8')) for p in paths]
    table_paths = [NPC / (name + '.json') for name in (
        'NpcFuncEntryTable', 'NpcFuncConfigTable', 'NpcFuncTreeCfgTable', 'NpcFuncCondTable', 'NpcFuncListTable')]
    paths += table_paths
    wanted = {point['npc_id'] for world in placements['maps'].values() for point in world['points']}
    bindings = graph(wanted, *[json.loads(p.read_text('utf-8')) for p in table_paths])
    worlds = {}
    for mid, world in placements['maps'].items():
        rows, definitions, functions = [], {}, {}
        for point in world['points']:
            tid = str(point['npc_id'])
            definition = metadata['definitions'][tid]
            if definition['type'] != 1 or not definition['selectable'] or not definition['avatar_id']:
                raise ValueError('普通势力NPC原定义不满足无条件可交互资源形状')
            if point['plane'] != 0 or bindings[tid]['over_protocol_function_limit']:
                raise ValueError('普通势力NPC原位面或菜单契约变化')
            task = {31120000: 207, 31120132: 226, 31120199: 241, 31120178: 236, 31120129: 224,
                    31120130: 225, 31120138: 250, 31120168: 257,
                    31120187: 239, 31120064: 218,
                    31120159: 229, 31120160: 230,
                    31120020: 209,
                    2430023: 121,
                    2430018: 116, 2430020: 119, 2430022: 122,
                    2430019: 115, 2430021: 118,
                    31120220: 231, 31120164: 231, 31120158: 232,
                    31120133: 227, 31120134: 227, 31120166: 258, 31120123: 222,
                    31120193: 265, 31120194: 265,
                    31120221: 256,
                    31120200: 263, 31120201: 263, 31120202: 263,
                    31120203: 263, 31120204: 263, 31120205: 263,
                    31120139: 252, 31120140: 252, 31120143: 252}.get(point['npc_id'], 0)
            if not task and (not point['auto_respawn'] or point['ignore_auto_respawn']):
                raise ValueError('普通势力常驻NPC缺少原自动生成条件')
            row = dict(instance_id=point['instance_id'], template_id=point['npc_id'], name=definition['name'],
                position=dict(x=point['x'], y=point['y'], z=None), heading=None,
                force_task=task, force_flock=point['flock_id'], original_placement=point['raw'])
            if point['npc_id'] == 31120133:
                row['force_hide_after_quest'] = 45231
                if not conditional_definition_allowed(row, definition):
                    raise ValueError('顾卿卿原子任务提交隐藏条件变化')
            elif definition['hide_condition']:
                raise ValueError('普通势力NPC出现未接通隐藏条件')
            rows.append(row)
            definitions[tid] = definition
            functions[tid] = bindings[tid]
        worlds[mid] = dict(manifest=dict(schema='tianya-local-world-npc-resource-load', version=1,
            map_id=int(mid), npcs=rows, definitions=definitions, excluded=[],
            height_policy='requires current native terrain query; original point Z not copied into wire height',
            heading_policy='unresolved; do not reinterpret original Direction'),
            functions=dict(map_id=int(mid), npcs=functions))
    return dict(schema='offline-original-force-npc-world-v1', worlds=worlds,
        sources={p.relative_to(HERE.parents[1]).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        activation_policy='offline: assigned main point; accepted task chooses one original point per child flock by actor+assignment-period SHA256; not recovered original server algorithm')


if __name__ == '__main__':
    path = HERE / 'resources_force_ordinary_world.json'
    path.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(path)
