"""普通势力NPC原点；动态点按实际任务隔离，原群选点算法采用明示本地策略。"""
from functools import lru_cache
import hashlib
import json
from pathlib import Path

from force_ordinary_state import is_committed


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).resolve().parent / 'static/calendar/resources_force_ordinary_world.json').read_text('utf-8'))


def merge_world_catalog(existing):
    from static.dungeons.build_all_entry_world import merge_world_catalog as merge
    extra = {int(mid): (world['manifest'], world['functions']) for mid, world in resources()['worlds'].items()}
    return merge(existing, extra)


def conditional_definition_allowed(point, definition):
    return (point.get('force_task') == 227 and point['template_id'] == 31120133
            and point.get('force_hide_after_quest') == 45231
            and definition['hide_condition'] == 'return qs.IsQuestCommitted(45231)')


def visible(point, state, actor, now):
    key = str(point['force_task'])
    assignment = state.force_calendar['tasks'].get(key)
    if assignment is None or assignment['expires'] <= now:
        return False
    if point.get('force_hide_after_quest') and is_committed(state, key, point['force_hide_after_quest']):
        return False
    flock = point['force_flock']
    if not flock:
        return True
    held = state.force_ordinary['accepted'].get(key)
    if held is None or (held['period'], held['expires']) != (assignment['period'], assignment['expires']):
        return False
    world = resources()['worlds']['10011']['manifest']
    candidates = sorted(row['instance_id'] for row in world['npcs'] if row['force_task'] == int(key) and row['force_flock'] == flock)
    digest = hashlib.sha256(f'offline-force-npc:{actor}:{key}:{assignment["period"]}:{flock}'.encode('ascii')).digest()
    return point['instance_id'] == candidates[int.from_bytes(digest, 'big') % len(candidates)]
