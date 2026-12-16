"""Guild union state and original family-union packets."""
from functools import cache
from pathlib import Path
import re
import struct

from build_create_role_probe import cs
import family_dkp as dkp
import family_manor_production as production
import family_manor_guards as guards
from actor_activity_state import DAY, day_start
from skill_protocol import response

CREATE_REQ, CREATE_RSP, CREATE_ANSWER, CREATE_ANSWER_RSP, CREATE_INVITE = range(0x5dc1, 0x5dc6)
INVITE_REQ, INVITE_RSP, EXIT_REQ, EXIT_RSP, KICK_REQ, KICK_RSP = range(0x5dc6, 0x5dcc)
INFO_NFY, LIST_REQ, LIST_RSP = range(0x5dcc, 0x5dcf)
APPLY_REQ, APPLY_RSP, INVITE_NFY, INVITE_ANSWER, INVITE_ANSWER_RSP = range(0x5dcf, 0x5dd4)
QUERY_REQ, APPLY_NFY, APPLY_ANSWER, APPLY_ANSWER_RSP, SEARCH_REQ, SEARCH_RSP, MEMBER_RESULT = range(0x5dd4, 0x5ddb)
PAYUP_REQ, PAYUP_RSP = 0x5ddb, 0x5ddc
DIST_MONEY_REQ, DIST_MONEY_RSP, DIST_JADE_REQ, DIST_JADE_RSP = range(0x5ddd, 0x5de1)
EVENT_REQ, EVENT_RSP = 0x5de9, 0x5dea
DUTY_REQ, DUTY_RSP = 0x5deb, 0x5dec
AUTH_REQ, AUTH_RSP = 0x5dee, 0x5def
ELITES_REQ, ELITES_RSP, GRANT_ELITES_REQ, GRANT_ELITES_RSP, ELITE_NFY = range(0x5df0, 0x5df5)
ELITE_CANDIDATES_REQ, ELITE_CANDIDATES_RSP, REMOVE_ELITES_REQ, REMOVE_ELITES_RSP = range(0x5df5, 0x5df9)
SET_BADGE_REQ, SET_BADGE_RSP, CHECK_BADGE_REQ, CHECK_BADGE_RSP = range(0x5dfd, 0x5e01)
TRANSFER_REQ, TRANSFER_RSP = 0x5e09, 0x5e0a
RENAME_REQ, RENAME_RSP, CHECK_NAME_REQ, CHECK_NAME_RSP = range(0x5e05, 0x5e09)
BUY_POWER_REQ, BUY_POWER_RSP = 0x5e0b, 0x5e0c
DKP_ADMINS_REQ, DKP_ADMINS_RSP, SET_DKP_ADMINS_REQ, SET_DKP_ADMINS_RSP, DEL_DKP_ADMINS_REQ, DEL_DKP_ADMINS_RSP, DKP_ADMIN_NFY = range(0x5e14, 0x5e1b)
ACTORS_REQ, ACTORS_RSP = 0x5e25, 0x5e26
CREATION = {CREATE_REQ: 'union_create_request', CREATE_ANSWER: 'union_create_answer'}
MEMBERSHIP = {APPLY_REQ: 'union_apply', APPLY_ANSWER: 'union_apply_answer', INVITE_REQ: 'union_invite',
              INVITE_ANSWER: 'union_invite_answer', EXIT_REQ: 'union_exit', KICK_REQ: 'union_kick'}
DKP_ADMIN_ACTIONS = {SET_DKP_ADMINS_REQ: 'union_dkp_admin_set', DEL_DKP_ADMINS_REQ: 'union_dkp_admin_del'}
GOVERNANCE = {DUTY_REQ: 'union_duty', AUTH_REQ: 'union_auth', GRANT_ELITES_REQ: 'union_elite_grant',
              REMOVE_ELITES_REQ: 'union_elite_remove', TRANSFER_REQ: 'union_transfer', **DKP_ADMIN_ACTIONS}
