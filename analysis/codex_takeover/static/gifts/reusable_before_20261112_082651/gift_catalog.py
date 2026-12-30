"""Compile fixed AddGoods sequences without running Lua or display text."""
import json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent
CALL=re.compile(r'\s*AddGoods\(\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*(true|false)\s*)?\)\s*;?\s*')

def reward_grants(row):
    grants=[*row.get('grants',[])]
    for choice in row.get('choices',[]):grants.extend(choice['grants'])
    for group in row.get('random_choices',[]):grants.extend(group)
    for key in ('career_grants','gender_grants'):
        for group in row.get(key,{}).values():grants.extend(group)
    for draw in row.get('weighted_draws',[]):
        for choice in draw['choices']:grants.extend(choice['grants'])
    for pool in row.get('cached_pools',[]):
        for group in pool['groups']:
            for choice in group['choices']:grants.extend(choice['grants'])
    return grants

def parse_fixed(script):
    if type(script) is not str or not script.strip():raise ValueError('no_fixed_item_script')
    offset=0;grants=[]
    while offset<len(script):
        match=CALL.match(script,offset)
        if match is None:raise ValueError('script_requires_server_logic')
        tid,count,bound=match.groups();tid=int(tid);count=int(count)
        if not 0<tid<2**32 or not 0<count<=65535:raise ValueError('reward_count_out_of_bounds')
        grants.append({'template_id':tid,'count':count,'bound':None if bound is None else bound=='true'})
        if len(grants)>350:raise ValueError('too_many_reward_lines')
        offset=match.end()
    return grants

def compile_row(row,items,bindings):
    grants=parse_fixed(row['other_effect'])
    if row['use_num']!=1:raise ValueError('unsupported_consumption_count')
    if row['condition'] or row['other_batch_effect'] or row['client_effect']:raise ValueError('additional_script_or_condition')
    if row['skill'] or row['quest'] or row['preprocess']:raise ValueError('additional_gameplay_effect')
    if row['gift_drop_ctrl'] or row['reward_id'] or row['use_rewards'] or row['multi_select'] or row['choose_num']:
        raise ValueError('additional_random_or_choice_reward')
    if row['cost_item'] or row['cost_item_id'] or row['cost_item_counts']:raise ValueError('additional_item_cost')
    if row['sex']!=[1,2,3] or row['careers']!=[-1]:raise ValueError('restricted_body_or_career')
    if row['extra_type'] not in (0,1) or (row['extra_type']==1 and row['extra_param'] not in {g['template_id'] for g in grants}):
        raise ValueError('unsupported_extra_effect')
    source=items.get(str(row['id']))
    if source is None or source['kind']!='normal':raise ValueError('unsupported_source_kind')
    if bindings.get(row['id']) not in (0,1,2):raise ValueError('unknown_source_binding')
    for grant in grants:
        target=items.get(str(grant['template_id']))
        if target is None or target['kind'] not in ('normal','equipment'):raise ValueError('unsupported_reward_kind')
        binding=bindings.get(grant['template_id'])
        if binding not in (0,1,2):
            # Equipment snapshots did not read enumBinding. Only accept when
            # the existing use-binding policy already guarantees a bound item;
            # never invent the unknown target template's binding enum.
            guaranteed=grant['bound'] is True or (grant['bound'] is None and bindings[row['id']] in (1,2))
            if target['kind']!='equipment' or not guaranteed:raise ValueError('unknown_reward_binding')
            binding=None
        grant['binding']=binding
    return dict(id=row['id'],name=row['name'],min_level=row['min_level'],max_level=row['max_level'],
        binding=bindings[row['id']],cooldown_ms=max(0,min(60000,round(row['cooldown']))),
        script=row['other_effect'],grants=grants)

def compile_equal_choice(row,choices,items,bindings):
    """User-authorized offline uniform choice, never an original Lua evaluator.

    Every choice is exactly one physical item/count/binding tuple. Reuse all
    fixed-box restrictions; only the matched pure random script/control is
    substituted. Mixed scripts, costs and other rewards remain rejected.
    """
    script=row['other_effect']
    random_call=re.fullmatch(r'\s*LuaActorUseRandomBox\(\s*(\d+)\s*\)\s*;?\s*',script)
    drop_call=re.fullmatch(r'\s*ItemGiftDropReward\(\s*(\d+)\s*\)\s*;?\s*',script)
    if random_call is None and drop_call is None:raise ValueError('not_a_pure_random_box')
    if row['gift_drop_ctrl'] and (drop_call is None or row['gift_drop_ctrl']!=int(drop_call[1])):
        raise ValueError('conflicting_gift_control')
    if not 2<=len(choices)<=128:raise ValueError('choice_count_out_of_bounds')
    virtual=[]
    for grant in choices:
        tid,count,bound=grant['template_id'],grant['count'],grant['bound']
        if type(tid) is not int or type(count) is not int or (bound is not None and type(bound) is not bool):
            raise ValueError('invalid_offline_choice')
        flag='' if bound is None else ',true' if bound else ',false'
        virtual.append(f'AddGoods({tid},{count}{flag})')
    candidate=dict(row,other_effect=';'.join(virtual),gift_drop_ctrl=0)
    result=compile_row(candidate,items,bindings)
    unique=[]
    for grant in result.pop('grants'):
        if grant not in unique:unique.append(grant)
    if len(unique)<2:raise ValueError('not_distinct_choices')
    result.update(script=script,mode='offline_equal_choice',random_choices=[[g] for g in unique],
        policy='User-approved offline uniform choice with replacement; original probability/pity behavior is not reproduced.')
    return result

def load_catalog(path=None):
    doc=json.loads(Path(path or ROOT/'static/gifts/fixed_gift_catalog.json').read_text(encoding='utf-8'))
    if doc.get('schema')!='tianya-fixed-gifts' or doc.get('version')!=1:raise ValueError('unsupported gift catalog')
    if path is None:
        from gift_offline_rules import apply_offline_rules
        apply_offline_rules(doc)
        from select_gift_catalog import load_catalog as load_select_catalog
        for key,row in load_select_catalog()['items'].items():
            doc['items'][key]=row
            doc['unsupported'].pop(key,None)
        from gift_guaranteed_rules import apply_guaranteed_rules
        apply_guaranteed_rules(doc)
        from gift_career_rules import apply_career_rules
        apply_career_rules(doc)
        from gift_simple_rules import apply_simple_rules
        apply_simple_rules(doc)
        from gift_fitting_rules import apply_fitting_rules
        apply_fitting_rules(doc)
        from gift_gender_rules import apply_gender_rules
        apply_gender_rules(doc)
        from gift_equipment_rules import apply_equipment_rules
        apply_equipment_rules(doc)
        from gift_weighted_rules import apply_weighted_rules
        apply_weighted_rules(doc)
        from gift_cached_random_rules import apply_cached_rules
        apply_cached_rules(doc)
        # Newly reachable ordinary rewards can themselves be fixed boxes or
        # currency items; resolve their complete literal scripts as well.
        apply_simple_rules(doc)
        from gift_welfare_rules import apply_welfare_rules
        apply_welfare_rules(doc)
        from gift_daily_rules import apply_daily_rules
        apply_daily_rules(doc)
    return doc
