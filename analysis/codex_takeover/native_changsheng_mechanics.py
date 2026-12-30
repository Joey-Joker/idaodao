"""Pure ChangSheng current-description proposals, not a native authority.

Common source charge2700ms, Buff260002 speed+100 and saved puppet callback
operands are exact evidence. Missing server values are named LOCAL_RULES.
The owning writer must validate scope/issued phases, commit once then install.
No actual Store, process, hidden child grant, timer thread or I/O lives here.
"""
from __future__ import annotations
import copy
import math
import struct
from native_career_mechanic_state import Draft,NAMESPACE,profile_fingerprint
from native_career_incoming_sources import finish as finish_causal_sources
CAREER=12
BASIC=11150001;FIVE=11150101;RUSH=11150301;BURST=11150401;RIGHT=11150702
ESCAPE=11150901;GUARD=11151301;BLOOD=11151401;CORE=11151101;HIGH=11151601
SUPPORT=11151801;XP=11151901;SHADOW=11152001;PASSIVE=11152104
ROOTS=frozenset((BASIC,FIVE,RUSH,BURST,RIGHT,ESCAPE,GUARD,BLOOD,CORE,HIGH,SUPPORT,XP,SHADOW,PASSIVE,11150405,11150411))
POINTS={BURST:(11312300,11312200,11312100),RIGHT:(11313300,11313200,11313100),
 ESCAPE:(11315300,11315200,11315100),BLOOD:(11311300,11311200,11311100),
 CORE:(11316300,11316200,11316100),HIGH:(11314300,11314200,11314100)}
LOCAL_RULES=dict(fengling_base_seconds=5,fengling_seconds_each_fengyi=.15,space_field_seconds=3,
 space_field_radius_cm=500,followup_seconds=3,guard_radius_cm=500,guard_retreat_seconds=1,
 control_seconds=1,evade_seconds=.8,evade_damage_multiplier=.1,threat_reduction_percent=50,
 core_wuqu_cd_reduction_ms_per_point_above60=125,multiple_player_fengyi_per_extra=5,
 multiple_player_fengyi_cap=25,high_pojun_each_extra_player_damage=.1,high_pojun_damage_cap=1.5,
 high_pojun_each_extra_player_cd_ms=1000,high_pojun_cd_cap_ms=5000,
 elite_execute_heal_percent=10,elite_execute_xp=50,
 fengling_five_damage=1.5,fengling_five_dingli=1.5,fengling_high_damage=1.5,
 fengling_high_dingli=1.5,fengling_high_final_knockup_seconds=1,
 fengling_blood_damage=1.25,fengling_blood_dingli=1.25,
 fengling_support_damage=2,fengling_support_dingli=1.5,fengling_xp_damage=1.25,
 fengling_rush_range_add=300,fengling_right_range_add=300,fengling_high_range_add=500,
 wujin_damage_multiplier=2,missing_high_stage_count=4,missing_high_total_rush_multiplier=4,
 missing_right_second_coefficient_root=RIGHT,missing_qiwu_coefficient_root=RUSH,
 missing_guard_counter_coefficient_root=RUSH,po_branch_fengling_final=True)

def _key(d):return f'{d.root}:{d.context.get("flow",0)}:{d.context.get("generation",0)}'
def _meta(d):return d.status('cast:'+_key(d))or{}
def _save(d,**kw):
    old=_meta(d);old.pop('until',None);old.pop('source',None);old.update(kw);d.set_status('cast:'+_key(d),30,**old)
def _fact(d,key):
    v=d.context.get(key)
    if type(v)is not bool:d.action('requires_fact',fact=key,effect='not_granted');return None
    return v
def _count(d,key):
    v=d.context.get(key)
    if type(v)is not int or not 0<=v<=10000:d.action('requires_fact',fact=key,effect='not_granted');return None
    return v
def _target(d):
    v=d.context.get('target');return v if type(v)is int and 0<v<2**64 else None
def _position(value):
    if type(value)not in(tuple,list)or len(value)not in(3,4)or any(type(x)not in(int,float)or not math.isfinite(x)for x in value):
        raise ValueError('Fresh physical ChangSheng position required')
    return list(value)
def _control(d,kind='suppression',seconds=None,*,area=False):
    t='nearby'if area else _target(d)
    if t is None:d.action('requires_fact',fact='target',effect='control_not_granted');return
    d.action('control',target=t,control=kind,seconds=LOCAL_RULES['control_seconds']if seconds is None else seconds,
             radius_cm=500 if area else 0,require_trusted_hostile=True,require_not_control_immune=True,
             immunity_and_boss_check_required=True)
