"""折云的原主体和四只纸飞鹤。"""
from functools import lru_cache
import hashlib
import json
import math

from fashion_skill_protocol import build_skill_change

ROOT = 20201205
NAME = '折云'
RHINO = 20201211
RHINO_NAME = '折犀'
SCENE_NPC = 20186071
CRANE_NPC = 20186073
HIDE_NAME = 400707
SCENE_BUFF = 401281
PLACEMENT_BUFF = 401282
COUNT_BUFF = 401283
MAX_PROPS = 10
GCD_MS = 1000
LEASE_MS = 300000
POLICY = 'original folding scene and props, with local placement and scene lifetime'
CRANE_RADIUS = 150
PROPS = {
    20201206: (20186072, '纸灵犀', '531651ff4e5f3a7bd17ad7508e2b2818b0eb069dd5490110b31a9bb70ea2535f'),
    20201208: (20186074, '纸豹豹', '87cc836590f94bb7ada6e44fb1a42f959ac84668e81fac903c6e5448be2c69c1'),
    20201209: (20186075, '纸兔兔', 'cf2be7a4fce03ece72d000b8ab7ec1d518391326bd32697511e993d45dfc8a17'),
    20201210: (20186076, '纸小鹿', '896ae36514b469dcf9ee79cf9345e299334fb203dc0b7fd312bf2ca62d21d30b'),
}

# Branch skill, original NPC, forward distance and size of the inclusive roll bucket.
RHINO_BRANCHES = {
    20201206: (20201212, 20186077, 150, 26),
    20201208: (20201213, 20186079, 150, 25),
    20201209: (20201214, 20186080, 50, 25),
    20201210: (20201215, 20186081, 150, 25),
}
RHINO_CHECKS = frozenset(row[0] for row in RHINO_BRANCHES.values())


def owned_props(learned):
    return tuple(skill for skill in PROPS if skill in learned)


@lru_cache(maxsize=1)
def rhino_material():
    from literal_skill_books import material as books

    expected = {
        RHINO: '0c7072f2a524c9cc2f9c341a8a395b255eadb777e04fffa182aaeb8e3c642472',
        20201216: '8b12057db30ac7262abfa2bbf9e8be9140c6007f140263c9e14c61c761186edf',
        20201212: 'c73cec3923f95be2bf73ec765909a6221f1f09dc2cccfbe6e324d5f4bfd4e5bc',
        20201213: '1ad16ff140bdfc8f23afad3a3e4d46e71856a66b0fc5f1542c080ac8d94491d2',
        20201214: '79fec5078e05c3531a7b3fbc3f3a6ccc81c36033c53bfa1bb6e23cc3d74dc7cf',
        20201215: 'c5fdbd65d0e7f3a2a8d2e0fe4fbbdbf55c3bac461cd8f9ff07b35c62190f472c',
    }
    rows = books()['rows']
    for skill, digest in expected.items():
        row = rows[skill]
        graph = {key:row[key] for key in ('functions', 'selection', 'cdLength', 'behaviorID', 'costMP')}
        if hashlib.sha256(json.dumps(graph,sort_keys=True,separators=(',', ':')).encode()).hexdigest() != digest:
            raise ValueError('Original Fold Rhinoceros spell changed')
    templates = {
        branch[1]:dict(name=PROPS[skill][1],level=90,hp=(1000,1000),camp=14,nature=3,buffs=())
        for skill,branch in RHINO_BRANCHES.items()
    }
    return dict(root=rows[RHINO],name=RHINO_NAME,templates=templates,children=(),
                lease_ms=240000,remove_birth_on_leave=True,
                policy='Original learned-animal branches and lifetime; local front-facing placement')


def choose_rhino(learned, randbelow):
    available = [RHINO_BRANCHES[skill] for skill in owned_props(learned)]
    ticket = randbelow(sum(branch[3] for branch in available))
    for child, template, distance, weight in available:
        if ticket < weight:
            return child, template, distance
        ticket -= weight
    raise ValueError('Fold Rhinoceros random draw out of bounds')


@lru_cache(maxsize=5)
def material(spell=ROOT):
    from literal_skill_books import material as books

    root = books()['rows'][spell]
    expected = ('d0dfbb5b606ea8e0648791687945fe2d9c32707f25232f2b23d9db253cfbb33c'
                if spell == ROOT else PROPS[spell][2])
    graph = json.dumps({key: root[key] for key in ('functions', 'selection', 'cdLength', 'behaviorID', 'costMP')},
                       sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(graph).hexdigest() != expected:
        raise ValueError('Original Fold Cloud spell changed')
    common = dict(level=90, hp=(1000, 1000), camp=14, nature=3)
    if spell != ROOT:
        npc, name, _ = PROPS[spell]
        template = dict(common, name=name, buffs=(HIDE_NAME,), permanent_buffs=(HIDE_NAME,))
        return dict(root=root, name=name, parents=(npc,), children=(), lease_ms=LEASE_MS,
                    templates={npc: template}, remove_birth_on_leave=True, policy=POLICY)
    scene_buffs = (HIDE_NAME, SCENE_BUFF)
    templates = {
        SCENE_NPC: dict(common, name=NAME, buffs=scene_buffs, permanent_buffs=scene_buffs),
        CRANE_NPC: dict(common, name='纸飞鹤', buffs=(HIDE_NAME,), permanent_buffs=(HIDE_NAME,)),
    }
    return dict(root=root, name=NAME, parents=(SCENE_NPC,), children=(CRANE_NPC,) * 4,
                lease_ms=LEASE_MS, templates=templates, remove_birth_on_leave=True, policy=POLICY)


def points(x, y, heading, layer):
    # 原相对位置参数的类型尚未恢复。本地站位取圆柱180内的四处地面。
    places = [dict(key='scene', x=x, y=y, layer=layer, direction=heading)]
    for index in range(4):
        angle = heading + index * math.pi / 2
        places.append(dict(key=f'crane{index}', x=round(x + CRANE_RADIUS * math.cos(angle)),
                           y=round(y + CRANE_RADIUS * math.sin(angle)), layer=layer,
                           direction=angle + math.pi))
    return places


def panel(skills, *, forget):
    return [build_skill_change(spell, forget=forget, source_type=1) for spell in skills]


def placed_props(group):
    scene = material(ROOT)
    return len(group['actors']) - len(scene['parents']) - len(scene['children'])
