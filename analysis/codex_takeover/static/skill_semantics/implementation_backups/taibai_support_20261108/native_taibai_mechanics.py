"""Unwired Taibai description mechanics: pure scene-local proposals only.

No packets, code patches, native reads, files, timer threads or new child cast
permissions. Existing owners retain motion, base damage and immutable quotes.
All unsourced quantities below are explicitly declared LOCAL_RULES. Missing
target/control/phase facts never silently count as true. Renderer actions are
requests for the existing authenticated owner, not assertions they occurred.
"""
from __future__ import annotations

import copy
import math
from native_career_mechanic_state import Draft, NAMESPACE, profile_fingerprint
from native_career_incoming_sources import finish as finish_causal_sources

CAREER = 1
TIANFENG=16101001;WUHEN=16102001;CANGLONG=16103001;YUNTAI=16105001
FEIYAN=16106001;FENGLEI=16107001;HUIFENG=16108001;POXUE=16109001
YULUO=16113001;YANXIA=16111001;YANHUI=16112001;PASSIVE=16115001;XP=16400000
ROOTS=frozenset((TIANFENG,WUHEN,CANGLONG,YUNTAI,FEIYAN,FENGLEI,HUIFENG,
                 POXUE,YULUO,YANXIA,YANHUI,PASSIVE,XP))
POINTS={HUIFENG:(16108100,16108200,16108300),YULUO:(16113100,16113200,16113300),
        FENGLEI:(16107100,16107200,16107300),CANGLONG:(16103100,16103200,16103300),
        YANHUI:(16112100,16112200,16112300),WUHEN:(16122100,16122200,16122300)}
LOCAL_RULES=dict(
    counter_radius_cm=500, generic_control_seconds=.8, knockdown_seconds=2,
    empowered_cast_lease_seconds=15, fenglei_stack_seconds=30,
    fenglei_30_stack_damage_multiplier=3, fenglei_elite_heal_percent=10,
    fenglei_elite_xp=50, yanhui_qisha_speed_percent=30,
    yanhui_qisha_speed_seconds=3, yanhui_qisha_threat_percent=-50,
    yuluo_pojun_armor_seconds=2, yuluo_pojun_per_extra_player_damage=.1,
    canglong_return_delay=.8, empowered_fenglei_hold_multiplier=.5)


def _fact(d,name):
    value=d.context.get(name)
    if type(value)is not bool:
        d.action('requires_fact',fact=name,effect='not_granted')
        return None
    return value


def _count(d,name,*,minimum=0):
    value=d.context.get(name)
    if type(value)is not int or value<minimum:
        d.action('requires_fact',fact=name,effect='not_granted')
        return None
    return value


def _target(d):
    value=d.context.get('target')
    return value if type(value)is int and 0<value<2**64 else None


def _cast_key(d,root=None):
    c=d.context
    skill=d.root if root is None else root
    if skill==TIANFENG and c.get('manual_combo_key')is not None:
        key=c['manual_combo_key']
        if type(key)is not str or not key.startswith(str(skill)+':manual:')or len(key)>128:
            raise ValueError('Invalid owned manual metadata key')
        return key
    combo=c.get('combo_id')
    if skill in(TIANFENG,YUNTAI)and combo is not None:
        if type(combo)not in(int,str)or not 1<=len(str(combo))<=128:
            raise ValueError('Invalid authenticated Taibai combo identity')
        # The actual combo owner may bind several input flows to one captured
        # sequence. Never infer this identity merely from close timestamps.
        return f'{skill}:combo:{combo}:{c.get("generation",0)}'
    return f'{skill}:{c.get("flow",0)}:{c.get("generation",0)}'


def _request_key(d):
    return f'{d.root}:{d.context.get("flow",0)}:{d.context.get("generation",0)}'


def _sword(d):
    current,maximum=d.pair(9)
    if maximum!=5:raise ValueError('Taibai requires original Jianyi power9 maximum5')
    return current,maximum


