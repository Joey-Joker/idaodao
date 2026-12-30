"""原表普通随机项和神兵珍藏礼盒的加权抽取。"""
import copy,json,re
from functools import lru_cache
from pathlib import Path
from gift_catalog import compile_row,reward_grants
from gift_simple_rules import CALL,MONEY,bound_silver_capacity,langwen_smelt_capacity,qingmei_capacity,gift_money_capacity,compile_simple
from gift_reward_roots import reward_item_roots

ROOT=Path(__file__).resolve().parent
DROP=re.compile(r'\s*ItemGiftDropReward\(\s*(\d+)\s*\)\s*;?\s*')
LOOP=re.compile(r'\s*for\s+i\s*=\s*1\s*,\s*GetItemBatchUseCount\(\)\s+do\s+ItemGiftDropReward\(\s*(\d+)\s*\)\s*;?\s*end\s*;?\s*')
LIFETIME=('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')
OTHER_REWARDS=('friendly_value','friendly_op_type','friendly_op_id','money_types','money_counts','xiuwei',
    'title_ids','achievement_ids','force_ids','force_points','score_types','score_counts','tongxin_exp','mentor_points','need_notify')
SPECIAL_DROP=('guarantee_num','guarantee_cycle','step_left','step_right','step_length','step_inc_prob',
              'expired','generic_not_put_back','limit_type','limit_level_intervals','limit_reward_ids')
TREASURE_CONTROLS={2491815:(1164,5),2491817:(1165,15),2491818:(1166,25)}
TREASURE_MASKS={str(control):(1<<size)-1 for control,size in TREASURE_CONTROLS.values()}
SHENBING_GOLD_BOX=2491082
SHENBING_MATERIAL_BOXES={20201062:1082201,20201063:1082101,2491102:20200964,2491153:20201071}
SISI_BAG=2491502
QIZHEN_BAG=2491421
TAMBOURINE_GIFT=2491128
ANNIVERSARY_BAG=2491549
RELIC_MATERIAL_BOX=2491254
DRAGON_FORTUNE_BAG=2491203
QINIAN_BAG=2491497
QINIAN_VOUCHERS={2491498:(588,999),2491499:(1176,99),2491500:(2352,99),2491501:(5292,99)}
SPECIAL_OFFER_WRAPPERS={
    1410008:(180932,None),1410009:(180908,None),2220169:(1410008,True),
    2460146:(581001,None),20200923:(180933,None),20200924:(180936,None),
    450013003:(450013001,None),
}
ORIGINAL_NORMAL_REWARD_BOXES={2220428: (1052, 'LuaAddActorMoney(2,2888*GetItemBatchUseCount(),true);for i=1,GetItemBatchUseCount() do ItemGiftDropReward(1052) end'), 2490963: (1018, 'ItemGiftDropReward(1018);')}
GENERIC_WEIGHTED_CONTROLS={
    SISI_BAG:(1147,tuple(range(11246,11251)),1000,99),
    QIZHEN_BAG:(1128,tuple(range(11124,11129)),100,1),
    TAMBOURINE_GIFT:(1079,tuple(range(10770,10781)),10000,99),
    ANNIVERSARY_BAG:(1152,tuple(range(11295,11300)),1000,99),
    RELIC_MATERIAL_BOX:(1099,tuple(range(10908,10917)),9,99),
    DRAGON_FORTUNE_BAG:(1090,tuple(range(10850,10855)),100,99),
}
GENERIC_FIXED_REWARDS={
    TAMBOURINE_GIFT:([(450041001,50),(2491129,2)],[('bound_silver',2000000)]),
    ANNIVERSARY_BAG:([(2491550,1)],[]),
}


