"""完整普通LuaActorUseRandomBox脚本及已读回的分组奖励。"""
import json,math,re,struct
from pathlib import Path
from gift_catalog import compile_row,reward_grants
from gift_simple_rules import CALL,MONEY,bound_silver_capacity,langwen_smelt_capacity,qingmei_capacity
from gift_reward_roots import reward_item_roots
from gift_decoded_cached_rules import load_pools as load_decoded_pools,compile_pool as compile_decoded_pool

ROOT=Path(__file__).resolve().parent
RANDOM=re.compile(r'\s*LuaActorUseRandomBox\(\s*(\d+)\s*\)\s*;?\s*')
LIFETIME=('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')


def integer(raw,offset):return struct.unpack_from('<i',raw,offset)[0]


def boolean(raw,offset):
    value=raw[offset]
    if value not in(0,1):raise ValueError('invalid_cached_drop_boolean')
    return bool(value)


def probability(raw,offset):
    value=struct.unpack_from('<f',raw,offset)[0]
    if not math.isfinite(value)or not 0<=value<=1:raise ValueError('invalid_cached_drop_probability')
    numerator,denominator=value.as_integer_ratio()
    return dict(numerator=numerator,denominator=denominator)


def compile_pool(pool,items,policies):
    raw=bytes.fromhex(pool['raw_hex'])
    if (integer(raw,0x24)!=0 or probability(raw,0x28)!=dict(numerator=1,denominator=1)
        or integer(raw,0x2c)!=0 or integer(raw,0x44)!=-1 or not pool['parcels']):
        raise ValueError('unrecovered_cached_drop_group')
    group_bound=boolean(raw,0x38);server_binding=integer(raw,0x3c);seal_binding=integer(raw,0x40);groups=[]
    for parcel_index,parcel in enumerate(pool['parcels']):
        raw=bytes.fromhex(parcel['raw_hex'])
        if (integer(raw,0x24)!=0 or probability(raw,0x28)!=dict(numerator=1,denominator=1)
            or integer(raw,0x30)!=0 or integer(raw,0x38)!=0 or not parcel['item_groups']):
            raise ValueError('unrecovered_cached_drop_parcel')
        parcel_bound=boolean(raw,0x34)
        for group_index,group in enumerate(parcel['item_groups']):
            raw=bytes.fromhex(group['raw_hex']);chance=probability(raw,0x24);rounds=integer(raw,0x28)
            if (not 1<=rounds<=100 or any(integer(raw,off)for off in(0x30,0x34,0x38,0x5c,0x60,0x64))
                or boolean(raw,0x58)or not group['items']):raise ValueError('unrecovered_cached_item_group_control')
            bound=group_bound or parcel_bound or boolean(raw,0x2c);choices=[]
            for item_index,node in enumerate(group['items']):
                raw=bytes.fromhex(node['raw_hex']);kind=integer(raw,0x24);tid=integer(raw,0x28)
                count=integer(raw,0x30);weight=integer(raw,0x3c)
                if (kind not in(0,1)or not 1<=count<=65535 or weight<=0
                    or any(integer(raw,off)for off in(0x34,0x40,0x44,0x48,0x4c))):
                    raise ValueError('unrecovered_cached_item_control')
                if items[str(tid)]['kind']!=('normal'if kind==0 else'equipment'):
                    raise ValueError('cached_reward_template_kind_mismatch')
                binding=policies[str(tid)]['binding'];item_bound=bound or boolean(raw,0x38)
                if (server_binding or seal_binding)and not(item_bound or binding==2):
                    raise ValueError('unrecovered_conditional_cached_binding')
                grant=dict(template_id=tid,count=count,bound=item_bound,binding=binding)
                choices.append(dict(index=item_index,weight=weight,grants=[grant]))
            groups.append(dict(parcel_index=parcel_index,group_index=group_index,probability=chance,rounds=rounds,
                total_weight=sum(c['weight']for c in choices),choices=choices))
    if not any(g['probability']['numerator']for g in groups):raise ValueError('no_active_cached_random_reward')
    return dict(pool_id=pool['id'],groups=groups)