def _gain_sword(d,value=1):
    _sword(d);return d.change(9,value)


def _metadata(d):
    status=d.status('cast:'+_cast_key(d))
    return status or {}


def _save_cast(d,**values):
    old=_metadata(d);old.pop('until',None);old.pop('source',None);old.update(values)
    d.set_status('cast:'+_cast_key(d),LOCAL_RULES['empowered_cast_lease_seconds'],**old)


def _cc(d,kind,seconds,**values):
    target=_target(d)
    if target is None:
        d.action('requires_fact',fact='target',effect=kind+'_not_granted');return
    d.action('control_request',target=target,control=kind,seconds=seconds,
             immunity_and_boss_check_required=True,**values)


def _scalar_multiplier(d,gid,multiplier):
    """Do not multiply a selected source already projected on this leaf."""
    groups=d.context.get('phase_scalar_groups')
    if groups is not None:
        if type(groups)not in(list,tuple,set)or any(type(v)is not int for v in groups):
            raise ValueError('Invalid owned phase scalar provenance')
        if gid in groups:
            d.handled.add('delegated_scalar:'+str(gid));return
        d.modify('damage_multiplier',multiplier,operation='multiply');return
    phase=d.context.get('phase');composed=d.profile.get('_career_enhancement')
    if type(phase)is not int or not isinstance(composed,dict):
        d.action('requires_fact',fact='phase_scalar_groups',effect='selected_damage_not_double_applied',group=gid);return
    plans=[p for p in composed.get('plans',())if p['skill_id']==phase]
    if any(o.get('group_id')==gid and o['field']in(4,5,6)for p in plans for o in p['scalar_operations']):
        d.handled.add('delegated_scalar:'+str(gid));return
    d.modify('damage_multiplier',multiplier,operation='multiply')


def _longzhu(d,root):
    enabled=d.context.get('longzhu_roots',())
    if type(enabled)not in(list,tuple,set)or any(type(s)is not int for s in enabled):
        raise ValueError('Invalid authenticated Longzhu roots')
    return root in enabled


def _original_gcd_request(d,physical_id):
    from native_knack_semantics import resources
    data=resources();definition=data['catalog']['definitions'][str(physical_id)]
    row=data['tails'][str(physical_id)]
    d.action('global_cooldown_request',groups=copy.deepcopy(row['gcd_groups']),
             lengths_ms=copy.deepcopy(row['gcd_lengths']),factors=copy.deepcopy(row['gcd_factors']),
             operation=definition['type'],source_physical_id=physical_id,
             original_group_consumer_required=True)


def _init(event,profile,state,context):
    d=Draft(event,profile,state,context)
    fingerprint=profile_fingerprint(profile)
    if (d.own.get('scope')!=list(d.scope)or d.own.get('profile')!=fingerprint):
        had=bool(d.own['statuses']or d.own['counters'])
        d.own.clear();d.own.update(statuses={},once=[],counters={},scope=list(d.scope),profile=fingerprint)
        d.duplicate=False
        if had:d.action('clear_career_transients',career=CAREER,reason='scope_or_profile_changed')
    return d


