"""天地风云联赛的赛季、报名窗口和原客户端协议。"""
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import struct

from actor_activity_state import DAY
from build_create_role_probe import cs
from family_league_schedule import first_pairs, score_code
from skill_protocol import response
from weekly_calendar_state import LOCAL_TIME, week_start


QUERY_REQ, QUERY_RSP = 0x26ca, 0x26cb
ENTER_REQ, ENTER_RSP = 0x26c8, 0x26c9
INFO_REQ, INFO_RSP = 0x26cc, 0x26cd
MINIMAP_REQ, MINIMAP_RSP = 0x2624, 0x2625
APPLY_REQ, APPLY_RSP = 0x26ce, 0x26cf
TEND_REQ, TEND_RSP = 0x26df, 0x26e0
REQUESTS = frozenset((QUERY_REQ, INFO_REQ, APPLY_REQ, TEND_REQ))
MIN_LEVEL, MIN_GUILD_LEVEL, MIN_HEALTH = 105, 6, 8000
MAX_APPLICATIONS = 1300 + 100
TENDENCIES = (0, 1, 2)
DRAW_OFFSET = 5 * DAY + 19 * 3600
LOCAL_WORLD = 1
PLANE, MAP, EVENT = 700254, 240165, 50003
MEMBER_AGE = 6 * DAY
EARLY_DUTIES = frozenset((1, 2, 3, 12, 13))
# Activity 1296 opens at 20:03. The normal calendar slot is 20:05–20:35.
EARLY_ENTRY = 5 * DAY + 20 * 3600 + 3 * 60
NORMAL_ENTRY = EARLY_ENTRY + 2 * 60
FIRST_START = NORMAL_ENTRY + 5 * 60
FIRST_END = FIRST_START + 25 * 60
FIRST_CLOSE = FIRST_END + 7 * 60
# Activity 1297 runs 20:43–21:22. Its calendar slot is 20:45–21:15.
ROUND_GAP = 40 * 60
SECOND_EARLY_ENTRY = EARLY_ENTRY + ROUND_GAP
SECOND_END = FIRST_END + ROUND_GAP
ROUND_WINDOWS = ((EARLY_ENTRY, NORMAL_ENTRY, FIRST_START, FIRST_END, FIRST_CLOSE),
                 tuple(offset + ROUND_GAP for offset in (EARLY_ENTRY, NORMAL_ENTRY, FIRST_START, FIRST_END, FIRST_CLOSE)))
ROUND2_SAVE_VERSION = 144
PLAYOFF_SAVE_VERSION = 147
BYE_SAVE_VERSION = 227
# Outer team areas 300014 (blue) and 300012 (red), DesignerStats frame 176461678.
START_POINTS = ((62670, 60060), (143800, 144700))
COACH, COACH_RETURN = 800020, 80002000
COACH_POINTS = ((180, 120608, 125329), (181, 83497, 78818), (333, 142263, 146023), (334, 61207, 61397))
SHOW_BASES, SHOW_TIMER, START_NOTICE, CLOSE_NOTICE = 691659, 701187, 651692, 698055
RETURN_NOTICE = 695873
BYE_NOTICE, BYE_HONOR = 657276, 20
REVIVE_SECONDS, REVIVE_NOTICE = 15, 656144
KILL_HONOR, KILL_NOTICE = 3, 656175
PVP_POLICY = 'family league'


@dataclass(frozen=True)
class Season:
    id: int
    starts: int
    regular_ends: int
    playoff_starts: int
    ends: int
    tend_ends: int

    def applying(self, now):
        # Activity 1300 and the description of registration after the second round.
        return self.regular_week(now) and 12 * 3600 <= now - week_start(now) < DRAW_OFFSET

    def regular_week(self, now):
        return self.starts <= now <= self.regular_ends or self.playoff_starts <= now <= self.ends

    def selecting(self, now):
        return self.starts <= now < self.tend_ends


def _local_stamp(value):
    return int(datetime.fromisoformat(value).replace(tzinfo=LOCAL_TIME).timestamp())


