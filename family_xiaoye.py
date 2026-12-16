"""枭野的原周三时间表、区域战报和客户端协议。"""
from dataclasses import dataclass, field
from functools import cache
from hashlib import sha256
import json
from math import radians
from pathlib import Path
import random
import struct

from actor_activity_state import DAY
from build_create_role_probe import cs
from skill_protocol import request_body, response
from weekly_calendar_state import week_start


PRIOR, FINAL = 0, 1
MIN_LEVEL = 70
EVENTS = (92002, 92004)
# Original ClientFuncTable entries in Common_76314576 and Common_76317138.
SCENE_ENTER = ((687678, 687681, 658081), (687737, 687741, 660382, 660389, 659313))
SCENE_LEAVE = ((660384, 658100), (660384, 687734, 658100))
MOON_ACTIVATED = 660294
WEATHER_NOTIFY = 0x4813
SUNNY, BLOODMOON = 1, 34
# AI 4010/4011 refer to 2122, whose skill row is absent. Use the existing
# local dungeon basic attack with the current boss's own attributes.
OFFLINE_BASIC_ATTACK = 62105
QUERY_REQ, QUERY_RSP = 0x7f8b, 0x7f8c
JOIN_REQ, JOIN_RSP = 0x7f8d, 0x7f8e
ENTER_REQ, ENTER_RSP = 0x7f8f, 0x7f90
FOCUS_REQ, FOCUS_RSP = 0x7f91, 0x7f92
FOCUS_SLOTS = 3
GATHER_REQ, GATHER_RSP, FAMILY_BC = 0x7f93, 0x7f94, 0x7f95
GATHER_DUTIES = (1, 2, 12)
GATHER_COOLDOWN_SECONDS = 15
DAMAGE_REQ, DAMAGE_RSP = 0x7f96, 0x7f97
OCCUPY_NTF = 0x7f98
MAP_REQ, MAP_RSP = 0x7f99, 0x7f9a
FULL_AREA_REQ, FULL_AREA_RSP = 0x7f9b, 0x7f9c
LEAVE_REQ, LEAVE_RSP = 0x7f9e, 0x7f9f
REMIND_REQ, REMIND_RSP, REMIND_NTF = 0x7fa2, 0x7fa3, 0x7fa4
FINAL_RANK_REQ, FINAL_RANK_RSP, FINAL_RANK_MINI = 0x7fa8, 0x7fa9, 0x7fab
# TerritoryPriorBasicTable and TerritoryFinalBasicTable, in Beijing time.
WINDOWS = ((20 * 3600 + 25 * 60, 20 * 3600 + 30 * 60, 20 * 3600 + 51 * 60),
           (20 * 3600 + 55 * 60, 21 * 3600, 21 * 3600 + 31 * 60))
PRIOR_COMBAT_END = WINDOWS[PRIOR][2] - 60


@dataclass(frozen=True)
class ActorDamage:
    actor: int
    career: int
    name: str
    damage: int
    guild: int
    guild_name: str


@dataclass(frozen=True)
class GuildDamage:
    guild: int
    name: str
    damage: int
    top: ActorDamage
    alliance: int
    leader: int
    leader_name: str


@dataclass(frozen=True)
class AreaResult:
    status: int
    maximum: int
    damage: int
    actors: tuple
    guilds: tuple
    claim_since: int = 0

    @property
    def owner(self):
        return self.guilds[0] if self.status == 2 else None


@dataclass(frozen=True)
class BattleReport:
    now: int
    week: int
    family: dict | None
    joined: bool
    areas: dict
    moon: dict = field(default_factory=dict)


@dataclass(frozen=True)
class FactionRank:
    total: int
    guilds: tuple
    actors: tuple


@dataclass(frozen=True)
class FinalRank:
    minimum: int
    factions: tuple
    participants: tuple


def stage(battle, now):
    elapsed = now - week_start(now) - 2 * DAY
    preparation, start, end = WINDOWS[battle]
    if preparation <= elapsed < end:
        return 3 + 3 * battle + int(elapsed >= start)
    return 0


def prior_opened(opened_at, now):
    return bool(opened_at and opened_at <= now and week_start(opened_at) == week_start(now)
                and stage(PRIOR, now))


def in_combat(battle, week, now):
    _, start, close = WINDOWS[battle]
    return start <= now - week - 2 * DAY < close - 60