def compile_weighted(row,items,audit,*,finite_control=None,generic_normal=None,generic_controls=(),restored_lifetimes=None,wallet_source=None):
    if wallet_source is not None:
        from gift_weighted_pity_bridge import verify_source
        if wallet_source!=2491057:raise ValueError('Unregistered weighted wallet bridge source')
        verify_source(row,audit,wallet_source)
    policies=audit['item_policies'];bindings={int(k):r['binding']for k,r in policies.items()}
    controls={r['id']:r for r in audit['controls']};drops={r['id']:r for r in audit['drops']}
    generic=GENERIC_WEIGHTED_CONTROLS.get(row['id'])
    if generic_normal is not None:
        generic=(generic_normal['control_id'],tuple(generic_normal['drop_ids']),
                 generic_normal['total_weight'],generic_normal['batch_max'])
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
        treasure=TREASURE_CONTROLS.get(row['id'])
        if treasure:
            expected,size=treasure
            if (control is None or control_id!=expected or control['type']!=2 or control['put_back_refresh']!=1
                or len(control['drop_ids'])!=size or not batch_scaled):
                raise ValueError('unrecovered_treasure_control')
        elif finite_control:
            expected,size=finite_control
            if (control is None or control_id!=expected or control['type']!=2 or control['put_back_refresh']
                or len(control['drop_ids'])!=size):
                raise ValueError('unrecovered_finite_gift_control')
        elif control_id in generic_controls:
            if (control is None or control['type']!=5 or control['put_back_refresh']or not control['drop_ids']):
                raise ValueError('unrecovered_generic_batch_control')
        elif generic:
            expected,original_drops,_,_=generic
            if (control is None or control_id!=expected or control['type']!=5 or control['put_back_refresh']
                or tuple(control['drop_ids'])!=original_drops or not batch_scaled):
                raise ValueError('unrecovered_generic_weighted_pool')
        elif control is None or control['type']!=1 or control['put_back_refresh'] or not control['drop_ids']:
            raise ValueError('unrecovered_gift_control_type')
        if len(set(control['drop_ids']))!=len(control['drop_ids']):raise ValueError('duplicate_gift_drop_id')
        choices=[]
        for drop_id in control['drop_ids']:
            drop=drops[drop_id]
            if treasure:
                if drop['type']!=2 or drop['guarantee_cycle']!=1 or drop['show_tips'] or any(
                        drop[f] for f in SPECIAL_DROP if f!='guarantee_cycle'):
                    raise ValueError('unrecovered_treasure_drop')
            elif finite_control:
                if drop['type']!=2 or any(drop[f]for f in SPECIAL_DROP):
                    raise ValueError('unrecovered_finite_gift_drop')
            elif control_id in generic_controls and drop['type']==4:
                allowed=('guarantee_num','generic_not_put_back','step_left','step_right','step_length','step_inc_prob')
                if (drop['generic_not_put_back']!=1 or drop['guarantee_num']<0
                    or any(drop[f]for f in SPECIAL_DROP if f not in allowed)):
                    raise ValueError('unrecovered_generic_once_drop')
                left,right,length,increment=(drop[f]for f in ('step_left','step_right','step_length','step_inc_prob'))
                if any((left,right,length,increment))and not(0<=left<right and length>0 and increment>=0):
                    raise ValueError('invalid_generic_weight_step')
            elif drop['type']!=0 or any(drop[f]for f in SPECIAL_DROP):
                raise ValueError('unrecovered_special_gift_drop')
            if drop['prob']<=0:raise ValueError('invalid_gift_drop_weight')
            reward=audit['rewards'][str(drop['reward_id'])]
            allowed=('money_types','money_counts')if wallet_source is not None else ()
            if any(reward[f]for f in OTHER_REWARDS if f not in allowed):raise ValueError('unrecovered_common_reward_effect')
            ids,counts,flags=(reward[f]for f in('item_ids','item_counts','item_bind'))
            if len(ids)!=len(counts)or len(ids)!=len(flags)or any(f not in(0,1)for f in flags):
                raise ValueError('invalid_common_reward_arrays')
            grants=[dict(template_id=tid,count=count,bound=bool(flag))for tid,count,flag in zip(ids,counts,flags)]
            virtual.extend(f'AddGoods({g["template_id"]},{g["count"]},{str(g["bound"]).lower()})'for g in grants)
            choice=dict(drop_id=drop_id,reward_id=reward['id'],weight=drop['prob'],grants=grants)
            if wallet_source is not None:
                choice['wallet_grants']=[dict(currency=MONEY[kind],count=count)
                    for kind,count in zip(reward['money_types'],reward['money_counts'],strict=True)]
            if control_id in generic_controls and drop['type']==4:
                choice.update(once=True,guarantee=drop['guarantee_num'])
                if any((left,right,length,increment)):choice['weight_step']=[left,right,length,increment]
                from gift_generic_batch_rules import fashion_ownership
                wardrobe=fashion_ownership(grants)
                if wardrobe:choice['wardrobe']=wardrobe
            choices.append(choice)
        draw=dict(control_id=control_id,batch_scaled=batch_scaled,total_weight=sum(c['weight']for c in choices),choices=choices)
        if treasure:draw['refresh_on_exhaustion']=True
        draws.append(draw)
    if not draws:raise ValueError('no_weighted_gift_draw')
    if generic:
        expected,_,weight,batch_max=generic
        expected_items,expected_money=GENERIC_FIXED_REWARDS.get(row['id'],([],[]))
        if generic_normal is not None:
            expected_items=[tuple(v)for v in generic_normal['fixed_items']]
            expected_money=[tuple(v)for v in generic_normal['fixed_money']]
        if (len(draws)!=1 or draws[0]['total_weight']!=weight
            or [(g['template_id'],g['count'])for g in fixed]!=expected_items
            or any(not g['batch_scaled'] or g['bound'] is not True for g in fixed)
            or [(g['currency'],g['count'])for g in wallets]!=expected_money
            or any(not g['batch_scaled'] for g in wallets)
            or row['gift_drop_ctrl']!=expected or row['batch_max']!=batch_max):
            raise ValueError('unrecovered_generic_weighted_script')
    if finite_control and (len(draws)!=1 or fixed or wallets):
        raise ValueError('additional_finite_gift_effect')
    if row['gift_drop_ctrl']and row['gift_drop_ctrl']not in{d['control_id']for d in draws}:
        raise ValueError('conflicting_original_gift_control')
    # This checks the complete original non-random restrictions and every
    # possible target. Only the fully parsed draw calls are substituted.
    if wallet_source is not None and not virtual:virtual.append(f'AddGoods({row["id"]},1)')
    result=compile_row(dict(row,other_effect=';'.join(virtual),gift_drop_ctrl=0),items,bindings)
    required={str(row['id']),*[str(g['template_id'])for g in result['grants']]}
    restored_lifetimes={}if restored_lifetimes is None else restored_lifetimes
    for k in required:
        if (k not in policies or policies[k]['count_limit_id']or any(policies[k][f]for f in LIFETIME[:-1])
            and {f:policies[k][f]for f in LIFETIME[:-1]}!=restored_lifetimes.get(k)):
            raise ValueError('unrecovered_weighted_reward_lifetime_or_limit')
    for grant in fixed:grant['binding']=bindings[grant['template_id']]
    for draw in draws:
        for choice in draw['choices']:
            for grant in choice['grants']:grant['binding']=bindings[grant['template_id']]
    if scaled and not 1<=row['batch_max']<=65535:raise ValueError('invalid_original_weighted_batch_limit')
    result.update(script=script,mode='native_weighted_normal',grants=fixed,wallet_grants=wallets,
        weighted_draws=draws,batch_max=row['batch_max']if scaled else 1,
        policy='Offline draw proportional to complete original normal-row weights; original server function is not recovered.')
    if generic_controls:
        if set(generic_controls)!={d['control_id']for d in draws}:
            raise ValueError('generic_batch_control_set_mismatch')
        result.update(mode='native_weighted_generic_batch',
            policy='Original type5 rows; local inclusive capped weight steps and earliest due one-time guarantees, with per-control durable opening and drop identities.')
    if row['id']in TREASURE_CONTROLS:
        if (len(draws)!=1 or draws[0]['total_weight']!=10000 or wallets or row['active_open']
            or row['gift_drop_ctrl']!=draws[0]['control_id'] or row['batch_max']!=99
            or [(g['template_id'],g['count'],g['bound'],g['batch_scaled'])for g in fixed]!=[(1801578,1,True,True)]):
            raise ValueError('unrecovered_treasure_script')
        result['mode']='native_weighted_refreshing'
        result['policy']='Original type 2 and refresh flag. Remaining drop rows are weighted individually; the local pool restarts at exhaustion.'
    if any(g['currency']=='bound_silver'for g in wallets):
        result['wallet_capacity_checks']=[bound_silver_capacity(audit['money_limits'])]
    if any(g['currency']=='qingmei_tokens'for g in wallets):
        result.setdefault('wallet_capacity_checks',[]).append(qingmei_capacity(audit['money_limits']))
    if any(g['currency']=='langwen_smelt_points'for g in wallets):
        result.setdefault('wallet_capacity_checks',[]).append(langwen_smelt_capacity(audit['money_limits']))
    if any(g['currency']=='shenbing_soul'for g in wallets):
        result.setdefault('wallet_capacity_checks',[]).append(gift_money_capacity(audit['money_limits'],13))
    return result


