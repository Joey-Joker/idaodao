"""内伤离线规则：每层降低5%内攻，最多5层，刷新10秒。

动愈移除本来源负面租约，将实际减少的平均内攻转为5秒固定内攻增益。
沿用技能事务与属性租约；不使用未捕获的Buff ID，不制造玩家攻击入口。
"""
import copy
from native_career_target_registry import selected
from native_player_combat_skills import TANGMEN_XINGYU,TANGMEN_XINGYU_FIRST,check_xingyu_segment

POLICY='LOCAL approved internal injury:5% internal attack/layer,max5,10s;Shouzhong reverses actual mean loss for5s'
CAP=5
DURATION=10


def xingyu_coattack(state,generation,flow,now):
    from native_tangmen_followups import own,cast_key
    key='coattack:'+cast_key(TANGMEN_XINGYU,generation,flow)
    lease=own(state).get('statuses',{}).get(key)
    if lease is not None and now<lease['until']:
        return key,lease['actor'],lease['until']


def apply_player_xingyu(source,context,state,at):
    relation=source.relation;snapshot=relation.source_snapshot
    request=relation.service._reservation(relation).request
    facts=request.payload['source']['facts']
    segment=facts['input_segment']
    check_xingyu_segment(source.skill,segment)
    if (relation.duel is None or snapshot.profile['id']!=4
        or (facts['root'],facts['phase'],facts['flow'],facts['generation'],facts['ordinal'],facts['target'])
        !=(TANGMEN_XINGYU,source.skill,relation.flow,snapshot.generation,segment,relation.target.actor)):
        raise ValueError('星雨飞花需要已付款的唐门真人主击')
    if source.skill!=TANGMEN_XINGYU_FIRST:return
    coattack=xingyu_coattack(snapshot.state,snapshot.generation,relation.flow,facts['now'])
    if coattack!=facts['xingyu_coattack']:
        raise ValueError('星雨飞花合击与原施放租约不符')
    if coattack is None or not context['hit']:return
    actor=relation.target.actor;attacker=relation.source.actor
    leases=state.setdefault('status',{}).setdefault('career_effect_leases',{})
    key=f'{actor}:{TANGMEN_XINGYU}:internal_injury'
    old=leases.get(key)
    layers=min(CAP,old['layers']+1)if old is not None and at<old['until']else 1
    leases[key]=dict(target=actor,until=at+DURATION,source=TANGMEN_XINGYU,source_actor=attacker,
        scope=context['scope'],generation=None,kind='internal_injury',layers=layers,
        modifiers={'internal_attack_multiplier':1-.05*layers},policy=POLICY)


def materialize(e,a,context,registry,leases):
    if(e.profile['id']!=4 or a['source_root']not in(14101001,14103001)
       or a['source_actor']!=e.actor or a['original_buff_id']is not None):
        raise ValueError('Actual Tangmen internal injury source required')
    layers=a['layers']
    if type(layers)is not int or not 1<=layers<=CAP:raise ValueError('Internal injury layer count outside local contract')
    target=selected(registry,a['target'])
    key=f'{target.actor}:{a["source_root"]}:internal_injury'
    leases[key]=dict(target=target.actor,until=context['now']+DURATION,source=a['source_root'],source_actor=e.actor,
                     scope=tuple(context['scope']),generation=target.generation,kind='internal_injury',layers=layers,
                     modifiers={'internal_attack_multiplier':1-.05*layers},policy=POLICY)
    return target


def current(e,state,context):
    return {key:row for key,row in(state or{}).get('status',{}).get('career_effect_leases',{}).items()
            if row.get('kind')=='internal_injury'and row.get('policy')==POLICY
            and row['target']==e.actor and tuple(row['scope'])==tuple(context['scope'])
            and context['now']<row['until']}


def facts(e,context):
    if e.profile.get('_description_semantics_enabled')is not True:return context
    career=e.profile['id']
    if career!=4 and (career!=0 or context['root']!=18109501):return context
    out=copy.deepcopy(context)
    if career==4:
        out.update(explicit_local_injury_cap=CAP,explicit_local_injury_seconds=DURATION)
    else:
        rows=current(e,e.state,context);amount=0
        if rows:
            from native_career_effects import modify_combatant
            from native_dungeon_damage import player_from_profile
            value=player_from_profile(e.profile,e.actor,position=context['position'])
            injured=modify_combatant(e,value)
            clean=copy.copy(e);clean.state=copy.deepcopy(e.state)
            for key in rows:clean.state['status']['career_effect_leases'].pop(key)
            restored=modify_combatant(clean,value)
            amount=(sum(restored.stats.internal_attack)-sum(injured.stats.internal_attack))/2
        out.update(internal_injury_present=bool(rows),internal_injury_lease_keys=sorted(rows),
                   internal_injury_attack_delta=amount)
        out.setdefault('fact_origins',{})['internal_injury']=POLICY
    return out


def reverse(e,a,state,context,leases):
    if e.profile['id']!=0 or a['source_root']!=18109501 or a['target']!=e.actor:
        raise ValueError('Actual Shouzhong reversal required')
    expected=sorted(current(e,state,context))
    if not expected or a['leases']!=expected:raise ValueError('Internal injury source leases changed')
    for key in expected:leases.pop(key)


def derived_modifiers(e,context,values):
    if e.profile['id']!=0:return values
    injury=(e.state or{}).get('career_semantics',{}).get('0',{}).get('statuses',{}).get('reversed_injury')
    if not injury or context['now']>=injury['until']:return values
    return dict(values,internal_attack_add=values.get('internal_attack_add',0)+injury['amount'])
