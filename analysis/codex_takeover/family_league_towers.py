"""天火岛建筑及护卫的原布点、同场伤害和比分。"""
from dataclasses import dataclass, replace
from math import radians

from family_haihe import damage_deltas
import family_league_shades as shades
import family_league_siege as siege


@dataclass(frozen=True)
class Target:
    point: str
    template: int
    side: int
    panel_slot: int
    kind: str
    x: int
    y: int
    z: int
    heading: int

    @property
    def hp(self):
        # 离线使用原战力模板84的第一档（1328018935）及NPC行的负修正。
        if self.kind == 'unmatched':
            # 原模板修正为+525%。离线小队的气血取原模板结果的1/20。
            return 1795245 * 625 // 2000
        if self.kind in ('siege_neutral', 'siege_escort'):
            # +20% for a captured shade, -6.25% for the neutral one. Same local 1/20 scale.
            return 1795245 * (96 if self.side else 75) // 1600
        return 1795245 * {'outer': 10, 'inner': 60, 'base': 100, 'guard': 12}[self.kind] // 1000


# Cache/otherbin.sfc 108324767 and 149639738. UI indices from Common_76135510.
TARGETS = {str(point): Target(str(point), template, side, slot, kind, x, y, z, heading)
           for point, template, side, slot, kind, x, y, z, heading in (
    (160, 201120729, 1, 1, 'outer', 81306, 113804, 30181, 55),
    (159, 201120728, 1, 2, 'outer', 97347, 97324, 24480, 45),
    (158, 201120727, 1, 3, 'outer', 113903, 80900, 27191, 15),
    (156, 201120731, 1, 4, 'inner', 90975, 90978, 25681, 45),
    (154, 201120730, 1, 5, 'inner', 81299, 100612, 28981, 90),
    (157, 201120732, 1, 6, 'inner', 100388, 80906, 27781, 0),
    (153, 201120733, 1, 7, 'base', 83384, 83381, 27181, 45),
    (149, 201120720, 2, 8, 'outer', 90912, 123396, 30181, 225),
    (150, 201120721, 2, 9, 'outer', 107447, 107458, 24480, 225),
    (151, 201120722, 2, 10, 'outer', 123380, 91214, 27181, 270),
    (146, 201120723, 2, 11, 'inner', 123398, 104392, 27784, 270),
    (147, 201120724, 2, 12, 'inner', 113835, 113866, 25680, 225),
    (148, 201120725, 2, 13, 'inner', 104386, 123393, 28981, 180),
    (179, 201120726, 2, 14, 'base', 121497, 121497, 27186, 225),
    (337, 201120734, 1, 0, 'guard', 84420, 84352, 27163, 45),
    (338, 201120735, 1, 0, 'guard', 82943, 85077, 27170, 90),
    (339, 201120736, 1, 0, 'guard', 85077, 82943, 27175, 0),
    (340, 201120737, 2, 0, 'guard', 120476, 120438, 27179, 225),
    (341, 201120738, 2, 0, 'guard', 121832, 119764, 27176, 270),
    (342, 201120739, 2, 0, 'guard', 119764, 121832, 27173, 180),
    (336, 201120740, 0, 38, 'unmatched', 93256, 111916, 27500, 270),
    (335, 201120741, 0, 37, 'unmatched', 111201, 92924, 26159, 270),
    (507, 201120744, 0, 0, 'siege_neutral', 102397, 102397, 24638, 270),
    (505, 201120742, 1, 0, 'siege_escort', 84417, 84543, 27162, 270),
    (506, 201120743, 2, 0, 'siege_escort', 120365, 120264, 27178, 270),
)}
MAX_DINGLI = 999999
HONOR = {'outer': 10, 'inner': 10, 'base': 50, 'guard': 0, 'unmatched': 0,
         'siege_neutral': 0, 'siege_escort': 0}
BASES = ('153', '179')
# Cache/otherbin.sfc 207492843 and 286007384, Area instances 300051–300064.
DEFENSE_CIRCLE_RADIUS = 4000
DEFENSE_RADIUS_OVERRIDES = {'151': 1000}
DEFENSE_CENTER_OVERRIDES = {'153': (83384, 83331)}
DEFENSE_BUFFS = {'outer': 20975, 'inner': 20975, 'base': 20978}
DEFENSE_HP_MULTIPLIER = 0.7
# BuffLogical_BPLS 20918/20919: ModifyProperty(Waigong*, Mul, 0.03).
TEAM_STAT_BUFFS = (20918, 20919)
TEAM_STAT_CAP = 10


