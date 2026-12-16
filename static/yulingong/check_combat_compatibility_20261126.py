"""只读检查羽林宫目录怪物能否进入现有战斗属性适配器。"""
import json
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from native_dungeon_damage import npc_from_content
from native_dungeon_runtime import actor_id
from native_yulingong import battle_rows
from yulingong_catalog import resources, scene

catalog = resources()
templates = {}
nodes = 0
for route, slots in catalog['level_nodes'].items():
    for node_id in slots:
        if not node_id:
            continue
        node = catalog['node_catalog'][str(node_id)]
        target = scene(int(route), node['PlaneId'])
        if target is None or target['node_id'] != int(node_id):
            continue
        context = dict(id=123, map_id=target['activity_map_id'],
                       plane_id=target['plane_id'], dead=[],
                       yulingong=dict(level=int(route), node_id=int(node_id), wave=0))
        nodes += 1
        for row in battle_rows(context):
            templates.setdefault(row['template_id'], row)

failures = []
for template, row in templates.items():
    try:
        npc_from_content(row, actor_id(123, row['boss_id']), position=(0, 0, 0, 0))
    except (ValueError, TypeError, KeyError) as error:
        failures.append(dict(template=template, name=row['name'], error=str(error)))

print(json.dumps(dict(nodes=nodes, templates=len(templates), failures=failures),
                 ensure_ascii=False, indent=2))
raise SystemExit(bool(failures))