# The previous runtime used the Contest_Test table. Keep its date ranges for
# validating existing role saves.
LEGACY_SEASONS = {
    str(i): Season(i, *map(_local_stamp, row))
    for i, row in enumerate((
        ('2023-03-20', '2023-06-24 23:59:59', '2023-07-10', '2023-08-19 23:59:59', '2023-04-20'),
        ('2023-09-18', '2024-01-20 23:59:59', '2024-02-05', '2024-03-16 23:59:59', '2023-10-18'),
        ('2024-04-01', '2024-06-22 23:59:59', '2024-07-08', '2024-08-31 23:59:59', '2024-05-01'),
        ('2024-09-16', '2025-01-04 23:59:59', '2025-01-20', '2025-03-15 23:59:59', '2024-10-16'),
        ('2025-04-14', '2025-07-19 23:59:59', '2025-07-21', '2025-08-30 23:59:59', '2025-04-19 19:00'),
        ('2025-10-06', '2026-01-24 23:59:59', '2026-02-09', '2026-03-21 23:59:59', '2025-10-11 19:00'),
        ('2026-04-20', '2026-07-11 23:59:59', '2026-07-13', '2026-08-22 23:59:59', '2026-04-25 19:00'),
        ('2026-09-21', '2027-01-16 23:59:59', '2027-02-01', '2027-03-13 23:59:59', '2026-09-26 19:00'),
    ), 1)
}


# Data/Table/FamilyTable/FamilyTourmentSeasonCfgTable.xml, SFC block 363205255.
# The fourth season has September 31 in the source, carried into October 1.
SEASONS = {
    str(i): Season(i, *map(_local_stamp, row))
    for i, row in enumerate((
        ('2023-04-03', '2023-07-08 23:59:59', '2023-07-24', '2023-09-02 23:59:59', '2023-04-04'),
        ('2023-10-02', '2024-02-03 23:59:59', '2024-02-19', '2024-03-30 23:59:59', '2023-11-03'),
        ('2024-04-15', '2024-07-06 23:59:59', '2024-07-22', '2024-09-14 23:59:59', '2024-04-25'),
        ('2024-09-30', '2025-01-18 23:59:59', '2025-02-03', '2025-03-29 23:59:59', '2024-10-01'),
        ('2025-04-21', '2025-08-02 23:59:59', '2025-08-04', '2025-09-13 23:59:59', '2025-04-26 19:00'),
        ('2025-10-20', '2026-02-07 23:59:59', '2026-02-23', '2026-04-04 23:59:59', '2025-10-25 19:00'),
        ('2026-05-04', '2026-07-25 23:59:59', '2026-07-27', '2026-09-05 23:59:59', '2026-05-09 19:00'),
        ('2026-10-12', '2027-01-30 23:59:59', '2027-02-15', '2027-03-27 23:59:59', '2026-10-17 19:00'),
    ), 1)
}


def season_at(now):
    return next((season for season in SEASONS.values() if season.starts <= now <= season.ends), None)


def saved_battle_at(starts, *, playoff=False):
    if playoff:
        return any(season.playoff_starts <= starts <= season.ends for season in SEASONS.values())
    return (any(season.regular_week(starts) for season in SEASONS.values())
            or any(season.starts <= starts <= season.regular_ends for season in LEGACY_SEASONS.values()))


def first_round_id(week, pair):
    return round_id(week, pair, 1)


def round_id(week, pair, round_no, *, playoff=False):
    phases = ((b'family-league-first\0', b'family-league-second\0'),
              (b'family-league-playoff-first\0', b'family-league-playoff-second\0'))
    tag = phases[playoff][round_no - 1]
    value = sha256(tag + struct.pack('>IQQ', week, *pair)).digest()
    return int.from_bytes(value[:8], 'big') or 1


def round_phase(week, now, round_no):
    early, _, starts, ends, closes = ROUND_WINDOWS[round_no - 1]
    elapsed = now - week
    if early <= elapsed < closes:
        if elapsed >= ends:
            return 3
        return 1 if elapsed < starts else 2
    return 0


def battle_clock(week, now, damage, *, round_no=1, bye=False):
    from family_league_towers import base_fallen_at

    _, _, starts, ends, closes = ROUND_WINDOWS[round_no - 1]
    ended = week + starts if bye else base_fallen_at(damage) or week + ends
    closed = ended + closes - ends
    if now >= ended:
        return (3 if now < closed else 0), ended, closed
    return round_phase(week, now, round_no), ended, closed


def destination(side):
    x, y = START_POINTS[side - 1]
    return dict(map_id=MAP, x=x, y=y, z=0, layer=0, direction=0.)


