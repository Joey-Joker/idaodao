"""逐攻击话本事务的精确类型派发，复用职业原有Store和奖励流。"""
import copy
import native_dungeon_juezhi_combat as juezhi
import native_dungeon_azhu_combat as azhu
import native_dungeon_jiuchi_combat as jiuchi
import native_dungeon_conglongyu_combat as conglongyu
import native_dungeon_sisters_combat as sisters
import native_dungeon_heloumingyue_combat as heloumingyue

COMBAT_TYPES=(juezhi.Combat,jiuchi.Combat,conglongyu.Combat,sisters.Combat,heloumingyue.Combat,azhu.Combat)


def _module(t):
    if type(t)is juezhi.Transition:return juezhi
    if type(t)is azhu.Transition:return azhu
    if type(t)is jiuchi.Transition:return jiuchi
    if type(t)is conglongyu.Transition:return conglongyu
    if type(t)is sisters.Transition:return sisters
    if type(t)is heloumingyue.Transition:return heloumingyue
    raise ValueError('未知话本攻击事务类型')


def begin(owner,draft):
    current=juezhi.begin(owner,draft)
    if current is None:current=jiuchi.begin(owner,draft)
    if current is None:current=conglongyu.begin(owner,draft)
    if current is None:current=sisters.begin(owner,draft)
    if current is None:current=heloumingyue.begin(owner,draft)
    return current if current is not None else azhu.begin(owner,draft)


def advance(combat,draft,receipt,plans,rng):
    if type(combat)is jiuchi.Combat:return combat.advance(draft,receipt)
    if type(combat)not in(juezhi.Combat,conglongyu.Combat,sisters.Combat,heloumingyue.Combat,azhu.Combat):raise ValueError('未知话本攻击暂存类型')
    # 同一真实范围批次可连续命中同目标；只合并已连续验证的HP/DP报价。
    merged={}
    for plan in plans:
        actor=plan['target']
        if actor in merged:
            prior=merged[actor]
            if(tuple(prior['new_hp'])!=tuple(plan['expected_hp'])
               or tuple(prior['new_dingli'])!=tuple(plan['expected_dingli'])):
                raise ValueError('同批真实话本报价HP/DP不连续')
            prior.update(new_hp=copy.deepcopy(plan['new_hp']),new_dingli=copy.deepcopy(plan['new_dingli']),killed=plan['killed'],
                         hp_only=prior.get('hp_only',False)and plan.get('hp_only',False))
            for total,pool in (('damage','hp'),('dingli_damage','dingli')):
                if total in prior or total in plan:
                    prior[total]=prior['expected_'+pool][0]-prior['new_'+pool][0]
            if 'incoming_damage' in plan:
                prior['incoming_damage']=min(2**31-1,prior.get('incoming_damage',0)+plan['incoming_damage'])
            if 'dingli_broken' in prior or 'dingli_broken' in plan:
                prior['dingli_broken']=prior['expected_dingli'][0]>0 and prior['new_dingli'][0]==0
            for flag in ('incoming_complete','non_damaging'):
                if flag in plan:prior[flag]=prior.get(flag,True)and plan[flag]
            if 'hits' in plan:prior.setdefault('hits',[]).extend(copy.deepcopy(plan['hits']))
            if 'feedback' in plan:
                if 'feedback' in prior:
                    prior['feedback']['event37'].extend(copy.deepcopy(plan['feedback']['event37']))
                else:prior['feedback']=copy.deepcopy(plan['feedback'])
            if 'feedback' in prior:
                feedback=prior['feedback'];powers=feedback['power_sync']['powers']
                powers[0]=prior['new_hp']
                if 3 in powers:powers[3]=prior['new_dingli']
                feedback['unit_dead_actor']=actor if prior['killed'] else None
        else:merged[actor]=copy.deepcopy(plan)
    return combat.advance(draft,receipt,list(merged.values()),rng)


def validate(t,draft,*,after_store=False):
    if t is not None:return _module(t).validate(t,draft,after_store=after_store)


def installed(t):
    return []if t is None else _module(t).installed(t)


def finish_targets(t):
    return _module(t).finish_targets(t)if type(t)in(juezhi.Transition,conglongyu.Transition,sisters.Transition,heloumingyue.Transition,azhu.Transition)else []


def finish_incoming(owner,t,draft):
    from native_dungeon_azhu import Azhu
    from native_dungeon_conglongyu import Conglongyu
    from native_dungeon_sisters import Sisters
    from native_dungeon_heloumingyue import Heloumingyue
    mechanic=getattr(owner,'document_mechanics',None)
    module=azhu if type(mechanic)is Azhu else heloumingyue if type(mechanic)is Heloumingyue else sisters if type(mechanic)is Sisters else conglongyu if type(mechanic)is Conglongyu else jiuchi
    return module.finish_incoming(owner,t,draft)


def healed_hp(action,actor,hp):
    return jiuchi.healed_hp(action,actor,hp)if type(action.jiuchi)is jiuchi.Transition else False


def final_quoted_hp(action,actor):
    if action.jiuchi is None:return tuple(action.after_store_state.travel['instance']['hp'][str(actor)])
    return _module(action.jiuchi).final_quoted_hp(action,actor)


def retired_hp(action,draft):
    t=action.jiuchi
    if type(t)is juezhi.Transition:
        juezhi.validate(t,draft,after_store=draft is action.owner.store.state)
        return {int(a):tuple(hp)for a,hp in t.payload['hp'].items()if hp[0]==0}
    if type(t)not in(conglongyu.Transition,sisters.Transition,heloumingyue.Transition):return {}
    _module(t).validate(t,draft,after_store=draft is action.owner.store.state)
    return {a:tuple(t.payload['hp'][str(a)])for a in t.payload['retired']}


action_group=jiuchi.action_group
