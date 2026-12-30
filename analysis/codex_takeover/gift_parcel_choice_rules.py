"""知己与挑战礼包的本地互斥包裹规则；复用已验收的离线分发。"""
from copy import deepcopy
from fractions import Fraction
from functools import cache,reduce
from hashlib import sha256
from math import lcm,gcd
from pathlib import Path
import json

from gift_cached_random_rules import compile_cached,draw_cached as ordinary_draw,CLIENT_POLICY_SOURCE,CLIENT_POLICY_SHA256

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/gifts/parcel_choice49_resources_20261205.json'
SOURCE_SHA256='79d6729f2da19251f34e887e07eec5cc38c85e1b423704b6fe720e53b023ecee'
VILLA_BASE_SOURCE=SOURCE.with_name('parcel_choice_villa_base_20261211.json')
VILLA_BASE_SHA256='9201e0bf697fbf3177aa9c4ceade25913aebd55ccf2075294abd7e4c7ee8ac92'

@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:raise ValueError('Local parcel-choice resources changed')
    doc=json.loads(raw)
    raw=VILLA_BASE_SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=VILLA_BASE_SHA256:raise ValueError('Original villa parcel-choice resources changed')
    base=json.loads(raw)
    source=base['source']
    doc['sources'][str(source['row']['id'])]=source
    doc['pools'][str(source['pool_id'])]=base['pool']
    return doc

def compile_original(row,items,audit,pool):
    doc=resources();entry=doc['sources'][str(row['id'])]
    if row!=entry['row']or pool!=doc['pools'][str(entry['pool_id'])]:
        raise ValueError('Original parcel-choice source or pool changed')
    required={str(row['id']):entry['policy'],**doc['reward_policies']}
    if any(audit['item_policies'][k]!=v for k,v in required.items()):
        raise ValueError('Original parcel-choice item policy changed')
    normalized=deepcopy(pool);normalized['m_fDispatchParam2']=1.
    chances=[Fraction.from_float(p['m_fPosibility'])for p in pool['m_vecNpcDropParcels']]
    denominator=lcm(*(p.denominator for p in chances))
    weights=[p.numerator*(denominator//p.denominator)for p in chances]
    divisor=reduce(gcd,weights);weights=[w//divisor for w in weights]
    for parcel in normalized['m_vecNpcDropParcels']:parcel['m_fPosibility']=1.
    rule=compile_cached(row,items,audit,decoded_pools={entry['pool_id']:normalized},allow_random_counts=True)
    rule['cached_pools'][0]['parcel_choice']=dict(weights=weights,total=sum(weights),
        source_dispatch=dict(mode=pool['m_enDispatchMode'],param1=pool['m_fDispatchParam1'],param2=pool['m_fDispatchParam2']))
    rule['policy']=doc['local_rule']
    return rule

def draw_choice(row,randbelow,*,include_wallets=False):
    selected=[]
    for original in row['cached_pools']:
        pool=dict(original)
        if 'parcel_choice'in pool:
            choice=pool.pop('parcel_choice');index=0
            if len(choice['weights'])>1:
                ticket=randbelow(choice['total'])
                for index,weight in enumerate(choice['weights']):
                    if ticket<weight:break
                    ticket-=weight
            pool['groups']=[g for g in pool['groups']if g['parcel_index']==index]
        selected.append(pool)
    return ordinary_draw(dict(row,cached_pools=selected),randbelow,include_wallets=include_wallets)

def apply_rules(catalog):
    doc=resources();rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    raw=CLIENT_POLICY_SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=CLIENT_POLICY_SHA256:raise ValueError('Original parcel-choice policies changed')
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    audit['item_policies']=json.loads(raw);audit['npc_drop_client']['matches']=[]
    for key,entry in doc['sources'].items():
        catalog['items'][key]=compile_original(rows[key],items,audit,doc['pools'][str(entry['pool_id'])])
        catalog['unsupported'].pop(key,None)
    # 只为背包里已有的通用礼盒选档。首档仍由实物的四十五级使用条件把关。
    for source, first, label, note in (
        (1200020, 1200005, '分级挑战礼盒', '开启获得十金碎银。'),
        (1200021, 1200010, '分级限时礼盒', '每盒抽两次，可得碎银或旧天魁币道具。'),
    ):
        key = str(source)
        variants = []
        for offset, (lo, hi) in enumerate(((1, 50), (51, 60), (61, 70), (71, 80), (81, 255))):
            reference = str(first + offset)
            if rows[key] != dict(rows[reference], id=source, other_effect=''):
                raise ValueError('通用挑战礼盒与同档实物的开盒条件不一致')
            rule = deepcopy(catalog['items'][reference])
            rule.update(id=source, script='', gift_label=label,
                        policy='四十五级起按角色等级选取同名礼盒奖池。' + note)
            variants.append(dict(min_level=lo, max_level=hi, rule=rule))
        catalog['items'][key] = dict(variants[-1]['rule'], level_variants=variants)
        catalog['unsupported'].pop(key, None)
