"""流风逐雨：真实队伍跟随来源；未知治疗系数采用已授权LOCAL规则。"""
import copy,math
from native_career_mechanic_state import profile_fingerprint

QISHA=12121201;POJUN=12121204;ROOTS=frozenset((QISHA,POJUN));FOLLOW='liufeng_follow'
LOCAL_RULES=dict(qisha_heal_percent=2,pojun_heal_percent=5,qisha_radius_cm=600,
    follow_tether_cm=3000,follow_stop_cm=150,hot_refresh_seconds=10)
POLICY=('LOCAL 流风逐雨沿原18m友方选择，持续跟随同队同图同实例同层目标，30m离线跟随界；'
    '七杀每秒按各目标最大HP2%治疗600cm队友，破军每秒目标和本人最大HP5%，同一人不重复；'
    '两者原文每秒支付2香意，保留治疗姿态每秒恢复1；迟到不补历史次数；'
    '清心只刷新本人已付费仍有效的同目标10秒来源；跟随使用原行为与四点地形，停在150cm，'
    '跟随期间服务端拒绝自主4路径，允许C位置报告；原客户端跟随曲线/实际到达尚未验收')

def selected_root(profile):
    f=profile.get('_fusion',{})
    return f.get('target')if f.get('effective_serial')and f.get('target')in ROOTS and f['target']in profile['skills']else None

def current(state):return(state or{}).get('career_semantics',{}).get('7',{}).get('counters',{}).get(FOLLOW)

def stopping(e,root):
    return bool(e and e.profile['id']==7 and root in ROOTS and selected_root(e.profile)==root
        and current(e.state)and current(e.state)['root']==root)

def facts(owner,e,context):
    if e.profile['id']!=7 or selected_root(e.profile)not in ROOTS:return context
    from native_career_event_read import values
    state,now,_=values(e,context)
    out=copy.deepcopy(context);follow=current(state);actor=follow['target']if follow else context.get('target')
    target=next((p for p in context.get('trusted_party',())if p['actor']==actor and p['alive']),None)
    if follow and target and(target['generation']!=follow['target_generation']
        or target.get('lease_token')!=follow.get('target_lease')):target=None
    if follow and active(owner,e,context)is None:target=None
    if target and target['distance_cm']>3000:target=None
    out['liufeng_target']=copy.deepcopy(target)
    controls=(state or{}).get('status',{}).get('career_controls',{}).get(str(e.actor))
    from native_player_combat_control import POLICY as player_control_policy,controlled as player_controlled
    local_control=(player_controlled(e,state=state,scope=tuple(context['scope']),now=now)
        if controls and controls.get('policy')==player_control_policy else bool(controls and now<controls['until']
        and tuple(controls['scope'])==tuple(context['scope'])))
    out['liufeng_controlled']=e.controlled(e.actor,context=context)or local_control
    return out

def _stop(d):
    old=d.own['counters'].pop(FOLLOW,None)
    if old:d.action('liufeng_armor',source_root=old['root'],active=False)

def _refresh_hot(d,actor,generation):
    tag='hot:'+str(actor);hot=d.status(tag)
    if hot and hot['target_generation']==generation:
        hot.update(until=d.now+10.001,end_at=d.now+10);d.own['statuses'][tag]=hot

def cast(d,healing):
    old=d.own['counters'].get(FOLLOW)
    if old:
        _stop(d)
        if d.root in ROOTS:return True
    if d.root not in ROOTS:return False
    if selected_root(d.profile)!=d.root or not healing:raise ValueError('Liufeng requires selected fusion and healing stance')
    if d.context.get('liufeng_controlled')is True:raise ValueError('Liufeng cannot start while controlled')
    target=d.context.get('liufeng_target')
    if target is None or target['distance_cm']>1800:raise ValueError('Liufeng requires actual living same-party target within18m')
    d.own['counters'][FOLLOW]=dict(root=d.root,target=target['actor'],target_generation=target['generation'],
        target_lease=target.get('lease_token'),target_scope=target.get('peer_scope',target['scope']),
        flow=d.context['flow'],generation=d.context['generation'],scope=list(d.scope),profile=profile_fingerprint(d.profile),
        created=d.now,next_tick=d.now+1,number=0,policy=POLICY)
    _refresh_hot(d,target['actor'],target['generation'])
    if d.root==POJUN:
        _refresh_hot(d,d.actor,d.context['actor_generation']);d.action('liufeng_armor',active=True)
    return True

def tick(d,healing):
    follow=d.own['counters'].get(FOLLOW)
    if not follow:return
    target=d.context.get('liufeng_target')
    if not healing or target is None or d.context.get('liufeng_controlled')is True:
        _stop(d);return
    if follow['root']==POJUN:d.action('liufeng_armor',source_root=POJUN,active=True)
    if d.now<follow['next_tick']:return
    if d.pair(9)[0]<2:_stop(d);return
    d.spend(9,2);follow.update(next_tick=d.now+1,number=follow['number']+1)
    from native_tianxiang_mechanics import _party,_heal,_self
    if follow['root']==QISHA:targets=_party(d,radius_cm=600)
    else:targets=[target]if target['actor']==d.actor else[target,_self(d)]
    for p in targets:_heal(d,follow['root'],p,2 if follow['root']==QISHA else 5)
    _refresh_hot(d,target['actor'],target['generation'])
    if follow['root']==POJUN:_refresh_hot(d,d.actor,d.context['actor_generation'])

