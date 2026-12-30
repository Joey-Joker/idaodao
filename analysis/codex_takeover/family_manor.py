"""联盟领地目录、据点详情及原建筑和任务查询回包。"""
from functools import cache
import json
from pathlib import Path
import struct

from actor_activity_state import DAY
from build_create_role_probe import cs
import family_manor_bids as bids
import family_manor_battle as battle_rules
import family_manor_buildings as construction
import family_manor_guards as guards
import family_manor_production as production
import family_manor_quests as quests
import family_manor_raid as raid
import family_manor_treasure as treasure
from skill_protocol import response


LIST_REQ, LIST_RSP = 0x5015, 0x5016
INFO_REQ, INFO_RSP = 0x5017, 0x5018
BUILDINGS_REQ, BUILDINGS_RSP = 0x502b, 0x502c
RENAME_REQ, RENAME_RSP = 0x506c, 0x506d
RENAME_ACTION = 'manor_rename'
RENAME_SAVE_VERSION = 213
RENAME_COOLDOWN = 7 * DAY  # ManorTable.iChangeNameCD
QUEST_REQ, QUEST_SYNC = quests.INFO_REQ, quests.INFO_RSP
HISTORY_REQ, RECORD_REQ, REPAIR_REQ = battle_rules.HISTORY_REQ, battle_rules.RECORD_REQ, battle_rules.REPAIR_REQ
OWNERSHIP_QUERIES = frozenset((LIST_REQ, INFO_REQ, BUILDINGS_REQ, production.STATUS_REQ, HISTORY_REQ, RECORD_REQ))
REQUESTS = (OWNERSHIP_QUERIES | {QUEST_REQ, REPAIR_REQ, RENAME_REQ, guards.HIRE_REQ} | construction.ACTIONS.keys()
            | quests.ACTIONS | production.REQUESTS | bids.REQUESTS)
FIRST_DISTRIBUTION = 1435888800  # LevelSealTable 阶段4，2015-07-03 10:00 北京时间
INITIAL_HP = 1000  # ManorCommTable.iInitHp
DISTRIBUTION_FILE = 'offline_manors.json'
MAX_WORLD_BYTES = 1024 * 1024
WORLD_FIELDS = {'owners', 'since', 'forts', 'results', 'vacant'}


@cache
def sites():
    path = Path(__file__).resolve().parent / 'static/social/family_manor_sites.json'
    return {row['id']: row for row in json.loads(path.read_bytes())}


def valid_name_prefix(name):
    return type(name) is str and 1 <= len(name) <= 3 and all('\u4e00' <= char <= '\u9fa5' for char in name)


def rename_reply(error=0):
    return response(RENAME_RSP, struct.pack('>i', error))


def world(root, families, now):
    from native_purchase_store import _replace_purchase_bytes, read_purchase_save

    path = root / DISTRIBUTION_FILE
    raw = read_purchase_save(path)
    if raw is None:
        if now < FIRST_DISTRIBUTION:
            return blank_world(0, {})
        by_rank = sorted(families.values(), key=lambda family: (-family['exp'], family['id']))
        priority = sorted(sites().values(), key=lambda site: (site['kind'], site['id']))
        owners = {}
        for camp in (5, 6):
            seats = (site['id'] for site in priority if site['camp'] == camp)
            eligible = (family['id'] for family in by_rank if family['alliance'] == camp and family['created_at'] <= now)
            owners.update(zip(seats, eligible))
        if not owners:
            return blank_world(0, {})
        if now > 2**31-1:
            raise ValueError('领地分配日期超出原生范围')
        doc = dict(version=1, distributed_at=now, owners=owners)
        _replace_purchase_bytes(path, json.dumps(doc, indent=2).encode('ascii') + b'\n')
        return blank_world(now, owners)
    return decode_world(raw)


