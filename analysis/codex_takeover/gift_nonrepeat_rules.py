"""已核实的不重复礼包按原剩余权重抽取。"""
from collections import Counter
from functools import lru_cache
import copy,json,re
from pathlib import Path
from gift_catalog import compile_row
from gift_weighted_rules import DROP,LOOP,LIFETIME,OTHER_REWARDS,SPECIAL_DROP,compile_weighted
from native_purchase_store import PurchaseError
from mall_promotions import primary_commodity

ROOT=Path(__file__).resolve().parent
SOURCE_ID=2220409
CONTROL_ID=1042
PRODUCT_ID=9829
TANGYUN=2490985
SUMMER_MOUNTS=2491564
SUMMER_BALLOONS=2491030
FOUR_SEASONS=2490944
FOUR_SEASONS_HAIR=8103379
TANGYUN_WRAPPERS={
    2490986:(8103781,2020047),2490987:(8103779,2020043),2490988:(8103782,2020045),
    2490989:(8103783,2020046),2490990:(8103780,2020044),
}
TANGYUN_BEHAVIORS={5021:401103,5022:401104,5023:401105,5118:401101,5119:401102}
TANGYUN_ORIGINAL_STEP={'step_right':3,'step_length':2,'step_inc_prob':6}
POOLS={SOURCE_ID:(CONTROL_ID,(100,100,100),(PRODUCT_ID,)),
    2220407:(1040,(80,350,270,300),(9820,)),2490967:(1020,(12,20,20,20,20,8),(9582,9583)),
    TANGYUN:(1025,(47,47,47,47,12),(9619,9620)),
    SUMMER_MOUNTS:(1155,(20,20,20,20,20),(11480,11481)),
    2491056:(1044,(21,28,28,20,3),(9870,9871)),2491332:(1107,(1,1,1,1),(10694,10695))}
FINITE_POOLS={
    2220433:(1058,5,'book'),
    FOUR_SEASONS:(1015,6,'wardrobe_set'),
    2491003:(1026,4,'book'),
    SUMMER_BALLOONS:(1031,5,'book'),
    2491282:(1101,9,''),
    2491506:(1148,10,''),
    2491536:(1151,6,''),
    2491548:(1153,10,''),
    2491620:(1156,4,'fashion'),
    2491647:(1158,10,''),
}
PRODUCTS={product:source for source,(_,_,products)in POOLS.items()for product in products}
USE=re.compile(r'use\.([1-9]\d*)\.[01]\.\d+\Z')


