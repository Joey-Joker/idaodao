"""歃血堂生产、联盟成品库存及原生回包。"""
import struct

from build_create_role_probe import cs
from skill_protocol import response
from weekly_calendar_state import week_start


START_REQ, START_RSP, CANCEL_REQ, CANCEL_RSP, STATUS_REQ, STATUS_RSP = range(0x5062, 0x5068)
STOCK_REQ, STOCK_RSP, GIVE_REQ, GIVE_RSP = range(0x5e01, 0x5e05)
ACTIONS = {START_REQ: 'manor_produce', CANCEL_REQ: 'manor_cancel_produce'}
REQUESTS = ACTIONS.keys() | {STATUS_REQ, STOCK_REQ, GIVE_REQ}
KIND, AUTH = 22, 1 << 30
DUTIES = frozenset((1, 12))
ITEM, FEE, WEEK_LIMIT = 40101402, 150_000_000, 1
# ManorBuildingProduceTable，建筑1至10级每件所需秒数。
DURATIONS = (432000, 432000, 410400, 388800, 367200, 345600, 302400, 259200, 216000, 172800)


def initial():
    return dict(stock=0, buildings={})


def capacity():
    from family_gift_depot import rules
    return rules()['gift_limits'][str(ITEM)][0]


def key(site, slot):
    return f'{site}:{slot}'


def due(state, now):
    return any(row['queue'] and row['queue'][0][2] <= now for row in state['buildings'].values())


def settle(state, now):
    for row in state['buildings'].values():
        pending = [job for job in row['queue'] if now < job[2]]
        state['stock'] += len(row['queue']) - len(pending)
        row['queue'] = pending


def start(state, site, slot, family, level, now, balance, product, quantity):
    if product != ITEM or not 1 <= quantity <= WEEK_LIMIT:
        raise ValueError('生产物品或数量不符合歃血堂配方。')
    index = key(site, slot)
    week = week_start(now)
    row = state['buildings'].get(index)
    if row is None or row['family'] != family:
        if row is not None and row['queue']:
            raise ValueError('该槽位仍有此前占领帮派的生产订单。')
        row = state['buildings'][index] = dict(family=family, week=week, ordered=0, queue=[])
    if row['week'] > week:
        raise ValueError('当前时间早于生产账期。')
    if row['week'] != week:
        row.update(week=week, ordered=0)
    if row['ordered']+quantity > WEEK_LIMIT:
        raise ValueError('该建筑本周生产次数已用完。')
    if balance < FEE*quantity:
        raise ValueError('联盟资金不足。')
    reserved = sum(len(building['queue']) for building in state['buildings'].values())
    if state['stock']+reserved+quantity > capacity():
        raise ValueError('联盟激励仓库没有足够的成品空间。')
    started = row['queue'][-1][2] if row['queue'] else now
    row['queue'].append([now, started, started+DURATIONS[level-1]])
    row['ordered'] += quantity
    return balance-FEE*quantity


def cancel(state, site, slot, family, now, balance):
    row = state['buildings'].get(key(site, slot))
    if row is None or row['family'] != family:
        raise ValueError('当前建筑没有排队的生产订单。')
    waiting = [job for job in row['queue'] if job[1] > now]
    if not waiting:
        raise ValueError('只有尚未开工的排队订单可以取消。')
    row['queue'] = [job for job in row['queue'] if job[1] <= now]
    row['ordered'] -= sum(week_start(job[0]) == row['week'] for job in waiting)
    return balance+FEE*len(waiting)


def encode_status(site, slot, family, state, now):
    row = state['buildings'].get(key(site, slot))
    if row is None or row['family'] != family:
        ordered, queue = 0, ()
    else:
        ordered = row['ordered'] if week_start(now) == row['week'] else 0
        queue = [job for job in row['queue'] if now < job[2]]
    begin, end = (queue[0][1], queue[0][2]) if queue else (0, 0)
    return struct.pack('>11i', slot, bool(queue), ITEM if queue else 0, len(queue), len(queue),
                       begin, end, 1, ITEM, ordered, WEEK_LIMIT)


def result(mid, error=0):
    return response(START_RSP if mid == START_REQ else CANCEL_RSP, struct.pack('>i', error))


def status(rows=()):
    return response(STATUS_RSP, struct.pack('>i', len(rows)) + b''.join(rows))


def stock(count=0):
    body = struct.pack('>3i', 1, ITEM, count) if count else bytes(4)
    return response(STOCK_RSP, body)


def given(recipient=0, item=0, count=0, reason='', error=0):
    return response(GIVE_RSP, struct.pack('>Qii', recipient, item, count) + cs(reason.encode()) + struct.pack('>i', error))


def validate(state):
    from social_state import _integer

    if type(state) is not dict or state.keys() != initial().keys() or type(state['buildings']) is not dict:
        raise ValueError('无效领地生产存档。')
    cap = capacity()
    _integer(state['stock'], 0, cap, 'manor.production.stock')
    from family_manor_buildings import rules
    slots = rules()['slots']
    total = state['stock']
    for index, row in state['buildings'].items():
        site, _, slot = index.partition(':')
        if site not in slots or slot not in slots[site]:
            raise ValueError('无效领地生产槽位。')
        if type(row) is not dict or row.keys() != {'family', 'week', 'ordered', 'queue'} or type(row['queue']) is not list:
            raise ValueError('无效领地生产队列。')
        _integer(row['family'], 1, 2**64-1, 'manor.production.family')
        _integer(row['week'], 1, 2**31-1, 'manor.production.week')
        _integer(row['ordered'], 0, WEEK_LIMIT, 'manor.production.ordered')
        if week_start(row['week']) != row['week']:
            raise ValueError('无效领地生产账期。')
        end = 0
        for job in row['queue']:
            if type(job) is not list or len(job) != 3:
                raise ValueError('无效领地生产订单。')
            ordered, start_at, finish = job
            _integer(ordered, 1, 2**31-1, 'manor.production.placed')
            _integer(start_at, max(ordered, end), 2**31-1, 'manor.production.start')
            _integer(finish, start_at+min(DURATIONS), 2**31-1, 'manor.production.finish')
            if finish-start_at not in DURATIONS or week_start(ordered) > row['week']:
                raise ValueError('无效领地生产时长或订单账期。')
            end = finish
        total += len(row['queue'])
    if total > cap:
        raise ValueError('领地生产储备超过联盟仓库容量。')
