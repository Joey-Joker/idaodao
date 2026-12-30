"""有效称号的佩戴Buff与获批持有五维规则；始终从新鲜底档投影。"""
from title_item_catalog import resources
from wardrobe_title import expired
from decimal import Decimal
import copy

POLICY='user-approved-20261205-distinct-buff-id-once-retain-active-title-references'


def references(state, now):
    data=resources();refs={}
    earned=state.achievements.get('titles',{})
    inactive={title for title,_ in expired(state,now)}
    for title in state.achievements.get('selected_titles',[]):
        if str(title)not in earned or title in inactive:continue
        entry=data['titles'].get(str(title))
        if entry is None:continue
        buff=entry['definition']['nWear_buff_id']
        if str(buff)in data['wear_buffs']:
            refs.setdefault(str(buff),[]).append(title)
    return {key:sorted(value)for key,value in sorted(refs.items())}


def expired_profile(profile, expired):
    ids={title for title,_ in expired}
    return any(ids.intersection(titles)for field in('_title_wear_buffs','_title_primary_refs')
               for titles in profile.get(field,{}).values())


def sources(refs):
    data=resources()
    if data['wear_buff_policy']!=POLICY:raise ValueError('佩戴称号Buff规则与已批准本地规则不符')
    result=[]
    for buff in refs:
        fields=data['wear_buffs'][buff]['fields'];fight=[0]*169
        for command in fields['PersistFunc']['commands']:
            if command['mCondition']:raise ValueError('佩戴称号Buff条件未恢复')
            for action in command['mAction']:
                name,operation,value=(p['mValue']for p in action['mParams'])
                if action['mName']!='ModifyProperty'or operation!='Add'or name not in('CritRate','CritMultiple'):
                    raise ValueError('佩戴称号Buff属性操作未恢复')
                # 原属性枚举41/43对应缓存wire39/41，缓存率单位为0.001。
                index={'CritRate':39,'CritMultiple':41}[name]
                fight[index]+=Decimal(value)/Decimal('0.001')
        result.append(dict(source_key='title_wear_buff:'+buff,primary=[0]*6,fight=fight))
    return result


# 用户于2026-12-05批准离线规则V1：持有生效、组内最高、独立组相加且不增加评分。
PRIMARY_POLICY='local-owned-title-primary-not-affect-rating-v1'
PRIMARY_FIELDS=('id','primary','primary_cache','fight','powers','_rating_basis','_ratings','_ratings_policy')


def primary_references(state, now):
    data=resources();refs={}
    inactive={title for title,_ in expired(state,now)}
    from gift_offline_title_effect_rules import resources as scope49_resources
    scope49=scope49_resources()
    scope49_titles={int(entry['title']['nTitle_id']):entry['title']
                    for entry in scope49['items'].values()}
    for key in state.achievements.get('titles',{}):
        title=int(key)
        if title in inactive:continue
        entry=data['titles'].get(key)
        definition=(entry['definition'] if entry is not None else scope49_titles.get(title))
        if definition is None:continue
        skill=str(definition['nSpell_id'])
        if skill in data['primary_skills'] or skill in data['mixed_primary_skills']:
            refs.setdefault(skill,[]).append(title)
        elif skill!='0' and any(str(item['title']['nSpell_id'])==skill
                               for item in scope49['items'].values()):
            refs.setdefault(skill,[]).append(title)
    return {key:sorted(value)for key,value in sorted(refs.items())}


def expired_primary_profile(profile, expired):
    ids={title for title,_ in expired}
    return any(ids.intersection(titles)for titles in profile.get('_title_primary_refs',{}).values())


