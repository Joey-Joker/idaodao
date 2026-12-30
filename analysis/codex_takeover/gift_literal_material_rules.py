"""完整原三轮质料脚本：逐箱独立抽取，按原表顺序合并到账。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

from gift_catalog import compile_row

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT/'static/gifts/literal_material34_20261206.json'
SOURCE_SHA256 = 'b03a7f4089bbf2903ebdb1f4e155bfa2f2fa4f37a967b0be7277886068cd1c01'
GIFT = 1002151
SIZE = 197999
RANGES = ((0,22),(22,31),(31,34))


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Original literal material resources changed')
    return json.loads(raw)


def compile_source(row, items, policies, shenbing):
    data = resources()
    if row != data['row']:
        raise ValueError('Original literal material source changed')
    for key,entry in data['original_items'].items():
        if items[key] != entry['item'] or policies[key] != entry['policy']:
            raise ValueError('Original literal material item policy changed: '+key)
    for entry in data['consumer_definitions'].values():
        if shenbing['tables'][entry['table']][entry['key']] != entry['definition']:
            raise ValueError('Original literal material consumer changed')
    script = ';'.join(f'AddGoods({tid},{count},true)' for tid,_,_,count,_ in data['entries'])
    rule = compile_row(dict(row,other_effect=script,other_batch_effect=''),items,
                       {int(k):v['binding'] for k,v in policies.items()})
    draws = []
    for first,last in RANGES:
        choices = [dict(drop_id=0,reward_id=entry[0],weight=min(entry[2],SIZE)-entry[1]+1,grants=[grant])
                   for entry,grant in zip(data['entries'][first:last],rule['grants'][first:last],strict=True)]
        missing = SIZE-sum(c['weight'] for c in choices)
        if missing:
            choices.append(dict(drop_id=0,reward_id=0,weight=missing,grants=[]))
        draws.append(dict(control_id=0,batch_scaled=True,total_weight=SIZE,choices=choices))
    rule.update(script=row['other_effect'],mode='native_weighted_normal',grants=[],wallet_grants=[],
                batch_max=row['batch_max'],weighted_draws=draws,literal_material_source=GIFT,
                policy=data['local_rng_convention'],binding_token_normalization=data['binding_boundary'])
    return rule


def draw(row, batch, randbelow, *, include_wallets):
    entries = resources()['entries']
    counts = [0]*34
    results = []
    for _ in range(batch):
        for first,last in RANGES:
            ticket = randbelow(SIZE)+1
            reward = 0
            for index in range(first,last):
                tid,left,right,_,_ = entries[index]
                if left <= ticket <= right:
                    counts[index] += 1
                    reward = tid
                    break
            results.append(dict(control_id=0,drop_id=0,reward_id=reward))
    grants = [choice['grants'][0] for group in row['weighted_draws'] for choice in group['choices'] if choice['grants']]
    planned = [(grant,count) for grant,count in zip(grants,counts,strict=True) if count]
    return (planned,results,[]) if include_wallets else (planned,results)


def apply_rules(doc):
    rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    shenbing = json.loads((ROOT/'static/shenbing/catalog.json').read_bytes())
    key = str(GIFT)
    if key in doc['items']:
        raise ValueError('Literal material source already has a consumer')
    doc['items'][key] = compile_source(rows[key],items,policies,shenbing)
    doc['unsupported'].pop(key,None)
