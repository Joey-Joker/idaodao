"""Unwired Gaibang description proposals, owned by the existing combat writer.

Original LI9/JI10 maxima are100. The new owner must suppress legacy global
per-hit +10/+10 and duplicate CostExtra consumption before using these changes.
No XP-root500 charge, native packet, hidden C2S permission or actor/Store writes
are created here. Missing facts do not mean full resources/CC/actual AOE hits.
Unsourced quantities are declared LOCAL_RULES, not original server arithmetic.
"""
from __future__ import annotations

import copy
import math
import struct
from native_career_mechanic_state import Draft,NAMESPACE,profile_fingerprint
from native_career_incoming_sources import finish as finish_causal_sources
import native_gaibang_fusion as fusion

CAREER=3
LONGYIN=13101001;LIXIAN=13103001;NUSAO=13108001;PISHAN=13102101
JIANGHU=13112001;DAOTI=13106001;BAILIE=13115001;ZHUIFENG=13117001
# 原追风踢 NeedsStatusFunc 只在 CompareHeight(EventSource, >, 300) 时阻止。
CLOUD_BODY_MAX_HEIGHT_CM=300
ZUIYIN=13110001;PASSIVE=13123001;XP=13400001;BENLEI=13118001;HUWEI=13121001
ROOTS=frozenset((LONGYIN,LIXIAN,NUSAO,PISHAN,JIANGHU,DAOTI,BAILIE,ZHUIFENG,ZUIYIN,PASSIVE,XP,BENLEI,HUWEI))|fusion.ROOTS
POINTS={PISHAN:(13102110,13102120,13102130),LIXIAN:(13103010,13103020,13103030),
        NUSAO:(13108100,13108200,13108300),ZUIYIN:(13110001,13110101,13110201),
        JIANGHU:(13112100,13112200,13112300),BAILIE:(13115100,13115200,13115300)}
LOCAL_RULES=dict(counter_radius_cm=500,control_seconds=.8,knockdown_seconds=2,
    retreat_window_seconds=.8,drinking_parry_seconds=.8,nusao_channel_seconds=5.6,
    nusao_ji_each_actual_stage=10,lixian_followup_seconds=15,
    lixian_default_charge_ms=800,lixian_wuqu_suppression_seconds=1.2,
    lixian_confusion_seconds=3,
    jianghu_second_window_seconds=30,jianghu_spray_dingli=50,
    spray_debuff_seconds=3,nusao_per_additional_target_damage=.1,bailie_per_additional_player_damage=.1,
    jianghu_hit_reduction_percent=-15,
    elite_execute_heal_percent=10,elite_execute_xp=50,
    counter_per_additional_target_damage=.1,drunken_wuqu_range_seconds=15,
    drunken_fist_hits=2,drunken_fist_gap_seconds=.18)

def huwei_facts(e,context,*,state):
    if (e.profile.get('_description_semantics_enabled')is not True
        or e.profile['id']!=CAREER or context['root']!=HUWEI):return context
    from native_career_speed_owner import sprint_buff
    active=sprint_buff(e,state or {},context['scope'],context['now']) is not None
    eagle=bool(state and e.scope==context['scope']
        and e.members(state,e.actor,'ID',11004,context['now']))
    origins=dict(context['fact_origins'],
        sprinting='committed same-scope original 1105013/11028 sprint',
        eagle_escape='committed original Common 1114001 self-buff 11004; active Entry expiry')
    return dict(context,sprinting=active,eagle_escape=eagle,fact_origins=origins)

def adapt_huwei(e,plan):
    if e.profile['id']!=CAREER or plan['spell']!=HUWEI:return plan
    for stage in plan['stages']:
        if stage['skill']!=13120101:continue
        # The current 100% bonus uses the normal HP coefficient. Keep the
        # original enhanced leaf's target shape, motion and determination.
        row=stage['row'];row['words'][24:27]=e.stage_row(HUWEI,13122001)['words'][24:27]
        row['_local_career_damage_source']=dict(root=HUWEI,skill=13122001,
            policy='LOCAL current enhanced Huwei uses original normal HP fields with a single 2x multiplier')
        stage['career_damage_multiplier']=2
    return plan


def _fact(d,key):
    value=d.context.get(key)
    if type(value)is not bool:
        d.action('requires_fact',fact=key,effect='not_granted');return None
    return value


def _count(d,key,minimum=0):
    value=d.context.get(key)
    if type(value)is not int or not minimum<=value<=10000:
        d.action('requires_fact',fact=key,effect='not_granted');return None
    return value


def _target(d):
    actor=d.context.get('target')
    return actor if type(actor)is int and 0<actor<2**64 else None


