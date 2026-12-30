"""Pure current-description ShenDao proposals; no game or Store authority.

Audited Knack contracts follow physical bindings and long Deco descriptions.
Original damage/motion and projected scalars retain their owners. Uncaptured
server quantities use explicit LOCAL_RULES, never purported original formulas.
The single authenticated combat owner must render each action or diagnose it.
"""
from __future__ import annotations
import copy
import math
import os
from native_career_mechanic_state import Draft,NAMESPACE,profile_fingerprint
from native_career_incoming_sources import finish as finish_causal_sources
import native_shendao_fusion as fusion
from native_first_jump import FIRST,FIXED

CAREER=8
LANGZI=19107001;YINGJI=19170201;XIAO=19104001;DUAN=19120001;ZHAN=19101001
TALANG=19106001;FENGHUO=19130001;KUANG=19108001;XP=19140001;JIEKONG=19190001
CLOUD_BODY_ROOTS=frozenset((ZHAN,TALANG))
# LOCAL: reuse the established first-jump low-air boundary, not a recovered server height.
CLOUD_BODY_MAX_HEIGHT_CM=int(FIXED[FIRST][1][1])
TIANJIANG=19191001;EAGLE=19200001;ZHUO=19290001;CANGHAI=19030001;PASSIVE=19210001
ROOTS=frozenset((LANGZI,YINGJI,XIAO,DUAN,ZHAN,TALANG,FENGHUO,KUANG,XP,JIEKONG,TIANJIANG,EAGLE,ZHUO,CANGHAI,PASSIVE))|fusion.ROOTS
POINTS={YINGJI:(19108100,19108200,19108300),XIAO:(19107100,19107200,19107300),
 KUANG:(19113100,19113200,19113300),TIANJIANG:(19103010,19103020,19103030),
 ZHUO:(19112100,19112200,19112300),CANGHAI:(19030001,19030101,19030201)}
LOCAL_RULES=dict(canghai_seconds=15,canghai_charge_ms=1000,star_team_radius_cm=2000,
 speedup_hold_multiplier=.7,duan_miss_refund=30,hongchen_suppression_seconds=2,
 control_seconds=1,blind_far_reduction_per_meter=.1,armor_break_seconds=15,
 huiding_seconds=10,huiding_each_actual_phase=10,parry_seconds=2,parry_radius_cm=500,
 kuang_wuqu_consumed_flaws=1,
 kuang_default_charge_ms=1000,kuang_default_body_hits=5,kuang_qisha_body_hits=3,
 windfire_each_extra_target_stat_percent=5,windfire_stat_cap_percent=25,
 execute_heal_percent=10,execute_daoyi=20,execute_xp=50,
 talang_longzhu_near_distance_cm=500,
 missing_eagle_coefficient_root=YINGJI,
 missing_xp_total_yingji_multiplier=6,missing_zhan_fourth_leaf=19101301,
 xiao_approach_stop_distance_cm=100,cloud_body_max_height_cm=CLOUD_BODY_MAX_HEIGHT_CM)


def _key(d):return f'{d.root}:{d.context.get("flow",0)}:{d.context.get("generation",0)}'

def yingji_multiplier(profile,facts):
    from native_career_mechanic_state import selected_knack
    if selected_knack(profile,19108100) and facts.get('target_is_player')is True and facts.get('target_count')==1:
        return 1.25
    players=facts.get('target_player_count')
    if selected_knack(profile,19108300) and players is not None and players>1:
        return 1+min(.5,.1*(players-1))
    if selected_knack(profile,19108200) and facts.get('target_is_player')is False:
        return 1.5
    return 1.

def _cast(d):return d.status('cast:'+_key(d))or{}
def _save(d,**values):
    old=_cast(d);old.pop('until',None);old.pop('source',None);old.update(values)
    d.set_status('cast:'+_key(d),30,**old)

def _fact(d,key):
    value=d.context.get(key)
    if type(value)is not bool:
        d.action('requires_fact',fact=key,effect='not_granted');return None
    return value

def _count(d,key):
    v=d.context.get(key)
    if type(v)is not int or not 0<=v<=10000:
        d.action('requires_fact',fact=key,effect='not_granted');return None
    return v

