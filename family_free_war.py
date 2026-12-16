"""Native public-map guild declarations and their persisted guild costs."""
from dataclasses import dataclass
from functools import cache
import json
from pathlib import Path
import re
import struct

from actor_activity_state import DAY, day_start
from native_buff_protocol import build_buff_add, build_buff_remove
from skill_protocol import response
from weekly_calendar_state import week_start

DECLARE_REQ, DECLARE_RSP = 0x265d, 0x265e
FINISH_REQ, FINISH_RSP = 0x265f, 0x2660
INFO_NFY, INFO_REQ, INFO_RSP = 0x266c, 0x266d, 0x266e
ACTIONS = {DECLARE_REQ: DECLARE_RSP, FINISH_REQ: FINISH_RSP}
AUTH = 1 << 16
DUTIES = frozenset((1, 2, 12))
MAP_LIMIT = 3
LIST_LIMIT = 9
AIDING_LIST_LIMIT = 64  # 39DEBF0
DURATION = 7200
DECLARE_DELAY = 5
PROTECTED_CITY_MAPS = frozenset((10010, 10012))  # STR_FAMILY_WAR_TIPS


@dataclass(frozen=True)
class CombatSide:
    war: int
    guild: int
    joined_at: int
    exits: int


@cache
def rules():
    source = Path(__file__).resolve().parent / 'static/social'
    record, = json.loads((source / 'family_table_index.json').read_text(encoding='utf-8'))
    raw = (source / record['file']).read_text(encoding='utf-8')
    settings = re.search(r'<m_Familys nCrossDeclareNum=[^>]+>', raw)[0]
    config = {key: int(value) for key, value in re.findall(r'(\w+)\s*=\s*"(\d+)"', settings)}
    base = ('iFirstTime', 'iSecondTime', 'iThirdTime')
    attributes = tuple((key, key+'Money') for key in base) + tuple(
        (f'iExtraTime{i}', f'iExtraTimeMoney{i}') for i in range(3))
    costs = {}
    for match in re.finditer(r'<DeclareFreeWarCosts iLevel="[^"]+"[^>]+/>', raw):
        row = dict(re.findall(r'(\w+)="(\d+)"', match[0]))
        costs[int(row['iLevel'])] = tuple((int(row[power]), int(row[money])) for power, money in attributes)
    return config, costs


@cache
def public_maps():
    source = Path(__file__).resolve().parent / 'static/social/family_free_war_maps.json'
    return frozenset(json.loads(source.read_text(encoding='utf-8'))['open_wild_maps'])


def revive_ward(map_id, now_ms):
    return dict(map_id=map_id, until_ms=now_ms + rules()[0]['iFreeWarBuffSec']*1000)


def active_ward(social, map_id, now_ms):
    ward = social['free_war_ward']
    return ward['until_ms'] if ward is not None and ward['map_id'] == map_id and now_ms < ward['until_ms'] else 0


def ward_packet(actor, until_ms, *, now_ms=None):
    config, _ = rules()
    buff = config['iFreeWarBuff']
    # A recovered role can rejoin with the same expiry and therefore the same instance.
    instance = (until_ms & 0x7fffffff) | 0x80000000
    if now_ms is None:
        return build_buff_remove(actor, buff, instance)
    return build_buff_add(actor, buff, actor, instance, min(config['iFreeWarBuffSec']*1000, until_ms-now_ms))


def initial():
    return dict(day=0, power=0, declared=0, last_declare=0, records={})