def effect(e,a,state,c):
    if a['kind']!='liufeng_armor':return None
    if e.profile['id']!=7 or a['source_root']not in ROOTS:raise ValueError('Actual Liufeng armor source required')
    leases=state['status']['career_effect_leases'];key='liufeng:armor'
    if a['active']:
        follow=current(state)
        if not follow or follow['root']!=POJUN:raise ValueError('Actual following Pojun required')
        leases[key]=dict(target=e.actor,source=POJUN,scope=tuple(c['scope']),until=c['now']+1.25,
            modifiers={'immune_control':1},kind='superarmor',policy=POLICY)
    else:leases.pop(key,None)
    return dict(kind=a['kind'],source_root=a['source_root'],active=a['active'])

def adapt(e,plan,context):
    if e.profile['id']!=7 or plan['spell']not in ROOTS:return plan
    out=copy.deepcopy(plan)
    if len(out['stages'])!=1 or out['stages'][0]['skill']!=plan['spell']:raise ValueError('Actual Liufeng root phase required')
    out['stages'][0].update(hold=0,delay=0,career_minimum_gap=0)
    return out

def validate_target(owner,e,context):
    target=context.get('liufeng_target')
    if target is None:return
    from native_tianxiang_team_source import facts as team_facts
    actual=team_facts(owner,e,dict(context,now=e.clock(),trusted_party=[p for p in context['trusted_party']if p['actor']==e.actor]))
    fresh=facts(owner,e,actual).get('liufeng_target')
    if fresh!=target:raise ValueError('Liufeng actual party target changed before Store')

def validate_cast(owner,e,context):
    if e.profile['id']!=7 or context['root']not in ROOTS or current(e.state):return
    validate_target(owner,e,context)

def active(owner,e,context):
    if e.profile['id']!=7 or e.profile.get('_description_semantics_enabled')is not True:return None
    from native_career_event_read import values
    state,_,scope=values(e,context)
    follow=current(state)
    if(not follow or scope!=tuple(context['scope'])or follow['profile']!=profile_fingerprint(e.profile)
        or tuple(follow['scope'])!=scope or selected_root(e.profile)!=follow['root']):return None
    from native_tianxiang_team_source import friend_target,_paid
    if not _paid(owner,e,dict(source=follow),e.scope):return None
    target=friend_target(owner,e,follow['root'],follow['target'],None)
    if not target or not target['alive']or target['generation']!=follow['target_generation']:return None
    if math.dist(target['position'][:3],context['position'][:3])>3000:return None
    return follow

def interruption_due(e):
    if e.profile['id']!=7 or not current(e.state):return False
    from native_career_tick_owner import _owner,_snapshot
    owner=_owner(e)
    if owner is None:return False
    context=_snapshot(owner,e)
    if active(owner,e,context)is None:return True
    control=e.state.get('status',{}).get('career_controls',{}).get(str(e.actor))
    from native_player_combat_control import POLICY as player_control_policy,controlled as player_controlled
    if control and control.get('policy')==player_control_policy:
        return e.controlled(e.actor)or player_controlled(e,state=e.state,scope=e.scope,now=e.clock())
    return e.controlled(e.actor)or bool(control and tuple(control['scope'])==e.scope and e.clock()<control['until'])

def publish(owner,e,value):
    follow=active(owner,e,dict(value,now=e.clock()))
    if follow:
        value['sources'].append(dict(root=follow['root'],key=f'{follow["root"]}:{follow["generation"]}:{follow["flow"]}',
            position=value['position'],radius=3000,created=follow['created'],until=e.clock()+1,
            target=follow['target'],target_generation=follow['target_generation'],target_lease=follow['target_lease'],policy=POLICY))
    return value

def damage_sources(owner,e,context):
    from native_career_team_effects import _sources
    team=getattr(owner.c,'team',None)
    if team is None:return ()
    return tuple(s for root in ROOTS for s in _sources(owner,e,context,root)
        if s['target']==e.actor and s['target_generation']==id(e)and s['target_lease']==team.lease.token)

def damage_values(owner,e,facts,values):
    own=active(owner,e,facts);peers=damage_sources(owner,e,facts)
    facts['liufeng_damage_sources']=peers
    if facts.get('target_is_player')is not True:return values
    out=dict(values)
    if own and own['root']==QISHA or any(s['root']==QISHA for s in peers):out['damage_multiplier']=0
    elif own and own['root']==POJUN and own['target']==e.actor or any(s['root']==POJUN for s in peers):out['damage_multiplier']=out.get('damage_multiplier',1)*1.05
    return out

def validate_damage(owner,e,facts):
    promised=facts.get('liufeng_damage_sources')
    if promised is not None and damage_sources(owner,e,dict(facts,now=e.clock()))!=promised:
        raise ValueError('Liufeng following damage source changed before Store')

def common_plan(e,plan):
    if e.profile['id']!=7 or not current(plan['state']):return plan
    out=copy.deepcopy(plan);out['state']['career_semantics']['7']['counters'].pop(FOLLOW)
    out['state']['status'].get('career_effect_leases',{}).pop('liufeng:armor',None)
    return out
