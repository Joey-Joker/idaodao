"""非天之境原入口和帮派周位面。"""
from hashlib import sha256
from functools import cache
import json
from math import hypot, radians
from pathlib import Path

PLANE, MAP, EVENT = 501353, 10331, 16501
ENTRY_TRANSFER = 16136
GUIDE, GUIDE_MENU, ENTRY_FUNCTION = 20160521, 2016052100, 2016052107
ENTRANCES = {10010: (14365, 233656, 92197, 181), 10012: (4503, 236902, 132498, 270)}
MIN_LEVEL, MAX_LEVEL, CAPACITY = 80, 200, 120
PAUSED_CALLBACK = 660856
WAVE_DELAY = 10
CLEAR_WINDOW = 3600
ENDED_SECTION, ENDED_CALLBACK = 4, 660466
# Event 16501 panel IDs 1–3, progress slots and original death callbacks.
WAVES = (
    ('5365', 20200609, '熔岩行者', 2, 683121, 683773, 20160603, 20000055),
    ('5366', 20200610, '破空行者', 4, 658709, 683777, 20160604, 20000056),
    ('5367', 20200612, '鬼王天枢', 17, 658715, None, 20160609, 20000066),
)
KING_POINT, KING_SLOT, KING_DEATH = '5371', 7, 683915
TIANSHU_POINT = '5367'
TIANSHU_BUFFS = (26517, 26518)
BOSS_POINTS = frozenset((KING_POINT, *(row[0] for row in WAVES)))
GUARDS = {
    '5375': (20200614, '鬼王烈焰', 20160605, 20000059, (74588, 290548, 6147, 90), (99574, 99570)),
    '5376': (20200615, '鬼王惊雷', 20160606, 20000064, (72331, 293399, 6147, 0), (99584, 99582)),
    '5372': (20200616, '鬼王飓风', 20160607, 20000061, (75170, 295962, 6148, 270), (99590, 99591)),
    '5374': (20200617, '鬼王霜雪', 20160608, 20000065, (77942, 293309, 6150, 180), (99604, 99600)),
}
AUCTION_ITEM = 180962
# MengHui attribute template 80, row 80 at 1327794185. Offline one-player share.
BOSS_HP = 65_654_668 // (2 * CAPACITY)
KING_HP = 65_654_668 // CAPACITY
GUARD_HP = 65_654_668 * 35 // (100 * CAPACITY)
BOSS_DINGLI = 9_000_000 // CAPACITY


def instance_id(family, week):
    return int.from_bytes(sha256(f'family-feitian:{family}:{week}'.encode('ascii')).digest()[:8], 'big') or 1


def scene():
    definitions, points = {}, []
    bosses = [(key, template, name, ai, avatar, (74844, 292963, 6145, 270), BOSS_HP, 9016 if index < 2 else 4508)
              for index, (key, template, name, _, _, _, ai, avatar) in enumerate(WAVES)]
    bosses.append((KING_POINT, 20200613, '非天·修罗王', 20170500, 90003141, (96664, 308525, 5657, 270), KING_HP, 4508))
    bosses.extend((key, template, name, ai, avatar, position, GUARD_HP, 9016)
                  for key, (template, name, ai, avatar, position, _) in GUARDS.items())
    for key, template, name, ai, avatar, (x, y, z, heading), hp, attack in bosses:
        attrs = dict(dwNpcID=template, nTmplID=0, nLevel=80, nMAX_HP=hp, nINIT_HP=hp,
                     nMAX_DINGLI=BOSS_DINGLI, nNEIGONG_ATK_MAX=attack, nNEIGONG_ATK_MIN=attack,
                     nWAIGONG_ATK_MAX=attack, nWAIGONG_ATK_MIN=attack, nExperience=0,
                     dwFightingAI=ai, iAvatarID=avatar)
        definitions[key] = dict(name=name, camp=9, nature=3, level=80, hp=hp, attributes=attrs,
                                native_verified=True, spawn_allowed=True, original_definition=dict(attributes=attrs))
        points.append(dict(point_id=int(key), x=x, y=y, z=z, layer=0, heading_radians=radians(heading),
                           template_id=template, definition_key=key, respawn_seconds=None))
    return dict(definitions=definitions, points=points)


