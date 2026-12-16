"""Native free-war report packets and receiver-owned, committed combat totals."""
import struct

from build_create_role_probe import cs
from family_free_war import DURATION, MAP_LIMIT, aides, rules, validate_aides
from family_friendship import LIMIT
from skill_protocol import response

CURRENT_REQ, CURRENT_RSP = 0x2626, 0x2627
CURRENT_DETAIL_REQ, CURRENT_DETAIL_RSP = 0x2628, 0x2629
HISTORY_REQ, HISTORY_RSP = 0x2678, 0x2679
HISTORY_DETAIL_REQ, HISTORY_DETAIL_RSP = 0x267a, 0x267b
REQUESTS = frozenset((CURRENT_REQ, CURRENT_DETAIL_REQ, HISTORY_REQ, HISTORY_DETAIL_REQ))
MAX_PAGE_SIZE = 20
MAX_TRACKED_WARS = 8192
ASSIST_SECONDS = 30  # Local encounter window. The original 8 s is post-revival protection.
NO_RESULT = 4  # The native history consumer only labels values 0–3.


def guild_identity(guild):
    return {key: guild[key] for key in ('id', 'name', 'word', 'logo')}


def record(attack, defence, maps, starts, ends, *, stopped_by=0, aids=None, allies=None):
    row = dict(attack=guild_identity(attack), defence=guild_identity(defence),
               maps=list(maps), starts=starts, ends=ends, stopped_by=stopped_by)
    if aids is not None:
        row['aids'] = {side: list(helpers) for side, helpers in aids.items()}
    if allies is not None:
        row['allies'] = {side: list(helpers) for side, helpers in allies.items()}
    return row


def participants(row):
    return {row['attack']['id'], row['defence']['id'], *aides(row, 'attack'), *aides(row, 'defence')}


def initial_stats():
    return dict(deaths={}, pending={})


def record_hit(stats, sides, source, map_id, now, damage, killed):
    if not damage:
        return
    source_side, target_side = sides
    war = f'{source_side.war:016x}'
    guild = f'{target_side.guild:016x}'
    pending = stats['pending']
    for key, contacts in tuple(pending.items()):
        recent = {actor: hit for actor, hit in contacts.items() if 0 <= now-hit <= ASSIST_SECONDS}
        if recent:
            pending[key] = recent
        else:
            del pending[key]
    encounter = f'{war}:{guild}:{map_id}:{target_side.joined_at}:{target_side.exits}'
    source_key = f'{source:016x}'
    contacts = pending.setdefault(encounter, {})
    contacts[source_key] = now
    if killed:
        by_guild = stats['deaths'].setdefault(war, {}).setdefault(guild, {})
        by_guild.setdefault(source_key, [0, 0])[0] += 1
        for actor in contacts.keys() - {source_key}:
            by_guild.setdefault(actor, [0, 0])[1] += 1
        pending.clear()


def tally(actors, war, record):
    config, _ = rules()
    score = {record['attack']['id']: 0, record['defence']['id']: 0}
    attack, defence = score
    other = {guild: defence for guild in (attack, *aides(record, 'attack'))}
    other.update({guild: attack for guild in (defence, *aides(record, 'defence'))})
    members = {}
    key = f'{war:016x}'
    for victim, social in actors.items():
        for target, entries in social['free_war_stats']['deaths'].get(key, {}).items():
            source_guild = other[int(target, 16)]
            for source, (kills, assists) in entries.items():
                honor = kills*config['iKillHonor'] + assists*config['iAssistHonor']
                score[source_guild] += honor
                member = members.setdefault(int(source, 16), [0, 0, 0, 0])
                member[0] += honor
                member[1] += kills
                member[2] += assists
                if kills:
                    members.setdefault(victim, [0, 0, 0, 0])[3] += kills
    return score, members


def validate_reports(reports):
    from social_state import _id_key, _integer

    if type(reports) is not dict or len(reports) > MAX_TRACKED_WARS:
        raise ValueError('无效帮派宣战战报目录')
    for key, row in reports.items():
        _id_key(key, 'war.report')
        if (type(row) is not dict
                or row.keys() - {'aids', 'allies'} != {'attack', 'defence', 'maps', 'starts', 'ends', 'stopped_by'}):
            raise ValueError('无效帮派宣战战报')
        for side in (row['attack'], row['defence']):
            if type(side) is not dict or side.keys() != {'id', 'name', 'word', 'logo'}:
                raise ValueError('无效帮派宣战战报阵营')
            _integer(side['id'], 1, 2**64-1, 'war.report.guild')
            _integer(side['logo'], 0, 2**31-1, 'war.report.logo')
            for field, size in (('name', 31), ('word', 6)):
                value = side[field]
                if type(value) is not str or '\0' in value or len(value.encode('utf-8')) > size:
                    raise ValueError('无效帮派宣战战报名称或徽字')
        if row['attack']['id'] == row['defence']['id']:
            raise ValueError('帮派宣战战报两方相同')
        helpers = {key: row[key] for key in ('aids', 'allies') if key in row}
        validate_aides(dict(target=row['defence']['id'], **helpers), row['attack']['id'])
        if type(row['stopped_by']) is not int or row['stopped_by'] not in (0, row['defence']['id']):
            raise ValueError('帮派宣战战报免战方错误')
        _integer(row['starts'], 1, 2**31-1, 'war.report.starts')
        _integer(row['ends'], row['starts'], row['starts']+DURATION, 'war.report.ends')
        maps = row['maps']
        if (type(maps) is not list or len(maps) > MAP_LIMIT
                or any(type(map_id) is not int or not 0 < map_id < 2**31 for map_id in maps)
                or len(set(maps)) != len(maps)):
            raise ValueError('无效帮派宣战战报地图')