@dataclass(frozen=True)
class CombatSide:
    instance: int
    week: int
    pair: tuple
    side: int
    alliance: int
    round_no: int = 1
    playoff: bool = False

    @property
    def guild(self):
        return self.pair[self.side - 1]

    @classmethod
    def from_context(cls, context, alliance):
        match = context['league_match']
        return cls(context['id'], context['created'], tuple(match['pair']), match['side'], alliance,
                   match.get('round', 1), match.get('playoff', False))


def pvp_identity(host, *, verify_result=False):
    travel = host.store.state.travel
    context = travel['instance']
    if (not context or 'league_match' not in context or not context['league_match']['pair'][1]
            or context['phase'] != 'active' or travel['pending']
            or host.map_id != MAP or host.league_decided
            or round_phase(context['created'], int(host.store.wall_clock()), context['league_match'].get('round', 1)) != 2):
        return None
    social = host.store.state.social
    identity = CombatSide.from_context(context, social['alliance_id'])
    if verify_result and host.c.social.league_base_destroyed(identity.instance):
        return None
    return identity if social['family_id'] == identity.guild else None


def participant(social, side, *, gongli=None, level=None):
    entry = dict(week=side.week, pair=list(side.pair), side=side.side, sources={})
    if side.round_no == 2:
        entry['round'] = 2
    if side.playoff:
        entry['playoff'] = True
    row = social['league_hits'].setdefault(str(side.instance), entry)
    if (row['week'], tuple(row['pair']), row['side'], row.get('round', 1), row.get('playoff', False)) != (
            side.week, side.pair, side.side, side.round_no, side.playoff):
        raise ValueError('天地风云联赛参赛记录与当前阵营不一致。')
    if gongli is not None:
        row.setdefault('gongli', gongli)
    if level is not None:
        row.setdefault('level', level)
    return row['sources']


def record_hit(social, attacker, defender, damage, defeated):
    if not damage:
        return
    score = participant(social, defender).setdefault(f'{attacker:016x}', [0, 0])
    score[0] += damage
    score[1] += int(defeated)


def combat_stats(records):
    team_kills = [0, 0]
    kills, deaths = {}, {}
    for target, (_, row) in records.items():
        deaths[target] = sum(hit[1] for hit in row['sources'].values())
        for source, (_, defeated) in row['sources'].items():
            actor = int(source, 16)
            if (actor >> 48) & 15 == 1:
                team_kills[2 - row['side']] += defeated
                kills[actor] = kills.get(actor, 0) + defeated
    actors = {}
    for actor, (career, row) in records.items():
        slots = [0] * 40
        slots[0], slots[2] = kills.get(actor, 0), deaths[actor]
        slots[7] = slots[0] * KILL_HONOR
        slots[9] = slots[14] = row['side']
        slots[16] = career
        actors[actor] = slots
    return tuple(team_kills), actors


def build_transport(error, opponent=None, *, stage=0, zone=0):
    if opponent is None:
        body = struct.pack('>i', error) + bytes(25) + cs(b'') + cs(b'')
    else:
        body = struct.pack('>iiQiBii', error, LOCAL_WORLD, opponent['id'], LOCAL_WORLD,
                           opponent['alliance'], opponent['level'], opponent['logo'])
        body += cs(opponent['word'].encode('utf-8')) + cs(opponent['name'].encode('utf-8'))
    body += struct.pack('>iiB', stage, zone, 0)
    return response(ENTER_RSP, body)


def build_minimap(teams, enemies):
    # The original 39EE780 decoder accepts two vectors of up to 150 actors.
    body = b''
    for actors in (teams, enemies):
        actors = sorted(actors)[:150]
        body += struct.pack('>i', len(actors))
        for actor, name, x, y, guild in actors:
            body += struct.pack('>Q', actor) + cs(name.encode('utf-8')) + struct.pack('>iiQ', x, y, guild)
    return response(MINIMAP_RSP, body)


def battle_result(battle, *, bye=False):
    from family_league_towers import BASES, rank

    stats, damage, gongli = battle
    winner = 1 if bye else rank(stats, damage, gongli)
    blue, red = (damage.get(point, (0, 0, 0))[0] for point in BASES)
    margin = red - blue
    return score_code(winner, margin), margin


