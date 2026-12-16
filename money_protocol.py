"""SCENE_MSGID_ACTOR_MONEY_SYNC (0x6CD), from saved native codecs.

This is an absolute snapshot of all 38 money types, not a delta. Callers must
preserve unrelated currencies when changing mall wallets. Evidence:
3B06960 decode; 3B06B60 field printer; 1D11380 receive; 2F94C50 cache.
"""
import struct

MONEY_TYPES = 38
BOUND_POINTS = 2
STORE_SCORE = 3
BODY_SIZE = 8 + MONEY_TYPES * (8 + 8 + 44 + 28)


def _integer(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(name)
    return value


def build_money_sync(actor, current, *, negative=None, weekly=None, accumulated=None):
    """Encode complete 6CD snapshot, including native quota/statistic records.

    current/negative: 38 u64 balances.
    weekly rows: (money_type:i32, weekly_total:i64, weekly_used:i64,
                  weekly_temp:i64, total_quota:i64, total_used:i64).
    accumulated rows: (money_type:i32, obtain:u64, obtain_start:i32,
                       consume:u64, consume_start:i32).
    Omitted metadata uses zero values with each record's real money-type index.
    """
    _integer(actor, 1, 2**64-1, 'actor')
    current = tuple(current)
    negative = tuple(negative) if negative is not None else (0,) * MONEY_TYPES
    weekly = tuple(weekly) if weekly is not None else tuple((i, 0, 0, 0, 0, 0) for i in range(MONEY_TYPES))
    accumulated = tuple(accumulated) if accumulated is not None else tuple((i, 0, 0, 0, 0) for i in range(MONEY_TYPES))
    if any(len(rows) != MONEY_TYPES for rows in (current, negative, weekly, accumulated)):
        raise ValueError('money snapshot must have 38 types')
    body = bytearray(struct.pack('>Q', actor))
    for rows in (current, negative):
        for value in rows:
            body.extend(struct.pack('>Q', _integer(value, 0, 2**64-1, 'balance')))
    for row in weekly:
        if len(row) != 6:
            raise ValueError('weekly quota row')
        _integer(row[0], -2**31, 2**31-1, 'money type')
        for value in row[1:]:
            _integer(value, -2**63, 2**63-1, 'quota')
        body.extend(struct.pack('>i5q', *row))
    for row in accumulated:
        if len(row) != 5:
            raise ValueError('accumulated row')
        for i in (0, 2, 4):
            _integer(row[i], -2**31, 2**31-1, 'type/timestamp')
        for i in (1, 3):
            _integer(row[i], 0, 2**64-1, 'accumulated value')
        body.extend(struct.pack('>iQiQi', *row))
    assert len(body) == BODY_SIZE
    return struct.pack('>III', 12+len(body), 0x6cd, 0x6cd) + body


def update_mall_balances(current, *, bound_points, score):
    """Return a snapshot with only native money types 2 and 3 replaced."""
    result = list(current)
    if len(result) != MONEY_TYPES:
        raise ValueError('money snapshot must have 38 types')
    result[BOUND_POINTS] = _integer(bound_points, 0, 2**64-1, 'bound points')
    result[STORE_SCORE] = _integer(score, 0, 2**64-1, 'store score')
    return result