def report_week(battle, now):
    week = week_start(now)
    return week - 7 * DAY if now < week + 2 * DAY + WINDOWS[battle][0] else week


def pvp_identity(host):
    scope = host.xiaoye_scope
    if scope is None or not host.xiaoye_combat:
        return None
    map_id, week, guild = scope
    social = host.store.state.social
    alliance = social['alliance_id']
    if (map_id in routes(FINAL)[0] and social['family_id'] == guild and alliance in (5, 6)
            and in_combat(FINAL, week, int(host.store.wall_clock()))):
        return map_id, week, guild, alliance
    return None


@cache
def _route_data():
    path = Path(__file__).parent / 'static/social/family_xiaoye_routes.json'
    return json.loads(path.read_bytes())


def prior_gift_rules():
    return _route_data()['prior_gifts']


def prior_gift_counts(areas, guild):
    rules = prior_gift_rules()
    counts = dict.fromkeys(rules, 0)
    for result in areas.values():
        for rank, row in enumerate(result.guilds[:5]):
            if row.guild == guild:
                participants = sum(actor.guild == guild for actor in result.actors)
                for tid, coefficients in rules.items():
                    counts[tid] += participants * coefficients[rank]
                break
    return counts


@cache
def routes(battle=PRIOR):
    data = _route_data()
    prefix = 'final_' if battle == FINAL else ''
    return ({int(key): value for key, value in data[prefix + 'maps'].items()},
            {int(key): value for key, value in data[prefix + 'transfers'].items()})


def battle_for_map(map_id):
    return FINAL if map_id in routes(FINAL)[0] else PRIOR


@cache
def battle_areas(battle, alliance):
    return frozenset(area for row in routes(battle)[0].values()
                     if battle == FINAL or row['alliance'] == alliance for area in row['areas'])


@cache
def moon_candidates(week):
    rng = random.Random(sha256(f'xiaoye-bloodmoon:{week}'.encode()).digest())
    selected = set()
    for group in _route_data()['moon']['groups']:
        pool = [tuple(row) for row in group['maps']]
        for _ in range(group['count']):
            row, = rng.choices(pool, weights=[weight for _, weight in pool])
            selected.add(row[0])
            pool.remove(row)
    return frozenset(selected)


def moon_maps(actors, week):
    result = {}
    for progress in actors.values():
        for key, (_, at) in progress['xiaoye_moon'].get(str(week), {}).items():
            mid = int(key)
            if mid in result:
                raise ValueError('枭野月食在同一位面重复激活')
            result[mid] = at
    return result


def battle_moon_maps(actors, week, battle):
    activated = moon_maps(actors, week)
    if battle == PRIOR:
        return activated
    mapping = _route_data()['moon']['final_maps']
    return {mapping[str(mid)]: at for mid, at in activated.items()}


def validate_moon(records):
    from social_state import _integer

    if type(records) is not dict:
        raise ValueError('无效枭野月食记录')
    for period, maps in records.items():
        if not _valid_week_key(period) or type(maps) is not dict or not maps:
            raise ValueError('无效枭野月食周期')
        week = int(period)
        candidates = {str(value): value for value in moon_candidates(week)}
        for mid, row in maps.items():
            if mid not in candidates or type(row) is not list or len(row) != 2:
                raise ValueError('无效枭野月食位面')
            area, at = row
            _integer(area, 1, 2**31 - 1, 'xiaoye_moon.area')
            _integer(at, 1, 2**31 - 1, 'xiaoye_moon.timestamp')
            if area not in routes()[0][candidates[mid]]['areas'] or not in_combat(PRIOR, week, at):
                raise ValueError('枭野月食触发据点或时间不符')