def _request_key(d):return f'{d.root}:{d.context.get("flow",0)}:{d.context.get("generation",0)}'


def _key(d,root=None):
    root=d.root if root is None else root
    if root==LONGYIN and d.context.get('manual_combo_key')is not None:
        key=d.context['manual_combo_key']
        if type(key)is not str or not key.startswith(str(root)+':manual:')or len(key)>128:
            raise ValueError('Invalid owned manual metadata key')
        return key
    combo=d.context.get('combo_id')
    if root in(LONGYIN,BENLEI)and combo is not None:
        if type(combo)not in(int,str)or not 1<=len(str(combo))<=128:raise ValueError('Invalid owned Gaibang combo identity')
        return f'{root}:combo:{combo}:{d.context.get("generation",0)}'
    return f'{root}:{d.context.get("flow",0)}:{d.context.get("generation",0)}'


def _pools(d):
    for index in(9,10):
        if d.pair(index)[1]!=100:raise ValueError('Gaibang requires original LI9/JI10 maximum100')


def _meta(d):return d.status('cast:'+_key(d))or{}


def _save(d,**values):
    old=_meta(d);old.pop('until',None);old.pop('source',None);old.update(values)
    d.set_status('cast:'+_key(d),30,**old)


def _cc(d,control,seconds=None,**kw):
    target=_target(d)
    if target is None:
        d.action('requires_fact',fact='target',effect='control_not_granted');return
    d.action('control_request',target=target,control=control,
             seconds=LOCAL_RULES['control_seconds']if seconds is None else seconds,
             immunity_and_boss_check_required=True,**kw)


def _claim(d):
    d.action('resource_owner_claim',pools=[9,10],suppress_legacy_flat_hit_gains=True,
             suppress_duplicate_cost_extra=True,original_pools_snapshot_required=True,
             suppress_duplicate_full_resource_modifiers=True)


def _init(event,profile,state,context):
    d=Draft(event,profile,state,context)
    if event in('cast','hit','before_damage'):_pools(d)
    sha=profile_fingerprint(profile)
    if d.own.get('scope')!=list(d.scope)or d.own.get('profile')!=sha:
        changed=bool(d.own['statuses']or d.own['counters'])
        d.own.clear();d.own.update(statuses={},once=[],counters={},scope=list(d.scope),profile=sha)
        d.duplicate=False
        if changed:d.action('clear_career_transients',career=CAREER,reason='scope_or_profile_changed')
    return d


def _stack_drink(d,layers):
    for tag in('zuiyi','jiujin'):
        old=d.status(tag);value=min(10,(old or{}).get('layers',0)+layers)
        d.set_status(tag,30,layers=value)
    value=d.status('jiujin')['layers']
    d.action('stat_lease',target='self',feature='gaibang.jiujin',seconds=30,
             external_attack_multiplier=1+.02*value,block_rate_add=.02*value)
    if d.status('zuiyi')['layers']>=10 and ZUIYIN in d.profile.get('skills',()):
        d.set_status('landrunk',30,benlei_drunk_variant=True)


def _drink_jianghu(d):
    _stack_drink(d,2)
    if 3 in d.powers:d.change_percent(3,20)
    else:d.action('requires_fact',fact='powers.3',effect='Dingli20_not_fabricated')
    if d.selected(13112200) or d.selected(13112300):
        d.set_status('jianghu_wine',80,flow=d.context['flow'],generation=d.context['generation'])
    if d.selected(13112300):
        d.action('stat_lease',feature='jianghu.pojun_avoid',target='self',seconds=80,internal_avoid_level_multiplier=1.45)
    d.set_status('jianghu_second',LOCAL_RULES['jianghu_second_window_seconds'],remaining=1)


def _full(d,pool):
    value=d.pair(pool)[0]==100
    if value and not d.status('drunken_free'):
        d.spend(pool,100)
    return value


def _execute_quote(d,enabled):
    if not enabled:return
    hp=d.context.get('target_powers',{}).get(0)
    if(type(hp)not in(tuple,list)or len(hp)!=2 or any(type(v)is not int for v in hp)
       or not 0<hp[0]<=hp[1]):
        d.action('requires_fact',fact='target_powers.0',effect='drinking_not_assumed');return
    if hp[0]*5>hp[1]:return
    owner=d.context.get('effect_owners',{}).get('drinking')
    if owner=='gaibang':
        d.modify('damage_multiplier',2,operation='multiply');d.modify('crit_add',1)
        _save(d,drinking=True)
    elif owner=='existing':d.handled.add('delegated_drinking')
    else:d.action('requires_fact',fact='effect_owners.drinking',effect='avoid_duplicate_drinking')


