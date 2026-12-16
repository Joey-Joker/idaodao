"""六种原等级分支礼包；NONE期限保留原始未启用时长。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/gifts/level_pool_gifts6_20261206.json'
SOURCE_SHA256='87f3f2928a212bd2710523261ad5b098c8bebec4c7bf27ab164ea611f66e0cd1'

@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError('Original level pool gift resources changed')
    return json.loads(raw)

def apply_rules(doc):
    from gift_cached_random_rules import compile_cached
    from gift_inventory_rules import resources as inventory_resources
    data=resources()
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    policies=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for key,original in data['policies'].items():
        if policies[key]!=original or items[key]!=data['original_items'][key]['item']:
            raise ValueError('Original level gift item changed:'+key)
    audit['item_policies']=policies
    limits={int(k):v for k,v in data['restored_use_limits'].items()}
    existing=inventory_resources()['item_use_limits']
    if any(existing[k]!=v for k,v in data['restored_use_limits'].items()):
        raise ValueError('Original level gift reward use limit consumer changed')
    pools={int(k):v for k,v in data['pools'].items()}
    for key,source in data['sources'].items():
        row=rows[key]
        if row!=source['row']:
            raise ValueError('Original level gift script changed:'+key)
        variants=[]
        for branch in source['branches']:
            rule=compile_cached(dict(row,other_effect=f"LuaActorUseRandomBox({branch['pool_id']})"),items,audit,
                decoded_pools=pools,restored_lifetimes=data['inactive_none_lifetimes'],restored_use_limits=limits)
            rule['script']=row['other_effect']
            variants.append(dict(min_level=branch['min_level'],max_level=branch['max_level'],rule=rule))
        doc['items'][key]=dict(variants[-1]['rule'],level_variants=variants)
        doc['unsupported'].pop(key,None)