@cache
def attack_data():
    raw = (Path(__file__).parent / 'static/social/family_feitian_attacks.json').read_bytes()
    return json.loads(raw)['nodes']


@cache
def impact_catalog():
    nodes = {}
    for skill, node in attack_data().items():
        selection = node['selection']
        if selection['method'] in (2, 5):
            # The authored selection area is tested at impact. The generic quote's
            # distance guard must cover that area beyond the cast distance.
            radius = selection['range'] + abs(selection['distanceOffset']) + selection['width'] / 2
            selection = dict(selection, distanceMax=hypot(radius, selection['height']))
        nodes[skill] = dict(node, selection=selection)
    return dict(nodes=nodes)


def normal_attacks(point, hp):
    if point in GUARDS:
        return GUARDS[point][-1]
    if point == '5365':
        return (99510, 99516)
    if point == '5366':
        return (99540, 99516)
    if point == KING_POINT:
        if hp * 100 > KING_HP * 85:
            return (99215, 99210)
        if hp * 100 <= KING_HP * 40:
            return (99344,)
    return ()


def damage_totals(actors, instance):
    totals = {}
    key = f'{instance:016x}'
    for social in actors.values():
        for point, (hp, dp, finished) in social['feitian_damage'].get(key, {}).items():
            prior_hp, prior_dp, prior_finished = totals.get(point, (0, 0, 0))
            totals[point] = prior_hp + hp, prior_dp + dp, max(prior_finished, finished)
    return totals


def cleared_at(totals):
    times = [totals.get(key, (0, 0, 0))[2] for key, *_ in WAVES]
    times.append(totals.get(KING_POINT, (0, 0, 0))[2])
    return max(times) if all(times) else 0


def week_progress(actors, guild, week):
    instance = instance_id(guild, week)
    totals = damage_totals(actors, instance)
    return instance, totals, cleared_at(totals)


def window_ended(finished, now):
    return finished > 0 and now >= finished + CLEAR_WINDOW


def auction_count(health):
    if health == 24000:
        return 15
    if health > 20000:
        return 8
    if health > 16000:
        return 2
    return int(health > 12000)


def wave_state(totals, now):
    next_spawn = 0
    for index, (key, *_) in enumerate(WAVES):
        hp, _, finished = totals.get(key, (0, 0, 0))
        if hp < BOSS_HP:
            if now < next_spawn:
                return index, None
            return index + 1, key
        next_spawn = finished + WAVE_DELAY
    return len(WAVES), None


def encounter_state(totals, now, elite):
    section, wave = wave_state(totals, now)
    targets = {wave} if wave is not None else set()
    if wave == TIANSHU_POINT and not any(totals.get(wave, (0, 0, 0))[:2]):
        # Previous saves can already contain damage to an awakened Tianshu.
        guards = {key for key in GUARDS if totals.get(key, (0,))[0] < GUARD_HP}
        if guards:
            targets = guards
    if elite and totals.get(KING_POINT, (0, 0, 0))[0] < KING_HP:
        targets.add(KING_POINT)
    return section, targets


def validate_damage(records):
    from social_state import _id_key, _integer

    if type(records) is not dict:
        raise ValueError('无效非天之境伤害记录')
    points = BOSS_POINTS | GUARDS.keys()
    for key, hits in records.items():
        _id_key(key, 'feitian_damage.instance')
        if type(hits) is not dict or not hits or hits.keys() - points:
            raise ValueError('无效非天之境首领布点')
        for point, row in hits.items():
            if type(row) is not list or len(row) != 3 or not any(row[:2]) or row[2] and not row[0]:
                raise ValueError('无效非天之境伤害明细')
            hp_max = KING_HP if point == KING_POINT else GUARD_HP if point in GUARDS else BOSS_HP
            for amount, bound in zip(row, (hp_max, BOSS_DINGLI, 2**31-1), strict=True):
                _integer(amount, 0, bound, 'feitian_damage.amount')