GOVERNANCE_QUERIES = frozenset((ELITES_REQ, ELITE_CANDIDATES_REQ, ACTORS_REQ, DKP_ADMINS_REQ))
BADGE_ACTION = 'union_badge'
ECONOMY = {PAYUP_REQ: 'union_payup', RENAME_REQ: 'union_rename', BUY_POWER_REQ: 'union_buy_power',
           SET_BADGE_REQ: BADGE_ACTION}
DISTRIBUTIONS = {DIST_MONEY_REQ: 'union_dist_money', DIST_JADE_REQ: 'union_dist_jade'}
CHECKS = frozenset((CHECK_NAME_REQ, CHECK_BADGE_REQ))
MUTATIONS = CREATION | MEMBERSHIP | GOVERNANCE | ECONOMY | DISTRIBUTIONS
REQUESTS = frozenset((LIST_REQ, SEARCH_REQ, QUERY_REQ, EVENT_REQ)) | MUTATIONS.keys() | GOVERNANCE_QUERIES | CHECKS
RESPONSES = {CREATE_REQ: CREATE_RSP, CREATE_ANSWER: CREATE_ANSWER_RSP, APPLY_REQ: APPLY_RSP,
             APPLY_ANSWER: APPLY_ANSWER_RSP, INVITE_REQ: INVITE_RSP, INVITE_ANSWER: INVITE_ANSWER_RSP,
             EXIT_REQ: EXIT_RSP, KICK_REQ: KICK_RSP, DUTY_REQ: DUTY_RSP, AUTH_REQ: AUTH_RSP,
             GRANT_ELITES_REQ: GRANT_ELITES_RSP, REMOVE_ELITES_REQ: REMOVE_ELITES_RSP, TRANSFER_REQ: TRANSFER_RSP,
             PAYUP_REQ: PAYUP_RSP, RENAME_REQ: RENAME_RSP, CHECK_NAME_REQ: CHECK_NAME_RSP,
             DIST_MONEY_REQ: DIST_MONEY_RSP, DIST_JADE_REQ: DIST_JADE_RSP,
             BUY_POWER_REQ: BUY_POWER_RSP, SET_BADGE_REQ: SET_BADGE_RSP, CHECK_BADGE_REQ: CHECK_BADGE_RSP,
             SET_DKP_ADMINS_REQ: SET_DKP_ADMINS_RSP, DEL_DKP_ADMINS_REQ: DEL_DKP_ADMINS_RSP}
CREATION_SECONDS = 30
INQUIRY_SECONDS = 30
APPLICATION, INVITATION = 0, 1
CITY = 10010
OFFICIAL_POINT = 9541
OFFICIAL_TEMPLATE = 10304001
OFFICIAL_ROOT = 1030400114
PAGE_LIMIT = 20
LEADER, VICE, ELDER, SPECIAL = range(4)
NO_DUTY = 255
MAX_ELITES = 120
MAX_ACTORS = 720
MAX_DKP_ADMINS = 5
DKP_ADMIN_SAVE_VERSION = 229
PAYUP_DUTIES = frozenset((1, 12))
PAYUP_AUTH = 1 << 19  # FamilyCanPayUp
MAX_DISTRIBUTION_ROWS = 8
TREASURY_FIELDS = ('treasury_money', 'treasury_jade')
EVENT_RING_SIZE = 1000
EVENT_GENERAL, EVENT_GIFTS = 0, 1
EVENT_FORMATS = {
    'create': (0, b'', 'ss'),
    'duty': (1, b'\0', 'ssBB'),
    'transfer': (1, b'\1', 'ssB'),
    'join': (2, b'', 'ss'),
    'leave': (3, b'', 's'),
    'kick': (4, b'', 'ss'),
    'payup': (7, b'', 'sq'),
    'distribute': (9, b'', 'ssqi'),
    'hire': (13, b'', ''),
    'gift': (16, b'', 'Qsiir'),
}
# Original Lua permissions use the byte array indexed by duty in 3789F60.
AUTH_BITS = {field: bit for field, bit in (('bInvite', 0), ('bApprove', 1), ('bKick', 2), ('bDist', 3), ('bDistMoney', 4),
                                          ('bDistJade', 5), ('bElite', 6), ('bBadge', 7), ('bDuty', 8), ('bAuth', 9))}