def validate_dkp(records, damage, actor):
    from social_state import _id_key, _integer

    if type(records) is not dict:
        raise ValueError('无效枭野DKP凭据')
    for period, bosses in records.items():
        if not _valid_week_key(period) or type(bosses) is not dict or not bosses:
            raise ValueError('无效枭野DKP周期')
        for area, row in bosses.items():
            if area not in damage_limits() or type(row) is not list or len(row) != 2:
                raise ValueError('无效枭野DKP首领')
            at, families = row
            battle = FINAL if area in final_occupy_rules() else PRIOR
            _integer(at, 1, 2**31 - 1, 'xiaoye_dkp.at')
            if not in_combat(battle, int(period), at) or type(families) is not dict or not families:
                raise ValueError('无效枭野DKP击败时间或帮派名单')
            seen = set()
            killer = False
            for guild, members in families.items():
                _id_key(guild, 'xiaoye_dkp.guild')
                if type(members) is not list or not 1 <= len(members) <= 180:
                    raise ValueError('无效枭野DKP帮派成员名单')
                for member in members:
                    _integer(member, 1, 2**64 - 1, 'xiaoye_dkp.member')
                    if member in seen:
                        raise ValueError('枭野DKP成员重复')
                    seen.add(member)
                if actor in members:
                    killer = damage.get(period, {}).get(guild, {}).get(area, (0,))[0] > 0
            if not killer:
                raise ValueError('枭野DKP凭据缺少击败者伤害')


def dkp_records(actors, guild, members, now, *, family=None):
    from family_dkp import rule_score

    scores = _route_data()['dkp']
    results = {member: [] for member in members}
    key = f'{guild:016x}'
    for social in actors.values():
        for bosses in social['xiaoye_dkp'].values():
            for area, (at, families) in bosses.items():
                if at > now:
                    continue
                battle = FINAL if area in final_occupy_rules() else PRIOR
                kind, _ = scores[str(battle)]
                score = rule_score(family, 12 + battle, at=at)
                if not score:
                    continue
                for member in families.get(key, ()):
                    if member in results:
                        results[member].append((at, kind, score))
    for records in results.values():
        records.sort(reverse=True)
    return results


@cache
def final_occupy_rules():
    return {area: rule for row in routes(FINAL)[0].values() for area, rule in row['occupy'].items()}


@cache
def _boss_data():
    path = Path(__file__).parent / 'static/social/family_xiaoye_bosses.json'
    return json.loads(path.read_bytes())


def scene(map_id):
    data = _boss_data()
    definitions, points = {}, []
    for area, npc, point, x, y, z, layer, heading in data['maps'][str(map_id)]['points']:
        key = str(npc)
        source = data['definitions'][key]
        attrs = dict(source['attributes'])
        definitions[key] = dict(name=source['name'], camp=source['camp'], nature=3, level=attrs['nLevel'],
                                hp=attrs['nMAX_HP'], attributes=attrs, native_verified=True, spawn_allowed=True,
                                original_definition=dict(attributes=attrs, source=source['offset']))
        points.append(dict(area_id=str(area), point_id=point, x=x, y=y, z=z, layer=layer,
                           heading_radians=radians(heading), template_id=npc, definition_key=key, respawn_seconds=None))
    return dict(points=points, definitions=definitions)


@cache
def damage_limits():
    data = _boss_data()
    return {str(area): (attrs['nMAX_HP'], attrs['nMAX_DINGLI'])
            for row in data['maps'].values() for area, npc, *_ in row['points']
            for attrs in [data['definitions'][str(npc)]['attributes']]}


def validate_damage(records):
    from social_state import _id_key, _integer

    if type(records) is not dict:
        raise ValueError('无效枭野争锋伤害记录')
    for week, guilds in records.items():
        if not _valid_week_key(week) or type(guilds) is not dict or not guilds:
            raise ValueError('无效枭野争锋伤害周期')
        for guild, areas in guilds.items():
            _id_key(guild, 'xiaoye_damage.guild')
            if type(areas) is not dict or not areas or areas.keys() - damage_limits().keys():
                raise ValueError('无效枭野争锋伤害区域')
            for area, row in areas.items():
                if type(row) is not list or len(row) != 2 or not any(row):
                    raise ValueError('无效枭野争锋伤害值')
                for amount, limit in zip(row, damage_limits()[area], strict=True):
                    _integer(amount, 0, limit, 'xiaoye_damage.amount')


def _valid_week_key(key):
    return (type(key) is str and key.isascii() and key.isdecimal() and len(key) <= 10
            and str(int(key)) == key and 0 < int(key) < 2**31 and week_start(int(key)) == int(key))


def validate_focus(areas, family):
    if (type(areas) is not list or len(areas) > FOCUS_SLOTS
            or any(type(area) is not int or area <= 0 for area in areas) or len(areas) != len(set(areas))):
        raise ValueError('无效枭野据点标记')
    if areas and (family is None or not any(battle_areas(battle, family['alliance']).issuperset(areas)
                                            for battle in (PRIOR, FINAL))):
        raise ValueError('枭野据点标记与帮派战场不一致')