def decode_world(raw):
    from native_inventory_store import no_duplicate_keys

    if len(raw) > MAX_WORLD_BYTES:
        raise ValueError('领地存档超出容量')
    doc = json.loads(raw, object_pairs_hook=no_duplicate_keys)
    if (type(doc) is not dict or type(doc.get('version')) is not int or doc['version'] not in (1, 2, 3, 4, 5, 6)
            or doc.keys() != ({'version', 'distributed_at', 'owners'} if doc['version'] == 1 else
                             {'version', 'distributed_at'} | WORLD_FIELDS
                             | ({'raids'} if doc['version'] >= 3 else set())
                             | ({'guards'} if doc['version'] >= 4 else set())
                             | ({'treasure'} if doc['version'] >= 5 else set())
                             | ({'names'} if doc['version'] >= 6 else set()))
            or type(doc['distributed_at']) is not int or not FIRST_DISTRIBUTION <= doc['distributed_at'] < 2**31):
        raise ValueError('无效领地分配存档')
    owners = doc['owners']
    if (type(owners) is not dict or (doc['version'] == 1 and not owners) or not owners.keys() <= {str(i) for i in sites()}
            or any(type(guild) is not int or not 0 < guild < 2**64 for guild in owners.values())
            or len(set(owners.values())) != len(owners)):
        raise ValueError('无效领地归属')
    owners = {int(site): guild for site, guild in owners.items()}
    if doc['version'] == 1:
        return blank_world(doc['distributed_at'], owners)
    battle_rules.validate_world_results(doc, sites())
    raids = doc.get('raids', {})
    raid.validate_matches(raids, sites())
    rosters = doc.get('guards', {})
    guards.validate_rosters(rosters, doc['owners'])
    if doc['version'] == 5 or doc.get('treasure') is not None:
        treasure.validate(doc['treasure'], doc['owners'], raids)
    names = doc.get('names', {})
    rename_sites = {str(site) for site, row in sites().items() if row['kind'] in (1, 2)}
    if (type(names) is not dict or not names.keys() <= rename_sites
            or any(type(row) is not list or len(row) != 2 or not valid_name_prefix(row[0])
                   or type(row[1]) is not int or not doc['distributed_at'] <= row[1] < 2**31
                   for row in names.values())):
        raise ValueError('无效领地改名记录。')
    return dict(distributed_at=doc['distributed_at'], owners=owners, results=doc['results'], raids=raids,
                guards={int(site): roster for site, roster in rosters.items()}, treasure=doc.get('treasure'),
                names={int(site): row for site, row in names.items()},
                **{field: {int(site): row for site, row in doc[field].items()}
                   for field in ('since', 'forts', 'vacant')})


def blank_world(distributed_at, owners):
    return dict(distributed_at=distributed_at, owners=owners, since={}, forts={}, results={}, vacant={},
                raids={}, guards={}, treasure=None, names={})


def distribution(root, families, now):
    state = world(root, families, now)
    return state['distributed_at'], state['owners']


def owner_camp(site, guild):
    return site in bids.NEUTRAL_SITES or sites()[site]['camp'] == guild['alliance']


def encode_world(state):
    version = (6 if state['names'] else 5 if state['treasure'] is not None else
               4 if state['guards'] else 3 if state['raids'] else 2)
    fields = dict(state)
    if version < 6:
        del fields['names']
    if version < 5:
        del fields['treasure']
    if version < 3:
        del fields['raids']
    if version < 4:
        del fields['guards']
    data = json.dumps(dict(version=version, **fields), separators=(',', ':')).encode('ascii') + b'\n'
    decode_world(data)
    return data