@cache
def rules():
    raw = (Path(__file__).resolve().parent / 'static/social/family_union_table.xml').read_text(encoding='utf-8')
    config = re.search(r'<mFamilyUnionBasicCfg nFamilyUnionMaxCount=[^>]+>', raw)[0]
    return {field: int(value) for field, value in re.findall(r'(\w+)="(\d+)"', config)}


@cache
def power_prices():
    raw = (Path(__file__).resolve().parent / 'static/social/family_union_table.xml').read_text(encoding='utf-8')
    return tuple(int(price) for price in re.findall(r'<iPowerBuyMoney v="(\d+)"/>', raw))


def power_account(record, now):
    config = rules()
    day = day_start(now)
    anchor, balance, bought = record.get('power_account',
                                         (day_start(record['created_at']), config['iPowerInitial'], 0))
    accrued = max(0, (day-anchor)//DAY) * config['nDayAddPower']
    return day, min(config['iPowerMax'], balance + accrued), bought if day <= anchor else 0


def initial():
    return dict(pending=None, owned={}, result=None)


def record_event(record, kind, at, *values):
    field = 'gift_events' if kind == 'gift' else 'events'
    log = record.setdefault(field, dict(cursor=0, rows=[]))
    log['cursor'] += 1
    log['rows'].append([kind, at, *values])
    del log['rows'][:-EVENT_RING_SIZE]


def build_events(category, cursor=0, rows=(), *, error=0):
    version, index = divmod(cursor, EVENT_RING_SIZE)
    body = bytearray(struct.pack('>iBiii', error, category, index, version, len(rows)))
    for kind, at, *values in rows:
        number, subtype, fields = EVENT_FORMATS[kind]
        body.extend(struct.pack('>i', number))
        body.extend(subtype)
        if kind == 'hire':
            site, guild, actor, orders = values
            body.extend(bytes((site,)) + cs(guild.encode()) + cs(actor.encode()) + guards.encode_orders(orders))
        for field, value in zip(fields, values):
            body.extend(cs(value.encode()) if field in ('s', 'r') else struct.pack('>' + field, value))
        body.extend(struct.pack('>i', at))
    return response(EVENT_RSP, body)


def event_page(record, category, cursor, count):
    log = record.get('gift_events' if category == EVENT_GIFTS else 'events')
    if log is None:
        return build_events(category)
    end, rows = log['cursor'], log['rows']
    start = end - len(rows)
    cursor = min(end, max(cursor, start))
    page = rows[cursor-start:cursor-start+count]
    return build_events(category, cursor+len(page), page)


@cache
def duty_rules():
    raw = (Path(__file__).resolve().parent / 'static/social/family_union_auth_table.xml').read_text(encoding='utf-8')
    ruleset = {}
    for match in re.finditer(r'<m_FamilyUnionAuth nDutyID=[^>]+>', raw):
        row = dict(re.findall(r'(\w+)="([^"]*)"', match[0]))
        ruleset[int(row['nDutyID'])] = (int(row['nNum']), sum(1 << bit for field, bit in AUTH_BITS.items()
                                                             if row.get(field) == '1'))
    return ruleset


def authority(record, duty):
    return record.get('governance', {}).get('auth', {}).get(str(duty), duty_rules()[duty][1])


def permits(record, duty, flag):
    return bool(authority(record, duty) & (1 << AUTH_BITS[flag]))


def valid_name(name):
    return (type(name) is str and 0 < len(name.encode('utf-8')) <= 31
            and all('\u3400' <= char <= '\u9fff' for char in name))


def project(actors, families):
    config = rules()
    unions, belonging = {}, {}
    for holder, social in actors.items():
        for key, record in social['family_union']['owned'].items():
            members = [families[guild] for guild in record['members'] if guild in families]
            if len(members) < config['nFamilyUnionMinCount']:
                continue
            union_id = int(key, 16)
            if union_id in unions or any(family['id'] in belonging for family in members):
                raise ValueError('重复的帮派联盟归属')
            unions[union_id] = (holder, record, members)
            belonging.update((family['id'], union_id) for family in members)
    return unions, belonging


def cooldowns(actors, now):
    days = rules()['nReJoinCD']*DAY
    return {int(key, 16) for state in actors.values() for row in state['family_union']['owned'].values()
            for key, at in row.get('departed', {}).items() if now < at + days}


def remove_member(record, members, guild, now):
    remaining = [member['id'] for member in members if member['id'] != guild]
    cfg = rules()
    if len(remaining) < cfg['nFamilyUnionMinCount']:
        remaining = []
        record.pop('requests', None)
        record.pop('governance', None)
    elif 'governance' in record:
        settings = record['governance']
        for field in ('duties', 'elites', 'dkp_admins'):
            if field not in settings:
                continue
            settings[field] = {actor: row for actor, row in settings[field].items() if row[0] in remaining}
    departed = {key: at for key, at in record.get('departed', {}).items() if now < at + cfg['nReJoinCD']*DAY}
    departed.update((f"{member['id']:016x}", now) for member in members if member['id'] not in remaining)
    if dkp.UNION_RULE_PERIODS in record:
        periods = record[dkp.UNION_RULE_PERIODS]
        for former in set(record['members']) - set(remaining):
            periods[f'{former:016x}'][-1][1] = now
    record.update(members=remaining, departed=departed)


def active_inquiry(record, guild, now):
    row = record.get('requests', {}).get(f'{guild:016x}')
    return row if row is not None and row['at'] <= now < row['at']+INQUIRY_SECONDS else None


def badge_taken(unions, pending, word):
    return any(record['word'] == word for _, record, _ in unions.values()) or any(
        record['word'] == word for record in pending)


def view(union_id, record, members, *, now, duties=None, elites=(), dkp_admins=()):
    leader = members[0]
    chief = next(actor for actor in leader['members'] if actor['id'] == leader['leader'])
    if duties is None:
        duties = {family['leader']: LEADER if i == 0 else VICE for i, family in enumerate(members)}
    _, power, bought = (power_account(record, now) if union_id else (0, rules()['iPowerInitial'], 0))
    return dict(id=union_id, name=record['name'], word=record['word'], badge=bool(union_id and record['word']),
                leader=chief['id'],
                leader_name=chief['name'], leader_family=leader['name'], members=members,
                money=record.get('money', 0), treasury=tuple(record.get(field, 0) for field in TREASURY_FIELDS),
                power=power, power_bought=bought, elites=tuple(sorted(elites)),
                authorities=tuple(authority(record, duty) for duty in range(4)), duties=duties,
                dkp_admins=tuple(sorted(dkp_admins)))


def formation(team, families, founder, cooling_down):
    config = rules()
    if (team is None or team['leader'] != founder
            or not config['nFamilyUnionMinCount'] <= len(team['members']) <= config['nFamilyUnionMaxCount']):
        raise ValueError('请由队长带领2至4位帮主创建帮派联盟。')
    if ({(map_id, instance) for _, map_id, _, instance in team['scopes']} != {(CITY, 0)}
            or not all(team['member_readiness'].values())):
        raise ValueError('请让队伍中的帮主在杭州同场集合后创建帮派联盟。')
    by_leader = {family['leader']: family for family in families.values()}
    members = []
    for actor in (founder, *(actor for actor in team['members'] if actor != founder)):
        family = by_leader.get(actor)
        if family is None or family['level'] < config['nFamilyLevel']:
            raise ValueError('队伍每位角色都须是至少2级帮派的帮主。')
        if family['union_id']:
            raise ValueError('队伍中有帮派已加入帮派联盟。')
        if family['id'] in cooling_down:
            raise ValueError('队伍中有帮派尚在退出联盟后的3天冷却期。')
        members.append(family)
    if len({family['alliance'] for family in members}) != 1:
        raise ValueError('只有同盟会的帮派可以组成帮派联盟。')
    return members


def validate(data, actor):
    from social_state import _hex, _id_key, _integer, _text

    if type(data) is not dict or data.keys() - {'notices'} != initial().keys():
        raise ValueError('无效帮派联盟存档')
    owned, pending, result = data['owned'], data['pending'], data['result']
    config = rules()
    minimum, maximum = config['nFamilyUnionMinCount'], config['nFamilyUnionMaxCount']

    def check_name(row):
        if not valid_name(row['name']):
            raise ValueError('无效帮派联盟名称')
        word = row['word']
        if type(word) is not str or '\0' in word or len(word.encode('utf-8')) > 6:
            raise ValueError('无效帮派联盟徽字')

    if type(owned) is not dict or len(owned) > 4096:
        raise ValueError('无效帮派联盟记录目录')
    for key, row in owned.items():
        _id_key(key, 'union.id')
        if (type(row) is not dict
                or row.keys() - {'requests', 'departed', 'governance', 'money', 'power_account', 'events', 'gift_events', 'production',
                                 *TREASURY_FIELDS, dkp.RULE_LOG, dkp.UNION_RULE_PERIODS}
                != {'name', 'word', 'created_at', 'members'}):
            raise ValueError('无效帮派联盟记录')
        check_name(row)
        _integer(row['created_at'], 1, 2**31-1, 'union.created_at')
        if 'events' in row:
            _validate_events(row['events'])
        if 'gift_events' in row:
            _validate_events(row['gift_events'], gifts=True)
        if 'production' in row:
            production.validate(row['production'])
        for field in ('money', *TREASURY_FIELDS):
            if field in row:
                _integer(row[field], 0, 2**63-1, f'union.{field}')
        if 'power_account' in row:
            account = row['power_account']
            if type(account) is not list or len(account) != 3:
                raise ValueError('无效联盟行动力账目')
            day, power, bought = account
            _integer(day, day_start(row['created_at']), 2**31-1, 'union.power.day')
            _integer(power, config['iPowerMin'], config['iPowerMax'], 'union.power')
            _integer(bought, 1, config['iPowerBuyLimit'], 'union.power.bought')
            if day != day_start(day):
                raise ValueError('无效联盟行动力账期')
        if type(row['members']) is not list or row['members'] and not minimum <= len(row['members']) <= maximum:
            raise ValueError('无效帮派联盟成员数')
        for guild in row['members']:
            _integer(guild, 1, 2**64-1, 'union.guild')
        if len(set(row['members'])) != len(row['members']):
            raise ValueError('重复的帮派联盟成员')
        requests, departed = row.get('requests', {}), row.get('departed', {})
        if type(requests) is not dict or len(requests) > 4096 or type(departed) is not dict or len(departed) > 4096:
            raise ValueError('无效帮派联盟申请或离盟记录')
        for guild, inquiry in requests.items():
            _id_key(guild, 'union.request.guild')
            if (int(guild, 16) in row['members'] or not row['members'] or type(inquiry) is not dict
                    or inquiry.keys() - {'by'} != {'at', 'kind', 'token'}):
                raise ValueError('无效帮派联盟申请记录')
            _integer(inquiry['at'], row['created_at'], 2**31-1, 'union.request.time')
            _integer(inquiry['kind'], APPLICATION, INVITATION, 'union.request.kind')
            _hex(inquiry['token'], 64, 'union.request.token')
            if 'by' in inquiry:
                _integer(inquiry['by'], 1, 2**64-1, 'union.request.inviter')
        for guild, at in departed.items():
            _id_key(guild, 'union.departed.guild')
            _integer(at, row['created_at'], 2**31-1, 'union.departed.time')
        if 'governance' in row:
            _validate_governance(row)
        if dkp.RULE_LOG in row or dkp.UNION_RULE_PERIODS in row:
            _validate_dkp_rules(row)
    if pending is not None:
        if type(pending) is not dict or pending.keys() != {'id', 'at', 'name', 'word', 'team', 'leaders', 'agreed'}:
            raise ValueError('无效帮派联盟创建会话')
        check_name(pending)
        _integer(pending['id'], 1, 2**64-1, 'union.session')
        _integer(pending['at'], 1, 2**31-1, 'union.time')
        _integer(pending['team'], 1, 2**64-1, 'union.team')
        leaders = pending['leaders']
        if type(leaders) is not list or not minimum <= len(leaders) <= maximum:
            raise ValueError('无效帮派联盟创建队伍')
        for entry in leaders:
            if type(entry) is not list or len(entry) != 2:
                raise ValueError('无效帮派联盟创建成员')
            _integer(entry[0], 1, 2**64-1, 'union.actor')
            _integer(entry[1], 1, 2**64-1, 'union.guild')
        actors, guilds = zip(*leaders)
        if actors[0] != actor or len(set(actors)) != len(leaders) or len(set(guilds)) != len(leaders):
            raise ValueError('无效帮派联盟创建队长或成员')
        agreed = pending['agreed']
        if (type(agreed) is not list or not 1 <= len(agreed) < len(leaders)
                or agreed[0] != actor or any(type(a) is not int or a not in actors for a in agreed)
                or len(set(agreed)) != len(agreed)):
            raise ValueError('无效帮派联盟创建确认')
    if result is not None:
        if type(result) is not list or len(result) != 2 or type(result[1]) is not bool:
            raise ValueError('无效帮派联盟创建结果')
        _integer(result[0], 1, 2**64-1, 'union.result')
    notices = data.get('notices', {})
    if type(notices) is not dict or len(notices) > 4096:
        raise ValueError('无效帮派联盟通知列表')
    for token, notice in notices.items():
        _hex(token, 64, 'union.notice.token')
        if type(notice) is not list or len(notice) != 3 or type(notice[1]) is not bool:
            raise ValueError('无效帮派联盟通知')
        if type(notice[0]) is not int or notice[0] not in (APPLICATION, INVITATION, ELITE_NFY, DKP_ADMIN_NFY):
            raise ValueError('无效帮派联盟通知类型')
        _text(notice[2], 31, 'union.notice.family_name')


def _validate_events(log, *, gifts=False):
    from social_state import _integer, _text

    if type(log) is not dict or log.keys() != {'cursor', 'rows'} or type(log['rows']) is not list:
        raise ValueError('无效帮派联盟事件记录')
    _integer(log['cursor'], 1, 2**31-1, 'union.events.cursor')
    if len(log['rows']) != min(log['cursor'], EVENT_RING_SIZE):
        raise ValueError('帮派联盟事件记录与游标不一致')
    for row in log['rows']:
        if type(row) is not list or len(row) < 3 or type(row[0]) is not str or row[0] not in EVENT_FORMATS:
            raise ValueError('无效帮派联盟事件类型')
        kind, at, *values = row
        if (kind == 'gift') != gifts:
            raise ValueError('帮派联盟事件类别不符')
        _integer(at, 1, 2**31-1, 'union.event.at')
        if kind == 'hire':
            if len(values) != 4:
                raise ValueError('无效领地雇佣事件字段。')
            site, guild, actor, orders = values
            if type(site) is not int or str(site) not in guards.rules()['sites'] or type(orders) is not list:
                raise ValueError('无效领地雇佣事件。')
            _text(guild, 31, 'union.event.family')
            _text(actor, 31, 'union.event.actor')
            guards.validate_orders(orders)
            continue
        fields = EVENT_FORMATS[kind][2]
        if len(fields) != len(values):
            raise ValueError('无效帮派联盟事件字段')
        for field, value in zip(fields, values):
            if field == 's':
                _text(value, 31, 'union.event.name')
            elif field == 'r':
                _text(value, 59, 'union.event.reason', empty=True)
            elif field == 'Q':
                _integer(value, 1, 2**64-1, 'union.event.operator')
            elif field == 'B':
                if type(value) is not int or value not in duty_rules():
                    raise ValueError('无效帮派联盟事件职位')
            else:
                _integer(value, 0, (2**63-1 if field == 'q' else 2**31-1), 'union.event.amount')


def _validate_dkp_rules(record):
    from social_state import _id_key, _integer

    log = record.get(dkp.RULE_LOG)
    periods = record.get(dkp.UNION_RULE_PERIODS)
    dkp.validate_rule_log(log)
    if log[0][0] < record['created_at'] or type(periods) is not dict or not 1 <= len(periods) <= 4096:
        raise ValueError('无效联盟DKP计分周期。')
    active = set()
    for key, dates in periods.items():
        _id_key(key, 'union.dkp.guild')
        if type(dates) is not list or not 1 <= len(dates) <= 4096:
            raise ValueError('无效帮派的联盟DKP计分周期。')
        earliest = log[0][0]
        for i, row in enumerate(dates):
            if type(row) is not list or len(row) != 2:
                raise ValueError('无效联盟DKP计分时段。')
            start, end = row
            _integer(start, earliest, 2**31-1, 'union.dkp.start')
            _integer(end, start if end else 0, 2**31-1, 'union.dkp.end')
            if end:
                earliest = end
            elif i == len(dates) - 1:
                active.add(int(key, 16))
            else:
                raise ValueError('上一段联盟DKP计分时段尚未结束。')
    if active != set(record['members']):
        raise ValueError('联盟DKP计分名单与当前成员帮派不符。')


def _validate_governance(record):
    from social_state import _id_key, _integer

    data = record['governance']
    if type(data) is not dict or data.keys() - {'dkp_admins'} != {'duties', 'elites', 'auth'} or not record['members']:
        raise ValueError('无效帮派联盟职务存档')
    duties, elites, auth, admins = data['duties'], data['elites'], data['auth'], data.get('dkp_admins', {})
    if (type(duties) is not dict or len(duties) > duty_rules()[ELDER][0]+duty_rules()[SPECIAL][0]
            or type(elites) is not dict or len(elites) > MAX_ELITES or type(auth) is not dict
            or not auth.keys() <= {'1', '2', '3'} or type(admins) is not dict or len(admins) > MAX_DKP_ADMINS):
        raise ValueError('无效帮派联盟职务、精英或权限目录')
    for value in auth.values():
        _integer(value, 0, 2**32-1, 'union.auth')
    for field, rows, width in (('duties', duties, 4), ('elites', elites, 3), ('dkp_admins', admins, 3)):
        for actor, row in rows.items():
            _id_key(actor, 'union.'+field)
            if type(row) is not list or len(row) != width:
                raise ValueError('无效帮派联盟成员职务记录')
            _integer(row[0], 1, 2**64-1, 'union.appointment.guild')
            if row[0] not in record['members']:
                raise ValueError('联盟职务引用了非成员帮派')
            _integer(row[1], 0, 2**31-1, 'union.appointment.joined')
            _integer(row[2], 0, 4096, 'union.appointment.exits')
            if width == 4:
                _integer(row[3], ELDER, SPECIAL, 'union.appointment.duty')
    for duty in (ELDER, SPECIAL):
        if sum(row[3] == duty for row in duties.values()) > duty_rules()[duty][0]:
            raise ValueError('帮派联盟职务超过原名额')


def _summary(union):
    if union is None:
        return bytes(8) + cs(b'') + bytes(12)
    return (struct.pack('>Q', union['id']) + cs(union['name'].encode())
            + struct.pack('>Qi', union['leader'], len(union['members'])))


def build_list(unions, kind, page, size):
    if not kind:
        limit = rules()['nFamilyUnionMaxCount']
        unions = [row for row in unions if len(row['members']) < limit]
    pages = (len(unions) + size - 1)//size
    current = min(page, max(1, pages))
    rows = unions[(current-1)*size:current*size]
    return response(LIST_RSP, struct.pack('>iBiii', 0, kind, pages, current, len(rows))
                    + b''.join(_summary(row) for row in rows))


def build_search(union, error=0):
    return response(SEARCH_RSP, struct.pack('>i', error) + _summary(union))


def _member(family):
    from family_free_war import rules as war_rules

    return (struct.pack('>Q', family['id']) + cs(family['name'].encode())
            + struct.pack('>Qii', family['leader'], family['level'], family['logo'])
            + cs(family['word'].encode())
            + struct.pack('>iiq5i', 0, family['exp'], family['money'], family['jade'],
                          family.get('power', 0), war_rules()[0]['nPowerMax'],
                          len(family['members']), family['member_max'])
            + bytes(8) + cs(family['name'].encode()) + bytes(5))


def _info(union):
    if union is None:
        union = dict(id=0, name='', word='', badge=False, leader=0, leader_name='', leader_family='', members=(), power=0,
                     money=0, treasury=(0, 0), power_bought=0, authorities=(0,)*4, duties={})
    members = union['members']
    auth = b''.join(value.to_bytes(8, 'little') for value in union['authorities'])
    duties = bytearray()
    for duty in range(4):
        actors = [rid for rid, role in sorted(union['duties'].items()) if role == duty]
        duties.extend(struct.pack(f'>i{len(actors)}Q', len(actors), *actors))
    return (struct.pack('>Q', union['id']) + cs(union['leader_name'].encode()) + struct.pack('>Q', union['leader'])
            + cs(union['leader_family'].encode()) + cs(union['name'].encode())
            + struct.pack('>i', len(members)) + b''.join(_member(family) for family in members)
            + auth + duties + struct.pack('>3q', union['money'], *union['treasury']) + bytes(32)
            + struct.pack('>QQBii', union['power'], 0, 0, 0, 0)
            + cs(union['word'].encode()) + struct.pack('>Bi', union['badge'], union['power_bought']) + bytes(18))


def build_info(union, *, created=False):
    return response(INFO_NFY, bytes((not created,)) + _info(union))


def build_invite(session, union):
    return response(CREATE_INVITE, struct.pack('>Q', session) + _info(union))


def build_application(guild, name):
    return response(APPLY_NFY, struct.pack('>Q', guild) + cs(name.encode()))


def build_join_invite(union):
    return response(INVITE_NFY, struct.pack('>Q', union['id']) + _info(union))


def build_member_result(kind, agreed, name):
    return response(MEMBER_RESULT, bytes((kind, agreed)) + cs(name.encode()))


def build_member_role_notice(mid, actor, operator, granted):
    return response(mid, struct.pack('>Q', actor) + cs(operator.encode()) + bytes((granted,)))


def build_elite_notice(actor, operator, granted):
    return build_member_role_notice(ELITE_NFY, actor, operator, granted)


def build_elites(elites, error=0):
    return response(ELITES_RSP, struct.pack(f'>ii{len(elites)}Q', error, len(elites), *elites))


def build_dkp_admins(admins, error=0):
    return response(DKP_ADMINS_RSP, struct.pack(f'>ii{len(admins)}Q', error, len(admins), *admins))


def build_roster(mid, union_id, rows, error=0):
    if mid == ACTORS_REQ:
        body = b''.join(struct.pack('>Q', actor) + cs(name.encode()) + struct.pack('>QB', guild, elite)
                        for actor, name, guild, elite in rows)
    else:
        body = b''.join(struct.pack('>QQB', actor, guild, elite) for actor, _, guild, elite in rows)
    return response(ACTORS_RSP if mid == ACTORS_REQ else ELITE_CANDIDATES_RSP,
                    struct.pack('>iQi', error, union_id, len(rows)) + body)


def build_result(mid, error=0, *, name='', word='', distributed=()):
    body = struct.pack('>i', error)
    if mid in DISTRIBUTIONS:
        count = len(distributed)
        body += struct.pack(f'>B{count}Q{count}i', count, *distributed, *(0,)*count)
    if mid in (RENAME_REQ, CHECK_NAME_REQ):
        body += cs(name.encode())
    if mid in (SET_BADGE_REQ, CHECK_BADGE_REQ):
        body += cs(word.encode())
    return response(RESPONSES[mid], body)
