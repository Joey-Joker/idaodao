"""领地雇佣守卫的原布点、共享名册和面板存活数量。"""
from functools import cache
import json
from math import radians
from pathlib import Path
import struct

from skill_protocol import response

SAVE_VERSION = 208
HIRE_SAVE_VERSION = 209
HIRE_REQ, HIRE_RSP = 0x5047, 0x5048
HIRE_ACTION = 'manor_hire'
BUILDING_KIND = 26
POINT_BASE = 8100000
LEVEL = 105  # 固定离线战场等级，与天地风云联赛一致。


def point_id(kind, slot):
    return POINT_BASE + 100*int(kind) + slot


@cache
def rules():
    path = Path(__file__).resolve().parent / 'static/social/family_manor_guards.json'
    return json.loads(path.read_bytes())


def validate_rosters(rosters, owners):
    if type(rosters) is not dict or not rosters.keys() <= owners.keys():
        raise ValueError('守卫名册必须对应已占领的领地。')
    for site, roster in rosters.items():
        points = rules()['sites'][site]['points']
        if type(roster) is not dict or not roster or not roster.keys() <= points.keys():
            raise ValueError('无效领地守卫兵种名册。')
        for kind, slots in roster.items():
            if (type(slots) is not list or not slots
                    or any(type(slot) is not int or not 0 <= slot < len(points[kind]) for slot in slots)
                    or slots != sorted(set(slots))):
                raise ValueError('无效领地守卫布点记录。')


def encode_counts(roster):
    return encode_orders([(int(kind), len(slots)) for kind, slots in sorted(roster.items())])


def encode_orders(orders):
    rows = b''.join(struct.pack('>Bi', kind, count) for kind, count in orders)
    return struct.pack('>i', len(orders)) + rows


def validate_orders(orders):
    if (type(orders) not in (list, tuple) or not 1 <= len(orders) <= 3
            or any(type(row) not in (list, tuple) or len(row) != 2
                   or type(row[0]) is not int or row[0] not in (0, 1, 2)
                   or type(row[1]) is not int or not 1 <= row[1] < 2**31 for row in orders)
            or len({kind for kind, _ in orders}) != len(orders)):
        raise ValueError('无效或重复的守卫类型及数量。')


def hire_reply(site=0, orders=(), *, error=0):
    return response(HIRE_RSP, struct.pack('>iB', error, site) + encode_orders(orders))


def hire(site, level, roster, orders):
    prices = rules()['levels'][str(level)]
    placements = rules()['sites'][str(site)]['points']
    silver = funds = 0
    updated = dict(roster)
    for kind, count in orders:
        key = str(kind)
        rule = prices[key]
        occupied = roster.get(key, [])
        maximum = min(rule['maximum'], len(placements[key]))
        if len(occupied) + count > maximum:
            raise ValueError('所选兵种将超过当前建筑或领地布点上限。')
        available = sorted(set(range(len(placements[key]))) - set(occupied))
        updated[key] = sorted(occupied + available[:count])
        silver += count * rule['silver']
        funds += count * rule['funds']
    return updated, silver, funds


@cache
def definitions():
    data = rules()
    result = {}
    for kind, row in data['levels']['1'].items():
        npc = row['template']
        template = data['templates'][str(npc)]
        base = data['base_attributes'][str(LEVEL)]
        modifiers = template['modifiers']
        rates = ('fHitRate', 'fDodgeRate')
        attrs = {field: value * int(modifiers.get(field, 1)) for field, value in base.items() if field not in rates}
        attrs.update({field: base[field] + float(modifiers[field]) for field in rates})
        attrs.update(dwNpcID=npc, nTmplID=0, nLevel=LEVEL, nExperience=0, iAvatarID=template['avatar'])
        result[kind] = dict(name=template['name'], camp=10, nature=2, level=LEVEL,
                            hp=attrs['nMAX_HP'], attributes=attrs, native_verified=True, spawn_allowed=True,
                            original_definition=dict(attributes=attrs, attribute_template=7))
    return result


