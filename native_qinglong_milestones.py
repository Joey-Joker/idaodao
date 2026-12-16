"""青龙奖池、里程碑、补进度和暴击卡兑换共用角色存档与分期账本。"""
from collections import Counter
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re
from xml.etree import ElementTree

from identity_state import remaining_receipt_capacity
from native_purchase_store import Offer, PurchaseError, transaction_lock
import qinglong_activity_protocol as wire

KEY = 'qinglong_milestones'


@lru_cache(maxsize=1)
def catalog():
    data = json.loads((Path(__file__).parent/'static/gifts/qinglong_milestone33_20261208.json').read_bytes())
    return {int(tid): row for tid, row in data['sources'].items()}


@lru_cache(maxsize=1)
def fill_catalog():
    data = json.loads((Path(__file__).parent/'static/gifts/qinglong_fill7_20261208.json').read_bytes())
    return {int(cfg): row for cfg, row in data['configs'].items()}


@lru_cache(maxsize=1)
def exchange_catalog():
    root = Path(__file__).parent/'static'
    xml = (root/'gifts/Data_Table_qinglong_QinglongRewardTable.xml').read_bytes()
    raw = (root/'mall/medal_resources/common_reward_ptt_decoded_20261112.json').read_bytes()
    if (sha256(xml).hexdigest() != '81d02a149bc9b88f7fbdb2e3c3e327b3d99d16b57e2268c042a9d55c3cd992f3' or
            sha256(raw).hexdigest() != 'f7a901a4e387ed5b48ec7a13f09fa530cf08e7d7e89dd10617bff699f700505f'):
        raise ValueError('青龙兑换原表已变化，需重新核对奖励内容')
    rewards = {row['m_nId']: row for row in json.loads(raw)}
    rows = ElementTree.fromstring(xml.replace(b'[XlsProp]', b'XlsProp'))
    result = {}
    for entry in rows.findall('./QinglongRewardTable/m_Items/m_Items'):
        key = entry.attrib['id']
        reward = rewards[int(entry.attrib['reward_id'])]
        (tid, count, flags), = zip(reward['m_nItemIdArray'], reward['m_nItemNumArray'],
                                   reward['m_nItemBindArray'], strict=True)
        kind = entry.attrib['exchange_item_id'].removeprefix('E_QINGLONG_EXCHANGE_TYPE_')
        result[key] = (int(entry.attrib['cfg_id']), kind, Offer(f'qinglong.exchange.{key}', tid, count, 'points', 0, flags))
    return result


FIELDS = frozenset(('period', 'cfg', 'starts', 'ends', 'progress', 'claimed', 'cards', 'updated'))
POOL_FIELDS = frozenset(('pool', 'selected', 'past_selections', 'bonus_count', 'draws'))
MAX_TIME = 2**63-1


def request_catalog():
    return {entry['native_progress_id'] if entry['native_progress_id'] is not None else source_id: entry
            for source_id, entry in catalog().items()}


def local_context(cfg, now):
    return dict(period=f'offline_cfg{cfg}', cfg=cfg, starts=1, ends=MAX_TIME, progress=0,
                claimed=[], cards={str(i): 0 for i in range(1, 5)}, updated=now)


def current_context(identity, now):
    context = identity['activities'].get(KEY)
    return context if context is not None else local_context(7, now)


def period_open(context, now):
    return context['starts'] <= now < context['ends'] and now >= context['updated']


def _period_payload(row):
    return {key: deepcopy(value) for key, value in row.items() if key != 'periods'}


def validate_selection(cfg, selected):
    if (type(selected) is not list or len(selected) != 12 or
            any(type(key) is not int for key in selected) or len(set(selected)) != 12):
        raise ValueError('青龙奖池须选择十二种不同的奖励')
    grades = Counter()
    for key in selected:
        award = exchange_catalog().get(str(key))
        if award is None or award[0] != cfg:
            raise ValueError('青龙奖池奖励不属于当前档期')
        grades[award[1]] += 1
    if grades != dict.fromkeys('1234', 3):
        raise ValueError('青龙奖池每档须选三种奖励')