def compile_nonrepeat(row,items,audit,fashion,*,rows=None):
    pool=POOLS.get(row['id'])
    loop=LOOP.fullmatch(row['other_effect'])
    call=loop or DROP.fullmatch(row['other_effect'])
    if pool is None or call is None or int(call[1])!=pool[0]:
        raise ValueError('unreviewed_nonrepeat_source')
    control_id,weights,_=pool
    control=next(c for c in audit['controls']if c['id']==control_id)
    if control['type']!=2 or control['put_back_refresh']or len(control['drop_ids'])!=len(weights):
        raise ValueError('unrecovered_nonrepeat_control')
    if row['gift_drop_ctrl']not in(0,control_id)or row['extra_type'] or (loop and not 1<=row['batch_max']<=65535):
        raise ValueError('additional_nonrepeat_effect')
    policies=audit['item_policies'];bindings={int(k):p['binding']for k,p in policies.items()}
    drops={d['id']:d for d in audit['drops']};choices=[];virtual=[]
    if row['id']==TANGYUN and (row['explain'].count('23.5%概率')!=4 or row['explain'].count('6%概率')!=1
        or '等比动态放大' not in row['explain']):
        raise ValueError('changed_nonrepeat_published_probabilities')
    for did,weight in zip(control['drop_ids'],weights):
        drop=drops[did]
        original_weight=weight
        original_fields={}
        if row['id']==TANGYUN:
            # Follow the original item tooltip's published odds and proportional
            # rescaling. The hidden step counter semantics were not recovered.
            original_weight=1 if did==10316 else 25
            if did==10316:original_fields=TANGYUN_ORIGINAL_STEP
        if drop['type']!=2 or drop['prob']!=original_weight or {f:drop[f]for f in SPECIAL_DROP if drop[f]}!=original_fields:
            raise ValueError('unrecovered_nonrepeat_drop')
        reward=audit['rewards'][str(drop['reward_id'])]
        if any(reward[f]for f in OTHER_REWARDS):raise ValueError('additional_nonrepeat_reward_effect')
        if (len(reward['item_ids'])!=1 or reward['item_counts']!=[1]or reward['item_bind']!=[1]):
            raise ValueError('unrecovered_nonrepeat_reward_shape')
        tid=reward['item_ids'][0];wardrobe_item=tid
        if row['id']==TANGYUN:
            wardrobe_item,book=TANGYUN_WRAPPERS[tid]
            wrapper=compile_row(rows[str(tid)],items,bindings)
            if ([(g['template_id'],g['count'],g['bound'])for g in wrapper['grants']]!=
                [(wardrobe_item,1,True),(book,1,True)]):
                raise ValueError('unrecovered_nonrepeat_wrapper')
        ids=fashion['by_item'].get(str(wardrobe_item),[])
        if len(ids)!=1 or not 0<ids[0]<10000:raise ValueError('nonrepeat_fashion_mapping_missing')
        definition=fashion['fashions'][str(ids[0])]
        behavior=TANGYUN_BEHAVIORS[ids[0]] if row['id']==TANGYUN else 0
        if (definition['not_need_collect']or definition['spell_id']or definition['equip_cmd']or definition['unequip_cmd']
            or definition['persist_behavior']!=behavior or definition['for_child']):raise ValueError('additional_nonrepeat_fashion_effect')
        choice=dict(drop_id=did,reward_id=reward['id'],weight=weight,fashion_id=ids[0],
            grants=[dict(template_id=tid,count=1,bound=True,binding=bindings[tid])])
        if wardrobe_item!=tid:choice['wardrobe_item']=wardrobe_item
        choices.append(choice)
        virtual.append(f'AddGoods({tid},1,true)')
    if (len({c['fashion_id']for c in choices})!=len(weights) or
        len({c['grants'][0]['template_id']for c in choices})!=len(weights)):
        raise ValueError('duplicate_nonrepeat_fashion')
    result=compile_row(dict(row,other_effect=';'.join(virtual),gift_drop_ctrl=0),items,bindings)
    required={str(row['id']),*[str(c['grants'][0]['template_id'])for c in choices]}
    if any(any(policies[k][f]for f in LIFETIME)for k in required):raise ValueError('unrecovered_nonrepeat_lifetime_or_limit')
    result.update(script=row['other_effect'],mode='native_nonrepeat_fashion',grants=[],wallet_grants=[],
        batch_max=row['batch_max'] if loop else 1,
        weighted_draws=[dict(control_id=control_id,batch_scaled=bool(loop),total_weight=sum(weights),choices=choices)],
        policy='Permanent wardrobe pool: exclude collected, held and previously drawn rewards. Remaining original weights determine each draw.')
    if row['id']==TANGYUN:
        result['policy']='Permanent wardrobe pool: exclude collected, held and previously drawn rewards; rescale the published item odds.'
    return result


def remaining_choices(row,store):
    state=store.state
    received=set()
    if row.get('ownership','fashion'):
        received.update(i.template_id for i in [*state.items,*state.equipped])
    if row.get('ownership')=='book':
        received.update(state.skill_books.get('literal',{}).get('items',()))
    for receipt in state.receipts.values():
        for line in store._receipt_lines(receipt):
            match=USE.fullmatch(line['product_id'])
            if match and int(match[1])==row['id']:received.add(line['template_id'])
    draw,=row['weighted_draws']
    patterns=set()
    if row.get('ownership')=='tie_dye_pattern':
        from native_fashion_tie_dye import auto_patterns
        patterns=auto_patterns().union(state.fashion_tie_patterns)
    return [c for c in draw['choices']if c.get('fashion_id')not in state.fashion_owned
        and c.get('pattern_id')not in patterns
        and c['grants'][0]['template_id']not in received and c.get('wardrobe_item')not in received
        and not (c.get('wardrobe_set') and all(state.fashion_owned.get(fid)==0 or tid in received
                                             for tid,fid in c['wardrobe_set']))]


