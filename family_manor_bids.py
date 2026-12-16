"""领地挑战的竞标账目、规则与原生包体。"""
import struct

from actor_activity_state import DAY, day_start
from build_create_role_probe import cs
from skill_protocol import response


BID_REQ, BID_RSP = 0x503c, 0x503d
TOP_REQ, TOP_RSP = 0x506e, 0x506f
REQUESTS = frozenset((BID_REQ, TOP_REQ))
BID_ACTION = 'manor_bid'
SITE_TYPES = {1: 2, 2: 1, 3: 3}
TARGET_TIERS = {1: (), 2: (1, 2), 3: (2, 3), 4: (3,)}
NEUTRAL_SITES = frozenset((19, 20))
LEVEL = {1: 6, 2: 7, 3: 6}
RANK_LIMIT = 20
PRICE_UNIT = 10_000
PENALTY_SAVE_VERSION = 194
PENALTY_INTERVAL = 3 * DAY
PENALTY_PRICES = (1, 50, 100, 500, 1000, 2000, 3000, 5000, 8000, 10000)
MINUTE = 60
MAX_EXTENSION = 240
FIGHT_START = (21 * 60 + 30) * MINUTE
FIGHT_END = (22 * 60 + 30) * MINUTE
EMPTY_BID = struct.pack('>iqQ', 0, 0, 0) + cs(b'') + struct.pack('>iQ', 0, 0) + cs(b'')

# ManorBattleBidTable：开放分钟、截止分钟、起价、区间以下加价、各区间起点及加价。
RULES = {
    1: (1380, 1390, 8, 4, (25, 45, 80, 140, 250), (8, 15, 30, 60, 120)),
    2: (1355, 1375, 10, 5, (30, 60, 100, 200, 400), (10, 20, 50, 100, 200)),
    3: (1395, 1405, 5, 2, (13, 25, 45, 85, 150), (4, 10, 20, 40, 80)),
}


def window(day, kind):
    start, end, *_ = RULES[kind]
    return day + start * MINUTE, day + end * MINUTE


def minimum(kind, top):
    _, _, base, increment, thresholds, raises = RULES[kind]
    if not top:
        return base * 1_000_000
    for threshold, raise_by in reversed(tuple(zip(thresholds, raises))):
        if top >= threshold * 1_000_000:
            return top + raise_by * 1_000_000
    return top + increment * 1_000_000


def penalty_at(penalty, now):
    if penalty is None:
        return 0, 0
    layers, base = penalty
    elapsed = max(0, now - base) // PENALTY_INTERVAL
    return (layers - elapsed, base + elapsed * PENALTY_INTERVAL) if elapsed < layers else (0, 0)


def bid_rows(families, ledger='manor_bids'):
    groups = {}
    for family in families.values():
        for key, bid in family.get(ledger, {}).items():
            groups.setdefault((int(key.partition(':')[0]), bid['site']), []).append((family['id'], bid))
    for rows in groups.values():
        rows.sort(key=lambda pair: (-pair[1]['price'], pair[1]['at'], pair[0]))
    return groups


def displayed(groups, site, kind, now):
    day = day_start(now)
    previous = groups.get((day - DAY, site))
    if previous and now < window(day, kind)[0]:
        return day - DAY, previous
    return day, groups.get((day, site), ())


def encode_bid(phase, guild, top, end, unions):
    union, name = unions.get(guild, (0, ''))
    return (struct.pack('>iqQ', phase, top['price'] // PRICE_UNIT if top else 0, union) + cs(name.encode())
            + struct.pack('>iQ', end, guild) + cs(top['name'].encode() if top else b''))


def encode_battle(kind, day, rows, now, unions):
    opens, base_end = window(day, kind)
    end = max((bid['end'] for _, bid in rows), default=base_end)
    phase = 0 if now < opens else 1 if now < end else 2
    guild, top = rows[0] if rows else (0, None)
    incoming = [(guild, top)] if top is not None and top['status'] == 'winner' else ()
    units = b''.join(struct.pack('>Q', guild) + cs(bid['name'].encode()) + bytes((bid['source'],))
                     for guild, bid in incoming)
    attack = encode_bid(phase, guild, top, end if rows or phase == 1 else 0, unions)
    fight_start, fight_end = (day + DAY + FIGHT_START, day + DAY + FIGHT_END) if incoming else (0, 0)
    active = (struct.pack('>Bi', kind, len(incoming)) + units
              + struct.pack('>iBii', len(incoming), bool(incoming), fight_end, fight_start) + attack + EMPTY_BID)
    return tuple(active if battle == kind else bytes((battle,)) + bytes(17) + EMPTY_BID * 2 for battle in range(4))


def bid_reply(*, site=0, kind=0, error=0):
    return response(BID_RSP, struct.pack('>iBB', error, kind, site))


def top_reply(*, site=0, kind=0, defend=0, error=0, rows=()):
    ranked = b''.join(cs(bid['name'].encode()) + struct.pack('>qi', bid['price'] // PRICE_UNIT, bid['at'])
                      for _, bid in rows[:10])
    return response(TOP_RSP, struct.pack('>iBBBi', error, site, kind, defend, min(len(rows), 10)) + ranked)


def validate(book):
    if type(book) is not dict or len(book) > 3:
        raise ValueError('无效领地竞标账目')
    fields = {'site', 'source', 'kind', 'target', 'price', 'at', 'end', 'name', 'status'}
    for key, bid in book.items():
        if not key.isascii() or not key.isdecimal() or len(key) > 10 or key != str(int(key)):
            raise ValueError('无效领地竞标日期')
        day = int(key)
        if day_start(day) != day or type(bid) is not dict or bid.keys() - {'paid'} != fields:
            raise ValueError('无效领地竞标记录')
        limits = {'site': (1, 24), 'source': (0, 24), 'kind': (1, 3), 'target': (1, 2**64 - 1),
                  'price': (1, 2**63 - 1), 'at': (day, day + DAY - 1), 'end': (day, day + DAY - 1)}
        if any(type(bid[field]) is not int or not low <= bid[field] <= high
               for field, (low, high) in limits.items()):
            raise ValueError('无效领地竞标字段')
        start, end = window(day, bid['kind'])
        paid = bid.get('paid', bid['price'])
        if (type(paid) is not int or not bid['price'] <= paid <= 2**63 - 1 or paid % PRICE_UNIT
                or bid['price'] % PRICE_UNIT or bid['source'] == bid['site'] or not start <= bid['at'] < bid['end']
                or not end <= bid['end'] <= end + MAX_EXTENSION
                or bid['status'] not in ('pending', 'winner', 'refunded', 'expired', 'played')
                or type(bid['name']) is not str or not 0 < len(bid['name'].encode()) <= 31 or '\0' in bid['name']):
            raise ValueError('无效领地竞标状态')