def _validate_period(row):
    if type(row) is not dict or set(row) not in (FIELDS, FIELDS | POOL_FIELDS):
        raise ValueError('青龙里程碑存档字段错误')
    if type(row['period']) is not str or re.fullmatch('[a-zA-Z0-9_.-]{1,64}', row['period']) is None:
        raise ValueError('青龙原档期标识错误')
    for name in ('cfg', 'starts', 'ends', 'progress', 'updated'):
        if type(row[name]) is not int or not 0 <= row[name] <= MAX_TIME:
            raise ValueError('青龙里程碑整数范围错误')
    if row['cfg'] not in fill_catalog() or not 0 < row['starts'] < row['ends']:
        raise ValueError('青龙原档期或配置错误')
    local = row['period'] == f'offline_cfg{row["cfg"]}'
    if local and (row['starts'], row['ends']) != (1, MAX_TIME):
        raise ValueError('青龙本地档期边界错误')
    if not local and not row['starts'] <= row['updated'] < row['ends']:
        raise ValueError('青龙里程碑保存时间错误')
    if row['progress'] > fill_catalog()[row['cfg']]['max_progress']:
        raise ValueError('青龙进度超过原最高档位')
    claimed = row['claimed']
    if type(claimed) is not list or any(type(tid) is not int for tid in claimed) or len(set(claimed)) != len(claimed):
        raise ValueError('青龙里程碑领取标记错误')
    if any(tid not in catalog() or catalog()[tid]['cfg'] != row['cfg'] or
           catalog()[tid]['threshold'] > row['progress'] for tid in claimed):
        raise ValueError('青龙里程碑领取资格错误')
    if type(row['cards']) is not dict or set(row['cards']) != {'1', '2', '3', '4'}:
        raise ValueError('青龙暴击卡账本字段错误')
    if any(type(value) is not int or not 0 <= value <= 2**31-1 for value in row['cards'].values()):
        raise ValueError('青龙暴击卡余额错误')
    if 'pool' not in row:
        return row
    # 每期初始奖池加五次重置，历史抽中记录继续提供兑换资格。
    page, draws = row['pool'], row['draws']
    if (type(page) is not int or not 1 <= page <= 6 or type(draws) is not dict or
            not draws.keys() <= {str(i) for i in range(1, page+1)}):
        raise ValueError('青龙已抽中奖池编号错误')
    past = row['past_selections']
    if type(past) is not list or len(past) != page-1:
        raise ValueError('青龙历史自选奖池页数不符')
    for number, selected in enumerate([*past, row['selected']], 1):
        if number < page or selected != []:
            validate_selection(row['cfg'], selected)
        won = draws.get(str(number), {})
        if (type(won) is not dict or not won.keys() <= set(map(str, selected))
                or any(type(flag) is not bool for flag in won.values())):
            raise ValueError('青龙已抽中奖励与自选奖池或兑换标记不符')
    n, count = len(draws.get(str(page), {})), row['bonus_count']
    # 首轮必出，最后一轮之前须发完四次彩蛋。
    least = max(int(n > 0), 4-max(0, 11-n))
    if type(count) is not int or not least <= count <= min(n, 4):
        raise ValueError('青龙彩蛋次数与已抽轮次不符')
    return row


def validate_state(row):
    if type(row) is not dict:
        raise ValueError('青龙里程碑存档字段错误')
    _validate_period(_period_payload(row))
    if 'periods' in row:
        periods = row['periods']
        if type(periods) is not dict or not periods or any(type(cfg) is not str or cfg not in {str(i) for i in fill_catalog()}
                                                           for cfg in periods):
            raise ValueError('青龙历史档期索引错误')
        for cfg, period in periods.items():
            _validate_period(period)
            if str(period['cfg']) != cfg:
                raise ValueError('青龙历史档期配置错误')
        if periods.get(str(row['cfg'])) != _period_payload(row):
            raise ValueError('青龙当前档期与历史账本不一致')
    return row


def _activate_context(row, cfg, now):
    changed = False
    if 'periods' not in row:
        row['periods'] = {str(row['cfg']): _period_payload(row)}
        changed = True
    else:
        row['periods'][str(row['cfg'])] = _period_payload(row)
    key = str(cfg)
    if key not in row['periods']:
        row['periods'][key] = local_context(cfg, now)
        changed = True
    selected = row['periods'][key]
    if row['cfg'] != cfg:
        for field in POOL_FIELDS:
            row.pop(field, None)
        row.update(deepcopy(selected))
        changed = True
    return row, changed


def _save_active_context(row):
    if 'periods' not in row:
        row['periods'] = {}
    row['periods'][str(row['cfg'])] = _period_payload(row)


