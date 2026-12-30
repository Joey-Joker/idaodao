"""已批准离线消耗品：原脚本、物品策略及Buff定义冻结合同。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/gifts/offline_consumable_chain_20261207.json'
SOURCE_SHA256='0fee9fb929cae48174051e86a4bbb014c312e28e52c4e05dd88cb640ecd661cd'


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError('离线消耗品冻结合同发生变化')
    return json.loads(raw)


def apply_rules(catalog):
    data=resources()
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    policies=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    from native_identity_cook_boxes import resources as count_resources
    counts=count_resources()['limits']
    for key,policy in data['policies'].items():
        if policies[key]!=policy:
            raise ValueError('原消耗品或子奖励策略变化:'+key)
    for key,source in data['sources'].items():
        if rows[key]!=source['row'] or key in catalog['items']:
            raise ValueError('原消耗品重复登记或原记录变化:'+key)
        rule=source['rule']
        if 'item_use_limit' in rule and counts[str(rule['item_use_limit']['id'])]!=rule['item_use_limit']:
            raise ValueError('原糖果共享限次变化:'+key)
        catalog['items'][key]=deepcopy(rule)
        catalog['unsupported'].pop(key,None)
