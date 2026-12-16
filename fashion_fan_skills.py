"""扇舞原动作书的四段特殊引导与自产1003限制。"""
from functools import lru_cache
import hashlib
import json
import struct

ROOT = 20162003
STAGES = (20162004, 20162005, 20162006, 20162007)
LOCK = 1003


@lru_cache(maxsize=1)
def holds():
    from literal_skill_books import material

    rows = material()['rows']
    fields = ('raw_hex', 'selection', 'functions', 'subSkills', 'behaviorID', 'cdLength')
    closure = {str(sid): {key: rows[sid][key] for key in fields} for sid in (ROOT, *STAGES)}
    graph = json.dumps(closure, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(graph).hexdigest() != 'dd3710d07c31b057aa8fd076f29b0a4bb256fea14506cb9d44ed3678dd755d2a':
        raise ValueError('Original fan dance channel changed')
    # 本地按原 CastGroupParam 毫秒调度，前三段与原10秒移动轨迹一致。
    return {sid: struct.unpack_from('<f', bytes.fromhex(rows[sid]['raw_hex']), 0xa0)[0] / 1000 for sid in STAGES}


def lock_definition(row):
    graph = json.dumps(row['functions'], sort_keys=True, separators=(',', ':')).encode()
    return (row['id'] == row['group'] == LOCK and row['param'] == row['behavior'] == 0
            and hashlib.sha256(graph).hexdigest() == '3a448b792a8e811d309489ec51f4d1f83aa1cdff85f7bbf55c330d4b8682c131')


def lock_active(controller):
    row = controller.state['buffs'].get(str(controller.actor), {}).get(str(LOCK))
    return (row is not None and row['source'] == controller.actor and row['until'] > controller.clock()
            and row.get('literal_book_anchor') == ROOT and row.get('literal_book_source') in STAGES)


def phase_committed(controller, phase):
    # 重试后从实际播放时刻计算下一段，避免缩短客户端原移动段。
    pending = controller.pending
    if (pending and phase['root'] == ROOT and not phase['last']
            and pending['plan']['generation'] == phase['generation']):
        pending['next_at'] = controller.clock() + holds()[phase['skill']]
