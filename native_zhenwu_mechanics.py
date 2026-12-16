"""Unwired career0 description mechanics, solely through the shared Draft API.

Original thirteen root/eighteen Knack descriptions supply explicit numbers.
Missing short windows reuse the existing Entry0.8s hold,2s control and5s Buff
fallback. The explicit local large/fast Dingli policies are50% once and10% per
observed second; array radius reuses the retained400cm Zhenwu driver range.
These are offline rules, not recovered original server formulas.

No shadow, movement, damage quote, Store, timer, packet or profile owner is
created. Actions must be validated/materialized by the existing combat owner.
Unknown geometry, hit, immunity, target or pre-existing-effect facts never
become a successful control/driver/critical claim implicitly.
"""
from __future__ import annotations

import math
from native_career_mechanic_state import Draft,profile_fingerprint,selected_knack
from native_career_incoming_sources import finish as finish_causal_sources
from native_first_jump import FIRST,FIXED

CAREER=0
ROOTS=frozenset((18101001,18102001,18103001,18105001,18106001,18108001,
    18109001,18109501,18110001,18112101,18114001,18116001,18117001,18150001,18150010))
DRIVER_PARENTS=frozenset((18101001,18103001,18105001,18108001))
EMPOWERED=frozenset((18103001,18105001,18108001))
CLOUD_BODY_ROOTS=frozenset((18103001,18105001))
# The offline low-air boundary follows the original first jump height.
CLOUD_BODY_MAX_HEIGHT_CM=int(FIXED[FIRST][1][1])
YIN_HITS=frozenset((18101001,18105001,18108001))
YIN=9;YANG=10;DINGLI=3;MANA=1
SHORT=5.;CONTROL=2.;COUNTER=.8;ARRAY_RADIUS=400.;LIYUAN_DELIVERY=1.
WUJI_WEIMING_RANGE_STATUS="wuji_wuqu_weiming_range"
WUJI_WEIMING_RANGE_SECONDS=2.5
# User-authorized LOCAL policy: the missing native Wuji Qisha coefficient is 2x NPC HP damage.
WUJI_QISHA_NPC_HP_DAMAGE_MULTIPLIER=2.
# User-authorized LOCAL distance: Pojun doubles the existing 300cm NPC knockback.
WUJI_POJUN_KNOCKBACK_CM=600
# User-authorized LOCAL area: reuse the existing 400cm Zhenwu area radius.
HEGUANG_POJUN_FIRST_RADIUS_CM=400
HEGUANG_POJUN_FIRST_POLICY='LOCAL empowered Heguang Pojun first actual hit;400cm radius and2s knockup'
# Existing offline charge restores 10% Dingli per second; apply the described Wuqu rate increase.
SHOUZHONG_DINGLI_BASE_PERCENT=10.
SHOUZHONG_WUQU_REGEN_MULTIPLIER=1.33
# User-authorized LOCAL Yang decay: one layer per minute in combat, ten times slower out of combat with Pojun.
YANG_DECAY_COMBAT_SECONDS=60.
POJUN_YANG_DECAY_OUT_OF_COMBAT_MULTIPLIER=10.
# 普通反击 18110401 的近身上限。阵内强化反制 18110701 使用 ARRAY_RADIUS。
SHANGSHAN_COUNTER_RANGE_CM=500
# 原追打 18110201 的选取范围，以及动作 18110202 的趋近距离。
SHANGSHAN_PURSUIT_RANGE_CM=2500
SHANGSHAN_PURSUIT_HEIGHT_CM=300
SHANGSHAN_PURSUIT_STOP_CM=100
POLICY='offline-zhenwu-current-description-mechanics-v1'
KNACK={44102:18112100,44103:18112200,44104:18112300,
       44302:18102100,44303:18102200,44304:18102300,
       44502:18105100,44503:18105200,44504:18105300,
       44702:18114100,44703:18114200,44704:18114300,
       44902:18108100,44903:18108200,44904:18108300,
       45002:18109501,45003:18109601,45004:18109701}


def _selected(d,kid):return d.selected(KNACK[kid])


def heguang_driver_count(profile,*,empowered=False):
    if selected_knack(profile,KNACK[44904]):
        # 18108300 门派武功长提示：普通同步一道，冲盈持续释放多道。
        return 9 if empowered else 1
    return 9 if selected_knack(profile,KNACK[44902]) else 6


def attack_passives(profile,yang):
    if yang<1 or 18116001 not in profile.get('skills',()):return
    if selected_knack(profile,KNACK[44302]):
        yield 'zhixiang.wuqu','internal_attack_multiplier',1.08,'multiply'
    if selected_knack(profile,KNACK[44303]):
        yield 'zhixiang.qisha','crit_add',.08,'add'


def _number(value,label,*,nonnegative=True):
    if type(value)not in(int,float)or not math.isfinite(value)or nonnegative and value<0:
        raise ValueError('Owned Zhenwu '+label+' fact unavailable')
    return value


def _int(value,label,*,minimum=0):
    if type(value)is not int or value<minimum:raise ValueError('Owned Zhenwu '+label+' fact unavailable')
    return value


def _target(d,key='target'):
    value=d.context.get(key)
    if type(value)is not int or value<=0 or value==d.actor:
        raise ValueError('Owned Zhenwu '+key+' required')
    return value


