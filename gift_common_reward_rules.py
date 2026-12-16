"""原nRewardID固定钱物奖励，复用现有礼包原子事务。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

from gift_simple_rules import compile_simple

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT/'static/gifts/common_reward_items6_20261206.json'
SOURCE_SHA256 = '0888fe6b7997ae68ade57dc96f1bbbfe0a78d5a1e0efe97a34bf4c94a13a75ce'


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Original common-reward item resources changed')
    return json.loads(raw)


def compile_source(entry, data):
    row, reward = entry['row'], entry['reward']
    script = ';'.join([
        *(f'AddGoods({tid},{count},{str(bool(bound)).lower()})'
          for tid,count,bound in zip(reward['m_nItemIdArray'],reward['m_nItemNumArray'],reward['m_nItemBindArray'],strict=True)),
        *(f'LuaAddActorMoney({kind},{count})'
          for kind,count in zip(reward['m_nMoneyTypeArray'],reward['m_nMoneyNumArray'],strict=True)),
    ])
    rule = compile_simple(dict(row,reward_id=0,other_effect=script),
        {k:v['item'] for k,v in data['original_items'].items()},
        {int(k):v['policy']['binding'] for k,v in data['original_items'].items()},
        money_limits=data['money_limits'])
    rule.update(script=row['other_effect'],common_reward_id=row['reward_id'])
    return rule


def apply_rules(catalog):
    data = resources()
    rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for key,entry in data['sources'].items():
        if rows[key] != entry['row']:
            raise ValueError('Original common-reward source changed: '+key)
    for key,entry in data['original_items'].items():
        if items[key] != entry['item'] or policies[key] != entry['policy']:
            raise ValueError('Original common-reward item policy changed: '+key)
    rules = {key:compile_source(entry,data) for key,entry in data['sources'].items()}
    # 背包中的全门派转职礼盒与商城直发双丹共用原物品、绑定和期限。
    raw = (ROOT/'static/gifts/offline_related68_20261207.json').read_bytes()
    if sha256(raw).hexdigest() != '51bfc89cde367f3715bd4e3f354362bc836cf6864aee47d161ae8c3b86665eec':
        raise ValueError('全门派转职礼盒原始奖励表有变动')
    related = json.loads(raw)
    source = related['sources']['1002332']
    relation = related['exact_relations']['1002332']
    originals = relation['original_items'] | {'1002332': source}
    if rows['1002332'] != source['row'] or any(
            items[k] != v['item'] or policies[k] != v['policy'] for k, v in originals.items()):
        raise ValueError('全门派转职礼盒或丹药配置有变动')
    rules['1002332'] = compile_source(dict(row=source['row'], reward=relation['reward']),
                                     dict(original_items=originals, money_limits=data['money_limits']))
    if rules.keys() & catalog['items'].keys():
        raise ValueError('Common-reward source already has a consumer')
    catalog['items'].update(rules)
    for key in rules:
        catalog['unsupported'].pop(key,None)
