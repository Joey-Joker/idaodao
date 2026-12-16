"""原称号道具，保留称号时长与来源期限。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

SOURCE=Path(__file__).resolve().parent/'static/gifts/title_consumer_items_v7_20261205.json'
SOURCE_SHA256='27333f5c864df79182438de65966f247c11d321c32968e5303dab9689b7c594c'
SHARED_SOURCE=Path(__file__).resolve().parent/'static/gifts/title_shared_gcd_10101144_20261206.json'
SHARED_SHA256='347586d737dc2057b9812a69a54b7ce4edc7d3388da1de299455f62f89b240b7'
LOCAL_SOURCE=Path(__file__).resolve().parent/'static/gifts/title15_resources_20261206.json'
LOCAL_SHA256='a8ef9843826918551e849ae808cea22e320a4c1c0024665a05ba6174b00157a2'


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError('Original permanent title item resources changed')
    value=json.loads(raw)
    if value['schema']!='original-title-consumer-items-v2':
        raise ValueError('Unsupported permanent title item resources')
    extra_raw=SHARED_SOURCE.read_bytes()
    if sha256(extra_raw).hexdigest()!=SHARED_SHA256:
        raise ValueError('Original title shared cooldown resources changed')
    extra=json.loads(extra_raw)
    if extra['schema']!='original-title-item-shared-gcd-v1' or extra['source_ids']!=[10101144]:
        raise ValueError('Unsupported title shared cooldown resources')
    entry=extra['items']['10101144'];original=entry['original_item233']
    if (set(extra['items'])!={'10101144'} or set(extra['titles'])!={'98'}
            or len(original)!=233 or entry['title_id']!=98
            or original['OtherEffect']!='LuaActorGetTitle(98)'
            or original['fCDLength']!=1000 or original['nGCDGroupIDArray']!=[0]
            or original['fGCDLengthArray']!=[1000] or original['fGCDFactorArray']!=[1]
            or entry['title']!=value['actor_titles']['98']['definition']
            or extra['titles']['98']!=value['actor_titles']['98']):
        raise ValueError('Original title shared cooldown contract changed')
    value['items'].update(extra['items'])
    value['titles'].update(extra['titles'])
    value['item_shared_groups']={10101144:[dict(id=g,duration_ms=int(ms),factor=factor)
        for g,ms,factor in zip(original['nGCDGroupIDArray'],original['fGCDLengthArray'],
                              original['fGCDFactorArray'],strict=True)]}
    local_raw=LOCAL_SOURCE.read_bytes()
    if sha256(local_raw).hexdigest()!=LOCAL_SHA256:
        raise ValueError('Approved local title15 resources changed')
    local=json.loads(local_raw)
    source_ids=[*range(88104,88113),88257,*range(2491657,2491662)]
    if (local['schema']!='original-title-local-items15-v1' or local['source_ids']!=source_ids
            or set(local['items'])!={str(sid)for sid in source_ids}
            or local['mixed_primary_skill_policy']['policy']!='local-owned-title-mixed-primary-not-affect-rating-v1'):
        raise ValueError('Unsupported approved local title15 resources')
    for key,entry in local['items'].items():
        row=entry['item'];original=entry['original_item233'];tid=str(entry['title_id'])
        if (len(original)!=233 or original['dwStringID']!=int(key)
                or original['OtherEffect']!=row['other_effect']
                or original['UseCondition']!=row['condition']
                or entry['title']!=value['actor_titles'][tid]['definition']
                or local['titles'][tid]!=value['actor_titles'][tid]):
            raise ValueError('Original approved local title item contract changed: '+key)
    for field in ('items','titles','title_lifetimes','lifetimes'):
        value[field].update(local[field])
    value['mixed_primary_skills']=local['mixed_primary_skills']
    value['mixed_primary_skill_policy']=local['mixed_primary_skill_policy']
    value['inactive_title_policy']=local['inactive_title_policy']
    from gift_offline_title_effect_rules import extend_lifecycles
    extend_lifecycles(value)
    return value


def apply_rules(catalog):
    from gift_catalog import compile_row
    root=SOURCE.parents[2]
    rows=json.loads((root/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((root/'static/mall/item_catalog.json').read_bytes())['items']
    policies=json.loads((root/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    data=resources()
    for key,entry in data['items'].items():
        row=entry['item']
        if rows[key]!=row or policies[key]!=entry['policy']:
            raise ValueError('Original permanent title item or policy changed: '+key)
        projected=row
        if 'inactive_titles'in entry:
            policy=data['inactive_title_policy']
            if (int(key)not in policy['source_ids'] or row['condition']!=policy['condition']
                    or entry['inactive_titles']!=[1033,1034,1035,1036,1037]
                    or entry['inactive_title_notice']!=policy['notice']):
                raise ValueError('Original title AND condition changed: '+key)
            projected=dict(row,condition='')
        rule=compile_row(dict(projected,careers=[-1],other_effect=f'AddGoods({key},1,true)'),items,
                         {int(key):entry['policy']['binding']})
        rule.update(grants=[],script=row['other_effect'],mode='native_charm_reward',
                    charm_unlock=dict(title=entry['title_id']))
        if 'inactive_titles'in entry:
            rule['charm_unlock'].update(inactive_titles=list(entry['inactive_titles']),
                inactive_title_notice=entry['inactive_title_notice'])
        if int(key)in data['item_shared_groups']:
            rule['item_shared_groups']=data['item_shared_groups'][int(key)]
        if row['careers']!=[-1]:rule['charm_careers']=row['careers']
        skill=entry['title']['nSpell_id']
        if str(skill)in(data['primary_skills'].keys()|data['mixed_primary_skills'].keys()):rule['title_primary_skill']=skill
        catalog['items'][key]=rule
        catalog['unsupported'].pop(key,None)

    from gift_offline_title_effect_rules import (resources as title_effect_resources,source_plan,
        SHIP_CONSUMER,LOGIN_CONSUMER,TITLE_PREDICATE)
    for key in title_effect_resources()['items']:
        row=rows[key];policy=policies[key]
        plan=source_plan(row,policy)
        if plan['blockers'] not in ([SHIP_CONSUMER],[LOGIN_CONSUMER],[LOGIN_CONSUMER,TITLE_PREDICATE]):continue
        if key in catalog['items']:raise ValueError('称号来源已由其他规则接入: '+key)
        candidate=dict(row,condition='',careers=[-1],other_effect=f'AddGoods({key},1,true)')
        rule=compile_row(candidate,items,{int(key):policy['binding']})
        rule.update(grants=[],script=row['other_effect'],mode='native_charm_reward',
                    charm_unlock=dict(title=plan['title_id']))
        if plan['blockers']==[SHIP_CONSUMER]:
            rule.update(title_primary_skill=plan['definition']['nSpell_id'],title_effects_pending=plan['blockers'])
        elif plan['predicates']:
            predicate,=plan['predicates']
            rule['charm_unlock'].update(inactive_titles=[plan['title_id']],
                inactive_title_notice=predicate['failure_notice'])
        if row['careers']!=[-1]:rule['charm_careers']=list(row['careers'])
        catalog['items'][key]=rule
        catalog['unsupported'].pop(key,None)
