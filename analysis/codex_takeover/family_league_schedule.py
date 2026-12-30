"""天地风云联赛的共享周对阵。"""
from collections import defaultdict
from fractions import Fraction
import json
import os
from pathlib import Path
import tempfile

from native_inventory_store import no_duplicate_keys


SCHEMA = 'tianya-offline-family-league-week'
_MISSING = object()
# FamilyTourmentTable: one group per stage, except 日阶 (172 groups).
LAST_STAGE = {1: 7, 2: 8}
MAX_DAY_GROUPS = 172


def _power_key(row):
    return -row['top_power'], row['id']


def _seed_key(row):
    return -Fraction(row['total_power'], row['members']), row['id']


def seed_groups(candidates):
    """前80人总功力分赛区，各小组按帮众平均功力确定首轮种子。"""
    by_power = sorted(candidates, key=_power_key)
    qualifier = [row for row in by_power if row['tendency'] == 1][:32]
    chosen = {row['id'] for row in qualifier}
    qualifier.extend([row for row in by_power if row['id'] not in chosen][:32 - len(qualifier)])
    chosen = {row['id'] for row in qualifier}
    entertainment = [row for row in by_power if row['id'] not in chosen]
    groups = []
    for zone, rows in ((1, qualifier), (2, entertainment)):
        rows.sort(key=_power_key)
        for offset in range(0, len(rows), 4):
            group = sorted(rows[offset:offset + 4], key=_seed_key)
            index = offset // 4
            groups.append(dict(zone=zone, stage=min(index, 8), team=max(index - 8, 0), guilds=group))
    return groups


def first_pairs(guilds):
    seeds = [row['id'] for row in guilds]
    if len(seeds) == 2:
        return ((seeds[0], seeds[1]), (0, 0))
    seeds.extend([0] * (4 - len(seeds)))
    return ((seeds[0], seeds[3]), (seeds[1], seeds[2]))


def second_pairs(matches):
    winners, losers = [], []
    for blue, red, code, _ in matches:
        # A complete tie stays a draw on the panel. The higher draw seed
        # advances to the winners' pairing when the bracket needs an order.
        if 5 <= code <= 8:
            blue, red = red, blue
        winners.append(blue)
        losers.append(red)
    return tuple(tuple(sorted(pair, key=lambda guild: guild == 0)) for pair in (winners, losers))


def score_code(winner, margin):
    if winner == 3:
        return 9
    return 1 + 4 * (winner == 2) + sum(abs(margin) < limit for limit in (150000, 100000, 50000))


def standings(groups, rounds):
    table = {row['id']: [0, 0, 0] for group in groups for row in group['guilds']}
    for matches in rounds:
        for fixtures in matches:
            for blue, red, score, margin in fixtures:
                if margin is None:
                    continue
                if blue:
                    table[blue][1] += margin
                if red:
                    table[red][1] -= margin
                if not blue or score == 9:
                    continue
                winner, loser = (red, blue) if 5 <= score <= 8 else (blue, red)
                table[winner][0] += 3
                if loser:
                    table[loser][2] += 1
    return table


def shifts(groups, table, enrolled):
    candidates = defaultdict(list)
    for group in groups:
        candidates[group['zone'], group['stage']].extend(row for row in group['guilds'] if row['id'] in enrolled)

    population = defaultdict(int, {place: len(rows) for place, rows in candidates.items()})
    moves = {}
    pending = []
    for zone, last in LAST_STAGE.items():
        for stage in range(last):
            upper, lower = (zone, stage), (zone, stage + 1)
            promoted = min((row for row in candidates[lower] if table[row['id']][0] == 6),
                           key=lambda row: (-table[row['id']][1], _power_key(row)), default=None)
            demoted = min((row for row in candidates[upper] if table[row['id']][2] == 2),
                          key=lambda row: (table[row['id']][1], row['top_power'], row['id']), default=None)
            if promoted and demoted:
                moves[promoted['id']] = upper[1]
                moves[demoted['id']] = lower[1]
            elif promoted:
                pending.append((promoted['id'], lower, upper))
            elif demoted:
                pending.append((demoted['id'], upper, lower))

    # A transfer into a vacancy may make a slot available in its old stage.
    pending.sort(key=lambda transfer: transfer[1][1] > transfer[2][1])
    while pending:
        waiting = []
        for guild, source, target in pending:
            capacity = 4 * (MAX_DAY_GROUPS if target == (2, 8) else 1)
            if population[target] < capacity:
                moves[guild] = target[1]
                population[source] -= 1
                population[target] += 1
            else:
                waiting.append((guild, source, target))
        if len(waiting) == len(pending):
            break
        pending = waiting
    return moves