def _immune(d,seconds,**kw):d.action('control_immunity',target=d.actor,seconds=seconds,**kw)
def _recast(d,skill,stage,**kw):
    d.action('allow_recast',skill=skill,preserve_initial_cooldown=True,do_not_start_root_cd=True,
             charge_again=False,max_extra_uses=1,**kw)
    d.action('entry_branch',stage=stage,original_source_root=skill,original_permission_required=True)
def _difference(d,feature,old):
    d.action('contract_source_difference',feature=feature,old_deco_semantics=old,
             policy='current_inventory_prose_precedes_old_tail',do_not_stack_old_effect=True)
def _claim(d):
    d.action('resource_owner_claim',pools=[9],suppress_duplicate_description_gains=True,
             suppress_duplicate_cost_extra=True,original_pool_snapshot_required=True)

def balanced_primary(values):
    """Original first five identical conversion columns; no second fight gain.

    Keep exact total/5 before native integer display truncation. Sixth Renjin
    stays unchanged. Fractional average is an offline representation policy.
    """
    if type(values)not in(tuple,list)or len(values)!=6 or any(type(v)is not int or not 0<=v<2**31 for v in values):raise ValueError('Six owned primary values required')
    total=sum(values[:5]);mean=total/5
    return [mean]*5+[values[5]]

def _balance(d):
    values=d.context.get('primary_attributes')
    if values is None:d.action('requires_fact',fact='primary_attributes',effect='no_guessed_primary_balance');return
    new=balanced_primary(values)
    if d.own['counters'].get('primary_balance_source')==list(values):return
    d.own['counters']['primary_balance_source']=list(values)
    d.action('primary_balance',target=d.actor,values=new,source_values=list(values),
             original_equal_conversion_columns=True,recompute_fight=False,
             native_integer_display_rounding='local_truncate_only_at_writer',preserve_unrounded_total_for_fight=True,
             do_not_write_source_primary=True,requires_source_primary_before_balance=True)

def _core_charge_ms(profile):
    r=next(r for r in profile['resources']['rows']if r['id']==CORE)
    value=struct.unpack('<f',struct.pack('<I',r['words'][23]))[0]
    if value!=2700:raise ValueError('Original ChangSheng2700ms charge changed')
    return 2700

def _activate(d,pending):
    start=pending['until'];seconds=pending['stance_seconds'];remaining=start+seconds-d.now
    d.change(9,-d.pair(9)[0])
    if remaining<=0:return
    d.set_status('fengling',remaining,started=start,zone_remaining=1,wujin_remaining=1)
    d.action('buff_lease_request',target=d.actor,buff_id=260002,milliseconds=int(remaining*1000),
             source='captured_original_fengling_marker',property_single_owner_required=True)
    d.action('stat_lease',target=d.actor,tag='fengling_sword_flight',modifiers={'speed_walk_add':100,'speed_back_add':100},
             seconds=remaining,suppress_duplicate_buff260002_property=True)
    _control(d,'airborne',area=True)
    for r in(FIVE,BURST):
        if r in d.profile['skills']:d.cooldown(r,delta_ms=-7000)
    d.action('cooldown_alias',root=FIVE,original_alias=11150201,delta_ms=-7000,apply_to_same_native_timer_once=True)
    if BURST in d.profile['skills']:d.action('cooldown_alias',root=BURST,original_alias=11150501,delta_ms=-7000,apply_to_same_native_timer_once=True)

def _refresh_stance(d,stance,**kw):
    old={k:v for k,v in stance.items()if k not in('until','source')};old.update(kw)
    d.set_status('fengling',stance['until']-d.now,**old)

def _active_sequence(d,key):
    q=d.context.get(key)
    if q is None:return None
    if(not isinstance(q,dict)or q.get('root')!=FIVE or q.get('owner_actor')!=d.actor
       or tuple(q.get('scope',()))!=d.scope or type(q.get('flow'))is not int or not 0<=q['flow']<65536
       or type(q.get('generation'))is not int or q['generation']<0
       or type(q.get('next_ordinal'))is not int or not 1<=q['next_ordinal']<=5
       or type(q.get('ends_at'))not in(int,float)or not math.isfinite(q['ends_at'])
       or not d.now<q['ends_at']<=d.now+30 or type(q.get('target'))is not int or q['target']<=0):
        raise ValueError('Original owned five-stage sequence token required')
    return copy.deepcopy(q)

