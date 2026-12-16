"""痛快一醉的原篝火模板、常驻出生效果与限时火焰。"""
from functools import lru_cache
import hashlib
import json

ROOT = 20200743
NAME = '痛快一醉'
NPC = 20186039
HIDE_NAME = 400707
FIRE = 400815
LEASE_MS = 300000
POLICY = 'original campfire effects; local placement at confirmed self position'


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books

    root = books()['rows'][ROOT]
    graph = json.dumps({key: root[key] for key in ('functions', 'selection', 'cdLength', 'behaviorID', 'costMP')},
                       sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(graph).hexdigest() != '3a474ed97882eb3ffa1301667bc15fa948408a501407b8eafc7ef8f74701224a':
        raise ValueError('Original bonfire spell changed')
    template = dict(name='熊熊的篝火', level=90, hp=(1000, 1000), camp=14, nature=3,
                    buffs=(HIDE_NAME, FIRE), permanent_buffs=(HIDE_NAME,))
    return dict(root=root, name=NAME, parents=(NPC,), children=(), lease_ms=LEASE_MS,
                templates={NPC: template}, remove_birth_on_leave=True, policy=POLICY)
