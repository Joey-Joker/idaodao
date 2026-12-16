"""啾啾乐的猫猫鬼召唤资源。"""
from functools import lru_cache
import hashlib
import json
import math

ROOT=20201850
NAME='啾啾乐'
NPC=20186162
EFFECT=402319
POLICY='original cat ghost summon with terrain-checked relative placement'


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books

    root=books()['rows'][ROOT]
    raw=json.dumps(root,sort_keys=True,separators=(',',':')).encode()
    if hashlib.sha256(raw).hexdigest()!='c20e50de207bf2ad82a15a5dd31937024a970971be965a3642ec6bb85a2cbd0d':
        raise ValueError('Original Jiujiule spell changed')
    template=dict(name='猫猫鬼',level=90,hp=(1000,1000),camp=14,nature=3,
                  buffs=(EFFECT,),permanent_buffs=(EFFECT,))
    return dict(root=root,name=NAME,parents=(NPC,),children=(),lease_ms=300000,
                templates={NPC:template},remove_birth_on_leave=True,policy=POLICY)


def landing(x,y,direction,layer):
    # 原配方180度偏移、100距离，沿用自身召唤的相对落点算法。
    return dict(key='cat-ghost',x=round(x-100*math.cos(direction)),
                y=round(y-100*math.sin(direction)),layer=layer,direction=0.)
