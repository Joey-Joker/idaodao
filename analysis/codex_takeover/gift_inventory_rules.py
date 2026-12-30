"""非商城礼包沿用原脚本、完整奖池和已确认的实例截止期规则。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

ROOT=Path(__file__).resolve().parent
ZONGXIANG = 2400029
SOURCE=ROOT/'static/gifts/inventory_gift_resources_v5_20261205.json'
SOURCE_SHA256='bfdc920cc4ff4c759ce434e65ba3717c243e4d89cfec5eae7a6013dfb6680eb6'


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError('Original inventory gift resources changed')
    return json.loads(raw)


def date_lifetimes():
    return resources()['date_lifetimes']


def timed_lifetimes():
    return resources()['timed_lifetimes']


def calendar_lifetimes():
    return {key:entry['lifetime']for key,entry in resources().get('calendar_lifetimes',{}).items()}


def compile_career_tail(row,items,audit):
    import re
    from gift_career_rules import BRANCH
    from gift_simple_rules import compile_simple
    match=re.fullmatch(r'(.*\bend)\s*(.+)',row['other_effect'],re.S)
    if match is None:raise ValueError('Original career gift tail missing')
    text,tail=match.groups();offset=0;variants=[]
    bindings={int(k):p['binding']for k,p in audit['item_policies'].items()}
    for branch in BRANCH.finditer(text):
        if branch.start()!=offset:raise ValueError('Original career gift branch changed')
        rule=compile_simple(dict(row,other_effect=branch[2]+';'+tail),items,bindings,money_limits=audit['money_limits'])
        rule['script']=row['other_effect'];variants.append(dict(career=int(branch[1]),rule=rule));offset=branch.end()
    if not variants or text[offset:].strip()!='end':raise ValueError('Original career gift end changed')
    return dict(variants[0]['rule'],mode='native_career_tail',career_variants=variants,grants=[])


def in_required_region(context,actor,required):
    from identity_fishing_regions import contains_row,plane_eligible
    if context is None or not context.scene_ready:return False
    travel=context.travel
    if travel is None or travel.deadline is not None or travel.terrain is None:return False
    if travel.location['map_id']!=required['map_id']or not plane_eligible(0,context.instance_id):return False
    sample=travel.terrain.player_sample(context.npcs.scene,actor,required['map_id'])
    if sample is None:return False
    xy=tuple(int(v)for v in sample['position'][:2])
    return any(contains_row(area,xy)for area in resources()['region_areas'][f"{required['map_id']}:{required['area_id']}"])


def compile_original(row,items,audit,pools,restored):
    from gift_simple_rules import compile_simple
    from gift_cached_random_rules import compile_cached,LIFETIME
    data=resources();key=str(row['id']);saved=data['sources'][key]
    if row!=saved['row']:
        raise ValueError('Original inventory gift source changed:'+key)
    use_limits={int(k):v for k,v in data['item_use_limits'].items()}
    expected=saved['expected_rule']
    if 'career_grants'in expected:
        expected=dict(expected,career_grants={int(k):v for k,v in expected['career_grants'].items()})
    if 'pity_rules'in expected:
        expected=dict(expected,pity_rules={int(k):v for k,v in expected['pity_rules'].items()})
    variants=expected.get('level_variants',expected.get('career_variants'))
    if variants is None:variants=[dict(rule=v)for v in expected.get('power_variants',[expected])]
    for variant in variants:
        for pool in variant['rule'].get('cached_pools',[]):
            pid=pool['pool_id']
            if not pid:continue
            if pools[pid]!=data['pools'][str(pid)]:
                raise ValueError('Original inventory gift pool changed:'+str(pid))
    if 'control_ids'in saved:
        controls={v['id']:v for v in audit['controls']};drops={v['id']:v for v in audit['drops']}
        for cid in saved['control_ids']:
            if controls[cid]!=data['weighted_controls'][str(cid)]:
                raise ValueError('Original inventory gift control changed:'+str(cid))
            for did in controls[cid]['drop_ids']:
                drop=drops[did];rid=str(drop['reward_id'])
                if drop!=data['weighted_drops'][str(did)]or audit['rewards'][rid]!=data['weighted_rewards'][rid]:
                    raise ValueError('Original inventory gift drop or reward changed:'+str(did))

    def compile_part(script,compiler):
        part=dict(row,other_effect=script)
        if any(k in saved for k in ('minimum_condition','bag_condition','spell_condition','region_condition','money_condition_required')):part['condition']=''
        if compiler=='presentation':
            prefix=saved['presentation_prefix']
            if not part['other_effect'].startswith(prefix):raise ValueError('Original gift presentation changed')
            part['other_effect']=part['other_effect'][len(prefix):]
            compiler='simple'
        if 'normalized_script'in saved:part['other_effect']=saved['normalized_script']
        if 'family_contribution'in saved:
            import re
            part['other_effect'],removed=re.subn(r'LuaAddFamilyContWithoutSum\('+str(saved['family_contribution'])+r'\)\s*;?','',part['other_effect'])
            if removed!=1:raise ValueError('Original composite gift contribution changed')
        if compiler=='growth_composite':
            from gift_simple_rules import XIUWEI_CALL,compile_xiuwei
            matches=list(XIUWEI_CALL.finditer(part['other_effect']))
            if len(matches)!=1:raise ValueError('Original composite gift growth call changed')
            match=matches[0]
            growth_part=dict(part,other_effect=match[0])
            if 'growth_required'in saved:growth_part['condition']=''
            growth=compile_xiuwei(growth_part,items,
                {int(k):p['binding']for k,p in audit['item_policies'].items()},data['xiuwei_limits'])
            if 'growth_required'in saved:
                growth['wallet_capacity_checks'][0]['required']=saved['growth_required']
                if 'growth_notice'in saved:growth['wallet_capacity_checks'][0]['notice']=saved['growth_notice']
            part=dict(part,other_effect=part['other_effect'][:match.start()]+part['other_effect'][match.end():],condition='')
            compiler=saved['base_compiler']
        if compiler=='dynamic_power':
            from gift_dynamic_power_rules import compile_source
            rule=compile_source(part,items,audit,pools,restored,use_limits)
        elif compiler=='targeted_npc':
            from gift_targeted_npc_rules import compile_targeted
            rule=compile_targeted(part,items,{int(k):p['binding']for k,p in audit['item_policies'].items()},audit['money_limits'])
        elif compiler=='generic_batch':
            from gift_weighted_rules import compile_weighted
            rule=compile_weighted(part,items,audit,generic_controls=saved['control_ids'],restored_lifetimes=restored)
        elif compiler=='career_tail':
            rule=compile_career_tail(part,items,audit)
        elif compiler=='cached_quantity':
            rule=compile_cached(part,items,audit,decoded_pools=pools,restored_lifetimes=restored,
                                restored_use_limits=use_limits,allow_random_counts=True)
        elif compiler=='cached_binding':
            bindings={}
            for pid in saved['binding_pool_ids']:
                entries=data['binding_proofs'][str(pid)];bindings[pid]={}
                for coordinate,proof in entries.items():
                    pi,gi,ii=map(int,coordinate.split(':'))
                    node=pools[pid]['m_vecNpcDropParcels'][pi]['m_vecNpcDropItemGroups'][gi]['m_vecNpcDropItems'][ii]
                    if (proof['pool_id']!=pid or proof['coordinate']!=coordinate
                        or proof['template_id']!=node['m_nItemId']or proof['name']!=items[str(node['m_nItemId'])]['name']):
                        raise ValueError('Original gift description reward identity changed')
                    bindings[pid][coordinate]=proof['bound']
            rule=compile_cached(part,items,audit,decoded_pools=pools,restored_lifetimes=restored,
                                restored_use_limits=use_limits,conditional_bindings=bindings,
                                additional_money_types=saved.get('additional_money_types',()))
            rule['policy']+=' Original published reward binding is frozen by exact pool/parcel/group/item identity; other unknown controls remain rejected.'
        elif compiler=='threshold':
            from gift_farm_rules import compile_farm
            rule=compile_farm(part,items,audit,definition_sha256=saved['row_sha256'])
        elif compiler=='pity':
            from gift_pity_rules import compile_pool
            p=saved['pity_definition']
            rule=compile_pool(part,items,audit,p['control_id'],p['batch'],p['total_weight'],tuple(p['drop_ids']),
                {int(k):v for k,v in p['pity'].items()},'',[])
        elif compiler=='finite':
            import re
            from gift_weighted_rules import compile_weighted
            rule=compile_weighted(part,items,audit,finite_control=tuple(saved['finite_control']))
            ownership=saved['ownership'];draw,=rule['weighted_draws']
            targets=[g['template_id']for c in draw['choices']for g in c['grants']]
            if any(len(c['grants'])!=1 for c in draw['choices'])or len(targets)!=len(set(targets)):
                raise ValueError('Finite gift outcomes must have distinct reward identities')
            if ownership=='fashion':
                fashion=json.loads((ROOT/'static/mall/fashion_resources/fashion_catalog.json').read_bytes())
                for choice in draw['choices']:
                    fid,=fashion['by_item'][str(choice['grants'][0]['template_id'])];choice['fashion_id']=fid
            elif ownership=='tie_dye_pattern':
                rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
                for choice in draw['choices']:
                    target=choice['grants'][0]['template_id']
                    match=re.fullmatch(r"UnlockTieDyePattern\((\d+)\);LuaSendNotice\('成功解锁纹样：[^'\\]+'\);",rows[str(target)]['other_effect'])
                    if match is None:raise ValueError('Original finite gift pattern changed')
                    choice['pattern_id']=int(match[1])
            rule.update(mode='native_nonrepeat_reward',ownership=ownership,
                policy='Draw one original reward row, weighted over remaining rows, without replacing awarded rows.')
        elif compiler=='career_cached':
            from gift_career_rules import BRANCH
            text=part['other_effect'];offset=0;variants=[]
            for match in BRANCH.finditer(text):
                if match.start()!=offset:raise ValueError('Original cached career branch changed')
                branch=compile_cached(dict(part,other_effect=match[2]),items,audit,decoded_pools=pools,
                    restored_lifetimes=restored,restored_use_limits=use_limits)
                variants.append(dict(career=int(match[1]),rule=branch));offset=match.end()
            if text[offset:].strip()!='end'or not variants:raise ValueError('Original cached career end changed')
            rule=dict(variants[0]['rule'],mode='native_career_cached',career_variants=variants,grants=[])
            rule.pop('cached_pools')
        elif compiler=='cached':
            decoded=pools
            if 'resolved_pool_ids'in saved:
                from copy import deepcopy
                decoded=dict(pools)
                for pid in saved['resolved_pool_ids']:
                    pool=decoded[pid]=deepcopy(pools[pid])
                    for parcel in pool['m_vecNpcDropParcels']:
                        for group in parcel['m_vecNpcDropItemGroups']:
                            if group['m_nItemListId']:
                                if group['m_vecNpcDropItems']:raise ValueError('Mixed original inline and referenced gift rewards')
                                group['m_vecNpcDropItems']=data['drop_item_lists'][str(group['m_nItemListId'])]
                                group['m_nItemListId']=0
            rule=compile_cached(part,items,audit,decoded_pools=decoded,restored_lifetimes=restored,restored_use_limits=use_limits)
        elif compiler=='binding_equivalent':
            import re
            proof=saved['binding_equivalence']
            match=re.fullmatch(re.escape(proof['header'])+
                r'if LuaActorGetHighestGongli\(\) >= gl then\s*(AddGoods\([^\r\n]+\))\s*else\s*(AddGoods\([^\r\n]+\))\s*end\s*',script)
            if (audit['item_policies'][key]['binding']!=2 or match is None
                or [match[1],match[2]]!=proof['branches']):
                raise ValueError('Original equivalent binding branches changed')
            branches=[]
            for index,branch in enumerate(proof['branches']):
                normalized,count=re.subn(r',\s*1\s*\)\Z',',true)',branch)
                if count!=index:raise ValueError('Original equivalent binding arguments changed')
                result=compile_simple(dict(part,other_effect=normalized),items,
                    {int(k):p['binding']for k,p in audit['item_policies'].items()},money_limits=audit['money_limits'])
                result.pop('script');result.pop('binding_token_normalization',None)
                branches.append(result)
            if branches[0]!=branches[1]:raise ValueError('Original binding branch rewards differ')
            rule=dict(branches[0],binding_token_normalization='equivalent_numeric_binding_branches_for_original_bind_get_source')
        elif compiler=='career':
            import re
            from gift_career_rules import BRANCH
            text=part['other_effect'];offset=0;career_grants={}
            for match in BRANCH.finditer(text):
                if match.start()!=offset:raise ValueError('Original composite career branch changed')
                body=re.sub(r'AddEquip\((\d+)\)',r'AddGoods(\1,1)',match[2])
                rule=compile_simple(dict(part,other_effect=body),items,
                    {int(k):p['binding']for k,p in audit['item_policies'].items()},money_limits=audit['money_limits'])
                career_grants[int(match[1])]=rule['grants'];offset=match.end()
            if text[offset:].strip()!='end'or not career_grants:raise ValueError('Original composite career end changed')
            rule.update(grants=[],mode='native_career',career_grants=career_grants)
        elif compiler=='weighted':
            from gift_weighted_rules import compile_weighted
            rule=compile_weighted(part,items,audit,generic_normal=saved.get('generic_normal'))
        elif compiler=='mixed_xiuwei':
            from gift_simple_rules import XIUWEI_CALL,compile_xiuwei
            matches=list(XIUWEI_CALL.finditer(script))
            if len(matches)!=1:raise ValueError('Original gift must have exactly one Xiuwei call')
            match=matches[0]
            growth=compile_xiuwei(dict(part,other_effect=match[0]),items,
                {int(k):p['binding']for k,p in audit['item_policies'].items()},data['xiuwei_limits'])
            fixed=script[:match.start()]+script[match.end():]
            rule=compile_simple(dict(part,other_effect=fixed,condition=''),items,
                {int(k):p['binding']for k,p in audit['item_policies'].items()},money_limits=audit['money_limits'])
            rule['wallet_grants'].extend(growth['wallet_grants'])
            rule.setdefault('wallet_capacity_checks',[]).extend(growth['wallet_capacity_checks'])
            rule.update(script=script,condition=part['condition'])
        else:
            bindings={int(k):p['binding']for k,p in audit['item_policies'].items()}
            rule=compile_simple(part,items,bindings,money_limits=audit['money_limits'],
                                additional_money_types=saved.get('additional_money_types',()))
        if 'minimum_condition'in saved:
            rule.update(min_level=max(rule['min_level'],saved['minimum_condition']),condition=row['condition'])
        if saved['compiler']=='growth_composite':
            rule.setdefault('wallet_grants',[]).extend(growth['wallet_grants'])
            rule.setdefault('wallet_capacity_checks',[]).extend(growth['wallet_capacity_checks'])
            rule['condition']=row['condition']
        if 'family_contribution'in saved:rule['family_contribution']=saved['family_contribution']
        if 'bag_condition'in saved:rule.update(condition=row['condition'],required_free_slots=saved['bag_condition'])
        if 'spell_condition'in saved:rule.update(condition=row['condition'],can_learn_spells=[saved['spell_condition']])
        if 'region_condition'in saved:rule.update(condition=row['condition'],required_region=saved['region_condition'])
        if 'money_condition_required'in saved:
            from gift_simple_rules import bound_silver_capacity
            checks=rule.setdefault('wallet_capacity_checks',[])
            checks[:]=[c for c in checks if c['currency']!='bound_silver']
            checks.append(bound_silver_capacity(audit['money_limits'],saved['money_condition_required']))
            rule['condition']=row['condition']
        if 'presentation'in saved:rule['presentation']=saved['presentation']
        rule['script']=script
        return rule

    if saved['compiler']=='level':
        variants=[]
        for branch in saved['level_branches']:
            part=compile_part(branch['script'],branch['compiler'])
            part['script']=row['other_effect']
            variants.append(dict(min_level=branch['min_level'],max_level=branch['max_level'],rule=part))
        rule=dict(variants[-1]['rule'],level_variants=variants)
    else:rule=compile_part(row['other_effect'],saved['compiler'])
    from gift_catalog import reward_grants
    for ident in {key,*[str(g['template_id'])for g in reward_grants(rule)]}:
        p=audit['item_policies'][ident]
        if p!=data['policies'][ident]:
            raise ValueError('Original inventory gift item policy changed:'+ident)
        lifetime={f:p[f]for f in LIFETIME[:-1]}
        if ((p['count_limit_id']and use_limits.get(int(ident))!=p['count_limit_id'])
                or (any(lifetime.values())and lifetime!=restored.get(ident))):
            raise ValueError('Original inventory gift lifetime or limit changed:'+ident)
    source_limit=audit['item_policies'][key]['count_limit_id']
    if source_limit:
        rule['item_use_limit']=data['count_limit_rows'][str(source_limit)]
    if 'date_cutoff_policy'in saved['expected_rule']:
        rule['date_cutoff_policy']=saved['expected_rule']['date_cutoff_policy']
        rule['policy']=saved['expected_rule']['policy']
    if rule!=expected:
        raise ValueError('Original inventory gift compiled rule changed:'+key)
    return rule


def apply_victory_box(doc,rows,items,policies,pools):
    from gift_catalog import compile_row
    from gift_cooldowns import VICTORY_BOX
    key = str(VICTORY_BOX)
    source = rows[key]
    parcel, = pools[9412]['m_vecNpcDropParcels']
    group, = parcel['m_vecNpcDropItemGroups']
    stones = group['m_vecNpcDropItems']
    if (source['other_effect'] or source['min_level']!=80 or source['batch_max']!=1
            or source['cooldown']!=30000 or group['m_nRound']!=1 or len(stones)!=16
            or any((s['m_nCount'],s['m_nWeight'])!=(1,1) for s in stones)):
        raise ValueError('胜利宝箱条件或原紫色砭石奖池已变化')
    # 常见五类共九成，紫色砭石这一类再均分十六种。稀有三种共一成。
    common = (140102,1080701,1080702,1080703)
    rare = (140103,2490094,2490093)
    weights = [(s['m_nItemId'],27) for s in stones]+[(i,432) for i in common]+[(i,80) for i in rare]
    script = ';'.join(f'AddGoods({i},1,true)' for i,_ in weights)
    bindings = {i:policies[str(i)]['binding'] for i,_ in weights}
    bindings[VICTORY_BOX] = policies[key]['binding']
    rule = compile_row(dict(source,other_effect=script),items,bindings)
    choices = [dict(drop_id=0,reward_id=i,weight=w,grants=[grant])
               for (i,w),grant in zip(weights,rule['grants'],strict=True)]
    rule.update(mode='native_weighted_normal',batch_max=1,script='',grants=[],
                weighted_draws=[dict(control_id=0,batch_scaled=False,total_weight=sum(w for _,w in weights),choices=choices)],
                gift_label='胜利宝箱',policy='八十级起单开，每箱一件绑定奖励。九成从紫色砭石、劫火石母、七星破煞、三叶镇铁、拭剑之帕中等概率选一类。'
                '紫色砭石再从十六种中等概率抽一颗。一成从玄天石母、点染·蓝瓷、点染·红烬中等概率选一件。自身调息三十秒，共用调息三分钟。')
    doc['items'][key] = rule
    doc['unsupported'].pop(key,None)


def apply_rules(doc):
    from gift_cached_random_rules import CLIENT_POOL_SOURCE,CLIENT_POOL_SHA256,LIFETIME
    from native_item_lifetime import rules as lifetime_rules
    data=resources()
    from native_identity_cook_boxes import resources as shared_resources
    shared=shared_resources()['limits']
    if any(shared[k]!=v for k,v in data['count_limit_rows'].items()):
        raise ValueError('Original inventory gift shared count limits changed')
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    policies=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    from identity_tools import row as tool_row
    for key,entry in data.get('identity_tools',{}).items():
        if key in items or key in policies or tool_row(int(key))!=entry['row']:
            raise ValueError('Original inventory gift identity equipment changed:'+key)
        items[key]=entry['item'];policies[key]=entry['policy']
    raw=CLIENT_POOL_SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=CLIENT_POOL_SHA256:
        raise ValueError('Original inventory gift pools changed')
    pools={p['m_nId']:p for p in json.loads(raw)}
    for key,entry in data.get('extra_pools',{}).items():
        pid=int(key)
        if pid in pools or entry['pool']['m_nId']!=pid:
            raise ValueError('Original inventory gift extra pool identity changed:'+key)
        pools[pid]=entry['pool']
    audit['item_policies']=policies;audit['npc_drop_client']['matches']=[]
    restored={k:{f:p[f]or 0 for f in LIFETIME[:-1]}for k,p in lifetime_rules().items()}
    for key in data['sources']:
        doc['items'][key]=compile_original(rows[key],items,audit,pools,restored)
        doc['unsupported'].pop(key,None)
    # 粽飘香只借用清夏的开盒等级和分档奖池，保留自身无时限、无冷却的条件。
    key = str(ZONGXIANG)
    source = rows[key]
    if (source != dict(rows['1000585'], id=ZONGXIANG, name='佳节·粽飘香礼盒',
                       min_level=1, use_num=0, cooldown=0, other_effect='', explain='端午活动物品')
            or items[key]['stack_limit'] != 1 or policies[key]['binding'] != 2
            or any(policies[key][field] for field in LIFETIME)):
        raise ValueError('佳节·粽飘香礼盒的原始使用条件已变化')
    rule = deepcopy(doc['items']['1000585'])
    for part in (rule, *(v['rule'] for v in rule['level_variants'])):
        part.update(id=ZONGXIANG, name=source['name'], cooldown_ms=0, script='',
                    gift_label='端午分级礼盒',
                    policy='三十级起每盒抽两次，五十一级换档。礼盒无到期时间，可在角色工具中开启。')
    doc['items'][key] = rule
    doc['unsupported'].pop(key, None)
    from key_box_catalog import apply_breakthrough,apply_langwen
    apply_breakthrough(doc,rows,items,policies)
    apply_langwen(doc,rows,items,policies,pools)
    apply_victory_box(doc,rows,items,policies,pools)
    for entries in data['binding_proofs'].values():
        for proof in entries.values():
            if 'child_row'in proof:
                key=str(proof['template_id'])
                expected=proof['child_expected_rule']
                if 'career_grants'in expected:
                    expected=dict(expected,career_grants={int(k):v for k,v in expected['career_grants'].items()})
                if rows[key]!=proof['child_row']or doc['items'][key]!=expected:
                    raise ValueError('Original gift description child identity changed:'+key)