def record_pvp_damage(social, attacker, identity, damage):
    if not damage:
        return
    _, week, guild, alliance = identity
    scores = social['xiaoye_pvp'].setdefault(str(week), {}).setdefault(f'{attacker:016x}', {})
    row = scores.setdefault(f'{guild:016x}', [alliance, 0])
    if row[0] != alliance:
        raise ValueError('枭野对战帮派与盟会记录不一致')
    row[1] += damage


def validate_pvp_damage(scored, actor):
    from social_state import _id_key, _integer

    if type(scored) is not dict:
        raise ValueError('无效枭野对战伤害记录')
    for week, attackers in scored.items():
        if not _valid_week_key(week) or type(attackers) is not dict or not attackers:
            raise ValueError('无效枭野对战伤害周期')
        for source, guilds in attackers.items():
            _id_key(source, 'xiaoye_pvp.source')
            if int(source, 16) == actor or type(guilds) is not dict or not guilds:
                raise ValueError('无效枭野对战伤害来源')
            for key, row in guilds.items():
                _id_key(key, 'xiaoye_pvp.guild')
                if type(row) is not list or len(row) != 2:
                    raise ValueError('无效枭野对战伤害明细')
                _integer(row[0], 5, 6, 'xiaoye_pvp.alliance')
                _integer(row[1], 1, 2**63 - 1, 'xiaoye_pvp.damage')


def validate_final_claims(records):
    from social_state import _integer

    if type(records) is not dict:
        raise ValueError('无效枭野决战归属记录')
    rules = final_occupy_rules()
    for period, areas in records.items():
        if not _valid_week_key(period) or type(areas) is not dict or not areas or areas.keys() - rules.keys():
            raise ValueError('无效枭野决战归属区域')
        week = int(period)
        for area, row in areas.items():
            if type(row) is not list or len(row) != 4:
                raise ValueError('无效枭野决战归属明细')
            damage, guild, started, defeated = row
            maximum = damage_limits()[area][0]
            _integer(damage, rules[area][1], maximum, 'xiaoye_final_claims.damage')
            _integer(guild, 1, 2**64 - 1, 'xiaoye_final_claims.guild')
            _integer(started, 1, 2**31 - 1, 'xiaoye_final_claims.started')
            _integer(defeated, 0, 2**31 - 1, 'xiaoye_final_claims.defeated')
            if (not in_combat(FINAL, week, started) or bool(defeated) != (damage == maximum)
                    or defeated and (defeated < started or not in_combat(FINAL, week, defeated))):
                raise ValueError('无效枭野决战归属时间')


def _final_claims(actors, week):
    claims = {}
    for social in actors.values():
        for area, row in social['xiaoye_final_claims'].get(str(week), {}).items():
            if area not in claims or row[0] > claims[area][0]:
                claims[area] = row
    return claims


def _advance_final_claim(actors, week, area, guild_key, damage, total, now, previous):
    scores = {guild_key: damage}
    for social in actors.values():
        for key, areas in social['xiaoye_damage'].get(str(week), {}).items():
            if area in areas:
                scores[key] = scores.get(key, 0) + areas[area][0]
    key = min(scores, key=lambda key: (-scores[key], key))
    if scores[key] < final_occupy_rules()[area][1]:
        return None
    guild = int(key, 16)
    started = previous[2] if previous and previous[1] == guild else now
    defeated = total == damage_limits()[area][0]
    if defeated or previous is None or previous[1] != guild:
        return [total, guild, started, now if defeated else 0]
    return None


def damage_totals(actors, week, map_id):
    by_area = {str(area): str(point) for area, _, point, *_ in _boss_data()['maps'][str(map_id)]['points']}
    totals = {}
    for social in actors.values():
        for areas in social['xiaoye_damage'].get(str(week), {}).values():
            for area in by_area.keys() & areas.keys():
                point = by_area[area]
                hp, dp = areas[area]
                old_hp, old_dp = totals.get(point, (0, 0))
                totals[point] = (old_hp + hp, old_dp + dp)
    return totals


def region_at(map_id, x, y):
    battle = battle_for_map(map_id)
    candidates = []
    for area, (cx, cy, *radius) in routes(battle)[0][map_id]['centers'].items():
        distance = (cx - x)**2 + (cy - y)**2
        if not radius or distance <= radius[0]**2:
            candidates.append((distance, int(area)))
    return min(candidates)[1] if candidates else 0