def _cast(d):
    root=d.root
    if root in(TIANFENG,FEIYAN,FENGLEI,POXUE)and _target(d)is None:
        raise ValueError('Original Taibai skill requires selected target')
    if root==WUHEN:
        again=d.status('wuhen_recast')
        if again:
            if _fact(d,'controlled')is not False:
                raise ValueError('Wuhen Wuqu recast cannot remove suppression')
            d.remove_status('wuhen_recast')
            d.action('cast_admission_override',skill=WUHEN,recast=True,
                     ignore_own_cooldown=True,preserve_initial_cooldown=True,max_extra_uses=1)
        else:
            # A new initial cast still has to pass the existing real CD guard;
            # merely calling this proposal never grants a cooldown bypass.
            if d.selected(16122100):d.set_status('wuhen_recast',15,remaining=1)
            d.action('cleanse_control_request',kinds=['suppression'],skill=WUHEN)
        d.set_status('wuhen',3,counter_radius_cm=LOCAL_RULES['counter_radius_cm'])
        d.action('counter_window',seconds=3,radius_cm=LOCAL_RULES['counter_radius_cm'],
                 counter_mode='owned_hostile_incoming_hit',local_radius=True)
        d.handled.add('wuhen_counter_and_recast');return
    if root==YANXIA:
        for sid in sorted(ROOTS-{YANXIA,PASSIVE}):
            if sid in d.profile['skills']:d.cooldown(sid,reset=True)
        # Power3 is Dingli, not an invented Neixi alias. Renderer must use its
        # separately proved original Neixi field; no MP/HP/XP is substituted.
        d.action('resource_restore',resource='neixi',amount=240,
                 native_mapping_required=True,maximum_clamp_required=True)
        d.handled.add('yanxia_all_other_cd_and_neixi240');return
    if root==YANHUI:
        old,_=_sword(d);keep=min(old,1)if d.selected(16112100)else 0
        d.change(9,keep-old)
        d.action('cleanse_control_request',kinds=['suppression','airborne','dingli_broken'],skill=YANHUI)
        d.action('delegate_motion',skill=YANHUI,direction='backward',source='existing_original_motion_owner')
        if d.selected(16112200):
            d.action('threat_modify_request',percent=LOCAL_RULES['yanhui_qisha_threat_percent'],scope='nearby_enemies',local_quantity=True)
            d.action('movement_speed_request',percent=LOCAL_RULES['yanhui_qisha_speed_percent'],
                     seconds=LOCAL_RULES['yanhui_qisha_speed_seconds'],local_quantity=True)
        if d.selected(16112300)and _fact(d,'controlled')is False:d.cooldown(YANHUI,delta_ms=-20000)
        d.handled.add('yanhui_loss_control_and_forms');return
    if root in(TIANFENG,FEIYAN,FENGLEI,POXUE):
        active=d.status('wuhen')
        # The additional named empowerment is only accepted as an explicit
        # owner fact, never inferred from a costume/skill-name or unknown Buff.
        jiandang=d.context.get('jiandang_jiuxiao')is True and root==TIANFENG
        if active or jiandang:
            d.remove_status('wuhen')
            d.action('end_counter_window',cause_skill=root)
            _save_cast(d,empowered=True)
    if root==FEIYAN:
        sword,_=_sword(d)
        if sword<1:raise ValueError('Feiyan requires at least one Jianyi')
        d.spend(9,sword);count=(0,2,3,4,6,11)[sword]
        special=bool(_metadata(d).get('empowered'))and d.selected(16122300)
        _save_cast(d,sword_spent=sword,hit_limit=count*(2 if special else 1),
                   feiyan_special=special,target_attempts={})
        d.cooldown(FEIYAN,delta_ms=-sword*1000)
        d.action('sequence_request',skill=FEIYAN,hits=count*(2 if special else 1),
                 aoe=bool(_metadata(d).get('empowered')),original_phase_permission_required=True)
        if special:d.action('control_immunity_request',until_sequence_end=True,cast_key=_cast_key(d))
        d.handled.add('feiyan_sword_count_and_empower')
    elif root==FENGLEI:
        again=d.status('fenglei_recast')
        if again:
            d.remove_status('fenglei_recast');_save_cast(d,recast=True)
            d.action('cast_admission_override',skill=FENGLEI,recast=True,
                     ignore_own_cooldown=True,preserve_initial_cooldown=True,max_extra_uses=1)
        if d.selected(16107200):
            stacks=d.status('jianshi')
            if stacks and stacks.get('layers',0)>=30:
                d.remove_status('jianshi');_save_cast(d,jianshi_empowered=True)
        _gain_sword(d)
        extra=0
        if _metadata(d).get('empowered'):
            extra+=500
            d.action('action_hold_multiplier_request',multiplier=LOCAL_RULES['empowered_fenglei_hold_multiplier'],
                     skill=FENGLEI,local_quantity=True,does_not_bypass_gcd=True)
        wind=d.status('canglong_fenglei')
        if wind:extra+=500
        if d.selected(16107100):
            # Original distanceMax+200 is already available in Knack tail
            # composition. Delegate that exact range, do not add it twice.
            d.action('delegate_range',group=16107100,source='selected_original_tail_distanceMax')
        if extra:d.action('range_add_request',skill=FENGLEI,centimeters=extra)
        d.handled.add('fenglei_cast_sword_and_range')
    elif root==POXUE:
        if _metadata(d).get('empowered'):
            cur,maximum=_sword(d);d.change(9,maximum-cur)
        d.handled.add('poxue_empower_fill')
    elif root==HUIFENG:
        _gain_sword(d)
        if d.selected(16108100):d.action('delegate_effect',feature='huifeng_wuqu_cast_cd',source='original_selected_scalar_and_tail')
        if _longzhu(d,HUIFENG):d.action('defense_add_request',external=410,internal=410,seconds=6)
        d.handled.add('huifeng_cast_sword')
    elif root==YULUO:
        _gain_sword(d)
        if d.selected(16113100):
            d.action('delegate_effect',feature='yuluo_wuqu_earlier_second',source='original_gcd_operands_and_phase_owner')
            _original_gcd_request(d,16113100)
        d.handled.add('yuluo_cast_sword')
    elif root==CANGLONG:
        d.action('delegate_motion',skill=CANGLONG,source='existing_original_motion_owner')
        if d.selected(16103100):
            d.action('motion_distance_add_request',centimeters=300,local_scheduling_only=False)
            _original_gcd_request(d,16103100)
        if d.selected(16103300):
            d.action('behavior_request',behavior=161030,strike_type=1,source_physical_id=16103301)
            position=d.context.get('position')
            if(type(position)not in(list,tuple)or len(position)!=4
               or any(type(v)not in(int,float)or not math.isfinite(v)or abs(v)>=2**31 for v in position)
               or type(position[3])is not int or not 0<=position[3]<=255):
                d.action('requires_fact',fact='position',effect='canglong_return_not_granted')
            else:d.set_status('canglong_return',LOCAL_RULES['canglong_return_delay'],position=list(position))
        d.handled.add('canglong_motion_forms')
    elif root==TIANFENG:
        d.action('delegate_sequence',skill=TIANFENG,original_children=[16101101,16101201,16101301,16101401,16101501])
    elif root==YUNTAI:
        d.action('delegate_sequence',skill=YUNTAI,original_children=[16105101,16105201,16105301])
    elif root==XP:
        d.action('delegate_effect',feature='xp_cost_and_authored_area_sequence',source='existing_entry_and_kill_resource_owner')


