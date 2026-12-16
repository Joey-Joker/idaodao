"""帮派游学的报价、预约及原协议。"""
import struct

from actor_activity_state import DAY, day_start
from build_create_role_probe import cs
from family_free_war import rules as family_rules
from skill_protocol import response

UPDATE_REQ, UPDATE_RSP = 0x25b7, 0x25b8
LIST_REQ, LIST_RSP = 0x25b9, 0x25ba
OPEN_REQ, OPEN_RSP = 0x25bd, 0x25be
PRICE_REQ, PRICE_RSP = 0x25bf, 0x25c0
STOP_REQ, STOP_RSP = 0x25c1, 0x25c2
JOIN_REQ, JOIN_RSP = 0x25c3, 0x25c4
BLACK_LIST_REQ, BLACK_LIST_RSP = 0x267f, 0x2680
SET_BLACK_LIST_REQ, SET_BLACK_LIST_RSP = 0x2681, 0x2682
ACTIONS = {UPDATE_REQ: ('tour_update', UPDATE_RSP), OPEN_REQ: ('tour_open', OPEN_RSP),
           PRICE_REQ: ('tour_price', PRICE_RSP), STOP_REQ: ('tour_stop', STOP_RSP),
           JOIN_REQ: ('tour_join', JOIN_RSP), SET_BLACK_LIST_REQ: ('tour_block', SET_BLACK_LIST_RSP)}
REQUESTS = ACTIONS.keys() | {LIST_REQ, BLACK_LIST_REQ}
RECEIPTS = frozenset(action for action, _ in ACTIONS.values())
SAVE_VERSION = 216
JADE, MONEY = 0, 1
VISIT_LIMIT = 3
LIST_LIMIT = 24


def initial():
    return dict(offer=None, visits={}, blacklist=[])


def valid_price(kind, price):
    config, _ = family_rules()
    if kind == JADE:
        return config['nYouxuePriceMin'] <= price <= config['nYouxuePriceMax']
    if kind == MONEY:
        return config['nYouxuePriceMoneyMin'] <= price <= config['nYouxuePriceMoneyMax']
    return False


def days():
    return family_rules()[0]['nTourDays']


def validate(ledger, guild):
    if type(ledger) is not dict or ledger.keys() != {'offer', 'visits', 'blacklist'}:
        raise ValueError('无效帮派游学账目。')
    offer, visits = ledger['offer'], ledger['visits']
    if offer is not None and (type(offer) is not list or len(offer) != 2 or any(type(i) is not int for i in offer)
                              or not valid_price(*offer)):
        raise ValueError('无效帮派游学报价。')
    if type(visits) is not dict or len(visits) > VISIT_LIMIT:
        raise ValueError('帮派游学名单超过上限。')
    blacklist = ledger['blacklist']
    if (type(blacklist) is not list or len(blacklist) > family_rules()[0]['iTourBlackListMaxCount']
            or any(type(target) is not int or not 0 < target < 2**64 or target == guild for target in blacklist)
            or blacklist != sorted(set(blacklist))):
        raise ValueError('无效帮派游学黑名单。')
    for key, row in visits.items():
        target = int(key, 16)
        if key != f'{target:016x}' or not 0 < target < 2**64 or target == guild:
            raise ValueError('无效游学帮派编号。')
        if type(row) is not list or len(row) != 4 or any(type(i) is not int for i in row):
            raise ValueError('无效帮派游学预约。')
        kind, price, start, paid = row
        if (not valid_price(kind, price) or not 0 < start <= paid < start+days()*DAY or paid >= 2**31
                or start != day_start(start) or paid != day_start(paid)):
            raise ValueError('无效帮派游学预约。')


def active_visits(family, day):
    return ((int(key, 16), row) for key, row in family.get('tour', {}).get('visits', {}).items()
            if row[2] <= day == row[3])


def blocks(host, payer):
    return payer['id'] in host.get('tour', {}).get('blacklist', ())


def accepts(host, student):
    return (host['id'] != student['id'] and host['alliance'] == student['alliance']
            and host.get('tour', {}).get('offer') is not None and not blocks(host, student))


def project(families, day):
    for family in families.values():
        family.update(tour_rows=[], tour_totals=[0, 0, 0, 0])
    for family in families.values():
        for target, (kind, price, start, _) in active_visits(family, day):
            host = families.get(target)
            if host is not None and host['alliance'] == family['alliance']:
                summary = {key: host[key] for key in ('id', 'name', 'logo', 'word', 'level')}
                family['tour_rows'].append((summary, kind, price, days()-(day-start)//DAY))
                family['tour_totals'][2*kind+1] += price
                host['tour_totals'][2*kind] += price


def wire_row(family, kind, price, left=0):
    return (struct.pack('>Q', family['id']) + cs(family['name'].encode()) + struct.pack('>i', family['logo'])
            + cs(family['word'].encode()) + struct.pack('>iiBiiBiB', 0, 0, 0, family['level'], price, kind, left, 0))


def directory(families, error=0):
    return response(LIST_RSP, struct.pack('>ii', error, len(families))
                    + b''.join(wire_row(family, *family['tour']['offer']) for family in families))


def black_list(candidates=(), blocked=(), *, error=0):
    body = struct.pack('>ii', error, len(candidates))
    body += b''.join(struct.pack('>Q', family['id']) + cs(family['name'].encode())
                     + struct.pack('>Qi', family['leader'], family['level']) for family in candidates)
    body += struct.pack(f'>i{len(blocked)}Q', len(blocked), *blocked)
    return response(BLACK_LIST_RSP, body)


def result(mid, *, error=0, price=0, kind=0, host=None):
    body = struct.pack('>i', error)
    if mid in (OPEN_REQ, PRICE_REQ):
        body += struct.pack('>iB', price, kind)
    elif mid == JOIN_REQ:
        body += struct.pack('>Q', host['id'] if host is not None else 0)
        body += cs(host['name'].encode() if host is not None else b'')
    return response(ACTIONS[mid][1], body)
