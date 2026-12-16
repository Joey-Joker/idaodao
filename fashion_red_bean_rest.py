"""红豆相思的原暂离姿态与随姿态存续的粤曲大树。"""
from functools import lru_cache
import copy
import hashlib
import json
import math

ROOT = 20201217
POSE = 401285
TREE = 20186082
BIRTH = 401286
LEAVE = 20200814
NAME = '灵憩·红豆相思'
POLICY = 'original red-bean rest tree and pose; local relative placement and pose-bound lifetime'


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books

    row = books()['rows'][ROOT]
    raw = json.dumps(row, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(raw).hexdigest() != 'c479a7b7da983cadcddbf2e1e904f8d820f15250c71e6fc16e7cc99c42885093':
        raise ValueError('Original red-bean rest skill changed')
    recipes = tuple([arg['value'] for arg in frame['operations'][0]['arguments']]
                    for frame in row['functions']['LogicFunc']['frames'])
    # tablebin_decomp.bin 1605938876..1605939877，出生效果来自施放分支。
    template = dict(name='大树', level=90, hp=(1000, 1000), camp=14, nature=3,
                    buffs=(BIRTH,), permanent_buffs=(BIRTH,), owner_sources=(BIRTH,))
    return dict(root=row, name=NAME, parents=(TREE,), children=(), templates={TREE: template},
                recipes=recipes, lease_ms=None, remove_birth_on_leave=True, policy=POLICY)


def check(entry, row, state, context):
    frame, = row['functions']['PreCastFunc']['frames']
    if entry.condition(frame['conditions'], state, context):
        raise ValueError('original_cosmetic_PreCastFunc_blocked')


def placement(sample, direction, recipe):
    x, y, _, layer = sample['position']
    bearing = direction + math.radians(int(recipe[6]))
    distance = int(recipe[8])
    return dict(key='tree', x=round(x + distance * math.cos(bearing)),
                y=round(y + distance * math.sin(bearing)), layer=layer,
                direction=(direction + math.radians(int(recipe[10]))) % math.tau)


def activate(entry, state, serial, packets, row, recipe):
    from fashion_temporary_skills import changes

    before = copy.deepcopy(state)
    worker = copy.copy(entry)
    worker.state, worker.serial = state, serial
    respawns = []
    worker.operations(dict(row, literal_book_source=True), 'LogicFunc', state,
                      dict(literal_book_root=ROOT), packets, on_respawn=respawns.append)
    if respawns != [recipe] or worker.serial == serial:
        raise ValueError('Original red-bean rest pose or tree could not be installed')
    state['version'] += 1
    packets.extend(changes(entry, before, state))
    return worker.serial


def cleanup_finished(manager):
    group = manager.groups.get(ROOT)
    if group is None or group['scope'] != manager._scope():
        return []
    entry = manager.c.active[0].entry_skills
    owner, buff, serial = group['owned_buff']
    if entry is owner and entry.scope == group['scope'] and entry.state is not None:
        pose = entry.state['buffs'].get(str(entry.actor), {}).get(str(buff))
        if pose is not None and pose['serial'] == serial and pose['until'] > entry.clock():
            return []
    return manager.clear_group(ROOT)
