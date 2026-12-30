"""魂渊盒原包/组/外部清单；明确的本地分层抽取与既有羽林宫消费者。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json
from gift_cached_random_rules import compile_cached,CLIENT_POLICY_SOURCE,CLIENT_POLICY_SHA256
from gift_decoded_cached_rules import probability

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/gifts/hunyuan_box_resources_20261204.json'
SOURCE_SHA256='dbf36d3ef29367350abcfeb93324748ec57c6202616845c9ce6a128cc7325205'

@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:raise ValueError('Original Hunyuan box resources changed')
    return json.loads(raw)

def compile_original(row,items,audit,pool):
    doc=resources();entry=doc['items'][str(row['id'])]
    if row!=entry['row']or pool!=doc['pools'][str(entry['pool_id'])]:
        raise ValueError('Original Hunyuan source or pool definition changed')
    normalized=deepcopy(pool);normalized.update(m_enDispatchMode=0,m_fDispatchParam1=1.,m_fDispatchParam2=1.)
    parcels=[]
    for pi,parcel in enumerate(normalized['m_vecNpcDropParcels']):
        parcels.append(dict(index=pi,probability=probability(parcel['m_fPosibility'])))
        parcel['m_fPosibility']=1.
        for group in parcel['m_vecNpcDropItemGroups']:
            group['m_vecNpcDropItems']=deepcopy(doc['item_lists'][str(group['m_nItemListId'])])
            group['m_nItemListId']=0
    rule=compile_cached(dict(row,condition='',other_effect=f"LuaActorUseRandomBox({entry['pool_id']})"),items,audit,decoded_pools={entry['pool_id']:normalized})
    compiled=rule['cached_pools'][0]
    for parcel in parcels:parcel['group_indices']=[i for i,g in enumerate(compiled['groups'])if g['parcel_index']==parcel['index']]
    compiled.update(parcels=parcels,source_dispatch=dict(mode=pool['m_enDispatchMode'],param1=pool['m_fDispatchParam1'],param2=pool['m_fDispatchParam2']))
    rule.update(script=row['other_effect'],condition=row['condition'],policy=doc['local_policy'])
    return rule

def _hit(chance,randbelow):
    n,d=chance['numerator'],chance['denominator']
    return n>0 and(n==d or randbelow(d)<n)

def draw_pool(pool,randbelow):
    planned=[];outcomes=[]
    for parcel in pool['parcels']:
        if not _hit(parcel['probability'],randbelow):continue
        for index in parcel['group_indices']:
            group=pool['groups'][index]
            if not _hit(group['probability'],randbelow):continue
            for _ in range(group['rounds']):
                ticket=randbelow(group['total_weight'])
                for choice in group['choices']:
                    if ticket<choice['weight']:break
                    ticket-=choice['weight']
                planned.extend((g,1)for g in choice['grants'])
                outcomes.append(dict(pool_id=pool['pool_id'],parcel_index=group['parcel_index'],group_index=group['group_index'],item_index=choice['index']))
    return planned,outcomes

def apply_rules(catalog):
    doc=resources();rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items'];raw=CLIENT_POLICY_SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=CLIENT_POLICY_SHA256:raise ValueError('Original Hunyuan item policies changed')
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    audit['item_policies']=json.loads(raw);audit['npc_drop_client']['matches']=[]
    for key,entry in doc['items'].items():
        catalog['items'][key]=compile_original(rows[key],items,audit,doc['pools'][str(entry['pool_id'])])
        catalog['unsupported'].pop(key,None)