def _key(d,root=None,*,parent=False):
    if parent:
        flow=_int(d.context.get('driver_parent_flow'),'driver parent flow')
        generation=_int(d.context.get('driver_parent_generation'),'driver parent generation')
    else:
        flow=_int(d.context.get('flow'),'flow');generation=_int(d.context.get('generation'),'generation')
    return str(root if root is not None else d.root)+':'+str(generation)+':'+str(flow)


def _position(value):
    if not isinstance(value,(list,tuple))or len(value)!=4 or type(value[3])is not int:
        raise ValueError('Owned Zhenwu physical position/layer unavailable')
    return [_number(v,'physical coordinate',nonnegative=False)for v in value[:3]]+[value[3]]


def _inside(d,area,position_key='position'):
    position=d.context.get(position_key)
    if position is None:return None
    position=_position(position);origin=area['position']
    return position[3]==origin[3]and math.dist(position[:3],origin[:3])<=ARRAY_RADIUS


def liyuan_npc_inside(state,now,position):
    area=state.get('career_semantics',{}).get('0',{}).get('statuses',{}).get('liyuan_area')
    if not area or now>=area['until']:return False
    from native_career_target_registry import inside_radius
    return inside_radius(area['position'],position,ARRAY_RADIUS)


def _defer(d,feature,reason):d.action('defer_mechanic',feature=feature,reason=reason,policy=POLICY)


def _delegate(d,feature,owner,**values):
    d.handled.add(feature);d.action('delegate_mechanic',feature=feature,owner=owner,**values)


def _control(d,feature,target,control,seconds=CONTROL,*,fact='target_control_immune'):
    immunity=d.context.get(fact)
    if type(immunity)is not bool:
        _defer(d,feature,'actual control immunity fact unavailable');return
    d.handled.add(feature)
    d.action('control_resisted'if immunity else'control',feature=feature,target=target,
             control=control,seconds=seconds,owner_must_revalidate=True)


def wuji_qisha_active(lease,target,generation,now):
    return bool(lease and type(generation)is int and lease['source']==18102001
                and lease['target']==target and lease.get('target_generation')==generation and now<lease['until'])


def _mod(d,feature,field,value,*,operation='multiply'):
    if feature in d.context.get('already_applied_features',()):
        _delegate(d,feature,'existing selected-scalar/event owner',already_applied=True);return
    d.modify(field,value,operation=operation);d.handled.add(feature)


def _fill(d,index):
    current,maximum=d.pair(index);return d.change(index,maximum-current)


def _empowered(d,root=None,*,parent=False):
    root=d.root if root is None else root
    if root==18103001 and d.context.get('zhenwu_empowered_combo')is True:return True
    if root==18108001 and 'zhenwu_empowered_heguang'in d.context:
        return d.context['zhenwu_empowered_heguang']is True
    if root==18105001 and 'zhenwu_empowered_daosheng'in d.context:
        return d.context['zhenwu_empowered_daosheng']is True
    if root==18103001 and d.context.get('manual_combo_key'):
        return d.status('empowered:'+d.context['manual_combo_key'])
    return d.status('empowered:'+_key(d,root,parent=parent))


