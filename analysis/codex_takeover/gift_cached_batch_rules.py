"""原单次/批量同池礼包，逐次抽取并将完整奖励一次提交。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

SOURCE=Path(__file__).resolve().parent/'static/gifts/cached_batch_chess_20261206.json'
SOURCE_SHA256='b8da1dca253a8ab53990a3a3e2b8002835fc0ad6cde20198ada39aecea458b62'


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError('Original batch chess gift resources changed')
    data=json.loads(raw)
    if data['schema']!='original-cached-batch-chess-v1':
        raise ValueError('Unsupported batch chess gift resources')
    return data


def apply_rules(doc):
    from gift_cached_random_rules import compile_cached
    data=resources();root=SOURCE.parents[2]
    rows=json.loads((root/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((root/'static/mall/item_catalog.json').read_bytes())['items']
    policies=json.loads((root/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    key=str(data['source_id']);row=data['row'];pool=data['pool'];pid=pool['m_nId']
    if rows[key]!=row or row['other_effect'].strip()!=f'LuaActorUseRandomBox({pid})'or row['other_batch_effect']!=f'LuaActorBatchUseRandomBox({pid})':
        raise ValueError('Original batch chess gift scripts changed')
    for tid,entry in data['original_items'].items():
        if items[tid]!=entry['item']or policies[tid]!=entry['policy']:
            raise ValueError('Original batch chess gift item policy changed: '+tid)
    audit=dict(item_policies=policies,npc_drop_client=dict(matches=[]))
    rule=compile_cached(dict(row,other_batch_effect=''),items,audit,decoded_pools={pid:pool},allow_random_counts=True)
    rule.update(batch_max=row['batch_max'],batch_script=row['other_batch_effect'],cached_batch=True,
        policy='Original single/batch same pool, configured weights and independent inclusive quantities; all draws, source consumption and receipt commit together.')
    doc['items'][key]=rule
    doc['unsupported'].pop(key,None)


def draw(row,batch,randbelow):
    from gift_cached_random_rules import draw_cached
    from native_purchase_store import MAX_LINES
    planned=[];outcomes=[];wallets=[]
    for _ in range(batch):
        grants,rolls,money=draw_cached(row,randbelow,include_wallets=True)
        planned.extend(grants);outcomes.extend(rolls);wallets.extend(money)
    if len(planned)>MAX_LINES:
        merged={}
        for grant,quantity in planned:
            key=json.dumps(grant,sort_keys=True)
            if key in merged:merged[key][1]+=quantity
            else:merged[key]=[grant,quantity]
        planned=[(grant,min(65535,quantity-start))for grant,quantity in merged.values()
                 for start in range(0,quantity,65535)]
    return planned,outcomes,wallets