def _before_damage(d):
    root=d.root;meta=_metadata(d)
    # Passive is only projected into temporary combat statistics, never saved
    # fight arrays or compounded every tick/profile refresh.
    if PASSIVE in d.profile.get('skills',()):
        sword,_=_sword(d)
        d.action('combat_stat_modifier',external_attack_multiplier=1+.02*sword,
                 exact_component_only=True,passive_skill=PASSIVE)
        d.modify('crit_add',.01*sword)
    if root==TIANFENG and meta.get('empowered'):
        factor=4 if d.selected(16122200)and _fact(d,'target_is_boss')is True else 2
        d.modify('damage_multiplier',factor,operation='multiply')
        ordinal=d.context.get('ordinal')
        if type(ordinal)is int and 1<=ordinal<=5 and d.once('tianfeng_cast_cd:'+_cast_key(d)+':'+str(ordinal)):
            d.cooldown(FEIYAN,delta_ms=-2500 if ordinal==5 else-1000)
    elif root==FEIYAN:
        if not meta or 'hit_limit'not in meta:
            d.action('requires_fact',fact='committed_feiyan_cast',effect='no_guessed_hit_grant');return
        ordinal=d.context.get('ordinal')
        if type(ordinal)is not int or not 1<=ordinal<=meta['hit_limit']:
            raise ValueError('Feiyan phase outside committed hit budget')
        target=_target(d)
        if target is None:raise ValueError('Feiyan damage requires owned target')
        counts=copy.deepcopy(meta.get('target_attempts',{}));seen=counts.get(str(target),0)
        if seen>0:d.modify('damage_multiplier',.1 if meta.get('feiyan_special')else .25,operation='multiply')
        counts[str(target)]=seen+1;_save_cast(d,target_attempts=counts)
    elif root==FENGLEI:
        if meta.get('jianshi_empowered'):d.modify('damage_multiplier',LOCAL_RULES['fenglei_30_stack_damage_multiplier'],operation='multiply')
        hp=d.context.get('target_powers',{}).get(0)
        if(type(hp)in(list,tuple)and len(hp)==2 and all(type(v)is int for v in hp)and 0<hp[0]<=hp[1]):
            execute=hp[0]*5<=hp[1]
        else:
            execute=None;d.action('requires_fact',fact='target_powers.0',effect='drinking_not_assumed')
        if execute:
            owner=d.context.get('effect_owners',{}).get('drinking')
            if owner=='taibai':
                d.modify('damage_multiplier',2,operation='multiply');d.modify('crit_add',1)
                _save_cast(d,drinking=True)
            elif owner=='existing':d.handled.add('delegated_drinking')
            else:d.action('requires_fact',fact='effect_owners.drinking',effect='avoid_duplicate_drinking')
    elif root==CANGLONG and d.selected(16103300):_scalar_multiplier(d,16103300,3)
    elif root==HUIFENG and d.selected(16108200):d.modify('damage_multiplier',2,operation='multiply')
    elif root==YULUO:
        ordinal=d.context.get('ordinal')
        if ordinal==2:
            count=_count(d,'target_count')
            if d.selected(16113300)or count==1:d.modify('damage_multiplier',1.5,operation='multiply')
            if d.status('canglong_yuluo'):d.modify('damage_multiplier',1.5,operation='multiply')
            if d.selected(16113200):_scalar_multiplier(d,16113200,1.35)
            if d.selected(16113300):
                players=_count(d,'target_player_count')
                if players is not None and players>1:
                    d.modify('damage_multiplier',1+LOCAL_RULES['yuluo_pojun_per_extra_player_damage']*(players-1),operation='multiply')
        elif type(ordinal)is not int:d.action('requires_fact',fact='ordinal',effect='yuluo_second_stage_not_assumed')