def _actor_damage(roles, families, actor, guild, damage):
    role = roles[actor]
    family = families.get(guild)
    return ActorDamage(actor, role['career'], role['name'], damage, guild, family['name'] if family else '')


def area_results(actors, families, roles, week, alliance, now, *, battle=PRIOR):
    allowed = {str(area) for area in battle_areas(battle, alliance)}
    contributions = {area: {} for area in allowed}
    for actor, social in actors.items():
        for key, areas in social['xiaoye_damage'].get(str(week), {}).items():
            guild = int(key, 16)
            for area in allowed & areas.keys():
                damage = areas[area][0]
                if damage:
                    contributions[area].setdefault(guild, []).append(_actor_damage(roles, families, actor, guild, damage))
    combat = in_combat(battle, week, now)
    ended = now >= week + 2 * DAY + PRIOR_COMBAT_END
    claims = _final_claims(actors, week) if battle == FINAL else {}
    final_deadline = week + 2 * DAY + WINDOWS[FINAL][2] - 60
    results = {}
    for area, grouped in contributions.items():
        actor_rank = sorted((row for rows in grouped.values() for row in rows),
                            key=lambda row: (-row.damage, row.actor, row.guild))
        guild_rank = []
        for guild, rows in grouped.items():
            family = families.get(guild)
            top = min(rows, key=lambda row: (-row.damage, row.actor))
            leader = family['leader'] if family else 0
            faction = alliance if battle == PRIOR else family['alliance'] if family else 0
            guild_rank.append(GuildDamage(guild, top.guild_name, sum(row.damage for row in rows), top,
                                          faction, leader, roles[leader]['name'] if leader else ''))
        guild_rank.sort(key=lambda row: (-row.damage, row.guild))
        maximum = damage_limits()[area][0]
        damage = sum(row.damage for row in guild_rank)
        status = 2 if battle == PRIOR and damage and (damage >= maximum or ended) else int(combat)
        since = 0
        claim = claims.get(area)
        if claim and guild_rank and claim[1] == guild_rank[0].guild:
            _, _, since, defeated = claim
            confirmed = max(defeated, since + final_occupy_rules()[area][0])
            if defeated and damage == maximum and confirmed <= min(now, final_deadline):
                status = 2
        results[int(area)] = AreaResult(status, maximum, damage, tuple(actor_rank), tuple(guild_rank), since)
    return results


def final_damage(actors, roles, week):
    week = str(week)
    final_areas = final_occupy_rules()
    guild_damage = {5: {}, 6: {}}
    for actor, social in actors.items():
        alliance = social['alliance_id']
        if alliance in guild_damage:
            for key, areas in social['xiaoye_damage'].get(week, {}).items():
                damage = sum(areas[area][0] for area in areas.keys() & final_areas.keys())
                if damage:
                    scores = guild_damage[alliance].setdefault(int(key, 16), {})
                    scores[actor] = scores.get(actor, 0) + damage
        for source, guilds in social['xiaoye_pvp'].get(week, {}).items():
            attacker = int(source, 16)
            if attacker in roles:
                for key, (side, damage) in guilds.items():
                    scores = guild_damage[side].setdefault(int(key, 16), {})
                    scores[attacker] = scores.get(attacker, 0) + damage
    return guild_damage


def final_rank(actors, families, roles, now):
    week = report_week(FINAL, now)
    minimum = _route_data()['final_rank']['minimum']
    guild_damage = final_damage(actors, roles, week)
    factions, participants = [], []
    for alliance in (5, 6):
        guilds = []
        total_damage = 0
        actor_damage = {}
        side = guild_damage[alliance]
        for guild, scores in side.items():
            total_damage += sum(scores.values())
            for actor, damage in scores.items():
                actor_damage.setdefault(actor, {})[guild] = damage
        for guild, amount in ranked_guilds(side):
            scores = side[guild]
            top_actor = min(scores, key=lambda actor: (-scores[actor], actor))
            top = _actor_damage(roles, families, top_actor, guild, scores[top_actor])
            family = families.get(guild)
            leader = family['leader'] if family else 0
            guilds.append(GuildDamage(guild, top.guild_name, amount, top, alliance,
                                      leader, roles[leader]['name'] if leader else ''))
        guild_ranks = {row.guild: index for index, row in enumerate(guilds, 1)}
        individuals = []
        for actor, scores in actor_damage.items():
            guild = min(scores, key=lambda guild: (-scores[guild], guild))
            damage = sum(scores.values())
            participants.append((actor, damage, guild_ranks.get(guild, 0)))
            if damage >= minimum:
                individuals.append(_actor_damage(roles, families, actor, guild, damage))
        individuals.sort(key=lambda row: (-row.damage, row.actor))
        factions.append(FactionRank(total_damage, tuple(guilds[:20]), tuple(individuals[:100])))
    participants.sort(key=lambda row: (-row[1], row[0]))
    return FinalRank(minimum, tuple(factions), tuple(participants[:1000]))