def validate_treasure_draws(progress):
    if type(progress)is not dict:raise ValueError('Invalid treasure gift draw state')
    for key,mask in progress.items():
        if key not in TREASURE_MASKS or type(mask)is not int or not 0<mask<TREASURE_MASKS[key]:
            raise ValueError('Invalid treasure gift pool positions')


def draw_weighted(row,batch,treasure_draws,randbelow,*,include_wallets=False):
    if row.get('literal_material_source') == 1002151:
        from gift_literal_material_rules import draw
        return draw(row,batch,randbelow,include_wallets=include_wallets)
    from native_purchase_store import MAX_LINES

    if not include_wallets and any(c.get('wallet_grants')for d in row['weighted_draws']for c in d['choices']):
        raise ValueError('Weighted wallet rewards require include_wallets')
    planned=[(g,batch if g['batch_scaled']else 1)for g in row['grants']]
    results=[];wallets=[]
    for draw in row['weighted_draws']:
        choices=draw['choices']
        refill=draw.get('refresh_on_exhaustion',False)
        key=str(draw['control_id'])
        used=treasure_draws.get(key,0) if refill else 0
        for _ in range(batch if draw['batch_scaled']else 1):
            if used:
                available=[(index,c)for index,c in enumerate(choices)if not used & (1<<index)]
                total=sum(c['weight']for _,c in available)
            else:
                available=enumerate(choices)
                total=draw['total_weight']
            ticket=randbelow(total)
            for index,choice in available:
                if ticket<choice['weight']:break
                ticket-=choice['weight']
            planned.extend((g,1)for g in choice['grants'])
            wallets.extend(dict(g)for g in choice.get('wallet_grants',[]))
            results.append(dict(control_id=draw['control_id'],drop_id=choice['drop_id'],reward_id=choice['reward_id']))
            if refill:
                used |= 1<<index
                if used==TREASURE_MASKS[key]:used=0
        if refill:
            if used:treasure_draws[key]=used
            else:treasure_draws.pop(key,None)
    if len(planned)>MAX_LINES:
        merged={}
        for grant,quantity in planned:
            key=json.dumps(grant,sort_keys=True)
            previous=merged.get(key)
            merged[key]=(grant,quantity+(previous[1]if previous else 0))
        planned=[(grant,min(65535,quantity-start))for grant,quantity in merged.values()
                 for start in range(0,quantity,65535)]
    return (planned,results,wallets)if include_wallets else(planned,results)