def _distance(d,key='attack_distance'):
    v=d.context.get(key)
    if type(v)not in(int,float)or not math.isfinite(v)or v<0:
        d.action('requires_fact',fact=key,effect='not_granted');return None
    return v

def _target(d):
    v=d.context.get('target');return v if type(v)is int and 0<v<2**64 else None

def _longzhu(d,root):
    v=d.context.get('longzhu_roots',())
    if type(v)not in(list,tuple,set)or any(type(x)is not int for x in v):raise ValueError('Invalid earned Longzhu roots')
    return root in v

def _control(d,kind='airborne',seconds=None,*,area=False):
    target='nearby'if area else _target(d)
    if target is None:d.action('requires_fact',fact='target',effect='control_not_granted');return
    d.action('control',target=target,control=kind,seconds=LOCAL_RULES['control_seconds']if seconds is None else seconds,
             radius_cm=500 if area else 0,require_trusted_hostile=True,require_not_control_immune=True,
             immunity_and_boss_check_required=True)

def _stat(d,tag,modifiers,seconds,*,target=None,party=False):
    d.action('stat_lease',target=d.actor if target is None else target,tag=tag,modifiers=modifiers,
             seconds=seconds,replace_same_source=True,fresh_owned_party_members_required=party,
             party_radius_cm=LOCAL_RULES['star_team_radius_cm']if party else 0)

def _source_difference(d,feature,old):
    d.action('contract_source_difference',feature=feature,old_deco_semantics=old,
             policy='current_inventory_description_precedes_old_tail',do_not_stack_old_effect=True)

def _claim(d):
    d.action('resource_owner_claim',pools=[9],suppress_duplicate_cost_extra=True,
             suppress_duplicate_description_gains=True,original_pools_snapshot_required=True)

def _charge(d,amount):
    paid=d.context.get('paid_costs',{}).get(9,0)
    if type(paid)is not int or not 0<=paid<=amount:raise ValueError('Invalid owned ShenDao cost receipt')
    d.spend(9,amount-paid)

def _scalar(d,gid,factor):
    groups=d.context.get('phase_scalar_groups')
    if groups is not None:
        if type(groups)not in(list,tuple,set)or any(type(x)is not int for x in groups):raise ValueError('Invalid owned scalar provenance')
        if gid in groups:d.handled.add('delegated_scalar:'+str(gid));return
        d.modify('damage_multiplier',factor,operation='multiply');return
    phase=d.context.get('phase')
    plans=d.profile.get('_career_enhancement',{}).get('plans',())
    if type(phase)is not int:
        d.action('requires_fact',fact='phase_scalar_groups',effect='avoid_duplicate_scalar');return
    if any(o['group_id']==gid and o['field']in(4,5,6)for p in plans if p['skill_id']==phase for o in p['scalar_operations']):
        d.handled.add('delegated_scalar:'+str(gid));return
    d.modify('damage_multiplier',factor,operation='multiply')

def _activate(d,start,source=None):
    end=start+LOCAL_RULES['canghai_seconds']
    if end<=d.now:return
    source=source or dict(flow=d.context.get('flow'),generation=d.context.get('generation'))
    d.set_status('canghai',end-d.now,started=start,flow=source['flow'],generation=source['generation'])
    d.own['statuses']['canghai']['source']=CANGHAI
    before_actions=len(d.actions)
    # Gains occur exactly on activation, once even if a delayed poll missed
    # the original stance's expiry. Its launch/stat leases are remaining time.
    d.change(9,20)
    _control(d,area=True)
    armor_remaining=start+3.5-d.now
    if armor_remaining>0:d.action('control_immunity',target=d.actor,seconds=armor_remaining,cause_skill=CANGHAI)
    _stat(d,'canghai_stars',{'crit_damage_add':.1},end-d.now,party=True)
    d.action('buff_lease_request',target=d.actor,buff_id=19150002,milliseconds=int((end-d.now)*1000),
             source='captured_original_canghai_marker',property_single_owner_required=True)
    for action in d.actions[before_actions:]:action['source_root']=CANGHAI
    d.handled.add('canghai_current_description_activation')

