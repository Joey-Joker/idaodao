"""离线青龙秘宝的自选奖池、逐轮抽取和重置。"""
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from secrets import randbelow

from identity_state import remaining_receipt_capacity
from native_purchase_store import Offer, PurchaseError, transaction_lock
import native_qinglong_milestones as rules
import qinglong_activity_protocol as activity
import qinglong_pool_wire as wire
from skill_protocol import request_body


@lru_cache(maxsize=1)
def rounds():
    raw = (Path(__file__).parent/'static/gifts/qinglong_draw7_20261212.json').read_bytes()
    if sha256(raw).hexdigest() != 'fdbbba01adfca78ff63b7ce4b7983e42656723937618bc12fe6295166f31dd17':
        raise ValueError('青龙逐轮扣令和基础档返令表已变化')
    return json.loads(raw)['rounds']


def _bonus(index, awarded):
    # 末轮的原表返令为零。首抽必出，剩余彩蛋均匀分布在其余可返令的轮次。
    available = len(rounds())-1-index
    if not available or awarded == 4 or (index and randbelow(available) >= 4-awarded):
        return 0
    row = rounds()[index]
    point = randbelow(sum(row['weights']))
    for amount, weight in zip(row['bonus'], row['weights'], strict=True):
        point -= weight
        if point < 0:
            return amount
    raise ValueError('青龙彩蛋基础档权重错误')


def _draw(store, draft, active):
    if not active.get('selected'):
        raise PurchaseError('请先确认青龙自选奖池')
    won = active['draws'].setdefault(str(active['pool']), {})
    remaining = [k for k in active['selected'] if str(k) not in won]
    if not remaining:
        raise PurchaseError('当前青龙奖池已经抽完')
    index = len(won)
    cost = rounds()[index]['cost']
    cfg = rules.fill_catalog()[active['cfg']]
    ticket = cfg['ticket']
    store._consume_exchange_items(draft, ticket, cost)
    hit = remaining[randbelow(len(remaining))]
    _, _, offer = rules.exchange_catalog()[str(hit)]
    store._offer(offer)
    store._deliver(draft, offer, 1)
    amount = _bonus(index, active['bonus_count'])
    if amount:
        reward = Offer('qinglong.bonus', ticket, amount, 'points', 0, 1)
        store._offer(reward)
        store._deliver(draft, reward, 1)
        active['bonus_count'] += 1
    won[str(hit)] = False
    active['progress'] = min(cfg['max_progress'], active['progress']+cost)
    return wire.spin_result(0, hit, ticket if amount else 0, amount)


def _change_pool(mid, data, store, draft, active):
    if mid == wire.SPIN_REQUEST:
        return _draw(store, draft, active)
    if mid == wire.SELECT_REQUEST:
        if active.get('selected'):
            raise PurchaseError('当前奖池已确认，请先重置')
        selected = list(data)
        rules.validate_selection(active['cfg'], selected)
        active.setdefault('pool', 1)
        active.setdefault('past_selections', [])
        active.setdefault('draws', {})
        active.update(selected=selected, bonus_count=0)
        return wire.select_result(0)
    if not active.get('selected') or active['pool'] >= 6:
        raise PurchaseError('当前青龙奖池不能重置')
    active['past_selections'].append(active['selected'])
    active.update(pool=active['pool']+1, selected=[], bonus_count=0)
    return wire.reset_result(0)


ACTIONS = {
    wire.SELECT_REQUEST: ('qinglong_select', wire.decode_select, wire.select_result),
    wire.SPIN_REQUEST: ('qinglong_draw', wire.decode_spin, wire.spin_result),
    wire.RESET_REQUEST: ('qinglong_reset', wire.decode_reset, wire.reset_result),
}


def handle(session, mid, inner):
    mall = session.active[2]
    store = mall.store
    try:
        if mid == activity.STATUS_REQUEST:
            if len(request_body(mid, inner)) != 4 or int.from_bytes(inner[16:24], 'big') not in (0, mall.actor):
                return []
        else:
            operation, decode, reject = ACTIONS[mid]
            data = decode(inner, mall.actor)
    except ValueError as error:
        mall.emit('qinglong_pool_rejected', actor=mall.actor, reason=str(error))
        return []
    try:
        with transaction_lock(store):
            store.assert_current_save()
            now = int(store.wall_clock())
            context = rules.current_context(store.state.identity, now)
            if not rules.period_open(context, now):
                if mid in (activity.STATUS_REQUEST, wire.SPIN_REQUEST):
                    return activity.handle_closed(mid, inner, session.role, now=now)
                raise PurchaseError('青龙秘宝当前未开放')
            if mid == activity.STATUS_REQUEST:
                from qinglong_status_wire import status_result
                return [status_result(context, now)]
            # 请求不携带档期和奖池页码，同一原包切换档期后也不能再次扣令或重置。
            token = 'id_'+sha256(b'qinglong.pool\0'+bytes(inner)).hexdigest()
            history = store.state.identity['history']
            previous = history.get(token)
            if previous is not None:
                if previous['operation'] != operation or previous['command']['period'] != context['period']:
                    raise PurchaseError('青龙操作已在其他档期处理')
                if previous['command']['pool'] != context.get('pool', 1):
                    raise PurchaseError('该青龙请求属于已重置的奖池')
                return [*mall.snapshot_packets(), *map(bytes.fromhex, previous['response'])]
            if remaining_receipt_capacity(store.state.identity) <= 0:
                raise PurchaseError('青龙奖池事务回执已满')
            draft = deepcopy(store.state)
            active = draft.identity['activities'].setdefault(rules.KEY, context)
            reply = _change_pool(mid, data, store, draft, active)
            active['updated'] = now
            rules._save_active_context(active)
            packets = [*mall.snapshot_packets(draft), reply]
            draft.identity['history'][token] = dict(operation=operation,
                command=dict(period=active['period'], pool=active['pool']), response=[reply.hex()])
            store._commit(draft)
            mall._restore()
        return packets
    except (ValueError, OSError) as error:
        mall.emit('qinglong_pool_rejected', actor=mall.actor, reason=str(error))
        if mid == activity.STATUS_REQUEST:
            return []
        return [reject(-120008)]