def _shadow(d):
    p=_position(d.context.get('position'));old=d.status('shadow')
    if old is None:
        d.set_status('shadow',5,position=p,mode='idle',returns=1)
        d.action('shadow_place',position=p,seconds=5,original_actor_buff=260007,original_puppet_buff=260008,
                 actual_owned_puppet_required=True)
        return
    stored=_position(d.context.get('owned_shadow_position'))if old['mode']=='casting'else _position(old['position'])
    if math.dist(p[:3],stored[:3])>3000:raise ValueError('ChangSheng shadow beyond original3000cm')
    _recast(d,SHADOW,'shadow_return',override_exact_original_status_buff=260007,
            original_owned_shadow_receipt_required=True)
    q=d.context.get('active_sequence')
    active=(_active_sequence(d,'active_sequence')if isinstance(q,dict)and q.get('root')==FIVE else None)if old['mode']=='idle'else _active_sequence(d,'active_shadow_sequence')
    if old['mode']=='casting'and active is None:raise ValueError('Live owned shadow sequence required to retake')
    d.action('position_return',position=stored,original_source_root=SHADOW,max_distance_cm=3000,
             original_terrain_and_scope_check_required=True,low_air_allowed=True)
    if active and old['mode']=='idle':
        # The shadow replaces the original caster at currentp; the player
        # returns to stored origin. Do not restart the spent/part-complete root.
        d.set_status('shadow',active['ends_at']-d.now,position=p,mode='casting',returns=1,sequence=active)
        d.action('sequence_handoff',direction='player_to_owned_shadow',sequence=active,shadow_position=p,
                 preserve_remaining_budget=True,repeat_cost=False,repeat_root_cd=False,
                 original_cooperator='Puppet',original_range_max=6000,
                 original_group_cd={'group':74,'replace_ms':20000},native_puppet_owner_required=True)
    elif active and old['mode']=='casting':
        # A fresh owner's next ordinal must not move backwards or change the
        # sequence identity handed off by the earlier accepted transaction.
        original=old['sequence']
        if any(active[k]!=original[k]for k in('root','flow','generation','target'))or active['next_ordinal']<original['next_ordinal']:
            raise ValueError('Shadow sequence identity or progress changed')
        d.remove_status('shadow')
        d.action('sequence_handoff',direction='owned_shadow_to_player',sequence=active,
                 preserve_remaining_budget=True,repeat_cost=False,repeat_root_cd=False,native_puppet_owner_required=True)
        d.action('shadow_remove',reason='single_retake_consumed')
    else:
        d.remove_status('shadow');d.action('shadow_remove',reason='ordinary_return_consumed')