def _phase(d):
    """One issued spin tick; no-hit ticks still restore original10 DaoYi."""
    if d.root!=FENGHUO:return
    m=_cast(d);ordinal=d.context.get('ordinal')
    # 原poll按实际发包递推，八个375ms阶段可累计至3.2秒；只给有限8段结算250ms余量，霸体仍严格3秒。
    limit=3.25
    if (not m or not 0<=d.now-m.get('accepted_at',-1e99)<=limit
        or d.context.get('phase')!=19130201 or type(ordinal)is not int or not 1<=ordinal<=8):return
    if d.once('fenghuo_tick:'+_key(d)+':'+str(ordinal)):d.change(9,10)

def _cast_event(d):
    root=d.root;_claim(d)
    if root in CLOUD_BODY_ROOTS and d.context.get('original_native_is_air') is True:
        height=d.context.get('native_height')
        if height is None:raise ValueError('shendao_cloud_body_height_unavailable')
        if height>CLOUD_BODY_MAX_HEIGHT_CM:raise ValueError('shendao_cloud_body_height')
    pending=d.status('canghai_pending')
    if pending and root!=CANGHAI:
        d.remove_status('canghai_pending')
        d.action('entry_branch',stage='cancel_canghai_charge',cast_key=pending.get('cast_key'),
                 preserve_initial_cooldown=True,reason='interrupted_by_new_accepted_skill')
    for tag,owner in(('fenghuo',FENGHUO),('kuang_channel',KUANG),('parry',TIANJIANG)):
        active=d.status(tag)
        # The described additional Duan is the one allowed action inside spin.
        if active and root!=owner and not(tag=='fenghuo'and root==DUAN):
            d.remove_status(tag);d.action('end_sequence_control_immunity',cause_skill=owner,
                cast_key=active.get('cast_key'),reason='interrupted_by_new_accepted_skill')
    if root in(XIAO,ZHAN,ZHUO)and _target(d)is None:
        if root!=ZHUO or not d.context.get('zhuo_area_selected_target'):
            raise ValueError('Original ShenDao skill requires selected target')
    if fusion.cast(d):return
    if root==EAGLE:
        if _fact(d,'in_combat')is not False:raise ValueError('Eagle display requires verified out-of-combat state')
        old=d.status('eagle_shown')
        if old:d.remove_status('eagle_shown')
        else:d.set_status('eagle_shown',86400)
        d.action('pet_visibility',visible=not bool(old),original_eagle_only=True);return
    if root==CANGHAI:
        if os.environ.get('TD_FAST_MOVEMENT')=='1':
            _activate(d,d.now);_save(d,branch='early_activation')
        else:
            pending=d.status('canghai_pending')
            if pending and d.selected(19030001):
                d.remove_status('canghai_pending')
                d.action('allow_recast',skill=CANGHAI,preserve_initial_cooldown=True,max_extra_uses=1,
                         do_not_start_root_cd=True,charge_again=False,cancel_previous_charge=True)
                _activate(d,d.now);_save(d,branch='early_activation')
            else:
                d.set_status('canghai_pending',LOCAL_RULES['canghai_charge_ms']/1000,cast_key=_key(d),
                             flow=d.context.get('flow'),generation=d.context.get('generation'))
                _save(d,branch='charge')
                d.modify('reading_time_ms',LOCAL_RULES['canghai_charge_ms'],operation='replace')
                d.action('entry_branch',stage='canghai_activation',delay_ms=LOCAL_RULES['canghai_charge_ms'],
                         original_source_root=CANGHAI,local_missing_charge_time=True)
        if d.selected(19030001):d.handled.add('delegated_original_wuqu_cd_minus3000')
        if d.selected(19030201):_source_difference(d,'canghai_pojun_preserves_stance_and_grants_windfire','old_tail_no_stance_90sec_cd')
        return
    _save(d,branch='initial',accepted_at=d.now)
    if root==DUAN:
        _charge(d,60);spin=d.status('fenghuo')
        if spin:
            _save(d,fenghuo_additional=True)
            d.action('entry_branch',stage='additional_duan',original_source_root=DUAN,
                     preserve_fenghuo_sequence=True,bypass_own_channel_hold=True,ignore_own_cooldown=False)
    elif root==LANGZI:
        d.action('delegate_sequence',skill=root,original_input_groups=[[19107101],[19107201],[19107301]])
    elif root==ZHAN:
        d.action('delegate_sequence',skill=root,original_input_groups=[[19101101],[19101201],[19101301],[19101401]],
                 require_actual_four_inputs=True)
        if d.status('canghai'):d.action('range_add_request',skill=root,centimeters=2000)
    elif root in(LANGZI,YINGJI)and d.status('canghai'):
        d.action('action_hold_adjustment',skill=root,multiplier=LOCAL_RULES['speedup_hold_multiplier'],
                 original_gcd_not_bypassed=True,local_missing_speedup=True)
    if root==LANGZI and d.status('canghai'):
        d.action('action_hold_adjustment',skill=root,multiplier=LOCAL_RULES['speedup_hold_multiplier'],original_gcd_not_bypassed=True,local_missing_speedup=True)
    if root==XIAO:
        d.action('movement',feature='xiao.approach',mode='rush_to_target',target=_target(d),
                 stop_distance_cm=LOCAL_RULES['xiao_approach_stop_distance_cm'])
        if d.selected(19107200)and _fact(d,'target_is_player')is False:
            d.change(9,d.pair(9)[1])
        if d.status('hongchen'):
            d.action('range_add_request',skill=XIAO,centimeters=500)
            _save(d,hongchen=True)
        if d.selected(19107100):d.handled.add('delegated_original_wuqu_range_plus200')
    elif root==TALANG:
        d.action('delegate_motion',skill=root,centimeters=1500,source='current_description_original_motion_owner')
    elif root==FENGHUO:
        d.set_status('fenghuo',3,cast_key=_key(d))
        d.action('channel_schedule',skill=root,seconds=3,interval_seconds=.375,repeat_leaf=19130201,
                 ticks=8,original_start_leaf=19130101,original_end_leaf=19130301,
                 original_permission_required=True,replace_existing_single_body_schedule=True)
        d.action('control_immunity',target=d.actor,seconds=3,cause_skill=FENGHUO)
    elif root==KUANG:
        live=os.environ.get('TD_FAST_MOVEMENT')=='1'
        charge=0 if live else (300 if d.selected(19113200)else LOCAL_RULES['kuang_default_charge_ms'])
        count=LOCAL_RULES['kuang_qisha_body_hits']if d.selected(19113200)else LOCAL_RULES['kuang_default_body_hits']
        seconds=charge/1000+.2*(count+1)
        d.set_status('kuang_channel',seconds,cast_key=_key(d))
        if not live:
            d.modify('reading_time_ms',charge,operation='replace')
        d.action('channel_schedule',skill=root,seconds=seconds,interval_seconds=.2,
                 repeat_leaf=19108201,ticks=count,original_charge_leaf=19108101,original_end_leaf=19108301,
                 original_permission_required=True,local_missing_body_count=True,
                 replace_existing_single_body_schedule=True)
        if d.selected(19113300):
            d.action('superarmor_request',until_sequence_end=True)
            d.handled.add('delegated_original_pojun_range1point2_finaldamage2')
    elif root==JIEKONG:
        d.action('clear_control',target=d.actor,remove_dingli_break=True,kinds=['suppression','airborne','dingli_broken'])
        d.set_status('huiding',LOCAL_RULES['huiding_seconds'])
        d.set_status('hongchen',3)
        d.action('control_immunity',target=d.actor,seconds=1.5,cause_skill=JIEKONG)
        _control(d,area=True)
    elif root==TIANJIANG:
        if d.selected(19103020):
            _save(d,branch='direct_counter')
            d.action('entry_branch',stage='eagle_counter',original_source_root=TIANJIANG,
                     local_coefficient_root=YINGJI,original_permission_required=True)
            _source_difference(d,'tianjiang_qisha_direct_counter','old_tail_blockstance_npc_damage_minus20')
        else:
            d.set_status('parry',LOCAL_RULES['parry_seconds'],flow=d.context.get('flow'),generation=d.context.get('generation'),cast_key=_key(d))
            d.action('entry_branch',stage='parry_stance',seconds=LOCAL_RULES['parry_seconds'],original_source_root=TIANJIANG)
    elif root==ZHUO:
        distance=_distance(d)if d.selected(19112100)else None
        _charge(d,0 if d.selected(19112200)or distance is not None and distance<=1000 else 50)
        if d.selected(19112100):
            d.action('clear_control',target=d.actor,kinds=['suppression'])
        if d.selected(19112200):
            d.action('cooldown_policy',skill=ZHUO,length_ms=13000,source='selected_group_long_tip')
    elif root==XP:
        d.action('delegate_effect',feature='original_xp500_cost',source='existing_EntryXP_owner',do_not_charge_again=True)

