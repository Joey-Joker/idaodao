"""Compile complete original self-choice rewards, without running Lua."""
from pathlib import Path
from hashlib import sha256
import json, math, re

ROOT=Path(__file__).resolve().parent
SIDE_EFFECTS=('friendly_value','friendly_op_type','friendly_op_id','money_types','money_counts',
    'xiuwei','title_ids','achievement_ids','force_ids','force_points','score_types','score_counts',
    'tongxin_exp','mentor_points')
EXPIRY=('expire_type','expire_duration','expire_cron_bytes','expire_type2','expire_duration2','expire_cron2_bytes')
DATE_EXPIRY=(1,0,0,0,0,0)
SCHEMA='tianya-native-select-gifts'
WALLET_SOURCE=ROOT/'static/gifts/select_bound_silver_resources_20261205.json'
WALLET_SOURCE_SHA256='3a827ace6c84276a355899f22f7e1c876c4556fdd1643b493a5d397fbb3ec7fa'
POWER_SOURCE=ROOT/'static/gifts/dynamic_power_choice_resources_20261207.json'
POWER_SOURCE_SHA256='8016150a861480e8f87d25e59da8e26e7315b4e335eeaed1b876400f39b77d6c'

def integer(value,minimum,maximum,label):
    if type(value) is not int or not minimum<=value<=maximum:raise ValueError(label)
    return value

def policy(tid,items,resources,*,source=False,timed=False):
    item=items.get(str(tid));row=resources['item_policies'].get(str(tid))
    if item is None or item.get('kind') not in ('normal','equipment'):
        raise ValueError('unsupported_source_kind' if source else 'unsupported_reward_kind')
    if source and item['kind']!='normal':raise ValueError('unsupported_source_kind')
    if row is None:raise ValueError('missing_item_policy')
    if row.get('id')!=tid or row.get('kind')!=item['kind']:raise ValueError('item_policy_identity_mismatch')
    if type(row.get('binding')) is not int or row['binding'] not in (0,1,2):raise ValueError('unknown_item_binding')
    # Native reflection4B50374/4B5039B names+1A0 m_nCategoryArray.
    # These are classifications, not conditions; do not reject ordinary9/10000.
    categories=row.get('characteristics')
    if type(categories) is not list or any(type(n)is not int or not 0<=n<2**31 for n in categories):
        raise ValueError('missing_or_invalid_item_categories')
    limit=integer(row.get('count_limit_id'),0,2**31-1,'missing_or_invalid_count_limit_id')
    # A reward's own later use may have its own limit. Only the clicked source
    # executes now, so only that source's original counter must be implemented.
    if source and limit:raise ValueError('source_use_count_limit_not_supported')
    if any(field not in row for field in EXPIRY):raise ValueError('incomplete_item_expiration_policy')
    expiration=tuple(row[field] for field in EXPIRY)
    if any(expiration) and expiration!=DATE_EXPIRY:
        if not timed:
            raise ValueError('special_item_expiration_not_supported')
        from native_item_lifetime import initial_fields, rules
        native = rules()[str(tid)]
        if any(row[field] != native[field] for field in EXPIRY):
            raise ValueError('native_item_expiration_mismatch')
        initial_fields(tid,0)
    return row

