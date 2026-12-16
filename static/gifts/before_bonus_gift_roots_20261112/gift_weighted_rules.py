"""原表普通随机项的按权重离线实现；不包含保底、阶梯或不放回抽取。"""
import json,re
from pathlib import Path
from gift_catalog import compile_row,reward_grants
from gift_simple_rules import CALL,MONEY,bound_silver_capacity,langwen_smelt_capacity,qingmei_capacity

ROOT=Path(__file__).resolve().parent
DROP=re.compile(r'\s*ItemGiftDropReward\(\s*(\d+)\s*\)\s*;?\s*')
LOOP=re.compile(r'\s*for\s+i\s*=\s*1\s*,\s*GetItemBatchUseCount\(\)\s+do\s+ItemGiftDropReward\(\s*(\d+)\s*\)\s*;?\s*end\s*;?\s*')
LIFETIME=('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')
OTHER_REWARDS=('friendly_value','friendly_op_type','friendly_op_id','money_types','money_counts','xiuwei',
    'title_ids','achievement_ids','force_ids','force_points','score_types','score_counts','tongxin_exp','mentor_points','need_notify')
SPECIAL_DROP=('guarantee_num','guarantee_cycle','step_left','step_right','step_length','step_inc_prob',
              'expired','generic_not_put_back','limit_type','limit_level_intervals','limit_reward_ids')


def compile_weighted(row,items,audit):
    policies=audit['item_policies'];bindings={int(k):r['binding']for k,r in policies.items()}
    controls={r['id']:r for r in audit['controls']};drops={r['id']:r for r in audit['drops']}
    script=row['other_effect'];offset=0;fixed=[];wallets=[];draws=[];virtual=[];scaled=False
    while offset<len(script):
        call=CALL.match(script,offset)
        if call:
            fn,tid,count,scale,bound=call.groups();tid=int(tid);count=int(count);batch_scaled=bool(scale)
            if count<=0 or bound in('ture','2'):raise ValueError('unsupported_weighted_fixed_call')
            scaled|=batch_scaled
            if fn=='AddGoods':
                fixed.append(dict(template_id=tid,count=count,bound=None if bound is None else bound=='true',batch_scaled=batch_scaled))
                virtual.append(f'AddGoods({tid},{count}'+(''if bound is None else ','+bound)+')')
            else:
                if tid not in MONEY or bound=='false':raise ValueError('unrecovered_weighted_currency')
                wallets.append(dict(currency=MONEY[tid],count=count,batch_scaled=batch_scaled))
            offset=call.end();continue
        call=LOOP.match(script,offset);batch_scaled=call is not None
        if call is None:call=DROP.match(script,offset)
        if call is None:raise ValueError('unsupported_weighted_gift_statement')
        control_id=int(call[1]);scaled|=batch_scaled;offset=call.end()
        control=controls.get(control_id)
        if control is None or control['type']!=1 or control['put_back_refresh'] or not control['drop_ids']:
            raise ValueError('unrecovered_gift_control_type')
        if len(set(control['drop_ids']))!=len(control['drop_ids']):raise ValueError('duplicate_gift_drop_id')
        choices=[]
        for drop_id in control['drop_ids']:
            drop=drops[drop_id]
            if drop['type']!=0 or drop['prob']<=0 or any(drop[f]for f in SPECIAL_DROP):
                raise ValueError('unrecovered_special_gift_drop')
            reward=audit['rewards'][str(drop['reward_id'])]
            if any(reward[f]for f in OTHER_REWARDS):raise ValueError('unrecovered_common_reward_effect')
            ids,counts,flags=(reward[f]for f in('item_ids','item_counts','item_bind'))
            if len(ids)!=len(counts)or len(ids)!=len(flags)or any(f not in(0,1)for f in flags):
                raise ValueError('invalid_common_reward_arrays')
            grants=[dict(template_id=tid,count=count,bound=bool(flag))for tid,count,flag in zip(ids,counts,flags)]
            virtual.extend(f'AddGoods({g["template_id"]},{g["count"]},{str(g["bound"]).lower()})'for g in grants)
            choices.append(dict(drop_id=drop_id,reward_id=reward['id'],weight=drop['prob'],grants=grants))
        draws.append(dict(control_id=control_id,batch_scaled=batch_scaled,total_weight=sum(c['weight']for c in choices),choices=choices))
    if not draws:raise ValueError('no_weighted_gift_draw')
    if row['gift_drop_ctrl']and row['gift_drop_ctrl']not in{d['control_id']for d in draws}:
        raise ValueError('conflicting_original_gift_control')
    # This checks the complete original non-random restrictions and every
    # possible target. Only the fully parsed draw calls are substituted.
    result=compile_row(dict(row,other_effect=';'.join(virtual),gift_drop_ctrl=0),items,bindings)
    required={str(row['id']),*[str(g['template_id'])for g in result['grants']]}
    if any(k not in policies or any(policies[k][f]for f in LIFETIME)for k in required):
        raise ValueError('unrecovered_weighted_reward_lifetime_or_limit')
    for grant in fixed:grant['binding']=bindings[grant['template_id']]
    for draw in draws:
        for choice in draw['choices']:
            for grant in choice['grants']:grant['binding']=bindings[grant['template_id']]
    if scaled and not 1<=row['batch_max']<=65535:raise ValueError('invalid_original_weighted_batch_limit')
    result.update(script=script,mode='native_weighted_normal',grants=fixed,wallet_grants=wallets,
        weighted_draws=draws,batch_max=row['batch_max']if scaled else 1,
        policy='Offline draw proportional to complete original normal-row weights. Control1 with no guarantee rows only; original server function is not recovered.')
    if any(g['currency']=='bound_silver'for g in wallets):
        result['wallet_capacity_checks']=[bound_silver_capacity(audit['money_limits'])]
    if any(g['currency']=='qingmei_tokens'for g in wallets):
        result.setdefault('wallet_capacity_checks',[]).append(qingmei_capacity(audit['money_limits']))
    if any(g['currency']=='langwen_smelt_points'for g in wallets):
        result.setdefault('wallet_capacity_checks',[]).append(langwen_smelt_capacity(audit['money_limits']))
    return result


def apply_weighted_rules(doc):
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    if audit['schema']!='tianya-mall-original-resource-audit-v1'or not audit['read_only']:
        raise ValueError('Original weighted gift policies missing')
    products=json.loads((ROOT/'static/mall/catalog.json').read_bytes())['products']
    pending={str(i['template_id'])for p in products for i in p['items']};seen=set()
    while pending:
        key=pending.pop()
        if key in seen:continue
        seen.add(key);rule=doc['items'].get(key)
        if rule is None:
            row=rows.get(key)
            if row is None or 'ItemGiftDropReward('not in row['other_effect']:continue
            try:rule=compile_weighted(row,items,audit)
            except ValueError:continue
            doc['items'][key]=rule;doc['unsupported'].pop(key,None)
        pending.update(str(g['template_id'])for g in reward_grants(rule))
