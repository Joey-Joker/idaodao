"""掠夺战守将模板及离线增援顺序。"""
from fractions import Fraction
from functools import cache
from math import radians


SAVE_VERSION = 210
POINT_BASE = 8200000
DEFEATED_NOTICE = 12786
WAVES = ((10124733, (12963,)), (10124733, (12930,)), (10124734, (12934,)),
         (10124735, (12958,)), (10124605, (12939,)))


@cache
def point_definitions():
    from family_manor_guards import LEVEL, rules

    source = rules()
    definitions = {}
    for index, (npc, _) in enumerate(WAVES):
        row = source['raid']['templates'][str(npc)]
        base = source['base_attributes'][str(LEVEL)] if row['base'] == 7 else source['raid']['commander_base']
        modifiers = row['modifiers']
        rates = ('fHitRate', 'fDodgeRate')
        attrs = {field: int(value*Fraction(modifiers.get(field, '1')))
                 for field, value in base.items() if field not in rates}
        attrs.update({field: base[field] + float(modifiers.get(field, 0)) for field in rates})
        # 本地人数较少，按原120人上限缩放堂主，香主按其十分之一缩放。
        divisor = 120 if row['base'] == 29 else 12
        for field in ('nMAX_HP', 'nINIT_HP', 'nMAX_DINGLI', 'nINIT_DINGLI'):
            attrs[field] = max(1, attrs[field] // divisor)
        attrs.update(dwNpcID=npc, nTmplID=0, nLevel=LEVEL, nExperience=0, iAvatarID=row['avatar'])
        point = str(POINT_BASE+index)
        definitions[point] = dict(name=row['name'], camp=10, nature=2, level=LEVEL,
                                  hp=attrs['nMAX_HP'], attributes=attrs, native_verified=True, spawn_allowed=True,
                                  original_definition=dict(attributes=attrs, attribute_template=row['base']))
    return definitions


def scene(site):
    from family_manor_guards import rules

    # 离线增援集中在该据点首个守卫坐标，沿用现场高度和朝向。
    x, y, z, layer, heading = rules()['sites'][str(site)]['points']['0'][0]
    definitions = point_definitions()
    points = [dict(point_id=int(key), template_id=row['attributes']['dwNpcID'], definition_key=key,
                   x=round(x), y=round(y), z=z, layer=layer, heading_radians=radians(heading), respawn_seconds=None)
              for key, row in definitions.items()]
    return dict(points=points, definitions=definitions)


def killed(damage):
    result = 0
    for point, definition in point_definitions().items():
        if damage.get(point, (0, 0))[0] < definition['hp']:
            break
        result += 1
    return result


def active_point(damage):
    defeated = killed(damage)
    return str(POINT_BASE+defeated) if defeated < len(WAVES) else None


def notices(previous, current):
    packets = []
    if previous < 0:
        previous = current
        if current < len(WAVES):
            packets.extend(WAVES[current][1])
    for wave in range(previous+1, current+1):
        packets.append(DEFEATED_NOTICE)
        if wave < len(WAVES):
            packets.extend(WAVES[wave][1])
    return packets