def _drinking(d):
    hp=d.context.get('target_powers',{}).get(0)
    if(type(hp)not in(tuple,list)or len(hp)!=2 or any(type(v)is not int for v in hp)or not 0<hp[0]<=hp[1]):
        d.action('requires_fact',fact='target_powers.0',effect='drinking_not_assumed');return
    if hp[0]*5>hp[1]:return
    owner=d.context.get('effect_owners',{}).get('drinking')
    if owner=='shendao':
        d.modify('damage_multiplier',2,operation='multiply');d.modify('force_crit',1,operation='replace');_save(d,drinking=True)
    elif owner=='existing':d.handled.add('delegated_drinking')
    else:d.action('requires_fact',fact='effect_owners.drinking',effect='no_duplicate_drinking')

def _before_damage(d):
    fusion.before(d)
    root=d.root;_phase(d);meta=_cast(d)
    stance=d.status('canghai')
    if PASSIVE in d.profile.get('skills',()):
        d.action('combat_stat_modifier',external_attack_multiplier=1.1 if stance else 1.05,
                 exact_component_only=True,passive_skill=PASSIVE,suppress_duplicate_original_buff_property=True)
    if stance and stance['source']!=fusion.QISHA and d.selected(19030101)and _fact(d,'target_is_player')is False:
        d.modify('damage_multiplier',1.2,operation='multiply')
    if root==XIAO:
        _drinking(d)
        if d.selected(19107100):d.modify('dingli_multiplier',1.55,operation='multiply')
        if d.selected(19107200)and _fact(d,'target_is_player')is False:
            d.modify('damage_multiplier',1.5,operation='multiply')
        if d.selected(19107300):_scalar(d,19107300,1.25)
    elif root==YINGJI:
        factor=yingji_multiplier(d.profile,d.context)
        if factor!=1:d.modify('damage_multiplier',factor,operation='multiply')
    elif root==ZHUO and d.selected(19112200)and _fact(d,'target_is_player')is False:
        d.modify('damage_multiplier',4,operation='multiply')
    elif root==DUAN:
        if _count(d,'target_count')==1:d.modify('damage_multiplier',1.5,operation='multiply')
    elif root==TALANG and _longzhu(d,TALANG):
        distance=_distance(d)
        if distance is not None and distance<=LOCAL_RULES['talang_longzhu_near_distance_cm']:d.modify('crit_add',.5)
    elif root==KUANG:
        if stance:
            owner=d.context.get('effect_owners',{}).get('kuang_canghai_crit')
            if owner=='shendao':d.modify('crit_add',.25)
            elif owner=='existing':d.handled.add('delegated_original_canghai_crit25')
            else:d.action('requires_fact',fact='effect_owners.kuang_canghai_crit',effect='avoid_duplicate_original_precast')
        if d.selected(19113200)and _fact(d,'target_superarmor')is True:d.modify('damage_multiplier',3.5,operation='multiply')
        if d.selected(19113300)and d.context.get('phase')==19108301:_scalar(d,19113300,2)
    # Base eagle/XP/fourth slash are zero-damage source rows. Their missing
    # server attack source may be filled ONLY by an explicit single owner.
    if root==ZHUO or root==XP or(root==ZHAN and d.context.get('input_segment')==4):
        owner=d.context.get('effect_owners',{}).get('missing_damage')
        if owner=='shendao':
            if root==XP:
                factor=LOCAL_RULES['missing_xp_total_yingji_multiplier']/3
                if d.context.get('phase')not in(19140002,19140003,19140004):return
                leaf=YINGJI
            elif root==ZHAN:factor=1;leaf=LOCAL_RULES['missing_zhan_fourth_leaf']
            else:factor=1;leaf=YINGJI
            d.action('damage_source_override',coefficient_leaf=leaf,multiplier=factor,
                     reason='uncaptured_server_damage_source',local_rule=True,only_zero_authored_damage=True)
        elif owner=='existing':d.handled.add('delegated_existing_zero_source_fallback')
        else:d.action('requires_fact',fact='effect_owners.missing_damage',effect='no_fake_original_damage')

