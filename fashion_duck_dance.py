"""鸭鸭舞音乐盒和临时动作所用的原召唤资源。"""
from functools import lru_cache
import hashlib
import json

ROOT = 20201592
ACTION = 20201632
OWNER_BUFF = 402008
NAME = '鸭鸭舞'
POLICY = 'original duck dance state and birth effects at confirmed self position'
SPELLS = frozenset((ROOT, ACTION))

# 原NPC XML记录1605998700..1606001152、1606001157..1606003602。
# 两条出生Buff都为0时限，原效果随召唤物存在。离线实体寿命按本动作秒数。
SOURCES = {
    ROOT: (20186123, '音乐盒', 401976, 300000,
           'a1f56bdacd5b9842bbe006abb69c450fa40c1e066e7ce2aa2e1f77bb0bd64260'),
    ACTION: (20186124, '鸭鸭', 401977, 45000,
             '52ac5e0b83668102155da1094d20ab2baf6d2da33fbaf2e195b7e7f6e93f5b68'),
}


@lru_cache(maxsize=2)
def material(spell):
    from literal_skill_books import material as books

    npc, name, birth, lifetime, digest = SOURCES[spell]
    row = books()['rows'][spell]
    graph = {key: row[key] for key in ('functions', 'selection', 'cdLength', 'behaviorID', 'costMP')}
    if hashlib.sha256(json.dumps(graph, sort_keys=True, separators=(',', ':')).encode()).hexdigest() != digest:
        raise ValueError('Original duck dance skill changed')
    template = dict(name=name, level=90, hp=(1000, 1000), camp=14, nature=3,
                    buffs=(birth,), permanent_buffs=(birth,))
    return dict(root=row, name=NAME, parents=(npc,), children=(), lease_ms=lifetime,
                templates={npc: template}, remove_birth_on_leave=True, policy=POLICY)