def validate_sales(sales, damage, actor):
    from social_state import _id_key, _integer
    from weekly_calendar_state import week_start

    if type(sales) is not dict or sales.keys() - damage.keys():
        raise ValueError('非天之境拍品缺少击败记录')
    for key, row in sales.items():
        _id_key(key, 'feitian_sales.instance')
        if type(row) is not dict or row.keys() != {'guild', 'bosses'} or type(row['bosses']) is not dict:
            raise ValueError('无效非天之境拍品记录')
        guild, bosses = row['guild'], row['bosses']
        _integer(guild, 1, 2**64 - 1, 'feitian_sales.guild')
        if not bosses or bosses.keys() - damage[key].keys() or bosses.keys() - BOSS_POINTS:
            raise ValueError('非天之境拍品缺少首领击败记录')
        for point, reward in bosses.items():
            if type(reward) is not list or len(reward) != 3:
                raise ValueError('无效非天之境拍品及分红名单')
            health, present, king_fighters = reward
            _integer(health, 12001, 24000, 'feitian_sales.health')
            for roster in (present, king_fighters):
                if type(roster) is not list or len(roster) > CAPACITY:
                    raise ValueError('无效非天之境分红名单人数')
                for member in roster:
                    _integer(member, 1, 2**64 - 1, 'feitian_sales.participant')
                if roster != sorted(set(roster)):
                    raise ValueError('无效非天之境分红名单顺序')
            if (present and actor not in present or set(king_fighters) - set(present)
                    or (present and point == KING_POINT and actor not in king_fighters)):
                raise ValueError('非天之境分红名单缺少击败者或分组冲突')
            if point != KING_POINT and king_fighters:
                raise ValueError('外场首领拍品带有修罗王分红名单')
            defeated = damage[key][point][2]
            if not defeated or instance_id(guild, week_start(defeated)) != int(key, 16):
                raise ValueError('非天之境拍品的帮派或周期不符')


def capture_damage(owner, proposed, world):
    from family_haihe import damage_deltas

    hits = damage_deltas(owner, world, owner.points)
    if not hits:
        return False
    now = int(owner.store.wall_clock())
    battle = owner.c.social.feitian_battle(owner.feitian_scope, now)
    if battle is None:
        raise ValueError('非天之境首领阶段已变化')
    totals, guild, actors = battle
    if hits.keys() - encounter_state(totals, now, owner.mall.actor in guild['elites'])[1]:
        raise ValueError('非天之境首领阶段或精英资格已变化')
    key = f'{owner.feitian_scope[0]:016x}'
    saved = proposed.social['feitian_damage'].setdefault(key, {})
    stamp = {}
    for point, (hp, dp) in hits.items():
        total_hp, total_dp, _ = totals.get(point, (0, 0, 0))
        entry = owner.entries[point]
        hp_max = entry['hp'][1]
        if (entry['hp'][0], entry['dingli'][0]) != (hp_max-total_hp, BOSS_DINGLI-total_dp):
            raise ValueError('非天之境首领状态已变化')
        old_hp, old_dp, _ = saved.get(point, (0, 0, 0))
        killed = total_hp + hp == hp_max
        saved[point] = [old_hp + hp, old_dp + dp, now if killed else 0]
        if killed and point in BOSS_POINTS and auction_count(guild['health']):
            from native_raid_team import RaidTeam

            killer = owner.mall.actor
            team = owner.c.team
            present = (team.registry.scene_actors(MAP, *owner.feitian_scope) if isinstance(team, RaidTeam) else set())
            present.intersection_update(member['id'] for member in guild['members'])
            present.add(killer)
            king_fighters = (sorted(member for member in present if member == killer
                                    or actors[member]['feitian_damage'].get(key, {}).get(point, (0,))[0] > 0)
                             if point == KING_POINT else [])
            sales = proposed.social['feitian_sales'].setdefault(key, dict(guild=guild['id'], bosses={}))
            sales['bosses'][point] = [guild['health'], sorted(present), king_fighters]
        stamp[point] = ((hp, dp), tuple(saved[point]))
    world['feitian_commit'] = stamp
    return True


def require_damage(owner, world):
    from family_haihe import damage_deltas

    hits = damage_deltas(owner, world, owner.points)
    if hits:
        saved = owner.store.state.social['feitian_damage'][f'{owner.feitian_scope[0]:016x}']
        if world.get('feitian_commit') != {point: (value, tuple(saved[point])) for point, value in hits.items()}:
            raise ValueError('非天之境首领伤害尚未保存')