def _cast(d):
    if d.context.get('accepted')is not True:raise ValueError('Owned accepted Zhenwu cast required')
    if d.root not in d.profile.get('skills',()):raise ValueError('Learned Zhenwu root required')
    root=d.root
    if root==18108001 and not d.context.get('target'):
        from native_player_combat_heguang import pojun_area_enabled
        if not pojun_area_enabled(d.profile):raise ValueError('target_required')
    if root in CLOUD_BODY_ROOTS and d.context.get('original_native_is_air') is True:
        height=d.context.get('native_height')
        if height is None:raise ValueError('zhenwu_cloud_body_height_unavailable')
        if height>CLOUD_BODY_MAX_HEIGHT_CM:raise ValueError('zhenwu_cloud_body_height')
    if root==18109001:
        if d.pair(YANG)[0]<3:raise ValueError('Chongying requires three original Yang layers')
        d.set_status('chongying_armed',86400,policy='existing offline scene-lease86400s;nooriginal tooltip duration')
        d.action('status',feature='chongying.arm',active=True,status='chongying')
        d.action('allow_controlled_cast',feature='chongying.arm',states=['suppression','airborne'])
        d.handled.add('chongying.arm');return
    if root in EMPOWERED and d.status('chongying_armed'):
        d.spend(YANG,3);d.remove_status('chongying_armed')
        key=d.context['manual_combo_key']if root==18103001 and d.context.get('manual_combo_key')else _key(d)
        d.set_status('empowered:'+key,SHORT,root=root,flow=d.context['flow'],generation=d.context['generation'])
        d.action('status',feature='chongying.consume',active=False,status='chongying')
        _delegate(d,'chongying.delegate','native_zhenwu_window/native_zhenwu_shadow/native_entry owned phases',
                  root=root,mode='empowered',new_child_permission=False)
        if root==18105001:d.action('selection_range_add',feature='chongying.daosheng_range',distance_cm=500)
        if root==18108001:
            d.action('sequence_request',feature='chongying.heguang_waves',hits=3,per_hit_multiplier=1,
                     policy='LOCAL three original18108001 sword-energy phases;retain existing0.8s Entry interval;not recovered official count')
        d.handled.add('chongying.consume')
    if root==18105001:
        d.action('movement',feature='daosheng.approach',mode='rush_to_target',target=_target(d),
                 maximum_range_cm=2500 if _empowered(d)else 2000,stop_distance_cm=200)
        d.handled.add('daosheng.approach')
    if root==18103001 and d.context.get('actual_manual_input'):
        d.action('movement',feature='weiming.circle',mode='zhenwu_orbit_target',target=_target(d),
                 input_segment=d.context['input_segment'])
    if root==18102001:
        parent=d.context.get('driver_parent_root')
        if parent not in DRIVER_PARENTS:raise ValueError('Original accepted driver parent fact required')
        paid=d.context.get('legacy_driver_yin_cost_applied')
        amount=d.context.get('explicit_local_driver_yin_cost')
        if paid is False and type(amount)is int and amount>0:
            d.spend(YIN,amount);d.handled.add('driver.explicit_local_yin_cost')
        elif paid is True:_delegate(d,'driver.yin_cost','existing original/approved cost owner',duplicate_cost=False)
        else:_defer(d,'driver.yin_cost','original cost amount unproved;explicit existing/local owner amount required')
        _delegate(d,'driver.existing','native_zhenwu_window/native_zhenwu_dungeon/native_zhenwu_shadow',
                  parent=parent,keep_owned_direction=True,keep_damage_owner=True,new_child_permission=False)
        if parent==18108001:
            _delegate(d,'heguang.driver_count','existing original driver phase owner',
                      count=heguang_driver_count(d.profile,empowered=d.context.get('heguang_driver_empowered') is True),
                      only_actual_owned_phases=True)
        return
    if root==18109501:
        array=d.status('shouzhong_array')
        if array:
            if d.now<array['ready_at']:
                array['ready_at']=d.now;array['until']=d.now+20
                array['visual_ready']=True
                d.own['statuses']['shouzhong_array']=array
                d.action('zhenwu_array_ready',feature='shouzhong.ready',seconds=20)
                d.action('allow_recast',feature='shouzhong.early',root=root,bypass_base_cooldown=True,once=True)
                d.handled.add('shouzhong.early')
            else:_defer(d,'shouzhong.recast','array already charged;enter original area to claim')
            return
        from native_zhenwu_array_damage import SHADOW_SLOT
        d.set_status('shouzhong_array',30,ready_at=d.now+10,position=_position(d.context.get('position')),
                     shadow_actor=d.context.get('presentation_puppets',{}).get(SHADOW_SLOT),
                     next_tick=d.now+1,cast_key=_key(d),policy='original10s charge plus20s maximum wait')
        d.action('area_marker',feature='shouzhong.array',position=d.context['position'],radius_cm=ARRAY_RADIUS,seconds=30)
        d.action('clear_control',feature='shouzhong.start',target=d.actor,
                 states=['dingli_broken','rumengyin'],remove_dingli_break=True)
        if 18110001 in d.profile['skills']:d.cooldown(18110001,delta_ms=-7000)
        d.action('allow_controlled_cast',feature='shouzhong.start',states=['suppression','airborne'])
        injury=d.context.get('internal_injury_attack_delta')
        if injury is not None and d.context.get('internal_injury_present')is True:
            amount=_number(injury,'injury-to-inner-attack conversion')
            d.set_status('reversed_injury',SHORT,amount=amount)
            if 'internal_injury_lease_keys'in d.context:
                d.action('reverse_internal_injury',feature='shouzhong.injury',target=d.actor,
                         leases=d.context['internal_injury_lease_keys'])
            else:
                bid=_int(d.context.get('internal_injury_buff_id'),'actual injury Buff ID',minimum=1)
                d.action('remove_owned_debuff',feature='shouzhong.injury',target=d.actor,buff_id=bid)
            d.handled.add('shouzhong.injury')
        else:_defer(d,'shouzhong.injury','actual injury presence and amount/type conversion need owned facts')
        d.handled.add('shouzhong.array');return
    if root==18110001:
        pursuit=d.status('shangshan_pursuit')
        if pursuit:
            target=_target(d)
            if target!=pursuit['target']:raise ValueError('Shangshan pursuit target changed')
            if d.context.get('pursuit_owner_eligible')is not True:
                raise ValueError('Fresh owning pursuit geometry/admission required')
            d.remove_status('shangshan_guard')
            d.remove_status('shangshan_pursuit');_fill(d,DINGLI)
            if 'original_incoming_event' in pursuit:
                d.action('zhenwu_shangshan_pursuit_buffs',incoming_event=pursuit['original_incoming_event'],active=False)
            d.action('clear_control',feature='shangshan.pursuit',target=d.actor,states=['dingli_broken'],remove_dingli_break=True)
            d.action('allow_recast',feature='shangshan.pursuit',root=root,bypass_base_cooldown=True,once=True)
            _delegate(d,'shangshan.pursuit','existing movement/native-skill owner',target=target,
                      mode='original_counter_pursuit',new_child_permission=False,
                      maximum_range_cm=SHANGSHAN_PURSUIT_RANGE_CM,maximum_height_cm=SHANGSHAN_PURSUIT_HEIGHT_CM,
                      stop_distance_cm=SHANGSHAN_PURSUIT_STOP_CM)
            return
        array=d.status('shouzhong_array');inside=_inside(d,array)if array else False
        if inside is None:_defer(d,'shangshan.array','fresh owner position unavailable')
        enhanced=inside is True
        d.set_status('shangshan_guard',COUNTER,cast_key=_key(d),enhanced=enhanced,triggered=False,restored=False)
        d.handled.add('shangshan.guard')
        if enhanced:
            if d.context.get('controlled')is True:
                d.action('clear_control',feature='shangshan.array',target=d.actor,states=['suppression'])
            d.action('control_area',feature='shangshan.array',control='suppression',seconds=CONTROL,
                     origin=d.context['position'],radius_cm=ARRAY_RADIUS)
            d.handled.add('shangshan.array')
            d.remove_status('shangshan_pursuit')
            guard=d.own['statuses']['shangshan_guard'];guard['triggered']=True
        return
    if root==18106001:
        d.set_status('liyuan_area',4,position=_position(d.context.get('position')),next_tick=d.now+1,cast_key=_key(d))
        d.action('clear_control',feature='liyuan.escape',target=d.actor,states=['suppression','airborne'])
        _delegate(d,'liyuan.escape','existing original motion owner',mode='original_backstep',new_child_permission=False)
        d.action('control_area',feature='liyuan.control',control='suppression',seconds=4,
                 origin=d.context['position'],radius_cm=ARRAY_RADIUS,disable_qinggong=True)
        d.handled.update(('liyuan.control','liyuan.seal'))
        d.handled.add('liyuan.area');return
    if root==18114001:
        target=_target(d)
        eligible=(d.context.get('player_wuji_qualified')is True if d.context.get('target_is_player')is True
                  else wuji_qisha_active(d.status('wuji_eligible:'+str(target)),target,
                      d.context.get('target_generation'),d.now))or d.context.get('target_airborne')is True
        if not eligible:
            raise ValueError('Wuji needs actual airborne or owned Qisha eligibility')
        if _selected(d,44702):
            d.set_status(WUJI_WEIMING_RANGE_STATUS,WUJI_WEIMING_RANGE_SECONDS,started=d.now)
        d.action('movement',feature='wuji.approach',mode='rush_to_target',target=target,
                 maximum_range_cm=1000,stop_distance_cm=0)
        if d.context.get('wuji_hit_gain_owner')is True:
            d.action('resource_owner_claim',pools=[YIN],suppress_duplicate_cost_extra=True)
        else:
            _delegate(d,'wuji.legacy_yin','native_entry_skills original18114001 CostExtra Yin -10',
                      reason='Explicit hit owner required to transfer the original accepted-cast gain')
    if root==18112101:
        # 原物理18112301对18112401的DF_CASTLENGTH +1000ms保留破军第四秒。
        seconds=4 if _selected(d,44103) or _selected(d,44104) else 3
        d.set_status('guixuan_area',seconds)
        d.action('authorized_effect_duration',feature='guixuan.duration',root=root,seconds=seconds)
        if _selected(d,44103):
            _delegate(d,'guixuan.qisha_motion','existing native skill/motion owner',mode='forward_gathering_sword_energy',new_child_permission=False)
    if root==18117001:
        _delegate(d,'tiandi.xp','existing Entry/private/public accepted XP and damage transaction',duplicate_cost=False,new_child_permission=False)
    if root in(18101001,18103001,18105001,18108001):
        _delegate(d,'base.root:'+str(root),'existing Entry/Skills owned actual phases and quote',new_child_permission=False)