def _hit(d):
    root=d.root;meta=_cast(d);_phase(d)
    if d.context.get('last_phase')is True and root in(FENGHUO,KUANG):
        tag='fenghuo'if root==FENGHUO else'kuang_channel';old=d.remove_status(tag)
        if old or root==KUANG and d.selected(19113300):
            d.action('end_sequence_control_immunity',cause_skill=root,
                     cast_key=old['cast_key']if old else _key(d),reason='actual_sequence_finished')
    if (root==DUAN and d.context.get('sequence_complete')is True and d.context.get('hit')is False
        and d.context.get('damage')==0 and _count(d,'target_count')==0):
        if meta and d.once('duan_miss:'+_key(d)):d.change(9,LOCAL_RULES['duan_miss_refund'])
    if d.context.get('hit')is not True:return
    amount=d.context.get('damage')
    if type(amount)not in(int,float)or not math.isfinite(amount)or amount<0:return
    _claim(d)
    fusion.hit(d)
    if root==LANGZI:
        segment=d.context.get('input_segment')
        if segment is None:segment={19107101:1,19107201:2,19107301:3}.get(d.context.get('phase'))
        combo=d.context.get('combo_id')
        if combo is not None and(type(combo)not in(int,str)or not 1<=len(str(combo))<=128):raise ValueError('Invalid issued combo identity')
        identity=f'combo:{combo}:{d.context.get("generation")}'if combo is not None else _key(d)
        if type(segment)is int and 1<=segment<=3 and d.once('langzi_gain:'+identity+':'+str(segment)):d.change(9,10)
    elif root==YINGJI:
        if d.once('yingji_gain:'+_key(d)):d.change(9,20)
    elif root==TALANG:
        _control(d);d.set_status('hongchen',3)
    elif root==XIAO:
        if meta.get('hongchen'):_control(d,'suppression',LOCAL_RULES['hongchen_suppression_seconds'])
        drinking=meta.get('drinking')or d.context.get('drinking_triggered')is True
        if drinking and d.selected(19107300)and d.once('xiao_pojun:'+_key(d)):d.cooldown(FENGHUO,reset=True)
        # 原文精英终结奖励独立于20%饮血伤害门槛。
        if d.context.get('killed')is True and _fact(d,'target_is_elite')is True and d.once('xiao_execute:'+_key(d)+':'+str(_target(d))):
            d.heal(LOCAL_RULES['execute_heal_percent']);d.change(9,LOCAL_RULES['execute_daoyi'])
            if 4 in d.powers:d.change(4,LOCAL_RULES['execute_xp'])
            else:d.action('requires_fact',fact='powers.4',effect='xp_not_fabricated')
            d.cooldown(XIAO,reset=True)
    elif root==DUAN:
        if meta.get('fenghuo_additional')and d.once('duan_additional_refund:'+_key(d)):d.change(9,60)
    elif root==KUANG and d.selected(19113100):
        flaws=_count(d,'target_flaw_stacks')
        if flaws is not None and flaws>0 and d.once('kuang_wuqu:'+_key(d)+':'+str(_target(d))):
            d.action('target_status_change',target=_target(d),status='flaw',expected_before=flaws,
                     consumed_layers=LOCAL_RULES['kuang_wuqu_consumed_flaws'],single_owner_cas_required=True)
            _control(d,'suppression')
            _source_difference(d,'kuang_wuqu_consume_flaw','old_tail_broken_or_airborne_without_consumption')
    elif root==FENGHUO and d.status('canghai')and d.status('canghai')['source']!=fusion.QISHA and d.selected(19030201):
        count=_count(d,'target_count')
        if count is not None and count>1:
            if d.once('fenghuo_pull:'+_key(d)+':'+str(_target(d))):
                d.action('target_displacement_request',target=_target(d),mode='pull_to_player',immunity_and_terrain_check_required=True)
            if count>meta.get('windfire_count',0):
                _save(d,windfire_count=count)
                percent=min(LOCAL_RULES['windfire_stat_cap_percent'],(count-1)*LOCAL_RULES['windfire_each_extra_target_stat_percent'])
                seconds=d.status('canghai')['until']-d.now
                mods={k:1+percent/100 for k in('movement_speed_multiplier','external_attack_multiplier','internal_attack_multiplier','external_defense_multiplier','internal_defense_multiplier')}
                d.set_status('windfire',seconds,modifiers=mods);_stat(d,'windfire',mods,seconds)
    elif root==TIANJIANG:
        pending=d.status('counter_pending')
        valid_direct=meta.get('branch')=='direct_counter'
        valid_parry=(pending and pending.get('flow')==d.context.get('flow')and pending.get('generation')==d.context.get('generation')and d.context.get('branch')=='eagle_counter')
        if valid_direct or valid_parry:
            if d.once('tianjiang_counter:'+_key(d)):
                d.change(9,20);d.cooldown(TALANG,reset=True)
            if d.once('tianjiang_target:'+_key(d)+':'+str(_target(d))):
                if d.selected(19103010):
                    _control(d,'suppression',1.5)
                    _source_difference(d,'tianjiang_wuqu_suppression','old_tail_blind_buff19130001_1500ms')
                if d.selected(19103030):d.action('area_damage_request',coefficient_leaf=YINGJI,
                     radius_cm=500,center_actor=_target(d),quote_each_owned_target=True,
                     exclude_primary_target=True,local_reused_coefficient=True,original_permission_required=True)
    elif root==ZHUO and d.context.get('effect_owners',{}).get('zhuo_player_effects')!='receiver':
        geometry=d.context.get('primary_area_geometry',{})
        area=geometry.get('shape')=='shendao_zhuo_selected_player_area'
        if not d.selected(19112200)and(not area or _target(d)==geometry['anchor'][0]):
            distance=_distance(d)
            if distance is not None:
                blind=3 if distance<=1000 else max(1,3-(distance-1000)/100*LOCAL_RULES['blind_far_reduction_per_meter'])
                _control(d,'blind',blind)
            if _fact(d,'target_is_player')is True:_stat(d,'zhuo_armor_break',{'external_defense_multiplier':.9},LOCAL_RULES['armor_break_seconds'],target=_target(d))
        if not area and d.selected(19112300)and d.once('zhuo_area:'+_key(d)):
            d.action('area_damage_request',coefficient_leaf=YINGJI,radius_cm=500,center_actor=_target(d),
                     exclude_primary_target=True,quote_each_owned_target=True,local_reused_coefficient=True,
                     original_permission_required=True)
    if d.status('huiding')and d.once('huiding:'+_key(d)+':'+str(d.context.get('ordinal'))):
        if 3 in d.powers:d.change(3,LOCAL_RULES['huiding_each_actual_phase'])
        else:d.action('requires_fact',fact='powers.3',effect='dingli_not_fabricated')