def _cast(d):
    r=d.root;_claim(d);stance=d.status('fengling');_save(d,fengling=bool(stance),accepted_at=d.now,branch='base')
    from native_changsheng_fusion import cast as fusion_cast
    fusion_cast(d)
    pending=d.status('core_pending')
    if pending and r!=CORE:
        d.remove_status('core_pending');d.action('end_sequence_control_immunity',reason='charge_interrupted',cause_skill=CORE)
    for tag,source in(('high_channel',HIGH),('burst_armor',BURST)):
        active=d.status(tag)
        if active and r!=source:d.remove_status(tag);d.action('end_sequence_control_immunity',reason=tag+'_interrupted',cause_skill=source)
    if r in(FIVE,BLOOD)and _target(d)is None:raise ValueError('Original ChangSheng skill requires selected target')
    if r==SHADOW:_shadow(d);return
    if r==CORE:
        if stance:
            if not stance.get('zone_remaining'):raise ValueError('ChangSheng space field already used this stance')
            _refresh_stance(d,stance,zone_remaining=0);_save(d,branch='space_field')
            _recast(d,CORE,'space_field')
            d.action('control',target='nearby',control='space_seal',seconds=min(LOCAL_RULES['space_field_seconds'],stance['until']-d.now),
                     radius_cm=LOCAL_RULES['space_field_radius_cm'],center_position=_position(d.context.get('position')),
                     deny_movement=True,deny_block=True,deny_ordinary_attack_skills=True,
                     escape_exceptions_required=True,require_trusted_hostile=True,immunity_and_boss_check_required=True)
        else:
            amount=d.pair(9)[0]
            duration=15 if d.selected(11316200)else LOCAL_RULES['fengling_base_seconds']+amount*LOCAL_RULES['fengling_seconds_each_fengyi']
            charge=_core_charge_ms(d.profile);d.set_status('core_pending',charge/1000,stance_seconds=duration,initial_fengyi=amount,cast_key=_key(d))
            d.modify('reading_time_ms',charge,operation='replace');_immune(d,charge/1000,cause_skill=CORE)
            d.action('clear_control',target=d.actor,kinds=['suppression'])
            if d.selected(11316300)and amount>60:
                d.cooldown(CORE,delta_ms=-min(5000,(amount-60)*LOCAL_RULES['core_wuqu_cd_reduction_ms_per_point_above60']))
            if d.selected(11316200):
                d.action('cooldown_policy',skill=CORE,length_ms=80000,source='current_base_not_old_qisha_minus30000')
                _difference(d,'core_qisha_fixed15_normal_npc30percent','old_cdminus30_fenglingNPC15_playersminus100_shadowonly')
        return
    if r==BASIC:
        if stance and stance.get('wujin_remaining'):
            _refresh_stance(d,stance,wujin_remaining=0);_save(d,branch='wujin')
            d.action('entry_branch',stage='wu_jinjie',original_source_root=BASIC,coefficient_leaf=11150004,
                     local_damage_multiplier=LOCAL_RULES['wujin_damage_multiplier'],missing_original11151202=True,
                     grant_hidden_permission=False)
        else:d.action('delegate_sequence',skill=BASIC,original_input_groups=[[11150002],[11150003],[11150004]])
    elif r==FIVE:
        d.action('delegate_sequence',skill=FIVE,original_input_groups=[[11150102],[11150103],[11150104],[11150105],[11150106]],
                 variant='nie_liujing'if stance else'jiuchong_linglong')
    elif r==RUSH:
        ready=d.status('qiwu')
        if ready:d.remove_status('qiwu');_save(d,branch='qiwu');_recast(d,RUSH,'qiwu')
    elif r==BURST:
        if d.selected(11312100):
            d.set_status('burst_armor',1.5,cast_key=_key(d));_immune(d,1.5,cause_skill=BURST,until_sequence_end=True)
    elif r==RIGHT:
        ready=d.status('right_second')
        if ready:d.remove_status('right_second');_save(d,branch='second');_recast(d,RIGHT,'right_second')
        else:d.set_status('right_second',LOCAL_RULES['followup_seconds'])
        d.action('entry_branch',stage='right_second_source'if ready else'right_first',original_source_root=RIGHT,
                 local_coefficient_root=RIGHT if ready else None,uncaptured_original11150703=bool(ready),original_permission_required=True)
    elif r==BLOOD:
        free=d.status('blood_from_escape');second=d.status('blood_second')
        if free:
            d.remove_status('blood_from_escape');_save(d,branch='escape_first')
            _recast(d,BLOOD,'blood_first_only')
            d.action('entry_branch',stage='select_original_leaf',original_leaf=11151402,original_source_root=BLOOD)
        elif second:
            d.remove_status('blood_second');_save(d,branch='second');_recast(d,BLOOD,'blood_second')
            d.action('entry_branch',stage='select_original_leaf',original_leaf=11151403,original_source_root=BLOOD)
        elif d.selected(11311200):
            d.cooldown(BLOOD,delta_ms=-6000)
        else:d.set_status('blood_second',LOCAL_RULES['followup_seconds'])
    elif r==ESCAPE:
        d.action('clear_control',target=d.actor,kinds=['suppression','airborne','root','stun'],low_air_allowed=True)
        d.action('delegate_motion',skill=ESCAPE,direction='backward',source='original_escape_path')
        d.set_status('blood_from_escape',3)
        if stance:
            d.action('clear_control',target=d.actor,remove_dingli_break=True)
            d.change(3,d.pair(3)[1]-d.pair(3)[0])
        if d.selected(11315300):
            _immune(d,2,cause_skill=ESCAPE)
            if not stance:d.change(9,15)
        if d.selected(11315200):d.action('threat_modifier',target='nearby',percent=-LOCAL_RULES['threat_reduction_percent'])
        if d.selected(11315100):d.set_status('evading',LOCAL_RULES['evade_seconds'])
    elif r==GUARD:
        counter=d.status('guard_counter');retreat=d.status('guard_retreat')
        if counter:
            d.remove_status('guard_counter');_save(d,branch='counter');_recast(d,GUARD,'guard_counter')
            d.actions[-1].update(local_fallback_coefficient_root=RUSH,radius_cm=500,
                                 require_fresh_owned_targets=True,grant_hidden_permission=False)
            _immune(d,1.5,cause_skill=GUARD)
        elif retreat:
            d.remove_status('guard');d.remove_status('guard_retreat');_save(d,branch='retreat')
            _recast(d,GUARD,'guard_retreat');d.change(9,10);_immune(d,1,cause_skill=GUARD)
            d.action('delegate_motion',skill=GUARD,direction='backward',source='current_guard_retreat_original_motion_owner')
            if stance:d.set_status('guard_counter',min(3,stance['until']-d.now))
        else:d.set_status('guard',3,flow=d.context.get('flow'),generation=d.context.get('generation'))
    elif r==HIGH:
        d.set_status('high_channel',2,cast_key=_key(d));_immune(d,2,cause_skill=HIGH,until_sequence_end=True)
        d.action('entry_branch',stage='high_four_hits',original_source_root=HIGH,
                 local_fallback_coefficient_root=RUSH,ticks=LOCAL_RULES['missing_high_stage_count'],
                 local_total_multiplier=LOCAL_RULES['missing_high_total_rush_multiplier'],
                 original_subrows_uncaptured=True,grant_hidden_permission=False)
    elif r==XP:d.action('delegate_effect',feature='original_xp500_cost_and_four_original_stages',source='EntryXP',do_not_charge_again=True)
    if stance:
        range_add={RUSH:300,RIGHT:300,BLOOD:700,HIGH:500,SUPPORT:200}.get(r)
        if range_add:
            owner=d.context.get('effect_owners',{}).get('fengling_range')
            if owner=='changsheng':d.action('range_add_request',skill=r,centimeters=range_add)
            elif owner=='existing':d.handled.add('delegated_original_fengling_range')
            else:d.action('requires_fact',fact='effect_owners.fengling_range',effect='avoid_duplicate_range')

