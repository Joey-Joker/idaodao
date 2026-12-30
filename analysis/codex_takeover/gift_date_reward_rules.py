"""原固定及缓存奖励礼包沿用已确认的DATE实例截止规则。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

from gift_catalog import reward_grants
from gift_simple_rules import compile_simple
from gift_cached_random_rules import compile_cached, CLIENT_POOL_SOURCE, CLIENT_POOL_SHA256, LIFETIME
from native_item_lifetime import rules as lifetime_rules

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/gifts/date_reward_gift_resources_20261204.json'
SHA256='f5d3f819fb17ede84d7fa71f19329e182051fec616811ce6c8bc903271223bae'


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SHA256:
        raise ValueError('Original DATE reward gift resources changed')
    return json.loads(raw)


def apply_rules(doc):
    data=resources()
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    policies=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    audit['item_policies']=policies
    bindings={int(k):v['binding'] for k,v in policies.items()}
    raw=CLIENT_POOL_SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=CLIENT_POOL_SHA256:
        raise ValueError('Original DATE reward gift pools changed')
    pools={r['m_nId']:r for r in json.loads(raw)}
    restored={k:{f:v[f] or 0 for f in LIFETIME[:-1]} for k,v in lifetime_rules().items()}
    for key,policy in data['reward_policies'].items():
        if policies[key]!=policy:
            raise ValueError('Original DATE gift reward policy changed:'+key)
        if tuple(policy[f] for f in LIFETIME)==(1,0,0,0,0,0,0):
            restored[key]={f:policy[f] for f in LIFETIME[:-1]}
    for key,saved in data['sources'].items():
        row,policy=rows[key],policies[key]
        if row!=saved['row'] or policy!=saved['policy']:
            raise ValueError('Original DATE reward gift source changed:'+key)
        if tuple(policy[f] for f in LIFETIME)!=(1,0,0,0,0,0,0):
            raise ValueError('Original DATE reward gift source controls changed:'+key)
        if saved['compiler']=='cached':
            restored[key]={f:policy[f] for f in LIFETIME[:-1]}
            rule=compile_cached(row,items,audit,decoded_pools=pools,restored_lifetimes=restored)
        else:
            rule=compile_simple(row,items,bindings,money_limits=audit['money_limits'])
            if any(any(policies[str(g['template_id'])][f] for f in LIFETIME) for g in reward_grants(rule)):
                raise ValueError('Original fixed DATE reward controls changed:'+key)
        rule['date_cutoff_policy']='explicit_instance_deadline_or_unset_local'
        rule['policy']=saved['expected_rule']['policy']
        if rule!=saved['expected_rule']:
            raise ValueError('Original DATE reward gift compiled rule changed:'+key)
        doc['items'][key]=rule
        doc['unsupported'].pop(key,None)