def ranked_guilds(damage):
    minimum = _route_data()['final_rank']['minimum']
    totals = [(guild, sum(scores.values())) for guild, scores in damage.items()]
    return sorted(((guild, total) for guild, total in totals if total >= minimum),
                  key=lambda row: (-row[1], row[0]))


def _dkp_attendees(owner, families, now):
    from native_raid_team import RaidTeam

    map_id, week, guild = owner.xiaoye_scope
    is_final = battle_for_map(map_id) == FINAL
    team = owner.c.team
    present = (team.registry.scene_actors(map_id, instance_id(map_id, week), week)
               if isinstance(team, RaidTeam) else set())
    present.add(owner.mall.actor)
    participants = {}
    for family in families.values():
        if not is_final and family['alliance'] != families[guild]['alliance']:
            continue
        members = sorted(member['id'] for member in family['members']
                         if member['id'] in present and member['joined_at'] <= now
                         and (not is_final or member['id'] in family['elites']))
        if members:
            participants[f"{family['id']:016x}"] = members
    return participants


def capture_damage(owner, proposed, world):
    from family_haihe import damage_deltas

    hits = damage_deltas(owner, world, owner.points)
    if not hits:
        return False
    owner.store.assert_current_save()
    snapshot = owner.c.social.xiaoye_damage_snapshot(owner.xiaoye_scope)
    if snapshot is None:
        raise ValueError('枭野战斗阶段已结束')
    now, actors, totals, families = snapshot
    map_id, week, guild = owner.xiaoye_scope
    is_final = battle_for_map(map_id) == FINAL
    claims = _final_claims(actors, week) if is_final else {}
    moon_pending = not is_final and map_id in moon_candidates(week) and map_id not in moon_maps(actors, week)
    moon_percent = _route_data()['moon']['health_percent']
    guild_key = f'{guild:016x}'
    saved = proposed.social['xiaoye_damage'].setdefault(str(week), {}).setdefault(guild_key, {})
    stamp = {}
    participants = None
    for point, (hp, dp) in hits.items():
        area = owner.points[point]['area_id']
        entry = owner.entries[point]
        missing_hp, missing_dp = totals.get(point, (0, 0))
        if (entry['hp'][0], entry['dingli'][0]) != (entry['hp'][1] - missing_hp, entry['dingli'][1] - missing_dp):
            raise ValueError('枭野首领气血或定力已变化')
        old_hp, old_dp = saved.get(area, (0, 0))
        saved[area] = [old_hp + hp, old_dp + dp]
        if hp and missing_hp + hp == entry['hp'][1]:
            if participants is None:
                participants = _dkp_attendees(owner, families, now)
            proposed.social['xiaoye_dkp'].setdefault(str(week), {})[area] = [now, participants]
        if is_final and hp:
            claim = _advance_final_claim(actors, week, area, guild_key, hp, missing_hp + hp, now, claims.get(area))
            if claim is not None:
                proposed.social['xiaoye_final_claims'].setdefault(str(week), {})[area] = claim
        if moon_pending:
            lost_threshold = entry['hp'][1] * (100 - moon_percent)
            if missing_hp * 100 < lost_threshold <= (missing_hp + hp) * 100:
                proposed.social['xiaoye_moon'].setdefault(str(week), {})[str(map_id)] = [int(area), now]
                moon_pending = False
        stamp[point] = (hits[point], tuple(saved[area]))
    world['xiaoye_commit'] = stamp
    return True