def compile_cached(row,items,audit,*,restored_use_limits=None,decoded_pools=None):
    policies=audit['item_policies'];bindings={int(k):r['binding']for k,r in policies.items()}
    pools={r['id']:r for r in audit['npc_drop_client']['matches']}
    script=row['other_effect'];offset=0;fixed=[];wallets=[];draws=[]
    while offset<len(script):
        call=CALL.match(script,offset)
        if call:
            fn,tid,count,scale,bound=call.groups();tid=int(tid);count=int(count)
            if count<=0 or scale or bound in('ture','2'):raise ValueError('unsupported_cached_fixed_call')
            if fn=='AddGoods':fixed.append(dict(template_id=tid,count=count,bound=None if bound is None else bound=='true',binding=bindings[tid]))
            else:
                if tid not in MONEY or bound=='false':raise ValueError('unrecovered_cached_currency')
                wallets.append(dict(currency=MONEY[tid],count=count))
            offset=call.end();continue
        call=RANDOM.match(script,offset)
        if call is None:raise ValueError('unsupported_cached_random_statement')
        pool_id=int(call[1])
        if pool_id in pools:draws.append(compile_pool(pools[pool_id],items,policies))
        elif decoded_pools is not None and pool_id in decoded_pools:
            draws.append(compile_decoded_pool(decoded_pools[pool_id],items,policies))
        else:raise ValueError('cached_random_pool_missing')
        offset=call.end()
    if not draws:raise ValueError('no_cached_random_call')
    if row['extra_type']!=0:raise ValueError('unrecovered_cached_source_extra_effect')
    possible=[*fixed,*[g for pool in draws for group in pool['groups']for c in group['choices']for g in c['grants']]]
    # A pool may contain hundreds of possibilities but only award one per
    # round. Validate all possibilities without mistaking them for one cart.
    result=None
    for start in range(0,len(possible),350):
        script_part=';'.join(f'AddGoods({g["template_id"]},{g["count"]}'+(''if g['bound']is None else ','+str(g['bound']).lower())+')'for g in possible[start:start+350])
        result=compile_row(dict(row,other_effect=script_part),items,bindings)
    required={str(row['id']),*[str(g['template_id'])for g in possible]}
    restored_use_limits={}if restored_use_limits is None else restored_use_limits
    from timed_fashion_catalog import aliases
    timed=aliases()
    for key in required:
        if key not in policies:raise ValueError('unrecovered_cached_reward_lifetime_or_limit')
        policy=policies[key]
        if any(policy[f]for f in LIFETIME if f!='count_limit_id'):
            compatibility=timed.get(key)
            if (compatibility is None or policy['expire_type']!=3 or policy['expire_duration']!=compatibility['duration']
                or any(policy[f]for f in ('expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes'))):
                raise ValueError('unrecovered_cached_reward_lifetime_or_limit')
        if policy['count_limit_id']and restored_use_limits.get(int(key))!=policy['count_limit_id']:
            raise ValueError('unrecovered_cached_reward_lifetime_or_limit')
    result.update(script=row['other_effect'],mode='native_cached_random',grants=fixed,wallet_grants=wallets,
        cached_pools=draws,batch_max=1,
        policy='Offline complete normal cached groups: independent configured group probabilities and weighted rounds. Use explicit cached reward binding; unknown conditional binding, independent-drop controls and other effects stay disabled.')
    if any(g['currency']=='bound_silver'for g in wallets):result['wallet_capacity_checks']=[bound_silver_capacity(audit['money_limits'])]
    if any(g['currency']=='qingmei_tokens'for g in wallets):
        result.setdefault('wallet_capacity_checks',[]).append(qingmei_capacity(audit['money_limits']))
    if any(g['currency']=='langwen_smelt_points'for g in wallets):
        result.setdefault('wallet_capacity_checks',[]).append(langwen_smelt_capacity(audit['money_limits']))
    return result


def draw_cached(row,randbelow,*,include_wallets=False):
    planned=[(g,1)for g in row['grants']];outcomes=[];wallets=[]
    for pool in row['cached_pools']:
        for group in pool['groups']:
            chance=group['probability'];n,d=chance['numerator'],chance['denominator']
            if n==0 or n<d and randbelow(d)>=n:continue
            for _ in range(group['rounds']):
                ticket=randbelow(group['total_weight'])
                for choice in group['choices']:
                    if ticket<choice['weight']:break
                    ticket-=choice['weight']
                planned.extend((g,1)for g in choice['grants'])
                wallets.extend(choice.get('wallet_grants',[]))
                outcomes.append(dict(pool_id=pool['pool_id'],parcel_index=group['parcel_index'],
                    group_index=group['group_index'],item_index=choice['index']))
    if include_wallets:return planned,outcomes,wallets
    if wallets:raise ValueError('cached_currency_draw_requires_wallet_receiver')
    return planned,outcomes


def apply_cached_rules(doc):
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    if audit['schema']!='tianya-mall-original-resource-audit-v1'or not audit['read_only']:
        raise ValueError('Original cached random resource evidence missing')
    decoded_pools=load_decoded_pools()
    pending=reward_item_roots(ROOT/'static/mall');seen=set()
    while pending:
        key=pending.pop()
        if key in seen:continue
        seen.add(key);rule=doc['items'].get(key)
        if rule is None or rule.get('mode')=='offline_guaranteed_only':
            row=rows.get(key)
            if row is None or 'LuaActorUseRandomBox('not in row['other_effect']:continue
            try:compiled=compile_cached(row,items,audit,decoded_pools=decoded_pools)
            except ValueError:
                if rule is None:continue
            else:
                rule=compiled;doc['items'][key]=rule;doc['unsupported'].pop(key,None)
        pending.update(str(g['template_id'])for g in reward_grants(rule))