def grant(store, draft, source_id, now):
    """共用33项原奖励；调用方须在同一锁内提交草稿与回执。"""
    row = draft.identity['activities'][KEY]
    reward = catalog()[source_id]
    local = row['period'] == f'offline_cfg{row["cfg"]}'
    if row['cfg'] != reward['cfg'] or (not local and not row['starts'] <= now < row['ends']) or now < row['updated']:
        raise PurchaseError('青龙里程碑不属于当前有效档期')
    if row['progress'] < reward['threshold']:
        raise PurchaseError('青龙里程碑尚未达到原进度要求')
    if source_id in row['claimed']:
        raise PurchaseError('青龙此档里程碑已经领取')
    for tid, count, flags in reward['items']:
        offer = Offer(f'qinglong.{reward["cfg"]}.{source_id}.{tid}', tid, count, 'points', 0, flags)
        store._offer(offer)
        store._deliver(draft, offer, 1)
    kind = str(reward['card_type'])
    if reward['card_count']:
        balance = row['cards'][kind]+reward['card_count']
        if balance > 2**31-1:
            raise PurchaseError('青龙暴击卡余额超过原协议上限')
        row['cards'][kind] = balance
    row['claimed'].append(source_id)
    row['updated'] = now
    _save_active_context(row)


def _card_packets(context):
    # 余额通知不带档期，旧领取回执也只能同步当前档期的卡数。
    return [wire.exchange_count(int(kind), count) for kind, count in context['cards'].items()]


def handle(session, inner):
    mall = session.active[2]
    store = mall.store
    try:
        progress_id, choice = wire.decode_progress(inner, mall.actor)
    except ValueError as error:
        mall.emit('qinglong_milestone_rejected', actor=mall.actor, reason=str(error))
        return []
    try:
        reward = request_catalog().get(progress_id)
        if reward is None or choice != 1:
            raise PurchaseError('青龙原领取档位或奖励分支尚未接入')
        with transaction_lock(store):
            store.assert_current_save()
            context = store.state.identity['activities'].get(KEY)
            now = int(store.wall_clock())
            period = f'offline_cfg{reward["cfg"]}'
            command = dict(period=period, progress_id=progress_id, choice=choice)
            token = 'id_'+sha256(b'qinglong.progress\0'+period.encode()+b'\0'+bytes(inner)).hexdigest()
            previous = store.state.identity['history'].get(token)
            if previous is not None:
                if previous['operation'] != 'qinglong_progress_claim' or previous['command'] != command:
                    raise PurchaseError('青龙里程碑回执冲突')
                prior_context = context if context is not None and context['cfg'] == reward['cfg'] else (
                    None if context is None else context.get('periods', {}).get(str(reward['cfg'])))
                if prior_context is None:
                    raise PurchaseError('青龙历史领取账本缺失')
                return [*mall.snapshot_packets(), *_card_packets(context), *map(bytes.fromhex, previous['response'])]
            draft = deepcopy(store.state)
            if context is None:
                context = local_context(reward['cfg'], now)
                context['periods'] = {str(reward['cfg']): _period_payload(context)}
                draft.identity['activities'][KEY] = context
                changed = True
            else:
                context, changed = _activate_context(draft.identity['activities'][KEY], reward['cfg'], now)
            if context['progress'] < reward['threshold']:
                if changed:
                    if remaining_receipt_capacity(store.state.identity) <= 0:
                        raise PurchaseError('青龙档期事务回执已满')
                    _save_active_context(context)
                    packets = [*_card_packets(context), wire.progress_result(-120008)]
                    store._commit(draft)
                    mall._restore()
                    return packets
                return [wire.progress_result(-120008)]
            if remaining_receipt_capacity(store.state.identity) <= 0:
                raise PurchaseError('青龙里程碑事务回执已满')
            grant(store, draft, reward['source_id'], now)
            reply = wire.progress_result(0, [(progress_id, 2)])
            packets = [*mall.snapshot_packets(draft), *_card_packets(context), reply]
            draft.identity['history'][token] = dict(operation='qinglong_progress_claim', command=command,
                                                   response=[reply.hex()])
            store._commit(draft)
            mall._restore()
        mall.emit('qinglong_milestone_saved', actor=mall.actor, source=reward['source_id'], progress_id=progress_id)
        return packets
    except (ValueError, OSError) as error:
        mall.emit('qinglong_milestone_rejected', actor=mall.actor, reason=str(error))
        return [wire.progress_result(-120008)]