def _primary_projection(profile, refs):
    data=resources()
    if data['primary_skill_policy']['policy']!=PRIMARY_POLICY:
        raise ValueError('持有称号五维提案规则不符')
    if data['mixed_primary_skill_policy']['policy']!='local-owned-title-mixed-primary-not-affect-rating-v1':
        raise ValueError('持有称号混合属性本地规则不符')
    groups={}
    from gift_offline_title_effect_rules import resources as scope49_resources
    scope49=scope49_resources()
    scope49_titles={int(entry['title']['nTitle_id']):entry['title']
                    for entry in scope49['items'].values()}
    scope49_skills={key:value['compact']for key,value in scope49['skills'].items()}
    skills=data['primary_skills']|data['mixed_primary_skills']|scope49_skills
    prime_names=('LiDao','GenGu','YuanQi','ShenFa','DongCha','RenJin')
    rate_wires={'HitRate':37,'EvadeRate':38,'CritRate':39,'RisistCritRate':40}
    for sid,titles in refs.items():
        skill=skills[sid];identity=skill['identity']
        if str(identity['m_nSkillID'])!=sid or not titles or titles!=sorted(set(titles)):
            raise ValueError('持有称号技能引用不符')
        def title_spell(title):
            entry=data['titles'].get(str(title))
            if entry is not None:return entry['definition']['nSpell_id']
            definition=scope49_titles.get(title)
            if definition is None:raise ValueError('持有称号原技能定义缺失')
            return definition['nSpell_id']
        if any(title_spell(title)!=identity['m_nSkillID']for title in titles):
            raise ValueError('持有称号原技能归属不符')
        group=str(identity['m_nLevelGroup']);rank=identity['m_nLevel']
        ship_operations=[]
        if sid in data['primary_skills']:
            rate=skill['rate']
            operations=[['ModifyPrimePropertyNotAffectZhanli',[name,'Mul',rate]]
                        for name in('DongCha','ShenFa','LiDao','YuanQi','GenGu')]
            if skill['functions']!={'OnLearnFunc':[dict(conditions=[],operations=operations)]}:
                raise ValueError('持有称号原五维操作未完整恢复')
            row=dict(skill_id=identity['m_nSkillID'],rank=rank,rate=rate)
        else:
            frame,=skill['functions']['OnLearnFunc']
            if set(skill['functions'])!={'OnLearnFunc'} or frame['conditions']:
                raise ValueError('持有称号混合属性存在额外原回调或条件')
            flat=[Decimal(0)]*6;rates=[Decimal(0)]*5;fight=[Decimal(0)]*169
            for command,(name,operation,value) in frame['operations']:
                value=Decimal(value)
                if command=='ModifyPrimePropertyNotAffectZhanli' and name in prime_names:
                    index=prime_names.index(name)
                    if operation=='Add':flat[index]+=value
                    elif operation=='Mul' and index<5:rates[index]+=value
                    else:raise ValueError('持有称号原六维操作未恢复')
                elif command=='ModifyPropertyNotAffectZhanli' and operation=='Add' and name in rate_wires:
                    fight[rate_wires[name]]+=value/Decimal('0.001')
                elif command=='ModifyProperty' and operation=='Add' and name in ('CannonDmgToShipAdd','ShipDmgDec'):
                    ship_operations.append(dict(skill_id=identity['m_nSkillID'],command=command,
                                                arguments=[name,operation,str(value)]))
                else:raise ValueError('持有称号原战斗属性操作未恢复')
            if len(set(rates))!=1:raise ValueError('持有称号五维比例不一致')
            row=dict(skill_id=identity['m_nSkillID'],rank=rank,rate=str(rates[0]),
                     primary_add=[str(v)for v in flat],fight_add=[str(v)for v in fight],
                     ship_operations=ship_operations)
        if group not in groups or rank>groups[group]['rank']:groups[group]=row
    groups={key:groups[key]for key in sorted(groups)}
    rate=sum((Decimal(row['rate'])for row in groups.values()),Decimal(0))
    flat=[Decimal(0)]*6;fight=[Decimal(0)]*169
    for row in groups.values():
        if 'primary_add'in row:
            flat=[v+Decimal(add)for v,add in zip(flat,row['primary_add'],strict=True)]
            fight=[v+Decimal(add)for v,add in zip(fight,row['fight_add'],strict=True)]
    delta=[int(flat[i])+int(Decimal(profile['primary'][i])*rate)for i in range(5)]+[int(flat[5])]
    from native_growth_profile import apply_sources
    result=apply_sources(profile,[dict(primary=delta,fight=fight)])
    ship_operations=[operation for row in groups.values()for operation in row.get('ship_operations',())]
    return result,groups,str(rate),delta,ship_operations

def project_primary(profile, refs):
    if '_title_primary'in profile:
        raise ValueError('持有称号五维须从未含本族加成的新鲜底档投影')
    if not refs:return profile
    if profile.get('_growth_composed')is not True:
        raise ValueError('持有称号五维须使用完整新鲜养成投影')
    result,groups,rate,delta,ship_operations=_primary_projection(profile,refs)
    result['_title_primary_refs']=copy.deepcopy(refs)
    result['_title_primary']=dict(policy=PRIMARY_POLICY,refs=copy.deepcopy(refs),groups=groups,
        sum_rate=rate,delta=delta,ship_operations=ship_operations,
        before={key:copy.deepcopy(profile[key])for key in PRIMARY_FIELDS})
    if ship_operations:result['_title_ship_operations']=copy.deepcopy(ship_operations)
    return result


def primary_base(profile):
    proof=profile['_title_primary']
    if proof['policy']!=PRIMARY_POLICY or proof['refs']!=profile['_title_primary_refs']:
        raise ValueError('持有称号五维投影凭据或引用已变化')
    before=proof['before']
    result,groups,rate,delta,ship_operations=_primary_projection(before,proof['refs'])
    if (proof['groups']!=groups or proof['sum_rate']!=rate or proof['delta']!=delta
            or proof['ship_operations']!=ship_operations
            or profile.get('_title_ship_operations',[])!=ship_operations
            or any(profile[key]!=result[key]for key in PRIMARY_FIELDS)
            or profile['primary_cache'][6:]!=before['primary_cache'][6:]
            or any(profile[key]!=before[key]for key in('_rating_basis','_ratings','_ratings_policy'))):
        raise ValueError('持有称号五维前后投影、派生或评分字段已变化')
    return copy.deepcopy(before)
