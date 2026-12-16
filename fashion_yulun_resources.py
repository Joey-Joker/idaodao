"""玉轮的原技能、玉兔模板与角色演出状态。"""
from functools import lru_cache
import hashlib
import json

ROOT = 20182846
NAME = '玉轮'
BUFF = 20716
VARIANTS = ((20186021, 35000), (20186022, 50000), (20186023, 50000))
POLICY = 'original performance and role status; local forward placement and matched lifetime'
FORWARD_OFFSET = 30


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books

    root = books()['rows'][ROOT]
    graph = json.dumps({key: root[key] for key in ('functions', 'selection', 'cdLength', 'behaviorID', 'costMP')},
                       sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(graph).hexdigest() != '4ab7fcf36f799042c9f90a165f9bb5f92e5d454ffc315059c15a10d9f3f55b17':
        raise ValueError('Original Yulun spell changed')
    template = dict(name='玉兔', level=100, hp=(1000, 1000), camp=14, nature=3, buffs=())
    parents = tuple(npc for npc, _ in VARIANTS)
    return dict(root=root, name=NAME, parents=parents, children=(), templates=dict.fromkeys(parents, template),
                remove_birth_on_leave=False, policy=POLICY)