def applies_longzhu_external_defense(root, phase):
    from native_zhenwu_shouzhong_swords import DAFA, LEAVES as SWORD_LEAVES
    return root==18112101 or root==DAFA and phase not in SWORD_LEAVES


def _hit(d):
    if d.root not in d.profile.get('skills',()):raise ValueError('Learned Zhenwu impact root required')
    if d.context.get('hit')is not True:raise ValueError('Owned actual Zhenwu hit required')
    target=_target(d);ordinal=_int(d.context.get('ordinal'),'impact ordinal',minimum=1)
    cast=_key(d)
    # 当前门派描述作为离线契约；新心元仅改表现，不伪造旧九级进度。
    if applies_longzhu_external_defense(d.root,d.context.get('phase')):
        d.action('target_stat_modifier',feature='longzhu.external_defense',target=target,
                 seconds=6,modifiers={'external_defense_multiplier':.91})
        d.handled.add('longzhu.external_defense')
    elif d.root==18103001:
        d.action('stat_lease',feature='longzhu.hit_rate',target=d.actor,seconds=2,
                 modifiers={'hit_rate_add':.09})
        d.handled.add('longzhu.hit_rate')
        from native_player_combat_weiming import final_body_status_ms
        timing=final_body_status_ms(d.context)
        if timing and d.context.get('target_is_player') is False and d.context.get('killed') is False:
            _control(d,'weiming.final_body',target,'knockup',timing[0]/1000)
    elif d.root==18108001:
        d.change(DINGLI,5);d.handled.add('longzhu.dingli5')
    if d.root in YIN_HITS and d.once('yin:'+cast+':'+str(ordinal)):
        d.change(YIN,10);d.handled.add('queyin.hit10')
    if d.root==18114001:
        if d.context.get('legacy_yin_gain_applied')is False:
            if d.once('yin:'+cast+':'+str(ordinal)):d.change(YIN,10)
            d.handled.add('wuji.hit10_after_owner_transfer')
        else:_delegate(d,'wuji.legacy_yin','existing original CostExtra owner',duplicate_gain=False)
        if (_selected(d,44704) and d.context.get('target_is_player') is False
                and d.context.get('killed') is False):
            d.action('control',feature='wuji.pojun_knockback',target=target,control='knockback',
                     seconds=CONTROL,distance_cm=WUJI_POJUN_KNOCKBACK_CM,
                     policy='LOCAL Wuji Pojun600cm;not recovered original distance',owner_must_revalidate=True)
            d.handled.add('wuji.pojun_knockback')
    if d.root==18102001:
        parent=d.context.get('driver_parent_root')
        if parent not in DRIVER_PARENTS or d.context.get('shadow_hit')is not True:
            raise ValueError('Actual existing shadow impact and original parent required')
        if parent==18101001:_control(d,'daofa.driver_knockup',target,'knockup')
        if parent==18108001:
            slash = f'heguang_hit:{cast}:{ordinal}'
            if d.once(f'{slash}:{target}'):
                d.change(DINGLI,5);d.handled.add('longzhu.dingli5')
                if (_selected(d,44904) and d.context.get('target_is_player') is False
                        and d.context.get('killed') is False):
                    from native_player_combat_heguang import FIRST_SLOW_MS
                    d.action('debuff',feature='heguang.pojun_shadow_slow',target=target,milliseconds=FIRST_SLOW_MS)
            if ordinal==1 and not _selected(d,44904) and d.once(slash):
                _control(d,'heguang.first',target,'knockdown')
        elif d.once('yang:'+cast):d.change(YANG,1);d.handled.add('driver.yang')
        if parent==18105001 and _selected(d,44503):
            if d.context.get('target_super_armor')is True:
                d.set_status('wuji_eligible:'+str(target),SHORT,target=target,target_generation=d.context.get('target_generation'))
                d.action('status',feature='daosheng.qisha',target=target,status='wuji_eligible',seconds=SHORT)
                d.handled.add('daosheng.qisha')
            elif type(d.context.get('target_super_armor'))is not bool:_defer(d,'daosheng.qisha','actual super-armor fact missing')
        return
    if d.root==18105001:
        if _empowered(d):_control(d,'chongying.daosheng_suppress',target,'suppression')
        elif d.context.get('target_dingli_broken')is True:_control(d,'daosheng.suppress',target,'suppression')
        if _selected(d,44502):
            d.action('debuff',feature='daosheng.wuqu',target=target,effect='cannot_block',seconds=3)
            d.handled.add('daosheng.wuqu')
        if _selected(d,44504)and d.context.get('drinking_triggered')is True:
            d.set_status('daosheng_pojun_block',20)
            d.action('clear_control',feature='daosheng.pojun',target=d.actor,states=['dingli_broken'])
            d.handled.add('daosheng.pojun')
        if d.context.get('killed')is True:
            if d.context.get('target_is_elite')is True:
                d.cooldown(18105001,reset=True)
                _delegate(d,'daosheng.drinking_kill','existing actual kill reward/resource owner',
                          recover_hp=True,recover_small_xp=True,amounts_not_invented=True)
            elif type(d.context.get('target_is_elite'))is not bool:_defer(d,'daosheng.drinking_kill','actual elite kind missing')
    if d.root==18112101 and not _selected(d,44104):
        if _guixuan_qisha_armored_npc(d):
            d.change(YIN,10)
            if d.once('guixuan_follow:'+cast) and d.context.get('killed') is False:
                d.set_status('guixuan_follow:'+cast,5,actor=target,generation=d.context['target_generation'])
        if _selected(d,44102)and ordinal==1:
            if d.once('guixuan_control:'+cast+':'+str(target)):
                d.once('guixuan_control:'+cast)
                _control(d,'guixuan.wuqu_first',target,'suppression')
        elif(d.context.get('defer_guixuan_single') is not True
             and type(d.context.get('target_count'))is int and d.context['target_count']==1 and d.once('guixuan_control:'+cast)):
            _control(d,'guixuan.single',target,'knockdown')
    if d.root==18108001 and _empowered(d):
        if _selected(d,44904) and d.once('heguang_pojun_first_area:'+cast):
            center=d.context.get('target_position')
            if center is None:
                _defer(d,'heguang.pojun_first_area','actual first-hit position missing')
            else:
                d.action('control_area',feature='heguang.pojun_first_area',control='knockup',seconds=CONTROL,
                         origin=_position(center),radius_cm=HEGUANG_POJUN_FIRST_RADIUS_CM,
                         policy=HEGUANG_POJUN_FIRST_POLICY)
                d.handled.add('heguang.pojun_first_area')
        if d.context.get('heguang_replacement') is True:return
        if ordinal==1 and d.context.get('target_is_player') is False and d.context.get('killed') is False:
            from native_player_combat_heguang import FIRST_SLOW_MS
            d.action('debuff',feature='chongying.heguang_slow',target=target,milliseconds=FIRST_SLOW_MS)
        if d.context.get('last_phase') is True:
            if not d.context['killed']:
                from native_player_combat_heguang import LAST_HITUP_MS
                _control(d,'chongying.heguang_last',target,'knockup',LAST_HITUP_MS[0]/1000)
        elif type(d.context.get('last_phase'))is not bool:_defer(d,'chongying.heguang_last','actual last phase fact missing')