def _incoming(d):
    fusion.incoming(d)
    if d.status('fenghuo')and _longzhu(d,FENGHUO)or d.status('kuang_channel')and _longzhu(d,KUANG):
        d.modify('damage_multiplier',.9,operation='multiply')
    parry=d.status('parry')
    if not parry:return
    distance=_distance(d)
    if distance is None or distance>LOCAL_RULES['parry_radius_cm']or _fact(d,'counterable')is not True:return
    damage=d.context.get('damage')
    if d.context.get('hit')is not True or _target(d)is None:return
    if type(damage)not in(int,float)or not math.isfinite(damage)or damage<0:return
    if damage==0 and _fact(d,'attack_has_control')is not True:return
    d.remove_status('parry');d.action('cancel_incoming_damage',amount=damage,cause_skill=TIANJIANG)
    if d.context.get('attack_has_control')is True:d.action('cancel_incoming_control',cause_skill=TIANJIANG)
    d.set_status('counter_pending',3,flow=parry['flow'],generation=parry['generation'])
    d.action('entry_branch',stage='eagle_counter',original_source_root=TIANJIANG,
             flow=parry['flow'],generation=parry['generation'],target=_target(d),
             local_coefficient_root=YINGJI,original_permission_required=True)

def _settle_due(d,before):
    pending=before.get('statuses',{}).get('canghai_pending')
    if pending and pending['until']<=d.now:
        d.remove_status('canghai_pending')
        # Activation reward survives late poll once; stale immunity/boon does not.
        if d.once('activate:'+str(pending.get('cast_key'))):
            if pending['until']+LOCAL_RULES['canghai_seconds']>d.now:_activate(d,pending['until'],pending)
            else:d.change(9,20)