def _segment(d,root):
    value=d.context.get('input_segment')
    if type(value)is int and 1<=value<=3:return value
    phase=d.context.get('phase')
    if root==LONGYIN:
        return {13101101:1,13101201:2,13101301:3}.get(phase)
    if root==BENLEI:
        # Original captured input groups: [[181],[182,184],[183,185]].
        # Automatic zero-damage leaves do not become extra resource grants.
        return {13118101:1,13118401:2,13118501:3}.get(phase)
    return None


def _cast(d):
    root=d.root;_claim(d)
    if (root==ZHUIFENG and d.context.get('original_native_is_air')is True
        and d.context.get('native_height')is None):
        raise ValueError('gaibang_cloud_body_height_unavailable')
    for tag,owner in(('nusao_channel',NUSAO),('bailie_active',BAILIE),
                     ('drinking_parry',ZUIYIN),('retreat_immunity',DAOTI)):
        active=d.status(tag)
        if active and root!=owner:
            d.remove_status(tag)
            d.action('end_sequence_control_immunity',cause_skill=owner,
                     cast_key=active.get('cast_key'),reason='interrupted_by_new_accepted_skill')
    if root in(LONGYIN,LIXIAN,PISHAN)and _target(d)is None:
        raise ValueError('Original Gaibang skill requires selected target')
    if fusion.cast(d):return
    if root==JIANGHU:
        second=d.status('jianghu_second')
        if second or d.status('jianghu_wine'):
            _save(d,branch='spray')
            if second:
                d.remove_status('jianghu_second')
                d.action('cast_admission_override',skill=JIANGHU,recast=True,
                         ignore_own_cooldown=True,preserve_initial_cooldown=True,max_extra_uses=1)
            d.action('sequence_request',skill=JIANGHU,branch='spray',hits=1,
                     original_permission_required=True,life_damage_not_guessed=True)
        else:
            _drink_jianghu(d)
            _save(d,branch='drink')
        # 普通与武曲都从同一个原1000ms前摇出发，避免武曲反而比普通慢。
        originals=d.profile.get('_career_enhancement',{}).get('original_rows',{})
        row=originals.get(str(JIANGHU))or next(r for r in d.profile['resources']['rows']if r['id']==JIANGHU)
        base=struct.unpack('<f',struct.pack('<I',row['words'][23]))[0]
        d.modify('reading_time_ms',max(0,int(base)-(500 if d.selected(13112100)else 0)),operation='replace')
        d.handled.add('jianghu_two_uses_stacks_and_dingli');return
    if root==ZUIYIN and d.selected(13110201):
        _save(d,branch='pojun_area',center=d.context['zuiyin_center'])
        d.action('cooldown_policy',skill=ZUIYIN,length_ms=90000)
        return
    if root==ZUIYIN:
        second=d.status('drunken_second')
        if second:
            d.remove_status('drinking_parry')
            d.remove_status('drunken_second');_save(d,branch='counter_followup')
            d.action('cast_admission_override',skill=ZUIYIN,recast=True,
                     ignore_own_cooldown=True,preserve_initial_cooldown=True,max_extra_uses=1)
            d.action('sequence_request',skill=ZUIYIN,branch='counter_followup',hits=1,
                     local_fallback_coefficient_root=HUWEI,local_fallback=True,
                     original_permission_required=True)
        else:
            _stack_drink(d,6)
            if d.selected(13112200) and JIANGHU in d.profile['skills']:_drink_jianghu(d)
            for pool in(9,10):d.change(pool,100-d.pair(pool)[0])
            d.set_status('drunken_free',15,original_buff=131100)
            d.set_status('drunken_second',15,remaining=1)
            d.set_status('drinking_parry',LOCAL_RULES['drinking_parry_seconds'],
                         flow=d.context.get('flow',0),generation=d.context.get('generation',0),cast_key=_key(d))
            _save(d,branch='drink')
            d.action('buff_lease_request',target=d.actor,buff_id=131100,milliseconds=15000,
                     source='original_drunk_free_pool_marker',no_legacy5000ms_duplicate=True)
        d.handled.add('drunken_two_uses_full_pools15');return
    if root==DAOTI:
        d.action('cleanse_control_request',kinds=['suppression','stun','root','airborne','dingli_broken'],skill=DAOTI)
        if 3 in d.powers:d.change(3,d.pair(3)[1]-d.pair(3)[0])
        else:d.action('requires_fact',fact='powers.3',effect='Dingli_full_not_fabricated')
        d.set_status('retreat_immunity',LOCAL_RULES['retreat_window_seconds'],cast_key=_key(d))
        d.set_status('sprint',7,percent=125)
        d.action('delegate_motion',skill=DAOTI,direction='backward',source='existing_original_motion_owner')
        d.action('control_immunity_request',seconds=LOCAL_RULES['retreat_window_seconds'],local_duration=True)
        d.action('stat_lease',target='self',feature='gaibang.sprint',speed_multiplier=2.25,seconds=7)
        d.action('resource_restore',resource='neixi',amount=120,native_mapping_required=True)
        d.change(9,25)
        d.handled.add('daoti_cleanse_dingli_sprint_neixi');return
    if root==NUSAO:
        d.set_status('nusao_channel',LOCAL_RULES['nusao_channel_seconds'],ordinal=1,cast_key=_key(d),
                     guard_until=d.now)
        d.action('delegate_sequence',skill=NUSAO,original_children=[13108101,13108201,13108301,13108401,13108501,13108601,13108701])
        d.action('superarmor_request',until_sequence_end=True)
        d.handled.add('nusao_channel');return
    if root in(LONGYIN,LIXIAN,PISHAN,BAILIE):
        old=_meta(d)
        if root==LIXIAN and d.status('lixian_second'):
            second=d.remove_status('lixian_second');_save(d,branch='followup',full_force=second.get('full_force',False))
            d.action('cast_admission_override',skill=LIXIAN,recast=True,
                     ignore_own_cooldown=True,preserve_initial_cooldown=True,max_extra_uses=1)
            d.modify('reading_time_ms',LOCAL_RULES['lixian_default_charge_ms'],operation='replace')
            d.action('sequence_request',skill=LIXIAN,branch='shen_zhang_followup',hits=1,
                     coefficient_root=LIXIAN,per_hit_multiplier=1,
                     local_reused_source=True,original_permission_required=True)
        elif not old:
            pool=9 if root in(LONGYIN,LIXIAN)else 10
            full=_full(d,pool);_save(d,full_force=full if pool==9 else False,
                                    full_technique=full if pool==10 else False,branch='initial')
            if root==LONGYIN and full:
                d.action('cast_admission_override',skill=LONGYIN,ignore_own_cooldown=False,
                         original_full_resource_gate=LONGYIN,resource='LI',expected_before=100,
                         source_needs_costextra_block_not_a_general_bypass=True)
            if root==LIXIAN:d.set_status('lixian_second',LOCAL_RULES['lixian_followup_seconds'],remaining=1,full_force=_meta(d).get('full_force',False))
        elif root==LONGYIN and not old.get('full_force')and d.pair(9)[0]==100:
            full=_full(d,9);_save(d,full_force=full)
            d.action('cast_admission_override',skill=LONGYIN,ignore_own_cooldown=False,
                     original_full_resource_gate=LONGYIN,resource='LI',expected_before=100,
                     source_needs_costextra_block_not_a_general_bypass=True)
        if root==LIXIAN:
            can_launch=d.context.get('target_can_airborne')
            if can_launch is False or d.context.get('target_superarmor')is True or d.context.get('target_control_immune')is True:
                d.action('delegate_motion',skill=LIXIAN,direction='backward_rebound',source='actual_unlaunchable_target_cast',
                         centimeters=300,local_distance=True)
            if (d.selected(13103030)and _meta(d).get('branch')!='followup'
                and _fact(d,'controlled')is False):d.cooldown(LIXIAN,delta_ms=-15000)
            if d.status('lixian_range'):d.action('range_add_request',skill=LIXIAN,centimeters=700)
            d.action('cleanse_control_request',kinds=['suppression'],skill=LIXIAN)
        elif root==PISHAN:
            if d.context.get('target_superarmor') is True:
                _save(d,pishan_variant='jingangsui')
                d.action('sequence_variant_request',skill=PISHAN,variant='jingangsui',coefficient_leaf=13102501,
                         policy='LOCAL 金刚碎沿原劈山重击13102501取动作、系数及选区')
            if d.selected(13102110):d.action('superarmor_request',until_sequence_end=True)
        elif root==BAILIE:
            d.set_status('bailie_active',1.6,local_duration=True,cast_key=_key(d))
            d.action('superarmor_request',until_sequence_end=True)
            extra=_meta(d).get('full_technique')or d.selected(13115200)
            d.action('sequence_request',skill=BAILIE,original_stages=[13115101,13115201]if extra else[13115101],
                     hits=2 if extra else 1,original_permission_required=True,
                     qisha_needs_npc_hit=d.selected(13115200) and not _meta(d).get('full_technique'))
        d.handled.add('full_resource_snapshot_and_single_cost');return
    if root==BENLEI:
        d.action('delegate_sequence',skill=BENLEI,original_input_groups=[[13118101],[13118201,13118401],[13118301,13118501]])
        if d.status('landrunk'):
            d.action('sequence_variant_request',skill=BENLEI,variant='drunken_fist',original_permission_required=True,
                     local_hits=LOCAL_RULES['drunken_fist_hits'],local_gap_seconds=LOCAL_RULES['drunken_fist_gap_seconds'],
                     policy='LOCAL 醉拳每式分成两次各50%原系数连打，间隔0.18秒，保留三次输入与总系数；复用奔雷动作，未恢复原生醉拳动画')
    elif root==ZHUIFENG:
        d.action('delegate_motion',skill=ZHUIFENG,source='original1500cm_forward_path',centimeters=1500)
    elif root==XP:
        d.action('delegate_effect',feature='xp500_and_authored_sequence',source='existing_GaibangXP_owner',do_not_charge_again=True)