def _guixuan_qisha_armored_npc(d):
    return (_selected(d,44103) and d.context.get('target_is_player') is False
            and d.context.get('target_super_armor') is True)


def guixuan_pojun_multiplier(player_count):
    from native_zhenwu_fusion import pojun_second_multiplier
    # LOCAL：归玄人数增伤复用已授权的大驱影破军档位；原归玄长提示未给出系数。
    return pojun_second_multiplier(player_count)


def _before_damage(d):
    if d.root not in d.profile.get('skills',()):raise ValueError('Learned Zhenwu damage root required')
    target=_target(d)
    from native_zhenwu_shouzhong_swords import DAFA, LEAVES as SWORD_LEAVES
    if d.root==DAFA and d.context.get('phase') in SWORD_LEAVES:
        players=d.context['target_player_count']
        if players>1:
            from native_zhenwu_fusion import pojun_second_multiplier
            # The sword tooltip supplies ordering by player count. Use the existing
            # offline Pojun tiers until this skill's native numerical tiers are known.
            _mod(d,'shouzhong.sword_player_count','damage_multiplier',pojun_second_multiplier(players))
    if d.root==18103001:
        _delegate(d,'weiming.base_combo','native_entry_skills/native_career_enhancements',new_child_permission=False)
    if d.root==18102001:
        parent=d.context.get('driver_parent_root')
        if parent not in DRIVER_PARENTS or d.context.get('shadow_hit')is not True:
            raise ValueError('Existing owned shadow damage event required')
        if parent==18103001:
            if _empowered(d,parent,parent=True):_mod(d,'chongying.weiming','damage_multiplier',2.)
        else:_delegate(d,'driver.coefficients','existing authorized original leaf/damage quote',extra_synthetic_hit=False)
        if parent==18108001 and d.context.get('target_is_player') is False and _selected(d,44903):
            _mod(d,'heguang.qisha_npc_damage','hp_damage_multiplier',2.)
    if d.root==18108001 and _selected(d,44904):
        from native_player_combat_heguang import pojun_area_multiplier
        _mod(d,'heguang.pojun_body_player_count','damage_multiplier',pojun_area_multiplier(d.context['target_player_count']))
    if d.root==18108001 and _empowered(d) and d.context.get('heguang_replacement') is not True:
        distance=_number(d.context.get('attack_distance'),'actual attack distance')
        from native_player_combat_heguang import EMPOWERED_IMPACT_RANGE_CM
        _mod(d,'chongying.heguang_distance','damage_multiplier',1+min(1,distance/EMPOWERED_IMPACT_RANGE_CM))
        d.handled.add('offline_distance_linear_1_to_2;not_original_formula')
        if d.context.get('last_phase')is True:
            _mod(d,'chongying.heguang_last_dingli','dingli_damage_multiplier',2.)
            d.handled.add('LOCAL final sword-energy Dingli2x;not recovered official coefficient')
    if d.root==18112101:
        if _guixuan_qisha_armored_npc(d):
            _mod(d,'guixuan.qisha_armored_damage','hp_damage_multiplier',2)
        if _selected(d,44104):
            _mod(d,'guixuan.pojun_damage','damage_multiplier',guixuan_pojun_multiplier(d.context.get('target_player_count',0)))
            d.handled.add('LOCAL:guixuan.pojun_player_count=fusion_pojun_tiers;not-original-coefficient')
        if _selected(d,44102):
            applied=d.context.get('reading_time_scalar_applied')
            if applied is False:
                base=_number(d.context.get('reading_time_base_ms'),'unmodified reading time')
                _mod(d,'guixuan.wuqu_reading','reading_time_ms',max(0,base-300),operation='replace')
            elif applied is True:_delegate(d,'guixuan.wuqu_reading','native_career_enhancements existing field1 -300ms',duplicate_apply=False)
            else:_defer(d,'guixuan.wuqu_reading','original scalar consumption fact unavailable')
    if d.root==18114001:
        if _selected(d,44703):
            target_is_player=d.context.get('target_is_player')
            if target_is_player is False:
                _mod(d,'wuji.qisha_npc_damage','hp_damage_multiplier',WUJI_QISHA_NPC_HP_DAMAGE_MULTIPLIER)
                d.handled.add('LOCAL:wuji.qisha_npc_hp_damage=2x;not-original-coefficient')
            elif target_is_player is not True:
                _defer(d,'wuji.qisha_npc_damage','actual NPC/player target classification unavailable')
        if _selected(d,44704):
            if d.context.get('effect_owners',{}).get('drinking')=='existing':d.handled.add('wuji.pojun_drinking')
            else:_delegate(d,'wuji.pojun_drinking','existing elite-finisher owner',enabled=True)
    if d.root==18110001 and d.context.get('is_counterattack')is True:
        counter=d.status('counter_damage')
        if not counter or counter['target']!=target:raise ValueError('Owned current counterattack target lease required')
        if counter['super_armor']:_mod(d,'shangshan.jingangsui','damage_multiplier',2.)
    for feature,field,value,operation in attack_passives(d.profile,d.pair(YANG)[0]):
        _mod(d,feature,field,value,operation=operation)
    injury=d.status('reversed_injury')
    if injury:_mod(d,'shouzhong.injury_active','internal_attack_add',injury['amount'],operation='add')
    if d.root==18105001:
        if d.context.get('shouzhong_qisha_marked') is True and _empowered(d):
            from native_zhenwu_array_damage import DAOSHENG_MULTIPLIER
            _mod(d,'shouzhong.qisha_daosheng','hp_damage_multiplier',DAOSHENG_MULTIPLIER)
        _delegate(d,'daosheng.drinking','existing original20percent HP/100percent extra/critical admission owner',
                  do_not_duplicate_drinking=True)