def _hit(d):
    if(d.root==TIANFENG and d.context.get('ordinal')==5
       and d.context.get('sequence_complete')is True
       and d.once('tianfeng_complete:'+_cast_key(d))):_gain_sword(d)
    if d.context.get('hit')is not True:return
    damage=d.context.get('damage')
    if type(damage)not in(int,float)or not math.isfinite(damage)or damage<0:return
    root=d.root;ordinal=d.context.get('ordinal');meta=_metadata(d)
    if root==TIANFENG:
        if type(ordinal)is int and 1<=ordinal<=5:
            _cc(d,'airborne'if ordinal==5 else'suppression',LOCAL_RULES['generic_control_seconds'])
            if ordinal==5 and d.once('tianfeng_complete:'+_cast_key(d)):_gain_sword(d)
        else:d.action('requires_fact',fact='ordinal1..5',effect='no_combo_completion_grant')
    elif root==YUNTAI:
        if type(ordinal)is int and 1<=ordinal<=3:
            if d.once('yuntai_cd:'+_cast_key(d)+':'+str(ordinal)):
                d.cooldown(HUIFENG,delta_ms=-2000 if ordinal==3 else-1000)
            if ordinal==3 and d.once('yuntai_final:'+_cast_key(d)):_gain_sword(d)
        else:d.action('requires_fact',fact='ordinal1..3',effect='no_combo_completion_grant')
    elif root==CANGLONG:
        d.set_status('canglong_fenglei',3,range_add_cm=500)
        d.set_status('canglong_yuluo',1,damage_multiplier=1.5)
        if d.selected(16103100)and d.once('canglong_cd:'+_cast_key(d)):d.cooldown(CANGLONG,delta_ms=-2000)
        if d.selected(16103200)and _fact(d,'target_is_player')is False:d.cooldown(FENGLEI,reset=True)
        if _longzhu(d,CANGLONG):d.action('movement_speed_request',percent=50,seconds=5)
        if d.context.get('last_phase')is True:
            back=d.remove_status('canglong_return')
            if back:d.action('return_to_cast_origin',position=back['position'],terrain_validation_required=True)
    elif root==FENGLEI:
        if meta.get('empowered'):_cc(d,'suppression',2)
        if d.selected(16107100):
            broken=_fact(d,'target_broken')
            if broken is True:_cc(d,'knockdown',LOCAL_RULES['knockdown_seconds'])
        if d.selected(16107200)and _fact(d,'target_superarmor')is True and not meta.get('recast'):
            d.set_status('fenglei_recast',7,remaining=1)
        killed=d.context.get('killed')
        drinking=meta.get('drinking')or d.context.get('drinking_triggered')is True
        if drinking:
            if (killed is True and _fact(d,'target_is_elite')is True
                and d.once('fenglei_elite_kill:'+_cast_key(d)+':'+str(_target(d)))):
                d.heal(LOCAL_RULES['fenglei_elite_heal_percent'])
                if 4 in d.powers:d.change(4,LOCAL_RULES['fenglei_elite_xp'])
                else:d.action('requires_fact',fact='powers.4',effect='xp_not_fabricated')
                d.cooldown(FENGLEI,reset=True)
            if d.selected(16107300)and d.once('fenglei_pojun_execute:'+_cast_key(d)):
                cur,maximum=_sword(d);d.change(9,maximum-cur)
                d.cooldown(WUHEN,reset=True);d.cooldown(YANHUI,reset=True)
                d.action('area_damage_request',source='same_authorized_fenglei_leaf',quote_each_owned_target=True,
                         radius_cm=LOCAL_RULES['counter_radius_cm'],local_radius=True)
    elif root==HUIFENG:
        if d.selected(16108200)and _fact(d,'target_knocked_down')is True:_cc(d,'knockdown',LOCAL_RULES['knockdown_seconds'])
        if d.selected(16108300)and d.once('huifeng_target_cd:'+_cast_key(d)):
            count=_count(d,'target_count')
            if count is not None:d.cooldown(FEIYAN,delta_ms=-min(5,count)*1000)
    elif root==POXUE:
        if meta.get('empowered'):_cc(d,'seal_move_and_skills',4)
        else:
            d.action('target_status_request',target=_target(d),movement_speed_percent=-30,
                     seconds=3,disable_qinggong=True,disable_control_output=True)
        if _fact(d,'target_is_player')is True:
            d.action('target_stat_modifier',target=_target(d),external_defense_multiplier=.9,seconds=15)
    elif root==YULUO:
        if ordinal==2 and d.selected(16113100)and _count(d,'target_count')==1 and d.once('yuluo_wuqu_sword:'+_cast_key(d)):_gain_sword(d)
        if ordinal==1 and d.selected(16113300):
            players=_count(d,'target_player_count')
            if players is not None and players>1:d.action('superarmor_request',seconds=LOCAL_RULES['yuluo_pojun_armor_seconds'],local_quantity=True)
        if _longzhu(d,YULUO):d.action('target_stat_modifier',target=_target(d),hit_rate_add=-.15,seconds=4)
    elif root==FEIYAN and d.context.get('last_phase')is True:
        if _longzhu(d,FEIYAN):d.action('dingli_damage_request',target=_target(d),amount=12)
        d.remove_status('cast:'+_cast_key(d));d.action('end_sequence_control_immunity',cast_key=_cast_key(d))
    # Ji anshi is earned only by a confirmed non-player hit. No unknown target
    # type becomes a free stack, and each actual target event is deduplicated.
    if d.selected(16107200)and d.context.get('target_is_player')is False:
        stacks=d.status('jianshi')
        if root==FENGLEI or stacks:
            d.set_status('jianshi',LOCAL_RULES['fenglei_stack_seconds'],layers=min(30,(stacks or{}).get('layers',0)+1))