def _before_damage(d):
    root=d.root;meta=_meta(d)
    fusion.before_damage(d)
    if d.status('jianghu_wine') and d.context.get('target_is_player') is False:
        if d.selected(13112200):d.modify('damage_multiplier',1.12,operation='multiply')
        elif d.selected(13112300):d.action('threat_multiplier',factor=5,origin='LOCAL large-threat factor')
    if d.selected(13110101) and d.status('drunken_free') and d.context.get('target_is_player') is False:
        d.modify('damage_multiplier',1.5,operation='multiply')
    if root in(LONGYIN,LIXIAN)and meta.get('full_force'):
        d.modify('damage_multiplier',1.5,operation='multiply')
        if root==LONGYIN and d.once('longyin_full_pull:'+_key(d)):
            d.action('target_displacement_request',target=_target(d),mode='pull_to_player',relative='gaibang_target_line',
                     distance_cm=100,maximum_range_cm=200,immunity_and_terrain_check_required=True,
                     policy='LOCAL 满力龙吟在首次实际阶段沿当前双方连线拉至100cm内，保留原200cm施放距离；与首击共用地形校验及Store事务')
        if root==LIXIAN and _fact(d,'target_is_player')is False:d.modify('damage_multiplier',2,operation='multiply')
    if root==LIXIAN:
        if d.selected(13103020) and _fact(d,'target_is_player') is False:
            d.modify('damage_multiplier',4,operation='multiply')
    elif root==PISHAN:
        _execute_quote(d,True)
        if _fact(d,'target_superarmor')is True:d.modify('damage_multiplier',2,operation='multiply')
        if (d.selected(13102120) and meta.get('full_technique') and meta.get('pishan_variant')=='jingangsui'
                and d.context.get('target_superarmor') is True):
            d.modify('damage_multiplier',1.8,operation='multiply')
    elif root==BAILIE:
        if meta.get('full_technique')and d.selected(13115200):d.modify('crit_add',.5)
        if meta.get('full_technique')and d.selected(13115100)and(d.context.get('additional_hit')is True or d.context.get('phase')==13115201):
            count=_count(d,'target_count')
            if count==1:d.modify('damage_multiplier',2,operation='multiply')
        if meta.get('full_technique') and d.selected(13115300):
            players=_count(d,'target_player_count')
            if players is not None and players>1:
                d.modify('damage_multiplier',1+LOCAL_RULES['bailie_per_additional_player_damage']*(players-1),operation='multiply')
    elif root==ZUIYIN and meta.get('branch')=='pojun_area':
        from native_gaibang_zuiyin import damage_factor
        players=_count(d,'target_player_count')
        if players is not None:d.modify('damage_multiplier',damage_factor(players),operation='multiply')
    elif root==ZUIYIN and meta.get('branch')=='counter_followup':
        count=_count(d,'target_count')
        if count is not None and count>1:d.modify('damage_multiplier',1+LOCAL_RULES['counter_per_additional_target_damage']*(count-1),operation='multiply')
    elif root==HUWEI:
        down=_fact(d,'target_knocked_down');air=_fact(d,'target_airborne')
        fast=d.status('sprint')or d.context.get('sprinting')is True or d.context.get('eagle_escape')is True
        # Two descriptions refer to alternate enhanced paths, not two
        # multiplicative copies of one100% increase on the same kick.
        if down is True or air is True or fast:
            phase=d.context.get('phase')
            if phase==13120101:
                # The paid phase already owns the current 2x HP projection.
                d.handled.add('delegated_original_enhanced_huwei_leaf')
            elif phase==13122001 or d.context.get('base_damage_variant')=='normal':
                d.modify('damage_multiplier',2,operation='multiply')
            else:
                d.action('requires_fact',fact='resolved_huwei_damage_variant',
                         effect='avoid_double_enhanced_native_leaf')
        d.modify('crit_add',.14)
    if root==NUSAO:
        if d.selected(13108100) and d.context.get('phase')==13108701:
            d.modify('dingli_multiplier',1.5,operation='multiply')
        elif d.selected(13108200) and _fact(d,'target_is_player') is False:
            d.modify('damage_multiplier',2,operation='multiply')
        elif d.selected(13108300):
            count=_count(d,'target_count')
            if count is not None and count>1:
                d.modify('damage_multiplier',1+LOCAL_RULES['nusao_per_additional_target_damage']*(count-1),operation='multiply')
        channel=d.status('nusao_channel');ordinal=d.context.get('ordinal')
        if channel and type(ordinal)is int and 1<=ordinal<=7:
            d.set_status('nusao_channel',max(.001,channel['until']-d.now),ordinal=ordinal,
                         cast_key=channel['cast_key'],guard_until=channel['guard_until'])


