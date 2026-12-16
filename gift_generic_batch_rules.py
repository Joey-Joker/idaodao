"""通用奖池逐次抽取；跨礼包按原控制编号保存开箱和一次掉落进度。"""
from functools import cache
import json
from pathlib import Path

MODE='native_weighted_generic_batch'


@cache
def _fashion_items():
    return json.loads((Path(__file__).resolve().parent/'static/mall/fashion_resources/fashion_catalog.json').read_bytes())['by_item']


def fashion_ownership(grants):
    # 子礼包可能在多条原掉落中重复出现，不能按礼包道具号合并其身份。
    by_item=_fashion_items()
    if any(str(g['template_id'])not in by_item for g in grants):return []
    return [[g['template_id'],by_item[str(g['template_id'])]]for g in grants]


@cache
def definitions():
    from gift_inventory_rules import resources
    data=resources()
    cids={cid for s in data['sources'].values()if s['compiler']=='generic_batch'for cid in s['control_ids']}
    return {str(cid):{did for did in data['weighted_controls'][str(cid)]['drop_ids']
                      if data['weighted_drops'][str(did)]['type']==4}for cid in cids}


def validate(progress):
    if type(progress)is not dict:raise ValueError('Invalid generic gift progress')
    if not progress:return
    from gift_offline_drop_rules import validate_progress as validate_offline_drop_progress
    progress=validate_offline_drop_progress(progress)
    pools=definitions()
    for key,value in progress.items():
        if key not in pools or type(value)is not dict or set(value)!={'opened','received'}:
            raise ValueError('Unknown generic gift pool progress')
        opened,received=value['opened'],value['received']
        if (type(opened)is not int or not 1<=opened<2**63 or type(received)is not list
            or any(type(d)is not int or d not in pools[key]for d in received)
            or len(received)!=len(set(received))or len(received)>opened):
            raise ValueError('Invalid generic gift opening or original drop identities')


def draw(row,batch,state,randbelow):
    from gift_generic_rules import weight_at
    from native_purchase_store import MAX_LINES,PurchaseError
    planned=[(g,batch if g['batch_scaled']else 1)for g in row['grants']]
    outcomes=[]
    held={i.template_id for i in (*state.items,*state.equipped)}
    for pool in row['weighted_draws']:
        progress=state.gift_generic.setdefault(str(pool['control_id']),dict(opened=0,received=[]))
        received=set(progress['received'])
        for _ in range(batch if pool['batch_scaled']else 1):
            opening=progress['opened']+1
            choices=[c for c in pool['choices']if c['drop_id']not in received and not(
                'wardrobe'in c and all(tid in held or any(state.fashion_owned.get(fid)==0 for fid in fids)
                                      for tid,fids in c['wardrobe']))]
            if not choices:raise PurchaseError('nonrepeat_fashions_exhausted')
            due=[c for c in choices if 0<c.get('guarantee',0)<=opening]
            if due:selected=min(due,key=lambda c:c['guarantee'])
            else:
                weights=[weight_at(c,opening)for c in choices]
                ticket=randbelow(sum(weights))
                for selected,weight in zip(choices,weights,strict=True):
                    if ticket<weight:break
                    ticket-=weight
            planned.extend((g,1)for g in selected['grants'])
            outcomes.append(dict(control_id=pool['control_id'],drop_id=selected['drop_id'],reward_id=selected['reward_id'],
                                 opening=opening,guaranteed=bool(due)))
            progress['opened']=opening
            if selected.get('once'):
                received.add(selected['drop_id']);progress['received'].append(selected['drop_id'])
    if len(planned)>MAX_LINES:
        merged={}
        for grant,quantity in planned:
            key=json.dumps(grant,sort_keys=True)
            if key in merged:merged[key][1]+=quantity
            else:merged[key]=[grant,quantity]
        planned=[(grant,min(65535,quantity-start))for grant,quantity in merged.values()
                 for start in range(0,quantity,65535)]
    return planned,outcomes,[]