def handle_exchange(session, inner):
    mall = session.active[2]
    store = mall.store
    try:
        reward_id, pool_id = wire.decode_exchange(inner, mall.actor)
    except ValueError as error:
        mall.emit('qinglong_exchange_rejected', actor=mall.actor, reason=str(error))
        return []
    try:
        with transaction_lock(store):
            store.assert_current_save()
            context = store.state.identity['activities'].get(KEY)
            key, pool = str(reward_id), str(pool_id)
            if context is None or key not in context.get('draws', {}).get(pool, {}):
                raise PurchaseError('该奖池中尚未抽到此奖励')
            period = context['period']
            command = dict(period=period, reward_row=reward_id, pool=pool_id)
            token = 'id_'+sha256(b'qinglong.exchange\0'+period.encode()+b'\0'+bytes(inner)).hexdigest()
            previous = store.state.identity['history'].get(token)
            if previous is not None:
                if previous['operation'] != 'qinglong_exchange' or previous['command'] != command:
                    raise PurchaseError('青龙兑换回执冲突')
                return [*mall.snapshot_packets(), *_card_packets(context), *map(bytes.fromhex, previous['response'])]
            now = int(store.wall_clock())
            if not period_open(context, now):
                raise PurchaseError('青龙兑换不属于有效档期')
            if context['draws'][pool][key]:
                raise PurchaseError('此奖池的该项奖励已兑换')
            _, kind, offer = exchange_catalog()[key]
            if not context['cards'][kind]:
                raise PurchaseError('该档暴击卡不足')
            if remaining_receipt_capacity(store.state.identity) <= 0:
                raise PurchaseError('青龙兑换回执已满')
            draft = deepcopy(store.state)
            active = draft.identity['activities'][KEY]
            store._offer(offer)
            store._deliver(draft, offer, 1)
            active['cards'][kind] -= 1
            active['draws'][pool][key] = True
            active['updated'] = now
            _save_active_context(active)
            reply = wire.exchange_result(0)
            packets = [*mall.snapshot_packets(draft), wire.exchange_count(int(kind), active['cards'][kind]), reply]
            draft.identity['history'][token] = dict(operation='qinglong_exchange', command=command,
                                                   response=[reply.hex()])
            store._commit(draft)
            mall._restore()
        mall.emit('qinglong_exchange_saved', actor=mall.actor, reward_row=reward_id, pool=pool_id)
        return packets
    except (ValueError, OSError) as error:
        mall.emit('qinglong_exchange_rejected', actor=mall.actor, reason=str(error))
        return [wire.exchange_result(-120008)]


def _fill_token(period, inner):
    return 'id_'+sha256(b'qinglong.fill\0'+period.encode()+b'\0'+bytes(inner)).hexdigest()


def handle_fill(session, inner):
    mall = session.active[2]
    store = mall.store
    try:
        amount = wire.decode_fill(inner, mall.actor)
    except ValueError as error:
        mall.emit('qinglong_fill_rejected', actor=mall.actor, reason=str(error))
        return []
    try:
        with transaction_lock(store):
            store.assert_current_save()
            context = current_context(store.state.identity, int(store.wall_clock()))
            period = context['period']
            command = dict(period=period, amount=amount)
            token = _fill_token(period, inner)
            history = store.state.identity['history']
            previous = history.get(token)
            if previous is not None:
                if previous['operation'] != 'qinglong_fill' or previous['command'] != command:
                    raise PurchaseError('青龙补进度回执冲突')
                return [*mall.snapshot_packets(), wire.fill_result(0, context['progress'])]
            # 补进度请求只携带数量。切换档期后，旧请求仍须按原档期的回执去重。
            if any(_fill_token(other['period'], inner) in history
                   for other in context.get('periods', {}).values() if other['period'] != period):
                raise PurchaseError('该补进度请求已在其他青龙档期扣令')
            now = int(store.wall_clock())
            draft = deepcopy(store.state)
            if KEY not in draft.identity['activities']:
                context = local_context(7, now)
                context['periods'] = {'7': _period_payload(context)}
                draft.identity['activities'][KEY] = context
            else:
                context = draft.identity['activities'][KEY]
                context, _ = _activate_context(context, context['cfg'], now)
            local = context['period'] == f'offline_cfg{context["cfg"]}'
            if (not local and not context['starts'] <= now < context['ends']) or now < context['updated']:
                raise PurchaseError('青龙补进度不属于有效档期')
            rule = fill_catalog()[context['cfg']]
            total = context['progress']+amount
            if amount <= 0 or total > rule['max_progress']:
                raise PurchaseError('青龙补进度必须为正数且不超过原最高档位')
            if remaining_receipt_capacity(store.state.identity) <= 0:
                raise PurchaseError('青龙补进度事务回执已满')
            store._consume_exchange_items(draft, rule['ticket'], amount)
            row = draft.identity['activities'][KEY]
            row['progress'] = total
            row['updated'] = now
            _save_active_context(row)
            reply = wire.fill_result(0, total)
            packets = [*mall.snapshot_packets(draft), reply]
            draft.identity['history'][token] = dict(operation='qinglong_fill', command=command,
                                                   response=[reply.hex()])
            store._commit(draft)
            mall._restore()
        mall.emit('qinglong_fill_saved', actor=mall.actor, amount=amount, progress=total)
        return packets
    except (ValueError, OSError) as error:
        mall.emit('qinglong_fill_rejected', actor=mall.actor, reason=str(error))
        return [wire.fill_result(-120008)]
