"""时钟与兔的原角色演出和轮盘召唤。"""
from functools import lru_cache
import hashlib
import json

ROOT = 20201696
NPC = 20186151
OWNER_BUFF = 401858
NAME = '时钟与兔'
POLICY = 'original clock-rabbit performance and timed effects at confirmed self position'
NPC_TEMPLATE = dict(name='爱丽丝轮盘', level=90, hp=(1000, 1000), camp=14, nature=3)

# 原Logic依次为男性、女性、少女。角色演出时间和召唤时间各自保留。
VARIANTS = ((31000, 31000, 402101), (29200, 31000, 402101), (20000, 20000, 402109))


@lru_cache(maxsize=3)
def material(gender):
    from literal_skill_books import material as books

    row = books()['rows'][ROOT]
    graph = {key: row[key] for key in ('functions', 'selection', 'cdLength', 'behaviorID', 'costMP')}
    source = json.dumps(graph, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(source).hexdigest() != '0cafa68ba673643312abb4bb13574e0480263ecadd70052bb43e3f30605571ed':
        raise ValueError('Original clock-rabbit skill changed')
    owner_ms, lifetime, effect = VARIANTS[gender]
    # NPC原行1606013579..1606014619无出生脚本，持续Buff来自Respawn回调。
    template = dict(NPC_TEMPLATE, buffs=(effect,), permanent_buffs=(effect,))
    return dict(root=row, name=NAME, parents=(NPC,), children=(), lease_ms=lifetime, owner_ms=owner_ms,
                templates={NPC: template}, remove_birth_on_leave=True, policy=POLICY)