def validate_stats(stats):
    from social_state import _id_key, _integer

    if type(stats) is not dict or stats.keys() != initial_stats().keys():
        raise ValueError('无效帮派宣战战绩')
    deaths, pending = stats['deaths'], stats['pending']
    if type(deaths) is not dict or len(deaths) > MAX_TRACKED_WARS or type(pending) is not dict or len(pending) > 64:
        raise ValueError('无效帮派宣战计分目录')
    for war, sides in deaths.items():
        _id_key(war, 'war.death')
        if type(sides) is not dict or not 1 <= len(sides) <= 2*(1+LIMIT):
            raise ValueError('无效帮派宣战死亡阵营')
        for guild, sources in sides.items():
            _id_key(guild, 'war.death.guild')
            if type(sources) is not dict or not 1 <= len(sources) <= 360*(1+LIMIT):
                raise ValueError('无效帮派宣战死亡记录')
            for actor, values in sources.items():
                _id_key(actor, 'war.death.actor')
                if type(values) is not list or len(values) != 2:
                    raise ValueError('无效帮派宣战计分')
                for value in values:
                    _integer(value, 0, 2**31-1, 'war.death.score')
    for encounter, contacts in pending.items():
        war, guild, map_id, joined, exits = encounter.split(':')
        _id_key(war, 'war.assist')
        _id_key(guild, 'war.assist.guild')
        _integer(int(map_id), 1, 2**31-1, 'war.assist.map')
        _integer(int(joined), 0, 2**31-1, 'war.assist.membership')
        _integer(int(exits), 0, 4096, 'war.assist.exits')
        if type(contacts) is not dict or not 1 <= len(contacts) <= 180*(1+LIMIT):
            raise ValueError('无效帮派宣战助攻候选')
        for actor, hit in contacts.items():
            _id_key(actor, 'war.assist.actor')
            _integer(hit, 1, 2**31-1, 'war.assist.time')


def build_current(rows):
    return response(CURRENT_RSP, struct.pack('>i', len(rows))
                    + b''.join(struct.pack('>QQ', war, enemy) for war, enemy in rows))


def result_for(row, guild, score):
    if row['stopped_by']:
        return 3 if row['stopped_by'] == guild else 2
    friendly, enemy = score
    return 0 if friendly > enemy else 1 if friendly < enemy else NO_RESULT


def build_history(page, last_page, rows, *, error=0):
    body = bytearray(struct.pack('>iiiB', error, last_page, page, len(rows)))
    for war, record, own, enemy, score in rows:
        maps = record['maps']
        slots = [*maps, *([0] * (MAP_LIMIT-len(maps)))]
        body.extend(struct.pack('>QiB3iB', war, record['ends'], len(maps), *slots, result_for(record, own['id'], score)))
        body.extend(cs(own['name'].encode()) + cs(enemy['name'].encode()))
    return response(HISTORY_RSP, body)


def build_detail(mid, war, own=None, enemy=None, score=(0, 0), members=None, *, result=NO_RESULT, error=0):
    def side(guild, honor):
        if guild is None:
            guild = dict(id=0, name='', word='', logo=0)
        return (struct.pack('>Q', guild['id']) + cs(guild['name'].encode()) + cs(guild['word'].encode())
                + struct.pack('>iiiBQ', guild['logo'], 0, 0, 0, honor))

    rows = sorted((members or {}).items(), key=lambda row: (-row[1][0], -row[1][1], row[0]))[:180]
    body = (struct.pack('>iQ', error, war) + side(own, score[0]) + side(enemy, score[1])
            + struct.pack('>Bi', result, len(rows))
            + b''.join(struct.pack('>Q4i', actor, *counts) for actor, counts in rows))
    return response(HISTORY_DETAIL_RSP if mid == HISTORY_DETAIL_REQ else CURRENT_DETAIL_RSP, body)