def accounting(ledger, created, now, *, aid_payments=()):
    config, _ = rules()
    day = day_start(now)
    old_day = ledger['day'] or day_start(created)
    balance = min(config['nPowerMax'], ledger['power'] + max(0, (day-old_day)//DAY) * config['nDayAddPower'])
    week = week_start(now)
    declared = sum(week <= row['starts'] < week+7*DAY for row in ledger['records'].values())
    declared += sum(week <= at < week+7*DAY for at in aid_payments)
    return day, balance, min(config['iDeclaredWartimes'], declared)


def declaration_cost(level, declared, maps, same_alliance):
    config, costs = rules()
    tier = costs[level]
    power, money = tier[min(declared, len(tier)-1)]
    map_cost = ('iFreeWarAllMapMoney' if not maps else
                'iFreeWarOneMapMoney' if len(maps) == 1 else 'iFreeWarThreeMapMoney')
    if same_alliance:
        power += config['iDeclareSameAllianceExtraCost']
        money += config['iDeclareSameAllianceExtraCostMoney']
    return power, money + config[map_cost]


def paid_aid_cost(level, declared):
    power, money = rules()[1][level][3 + min(declared//4, 2)]
    return power, 2*money


def active_wars(actors, families, now):
    for attacker, family in families.items():
        for key, row in actors[family['leader']]['family_free_war']['records'].items():
            if row['target'] in families and row['starts'] <= now < row['ends']:
                yield int(key, 16), attacker, row


def aides(row, side):
    return (*row.get('allies', {}).get(side, ()), *row.get('aids', {}).get(side, ()))


def camps(attacker, row):
    return {attacker, *aides(row, 'attack')}, {row['target'], *aides(row, 'defence')}


def aiding_count(wars, guild):
    return sum(guild in (*aides(row, 'attack'), *aides(row, 'defence')) for _, _, row in wars)


def view(actors, families, guild, now, *, wars=None):
    if wars is None:
        wars = active_wars(actors, families, now)
    outgoing, incoming, aiding = [], [], []
    for war_id, attacker, row in wars:
        defender = row['target']
        attack, defence = camps(attacker, row)
        if guild in attack:
            entries, opponent, side = (outgoing if guild == attacker else aiding), defender, 'defence'
        elif guild in defence:
            entries, opponent, side = (incoming if guild == defender else aiding), attacker, 'attack'
        else:
            continue
        entries.append((war_id, families[opponent],
                        dict(row, being_aided=tuple(peer for peer in aides(row, side) if peer in families))))
    family = families[guild]
    leader = actors[family['leader']]
    _, _, count = accounting(leader['family_free_war'], family['created_at'], now,
                             aid_payments=leader['free_war_aid']['paid'].values())
    return outgoing, incoming, week_start(now) if count else 0, count, aiding


def validate_aides(row, attacker):
    from social_state import _integer
    from family_friendship import LIMIT

    for field in ('aids', 'allies'):
        if field in row and (type(row[field]) is not dict or row[field].keys() != {'attack', 'defence'}
                             or any(type(ids) is not list for ids in row[field].values())):
            raise ValueError('无效帮派自由宣战援助阵营')
    used = {attacker, row['target']}
    for side in ('attack', 'defence'):
        ids = aides(row, side)
        if len(ids) > LIMIT:
            raise ValueError('无效帮派自由宣战援助名单')
        for guild in ids:
            _integer(guild, 1, 2**64-1, 'war.aid.guild')
            if guild in used:
                raise ValueError('帮派自由宣战援助名单有重复帮派')
            used.add(guild)


def validate(ledger, family):
    from family_union_war import validate_offer
    from social_state import _id_key, _integer

    if (type(ledger) is not dict or ledger.keys() - {'auto'} != initial().keys()
            or family is None and ledger != initial() or 'auto' in ledger and type(ledger['auto']) is not bool):
        raise ValueError('无效帮派自由宣战账目')
    config, _ = rules()
    _integer(ledger['day'], 0, 2**31-1, 'war.day')
    _integer(ledger['power'], 0, config['nPowerMax'], 'war.power')
    _integer(ledger['declared'], 0, config['iDeclaredWartimes'], 'war.declared')
    _integer(ledger['last_declare'], 0, 2**31-1, 'war.last_declare')
    if ledger['day']:
        if ledger['day'] != day_start(ledger['day']) or ledger['last_declare'] >= ledger['day']+DAY:
            raise ValueError('无效帮派自由宣战账期')
    elif {key: value for key, value in ledger.items() if key != 'auto'} != initial():
        raise ValueError('帮派自由宣战缺少账期')
    records = ledger['records']
    if type(records) is not dict or len(records) > 4096:
        raise ValueError('无效帮派自由宣战记录')
    for key, row in records.items():
        _id_key(key, 'war.id')
        if type(row) is not dict or row.keys() - {'aids', 'allies', 'union_offer'} != {'target', 'maps', 'starts', 'ends'}:
            raise ValueError('无效帮派自由宣战场次')
        _integer(row['target'], 1, 2**64-1, 'war.target')
        if row['target'] == family['id']:
            raise ValueError('帮派自由宣战目标与发起帮派相同')
        validate_aides(row, family['id'])
        _integer(row['starts'], family['created_at'], ledger['last_declare'], 'war.starts')
        _integer(row['ends'], row['starts'], row['starts']+DURATION, 'war.ends')
        if 'union_offer' in row:
            validate_offer(row, family['id'])
        maps = row['maps']
        if type(maps) is not list or len(maps) > MAP_LIMIT or any(
                type(map_id) is not int or not 0 < map_id < 2**31 for map_id in maps) or len(set(maps)) != len(maps):
            raise ValueError('无效帮派自由宣战地图')


def build_result(mid, error=0):
    return response(ACTIONS[mid], struct.pack('>i', error))


def build_info(outgoing, incoming, anchor, declared, aiding=(), *, notify=False):
    from family_protocol import _family_record

    def entries(rows):
        body = bytearray([len(rows)])
        for key, family, record in rows:
            maps = record['maps']
            helpers = record.get('being_aided', ())
            body.extend(_family_record(family))
            body.extend(struct.pack(f'>B{len(maps)}iiB{len(helpers)}QQ',
                                    len(maps), *maps, record['ends'], len(helpers), *helpers, key))
        return body

    body = entries(outgoing) + entries(incoming) + entries(aiding) + struct.pack('>iB', anchor, declared)
    return response(INFO_NFY if notify else INFO_RSP, body)
