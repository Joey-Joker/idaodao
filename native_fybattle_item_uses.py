"""馥郁材料整批出售与原侠影令礼包，同Store原子保存。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import re

from native_fybattle_packets import initial
from native_purchase_store import PurchaseError, transaction_lock

SOURCE = Path(__file__).resolve().parent / 'static/gifts/fybattle_scope50_20261207/item_uses46.json'
SOURCE_SHA256 = '3150d00926df501ed7ec081d26bb49caef4b91903fa94b29b69b4e8510fd1272'
CURRENCY_ITEM = 10510318
CURRENCY_ITEMS = (10510316, CURRENCY_ITEM)


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('馥郁出售及侠影令原契约改变')
    data = json.loads(raw)
    row = data['currency_item']['row']
    if (len(data['materials']) != 55 or sum(r['unit_price'] > 0 for r in data['materials'].values()) != 45
            or row['id'] != CURRENCY_ITEM or row['use_num'] != 1 or row['batch_max'] != 1
            or row['other_effect'] != 'local a = LuaRandomInt(120) if a<=5 then LuaAddActorMoney(23,800) elseif a<=20 then LuaAddActorMoney(23,400) elseif a<=120 then LuaAddActorMoney(23,200) end'
            or row['condition'] != 'if CheckBuffLayerNum(301371,1) then LuaSendNotice("离开馥郁之战后方可使用") return false else return true end'):
        raise ValueError('馥郁材料或原货币调用范围改变')
    return data


def currency_rule(source_id):
    if source_id == CURRENCY_ITEM:
        return resources()['currency_item']['row'], resources()['currency_item']['capacity'], 200
    from native_fybattle_bounties import resources as bounty_resources
    return bounty_resources()['currency_item']['row'], resources()['currency_item']['capacity'], 20


def validate_receipt(command, response, state):
    operation = command['operation']
    if operation == 'money':
        if response.get('source_id') not in CURRENCY_ITEMS:
            raise PurchaseError('馥郁侠影令来源回执无效')
        _, _, base = currency_rule(response['source_id'])
        if (set(command) != {'operation', 'instance_id', 'source_guid'}
                or set(response) != {'source_id', 'source_guid', 'ticket', 'currency', 'amount', 'at'}
                or response['source_guid'] != command['source_guid']
                or type(response['ticket']) is not int or not 1 <= response['ticket'] <= 120
                or response['currency'] != 'partner_tokens'
                or response['amount'] != base*(4 if response['ticket'] <= 5 else 2 if response['ticket'] <= 20 else 1)):
            raise PurchaseError('馥郁侠影令抽取回执无效')
    elif operation == 'sell':
        if (set(command) != {'operation', 'instance_id', 'sales'}
                or type(command['sales']) is not list or not 1 <= len(command['sales']) <= 40
                or set(response) != {'sales', 'currency', 'amount', 'at'}
                or response['currency'] != '15' or type(response['sales']) is not list
                or len(response['sales']) != len(command['sales'])):
            raise PurchaseError('馥郁出售回执无效')
        seen, total = set(), 0
        for request, sold in zip(command['sales'], response['sales'], strict=True):
            if (type(request) is not dict or set(request) != {'source_guid', 'count'}
                    or type(request['source_guid']) is not int or not 0 < request['source_guid'] < 2**64
                    or request['source_guid'] in seen or type(request['count']) is not int or not 1 <= request['count'] <= 65535
                    or type(sold) is not dict or set(sold) != {'source_guid', 'template_id', 'count', 'unit_price'}
                    or sold['source_guid'] != request['source_guid'] or sold['count'] != request['count']):
                raise PurchaseError('馥郁出售条目回执无效')
            policy = resources()['materials'].get(str(sold['template_id']))
            if policy is None or policy['unit_price'] <= 0 or sold['unit_price'] != policy['unit_price']:
                raise PurchaseError('馥郁出售价格回执无效')
            seen.add(request['source_guid'])
            total += sold['count'] * sold['unit_price']
        if type(response['amount']) is not int or response['amount'] != total:
            raise PurchaseError('馥郁出售总额回执无效')
    else:
        raise PurchaseError('未覆盖的馥郁道具用途回执')
    if type(response['at']) is not int or response['at'] < state['started_at']:
        raise PurchaseError('馥郁道具用途时间回执无效')


class ItemUses:
    def __init__(self, backend):
        self.backend = backend

    def _begin(self, original, command, token):
        from native_fybattle_backend import MAX_RECEIPTS
        if type(token) is not str or re.fullmatch('[0-9a-f]{64}', token) is None:
            raise PurchaseError('馥郁道具用途请求标识无效')
        previous = original['receipts'].get(token)
        if previous is not None:
            if previous['command'] != command:
                raise PurchaseError('馥郁请求标识被用于不同操作')
            self.backend.last_packets = initial(original['containers'])
            return deepcopy(previous['response'])
        if original['phase'] != 'running' or original['instance_id'] != command['instance_id']:
            raise PurchaseError('馥郁实例尚未开始或已经结束')
        if len(original['receipts']) >= MAX_RECEIPTS:
            raise PurchaseError('馥郁回执已满')
        return None

    def sell(self, *, instance_id, sales, token):
        from native_fybattle_backend import MAX_MONEY, SECTION, validate_state
        if type(sales) is not list or not 1 <= len(sales) <= 40:
            raise PurchaseError('请选择1至40堆本人行囊材料')
        for entry in sales:
            if (type(entry) is not dict or set(entry) != {'source_guid', 'count'}
                    or type(entry['source_guid']) is not int or not 0 < entry['source_guid'] < 2**64
                    or type(entry['count']) is not int or not 1 <= entry['count'] <= 65535):
                raise PurchaseError('馥郁出售数量或物品编号无效')
        if len({entry['source_guid'] for entry in sales}) != len(sales):
            raise PurchaseError('同一堆材料不可重复出售')
        command = dict(operation='sell', instance_id=instance_id, sales=deepcopy(sales))
        store = self.backend.store
        with transaction_lock(store):
            store.assert_current_save()
            original = self.backend._state()
            previous = self._begin(original, command, token)
            if previous is not None:
                return previous
            proposed = deepcopy(store.state)
            state = proposed.identity['activities'][SECTION]
            bag = state['containers']['bag']
            now, total, sold = int(store.wall_clock()), 0, []
            for entry in sales:
                source = next((row for row in bag if row['guid'] == entry['source_guid']), None)
                if source is None or entry['count'] > source['count']:
                    raise PurchaseError('馥郁行囊材料不存在或数量不足')
                policy = resources()['materials'].get(str(source['template_id']))
                if policy is None or policy['unit_price'] <= 0:
                    raise PurchaseError('该物品没有本批已核实的正数出售价格')
                if source['expire_time'] and now >= source['expire_time']:
                    raise PurchaseError('馥郁出售材料已到期')
                sold.append(dict(source_guid=source['guid'], template_id=source['template_id'], count=entry['count'], unit_price=policy['unit_price']))
                total += entry['count'] * policy['unit_price']
                source['count'] -= entry['count']
                if source['count'] == 0:
                    bag.remove(source)
            balance = state['wallets'].get('15', 0) + total
            if balance > MAX_MONEY:
                raise PurchaseError('馥郁令超过本地持有上限')
            state['wallets']['15'] = balance
            response = dict(sales=sold, currency='15', amount=total, at=now)
            state['receipts'][token] = dict(command=command, response=deepcopy(response))
            validate_state(state)
            self.backend._commit(proposed)
            return response

    def money(self, *, instance_id, source_guid, token, role):
        from native_fybattle_backend import SECTION, validate_state
        store = self.backend.store
        command = dict(operation='money', instance_id=instance_id, source_guid=source_guid)
        with transaction_lock(store):
            store.assert_current_save()
            original = self.backend._state()
            previous = self._begin(original, command, token)
            if previous is not None:
                return previous
            proposed = deepcopy(store.state)
            state = proposed.identity['activities'][SECTION]
            source = next((row for row in state['containers']['bag'] if row['guid'] == source_guid), None)
            if source is None or source['template_id'] not in CURRENCY_ITEMS:
                raise PurchaseError('馥郁行囊中没有该侠影令礼包')
            row, capacity, base = currency_rule(source['template_id'])
            now = int(store.wall_clock())
            if source['expire_time'] and now >= source['expire_time']:
                raise PurchaseError('侠影令礼包已到期')
            if (role['actor_id'] != store.actor or not row['min_level'] <= role['level'] <= capacity['max_level']
                    or role['sex'] not in row['sex'] or (-1 not in row['careers'] and role['career'] not in row['careers'])):
                raise PurchaseError('不满足侠影令原等级、性别或职业条件')
            if state['buff_layers']['301371'] >= 1:
                raise PurchaseError('离开馥郁之战后方可使用')
            ticket = self.backend.randbelow(120) + 1
            amount = base*(4 if ticket <= 5 else 2 if ticket <= 20 else 1)
            balance = proposed.wallets.get('partner_tokens', 0) + amount
            if balance > capacity['maximum']:
                raise PurchaseError('侠影令超过原持有上限')
            source['count'] -= 1
            if source['count'] == 0:
                state['containers']['bag'].remove(source)
            proposed.wallets['partner_tokens'] = balance
            response = dict(source_id=source['template_id'], source_guid=source_guid, ticket=ticket, currency='partner_tokens', amount=amount, at=now)
            state['receipts'][token] = dict(command=command, response=deepcopy(response))
            validate_state(state)
            self.backend._commit(proposed)
            return response
