"""原复合礼包与162种附加类型1包装的离线拍卖关联。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/offline_composite_use_20261207.json'
SOURCE_SHA256 = 'ebd41b2f82e21d2e859a609b353bd4f161dd9cdda0fb67542ea32f6f292d1ce0'


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('复合礼包及原拍卖包装资源变化')
    data = json.loads(raw)
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    bids = json.loads((ROOT / 'static/social/auction_rules_20261204.json').read_bytes())['bids']
    for key, frozen in data['original_items'].items():
        if items[key] != frozen['item'] or policies[key] != frozen['policy']:
            raise ValueError('复合礼包或拍卖包装原物品变化: ' + key)
    for key, row in data['sources'].items():
        if rows[key] != row:
            raise ValueError('复合礼包原脚本变化: ' + key)
    for key, link in data['wrappers'].items():
        row = rows[key]
        parent = str(link['original_template'])
        if (row != link['original_row'] or (row['extra_type'], row['extra_param']) != (1, int(parent))
                or bids[parent] != link['bid'] or bids[parent]['return_item'] != int(key)):
            raise ValueError('原拍卖包装关联变化: ' + key)
    from title_item_catalog import resources as title_resources
    if title_resources()['actor_titles']['227']['definition'] != data['title227']:
        raise ValueError('江湖有爱原称号定义变化')
    evidence = data['pool_evidence']
    if sha256((ROOT / evidence['path']).read_bytes()).hexdigest() != evidence['sha256']:
        raise ValueError('江湖有爱原奖池依据变化')
    return data


def auction_template(template):
    link = resources()['wrappers'].get(str(template))
    return link['original_template'] if link is not None else None


def apply_rules(catalog):
    from gift_catalog import compile_row
    from gift_cached_random_rules import compile_cached
    data = resources()
    items = {key: value['item'] for key, value in data['original_items'].items()}
    policies = {key: value['policy'] for key, value in data['original_items'].items()}
    bindings = {int(key): value['binding'] for key, value in policies.items()}
    row = data['sources']['2400009']
    if row['other_effect'] != 'LuaActorUseRandomBox(9305);AddGoods(1000648,1,true);LuaActorGetTitle(227);':
        raise ValueError('江湖有爱完整原调用顺序变化')
    title = data['title227']
    if any(title[field] for field in ('nSpell_id', 'nWear_buff_id', 'nExpireTime', 'nExpireDateArray',
            'nBehaviorId', 'strLoginImg', 'enNoticeChannel', 'bResetTimingOnReobtain')):
        raise ValueError('江湖有爱含尚未恢复的额外称号效果')
    rule = compile_cached(dict(row, other_effect='LuaActorUseRandomBox(9305);AddGoods(1000648,1,true);'),
        items, dict(item_policies=policies, money_limits=data['money_limits'], npc_drop_client=dict(matches=[])),
        decoded_pools={9305: data['pools']['9305']})
    rule.update(script=row['other_effect'], charm_unlock=dict(title=227, allow_owned=True))
    compiled = {'2400009': rule}
    row = data['sources']['2460091']
    if auction_template(row['id']) != row['extra_param'] or row['other_effect'] != 'AddGoods(180931,50,true)':
        raise ValueError('陨铁之石礼盒完整原效果变化')
    rule = compile_row(dict(row, extra_type=0, extra_param=0), items, bindings)
    rule.update(original_extra=dict(type=1, parameter=row['extra_param']), auction_original_template=row['extra_param'])
    compiled['2460091'] = rule
    if compiled != data['expected_rules'] or compiled.keys() & catalog['items'].keys():
        raise ValueError('复合礼包编译契约变化或重复注册')
    catalog['items'].update(compiled)
    for key in compiled:
        catalog['unsupported'].pop(key, None)