def compile_select(row,items,resources,*,timed_rewards=(),wallet_rewards=False,choices_per_box=1):
    """Return one complete rule or raise; no option is silently omitted."""
    if not re.fullmatch(r'\s*ItemUseSelectMultiReward\(\s*\)\s*;?\s*',row['other_effect']):
        raise ValueError('not_a_pure_self_choice')
    original_condition=row['condition'];power_gate=None
    if original_condition and 'LuaGetServerTopAvgRecord(' in original_condition:
        from gift_dynamic_power_rules import split_source
        parsed=split_source(row)
        if parsed['kind']!='condition':raise ValueError('not_a_dynamic_power_choice_condition')
        power_gate=dict(header=parsed['header'],comparison='>=',kind='condition',notice=parsed['notice'])
        row=dict(row,condition='')
    if row['use_num']!=1 or row['multi_select']!=1 or row['choose_num']!=choices_per_box or choices_per_box not in (1,2):
        raise ValueError('unsupported_choice_or_consumption_count')
    if row['condition'] or row['other_batch_effect'] or row['client_effect']:
        raise ValueError('additional_script_or_condition')
    if any(row[field] for field in ('skill','quest','preprocess','gift_drop_ctrl','reward_id',
                                 'cost_item','cost_item_id','cost_item_counts','extra_type','extra_param')):
        raise ValueError('additional_gameplay_effect_or_cost')
    if row['sex']!=[1,2,3] or row['careers']!=[-1]:raise ValueError('restricted_body_or_career')
    ids=row['use_rewards']
    if type(ids) is not list or not 1<=len(ids)<=65535 or len(set(ids))!=len(ids):
        raise ValueError('invalid_reward_option_ids')
    source=policy(row['id'],items,resources,source=True,timed=True)
    date_cutoff=tuple(source[field] for field in EXPIRY)==DATE_EXPIRY
    choices=[]
    for index,rid in enumerate(ids):
        integer(rid,1,2**31-1,'invalid_common_reward_id')
        reward=resources['rewards'].get(str(rid))
        if reward is None:raise ValueError('missing_common_reward')
        if reward.get('id')!=rid:raise ValueError('common_reward_identity_mismatch')
        if any(field not in reward for field in SIDE_EFFECTS):raise ValueError('incomplete_common_reward')
        effects=tuple(field for field in SIDE_EFFECTS if not wallet_rewards or field not in ('money_types','money_counts'))
        if any(reward[field] for field in effects):raise ValueError('non_physical_reward_effect')
        wallets=[]
        if wallet_rewards:
            money_types=reward['money_types'];money_counts=reward['money_counts']
            if type(money_types)is not list or type(money_counts)is not list or len(money_types)!=len(money_counts):
                raise ValueError('invalid_choice_wallet_arrays')
            for kind,count in zip(money_types,money_counts):
                if type(kind)is not int or kind!=1:raise ValueError('unsupported_choice_wallet_type')
                integer(count,1,2**31-1,'invalid_choice_wallet_count')
                wallets.append(dict(currency='bound_silver',count=count))
        arrays=[reward.get(field) for field in ('item_ids','item_counts','item_bind')]
        if any(type(a) is not list for a in arrays) or not 0<=len(arrays[0])<=350 or any(len(a)!=len(arrays[0]) for a in arrays):
            raise ValueError('invalid_physical_reward_arrays')
        if not arrays[0] and not wallets:raise ValueError('empty_choice_reward')
        grants=[]
        for tid,count,bound in zip(*arrays):
            integer(tid,1,2**32-1,'invalid_reward_template_id')
            integer(count,1,65535,'reward_count_out_of_bounds')
            integer(bound,0,1,'unknown_reward_binding_flag')
            target=policy(tid,items,resources,timed=tid in timed_rewards)
            date_cutoff |= tuple(target[field] for field in EXPIRY)==DATE_EXPIRY
            grants.append(dict(template_id=tid,count=count,bound=bool(bound) or target['binding']==2,
                               binding=target['binding']))
        choice=dict(index=index,reward_id=rid,grants=grants)
        if wallets:choice['wallet_grants']=wallets
        choices.append(choice)
    batch_max=integer(row['batch_max'],1,65535,'invalid_batch_max')
    minimum=integer(row['min_level'],0,65535,'invalid_minimum_level')
    maximum=integer(row['max_level'],0,65535,'invalid_maximum_level')
    if maximum and minimum>maximum:raise ValueError('invalid_level_interval')
    cooldown=row['cooldown']
    if type(cooldown) not in (int,float) or not math.isfinite(cooldown) or not 0<=cooldown<=2**31-1:
        raise ValueError('invalid_cooldown')
    result=dict(id=row['id'],name=row['name'],mode='native_select',min_level=minimum,max_level=maximum,
                binding=source['binding'],batch_max=batch_max,cooldown_ms=round(cooldown),
                categories=source['characteristics'],count_limit_id=source['count_limit_id'],
                choose_num=choices_per_box,multi_select=1,script=row['other_effect'],choices=choices,
                policy='Original CommonRewardPtt physical options; player-selected zero-based index, no random replacement.')
    if wallet_rewards:
        from gift_simple_rules import bound_silver_capacity
        result['wallet_capacity_checks']=[bound_silver_capacity(resources['money_limits'])]
        result['policy']='Original CommonRewardPtt physical and bound-silver options; player-selected zero-based index, no random replacement.'
    if date_cutoff:
        result['date_cutoff_policy']='explicit_instance_deadline_or_unset_local'
    if power_gate is not None:
        result.update(condition=original_condition,power_gate=power_gate)
    return result