def draw_nonrepeat(row,store,randbelow,batch=1):
    draw,=row['weighted_draws'];choices=remaining_choices(row,store)
    if batch>len(choices):raise PurchaseError('nonrepeat_fashions_exhausted')
    grants=[];results=[]
    if first:=row.get('first_wardrobe_bonus'):
        tid=first['grant']['template_id']
        state=store.state
        held=any(item.template_id==tid for item in [*state.items,*state.equipped])
        awarded=any(line['template_id']==tid and line['product_id'].startswith(f"use.{row['id']}.")
                    for receipt in state.receipts.values() for line in store._receipt_lines(receipt))
        if not held and not awarded and state.fashion_owned.get(first['fashion_id'])!=0:
            grants.append((first['grant'],1))
    for _ in range(batch):
        total=sum(c['weight']for c in choices);ticket=randbelow(total)
        for index,choice in enumerate(choices):
            if ticket<choice['weight']:break
            ticket-=choice['weight']
        grants.extend((g,1)for g in choice['grants'])
        results.append(dict(control_id=draw['control_id'],drop_id=choice['drop_id'],reward_id=choice['reward_id'],
                            remaining_choices=len(choices),remaining_weight=total))
        choices.pop(index)
    return grants,results


@lru_cache(maxsize=1)
def load_rules():
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    fashion=json.loads((ROOT/'static/mall/fashion_resources/fashion_catalog.json').read_bytes())
    rules={sid:compile_nonrepeat(rows[str(sid)],items,audit,fashion,rows=rows)for sid in POOLS}
    for source,(control,size,ownership) in FINITE_POOLS.items():
        rule=compile_weighted(rows[str(source)],items,audit,finite_control=(control,size))
        draw,=rule['weighted_draws']
        all_rewards=[grant['template_id'] for choice in draw['choices'] for grant in choice['grants']]
        if any(not choice['grants'] for choice in draw['choices']) or len(all_rewards)!=len(set(all_rewards)):
            raise ValueError('Finite gift outcomes must have distinct reward identities')
        if ownership=='fashion':
            for choice in draw['choices']:
                target,=choice['grants']
                fashion_id,=fashion['by_item'][str(target['template_id'])]
                choice['fashion_id']=fashion_id
        elif source==FOUR_SEASONS:
            if any(len(choice['grants'])!=1 for choice in draw['choices']) or [
                    choice['grants'][0]['template_id'] for choice in draw['choices']]!=list(range(2490949,2490955)):
                raise ValueError('Invalid original Four Seasons gift wrappers')
            bindings={int(k):p['binding']for k,p in audit['item_policies'].items()}
            for choice in draw['choices']:
                wrapper=choice['grants'][0]['template_id']
                parts=compile_row(rows[str(wrapper)],items,bindings)['grants']
                if len(parts)!=3 or any(part['count']!=1 or part['bound'] is not True for part in parts):
                    raise ValueError('Invalid original Four Seasons wardrobe set')
                choice['wardrobe_set']=[]
                for part in parts:
                    tid=part['template_id']
                    fid,=fashion['by_item'][str(tid)]
                    choice['wardrobe_set'].append((tid,fid))
            hair_id,=fashion['by_item'][str(FOUR_SEASONS_HAIR)]
            rule['first_wardrobe_bonus']=dict(fashion_id=hair_id,
                grant=dict(template_id=FOUR_SEASONS_HAIR,count=1,bound=True,binding=None))
        rule.update(mode='native_nonrepeat_reward',ownership=ownership,
                    policy='Draw one original reward row, weighted over remaining rows, without replacing awarded rows.')
        rules[source]=rule
    return rules


def check_purchase(store,entries):
    quantities=Counter()
    for offer,count in entries:
        source=offer.template_id
        if source in FINITE_POOLS or PRODUCTS.get(primary_commodity(offer.product_id))==source:
            quantities[source]+=offer.pack_count*count
    for source,quantity in quantities.items():
        pending=sum(item.count for item in store.state.items if item.template_id==source)
        if quantity>max(0,len(remaining_choices(load_rules()[source],store))-pending):
            raise PurchaseError('Nonrepeat purchase exceeds remaining rewards')


def apply_nonrepeat_rules(doc):
    for source,rule in load_rules().items():
        doc['items'][str(source)]=copy.deepcopy(rule)
        doc['unsupported'].pop(str(source),None)