def _incoming(d):
    _number(d.context.get('damage'),'actual incoming damage')
    if 18116001 in d.profile.get('skills',()):
        layers=d.pair(YANG)[0]
        _mod(d,'zhixiang.yang_defense','physical_def_multiplier',1+layers*.05)
        if layers>=1 and _selected(d,44304):_mod(d,'zhixiang.pojun','neigong_def_multiplier',1.03)
    if d.status('daosheng_pojun_block'):
        _mod(d,'daosheng.pojun_block','block_chance_override',1,operation='replace')
    area=d.status('liyuan_area')
    if area and _inside(d,area)is True:
        if d.context.get('liyuan_guard_owned_active')is True:
            if d.context.get('pierces_immunity')is False:
                _mod(d,'liyuan.ward','damage_multiplier',0,operation='replace')
                d.action('prevent_damage',feature='liyuan.ward',target=d.actor,owner_must_bypass_minimum_damage_floor=True)
                d.action('prevent_control',feature='liyuan.ward',target=d.actor)
            else:_defer(d,'liyuan.ward','actual immunity-piercing fact unavailable or attack pierces')
        else:_defer(d,'liyuan.ward','committed same-scope Liyuan array source unavailable')
    guard=d.status('shangshan_guard')
    if not guard:return
    if d.context.get('shangshan_player_guard_owned') is False:return
    if d.context.get('pierces_immunity')is not False:
        _defer(d,'shangshan.guard','actual immunity-piercing fact unavailable or attack pierces');return
    _mod(d,'shangshan.guard','damage_multiplier',0,operation='replace')
    d.action('prevent_damage',feature='shangshan.guard',target=d.actor,owner_must_bypass_minimum_damage_floor=True)
    if d.context.get('hit')is not True:return
    if not guard['restored']:
        restore=max(1,d.pair(DINGLI)[1]//2)
        overflow=restore-d.change(DINGLI,restore)
        if overflow:d.modify('shangshan_ruoshui_dingli_overflow',overflow,operation='replace')
        d.action('clear_control',feature='shangshan.ruoshui',target=d.actor,states=['dingli_broken'])
        guard['restored']=True;d.handled.add('shangshan.ruoshui')
    ranged=d.context.get('attack_is_ranged')
    if type(ranged)is not bool:
        _defer(d,'shangshan.counter','actual near/ranged attack fact unavailable')
        d.own['statuses']['shangshan_guard']=guard;return
    attacker=_target(d,'attacker')
    near=False
    if not ranged:near=_number(d.context.get('attack_distance'),'actual melee distance')<=SHANGSHAN_COUNTER_RANGE_CM
    if not guard['triggered']and near and d.context.get('counterable')is True:
        armor=d.context.get('attacker_super_armor')
        if type(armor)is not bool:
            _defer(d,'shangshan.counter','actual attacker super-armor fact unavailable')
        else:
            d.set_status('counter_damage',SHORT,target=attacker,super_armor=armor,owner_cast=guard['cast_key'])
            _delegate(d,'shangshan.counter','existing original counterattack/damage owner',target=attacker,accepted_owner_cast=guard['cast_key'])
            d.action('prevent_control',feature='shangshan.guard',target=d.actor)
            _control(d,'shangshan.counter_control',attacker,'suppression',fact='attacker_control_immune')
            if armor:_delegate(d,'shangshan.jingangsui_backstep','existing original motion owner',mode='original_counter_backstep',new_child_permission=False)
            guard['triggered']=True
    if (ranged or guard['triggered'])and not guard['enhanced']and not d.status('shangshan_pursuit'):
        d.set_status('shangshan_pursuit',SHORT,target=attacker)
        d.action('allow_recast',feature='shangshan.pursuit_window',root=18110001,seconds=SHORT,once=True,bypass_base_cooldown=True)
        d.handled.add('shangshan.pursuit_window')
    d.own['statuses']['shangshan_guard']=guard


def _tick(d):
    yang,_=d.pair(YANG)
    decay=d.status('yang_decay')
    # 冲盈挂起时保留三阳并清掉旧衰减期限，消费后重新计时。
    if yang<=0 or d.status('chongying_armed'):
        if decay:d.remove_status('yang_decay')
    else:
        in_combat=d.context.get('in_combat')
        if type(in_combat)is not bool:_defer(d,'zhenwu.yang_decay','actual owned combat state unavailable')
        else:
            interval=YANG_DECAY_COMBAT_SECONDS
            if not in_combat and _selected(d,44904):interval*=POJUN_YANG_DECAY_OUT_OF_COMBAT_MULTIPLIER
            if decay is None:
                d.set_status('yang_decay',86400,next_tick=d.now+interval,in_combat=in_combat)
                d.handled.add(f'LOCAL:zhenwu.yang_decay_interval={interval:g}s')
            elif decay['in_combat']is not in_combat:
                decay.update(next_tick=d.now+interval,in_combat=in_combat,until=d.now+86400)
                d.own['statuses']['yang_decay']=decay
                d.handled.add(f'LOCAL:zhenwu.yang_decay_interval={interval:g}s')
            elif d.now>=decay['next_tick']:
                d.change(YANG,-1)
                if d.pair(YANG)[0]<=0:d.remove_status('yang_decay')
                else:
                    decay.update(next_tick=d.now+interval,until=d.now+86400)
                    d.own['statuses']['yang_decay']=decay
                    d.handled.add(f'LOCAL:zhenwu.yang_decay_interval={interval:g}s')
            elif decay['until']-d.now<=interval:
                decay['until']=d.now+86400
                d.own['statuses']['yang_decay']=decay
    array=d.status('shouzhong_array')
    if array:
        inside=_inside(d,array)
        if inside is None:_defer(d,'shouzhong.geometry','fresh owner physical position/layer unavailable')
        if d.now>=array['ready_at']and inside is True:
            _fill(d,YIN);_fill(d,YANG);d.remove_status('shouzhong_array')
            d.action('remove_area_marker',feature='shouzhong.claim',root=18109501,source_root=18109501)
            d.handled.add('shouzhong.claim')
        elif d.now>=array['ready_at']and not array.get('visual_ready'):
            array['visual_ready']=True;d.own['statuses']['shouzhong_array']=array
            d.action('zhenwu_array_ready',feature='shouzhong.ready',seconds=array['until']-d.now,source_root=18109501)
        elif d.now<array['ready_at']and d.now>=array['next_tick']:
            qisha=_selected(d,45003)
            array['next_tick']+=math.floor(d.now-array['next_tick'])+1
            d.own['statuses']['shouzhong_array']=array
            if qisha:
                from native_zhenwu_array_damage import POLICY,RADIUS
                d.action('periodic_area_damage',feature='shouzhong.qisha',source_root=18109501,
                         coefficient_from_root=18109501,origin=array['position'],radius_cm=RADIUS,
                         shouzhong_cast=array['cast_key'],multiplier=.2,determination_multiplier=0,
                         trigger_recursive=False,coefficient_policy=POLICY)
                d.handled.add('shouzhong.qisha')
            elif inside is not None:
                from native_career_team_effects import shouzhong_dingli_inside
                if shouzhong_dingli_inside(array['position'],d.context['position']):
                    rate=SHOUZHONG_DINGLI_BASE_PERCENT
                    if _selected(d,45002):
                        rate*=SHOUZHONG_WUQU_REGEN_MULTIPLIER
                        d.handled.add('LOCAL:shouzhong.wuqu_dingli_rate=base*1.33')
                    d.change_percent(DINGLI,rate);d.handled.add('shouzhong.dingli_tick')
    area=d.status('liyuan_area')
    if area and d.now>=area['next_tick']:
        area['next_tick']+=math.floor(d.now-area['next_tick'])+1
        d.own['statuses']['liyuan_area']=area
        d.action('control_area',feature='liyuan.control',control='suppression',seconds=area['until']-d.now,
                 origin=area['position'],radius_cm=ARRAY_RADIUS,disable_qinggong=True,source_root=18106001)
        if _inside(d,area)is True:d.change(MANA,10);d.handled.add('liyuan.inner10_tick')
        elif _inside(d,area)is None:_defer(d,'liyuan.geometry','fresh physical position/layer unavailable')


def evaluate(event,profile,state,context):
    if profile.get('id')!=CAREER:raise ValueError('Zhenwu mechanics career0 only')
    if event not in('cast','hit','incoming','tick','before_damage','reset'):raise ValueError('Unknown Zhenwu mechanic event')
    before=state.get('career_semantics',{}).get('0',{}).get('statuses',{})
    d=Draft(event,profile,state,context)
    if event!='reset'and d.pair(0)[0]==0:raise ValueError('Dead Zhenwu requires existing owner reset')
    if d.duplicate:return finish_causal_sources(d)
    oldscope=d.own.get('scope')
    if event!='reset'and oldscope is not None and tuple(oldscope)!=d.scope:
        raise ValueError('Zhenwu scope changed;owner reset required')
    profile_sha=profile_fingerprint(profile)
    if event!='reset'and d.own.get('profile_sha',profile_sha)!=profile_sha:
        raise ValueError('Zhenwu profile changed;owner reset required')
    d.own['scope']=list(d.scope)
    d.own['profile_sha']=profile_sha
    if event=='reset':
        d.own.update(statuses={},once=[],counters={})
        d.action('clear_career_mechanics',career=0,reason=context.get('reason','owner reset'))
    else:
        for tag in('shouzhong_array','liyuan_area'):
            if tag in before and d.now>=before[tag]['until']:
                if event=='incoming' and d.context.get('attacker_is_player') is True:
                    # The due field remains available to the original tick owner for cleanup.
                    d.own['statuses'][tag]=before[tag]
                    continue
                d.action('remove_area_marker',feature=tag+'.expired',root=18109501 if tag=='shouzhong_array'else 18106001,
                         source_root=18109501 if tag=='shouzhong_array'else 18106001)
                if tag=='liyuan_area' and d.now<before[tag]['until']+LIYUAN_DELIVERY:
                    area=before[tag]
                    d.action('control_area',feature='liyuan.finish',control='knockup',seconds=CONTROL,
                             origin=area['position'],radius_cm=ARRAY_RADIUS,source_root=18106001,
                             delivery_until=area['until']+LIYUAN_DELIVERY)
                    if d.scope[3]==0:
                        d.own['statuses']['liyuan_finished']=dict(source=18106001,cast_key=area['cast_key'],
                            position=area['position'],triggered=d.now,until=area['until']+LIYUAN_DELIVERY)
        if event in('cast','hit','before_damage')and d.root not in ROOTS:raise ValueError('Unknown Zhenwu root')
        from native_zhenwu_fusion import evaluate as fusion_evaluate
        fusion_handled=fusion_evaluate(d,before)
        if event=='cast':
            if not fusion_handled:_cast(d)
        elif event=='hit':_hit(d)
        elif event=='incoming':_incoming(d)
        elif event=='tick':_tick(d)
        else:_before_damage(d)
    return finish_causal_sources(d)