def build_catalog(rows,items,resources):
    if resources.get('schema')!='tianya-choice-bag-resources-v1' or resources.get('read_only') is not True or resources.get('stable') is not True:
        raise ValueError('invalid_or_unstable_choice_resource_snapshot')
    if resources.get('missing_rewards') or resources.get('missing_items'):
        raise ValueError('incomplete_choice_resource_snapshot')
    from native_item_lifetime import rules as item_lifetime_rules
    timed_rewards=set(map(int,item_lifetime_rules()))
    rules={};unsupported={}
    for key,row in rows.items():
        if not re.fullmatch(r'\s*ItemUseSelectMultiReward\(\s*\)\s*;?\s*',row['other_effect']):continue
        if str(row['id'])!=key:raise ValueError('source_item_identity_mismatch')
        try:rules[key]=compile_select(row,items,resources,timed_rewards=timed_rewards)
        except ValueError as error:unsupported[key]=dict(name=row['name'],reason=str(error))
    return dict(schema=SCHEMA,version=1,items=rules,unsupported=unsupported,
                boundary='An unsupported option excludes the entire source box; no rewards or conditions are discarded.')

def load_catalog(path=None):
    default=path is None
    path=Path(path or ROOT/'static/gifts/select_gift_catalog.json')
    doc=json.loads(path.read_text(encoding='utf8'))
    if doc.get('schema')!=SCHEMA or doc.get('version')!=1:raise ValueError('unsupported select gift catalog')
    for key,row in doc['items'].items():
        if str(row['id'])!=key or row.get('mode')!='native_select' or row.get('choose_num')!=1:
            raise ValueError('invalid select gift identity')
        choices=row['choices']
        if not choices or any(c['index']!=i or not c['grants'] for i,c in enumerate(choices)):
            raise ValueError('invalid select gift choices')
    if default:
        from gift_timed_fashion_aliases import choice_resources
        from native_item_lifetime import rules as item_lifetime_rules
        source=choice_resources()
        timed_rewards=tuple(map(int,item_lifetime_rules()))
        rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
        for key,original in source['source_rows'].items():
            if rows[key]!=original:
                raise ValueError('Original timed choice gift source changed: '+key)
            doc['items'][key]=compile_select(rows[key],items,source['resources'],
                                            timed_rewards=timed_rewards)
            doc['unsupported'].pop(key,None)
        raw=WALLET_SOURCE.read_bytes()
        if sha256(raw).hexdigest()!=WALLET_SOURCE_SHA256:
            raise ValueError('Original self-choice wallet resources changed')
        wallet_source=json.loads(raw)
        if wallet_source['schema']!='original-select-bound-silver-candidates-v1':
            raise ValueError('Unsupported self-choice wallet schema')
        for key,original in wallet_source['source_rows'].items():
            if rows[key]!=original:raise ValueError('Original self-choice wallet source changed: '+key)
            doc['items'][key]=compile_select(original,items,wallet_source['resources'],
                                            timed_rewards=timed_rewards,wallet_rewards=True)
            doc['unsupported'].pop(key,None)
        raw=POWER_SOURCE.read_bytes()
        if sha256(raw).hexdigest()!=POWER_SOURCE_SHA256:
            raise ValueError('Original dynamic power choice resources changed')
        power_source=json.loads(raw)
        if power_source['schema']!='original-dynamic-power-choice-v1':
            raise ValueError('Unsupported dynamic power choice schema')
        for key,original in power_source['source_rows'].items():
            if rows[key]!=original:raise ValueError('Original dynamic power choice source changed: '+key)
            rule=compile_select(original,items,power_source['resources'],timed_rewards=timed_rewards)
            if rule!=power_source['expected_rules'][key]:
                raise ValueError('Original dynamic power choice contract changed: '+key)
            doc['items'][key]=rule
            doc['unsupported'].pop(key,None)
    return doc