@lru_cache(maxsize=1)
def load_treasure_rules():
    from select_gift_catalog import load_catalog as load_select_catalog

    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    policies=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    select=load_select_catalog()['items']
    rules={str(tid):compile_weighted(rows[str(tid)],items,audit)for tid in TREASURE_CONTROLS}
    targets={g['template_id']for rule in rules.values()for g in reward_grants(rule)}
    if targets!={1082001,1082002,1801578,2491816,18041311,18041314,18041330}:
        raise ValueError('Original treasure gift destinations changed')
    bindings={int(key):policy['binding']for key,policy in policies.items()}
    for key in ('18041311','18041330'):
        for choice in select[key]['choices']:
            grant,=choice['grants']
            tid=str(grant['template_id'])
            result=compile_row(rows[tid],items,bindings)
            material,=result['grants']
            if (grant['count']!=1 or grant['bound'] is not True or result['binding']!=2
                or material['bound'] is not None or material['count']!=1
                or rows[tid]['extra_type']!=1 or rows[tid]['batch_max']!=1
                or any(policies[k][field]for k in (tid,str(material['template_id']))for field in LIFETIME)):
                raise ValueError('Unrecovered material gift destination '+tid)
            rules[tid]=result
    return rules


def apply_weighted_rules(doc):
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    if audit['schema']!='tianya-mall-original-resource-audit-v1'or not audit['read_only']:
        raise ValueError('Original weighted gift policies missing')
    recovered=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for template in (QIZHEN_BAG,QINIAN_BAG,*QINIAN_VOUCHERS):
        audit['item_policies'].setdefault(str(template),recovered[str(template)])
    for template in (*GENERIC_FIXED_REWARDS,RELIC_MATERIAL_BOX,DRAGON_FORTUNE_BAG,QINIAN_BAG):
        key=str(template)
        doc['items'][key]=compile_weighted(rows[key],items,audit)
        doc['unsupported'].pop(key,None)
    policies=audit['item_policies']
    bindings={int(key):policy['binding'] for key,policy in policies.items()}
    for tid,(amount,batch_max) in QINIAN_VOUCHERS.items():
        key=str(tid);row=rows[key]
        script=f'LuaAddActorMoney(2,{amount}*GetItemBatchUseCount(),true)'
        if ((row['other_effect'],row['min_level'],row['max_level'],row['cooldown'],row['batch_max'],
             row['active_open'],row['condition'],bindings[tid])!=(script,1,0,500,batch_max,0,'',2)):
            raise ValueError(f'Unrecovered Qinian currency voucher {tid}')
        rule=compile_simple(row,items,bindings,money_limits=audit['money_limits'])
        if any(policies[item][field]for item in (key,*(str(g['template_id'])for g in reward_grants(rule)))
               for field in LIFETIME):
            raise ValueError(f'Unrecovered Qinian voucher lifetime or use limit {tid}')
        doc['items'][key]=rule
        doc['unsupported'].pop(key,None)
    relics=reward_grants(doc['items'][str(RELIC_MATERIAL_BOX)])
    wrappers={**SPECIAL_OFFER_WRAPPERS}
    for grant in relics:
        tid=grant['template_id']
        material_id=rows[str(tid)]['extra_param']
        wrappers[tid]=(material_id,None)
    for tid,(material_id,bound) in wrappers.items():
        key=str(tid)
        rule=compile_row(rows[key],items,bindings)
        if (rows[key]['batch_max']!=1 or rows[key]['active_open']
            or [(g['template_id'],g['count'],g['bound']) for g in rule['grants']]!=[(material_id,1,bound)]
            or any(policies[k][f] for k in (key,str(material_id)) for f in LIFETIME)):
            raise ValueError(f'Unrecovered special offer reward wrapper {tid}')
        doc['items'].setdefault(key,rule)
        doc['unsupported'].pop(key,None)
    treasure_rules=load_treasure_rules()
    for key,rule in treasure_rules.items():
        doc['items'][key]=copy.deepcopy(rule)
        doc['unsupported'].pop(key,None)
    gold=compile_weighted(rows[str(SHENBING_GOLD_BOX)],items,audit)
    pool,=gold['weighted_draws']
    if (pool['control_id'],pool['total_weight'],gold['batch_max'],len(pool['choices']))!=(1067,10000,1,9):
        raise ValueError('Unrecovered gold Shenbing material pool')
    material_rules={str(SHENBING_GOLD_BOX):gold}
    for grant in reward_grants(gold):
        key=str(grant['template_id'])
        row=rows[key]
        if row['extra_type']!=1 or row['batch_max']!=1:
            raise ValueError('Unrecovered gold Shenbing material wrapper')
        material_rules[key]=compile_row(row,items,bindings)
    for tid,first in SHENBING_MATERIAL_BOXES.items():
        row=rows[str(tid)]
        script=(f'local a = LuaRandomInt(99) if a>=66 then AddGoods({first},1,true) '
                f'elseif a>=33 then AddGoods({first+1},1,true) else AddGoods({first+2},1,true) end')
        if row['other_effect']!=script or row['batch_max']!=1:
            raise ValueError('Unrecovered Shenbing material box script')
        fixed=';'.join(f'AddGoods({item},1,true)' for item in (first+2,first+1,first))
        rule=compile_row(dict(row,other_effect=fixed),items,bindings)
        # The local draw uses 0..98, so the two original thresholds split the range in thirds.
        rule.update(script=script,mode='native_weighted_normal',batch_max=1,grants=[],
                    weighted_draws=[dict(control_id=0,batch_scaled=False,total_weight=99,choices=[
                        dict(drop_id=0,reward_id=0,weight=33,grants=[grant]) for grant in rule['grants']])])
        material_rules[str(tid)]=rule
    for key,rule in material_rules.items():
        if any(policies[item][field] for item in (key,*(str(g['template_id']) for g in reward_grants(rule)))
               for field in LIFETIME):
            raise ValueError('Unrecovered Shenbing material lifetime or limit')
        doc['items'][key]=rule
        doc['unsupported'].pop(key,None)
    from native_hair_palette import THIRD_STAR_ITEMS
    for key,control,templates in (
        ('3000526',1074,THIRD_STAR_ITEMS),
        ('3000623',1075,(3000514,3000515,3000516)),
        ('3000624',1076,(3000517,3000518,3000520,3000521,3000522)),
        ('3000672',1086,range(3000664,3000667)),
        ('3000673',1087,range(3000667,3000672)),
        ('3000714',1108,range(3000706,3000709)),
        ('3000715',1109,range(3000709,3000714)),
        ('3000758',1141,range(3000745,3000748)),
        ('3000759',1142,range(3000748,3000753)),
    ):
        rule=compile_weighted(rows[key],items,audit)
        pool,=rule['weighted_draws']
        if ((pool['control_id'],rule['batch_max'],pool['total_weight'])!=(control,1,100*len(templates))
                or [c['weight'] for c in pool['choices']]!=[100]*len(templates)
                or [(g['template_id'],g['count'],g['bound']) for g in reward_grants(rule)]
                !=[(tid,1,True) for tid in templates]):
            raise ValueError(f'Unrecovered hair palette pool {control}')
        doc['items'][key]=rule
        doc['unsupported'].pop(key,None)
    for tid,(control,script)in ORIGINAL_NORMAL_REWARD_BOXES.items():
        key=str(tid);row=rows[key]
        if row['other_effect']!=script:
            raise ValueError('Original normal weighted gift script changed')
        rule=compile_weighted(row,items,dict(audit,item_policies=recovered))
        if [draw['control_id']for draw in rule['weighted_draws']]!=[control]:
            raise ValueError('Original normal weighted gift control changed')
        doc['items'][key]=rule;doc['unsupported'].pop(key,None)
    pending=reward_item_roots(ROOT/'static/mall')|{'3000525'};seen=set()  # 焕彩商店的二星随机绘板。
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