def require_damage(owner, world):
    from family_haihe import damage_deltas

    hits = damage_deltas(owner, world, owner.points)
    if hits:
        _, week, guild = owner.xiaoye_scope
        saved = owner.store.state.social['xiaoye_damage'].get(str(week), {}).get(f'{guild:016x}', {})
        stamp = {point: (value, tuple(saved.get(owner.points[point]['area_id'], ()))) for point, value in hits.items()}
        if world.get('xiaoye_commit') != stamp:
            raise ValueError('枭野争锋首领伤害尚未保存')


def instance_id(map_id, week):
    stage_name = 'final' if battle_for_map(map_id) == FINAL else 'prior'
    return int.from_bytes(sha256(f'family-xiaoye-{stage_name}:{week}:{map_id}'.encode('ascii')).digest()[:8], 'big') or 1


def destination(battle, mode, param, alliance):
    maps, transfers = routes(battle)
    if mode == 0:
        point = transfers.get(param)
    else:
        point = next((point for point in transfers.values() if point[0] == param), None)
    if point is None or battle == PRIOR and maps[point[0]]['alliance'] != alliance:
        raise ValueError('请选择本盟会的枭野争锋地图或传送点。' if battle == PRIOR else '请选择枭野决战地图或传送点。')
    map_id, x, y = point
    return dict(map_id=map_id, x=x, y=y, z=0, layer=0, direction=0)


def nearest_transfer(battle, map_id, x, y):
    return min(((px - x)**2 + (py - y)**2, transfer)
               for transfer, (mid, px, py) in routes(battle)[1].items() if mid == map_id)[1]