def team_stat_bonus(combatant, layers, unmatched=False, escort=False):
    if not layers and not unmatched and not escort:
        return combatant
    stats = combatant.stats
    internal_factor = (1.2 if unmatched else 1.) + 0.1 * escort
    factor = internal_factor + 0.03 * layers
    attack = tuple(min(2**31 - 1, value * factor) for value in stats.external_attack)
    internal = tuple(min(2**31 - 1, value * internal_factor) for value in stats.internal_attack)
    return replace(combatant, stats=replace(stats, external_attack=attack,
                                            external_defense=stats.external_defense * factor, internal_attack=internal,
                                            internal_defense=stats.internal_defense * internal_factor))


def defended_towers(positions):
    defended = set()
    for point, target in TARGETS.items():
        if target.kind not in DEFENSE_BUFFS:
            continue
        center_x, center_y = DEFENSE_CENTER_OVERRIDES.get(point, (target.x, target.y))
        radius = DEFENSE_RADIUS_OVERRIDES.get(point, DEFENSE_CIRCLE_RADIUS)
        threshold = 20 if target.kind == 'base' else 5
        count = sum(layer == 0 and (x-center_x)**2 + (y-center_y)**2 <= radius**2
                    for x, y, _, layer in positions[target.side - 1])
        if count >= threshold:
            defended.add(point)
    return frozenset(defended)


def scene():
    definitions, points = {}, []
    names = {'outer': '天芒之塔·外', 'inner': '天芒之塔·内', 'base': '陨焰之塔',
             'guard': '护卫弓箭手', 'unmatched': '无双之影',
             'siege_neutral': '破城之影', 'siege_escort': '破城之影'}
    for key, target in TARGETS.items():
        template = str(target.template)
        attrs = dict(dwNpcID=target.template, nTmplID=0, nLevel=105, nMAX_HP=target.hp, nMAX_DINGLI=MAX_DINGLI,
                     nWAIGONG_DEF=18000, nNEIGONG_DEF=18000, nExperience=0,
                     iAvatarID=90001139 if target.kind == 'guard' else 30000693)
        if target.kind == 'guard':
            # NpcAttrTmplTable第一档内攻5150、外攻10300，护卫原修正均为-0.76。
            attrs.update(nNEIGONG_ATK_MIN=1236, nNEIGONG_ATK_MAX=1236, nWAIGONG_ATK_MIN=2472,
                         nWAIGONG_ATK_MAX=2472, dwFightingAI=20201004)
        elif not target.side or target.kind == 'siege_escort':
            attrs.update(nNEIGONG_ATK_MIN=6283, nNEIGONG_ATK_MAX=6283, nWAIGONG_ATK_MIN=4944,
                         nWAIGONG_ATK_MAX=4944, nWAIGONG_DEF=7200, nNEIGONG_DEF=7200,
                         iAvatarID=20000061)
            if target.kind != 'siege_neutral':
                attrs['dwFightingAI'] = 20200607 + target.side
        definitions[template] = dict(name=names[target.kind], camp=19+target.side if target.side else 9,
                                     nature=2 if target.side else 3,
                                     level=105, hp=target.hp, attributes=attrs, native_verified=True, spawn_allowed=True,
                                     original_definition=dict(attributes=attrs, attribute_template=84))
        points.append(dict(point_id=int(key), template_id=target.template, definition_key=template, layer=0,
                           x=target.x, y=target.y, z=target.z, heading_radians=radians(target.heading),
                           respawn_seconds=None, league_side=target.side))
    return dict(points=points, definitions=definitions)


def totals(records):
    result = {}
    for rows in records:
        for point, (hp, dp, defeated) in rows.items():
            old_hp, old_dp, old_defeat = result.get(point, (0, 0, 0))
            hp, dp = hp+old_hp, dp+old_dp
            if hp > TARGETS[point].hp or dp > MAX_DINGLI or old_defeat and defeated:
                raise ValueError('天地风云联赛建筑受击累计超过原上限。')
            result[point] = hp, dp, old_defeat or defeated
    if any(bool(defeated) != (hp == TARGETS[point].hp) for point, (hp, _, defeated) in result.items()):
        raise ValueError('天地风云联赛建筑摧毁凭据与气血不符。')
    return result


