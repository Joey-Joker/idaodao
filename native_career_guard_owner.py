"""LOCAL current-description posture on the original paid Entry lifetime.

This is server simulation, not an observed native charging/guard bit. Durations
retain the reviewed candidates (Huajian0.8s/Xueyi3s). The existing NPC formula
owns block absorption; it is never applied a second time after that quote.
"""
import copy
from native_career_mechanic_state import profile_fingerprint

POLICY='LOCAL current paid Entry guard;existing NPC attack has no penetration adapter'
GUARDS={9:(20012001,'huajian'),10:(11131001,'guard'),11:(11141032,'guard')}
LIYUAN_POLICY='LOCAL current description: committed four-second Liyuan array ends with shield trigger/knockup;not recovered original EOT'


def admission(owner,e,context):
    out=copy.deepcopy(context);spec=GUARDS.get(e.profile['id'])
    if not spec or out.get('root')!=spec[0]:return out
    from native_shenbing_dabei import defense_disabled
    if defense_disabled(owner.c,out['position']):raise ValueError('天地交征阵法内防御招式失效')
    key=(spec[0],out['flow']);cast=owner.casts.get(key)
    if(not cast or cast.get('charged')or cast['request']['spell_id']!=key[0]
       or cast['request']['request_flow']!=key[1]or key[0]not in e.profile['skills']):
        raise ValueError('Actual uncharged current guard Entry required')
    out['guard_owner_verified'if e.profile['id']in(10,11)else'huajian_charge_owner_verified']=True
    out.setdefault('fact_origins',{})['guard_admission']=POLICY
    return out


def active(owner,e,context=None):
    if e.profile.get('_description_semantics_enabled')is not True:return False
    spec=GUARDS.get(e.profile['id'])
    if not spec:return False
    from native_shenbing_dabei import defense_disabled
    if context and 'position' in context and defense_disabled(owner.c,context['position']):return False
    from native_career_event_read import values
    state,now,scope=values(e,context or{})
    status=(state or{}).get('career_semantics',{}).get(str(e.profile['id']),{}).get('statuses',{}).get(spec[1])
    if not status or now>=status['until']:return False
    try:root,generation,flow=map(int,status['cast_key'].split(':'))
    except(ValueError,KeyError):return False
    cast=owner.casts.get((root,flow))
    return bool(root==spec[0]and generation==e.generation and cast and cast.get('charged')is True
        and cast.get('entry_controller')==id(e)and cast.get('entry_generation')==generation
        and cast['created']<=now)


def liyuan_active(owner,e,context):
    if e.profile['id']!=0 or e.profile.get('_description_semantics_enabled')is not True:return False
    from native_career_event_read import values
    state,now,entry_scope=values(e,context)
    own=(state or{}).get('career_semantics',{}).get('0',{})
    area=own.get('statuses',{}).get('liyuan_area');scope=tuple(context['scope'])
    if(not area or now>=area['until']or entry_scope!=scope or tuple(own.get('scope',()))!=scope
       or own.get('profile_sha')!=profile_fingerprint(e.profile)or area.get('source')!=18106001
       or 18106001 not in e.profile['skills']):return False
    key=area.get('cast_key')
    if key is None:return False
    root,generation,flow=map(int,key.split(':'));cast=owner.casts.get((root,flow))
    if(not cast or root!=18106001 or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
       or cast.get('entry_generation')!=generation or cast['created']>now):return False
    source=cast['entry_scope']
    return (source['actor'],source['map_id'],source['scene'],source['instance'])==scope


def incoming(owner,e,context,*,quote=None):
    out=copy.deepcopy(context)
    if e.profile.get('_description_semantics_enabled')is not True:return out
    from native_shendao_fusion import facts as tianya_facts
    out=tianya_facts(owner,e,out)
    from native_yihua_description_source import incoming as yihua_incoming
    out=yihua_incoming(owner,e,out)
    from native_wanxiang_description_source import incoming as wanxiang_incoming
    out=wanxiang_incoming(owner,e,out)
    from native_xueyi_description_source import incoming as xueyi_incoming
    out=xueyi_incoming(owner,e,out)
    # Existing local NPC attack rules have no penetration implementation.
    # Keep this missing-parameter default explicit rather than call it native.
    for key in('pierces_immunity','pierces_control_immunity'):
        out.setdefault(key,False)
        out.setdefault('fact_origins',{}).setdefault(key,POLICY)
    if e.profile['id']==0:
        out['liyuan_guard_owned_active']=liyuan_active(owner,e,out)
        out.setdefault('fact_origins',{})['liyuan_guard_owned_active']=LIYUAN_POLICY
    if active(owner,e,out):
        out['huajian_guard_owned_active'if e.profile['id']==9 else'guard_owned_active']=True
        out.setdefault('fact_origins',{})['owned_guard']=POLICY
        if e.profile['id']==11 and quote is not None:
            out['legacy_block_applied']=any(h.get('hit')is True and h.get('blocked')is True for h in quote['hits'])
    return out


def modifiers(owner,e,context,values):
    out=dict(values)
    if e.profile['id']in(10,11)and active(owner,e,context):
        from native_career_mechanic_state import selected_knack
        npc_only=e.profile['id']==11 and selected_knack(e.profile,11241038)
        out['block_chance_override']=0. if npc_only and context['attacker_is_player'] else 1.
    return out