def _incoming(d):
    if not d.status('wuhen'):return
    distance=d.context.get('attack_distance');hit=d.context.get('hit');damage=d.context.get('damage')
    if type(distance)not in(int,float)or not math.isfinite(distance)or distance<0:
        d.action('requires_fact',fact='attack_distance',effect='counter_not_assumed');return
    if hit is not True or type(damage)not in(int,float)or not math.isfinite(damage)or damage<0:return
    if damage==0 and d.context.get('attack_has_control')is not True:return
    if distance>LOCAL_RULES['counter_radius_cm']:return
    if _target(d)is None:
        d.action('requires_fact',fact='attacker_target',effect='counter_not_granted');return
    if _fact(d,'counterable')is not True:return
    d.action('cancel_incoming_damage',cause_skill=WUHEN,amount=damage,local_radius=True)
    if d.context.get('attack_has_control')is True:d.action('cancel_incoming_control',cause_skill=WUHEN)
    d.action('counter_skill_request',cause_skill=WUHEN,attacker=_target(d),
             no_extra_damage_guessed=True,original_permission_required=True)
    _gain_sword(d);d.handled.add('wuhen_counter_hit_and_sword')


def evaluate(event,profile,state,context):
    if profile.get('id')!=CAREER:return None
    if event not in('cast','hit','incoming','tick','before_damage','reset'):return None
    if event in('cast','hit','before_damage')and context.get('root')not in ROOTS:return None
    if event=='cast'and context.get('root')not in profile.get('skills',()):
        raise ValueError('Taibai mechanic requires current learned root')
    if event=='cast'and context.get('root')==PASSIVE:
        raise ValueError('Taibai passive is not an active cast')
    before=copy.deepcopy(state.get(NAMESPACE,{}).get(str(CAREER),{}))
    d=_init(event,profile,state,context)
    if d.duplicate:return finish_causal_sources(d)
    if event in('cast','hit','incoming','before_damage')and d.original.get(0,(1,1))[0]==0:
        if event=='cast':raise ValueError('Dead Taibai cannot cast')
        return None
    if event=='cast'and not d.once('authenticated_cast:'+_request_key(d)):
        # Client retransmissions never become another paid cast merely by
        # changing the optional human-readable event label or selected target.
        d.duplicate=True
        return finish_causal_sources(d)
    if event=='reset':
        d.own['statuses'].clear();d.own['counters'].clear();d.own['once'].clear()
        d.action('clear_career_transients',career=CAREER,reason='explicit_reset')
    elif event=='cast':_cast(d)
    elif event=='before_damage':_before_damage(d)
    elif event=='hit':_hit(d)
    elif event=='incoming':_incoming(d)
    elif event=='tick':
        for name,value in before.get('statuses',{}).items():
            if d.now<value.get('until',0):continue
            if (name=='canglong_return'and before.get('scope')==list(d.scope)
                and before.get('profile')==profile_fingerprint(profile)):
                d.action('return_to_cast_origin',position=value['position'],terrain_validation_required=True,local_delay=True)
            if name=='wuhen':d.action('end_counter_window',cause_skill=WUHEN)
            if name.startswith('cast:'+str(FEIYAN)+':')and value.get('feiyan_special'):
                d.action('end_sequence_control_immunity',cast_key=name[len('cast:'):])
    return finish_causal_sources(d)