def decode_request(mid, inner, actor):
    body = request_body(mid, inner)
    size = {ENTER_REQ: 12, MAP_REQ: 8, FOCUS_REQ: 16}.get(mid, 4)
    if len(body) != size or struct.unpack_from('>Q', inner, 16)[0] != actor:
        raise ValueError('无效枭野请求')
    values = struct.unpack('>' + 'i' * (size // 4), body)
    battle = values[0]
    if battle not in (PRIOR, FINAL) or (mid in (JOIN_REQ, REMIND_REQ, FINAL_RANK_REQ) and battle != 0):
        raise ValueError('无效枭野活动类型')
    if mid == ENTER_REQ and (values[1] not in (0, 1) or values[2] <= 0):
        raise ValueError('无效枭野入场参数')
    return values


def _area_row(area, result):
    # The original decoder always consumes three actor slots and five family slots.
    empty_actor = bytes(12) + cs(b'') + bytes(16) + cs(b'')
    actors, guilds = result.actors[:3], result.guilds[:5]
    owner = result.owner
    body = bytearray(struct.pack('>iBQ', area, result.status, owner.guild if owner else 0))
    body += cs(owner.name.encode() if owner else b'')
    body += struct.pack('>iQi', owner.alliance if owner else 0, owner.leader if owner else 0, len(actors))
    body += b''.join(_actor_row(row) for row in actors)
    body += empty_actor * (3 - len(actors))
    body += struct.pack('>i5Qi', len(guilds), *(row.guild for row in guilds), *([0] * (5 - len(guilds))), 0)
    return body


def build_query(battle, report):
    current = stage(battle, report.now)
    if battle == FINAL and not report.moon:
        current = 0
    maps = [(mid, row['areas']) for mid, row in routes(battle)[0].items() if row['areas'][0] in report.areas]
    body = bytearray(struct.pack('>iiiiBii', 0, battle, 0, report.now, bool(current), current, len(maps)))
    for map_id, areas in maps:
        moon_at = report.moon.get(map_id, 0)
        body += struct.pack('>iQiBiiBi', map_id, instance_id(map_id, report.week), 0, bool(moon_at), moon_at, 0, 0, len(areas))
        body += b''.join(_area_row(area, report.areas[area]) for area in areas)
        body += struct.pack('>iB', 0, 0)
    body += struct.pack('>QQB', 0, 0, report.joined)
    body += _focus_slots(report.family['xiaoye_focus'] if report.family else ())
    body += struct.pack('>BQQ', 0, 0, 0)
    return response(QUERY_RSP, bytes(body))


def build_occupy_notice(area, result):
    return response(OCCUPY_NTF, bytes(_area_row(area, result)))


def build_prior_weather(*, moon, transition):
    weather = BLOODMOON if moon else SUNNY
    # 3B0D290: current, transition, NPC effect time, and one forecast weather.
    return response(WEATHER_NOTIFY, struct.pack('>5i', weather, transition, 0, 1, weather))


def build_map_population(battle, map_id, families=(), *, error=0):
    families = families[:5]
    empty = bytes(8) + cs(b'') + bytes(8)
    body = bytearray(struct.pack('>iii', error, battle, map_id))
    for family, name, count, alliance in families:
        body += struct.pack('>Q', family) + cs(name.encode()) + struct.pack('>ii', count, alliance)
    body += empty * (5 - len(families))
    return response(MAP_RSP, bytes(body))


def build_full_areas(report):
    body = struct.pack('>i', len(report.areas))
    body += b''.join(_area_row(area, result) for area, result in sorted(report.areas.items()))
    return response(FULL_AREA_RSP, body)


def _guild_row(row):
    if row is None:
        return bytes(8) + cs(b'') + bytes(24) + cs(b'') * 2
    return (struct.pack('>Q', row.guild) + cs(row.name.encode())
            + struct.pack('>QQQ', row.damage, row.top.actor, row.top.damage)
            + cs(row.top.name.encode()) + cs(row.leader_name.encode()))


def _actor_row(row):
    return (struct.pack('>Qi', row.actor, row.career) + cs(row.name.encode())
            + struct.pack('>QQ', row.damage, row.guild) + cs(row.guild_name.encode()))


def build_final_rank(report):
    tianfeng, qinglong = report.factions
    body = bytearray(struct.pack('>QQQ', report.minimum, tianfeng.total, qinglong.total))
    for side in report.factions:
        body += struct.pack('>i', len(side.guilds))
        body += b''.join(_guild_row(row) for row in side.guilds)
        body += struct.pack('>i', len(side.actors))
        body += b''.join(_actor_row(row) for row in side.actors)
    mini = bytearray(struct.pack('>i', len(report.participants)))
    mini += b''.join(struct.pack('>QQi', *row) for row in report.participants)
    mini += struct.pack('>Q', report.minimum)
    return [response(FINAL_RANK_MINI, bytes(mini)), response(FINAL_RANK_RSP, bytes(body))]


def build_damage_board(report, map_id=0, area=0, *, error=0):
    result = report.areas.get(area)
    guilds = result.guilds if result else ()
    own = next((row for row in guilds if row.guild == report.family['id']), None)
    body = bytearray(struct.pack('>iii', error, area, len(guilds[:5])))
    body += b''.join(_guild_row(row) for row in guilds[:5])
    body += _guild_row(own)
    body += struct.pack('>Q', result.damage if result else 0)
    battle = battle_for_map(map_id)
    if battle == FINAL:
        since = result.claim_since if result else 0
        body += _guild_row(guilds[0] if since else None)
        body += struct.pack('>i', since)
    else:
        body += _guild_row(result.owner if result else None)
        body += struct.pack('>i', report.now)
    areas = routes(battle)[0][map_id]['areas'] if map_id else ()
    body += struct.pack('>i', len(areas))
    for key in areas:
        row = report.areas[key]
        body += struct.pack('>iii', key, max(0, row.maximum - row.damage), row.maximum)
    return response(DAMAGE_RSP, bytes(body))


def build_join_result(battle, error=0):
    return response(JOIN_RSP, struct.pack('>ii', error, battle))


def build_enter_result(battle, error=0):
    return response(ENTER_RSP, struct.pack('>ii', error, battle))


def _focus_slots(areas):
    return struct.pack('>3i', *areas, *([0] * (FOCUS_SLOTS - len(areas))))


def build_focus_result(battle, areas=(), *, error=0):
    return response(FOCUS_RSP, struct.pack('>ii', error, battle) + _focus_slots(areas))


def build_focus_notice(areas):
    return response(FAMILY_BC, struct.pack('>i', 3) + _focus_slots(areas))


def build_gather_result(battle, error=0):
    return response(GATHER_RSP, struct.pack('>ii', error, battle))


def build_gather_notice(battle, actor, transfer):
    return response(FAMILY_BC, struct.pack('>iiQi', 1, battle, actor, transfer))


def build_remind_result(error=0):
    return response(REMIND_RSP, struct.pack('>ii', PRIOR, error))


def build_remind_notice():
    return response(REMIND_NTF, struct.pack('>i', PRIOR))


def build_leave_result(battle, error=0):
    return response(LEAVE_RSP, struct.pack('>ii', battle, error))