def _original_jianghu_cd(d,count):
    from native_knack_semantics import resources
    row=resources()['tails']['13112300'];definition=resources()['catalog']['definitions']['13112300']
    total=0
    for frame in row['functions']['LogicFunc']['frames']:
        if len(frame['conditions'])!=1:raise ValueError('Original Gaibang CD predicate changed')
        args=[a['value']for a in frame['conditions'][0]['arguments']]
        if args[:1]!=['>=']or args[2:]!=['MatchAll']:raise ValueError('Original Gaibang target count predicate changed')
        if count<int(args[1]):continue
        for op in frame['operations']:
            v=[a['value']for a in op['arguments']]
            if op['operation_name']!='ModifyCD'or v[0]!='EventSource'or v[3:]!=['Add','-1000']:
                raise ValueError('Original Gaibang CD operation changed')
            if v[1]=='SkillGroup'and v[2]=='13110001':d.cooldown(ZUIYIN,delta_ms=-1000)
            else:d.action('cooldown_group_request',group_kind=v[1],group=int(v[2]),delta_ms=-1000,
                          source_physical_id=definition['id'],original_alias_consumer_required=True)
        total+=1
    d.handled.add('original_actual_hit_count_cd_thresholds:'+str(total))


def _hit(d):
    root=d.root;meta=_meta(d)
    if d.context.get('hit')is not True:return
    damage=d.context.get('damage')
    if type(damage)not in(int,float)or not math.isfinite(damage)or damage<0:return
    _claim(d)
    if fusion.hit(d):return
    if root==BAILIE:
        # A true completion summary is required; a selected target or one hit
        # alone does not prove the whole authored multi-hit sequence connected.
        if d.context.get('complete_hit')is True and d.once('bailie_complete:'+_key(d)):d.change(10,50)
    phase=d.context.get('phase');ordinal=d.context.get('ordinal')
    if root==LONGYIN:
        segment=_segment(d,LONGYIN)
        if segment is not None and d.once('longyin_gain:'+_key(d)+':'+str(segment)):d.change(9,25)
        if segment==3:_cc(d,'knockback')
        elif segment in(1,2):_cc(d,'suppression')
        else:d.action('requires_fact',fact='real_longyin_input_segment',effect='no_extra_internal_leaf_gain')
    elif root==LIXIAN:
        if meta.get('branch')!='followup'and d.once('lixian_gain:'+_key(d)):d.change(9,10)
        airborne=d.context.get('target_can_airborne')
        if type(airborne)is not bool:
            immune=d.context.get('target_control_immune');armor=d.context.get('target_superarmor')
            airborne=not immune and not armor if type(immune)is bool and type(armor)is bool else _fact(d,'target_can_airborne')
        if airborne is True:
            if d.selected(13103010):
                _cc(d,'airborne',lixian_suppression_seconds=LOCAL_RULES['lixian_wuqu_suppression_seconds'])
            else:_cc(d,'airborne')
        elif airborne is False:d.handled.add('lixian_rebound_owned_by_actual_cast_motion')
        if meta.get('full_force')or d.selected(13103010)and meta.get('branch')=='followup':
            d.action('target_status_request',target=_target(d),status='true_qi_disorder',seconds=LOCAL_RULES['lixian_confusion_seconds'],local_duration=not (d.selected(13103010) and meta.get('branch')=='followup'))
    elif root==PISHAN:
        if d.once('pishan_gain:'+_key(d)):d.change(10,50)
        if meta.get('full_technique')and d.once('pishan_extra:'+_key(d)+':'+str(_target(d))):
            d.action('additional_hit_request',skill=PISHAN,coefficient_leaf=13102501,multiplier=.5,
                     original_permission_required=True,description_multiplier=True)
            _cc(d,'knockdown',LOCAL_RULES['knockdown_seconds'],area_request=True)
        if d.selected(13102130)and(meta.get('drinking')or d.context.get('drinking_triggered')is True)and d.once('pishan_pojun:'+_key(d)):
            for pool in(9,10):d.change(pool,100-d.pair(pool)[0])
            for skill in sorted(ROOTS-{PASSIVE}):
                if skill in d.profile['skills']:d.cooldown(skill,delta_ms=-10000)
            d.handled.add('pishan_pojun_current_primary_area_no_second_damage')
    elif root==NUSAO:
        if type(ordinal)is int and 1<=ordinal<=7 and d.once('nusao_ji:'+_key(d)+':'+str(ordinal)):
            d.change(10,LOCAL_RULES['nusao_ji_each_actual_stage'])
    elif root==JIANGHU and meta.get('branch')=='spray':
        from native_gaibang_jianghu import DRUNK_FEATURE
        for target in d.context.get('jianghu_spray_targets',(_target(d),)):
            if d.once('jianghu_spray_target:'+_key(d)+':'+str(target)):
                d.action('dingli_damage_request',target=target,amount=LOCAL_RULES['jianghu_spray_dingli'],local_amount=True)
                d.action('target_stat_modifier',target=target,feature=DRUNK_FEATURE,hit_rate_add=LOCAL_RULES['jianghu_hit_reduction_percent']/100,
                         seconds=LOCAL_RULES['spray_debuff_seconds'],local_amount=True)
        if ((d.selected(13112200) or d.selected(13112300)) and d.context.get('target_is_player') is False
                and d.once('jianghu_spray_layers:'+_key(d))):
            _stack_drink(d,4)
        if d.selected(13112300):
            count=_count(d,'target_count')
            if count is not None and d.once('jianghu_spray_cd:'+_key(d)):_original_jianghu_cd(d,count)
    elif root==BAILIE:
        if (phase==13115101 and d.selected(13115200) and _fact(d,'target_is_player') is False
                and d.once('bailie_qisha_chase:'+_key(d))):
            _save(d,qisha_npc_hit=True)
            if NUSAO in d.profile['skills']:d.cooldown(NUSAO,reset=True)
        if meta.get('full_technique'):_cc(d,'suppression',area_request=True)
        if meta.get('full_technique')or d.selected(13115200):
            if d.context.get('additional_hit')is True or phase==13115201:_cc(d,'airborne',area_request=True)
    elif root==ZHUIFENG:
        if d.once('zhuifeng_gain:'+_key(d)):d.change(9,50)
        _cc(d,'knockdown',LOCAL_RULES['knockdown_seconds'])
    elif root==ZUIYIN:
        branch=meta.get('branch')
        if branch=='pojun_area':
            from native_gaibang_zuiyin import LOCAL_RULES as pojun_rules
            if d.context.get('target_is_player') is False:
                _cc(d,'airborne',pojun_rules['control_seconds'])
            if d.context.get('target_is_player') is True and d.context.get('zuiyin_player_committed') is True:
                players=_count(d,'target_player_count',minimum=1)
                if players is not None and d.once('zuiyin_pojun_reward:'+_key(d)):
                    seconds=15 if players>=3 else 5
                    d.set_status('sprint',seconds,percent=100)
                    d.set_status('zongjiu',seconds,players=players)
                    d.action('stat_lease',target='self',feature='gaibang.sprint',
                             speed_multiplier=pojun_rules['sprint_multiplier'],seconds=seconds)
                    if players>=2:
                        d.action('superarmor_request',seconds=seconds)
                        d.cooldown(ZUIYIN,delta_ms=-23000)
            return
        pending=d.status('drunken_counter_pending')
        parry=(d.context.get('branch')=='parry_counter'and pending
               and pending.get('flow')==d.context.get('flow')and pending.get('generation')==d.context.get('generation'))
        if branch=='counter_followup':
            d.action('cleanse_control_request',kinds=['suppression'],skill=ZUIYIN)
            _cc(d,'airborne',area_request=True)
        count=_count(d,'target_count',minimum=1)if parry else None
        if parry and count is not None:
            key='drunken_parry_count:'+_key(d);previous=d.own['counters'].get(key,0)
            if count>previous:
                before=min(26,8+3*(previous-1))if previous else 0
                d.cooldown(ZUIYIN,delta_ms=-(min(26,8+3*(count-1))-before)*1000)
                d.own['counters'][key]=count
                if previous==0 and d.selected(13110001):
                    d.set_status('lixian_range',LOCAL_RULES['drunken_wuqu_range_seconds'],range_add_cm=700)
        if parry and d.once('drunken_parry_target:'+_key(d)+':'+str(_target(d))):
            _cc(d,'airborne')
    elif root==BENLEI:
        if _segment(d,BENLEI)==3 and d.once('benlei_third:'+_key(d)):
            d.change(10,50)
            if HUWEI in d.profile['skills']:d.cooldown(HUWEI,reset=True)
    elif root==HUWEI:
        if d.once('huwei_gain:'+_key(d)):d.change(9,25)
        if(d.context.get('target_knocked_down')is True or d.context.get('target_airborne')is True
           or d.status('sprint')or d.context.get('sprinting')is True or d.context.get('eagle_escape')is True):_cc(d,'airborne',area_request=True)
    drinking=meta.get('drinking')or d.context.get('drinking_triggered')is True
    if root==PISHAN and drinking and d.context.get('killed')is True:
        if _fact(d,'target_is_elite')is True and d.once('execute_elite:'+_key(d)+':'+str(_target(d))):
            d.heal(LOCAL_RULES['elite_execute_heal_percent'])
            if 4 in d.powers:d.change(4,LOCAL_RULES['elite_execute_xp'])
            else:d.action('requires_fact',fact='powers.4',effect='xp_not_fabricated')
            d.cooldown(root,reset=True)
    if d.context.get('last_phase')is True and root==BAILIE:
        old=d.remove_status('bailie_active')
        if old:d.action('end_sequence_control_immunity',cause_skill=root,cast_key=old.get('cast_key'),reason='actual_sequence_finished')