def _tick(d,before):
    fusion.tick(d)
    _settle_due(d,before)
    combat=_fact(d,'in_combat')
    shown=d.status('eagle_shown')
    if combat is True and shown:d.remove_status('eagle_shown');d.action('pet_visibility',visible=False,original_eagle_only=True,source_root=EAGLE)
    previous=d.own['counters'].get('regen')
    if previous and d.now<previous['time']:raise ValueError('ShenDao regeneration clock moved backwards')
    if PASSIVE in d.profile.get('skills',())and combat is True and previous and previous['combat']is True:
        elapsed=d.now-previous['time'];whole=int(elapsed)
        if whole:
            start=previous['time'];end=start+whole
            old=d.status('canghai')or before.get('statuses',{}).get('canghai')
            # Integer full-second ticks: stance is sampled at each actual tick.
            bonus=(max(0,min(whole,math.floor(old['until']-start))
                       -max(1,math.floor(old.get('started',start)-start)+1)+1)if old else 0)
            d.change(9,3*whole+3*bonus)
            d.own['counters']['regen']=dict(time=end,combat=True)
        return
    d.own['counters']['regen']=dict(time=d.now,combat=combat)

def evaluate(event,profile,state,context):
    if profile.get('id')!=CAREER:return None
    if event not in('cast','hit','before_damage','incoming','tick','reset'):return None
    if event in('cast','hit','before_damage')and context.get('root')not in ROOTS:return None
    if event=='cast'and context.get('root')not in profile.get('skills',()):raise ValueError('ShenDao requires learned root')
    if event=='cast'and context.get('root')==PASSIVE:raise ValueError('ShenDao passive is not an active cast')
    before=copy.deepcopy(state.get(NAMESPACE,{}).get(str(CAREER),{}));d=Draft(event,profile,state,context)
    sha=profile_fingerprint(profile)
    if d.own.get('scope')!=list(d.scope)or d.own.get('profile')!=sha:
        changed=bool(d.own['statuses']or d.own['counters']);before={}
        d.own.clear();d.own.update(statuses={},once=[],counters={},scope=list(d.scope),profile=sha);d.duplicate=False
        if changed:d.action('clear_career_transients',career=CAREER,reason='scope_or_profile_changed')
    if d.duplicate:return finish_causal_sources(d)
    for tag in('fenghuo','kuang_channel','parry'):
        expired=before.get('statuses',{}).get(tag)
        if expired and expired['until']<=d.now:
            d.action('end_sequence_control_immunity',reason='expired_'+tag,cast_key=expired.get('cast_key'),
                     source_root={'fenghuo':FENGHUO,'kuang_channel':KUANG,'parry':TIANJIANG}[tag])
    if event!='reset'and d.original.get(0,(1,1))[0]==0:
        if event=='cast':raise ValueError('Dead ShenDao cannot cast')
        return None
    if event in('cast','hit','before_damage','tick')and d.pair(9)[1]!=100:raise ValueError('ShenDao requires original DaoYi9 maximum100')
    if event=='cast'and not d.once('authenticated_cast:'+_key(d)):d.duplicate=True;return finish_causal_sources(d)
    # A real phase/cast can arrive before the poll that would activate this
    # expired charge. Settle in the same immutable proposal, never a new Store
    # transaction. Draft already expired the status, so inspect retained before.
    if event not in('tick','reset'):_settle_due(d,before)
    if event=='cast':_cast_event(d)
    elif event=='before_damage':_before_damage(d)
    elif event=='hit':_hit(d)
    elif event=='incoming':_incoming(d)
    elif event=='tick':_tick(d,before)
    elif event=='reset':
        d.own['statuses'].clear();d.own['counters'].clear();d.own['once'].clear();d.action('clear_career_transients',career=CAREER,reason='reset')
    return finish_causal_sources(d)
