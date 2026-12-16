"""五种已批准礼包的原物品奖励与角色独立活动计数。"""
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import re

from native_purchase_store import PurchaseError

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/offline_activity5_20261207.json'
SOURCE_SHA256 = 'b9e6f66a5aec317b01058554ef66ebf32a86e2a27bcf95d5aca5250959b8bbc6'
SOURCE_IDS = (2410238, 2410239, 2410240, 2410241, 2470021)
COUNTER_SECTION = 'offline_static_activity'
COUNTER_KEYS = frozenset(('1278:0', '1611:0'))
# 沿用identity_state -> validate_json的非负整数存储边界，不新增活动配额。
MAX_COUNTER = 2**64 - 1
SCRIPT = re.compile(
    r'(AddGoods\(\d+,\d+,true\));ActorIncStaticActivityStats\((\d+), 0, (\d+)\)')


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Frozen offline activity gift resources changed')
    return json.loads(raw)


def date_lifetimes():
    """供公共时效目录合入；零截止仅适用已批准本地DATE规则。"""
    policies = resources()['policies']
    fields = ('expire_type', 'expire_duration', 'expire_type2', 'expire_duration2',
              'expire_cron_bytes', 'expire_cron2_bytes')
    return {key: {field: policies[key][field] for field in fields} for key in ('2470021', '2410234')}


def apply_rules(catalog):
    from gift_catalog import compile_row
    from gift_targeted_npc_rules import compile_targeted

    data = resources()
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for key, frozen in data['policies'].items():
        if policies[key] != frozen:
            raise ValueError('Original offline activity item policy changed: ' + key)
    bindings = {int(key): value['binding'] for key, value in data['policies'].items()}
    compiled = {}
    for template_id in SOURCE_IDS:
        key = str(template_id)
        row = rows[key]
        if row != data['items'][key] or row['batch_max'] != 1:
            raise ValueError('Original offline activity gift source changed: ' + key)
        match = SCRIPT.fullmatch(row['other_effect'])
        if match is None or match[2] + ':0' not in COUNTER_KEYS:
            raise ValueError('Original offline activity script changed: ' + key)
        grant_only = dict(row, other_effect=match[1])
        if template_id == 2470021:
            rule = compile_targeted(grant_only, items, bindings, None)
        else:
            rule = compile_row(grant_only, items, bindings)
        rule.update(script=row['other_effect'], batch_max=1,
                    offline_activity_stat=dict(activity_id=int(match[2]), index=0, amount=int(match[3])))
        compiled[key] = rule
    catalog['items'].update(compiled)
    for key in compiled:
        catalog['unsupported'].pop(key, None)


def validate_counters(counters):
    if (type(counters) is not dict or not counters.keys() <= COUNTER_KEYS
            or any(type(value) is not int or not 0 <= value <= MAX_COUNTER for value in counters.values())):
        raise PurchaseError('offline_activity_counter_state_invalid')
    return counters


def activity_value(state, activity_id, index=0):
    """读取已保存的活动/槽位；不把活动ID当成周目标或成就统计ID。"""
    key = f'{activity_id}:{index}'
    if key not in COUNTER_KEYS:
        raise ValueError('Unsupported offline activity counter: ' + key)
    counters = validate_counters(state.identity['activities'].get(COUNTER_SECTION, {}))
    return counters.get(key, 0)


def record(proposed, row, request, context):
    """只修改待提交副本；由Gifts锁内与物品、消耗、回执一并提交。"""
    if 'npc_gift_target' in row:
        from gift_targeted_npc_rules import check_target
        check_target(context, request, row)
    stat = row['offline_activity_stat']
    key = f"{stat['activity_id']}:{stat['index']}"
    counters = dict(validate_counters(proposed.identity['activities'].get(COUNTER_SECTION, {})))
    value = counters.get(key, 0) + stat['amount']
    if value > MAX_COUNTER:
        raise PurchaseError('offline_activity_counter_overflow')
    counters[key] = value
    proposed.identity['activities'][COUNTER_SECTION] = counters