def _boost(d):
    if not _meta(d).get('fengling'):return
    r=d.root;owner=d.context.get('effect_owners',{}).get('fengling_boost')
    vals={FIVE:(1.5,1.5),HIGH:(1.5,1.5),BLOOD:(1.25,1.25),SUPPORT:(2,1.5),XP:(1.25,1)}.get(r)
    if vals:
        if owner=='changsheng':
            d.modify('damage_multiplier',vals[0],operation='multiply');d.modify('dingli_multiplier',vals[1],operation='multiply')
        elif owner=='existing':d.handled.add('delegated_existing_fengling_boost')
        else:d.action('requires_fact',fact='effect_owners.fengling_boost',effect='no_duplicate_fengling_boost')

def _before_damage(d):
    r=d.root;_boost(d)
    from native_changsheng_fusion import before as fusion_before
    fusion_before(d)
    if r==BURST and _meta(d).get('fengling'):
        phase=d.context.get('phase');values={11150403:(500,200),11150404:(600,400)}.get(phase)
        if values:
            owner=d.context.get('effect_owners',{}).get('fengling_range')
            if owner=='changsheng':d.action('range_add_request',skill=phase,centimeters=values[0],select_wide_add=values[1],exact_original_precast=True)
            elif owner=='existing':d.handled.add('delegated_original_burst_phase_range')
            else:d.action('requires_fact',fact='effect_owners.fengling_range',effect='avoid_duplicate_burst_range')
    if d.selected(11316200)and not d.status('fengling')and _fact(d,'target_is_player')is False:d.modify('damage_multiplier',1.3,operation='multiply')
    if r==BLOOD:
        hp=d.context.get('target_powers',{}).get(0)
        if type(hp)in(tuple,list)and len(hp)==2 and all(type(x)is int for x in hp)and 0<hp[0]<=hp[1]and hp[0]*5<=hp[1]:
            owner=d.context.get('effect_owners',{}).get('drinking')
            if owner=='changsheng':d.modify('damage_multiplier',2,operation='multiply');d.modify('force_crit',1,operation='replace');_save(d,drinking=True)
            elif owner=='existing':d.handled.add('delegated_original_drinking')
            else:d.action('requires_fact',fact='effect_owners.drinking',effect='avoid_duplicate_drinking')
        elif hp is None:d.action('requires_fact',fact='target_powers.0',effect='drinking_not_assumed')
        if d.selected(11311200) and _fact(d,'target_is_player') is False:
            d.modify('damage_multiplier',3,operation='multiply')
    elif r==BURST and d.selected(11312200)and _fact(d,'target_is_player')is False:
        d.modify('damage_multiplier',2.7,operation='multiply')
    elif r==RIGHT:
        if d.selected(11313300):d.modify('dingli_multiplier',1.5,operation='multiply')
        if d.selected(11313200)and _fact(d,'target_is_player')is False:d.modify('damage_multiplier',1.5,operation='multiply')
    elif r==HIGH:
        if d.selected(11314200)and _fact(d,'target_is_player')is False:d.modify('damage_multiplier',2,operation='multiply')
        if d.selected(11314100):
            count=_count(d,'player_target_count')
            if count is not None and count>1:d.modify('damage_multiplier',min(1.5,1+.1*(count-1)),operation='multiply')
    elif (r==BASIC and d.selected(11316100) and d.context.get('phase')==11150004
          and d.context.get('changsheng_pojun_stage')=='apply'):
        count=_count(d,'player_target_count')
        if count is not None and count>1:
            d.modify('damage_multiplier',min(LOCAL_RULES['high_pojun_damage_cap'],
                1+LOCAL_RULES['high_pojun_each_extra_player_damage']*(count-1)),operation='multiply')
    if r==HIGH or r==GUARD and _meta(d).get('branch')=='counter'or r==RUSH and _meta(d).get('branch')=='qiwu':
        owner=d.context.get('effect_owners',{}).get('missing_damage')
        if owner=='changsheng':d.action('damage_source_override',coefficient_leaf=RUSH,multiplier=1,
            only_zero_authored_damage=True,local_rule=True,reason='uncaptured_server_attack_source')
        elif owner!='existing':d.action('requires_fact',fact='effect_owners.missing_damage',effect='no_fake_original_source')