def scene(site, roster):
    positions = rules()['sites'][str(site)]['points']
    templates = definitions()
    points = []
    for kind, slots in roster.items():
        for slot in slots:
            x, y, z, layer, heading = positions[kind][slot]
            points.append(dict(point_id=point_id(kind, slot), template_id=templates[kind]['attributes']['dwNpcID'],
                               definition_key=kind, x=round(x), y=round(y), z=z,
                               layer=layer, heading_radians=radians(heading), respawn_seconds=None))
    return dict(points=points, definitions=templates)


@cache
def point_definitions(site):
    return {str(point_id(kind, slot)): definitions()[kind]
            for kind, points in rules()['sites'][str(site)]['points'].items() for slot in range(len(points))}


def validate_hits(row):
    book = row['guard_hits']
    if row.get('raid'):
        from family_manor_raid_guards import point_definitions as raid_definitions
        limits = raid_definitions()
    else:
        limits = point_definitions(row['site'])
    if row['side'] != 1 or type(book) is not dict or not book or not book.keys() <= limits.keys():
        raise ValueError('无效领地战守卫伤害账目。')
    for point, loss in book.items():
        limit = limits[point]
        if (type(loss) is not list or len(loss) != 2 or any(type(value) is not int for value in loss)
                or not 0 <= loss[0] <= limit['hp'] or not 0 <= loss[1] <= limit['attributes']['nMAX_DINGLI']
                or not any(loss)):
            raise ValueError('领地战守卫伤害超出气血或定力范围。')


def totals(instance, pair, progress):
    projected = {}
    for social in progress.values():
        row = social['manor_combat'].get(str(instance))
        if row is None or tuple(row['pair']) != pair:
            continue
        for point, (hp, dingli) in row.get('guard_hits', {}).items():
            old_hp, old_dingli = projected.get(point, (0, 0))
            projected[point] = (old_hp+hp, old_dingli+dingli)
    return projected


def living(roster, damage):
    survivors = {}
    for kind, slots in roster.items():
        maximum = definitions()[kind]['hp']
        alive = [slot for slot in slots if damage.get(str(point_id(kind, slot)), (0, 0))[0] < maximum]
        if alive:
            survivors[kind] = alive
    return survivors


def capture(owner, proposed, world):
    from family_haihe import damage_deltas
    from family_manor_battle import pvp_identity

    hits = damage_deltas(owner, world, owner.points)
    if not hits:
        return False
    side = pvp_identity(owner)
    if side != owner.manor_guard_side or side.side != 1 or not owner.manor_guards_active:
        raise ValueError('当前不能攻击领地守卫。')
    if side.raid and hits.keys() != {owner.manor_raid_guard_point}:
        raise ValueError('掠夺战守将已进入下一阶段。')
    owner.store.assert_current_save()
    rows = proposed.social['manor_combat'][str(side.instance)].setdefault('guard_hits', {})
    stamp = {}
    for point, (hp, dingli) in hits.items():
        entry = owner.entries[point]
        shared_hp, shared_dingli = owner.manor_guard_totals.get(point, (0, 0))
        if (entry['hp'][0] != entry['hp'][1]-shared_hp
                or entry['dingli'][0] != entry['dingli'][1]-shared_dingli):
            raise ValueError('领地守卫气血或定力已变化。')
        prior_hp, prior_dingli = rows.get(point, (0, 0))
        rows[point] = [prior_hp+hp, prior_dingli+dingli]
        stamp[point] = hits[point], tuple(rows[point])
    world['manor_guard_commit'] = stamp
    return True


def require_damage(owner, world):
    from family_haihe import damage_deltas

    hits = damage_deltas(owner, world, owner.points)
    if hits:
        rows = owner.store.state.social['manor_combat'][str(owner.manor_instance)].get('guard_hits', {})
        if world.get('manor_guard_commit') != {point: (hit, tuple(rows.get(point, ()))) for point, hit in hits.items()}:
            raise ValueError('领地守卫伤害尚未保存。')