def next_groups(candidates, previous, table):
    rows = {row['id']: row for row in candidates}
    moves = shifts(previous, table, rows)
    tiers = defaultdict(list)
    for group in previous:
        for row in group['guilds']:
            guild = row['id']
            if guild in rows:
                tiers[group['zone'], moves.get(guild, group['stage'])].append(rows.pop(guild))

    new = sorted(rows.values(), key=lambda row: (row['tendency'] != 1, _power_key(row)))
    for row in new:
        for place in ((zone, stage) for zone, last in LAST_STAGE.items() for stage in range(last + 1)):
            if len(tiers[place]) < 4 * (MAX_DAY_GROUPS if place == (2, 8) else 1):
                tiers[place].append(row)
                break
        else:
            raise ValueError('天地风云联赛没有可用分组。')

    groups = []
    for (zone, stage), members in sorted(tiers.items()):
        members.sort(key=_power_key)
        for offset in range(0, len(members), 4):
            guilds = sorted(members[offset:offset + 4], key=_seed_key)
            groups.append(dict(zone=zone, stage=stage, team=offset // 4, guilds=guilds))
    return groups


def path_for(root, week):
    return Path(root) / f'offline_family_league_{week}.json'


def results_path(root, week, round_no, *, playoff=False):
    division = '_playoff' if playoff else ''
    return Path(root) / f'offline_family_league_{week}{division}_round{round_no}.json'


def _read(path):
    try:
        with path.open('rb') as stream:
            raw = stream.read(2 * 1024 * 1024 + 1)
    except FileNotFoundError:
        return _MISSING
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError('天地风云联赛对阵存档超过容量。')
    return json.loads(raw.decode('utf-8'), object_pairs_hook=no_duplicate_keys)


def load(path, season, week):
    doc = _read(path)
    if doc is _MISSING:
        return None
    if (type(doc) is not dict or set(doc) != {'schema', 'version', 'season', 'week', 'groups'}
            or (doc['schema'], doc['season'], doc['week']) != (SCHEMA, season, week)
            or type(doc['version']) is not int or doc['version'] not in (1, 2)
            or type(doc['groups']) is not list):
        raise ValueError('天地风云联赛对阵存档不符。')
    candidates = []
    guild_ids = set()
    for group in doc['groups']:
        if (type(group) is not dict or set(group) != {'zone', 'stage', 'team', 'guilds'}
                or any(type(group[key]) is not int for key in ('zone', 'stage', 'team'))
                or type(group['guilds']) is not list or not 1 <= len(group['guilds']) <= 4):
            raise ValueError('天地风云联赛分组无效。')
        for guild in group['guilds']:
            fields = {'id', 'name', 'word', 'logo', 'tendency', 'top_power', 'total_power', 'members'}
            if type(guild) is not dict or set(guild) != fields:
                raise ValueError('天地风云联赛帮派资料无效。')
            if (type(guild['id']) is not int or not 0 < guild['id'] < 2**64 or guild['id'] in guild_ids
                    or type(guild['logo']) is not int or not 0 <= guild['logo'] < 2**31
                    or type(guild['tendency']) is not int or guild['tendency'] not in (0, 1, 2)
                    or type(guild['members']) is not int or guild['members'] <= 0
                    or any(type(guild[key]) is not int or guild[key] < 0 for key in ('top_power', 'total_power'))
                    or guild['top_power'] > guild['total_power']):
                raise ValueError('天地风云联赛帮派种子无效。')
            for key, limit in (('name', 31), ('word', 6)):
                value = guild[key]
                if type(value) is not str or '\0' in value or not int(key == 'name') <= len(value.encode('utf-8')) <= limit:
                    raise ValueError('天地风云联赛帮派名称或徽字无效。')
            candidates.append(guild)
            guild_ids.add(guild['id'])
    if doc['version'] == 1 and doc['groups'] != seed_groups(candidates):
        raise ValueError('天地风云联赛分组与种子不符。')
    if doc['version'] == 2:
        previous = (0, 0, 0)
        for group in doc['groups']:
            place = group['zone'], group['stage'], group['team']
            zone, stage, team = place
            if (zone not in LAST_STAGE or not 0 <= stage <= LAST_STAGE[zone]
                    or not 0 <= team < (MAX_DAY_GROUPS if (zone, stage) == (2, 8) else 1)
                    or place <= previous or team and place != (previous[0], previous[1], previous[2] + 1)
                    or group['guilds'] != sorted(group['guilds'], key=_seed_key)):
                raise ValueError('天地风云联赛分组与战区不符。')
            previous = place
    return doc['groups']


def save(path, season, week, groups):
    _write(path, dict(schema=SCHEMA, version=2, season=season, week=week, groups=groups))


def load_results(path, week, round_no, fixtures):
    doc = _read(path)
    if doc is _MISSING:
        return None
    key = 'scores' if type(doc) is dict and doc.get('version') == 1 else 'matches'
    if (type(doc) is not dict or set(doc) != {'schema', 'version', 'week', 'round', key}
            or (doc['schema'], doc['week'], doc['round']) != (SCHEMA + '-results', week, round_no)
            or type(doc['version']) is not int or doc['version'] not in (1, 2)
            or type(doc[key]) is not list or len(doc[key]) != len(fixtures)):
        raise ValueError('天地风云联赛赛果存档不符。')
    legacy = key == 'scores'
    results = []
    for rows, matches in zip(doc[key], fixtures, strict=True):
        if type(rows) is not list or len(rows) != len(matches):
            raise ValueError('天地风云联赛赛果无效。')
        group = []
        for row, pair in zip(rows, matches, strict=True):
            blue, red = pair
            if legacy:
                code, margin = row, None if blue and red else 0
            elif type(row) is list and len(row) == 4 and tuple(row[:2]) == pair and all(type(n) is int for n in row):
                code, margin = row[2:]
            else:
                raise ValueError('天地风云联赛赛果与对阵不符。')
            if type(code) is not int or (not 1 <= code <= 9 if blue and red else code != 0):
                raise ValueError('天地风云联赛赛果无效。')
            if margin is not None and not valid_margin(code, margin):
                raise ValueError('天地风云联赛赛果与净胜分不符。')
            group.append((*pair, code, margin))
        results.append(tuple(group))
    return results


def valid_margin(code, margin):
    if not -2**30 <= margin < 2**30:
        return False
    if code in (0, 9):
        return margin == 0
    winner = 1 if code < 5 else 2
    return (not margin or (margin > 0) == (winner == 1)) and score_code(winner, margin) == code


def save_results(path, week, round_no, matches):
    _write(path, dict(schema=SCHEMA + '-results', version=2, week=week, round=round_no, matches=matches))


def _write(path, doc):
    from native_inventory_store import atomic_replace

    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix=path.name + '.', suffix='.tmp', delete=False) as stream:
            temp = Path(stream.name)
            json.dump(doc, stream, ensure_ascii=False, separators=(',', ':'))
            stream.flush()
            os.fsync(stream.fileno())
        atomic_replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