def _stage(d):
    n=d.context.get('input_segment')
    if type(n)is int and 1<=n<=20:return n
    maps={BASIC:{11150002:1,11150003:2,11150004:3},FIVE:{11150102:1,11150103:2,11150104:3,11150105:4,11150106:5},
          BURST:{11150403:1,11150404:2},BLOOD:{11151402:1,11151403:2},XP:{11151902:1,11151903:2,11151904:3,11151905:4}}
    if d.root in maps:return maps[d.root].get(d.context.get('phase'))
    n=d.context.get('ordinal');return n if type(n)is int and 1<=n<=20 else None

def _multi_gain(d,tag):
    count=_count(d,'player_target_count')
    if count is None or count<2:return
    previous=_meta(d).get(tag,0)
    desired=min(LOCAL_RULES['multiple_player_fengyi_cap'],(count-1)*LOCAL_RULES['multiple_player_fengyi_per_extra'])
    if desired>previous:d.change(9,desired-previous);_save(d,**{tag:desired})

def _hit(d,state):
    r=d.root;meta=_meta(d)
    if(d.context.get('last_phase')is True and r in(HIGH,BURST)
       and not(r==HIGH and d.context.get('effect_owners',{}).get('changsheng_high_control')=='receiver')
       and not(r==BURST and d.context.get('changsheng_burst_armor_owner')=='receiver')):
        if d.remove_status('high_channel'if r==HIGH else'burst_armor'):d.action('end_sequence_control_immunity',cause_skill=r,reason='actual_final_even_miss')
    if d.context.get('hit')is not True and not(r==BASIC and d.context.get('actual_attack_landed')is True):return
    amount=d.context.get('damage')
    if type(amount)not in(int,float)or not math.isfinite(amount)or amount<0:return
    _claim(d);stage=_stage(d)
    from native_changsheng_fusion import hit as fusion_hit
    fusion_hit(d)
    gain={BASIC:2,FIVE:5,RUSH:5,BURST:1,RIGHT:2,BLOOD:1,HIGH:2,SUPPORT:2,XP:2}.get(r)
    combo=d.context.get('combo_id')
    if combo is not None and(type(combo)not in(int,str)or not 1<=len(str(combo))<=128):raise ValueError('Invalid owned ChangSheng combo')
    identity=f'{r}:combo:{combo}:{d.context.get("generation")}'if r in(BASIC,FIVE)and combo is not None else _key(d)
    if(gain and not meta.get('fengling')and not d.status('fengling')and stage is not None
       and not(r==RUSH and meta.get('branch')=='qiwu')and d.once('fengyi_gain:'+identity+':'+str(stage))):d.change(9,gain)
    if r==FIVE:_control(d)
    elif r==RUSH and meta.get('branch')!='qiwu':d.set_status('qiwu',LOCAL_RULES['followup_seconds'])
    elif r==BURST:
        if d.selected(11312300)and d.context.get('effect_owners',{}).get('burst_wuqu')!='receiver':
            airborne=_fact(d,'target_airborne');players=_count(d,'player_target_count')
            if airborne is True or(not meta.get('fengling')and players==1 and _fact(d,'target_is_player')is True):_control(d)
        if d.selected(11312100):_multi_gain(d,'burst_player_bonus')
    elif r==RIGHT:
        if meta.get('fengling'):
            if d.context.get('effect_owners',{}).get('changsheng_right_control')=='receiver':
                d.handled.add('delegated_fengling_right_control')
            else:_control(d,'airborne')
        if d.selected(11313100):_multi_gain(d,'right_player_bonus')
    elif r==BLOOD:
        if meta.get('fengling'):
            if d.context.get('effect_owners',{}).get('changsheng_blood_control')=='receiver':
                d.handled.add('delegated_fengling_blood_control')
            else:_control(d)
        second=stage==2 or meta.get('branch')=='second'
        if d.selected(11311200) and _fact(d,'target_is_player') is False and d.once('blood_qisha_gain:'+_key(d)):
            d.change(9,4)
        if d.selected(11311300) and second:
            if d.context.get('effect_owners',{}).get('changsheng_blood_disorder')=='receiver':
                d.handled.add('delegated_blood_wuqu_disorder')
            else:d.action('target_status_change',target=_target(d),status='true_qi_disorder',seconds=4,deny_qinggong=True)
        if d.selected(11311100)and d.context.get('killed')is True and _fact(d,'target_is_player')is True and d.once('po_player_kill:'+_key(d)+':'+str(_target(d))):d.change(9,50)
        if(meta.get('drinking')or d.context.get('drinking_triggered')is True)and d.context.get('killed')is True and _fact(d,'target_is_elite')is True and d.once('elite_execute:'+_key(d)+':'+str(_target(d))):
            d.heal(LOCAL_RULES['elite_execute_heal_percent']);d.change(4,LOCAL_RULES['elite_execute_xp']);d.cooldown(BLOOD,reset=True)
    elif r==HIGH:
        if d.context.get('effect_owners',{}).get('changsheng_high_control')=='receiver':
            d.handled.add('delegated_high_control')
        else:
            if(meta.get('fengling')and d.context.get('last_phase')is True
               and d.once('fengling_high_final_control:'+_key(d)+':'+str(_target(d)))):
                # 原文只声明控制增强；末段击飞1秒是LOCAL，不替换武曲额外压制。
                old=state.get('status',{}).get('career_controls',{}).get(str(_target(d)))
                stronger=(old and old['control']in('suppression','space_seal')and d.now<old['until']
                          and tuple(old['scope'])==d.scope and old['generation']==d.context.get('target_generation'))
                if not stronger:_control(d,'knockup',LOCAL_RULES['fengling_high_final_knockup_seconds'])
            if d.selected(11314300)and(not meta.get('fengling')or _fact(d,'target_broken')is True):_control(d)
        if d.selected(11314100):
            count=_count(d,'player_target_count')
            if count is not None and count>1:
                wanted=min(5000,(count-1)*1000);old=meta.get('high_cd_ms',0)
                if wanted>old:d.cooldown(HIGH,delta_ms=-(wanted-old));_save(d,high_cd_ms=wanted)
    if d.selected(11316100)and(r==CORE or r==BASIC and meta.get('branch')=='wujin'):_multi_gain(d,'core_pojun_bonus')