def validate(records, participation):
    from social_state import _integer

    if type(records) is not dict or not records.keys() <= participation.keys():
        raise ValueError('天地风云联赛建筑记录缺少参赛场次。')
    for instance, rows in records.items():
        match = participation[instance]
        if type(rows) is not dict or not rows or not match['pair'][1]:
            raise ValueError('无效天地风云联赛建筑记录。')
        for point, row in rows.items():
            if point not in TARGETS or TARGETS[point].side == match['side'] or type(row) is not list or len(row) != 3:
                raise ValueError('无效天地风云联赛建筑目标。')
            hp, dp, defeated = row
            _integer(hp, 0, TARGETS[point].hp, 'league_towers.hp')
            _integer(dp, 0, MAX_DINGLI, 'league_towers.dingli')
            _integer(defeated, 0, 2**31-1, 'league_towers.defeated_at')
            if not (hp or dp) or defeated and not hp:
                raise ValueError('无效天地风云联赛建筑伤害。')
            if defeated:
                from family_league import round_phase
                if round_phase(match['week'], defeated, match.get('round', 1)) != 2:
                    raise ValueError('天地风云联赛建筑被摧毁时间不属于交战阶段。')
                if point in shades.WAVES and point not in shades.active_points(match['week'], match.get('round', 1), defeated):
                    raise ValueError('无双之影击败时间超出刷新窗口。')
                if point in siege.POINTS and defeated < siege.opened_at(match['week'], match.get('round', 1)):
                    raise ValueError('破城之影尚未刷新。')


def capture(owner, proposed, world):
    from family_league import pvp_identity

    hits = damage_deltas(owner, world, TARGETS)
    if not hits:
        return False
    side = pvp_identity(owner)
    if side is None:
        raise ValueError('当前不在天地风云联赛建筑交战阶段。')
    owner.store.assert_current_save()
    rows = proposed.social['league_towers'].setdefault(str(side.instance), {})
    stamp = {}
    now = int(owner.store.wall_clock())
    for point, (hp, dp) in hits.items():
        target = TARGETS[point]
        if target.side == side.side:
            raise ValueError('不能攻击本方建筑或护卫。')
        if point in shades.WAVES and point not in shades.active_points(side.week, side.round_no, now):
            raise ValueError('无双之影已撤离战场。')
        if point in siege.POINTS and point != siege.active_point(side.week, side.round_no, now,
                                                                owner.league_totals, owner.league_shade_winners):
            raise ValueError('破城之影当前形态已改变。')
        lost_hp, lost_dp, _ = owner.league_totals.get(point, (0, 0, 0))
        entry = owner.entries[point]
        if entry['hp'][0] != target.hp - lost_hp or entry['dingli'][0] != MAX_DINGLI - lost_dp:
            raise ValueError('天地风云联赛建筑气血或定力已变化。')
        old_hp, old_dp, _ = rows.get(point, (0, 0, 0))
        defeated = now if lost_hp + hp == target.hp else 0
        rows[point] = [old_hp+hp, old_dp+dp, defeated]
        stamp[point] = hits[point], tuple(rows[point])
    world['league_tower_commit'] = stamp
    return True


def require_damage(owner, world):
    hits = damage_deltas(owner, world, TARGETS)
    if hits:
        rows = owner.store.state.social['league_towers'][str(owner.league_instance)]
        if world.get('league_tower_commit') != {point: (hit, tuple(rows[point])) for point, hit in hits.items()}:
            raise ValueError('天地风云联赛建筑伤害尚未保存。')


def guard_count(damage, side):
    return sum(target.kind == 'guard' and target.side == side and damage.get(point, (0, 0, 0))[2] == 0
               for point, target in TARGETS.items())


def base_fallen_at(damage):
    return min((damage[point][2] for point in BASES if point in damage and damage[point][2]), default=0)


def demolished_towers(damage, side):
    return sum(death != 0 and TARGETS[point].side != side and TARGETS[point].kind in ('inner', 'outer')
               for point, (_, _, death) in damage.items())


def rank(stats, damage, gongli):
    values = []
    for side, point in enumerate(BASES, 1):
        base_hp = TARGETS[point].hp - damage.get(point, (0, 0, 0))[0]
        demolished = demolished_towers(damage, side)
        wounded = sum(slots[2] for slots in stats[1].values() if slots[14] == side)
        values.append((base_hp, demolished, -wounded, gongli[side - 1]))
    blue, red = values
    return 1 if blue > red else 2 if red > blue else 3