def _incoming(d):
    if d.status('retreat_immunity'):
        d.modify('damage_multiplier',.1,operation='multiply')
        d.action('control_immunity_request',seconds=LOCAL_RULES['retreat_window_seconds'],local_damage90percent_policy=True)
    channel=d.status('nusao_channel')
    if channel and d.now<channel['guard_until']:
        d.modify('damage_multiplier',.8,operation='multiply')
    parry=d.status('drinking_parry')
    if not parry:return
    distance=d.context.get('attack_distance')
    if(type(distance)not in(int,float)or not math.isfinite(distance)or distance<0):
        d.action('requires_fact',fact='attack_distance',effect='drinking_parry_not_assumed');return
    if(d.context.get('hit')is not True
       or _fact(d,'counterable')is not True or _target(d)is None):return
    damage=d.context.get('damage')
    if type(damage)not in(int,float)or not math.isfinite(damage)or damage<0:return
    d.remove_status('drinking_parry')
    d.action('cancel_incoming_damage',amount=damage,cause_skill=ZUIYIN)
    if d.context.get('attack_has_control')is True:d.action('cancel_incoming_control',cause_skill=ZUIYIN)
    d.set_status('drunken_counter_pending',3,flow=parry['flow'],generation=parry['generation'])
    d.action('sequence_request',skill=ZUIYIN,branch='parry_counter',hits=1,
             flow=parry['flow'],generation=parry['generation'],
             local_fallback_coefficient_root=HUWEI,original_permission_required=True)