def _incoming(d):
    if d.status('evading'):d.modify('damage_multiplier',LOCAL_RULES['evade_damage_multiplier'],operation='multiply')
    guard=d.status('guard')
    if not guard:return
    distance=d.context.get('attack_distance');damage=d.context.get('damage')
    if(type(distance)not in(int,float)or not math.isfinite(distance)or distance<0):d.action('requires_fact',fact='attack_distance',effect='block_not_assumed');return
    if(distance>LOCAL_RULES['guard_radius_cm']or _fact(d,'counterable')is not True or d.context.get('hit')is not True or _target(d)is None):return
    if type(damage)not in(int,float)or not math.isfinite(damage)or damage<0:return
    if damage==0 and _fact(d,'attack_has_control')is not True:return
    d.action('cancel_incoming_damage',amount=damage,cause_skill=GUARD)
    if d.context.get('attack_has_control')is True:d.action('cancel_incoming_control',cause_skill=GUARD)
    if not d.status('fengling'):d.change(9,1)
    d.set_status('guard_retreat',min(LOCAL_RULES['guard_retreat_seconds'],guard['until']-d.now))

def _clock(d,upto,combat):
    previous=d.own['counters'].get('fengyi_clock')
    if previous and upto<previous['time']:raise ValueError('ChangSheng resource clock moved backwards')
    if PASSIVE in d.profile['skills']and type(combat)is bool and previous and previous['combat']is combat:
        whole=int(upto-previous['time'])
        if whole:d.change(9,whole if combat else -10*whole);d.own['counters']['fengyi_clock']=dict(time=previous['time']+whole,combat=combat)
    else:d.own['counters']['fengyi_clock']=dict(time=upto,combat=combat)

