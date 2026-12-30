"""56种馥郁鉴定包装：原词缀表与已批准的本地原子执行规则。"""
from copy import deepcopy
from fractions import Fraction
from functools import cache
from hashlib import sha256
import json
from math import gcd, lcm
from pathlib import Path
import re

from native_purchase_store import PurchaseError, transaction_lock

SOURCE = Path(__file__).resolve().parent / 'static/gifts/fybattle_scope50_20261207/identify56.json'
SOURCE_SHA256 = '331f18f046f91a99f11ecd015ff9f2584c340010b400e450462e2821905f3edd'
ROW_FIELDS = {'guid', 'template_id', 'count', 'bound', 'expire_time', 'kind', 'slot'}


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('馥郁鉴定56种原资源改变')
    data = json.loads(raw)
    data['target_generations'] = {str(v['target']): v['generation'] for v in data['wrappers'].values()}
    from native_fybattle_crafting import resources as craft_resources
    craft = craft_resources()
    data['craft_target_generations'] = craft['target_generations']
    data['generations'].update(craft['generations'])
    data['affixes'].update(craft['affixes'])
    return data


@cache
def choices(generation):
    data = resources()
    ids = data['generations'][str(generation)]['iAffix1IDArray']
    ratios = [Fraction(data['affixes'][str(aid)]['fProb']) for aid in ids]
    denominator = lcm(*(value.denominator for value in ratios))
    weights = [value.numerator * (denominator // value.denominator) for value in ratios]
    divisor = gcd(*weights)
    return tuple(ids), tuple(weight // divisor for weight in weights)


def from_ticket(generation, ticket):
    ids, weights = choices(generation)
    if type(ticket) is not int or not 0 <= ticket < sum(weights):
        raise PurchaseError('馥郁鉴定抽样票据无效')
    for aid, weight in zip(ids, weights, strict=True):
        if ticket < weight:
            break
        ticket -= weight
    row = resources()['affixes'][str(aid)]
    return dict(generation=generation, ids=[aid], additions=list(row['iEquipAdditionIDArray']))


def validate_row(row):
    """旧物品仍为7字段；新增目标必须带原生成组的一条词缀。"""
    expected = resources()['target_generations'].get(str(row['template_id']))
    craft = resources()['craft_target_generations'].get(str(row['template_id']), [])
    has_affix = 'affix' in row
    if (set(row) != ROW_FIELDS | ({'affix'} if has_affix else set())
            or expected is not None and not has_affix or has_affix and expected is None and not craft):
        raise PurchaseError('馥郁物品或鉴定词缀字段无效')
    if not has_affix:
        return
    affix = row['affix']
    allowed = craft + ([] if expected is None else [expected])
    if (type(affix) is not dict or set(affix) != {'generation','ids','additions'}
            or type(affix['generation']) is not int or affix['generation'] not in allowed):
        raise PurchaseError('馥郁词缀与原目标生成组不符')
    generation=affix['generation']
    if (generation in craft and resources()['generations'][str(generation)]['iAffix1Prob'] < 1000
            and affix['ids']==[] and affix['additions']==[]):
        return
    if (type(affix) is not dict or set(affix) != {'generation', 'ids', 'additions'}
            or type(affix['ids']) is not list or len(affix['ids']) != 1
            or type(affix['ids'][0]) is not int or affix['ids'][0] not in choices(generation)[0]
            or type(affix['additions']) is not list or len(affix['additions']) != 1
            or type(affix['additions'][0]) is not int
            or affix['additions'] != resources()['affixes'][str(affix['ids'][0])]['iEquipAdditionIDArray']):
        raise PurchaseError('馥郁鉴定词缀与原生成组或附加属性不符')


def validate_receipt(command, response, state):
    source_id = response.get('source_id')
    if (set(command) != {'operation', 'instance_id', 'source_guid'}
            or type(source_id) is not int or str(source_id) not in resources()['wrappers']
            or set(response) != {'source_id', 'source_guid', 'at', 'output', 'ticket', 'literal_third_argument'}
            or response['source_guid'] != command['source_guid']
            or type(response['at']) is not int or response['at'] < state['started_at']
            or type(response['literal_third_argument']) is not int or response['literal_third_argument'] != 0
            or type(response['output']) is not dict):
        raise PurchaseError('馥郁鉴定回执无效')
    entry = resources()['wrappers'][str(source_id)]
    output = response['output']
    if (not ROW_FIELDS <= output.keys() or type(output['template_id']) is not int
            or output['template_id'] != entry['target'] or type(output['guid']) is not int
            or not 0 < output['guid'] < 2**64 or output['guid'] == command['source_guid']
            or type(output['count']) is not int or output['count'] != 1
            or type(output['bound']) is not bool or type(output['expire_time']) is not int
            or output['expire_time'] != 0 or output['kind'] != 'equipment'
            or type(output['slot']) is not int or not 0 <= output['slot'] < 40):
        raise PurchaseError('馥郁鉴定回执目标无效')
    validate_row(output)
    if output['affix'] != from_ticket(entry['generation'], response['ticket']):
        raise PurchaseError('馥郁鉴定回执词缀与原抽样不符')


class Identify:
    def __init__(self, backend):
        self.backend = backend

    def use(self, *, instance_id, source_guid, token, role):
        from native_fybattle_backend import CAPACITIES, MAX_RECEIPTS, pack, validate_state
        from native_fybattle_packets import initial
        if type(token) is not str or re.fullmatch('[0-9a-f]{64}', token) is None:
            raise PurchaseError('馥郁请求标识无效')
        backend = self.backend
        store = backend.store
        command = dict(operation='identify', instance_id=instance_id, source_guid=source_guid)
        with transaction_lock(store):
            store.assert_current_save()
            original = backend._state()
            if original['instance_id'] != instance_id or original['phase'] == 'ended':
                raise PurchaseError('不在可用的馥郁实例')
            previous = original['receipts'].get(token)
            if previous is not None:
                if previous['command'] != command:
                    raise PurchaseError('馥郁鉴定请求标识冲突')
                backend.last_packets = initial(original['containers'])
                return deepcopy(previous['response'])
            if len(original['receipts']) >= MAX_RECEIPTS:
                raise PurchaseError('馥郁回执已满')
            proposed = deepcopy(store.state)
            state = backend._state(proposed)
            bag = state['containers']['bag']
            source = next((row for row in bag if row['guid'] == source_guid), None)
            if source is None:
                raise PurchaseError('馥郁行囊中没有该物品')
            entry = resources()['wrappers'].get(str(source['template_id']))
            if entry is None:
                raise PurchaseError('不是本批馥郁鉴定包装')
            row = entry['row']
            now = int(store.wall_clock())
            if source['expire_time'] and now >= source['expire_time']:
                raise PurchaseError('馥郁物品已到期')
            if (role['level'] < row['min_level'] or (row['max_level'] and role['level'] > row['max_level'])
                    or role['sex'] not in row['sex']
                    or (-1 not in row['careers'] and role['career'] not in row['careers'])):
                raise PurchaseError('不满足馥郁物品原等级/性别/职业条件')
            if now * 1000 < state['cooldowns'].get(str(row['id']), 0):
                raise PurchaseError('馥郁物品尚在原冷却中')
            # 原Can先检查一个空格，不能用即将消耗的源槽绕过满包条件。
            if len(bag) >= CAPACITIES['bag']:
                raise PurchaseError('行囊空间不足')
            ticket = backend.randbelow(sum(choices(entry['generation'])[1]))
            grant = dict(template_id=entry['target'], count=1, bound=source['bound'], expire_time=0,
                         kind='equipment', affix=from_ticket(entry['generation'], ticket))
            output_guid = backend._allocate(proposed)
            source['count'] -= 1
            if source['count'] == 0:
                bag.remove(source)
            pack(bag, [grant], CAPACITIES['bag'], lambda: output_guid)
            output = next(row for row in bag if row['guid'] == output_guid)
            state['cooldowns'][str(entry['row']['id'])] = now * 1000 + entry['row']['cooldown']
            response = dict(source_id=entry['row']['id'], source_guid=source_guid, at=now,
                            output=deepcopy(output), ticket=ticket, literal_third_argument=0)
            state['receipts'][token] = dict(command=command, response=deepcopy(response))
            validate_state(state)
            backend._commit(proposed)
            return response