def evaluate(event,profile,state,context):
    if profile.get('id')!=CAREER:return None
    if event not in('cast','hit','incoming','tick','before_damage','reset'):return None
    if event in('cast','hit','before_damage')and context.get('root')not in ROOTS:return None
    if event=='cast'and context.get('root')not in profile.get('skills',()):raise ValueError('Gaibang requires current learned root')
    if event=='cast'and context.get('root')==PASSIVE:raise ValueError('Gaibang passive is not an active cast')
    before=copy.deepcopy(state.get(NAMESPACE,{}).get(str(CAREER),{}))
    d=_init(event,profile,state,context)
    if d.duplicate:return finish_causal_sources(d)
    if event in('cast','hit','incoming','before_damage')and d.original.get(0,(1,1))[0]==0:
        if event=='cast':raise ValueError('Dead Gaibang cannot cast')
        return None
    if event=='cast'and not d.once('authenticated_cast:'+_request_key(d)):
        d.duplicate=True;return finish_causal_sources(d)
    if event=='reset':
        d.own['statuses'].clear();d.own['counters'].clear();d.own['once'].clear()
        d.action('clear_career_transients',career=CAREER,reason='explicit_reset')
    elif event=='cast':_cast(d)
    elif event=='hit':_hit(d)
    elif event=='before_damage':_before_damage(d)
    elif event=='incoming':_incoming(d)
    elif event=='tick':
        for name,value in before.get('statuses',{}).items():
            if d.now>=value.get('until',0)and name in('retreat_immunity','bailie_active','nusao_channel'):
                d.action('end_sequence_control_immunity',reason=name,cast_key=value.get('cast_key'),
                         cause_skill={'retreat_immunity':DAOTI,'bailie_active':BAILIE,'nusao_channel':NUSAO}[name])
    return finish_causal_sources(d)