def build_event(week, now, battle, *, round_no=1, cannon_points=(), bye=False):
    from static.dungeons.designer_event_protocol import full_data
    from family_league_towers import BASES, TARGETS, rank
    from family_league_shades import active_points

    stats, damage, gongli = battle
    phase, ended, closed = battle_clock(week, now, damage, round_no=round_no, bye=bye)
    opens, _, starts, _, _ = ROUND_WINDOWS[round_no - 1]
    team_kills, actors = stats
    event_slots = [0] * 32
    custom_rows = []
    shade_points = active_points(week, round_no, now) if phase == 2 else ()
    for point, target in TARGETS.items():
        if not target.panel_slot:
            continue
        if target.kind == 'unmatched' and point not in shade_points:
            continue
        lost_hp, _, defeated = damage.get(point, (0, 0, 0))
        custom_rows.append((target.panel_slot, (target.panel_slot, target.hp-lost_hp, target.hp, *(0,)*7)))
        if defeated and target.side:
            event_slots[24+target.side] += 1
    for index, point in enumerate(BASES):
        maximum = TARGETS[point].hp
        event_slots[index] = maximum - damage.get(point, (0, 0, 0))[0]
        event_slots[30+index] = maximum
    if phase == 2:
        from family_league_cannons import panel_rows
        custom_rows.extend(panel_rows(cannon_points))
    event_slots[2] = phase
    event_slots[3:5] = team_kills
    if phase == 3:
        event_slots[10] = 1 if bye else rank(stats, damage, gongli)
        if bye:
            actors = {actor: [*slots[:7], BYE_HONOR, *slots[8:]] for actor, slots in actors.items()}
    event_slots[9] = -1
    event_slots[15] = max(0, min(now, ended) - week - starts)
    event_slots[22] = max(0, (closed if phase == 3 else week + starts) - now)
    return full_data(EVENT, week + opens, event_ints=event_slots, actor_rows=sorted(actors.items()),
                     custom_rows=custom_rows)


def build_query(applied, full, playoff, *, error=0):
    return response(QUERY_RSP, struct.pack('>iBBBB', error, applied, full, playoff, 0))


def _group_members(guilds, table=(), moves=(), stage=0):
    # The original decoder always consumes four self-team member slots.
    empty_member = bytes(12) + cs(b'') + bytes(4) + cs(b'') + bytes(9)
    if table:
        guilds = sorted(guilds, key=lambda row: (-table[row['id']][0], -table[row['id']][1]))
    body = b''
    for row in guilds:
        guild = row['id']
        points, margin = table[guild][:2] if table else (0, 0)
        target = moves[guild] if guild in moves else stage
        movement = 2 if target < stage else 3 if target > stage else 0
        body += struct.pack('>iQ', LOCAL_WORLD, guild) + cs(row['name'].encode('utf-8'))
        body += struct.pack('>i', row['logo']) + cs(row['word'].encode('utf-8'))
        body += struct.pack('>iBi', points, movement, margin)
    return body + empty_member * (4 - len(guilds))


def build_info(playoff, week=0, groups=(), own=None, *, rounds=(), table=(), moves=(), qualified=False, error=0):
    if own is None:
        body = struct.pack('>5i3B2i', error, 0, 0, week, 0, playoff, qualified, 0, 0, 0)
        return response(INFO_RSP, body + bytes(8) + _group_members(()) + b'\0')
    zone, stage, team, guilds = (own[key] for key in ('zone', 'stage', 'team', 'guilds'))
    stages = {}
    for group in groups:
        if group['zone'] == zone:
            stages.setdefault(group['stage'], []).append(_group_members(group['guilds'], table, moves, group['stage']))
    body = struct.pack('>iii', 0, 0, len(stages))
    for stage_id, teams in stages.items():
        body += struct.pack('>ii', stage_id, len(teams)) + b''.join(teams)
    body += struct.pack('>ii3B2i', week, 0, playoff, qualified, 1, stage, team)
    rounds = rounds or (tuple((blue, red, 0) for blue, red in first_pairs(guilds)),)
    body += struct.pack('>ii', stage, len(rounds))
    body += b''.join(struct.pack('>QQB', *match[:3]) for matches in rounds for match in matches)
    return response(INFO_RSP, body + _group_members(guilds, table, moves, stage) + bytes((zone,)))


def build_result(mid, error, tendency=0):
    if mid == APPLY_REQ:
        return response(APPLY_RSP, struct.pack('>i', error))
    return response(TEND_RSP, struct.pack('>iB', error, tendency))