def _settle_due(d,before):
    pending=before.get('statuses',{}).get('core_pending')
    if pending and pending['until']<=d.now and d.once('activate:'+str(pending.get('cast_key'))):
        combat=_fact(d,'in_combat')
        _clock(d,pending['until'],combat);d.remove_status('core_pending');_activate(d,pending)
        return True
    return False

def _tick(d,before):
    _settle_due(d,before);combat=_fact(d,'in_combat')
    _clock(d,d.now,combat)
    if PASSIVE in d.profile['skills']:_balance(d)

def evaluate(event,profile,state,context):
    if profile.get('id')!=CAREER:return None
    if event not in('cast','hit','before_damage','incoming','tick','reset'):return None
    if event in('cast','hit','before_damage')and context.get('root')not in ROOTS:return None
    if event=='cast'and context.get('root')not in profile.get('skills',()):raise ValueError('ChangSheng learned root required')
    if event=='cast'and context.get('root')==PASSIVE:raise ValueError('ChangSheng passive is not active')
    before=copy.deepcopy(state.get(NAMESPACE,{}).get(str(CAREER),{}));d=Draft(event,profile,state,context);sha=profile_fingerprint(profile)
    if d.own.get('scope')!=list(d.scope)or d.own.get('profile')!=sha:
        had=bool(d.own['statuses']or d.own['counters']);before={};d.own.clear()
        d.own.update(statuses={},once=[],counters={},scope=list(d.scope),profile=sha);d.duplicate=False
        if had:d.action('clear_career_transients',career=CAREER,reason='scope_or_profile_changed')
    if d.duplicate:return finish_causal_sources(d)
    if event!='reset'and d.original.get(0,(1,1))[0]==0:
        if event=='cast':raise ValueError('Dead ChangSheng cannot cast')
        return None
    if event!='reset'and d.pair(9)[1]!=100:raise ValueError('ChangSheng original FengYi9 maximum100 required')
    for tag,key in context.get('changsheng_interrupted',()):
        if tag not in('core_pending','high_channel','burst_armor'):raise ValueError('长生打断来源标签不符')
        status=before.get('statuses',{}).get(tag)
        if status and status.get('cast_key')==key:
            d.remove_status(tag);before['statuses'].pop(tag)
            d.action('end_sequence_control_immunity',cause_skill=int(key.split(':')[0]),reason='actual_other_cast')
    high=before.get('statuses',{}).get('high_channel')
    until=context.get('changsheng_high_phase_until')
    high_key=f'{HIGH}:{context.get("flow")}:{context.get("generation")}'
    if (context.get('root')==HIGH and context.get('phase')==HIGH
        and high is not None and high.get('cast_key')==high_key and type(until)in(int,float)
        and math.isfinite(until)and d.now<until):
        retained=copy.deepcopy(high);retained['until']=max(retained['until'],until)
        d.own['statuses']['high_channel']=retained
    for tag in('core_pending','high_channel','burst_armor','shadow','fengling'):
        expired=before.get('statuses',{}).get(tag)
        if tag=='high_channel'and tag in d.own['statuses']:
            expired=d.own['statuses'][tag]
        if expired and expired['until']<=d.now:
            if tag=='shadow':d.action('shadow_remove',reason='actual_expiry')
            elif tag=='fengling':d.action('end_stance',stance='fengling',buff_id=260002)
            elif tag=='burst_armor'and context.get('changsheng_burst_armor_owner')=='receiver':
                d.remove_status(tag)
            else:d.action('end_sequence_control_immunity',reason='expired_'+tag)
    if event=='cast'and not d.once('authenticated_cast:'+_key(d)):d.duplicate=True;return finish_causal_sources(d)
    if event not in('tick','reset')and _settle_due(d,before):_clock(d,d.now,_fact(d,'in_combat'))
    if event=='cast':_cast(d)
    elif event=='before_damage':_before_damage(d)
    elif event=='hit':_hit(d,state)
    elif event=='incoming':_incoming(d)
    elif event=='tick':_tick(d,before)
    elif event=='reset':
        d.own['statuses'].clear();d.own['once'].clear();d.own['counters'].clear();d.action('clear_career_transients',career=CAREER,reason='reset')
    return finish_causal_sources(d)
