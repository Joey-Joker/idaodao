"""帮派活动积分及北京时间统计。"""
from time import gmtime

from actor_activity_state import OFFSET
from weekly_calendar_state import week_start


# FamilyDKPScoreTable and the client score-type enum at 0x2CD5E79/0x2CD5EE3.
SAVE_VERSION = 207
ADJUST_SAVE_VERSION = 224
RULE_SAVE_VERSION = 225
EVENT_SAVE_VERSION = 226
UNION_RULE_SAVE_VERSION = 230
ADJUST_ACTION = 'dkp_adjust'
RULE_ACTION = 'dkp_rules'
UNION_RULE_ACTION = 'union_dkp_rules'
RULE_LOG = 'dkp_rule_log'
UNION_RULE_PERIODS = 'dkp_rule_periods'
RULE_COST, RULE_WEEK_LIMIT = 500_000, 30
ADMIN_DUTIES = frozenset((1, 12))  # FamilyAuthTable.bDKP
ADMIN_AUTH = 1 << 23
ADJUST_KINDS = (8, 9)
MAX_ADJUST = 1000  # FamilyTable.llActorDKPSetValueMin/Max are -1000/+1000.
MAX_SCORE = 2**63 - 1
ACTIVITY, PLUNDER, MANOR_CHALLENGE = 0, 12, 16
MONEY, JADE, COMMISSION, WINE, DRUNK = 2, 3, 4, 5, 6
TIMES_PER_POINT = {MONEY: 100_000, JADE: 10, COMMISSION: 10, WINE: 1, DRUNK: 1}
RECORDED_PVP_ACTIVITIES = frozenset((PLUNDER, MANOR_CHALLENGE))
# FamilyDKPScoreTable, binary rows at 1027345954. ID: (kind, play, score, argument).
RULES = {0: (5, 0, 1, 1), 1: (6, 0, 1, None), 3: (4, 0, 1, 10),
         4: (0, 1, 50, 12), 7: (0, 1, 20, 16), 8: (2, 0, 1, 100_000),
         9: (3, 0, 1, 10), 10: (0, 1, 20, 33), 12: (10, 1, 4, None), 13: (11, 1, 4, None)}
COUNT_RULES = {MONEY: 8, JADE: 9, COMMISSION: 3, WINE: 0, DRUNK: 1}
ACTIVITY_RULES = {argument: rule for rule, (kind, _, _, argument) in RULES.items() if kind == ACTIVITY}


def rule_score(family, rule, *, at=None):
    if family is not None:
        log = family.get(RULE_LOG, ())
        for start, end, shared in family.get('dkp_union_rates', ()):
            # Membership changes also use the next whole second for activity scoring.
            if (not end if at is None else start < at and (not end or at <= end)):
                log = shared
                break
        for changed, _, _, entries in reversed(log):
            # Existing activity receipts record whole seconds, so changes take effect the following second.
            if at is not None and changed >= at:
                continue
            for index, _, score in entries:
                if index == rule:
                    return score
    return RULES[rule][2]


def validate_rule_log(log):
    from social_state import _integer, _text

    if type(log) is not list or not log:
        raise ValueError('无效帮派DKP规则历史。')
    scores = {rule: data[2] for rule, data in RULES.items()}
    latest = 1
    for row in log:
        if type(row) is not list or len(row) != 4:
            raise ValueError('无效帮派DKP规则历史记录。')
        at, actor, reason, entries = row
        _integer(at, latest, 2**31-1, 'family_dkp.rules.at')
        _integer(actor, 1, 2**64-1, 'family_dkp.rules.actor')
        _text(reason, 30, 'family_dkp.rules.reason')
        latest = at
        if type(entries) is not list or not 1 <= len(entries) <= len(RULES):
            raise ValueError('无效帮派DKP规则修改数量。')
        seen = set()
        for update in entries:
            if type(update) is not list or len(update) != 3:
                raise ValueError('无效帮派DKP规则变更。')
            index, old, new = update
            if (type(index) is not int or index not in scores or index in seen
                    or type(old) is not int or old != scores[index] or old == new):
                raise ValueError('帮派DKP规则变更与历史不符。')
            _integer(new, 0, 100, 'family_dkp.rules.score')
            scores[index] = new
            seen.add(index)


def record(social, guild, kind, count, now, *, family=None):
    ledger = social['family_dkp'].setdefault(f'{guild:016x}', dict(commissions=0, records=[]))
    if kind == COMMISSION:
        points, ledger['commissions'] = divmod(ledger['commissions'] + count, TIMES_PER_POINT[kind])
    else:
        points = count // TIMES_PER_POINT[kind]
    if points:
        score = rule_score(family, COUNT_RULES[kind], at=int(now))
        if score:
            row = [int(now), kind, points * score]
            if score != 1 and kind != DRUNK:
                row.append(points * TIMES_PER_POINT[kind])
            ledger['records'].append(row)


def pve_records(social, guild, now):
    ledger = social['family_dkp'].get(f'{guild:016x}')
    if ledger is None:
        return []
    return [(at, kind, points) if kind == DRUNK else
            (at, kind, points, quantity[0] if quantity else points * TIMES_PER_POINT[kind])
            for at, kind, points, *quantity in ledger['records'] if at <= now]


def record_pvp_activity(social, guild, activity, at, *, family=None):
    points = rule_score(family, ACTIVITY_RULES[activity], at=at)
    if not points:
        return
    ledger = social['family_dkp'].setdefault(f'{guild:016x}', dict(commissions=0, records=[]))
    ledger.setdefault('activities', []).append([at, activity, points])


def pvp_records(social, guild, now):
    ledger = social['family_dkp'].get(f'{guild:016x}', {})
    return [(at, ACTIVITY, points, activity)
            for at, activity, points in ledger.get('activities', []) if at <= now]


def records_for(actors, family, members, now):
    from family_xiaoye import dkp_records

    guild = family['id']
    pvp = dkp_records(actors, guild, members, now, family=family)
    result = {}
    for actor in members:
        social = actors[actor]
        records = (pve_records(social, guild, now), pvp[actor] + pvp_records(social, guild, now))
        ledger = social['family_dkp'].get(f'{guild:016x}', {})
        for at, play, amount, operator, reason in ledger.get('adjustments', ()):
            if at <= now:
                records[play].append((at, ADJUST_KINDS[play], amount, operator, reason))
        result[actor] = records
    return result


def score_periods(records, now):
    week = week_start(now)
    month = gmtime(now + OFFSET)[:2]
    earned, spent = [0, 0, 0], [0, 0, 0]
    for at, _, amount, *_ in records:
        periods = earned if amount > 0 else spent
        amount = abs(amount)
        periods[0] += amount
        if at >= week:
            periods[1] += amount
        if gmtime(at + OFFSET)[:2] == month:
            periods[2] += amount
    return earned, spent


def totals(records, now):
    earned, spent = score_periods(records, now)
    return earned[0] - spent[0], earned[1], earned[2]