def _summary(site, distributed_at, owner, exp=0, battle=(), occupied_at=0, fort=None,
             contributions=(), now=None, name_change=('', 0)):
    if site is None:
        site = dict(id=0, kind=0, camp=0, process=0)
    union_id = chief = chief_guild = logo = guild_id = hp = since = protect = repairs = 0
    guild_name = guild_word = union_name = union_word = ''
    if owner is not None:
        guild, union = owner
        guild_id, guild_name, logo, guild_word = guild['id'], guild['name'], guild['logo'], guild['word']
        chief, chief_guild = guild['leader'], guild_id
        hp = fort['hp'] if fort is not None else INITIAL_HP
        if fort is not None:
            protect = fort['protect']
            repairs = battle_rules.repair_count(fort, now)
        since = occupied_at or distributed_at
        if union is not None:
            union_id, record, lead = union
            union_name, union_word = record['name'], record['word']
            chief, chief_guild = lead['leader'], lead['id']
    name, renamed_at = name_change if owner is not None else ('', 0)
    return (struct.pack('>4BQ', site['id'], site['kind'], 0, site['camp'], union_id) + cs(union_name.encode())
            + struct.pack('>QQi', chief, chief_guild, logo) + cs(guild_word.encode())
            + struct.pack('>3iBiB', 0, 0, 0, site['process'], exp, len(battle)) + b''.join(battle)
            + struct.pack('>iiB', 0, 0, 0)  # 塔 NPC
            + cs(union_word.encode()) + struct.pack('>iQ', 0, guild_id) + cs(guild_name.encode())
            + struct.pack('>q4i', hp, since, 0, protect, len(contributions)) + b''.join(contributions)
            + cs(name.encode())
            + struct.pack('>iiB', renamed_at, repairs, bool(distributed_at)))


def reply(mid, *, site=0, error=0, distributed_at=0, owners=None, battles=None,
          contributions=None, now=None, world=None):
    if mid in (HISTORY_REQ, RECORD_REQ):
        writer = battle_rules.history_reply if mid == HISTORY_REQ else battle_rules.record_reply
        if world is None:
            return writer(site, {}, error)
        raids = {key: dict(row, ended=row['closed'], captured=0, raid=True)
                 for key, row in world['raids'].items() if row['closed']}
        return writer(site, {**world['results'], **raids}, error)
    owners = {} if owners is None else owners
    battles = {} if battles is None else battles
    contributions = {} if contributions is None else contributions
    since = {} if world is None else world['since']
    forts = {} if world is None else world['forts']
    names = {} if world is None else world['names']
    if mid == LIST_REQ:
        rows = sites().values() if not error else ()
        body = bytearray()
        for row in rows:
            owner = owners.get(row['id'])
            exp = construction.project(row, owner[0].get('manor'), now)['exp'] if owner is not None else 0
            site_id = row['id']
            body.extend(_summary(row, distributed_at, owner, exp, battles.get(site_id, ()),
                                 since.get(site_id, 0), forts.get(site_id), contributions.get(site_id, ()), now,
                                 names.get(site_id, ('', 0))))
        return response(LIST_RSP, struct.pack('>ii', error, len(rows)) + body)
    if mid in (INFO_REQ, BUILDINGS_REQ, production.STATUS_REQ):
        row = sites()[site] if site and not error else None
        owner = owners.get(site) if row is not None else None
        state = construction.project(row, owner[0].get('manor'), now) if owner is not None else None
        group = owner[1] if owner is not None else None
        order_book = group[1].get('production', production.initial()) if group is not None else None
        if mid == production.STATUS_REQ:
            if order_book is None:
                return production.status()
            return production.status(tuple(production.encode_status(site, int(slot), owner[0]['id'], order_book, now)
                                           for slot, building in sorted(state['buildings'].items(), key=lambda pair: int(pair[0]))
                                           if building['kind'] == production.KIND and building['level']))
        if mid == BUILDINGS_REQ:
            buildings = state['buildings'] if state is not None else ()
            return response(BUILDINGS_RSP, struct.pack('>iBi', error, site, len(buildings))
                            + (construction.encode_rows(state, order_book, owner[0], now) if buildings else b''))
        info = _summary(row, distributed_at, owner, state['exp'] if state is not None else 0,
                        battles.get(site, ()) if row is not None else (), since.get(site, 0), forts.get(site),
                        contributions.get(site, ()), now, names.get(site, ('', 0)))
        # 等级、建设、归附、策略、保护、天珠、掠夺次数及木石储备。
        detail = bytes(41)
        if state is not None:
            roster = world['guards'].get(site, {}) if world is not None else {}
            gem, life = treasure.at_site(world, site) if world is not None else (0, 0)
            detail = (struct.pack('>B11i', construction.manor_level(state), state['build_points'], 0, 0, 0, 0, gem, life, 0, 2,
                                  *state['resources']) + guards.encode_counts(roster))
        return response(INFO_RSP, struct.pack('>i', error) + info + detail)
