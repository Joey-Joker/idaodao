"""真武普通和光/微明真人主击的源方纯提案；关系授权、受方结算及安装属于上层owner。"""
from dataclasses import dataclass,replace
import copy,hashlib,math,pickle
from native_career_mechanic_dispatch import Builder
from native_career_mechanic_state import selected_knack
from native_career_damage_modifiers import bind as bind_math
from native_career_phase_sources import caster as source_caster,resolution
from native_dungeon_damage import player_from_profile
from native_career_target_registry import point
from native_entry_skills import exceeds_selection_height

from native_player_combat_skills import HEGUANG as ROOT,DAFA,WEIMING,DRIVER,DAOSHENG,WUJI,SHANGSHAN,LEAVES,CHANGSHENG_BURST,CHANGSHENG_RIGHT,CONGLONG_TAOTIE,XUEYI_WEIMAN,SHENWEI_TIGER,SHENWEI_DRAGON,SHENWEI_LIEFENG,SHENWEI_ARROW,check as check_skill
from native_player_combat_skills import TAIBAI_TIANFENG,TANGMEN_XINGYU,TANGMEN_XINGYU_FIRST,TAIBAI_YULUO,TAIBAI_HUIFENG,TAIBAI_POXUE,TAIBAI_FENGLEI,YIHUA_WUYUN,check_xingyu_segment,check_wuyun_segment
from native_player_combat_skills import SHENDAO_XIAO,SHENDAO_ZHUO,CHANGSHENG_BLOOD,CHANGSHENG_HIGH,SHENWEI_POJUN
from native_player_combat_skills import CONGLONG_HUALONG,TIANXIANG_BLOOD,CONGLONG_PULAO,CONGLONG_BAXIA
from native_player_combat_skills import CHANGSHENG_CORE,CHANGSHENG_BASIC,CHANGSHENG_RUSH,CHANGSHENG_GUARD,WUDU_BASIC,WUDU_SOUL_ROOTS,WUDU_ATTACK_ROOTS,WUDU_BLACK,WUDU_KUANGFENG
POLICY='LOCAL player ordinary Heguang/Weiming issued primary phase v2'
_SEAL=object()
_TARGET_FACTS=frozenset(('target_position','target_powers','target_hp','target_hp_before',
    'target_broken','target_dingli_broken','target_alive','target_native_status','target_state',
    'target_generation','target_scope','target_wire_position','distance','distance_cm','target_distance','attack_distance',
    'target_control_immune','target_super_armor','target_backwater_wuqu'))


def _selection_bounds(selection):
    """Resolve the authored range shape without treating a zero single-target bound as a miss.

    Daofa's three original area leaves encode their radius in ``range`` and
    intentionally leave ``distanceMax`` at zero.  Single-target leaves keep
    using the explicit distance bounds.
    """
    minimum=selection['distanceMin']
    maximum=selection['distanceMax']
    if maximum==0 and selection.get('range',0)>0:
        maximum=selection['range']
    return minimum,maximum


def _sha(value):return hashlib.sha256(pickle.dumps(value,protocol=5)).hexdigest()


def _live(owner,e,context,*,stage='prepare',root=ROOT,skill=ROOT,phase=None):
    check_skill(root,skill)
    career=8 if root in(SHENDAO_ZHUO,SHENDAO_XIAO) else 7 if root==TIANXIANG_BLOOD else 9 if root==YIHUA_WUYUN else 1 if root in(TAIBAI_TIANFENG,TAIBAI_YULUO,TAIBAI_HUIFENG,TAIBAI_POXUE,TAIBAI_FENGLEI) else 4 if root==TANGMEN_XINGYU else 2 if root in(SHENWEI_TIGER,SHENWEI_DRAGON,SHENWEI_LIEFENG,SHENWEI_ARROW,SHENWEI_POJUN) else 10 if root in(CONGLONG_TAOTIE,CONGLONG_HUALONG,CONGLONG_PULAO,CONGLONG_BAXIA) else 12 if root in(CHANGSHENG_BURST,CHANGSHENG_RIGHT,CHANGSHENG_BLOOD,CHANGSHENG_HIGH,CHANGSHENG_BASIC,CHANGSHENG_RUSH,CHANGSHENG_GUARD) else 11 if root==XUEYI_WEIMAN else 5 if root in WUDU_ATTACK_ROOTS else 0
    if stage not in('prepare','settle'):raise ValueError('真人主击源方校验阶段无效')
    if (e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=career
        or root not in e.profile['skills']or not e.handles(root)
        or getattr(e,'_career_cast_owner',None)is not owner
        or owner.c.active[0].entry_skills is not e or owner.c.profile is not e.profile
        or owner.mall.actor!=e.actor or not owner.active()):
        raise ValueError('真人主击源方必须属于当前已绑定Entry owner')
    scope=(e.actor,owner.map_id,owner.scene,0)
    if context['scope']!=scope:raise ValueError('真人主击源方场景改变')
    position=point(context['position'])
    if stage=='prepare':
        sample=owner._sample()
        if sample is None:raise ValueError('真人主击源方新鲜姿态不可用')
        current=tuple(sample['physical_position'])+(sample['position'][3],)
        if position!=point(current):raise ValueError('真人主击源方姿态改变')
    powers=dict(owner.c.active[1].bag.effect_handler.powers);powers.update(owner.store.state.powers)
    powers={i:tuple(v)for i,v in powers.items()}
    if powers!={i:tuple(v)for i,v in context['powers'].items()}or powers[0][0]<=0:
        raise ValueError('真人主击源方资源改变或已死亡')
    target=context['target']
    if type(target)is not int or target==e.actor or target<=0 or (target>>48)&15!=1:
        raise ValueError('真人主击需要另一个真实玩家RID；此检查不授予敌对关系')
    target_position=point(context['target_position'])
    row=e.stage_row(root,skill)
    if root==SHENDAO_ZHUO:
        from native_career_support_damage_source import project
        from native_career_sequence import resolve_phase_row
        row=project(e,root,row) if phase is None else resolve_phase_row(e,phase,context)
    if root==WUDU_BASIC:
        if phase is None:
            from native_wudu_description_source import active_pojun_stealth
            from native_wudu_fusion import pojun_shadow_row
            if not active_pojun_stealth(e,e.clock()) or not owner.c.active[0].wudu_advanced._active(171113,e.clock()):
                raise ValueError('真人影刺需要有效的破军潜行')
            row=pojun_shadow_row(row)
        else:
            from native_career_sequence import resolve_phase_row
            row=resolve_phase_row(e,phase,context)
            if row.get('_wudu_pojun_shadow')!=17109010:raise ValueError('真人影刺需要本次已受理的破军替换招')
    if root==CHANGSHENG_HIGH and phase is not None:
        from native_player_combat_changsheng_high import phase_row
        row=phase_row(e,phase,context,settling=stage=='settle')
    if root==CONGLONG_HUALONG:
        from native_conglong_fusion import selected
        if selected(e.profile)!=root:raise ValueError('化龙真人根必须来自当前真实融合选择')
        if phase is not None:
            from native_player_combat_conglong_hualong import phase_row
            row=phase_row(e,phase,context,settling=stage=='settle')
    if root==ROOT and phase is not None:
        from native_player_combat_heguang import phase_facts
        row=phase_facts(e,phase,context)[0]
    if root==WEIMING:
        from native_player_combat_weiming import preview_row
        from native_career_sequence import resolve_phase_row
        row=preview_row(e,context) if phase is None else resolve_phase_row(e,phase,context)
    if root in(TAIBAI_TIANFENG,TANGMEN_XINGYU,YIHUA_WUYUN,CHANGSHENG_RIGHT,CHANGSHENG_BLOOD,CHANGSHENG_BASIC,CHANGSHENG_RUSH,CHANGSHENG_GUARD) and phase is not None:
        from native_career_sequence import resolve_phase_row
        row=resolve_phase_row(e,phase,context)
    if root==DAOSHENG:
        from native_player_combat_daosheng import preview_row,phase_facts
        row=preview_row(e,context)if phase is None else phase_facts(e,phase,context)[0]
    if root==CONGLONG_TAOTIE and phase is not None:
        from native_career_sequence import resolve_phase_row
        row=resolve_phase_row(e,phase,context)
    if root==XUEYI_WEIMAN and phase is not None:
        from native_career_sequence import resolve_phase_row
        row=resolve_phase_row(e,phase,context)
    if root==WUJI and phase is not None:
        from native_player_combat_wuji import phase_facts
        row=phase_facts(e,phase,context)[0]
    if root==SHANGSHAN:
        from native_career_phase_sources import shangshan_pursuit_damage_row
        row=shangshan_pursuit_damage_row(row)
    if root==CHANGSHENG_GUARD and phase is None:
        from native_changsheng_current_source import active_counter_row
        row=active_counter_row(e,context)or row
    if root in(TAIBAI_FENGLEI,SHENDAO_XIAO) and phase is not None:
        from native_career_sequence import resolve_phase_row
        row=resolve_phase_row(e,phase,context)
    expected=row['id'] if root==WEIMING and phase is None else skill
    leaves=resolution(e,row)[0]
    if leaves!=(expected,):
        if root==CHANGSHENG_GUARD and row.get('_current_changsheng_guard_counter'):
            from native_player_combat_skills import CHANGSHENG_RUSH as RUSH_SOURCE
            from native_player_combat_weiming import reader
            original=reader(e.profile,e.actor,e._career_cast_owner.c.player_combat.registry.clock)
            source=original.stage_row(RUSH_SOURCE,RUSH_SOURCE)
            row['words'][24:29]=source['words'][24:29]
            leaves=resolution(e,row)[0]
        if leaves!=(expected,):raise ValueError('真人主击只支持原单一主击leaf')
    if root==SHENWEI_ARROW:
        from native_shenwei_description_source import frontal_selection
        row=dict(row,selection=frontal_selection(e.profile,root,row['selection']))
    if root==WUDU_BLACK:
        from native_wudu_description_source import project_row,in_black_area
        row=project_row(e,root,row,context,None)
        if not in_black_area(e.profile,row['selection'],position,target_position,context['black_direction']):
            raise ValueError('黑雾刀法目标不在前方矩形')
    minimum,maximum=_selection_bounds(row['selection'])
    distance=math.dist(position[:3],target_position[:3])
    # 风雷、笑红尘扣费前按本次施放试算检查强化射程。
    check_upper=phase is not None or root not in(TAIBAI_FENGLEI,SHENDAO_XIAO)
    if (position[3]!=target_position[3] or distance<minimum or check_upper and distance>maximum
        or exceeds_selection_height(row['selection'],position,target_position)):
        raise ValueError('真人主击目标超出原范围、高差或物理层')
    if root==SHENWEI_ARROW:
        from native_shenwei_description_source import arrow_width,in_front
        if not in_front(position,target_position,context['shenwei_arrow_direction'],row['selection']['range'],arrow_width(e.profile)):
            raise ValueError('贯甲箭目标不在前方范围')
    return scope,powers,row,distance


def _plain(e,state,now,root):
    if root==WEIMING:
        buffs=state.get('buffs',{}).get(str(e.actor),{})
        if any(b['until']>now and b['id']==180201 for b in buffs.values()):
            raise ValueError('真人微明普通主击不支持原驱影Buff')
    driver=getattr(e,'_career_driver_parent',None)
    if driver is not None and driver.active is not None:
        active=driver.active
        completed=(root==WUJI and active['pending']is None and active['index']==len(active['window'].specs))
        if not completed:raise ValueError('真人首片不支持驱影阶段')


def _facts(e,context,powers,flow,generation,ordinal,distance,now,root=ROOT,skill=ROOT,phase=None,row=None):
    # 仅投影本切片需要的字段，候选context不能覆盖原技能身份或跳过被动效果。
    facts=dict(scope=context['scope'],powers=powers,now=now,root=root,phase=skill,
        flow=flow,generation=generation,ordinal=ordinal,accepted=True,
        event_id=f'player-main:{root}:{flow}:{generation}:{ordinal}',position=point(context['position']),
        target=context['target'],target_position=point(context['target_position']),
        target_powers=copy.deepcopy(context['target_powers']),target_is_player=True,
        target_count=1,target_player_count=1,player_target_count=1,target_is_enemy=True,
        attack_distance=distance,distance=distance,distance_cm=distance,
        damage_source='owner',damage_source_actor=e.actor,
        last_phase=phase['last'] if root in(CHANGSHENG_BURST,CHANGSHENG_HIGH) and phase is not None else True,private=False)
    if root==SHENDAO_XIAO:
        from native_career_mechanic_facts import _scalar_groups
        facts.update(target_is_elite=False,effect_owners={'drinking':'shendao'},
                     phase_scalar_groups=_scalar_groups(e.profile,root,row))
    if root==TAIBAI_TIANFENG:
        facts['target_is_boss']=False
    if root==TAIBAI_FENGLEI:
        dp=facts['target_powers'][3]
        facts.update(target_is_elite=False,target_broken=dp[1]>0 and dp[0]==0,effect_owners={'drinking':'taibai'},
                     fenglei_drinking_qualified=context['fenglei_drinking_qualified'])
        if phase is not None:
            facts['fenglei_drinking_progress']=copy.deepcopy(e._career_cast_owner.store.state.shenbing)
            facts['fenglei_drinking_decorators']=tuple(e.profile.get('deco_ids',()))
    if root==SHENWEI_DRAGON:
        facts['target_backwater_wuqu']=context['target_backwater_wuqu']
    if root==SHANGSHAN:
        from native_player_combat_shangshan_pursuit import GEOMETRY,phase_facts
        facts[GEOMETRY]=phase_facts(e,phase,facts['target'])
    if root==TANGMEN_XINGYU:
        from native_career_internal_injury import CAP,DURATION,xingyu_coattack
        facts.update(actual_skill_id=skill,explicit_local_injury_cap=CAP,explicit_local_injury_seconds=DURATION,
            xingyu_coattack=xingyu_coattack(e.state,generation,flow,now)if phase is not None and skill==TANGMEN_XINGYU_FIRST else None)
    if root in(WEIMING,TAIBAI_TIANFENG,TANGMEN_XINGYU,YIHUA_WUYUN) and phase is not None:
        from native_career_manual_groups import phase_facts
        facts=phase_facts(e._career_cast_owner,e,phase,e.stage_row(root,skill),facts)
    if root==YIHUA_WUYUN and phase is not None:
        from native_player_combat_yihua_wuyun import source_facts
        facts=source_facts(e,phase,facts)
    if root==DAFA and phase is not None and 'daofa_area'in phase:
        facts.update(copy.deepcopy(phase['daofa_area']))
    if root==ROOT:
        facts.update(zhenwu_empowered_heguang=False,heguang_sequence_sha256=None)
        if phase is not None:
            from native_player_combat_heguang import phase_facts
            _,heguang=phase_facts(e,phase,facts);facts.update(heguang)
    if root==DAOSHENG:
        from native_player_combat_daosheng import PROGRESS,phase_facts
        dp=facts['target_powers'][3]
        facts.update(target_dingli_broken=bool(dp[1]>0 and dp[0]==0),target_control_immune=False,
            target_is_elite=False)
        facts[PROGRESS]=copy.deepcopy(e._career_cast_owner.store.state.shenbing)
        if phase is not None:facts.update(phase_facts(e,phase,facts)[1])
    if root==WUJI:
        from native_player_combat_wuji import FLAG,phase_facts
        inherited=phase_facts(e,phase,context)[1]if phase is not None else{}
        proof=context[FLAG]if phase is None else inherited['player_wuji_admission']
        facts.update(player_wuji_admission=copy.deepcopy(proof),player_wuji_qualified=True,
            target_airborne=proof['reason']=='knockup')
        facts.update(wuji_hit_gain_owner=True,legacy_yin_gain_applied=False)
        from native_career_drinking_owner import context_owners
        facts=context_owners(e.profile,root,facts)
        facts.update(inherited)
    if root in(CHANGSHENG_RUSH,CHANGSHENG_GUARD):
        facts['sequence_damage_multiplier']=1
        if phase is not None and phase.get('career_sequence')is not None:
            from native_career_sequence import phase_context
            _,projected=phase_context(e,phase,facts)
            facts['sequence_damage_multiplier']=projected['sequence_damage_multiplier']
    if root in(CHANGSHENG_BURST,CHANGSHENG_RIGHT,CHANGSHENG_BLOOD,CHANGSHENG_HIGH,CHANGSHENG_BASIC,CHANGSHENG_RUSH,CHANGSHENG_GUARD):
        facts['fact_origins']={}
        from native_changsheng_current_source import facts as changsheng_facts
        facts=changsheng_facts(e,facts,row)
        if root in(CHANGSHENG_RUSH,CHANGSHENG_GUARD):
            facts['fact_origins']['sequence_damage_multiplier']=('LOCAL 长生栖梧追击沿用已学栖梧原伤害阶段；'
                '格挡反击按已授权离线规则沿用同一伤害阶段，系数倍率为1')
    if root==CHANGSHENG_BASIC:
        from native_player_combat_changsheng_pojun import source_facts as wujin_facts
        facts=wujin_facts(e,phase,facts)
    if root==CHANGSHENG_BLOOD:
        facts['target_is_elite']=False
        facts['effect_owners']['drinking']='changsheng'
        facts['fact_origins']['effect_owners.drinking']='LOCAL player blood uses the existing Changsheng description-bound damage2/force-critical modifiers once; no NPC execute reward for players'
    if root==CHANGSHENG_BLOOD:
        from native_player_combat_changsheng_blood import source_facts as blood_facts
        facts=blood_facts(e,phase,facts)
    if root==CHANGSHENG_BURST:
        from native_player_combat_changsheng_burst import source_facts as burst_facts
        facts=burst_facts(e,phase,facts)
    if root==CHANGSHENG_RIGHT:
        from native_player_combat_changsheng_right import source_facts as right_facts
        facts=right_facts(e,phase,facts)
    if root==CHANGSHENG_HIGH:
        from native_player_combat_changsheng_high import source_facts as high_facts
        facts=high_facts(e,phase,facts)
    if root==CONGLONG_TAOTIE:
        from native_player_combat_conglong_taotie import source_facts as taotie_facts
        facts=taotie_facts(e,phase,facts)
    if root==XUEYI_WEIMAN:
        from native_player_combat_xueyi_area import source_facts as xueyi_facts
        facts=xueyi_facts(e._career_cast_owner.c.player_combat,phase,facts)
    if root==CONGLONG_HUALONG:
        from native_player_combat_conglong_hualong import source_facts as hualong_facts
        facts=hualong_facts(e._career_cast_owner.c.player_combat,phase,facts)
    if root==SHENWEI_ARROW:
        facts.update(shenwei_receiver_armor=True,shenwei_arrow_direction=context['shenwei_arrow_direction'])
    if root==SHENWEI_POJUN:
        facts['effect_owners']={'shenwei_pojun_control':'receiver'}
        from native_player_combat_shenwei_pojun import source_facts as shenwei_pojun_facts
        facts=shenwei_pojun_facts(e,phase,facts)
    if root in WUDU_ATTACK_ROOTS:
        facts['effect_owners']={'wudu_player_control':'receiver'}
        if root==WUDU_BLACK:
            current,maximum=facts['target_powers'][3]
            facts.update(black_direction=context['black_direction'],target_dingli_broken=maximum>0 and current==0,
                effective_row=dict(id=root,selection=copy.deepcopy(row['selection'])))
        else:facts['wudu_50803']=selected_knack(e.profile,19004200)
        if root==WUDU_BASIC:
            facts.update(wudu_pojun_shadow=row['_wudu_pojun_shadow'],target_hp_before=tuple(context['target_powers'][0]),
                effective_row=dict(id=skill,selection=copy.deepcopy(row['selection'])))
        if root==WUDU_KUANGFENG:
            facts.update(target_hp_before=tuple(facts['target_powers'][0]),wudu_drinking_qualified=context['wudu_drinking_qualified'],
                wudu_drinking_progress=copy.deepcopy(e._career_cast_owner.store.state.shenbing),
                wudu_drinking_decorators=tuple(e.profile.get('deco_ids',())),wudu_50604=selected_knack(e.profile,19003300))
            facts['effect_owners']['wudu_blood_area']='player_receiver'
    if root==SHENDAO_ZHUO:
        facts.update(effect_owners={'missing_damage':'existing'},damage_attempt=phase is not None,
            controlled=e.controlled(e.actor,context=context))
    return facts


def _allowed(batch,*,cast=False,root=ROOT,facts=None,preview=False):
    changes=batch.power_changes();chongying=cast and root in(ROOT,WEIMING,DAOSHENG) and 10 in changes
    consumed=(dict(kind='status',feature='chongying.consume',active=False,status='chongying',source_root=root),
        dict(kind='delegate_mechanic',feature='chongying.delegate',
             owner='native_zhenwu_window/native_zhenwu_shadow/native_entry owned phases',
             root=root,mode='empowered',new_child_permission=False,source_root=root))
    if root==ROOT:
        consumed+= (dict(kind='sequence_request',feature='chongying.heguang_waves',hits=3,per_hit_multiplier=1,
            policy='LOCAL three original18108001 sword-energy phases;retain existing0.8s Entry interval;not recovered official count',
            source_root=ROOT),)
    if root==DAOSHENG:
        consumed+=(dict(kind='selection_range_add',feature='chongying.daosheng_range',distance_cm=500,
            source_root=DAOSHENG),)
    if chongying:
        before={i:(cur,mx)for i,cur,mx in batch.before_powers}
        if changes[10]!=(before[10][0]-3,before[10][1])or any(batch.actions.count(a)!=1 for a in consumed):
            raise ValueError('真人冲盈施放必须精确消费三阳及原强化动作')
    allowed={3,9,10}if chongying else{3,9}
    if root==DRIVER:
        allowed={3,10}if facts is not None and facts.get('driver_parent_root')==ROOT else{10}
    if set(changes)-allowed:raise ValueError('真人主击源方出现未接入的资源变化')
    for action in batch.actions:
        kind=action['kind'];feature=action.get('feature')
        if root==SHENDAO_XIAO:
            from native_player_combat_shendao_xiao import allowed as xiao_allowed
            if xiao_allowed(action,facts,cast=cast):continue
        if root==SHENDAO_ZHUO:
            from native_player_combat_shendao_zhuo import allowed as zhuo_allowed
            if zhuo_allowed(action,facts,cast=cast):continue
        if root==CONGLONG_HUALONG and cast and action==dict(kind='superarmor_request',
            until_sequence_end=True,source_root=root):continue
        if chongying and action in consumed:continue
        if kind=='delegate_mechanic'and(cast and feature=='base.root:'+str(root)
           or root==WEIMING and feature=='weiming.base_combo'):continue
        if root==XUEYI_WEIMAN and cast and action==dict(kind='delegate_mechanic',feature='weiman.enhance',
            owner='existing enhanced original last-phase/range owner',damage_multiplier=1.5,last_range_add_cm=200,
            policy='LOCAL unspecified enhancement',new_child_permission=False,source_root=root):continue
        if root==YIHUA_WUYUN:
            from native_player_combat_yihua_wuyun import allowed
            if allowed(action,cast=cast,facts=facts):continue
        if root==TANGMEN_XINGYU:
            from native_career_internal_injury import CAP,DURATION
            if cast and action==dict(kind='delegate_mechanic',feature='xingyu.three',
                owner='existing Entry/original14101101..14101301 owner',count=3,no_synthetic_hits=True,
                new_child_permission=False,source_root=root):continue
            if cast and preview and kind=='defer_mechanic'and feature=='shape.coattack':continue
            if (not cast and facts['xingyu_coattack'] is not None and kind=='internal_injury'
                and type(action['layers'])is int and 1<=action['layers']<=CAP
                and action==dict(kind='internal_injury',feature='xingyu.coattack_injury',target=facts['target'],
                    layers=action['layers'],added=1,seconds=DURATION,source_actor=facts['scope'][0],
                    original_buff_id=None,cap=CAP,source_root=root)):continue
        if root in(CHANGSHENG_BURST,CHANGSHENG_RIGHT,CHANGSHENG_BLOOD,CHANGSHENG_HIGH,CHANGSHENG_CORE,CHANGSHENG_BASIC,CHANGSHENG_RUSH,CHANGSHENG_GUARD) and action==dict(kind='resource_owner_claim',
            pools=[9],suppress_duplicate_cost_extra=True,suppress_duplicate_description_gains=True,
            original_pool_snapshot_required=True,source_root=root):continue
        if root in(CHANGSHENG_RUSH,CHANGSHENG_GUARD):
            from native_player_combat_changsheng_missing_damage import allowed as missing_damage_allowed
            if missing_damage_allowed(action,cast=cast,facts=facts):continue
        if (root==CHANGSHENG_GUARD and cast and facts is not None
            and facts.get('changsheng_guard_counter')is True
            and action==dict(kind='control_immunity',target=facts['scope'][0],seconds=1.5,
                cause_skill=CHANGSHENG_GUARD,source_root=CHANGSHENG_GUARD)):
            continue
        if root==CHANGSHENG_BASIC:
            from native_player_combat_changsheng_pojun import allowed as wujin_allowed
            if wujin_allowed(action,cast=cast,facts=facts):continue
        if root==CHANGSHENG_RIGHT:
            from native_player_combat_changsheng_right import allowed as right_allowed
            if right_allowed(action,cast=cast,facts=facts):continue
        if root==CHANGSHENG_HIGH:
            from native_player_combat_changsheng_high import allowed as high_allowed
            if high_allowed(action,cast=cast,facts=facts):continue
        if root==CHANGSHENG_BLOOD and cast:
            if action==dict(kind='cooldown',skill=root,delta_ms=-6000,source_root=root,trigger_root=root):continue
            if action==dict(kind='allow_recast',skill=root,preserve_initial_cooldown=True,
                do_not_start_root_cd=True,charge_again=False,max_extra_uses=1,source_root=root):continue
            if action in [dict(kind='entry_branch',stage=stage,original_source_root=root,
                original_permission_required=True,source_root=root)
                for stage in ('blood_first_only','blood_second')]:continue
            if action in [dict(kind='entry_branch',stage='select_original_leaf',original_leaf=leaf,
                original_source_root=root,source_root=root) for leaf in LEAVES[root]]:continue
        if root==CONGLONG_TAOTIE and action==dict(kind='attack_shape',shape='original_front',
            replace_target_set=True,no_extra_damage=True,require_trusted_registry=True,
            fallback_radius_cm=500,source_root=CONGLONG_TAOTIE):continue
        if root==CONGLONG_TAOTIE and facts is not None and facts.get('conglong_second_cast') is True:
            if action==dict(kind='entry_branch',stage='second_slash',reuse_root_cd=True,charge_again=False,
                original_child_verified=False,local_damage_source_root=CONGLONG_TAOTIE,
                replace_original_root_damage=True,source_root=CONGLONG_TAOTIE):continue
        if root==DAFA:
            if action==dict(kind='delegate_mechanic',feature='base.root:'+str(DAFA),
                owner='existing Entry/Skills owned actual phases and quote',new_child_permission=False):continue
            if facts is not None and action==dict(kind='target_stat_modifier',feature='longzhu.external_defense',
                target=facts['target'],seconds=6,modifiers={'external_defense_multiplier':.91},source_root=DAFA):continue
        if root==SHENWEI_TIGER and action==dict(kind='cooldown',skill=15303001,reset=True,
            source_root=SHENWEI_TIGER,trigger_root=SHENWEI_TIGER):continue
        if root==SHENWEI_LIEFENG and action==dict(kind='cooldown',skill=SHENWEI_DRAGON,reset=True,
            source_root=SHENWEI_LIEFENG,trigger_root=SHENWEI_LIEFENG):continue
        if root==SHENWEI_ARROW and cast and action in (
            dict(kind='expose_recast',skill=root,seconds=5,charges=1,source_root=root),
            dict(kind='owned_recast',skill=root,keep_server_cooldown=True,repeat_mana_cost=False,source_root=root)):
            continue
        if root==SHENWEI_ARROW and action==dict(kind='cooldown',skill=SHENWEI_TIGER,delta_ms=-3000,
            source_root=SHENWEI_ARROW,trigger_root=SHENWEI_ARROW):continue
        if root==SHENWEI_POJUN:
            from native_player_combat_shenwei_pojun import allowed as shenwei_pojun_allowed
            if shenwei_pojun_allowed(action,cast=cast,facts=facts):continue
        if root==TAIBAI_TIANFENG:
            from native_taibai_player_tianfeng import allowed
            if allowed(action,cast=cast,facts=facts):continue
        if root==TAIBAI_FENGLEI:
            from native_taibai_player_fenglei import allowed
            if allowed(action,cast=cast,target=facts['target'],preview=preview):continue
        if root in (TAIBAI_TIANFENG,TAIBAI_YULUO,TAIBAI_HUIFENG,TAIBAI_FENGLEI) and facts is not None:
            from native_taibai_mechanics import PASSIVE
            if (kind=='combat_stat_modifier' and action.get('exact_component_only') is True
                and action.get('passive_skill')==PASSIVE
                and type(action.get('external_attack_multiplier'))is float
                and 1<=action['external_attack_multiplier']<=1.6):continue
        if root==TAIBAI_POXUE and facts is not None:
            from native_taibai_mechanics import PASSIVE
            if cast and action==dict(kind='end_counter_window',cause_skill=TAIBAI_POXUE,source_root=TAIBAI_POXUE):continue
            if (kind=='combat_stat_modifier' and action.get('exact_component_only') is True
                and action.get('passive_skill')==PASSIVE
                and type(action.get('external_attack_multiplier'))is float
                and 1<=action['external_attack_multiplier']<=1.6):continue
            if action==dict(kind='target_stat_modifier',target=facts['target'],external_defense_multiplier=.9,
                seconds=15,source_root=TAIBAI_POXUE):continue
            if action==dict(kind='target_status_request',target=facts['target'],movement_speed_percent=-30,
                seconds=3,disable_qinggong=True,disable_control_output=True,source_root=TAIBAI_POXUE):continue
            if action==dict(kind='control_request',target=facts['target'],control='seal_move_and_skills',
                seconds=4,immunity_and_boss_check_required=True,source_root=TAIBAI_POXUE):continue
        if root==SHENWEI_TIGER and facts is not None:
            from native_shenwei_player_armor import DURATION,DEFENSE
            if action==dict(kind='target_stat',target=facts['target'],field='external_defense',
                multiplier=DEFENSE,seconds=DURATION,source_root=SHENWEI_TIGER):continue
        if root==DRIVER and facts is not None and facts.get('driver_parent_root')==DAFA:
            if action==dict(kind='delegate_mechanic',feature='driver.coefficients',
                owner='existing authorized original leaf/damage quote',extra_synthetic_hit=False,source_root=DRIVER):continue
            if (type(facts.get('target_control_immune'))is bool and action==dict(
                kind='control_resisted'if facts['target_control_immune']else'control',feature='daofa.driver_knockup',
                target=facts['target'],control='knockup',seconds=2.,owner_must_revalidate=True,source_root=DRIVER)):continue
        if root==DRIVER and facts is not None and facts.get('driver_parent_root')==DAOSHENG:
            if action==dict(kind='delegate_mechanic',feature='driver.coefficients',
                owner='existing authorized original leaf/damage quote',extra_synthetic_hit=False,source_root=DRIVER):continue
            if action==dict(kind='status',feature='daosheng.qisha',target=facts['target'],
                status='wuji_eligible',seconds=5.,source_root=DRIVER):continue
        if root==DRIVER and facts is not None and facts.get('driver_parent_root')==ROOT:
            if action==dict(kind='delegate_mechanic',feature='driver.coefficients',
                owner='existing authorized original leaf/damage quote',extra_synthetic_hit=False,source_root=DRIVER):continue
            if (facts['ordinal']==1 and type(facts.get('target_control_immune'))is bool
                and action==dict(kind='control_resisted'if facts['target_control_immune']else'control',
                    feature='heguang.first',target=facts['target'],control='knockdown',seconds=2.,
                    owner_must_revalidate=True,source_root=DRIVER)):continue
        if root==WEIMING and kind=='stat_lease'and feature=='longzhu.hit_rate':continue
        if root==WUJI and cast and facts is not None:
            if action==dict(kind='movement',feature='wuji.approach',mode='rush_to_target',target=facts['target'],
                maximum_range_cm=1000,stop_distance_cm=0,source_root=WUJI):continue
            if action==dict(kind='resource_owner_claim',pools=[9],suppress_duplicate_cost_extra=True,source_root=WUJI):continue
        if root==DAOSHENG:
            if action==dict(kind='delegate_mechanic',feature='daosheng.drinking',
                owner='existing original20percent HP/100percent extra/critical admission owner',
                do_not_duplicate_drinking=True,source_root=DAOSHENG):continue
            if cast and facts is not None and action==dict(kind='movement',feature='daosheng.approach',
                mode='rush_to_target',target=facts['target'],maximum_range_cm=2500 if chongying else 2000,
                stop_distance_cm=200,source_root=DAOSHENG):continue
            if not cast and facts is not None:
                if action==dict(kind='debuff',feature='daosheng.wuqu',target=facts['target'],
                    effect='cannot_block',seconds=3,source_root=DAOSHENG):continue
                if action==dict(kind='clear_control',feature='daosheng.pojun',target=facts['scope'][0],
                    states=['dingli_broken'],source_root=DAOSHENG):continue
                if type(facts.get('target_control_immune'))is bool and action==dict(
                    kind='control_resisted'if facts['target_control_immune']else'control',
                    feature='chongying.daosheng_suppress'if facts.get('zhenwu_empowered_daosheng')is True else'daosheng.suppress',
                    target=facts['target'],control='suppression',seconds=2.,owner_must_revalidate=True,
                    source_root=DAOSHENG):continue
        if root==ROOT and not cast and facts is not None and facts.get('zhenwu_empowered_heguang')is True:
            from native_zhenwu_mechanics import CONTROL,HEGUANG_POJUN_FIRST_RADIUS_CM,HEGUANG_POJUN_FIRST_POLICY
            if action==dict(kind='control_area',feature='heguang.pojun_first_area',control='knockup',
                seconds=CONTROL,origin=list(facts['target_position']),radius_cm=HEGUANG_POJUN_FIRST_RADIUS_CM,
                policy=HEGUANG_POJUN_FIRST_POLICY,source_root=ROOT):continue
        if(root==ROOT and not cast and facts is not None and facts.get('zhenwu_empowered_heguang')is True
           and facts.get('ordinal')==3 and facts.get('last_phase')is True
           and type(facts.get('target_control_immune'))is bool):
            from native_player_combat_heguang import LAST_HITUP_MS
            if action==dict(kind='control_resisted'if facts['target_control_immune']else'control',
                feature='chongying.heguang_last',target=facts['target'],control='knockup',
                seconds=LAST_HITUP_MS[0]/1000,owner_must_revalidate=True,source_root=ROOT):continue
        if root in WUDU_ATTACK_ROOTS:
            from native_player_combat_wudu import allowed_source_action
            if allowed_source_action(action,root,facts):continue
        raise ValueError('真人主击源方出现额外伤害、吸血、反伤或其他未接入动作: '+repr(action))


def rebase_target(source_facts,target_snapshot):
    """仅以已封印受方副本更新目标事实；连接与关系时效由调用方owner校验。"""
    from fashion_youyu_effects import Snapshot,_SEAL as snapshot_seal,_snapshot_hash
    s=target_snapshot
    if type(s)is not Snapshot or s.seal is not snapshot_seal or s.signature!=_snapshot_hash(s):
        raise ValueError('真人重新报价需要已封印目标Snapshot')
    context=s.context;scope=tuple(context['scope']);position=point(context['position'])
    if (source_facts['target']!=s.lease.actor or scope[0]!=s.lease.actor
        or (source_facts['scope'][1],source_facts['scope'][3])!=(scope[1],scope[3])
        or point(source_facts['position'])[3]!=position[3]):
        raise ValueError('真人重新报价目标身份、场景或物理层改变')
    facts=copy.deepcopy(source_facts);powers=copy.deepcopy(context['powers'])
    hp=tuple(powers[0]);dp=tuple(powers[3]);broken=dp[0]==0 if dp[1]>0 else None
    distance=math.dist(facts['position'][:3],position[:3])
    facts.update(target_position=position,target_powers=powers,target_hp=hp,target_hp_before=hp,
        target_broken=broken,target_dingli_broken=broken,target_alive=hp[0]>0,
        target_native_status=copy.deepcopy(context['native_status']),
        target_state=copy.deepcopy(s.state),
        target_generation=s.entry_id,target_scope=scope,distance=distance,distance_cm=distance,
        target_distance=distance,attack_distance=distance)
    if source_facts['root']==TAIBAI_FENGLEI and 'fenglei_pojun_area' not in source_facts:
        from native_taibai_player_fenglei import drinking_qualified
        facts['fenglei_drinking_qualified']=drinking_qualified(facts['fenglei_drinking_progress'],
            facts['fenglei_drinking_decorators'],s,s.observed_at)
    if source_facts['root']==WUDU_KUANGFENG and 'wudu_drinking_progress' in source_facts:
        from native_player_combat_wudu import drinking_qualified
        facts['wudu_drinking_qualified']=drinking_qualified(facts['wudu_drinking_progress'],facts['wudu_drinking_decorators'],s,s.observed_at)
    if source_facts['root']==SHENWEI_DRAGON:
        from native_shenwei_description_source import target_backwater_wuqu
        facts['target_backwater_wuqu']=target_backwater_wuqu(s.profile,s.state,s.observed_at,scope)
    if source_facts['root']==DRIVER:facts['target_wire_position']=tuple(context['wire_position'])
    return facts


def quote_source(profile,before_state,facts):
    """冻结源状态上重算本次目标条件；不读取源Entry、不消费资源或RNG。"""
    root=facts['root'];skill=facts['phase'];check_skill(root,skill)
    if root in (CONGLONG_PULAO,CONGLONG_BAXIA):
        from native_career_missing_selection import pulao_pojun
        from native_conglong_mechanics import evaluate
        if profile['id']!=10 or root not in profile['skills']:raise ValueError('从龙真人范围须绑定已学根技能')
        if root==CONGLONG_PULAO and not pulao_pojun(profile):raise ValueError('裂蒲牢破军重新报价需要本门派原诀要')
        batch=evaluate('before_damage',profile,before_state,facts)
        modifiers=dict(batch.modifiers)
        modifiers['damage_multiplier']=modifiers.get('damage_multiplier',1)*facts['sequence_damage_multiplier']
        return bind_math(modifiers,actor=facts['scope'][0],target=facts['target'],root=root,skill=skill,
            scope=facts['scope'],flow=facts['flow'],generation=facts['generation'],phase='default:1')
    if root==SHENDAO_XIAO:
        from native_player_combat_shendao_xiao import modifiers
        return modifiers(profile,before_state,facts)
    if root==SHENDAO_ZHUO:
        from native_player_combat_shendao_zhuo import modifiers
        return modifiers(profile,before_state,facts)
    if root==19170201:
        from native_shendao_mechanics import evaluate
        if profile['id']!=8:raise ValueError('鹰击长空伤害须来自神刀')
        batch=evaluate('before_damage',profile,before_state,facts)
        return bind_math(batch.modifiers,actor=facts['scope'][0],target=facts['target'],root=root,skill=skill,
            scope=facts['scope'],flow=facts['flow'],generation=facts['generation'],phase='default:1')
    if root==13110001:
        from native_gaibang_zuiyin import enabled
        from native_gaibang_mechanics import evaluate
        if not enabled(profile):raise ValueError('醉饮破军伤害须有已学诀要')
        batch=evaluate('before_damage',profile,before_state,facts)
        return bind_math(batch.modifiers,actor=facts['scope'][0],target=facts['target'],root=root,skill=skill,
            scope=facts['scope'],flow=facts['flow'],generation=facts['generation'],phase='default:1')
    if root==TIANXIANG_BLOOD:
        if profile['id']!=7:raise ValueError('绝命伞重新报价要求真实天香来源')
        from native_tianxiang_mechanics import evaluate
        batch=evaluate('before_damage',profile,before_state,facts)
        return bind_math(batch.modifiers,actor=facts['scope'][0],target=facts['target'],root=root,skill=skill,
            scope=facts['scope'],flow=facts['flow'],generation=facts['generation'],phase='default:1')
    if root in WUDU_SOUL_ROOTS and 'wudu_soul_burst'in facts:
        from native_player_combat_wudu_soul import modifiers as soul_modifiers
        return soul_modifiers(profile,before_state,facts)
    if root==TAIBAI_FENGLEI and 'fenglei_pojun_area' in facts:
        from native_player_combat_fenglei_area import modifiers as area_modifiers
        return area_modifiers(profile,facts)
    taibai_area=(root in (TAIBAI_TIANFENG,TAIBAI_YULUO,TAIBAI_HUIFENG,TAIBAI_FENGLEI) and profile['id']==1)
    taibai_poxue=(root==TAIBAI_POXUE and profile['id']==1)
    if (root==SHENWEI_ARROW and profile['id']!=2
        or profile['id']!=0 and not taibai_area and not taibai_poxue and not(profile['id']==4 and root==TANGMEN_XINGYU) and not(profile['id']==9 and root==YIHUA_WUYUN) and not(profile['id']==2 and root in(SHENWEI_TIGER,SHENWEI_DRAGON,SHENWEI_LIEFENG,SHENWEI_POJUN,SHENWEI_ARROW)) and not(profile['id']==12 and root in(CHANGSHENG_BURST,CHANGSHENG_RIGHT,CHANGSHENG_BLOOD,CHANGSHENG_HIGH,CHANGSHENG_BASIC,CHANGSHENG_RUSH,CHANGSHENG_GUARD)) and not(profile['id']==10 and root in(CONGLONG_TAOTIE,CONGLONG_HUALONG)) and not(profile['id']==11 and root==XUEYI_WEIMAN) and not(profile['id']==5 and root in WUDU_ATTACK_ROOTS)):
        raise ValueError('真人源方重新报价只支持原普通主击主击')
    builder=Builder(profile,before_state,facts);builder.add('before_damage')
    batch=builder.finish();_allowed(batch,root=root,facts=facts)
    if taibai_area:
        from native_player_combat_taibai_area import modifiers
        return modifiers(profile,before_state,facts)
    if taibai_poxue:
        from native_taibai_player_poxue import modifiers
        return modifiers(profile,before_state,facts)
    modifiers=batch.modifiers
    if root in(YIHUA_WUYUN,CHANGSHENG_BASIC,CHANGSHENG_RUSH,CHANGSHENG_GUARD):
        modifiers['damage_multiplier']=modifiers.get('damage_multiplier',1)*facts['sequence_damage_multiplier']
    if root==DRIVER and facts['driver_parent_root']==DAOSHENG:
        modifiers['damage_multiplier']=modifiers.get('damage_multiplier',1)*.5
    return bind_math(modifiers,actor=facts['scope'][0],target=facts['target'],root=root,skill=skill,
        scope=facts['scope'],flow=facts['flow'],generation=facts['generation'],
        phase='LOCAL-driver:'+str(facts['ordinal'])if root==DRIVER else'default:'+str(facts['ordinal']if root in(ROOT,WUJI,CHANGSHENG_BURST,CHANGSHENG_RIGHT,CHANGSHENG_HIGH,XUEYI_WEIMAN,CONGLONG_HUALONG)else 1))


def _validate_target_facts(source,facts):
    original=source.facts
    target_keys=_TARGET_FACTS|{'wudu_drinking_qualified'} if 'wudu_drinking_progress' in original else _TARGET_FACTS
    if original['root']==TAIBAI_FENGLEI:target_keys=target_keys|{'fenglei_drinking_qualified'}
    if ({k:v for k,v in facts.items()if k not in target_keys}
        !={k:v for k,v in original.items()if k not in target_keys}):
        raise ValueError('真人重新报价不能替换源方资源、技能或事件事实')
    position=point(facts['target_position']);distance=math.dist(facts['position'][:3],position[:3])
    minimum,maximum=_selection_bounds(source.row['selection'])
    if(position[3]!=facts['position'][3]
       or not minimum<=distance<=maximum
       or exceeds_selection_height(source.row['selection'],facts['position'],position)
       or any(facts[key]!=distance for key in('distance','distance_cm','attack_distance'))):
        raise ValueError('真人重新报价目标超出原范围或物理层')
    if original['root']==WUDU_BLACK:
        from native_wudu_description_source import in_black_area
        if not in_black_area(source.entry.profile,source.row['selection'],facts['position'],position,original['black_direction']):
            raise ValueError('黑雾刀法重新报价目标不在前方矩形')
    if 'target_scope'in facts:
        scope=facts['target_scope']
        if(scope[0],scope[1],scope[3])!=(facts['target'],facts['scope'][1],facts['scope'][3]):
            raise ValueError('真人重新报价目标地图或实例改变')
    if 'target_distance'in facts and facts['target_distance']!=distance:
        raise ValueError('真人重新报价目标距离事实不符')
    if original['root']==CONGLONG_TAOTIE and facts.get('taotie_policy') is not None:
        from native_player_combat_conglong_taotie import validate_target_facts
        validate_target_facts(facts,dict(position=position))
    if original['root']==XUEYI_WEIMAN and facts.get('xueyi_area_policy') is not None:
        from native_player_combat_xueyi_area import validate_target_facts
        validate_target_facts(facts,dict(position=position))
    if original['root']==CONGLONG_HUALONG:
        from native_player_combat_conglong_hualong import validate_target_facts
        validate_target_facts(facts,dict(position=position))
    if original['root']==SHENWEI_POJUN:
        from native_player_combat_shenwei_pojun import validate_target_facts
        validate_target_facts(facts,dict(position=position))
    if original['root']==CHANGSHENG_HIGH:
        from native_player_combat_changsheng_high import validate_target_facts
        validate_target_facts(facts,dict(position=position))
    if original['root']==CHANGSHENG_BASIC:
        from native_player_combat_changsheng_pojun import validate_target_facts
        validate_target_facts(facts,dict(position=position))


def preflight_source(owner,entry,context):
    """扣费前调用；只检查源方组合，不选择或授权真人目标。"""
    projection_scope=[entry._row_profile_revision,None]
    entry._row_projection_scopes.append(projection_scope)
    try:
        root=context.get('root',ROOT);skill=LEAVES[root][0]
        if root==DAFA:
            from native_basic_attacks import combo_input_index
            state=entry.state if entry.scope==context['scope'] else None
            groups=entry.data['entries'][root]['input_groups']
            skill=groups[combo_input_index(state,root,entry.clock())%len(groups)][0]
        scope,powers,row,distance=_live(owner,entry,context,root=root,skill=skill)
        if root==WEIMING:skill=row['id']
        state=entry.fresh_state(scope);now=entry.clock()
        flow=context['flow'];generation=entry.generation+1
        _plain(entry,state,now,root)
        ordinal=2 if root in(WUJI,CONGLONG_HUALONG) else 1
        facts=_facts(entry,context,powers,flow,generation,ordinal,distance,now,root,skill,row=row)
        preview=Builder(entry.profile,state,facts);preview.add('cast');cast_preview=preview.finish()
        _allowed(cast_preview,cast=True,root=root,facts=facts,preview=True)
        maximum=_selection_bounds(row['selection'])[1]
        if root in(TAIBAI_FENGLEI,SHENDAO_XIAO):
            maximum+=sum(a['centimeters'] for a in cast_preview.actions if a['kind']=='range_add_request')
            if distance>maximum:raise ValueError('真人主击目标超出原范围')
        if root==DAOSHENG:
            facts['zhenwu_empowered_daosheng']=10 in cast_preview.power_changes()
        preview=Builder(entry.profile,preview.state,dict(facts,powers=preview.powers));preview.add('before_damage');_allowed(preview.finish(),root=root,facts=facts,preview=True)
        # 纯试算覆盖命中分支，绝不安装once或把它当实际命中。
        preview.add('hit',hit=True,damage=1,killed=False,actual_hit_count=1,critical=False,blocked=False)
        _allowed(preview.finish(),root=root,facts=facts,preview=True)
        from native_entry_event_bridge import has_events
        if has_events(entry,root,skill):
            from native_skill_event_modifiers import prepare,require_complete
            event=prepare(entry,root,skill,state,facts,flow=flow,generation=generation,phase='default:'+str(ordinal))
            require_complete(event)
        return dict(root=root,leaf=skill,maximum_range=maximum,policy=POLICY)
    finally:
        entry._row_projection_scopes.pop()


@dataclass(frozen=True)
class Source:
    seal:object;owner:object;entry:object;phase:object;cast:object;store:object
    scope:tuple;before_state:dict;before_powers:dict;profile: str;serial:int;generation:int
    facts:dict;row:dict;caster:object;career_modifiers:object;event_modifiers:object
    phase_identity:tuple;cast_identity:tuple;signature:str
    def __deepcopy__(self,memo):return self


def _phase_identity(p):
    return tuple(p.get(k)for k in('root','skill','flow','generation','kind','ordinal','last','valid','expires'))


def _cast_identity(c):
    return (c['serial'],c['charged'],c.get('entry_controller'),c.get('entry_generation'),
        _sha(c.get('entry_scope')),_sha(c['request']))


def _signature(s):
    return _sha((id(s.owner),id(s.entry),id(s.phase),id(s.cast),id(s.store),s.scope,
        s.before_state,s.before_powers,s.profile,s.serial,s.generation,s.facts,s.row,
        s.caster,s.career_modifiers,s.event_modifiers,s.phase_identity,s.cast_identity))


def _issued(owner,e,phase,context,*,stage='prepare'):
    root=phase.get('root');skill=phase.get('skill')
    if (not any(p is phase for p in e.issued.values())or phase.get('valid')is not True
        or phase.get('done')and not(root==SHENWEI_POJUN and owner.c.player_combat.shenwei_pojun is not None)or phase.get('kind')!='default'or root not in LEAVES
        or skill not in LEAVES[root] or root not in(ROOT,CHANGSHENG_BURST,CHANGSHENG_RIGHT,CHANGSHENG_HIGH,CHANGSHENG_BASIC,CHANGSHENG_RUSH,CHANGSHENG_GUARD,XUEYI_WEIMAN,CONGLONG_HUALONG,TANGMEN_XINGYU,YIHUA_WUYUN,SHENWEI_POJUN)
        and(phase.get('ordinal')!=(2 if root==WUJI else 1)or phase.get('last')is not True)
        or root in(TANGMEN_XINGYU,YIHUA_WUYUN) and phase.get('ordinal')!=1
        or phase.get('generation')!=e.generation or(stage=='prepare'and e.clock()>phase['expires'])
        or e.scope!=context['scope']):
        raise ValueError('真人主击需要当前Entry签发的唯一DEFAULT主击')
    cast=owner.casts.get((root,phase['flow']))
    if (cast is None or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
        or cast.get('entry_generation')!=e.generation):
        raise ValueError('真人主击需要当前已付款且未结算的cast')
    if root==CONGLONG_HUALONG:
        from native_player_combat_conglong_hualong import phase_row
        phase_row(e,phase,context,settling=stage=='settle')
        if phase['ordinal']!=cast.get('player_hualong_completed',1)+1:
            raise ValueError('化龙真人必须依原ACK顺序逐刀提交')
    if root==CHANGSHENG_HIGH:
        from native_player_combat_changsheng_high import phase_row
        phase_row(e,phase,context,settling=stage=='settle')
        if phase['ordinal']!=cast.get('player_changsheng_high_completed',0)+1:
            raise ValueError('织绮云真人必须依原ACK顺序逐波提交')
    if cast.get('hit'):
        active_xueyi = False
        if root == XUEYI_WEIMAN:
            wave = owner.c.player_combat.xueyi_area
            active_xueyi = (wave is not None and wave.phase is phase and wave.cast is cast
                            and wave.phase['ordinal'] == phase['ordinal'])
        if root == SHENWEI_POJUN:
            wave = owner.c.player_combat.shenwei_pojun
            active_xueyi = wave is not None and wave.phase is phase and wave.cast is cast
        if not active_xueyi:
            raise ValueError('真人主击需要当前已付款且未结算的cast')
    from world_mob_combat import request_target
    locked=cast['entry_scope']
    original_target=context['target']
    requested_target=(None if root==SHENWEI_POJUN and cast['request']['target_type']==2
                      else request_target(cast['request']))
    if root not in (CHANGSHENG_BURST,CHANGSHENG_RIGHT,CHANGSHENG_HIGH,CHANGSHENG_BASIC,CONGLONG_TAOTIE,XUEYI_WEIMAN,CONGLONG_HUALONG,SHENWEI_POJUN) and requested_target!=original_target:
        raise ValueError('真人主击原选中目标改变')
    if locked['boss']!=requested_target:
        raise ValueError('真人主击cast锁定目标改变')
    if (locked['actor'],locked['map_id'],locked['scene'],locked['instance'])!=context['scope']:
        raise ValueError('真人主击cast场景改变')
    if root==CONGLONG_TAOTIE:
        from native_player_combat_conglong_taotie import issued_target
        service=getattr(e._career_cast_owner.c,'player_combat',None)
        if not issued_target(service,phase,context['target']):
            raise ValueError('镇饕餮真人目标不属于当前授权范围阶段')
    if root in(WEIMING,TAIBAI_TIANFENG,TANGMEN_XINGYU,YIHUA_WUYUN):
        from native_career_sequence import resolve_phase_row
        from native_career_manual_groups import phase_facts
        row=resolve_phase_row(e,phase,context)
        issued=phase_facts(owner,e,phase,row,context)
        if root==TANGMEN_XINGYU:check_xingyu_segment(skill,issued['input_segment'])
        if root==YIHUA_WUYUN:check_wuyun_segment(skill,issued['input_segment'])
    if root==ROOT:
        from native_player_combat_heguang import phase_facts
        phase_facts(e,phase,context)
        if phase['ordinal']!=cast.get('player_heguang_completed',0)+1:
            raise ValueError('真人和光必须依原ACK顺序逐道提交')
    if root==SHANGSHAN:
        from native_player_combat_shangshan_pursuit import phase_facts
        phase_facts(e,phase,original_target)
    if root==WUJI:
        from native_player_combat_wuji import phase_facts
        phase_facts(e,phase,context)
        if cast.get('player_wuji_lead')is not True:
            raise ValueError('无迹必须先完成原追空起手')
    return cast


def taibai_hit_caster(caster,node):
    # 太白真人主击只结算已核准的一段。保留完整数值行和目录元数据，受方仍独立核对原行。
    return replace(caster,skill_catalog=dict(caster.skill_catalog,nodes={str(node['id']):node}))


def prepare_source(owner,entry,phase,context):
    cast=_issued(owner,entry,phase,context);root=phase['root'];skill=phase['skill']
    if root==WUDU_BLACK:
        context=dict(context,black_direction=cast['request']['caster_direction'])
    if root==SHENWEI_ARROW:
        context=dict(context,shenwei_arrow_direction=cast['request']['caster_direction'])
    scope,powers,row,distance=_live(owner,entry,context,root=root,skill=skill,phase=phase)
    state=entry.fresh_state(scope);now=entry.clock()
    _plain(entry,state,now,root)
    facts=_facts(entry,context,powers,phase['flow'],phase['generation'],phase['ordinal'],distance,now,root,skill,phase,row)
    modifiers=quote_source(entry.profile,state,facts)
    from native_player_combat_shangshan_pursuit import GEOMETRY
    position=facts[GEOMETRY]['endpoint'] if root==SHANGSHAN else facts['position']
    caster=player_from_profile(entry.profile,entry.actor,hp=powers[0],dingli=powers[3],position=position)
    caster=entry.modify_combatant(caster,context=facts);caster,leaves,_=source_caster(entry,caster,row)
    if leaves!=(skill,):raise ValueError('真人主击源方leaf投影改变')
    if root in (TAIBAI_TIANFENG,TAIBAI_FENGLEI,TAIBAI_POXUE):
        caster=taibai_hit_caster(caster,caster.skill_catalog['nodes'][str(skill)])
    from native_entry_event_bridge import has_events
    from native_skill_event_modifiers import prepare,require_complete,validate_binding
    event=phase.get('event_modifiers')
    if event is None and has_events(entry,root,skill):
        event=prepare(entry,root,skill,state,facts,flow=phase['flow'],generation=phase['generation'],phase='default:'+str(phase['ordinal']if root in(ROOT,WUJI,CHANGSHENG_BURST,CHANGSHENG_RIGHT,CHANGSHENG_HIGH,XUEYI_WEIMAN)else 1))
    if event is not None:
        require_complete(event)
        validate_binding(event,actor=entry.actor,target=context['target'],root=root,skill=skill,scope=scope,
            flow=phase['flow'],generation=phase['generation'],phase='default:'+str(phase['ordinal']if root in(ROOT,WUJI,CHANGSHENG_BURST,CHANGSHENG_RIGHT,CHANGSHENG_HIGH,XUEYI_WEIMAN)else 1))
    s=Source(_SEAL,owner,entry,phase,cast,owner.store.state,scope,copy.deepcopy(entry.state),powers,
        _sha(entry.profile),entry.serial,entry.generation,facts,copy.deepcopy(row),caster,modifiers,event,
        _phase_identity(phase),_cast_identity(cast),'')
    return replace(s,signature=_signature(s))


def validate_source(source,*,stage='prepare'):
    from native_player_combat_driver import DriverSource,validate as validate_driver
    if type(source)is DriverSource:return validate_driver(source,stage=stage)
    if type(source)is not Source or source.seal is not _SEAL or source.signature!=_signature(source):
        raise ValueError('真人主击源方提案签名改变')
    s=source;e=s.entry;owner=s.owner
    root=s.facts['root'];skill=s.facts['phase']
    if root==DAOSHENG:
        from native_player_combat_daosheng import PROGRESS
        if owner.store.state.shenbing!=s.facts[PROGRESS]:raise ValueError('道生源方真实神兵进度改变')
    if root==TAIBAI_FENGLEI and owner.store.state.shenbing!=s.facts['fenglei_drinking_progress']:
        raise ValueError('风雷一剑源方神兵进度改变')
    _,_,row,_=_live(owner,e,s.facts,stage=stage,root=root,skill=skill,phase=s.phase)
    if (_issued(owner,e,s.phase,s.facts,stage=stage)is not s.cast or owner.store.state is not s.store
        or e.state!=s.before_state or e.serial!=s.serial or e.generation!=s.generation
        or _sha(e.profile)!=s.profile or _phase_identity(s.phase)!=s.phase_identity
        or _cast_identity(s.cast)!=s.cast_identity or row!=s.row):
        raise ValueError('真人主击源方状态在提交前改变')
    _plain(e,e.state,e.clock(),root)
    return True


@dataclass(frozen=True)
class SourceResult:
    seal:object;source:Source;batch:object;state:dict;changes:dict;hit:bool;facts:dict;signature:str
    def __deepcopy__(self,memo):return self


def _result_signature(r):return _sha((r.source.signature,r.batch,r.state,r.changes,r.hit,r.facts))


def finish_source(source,plan,*,stage='settle',target_facts=None,player_hit_actors=None,
                  mingyu_receipt=None,request_token=None,target_committed_at=None):
    """受方已验证的结算plan进入；返回的changes仍须上层成功ACK后安装。"""
    validate_source(source,stage=stage);s=source;root=s.facts['root'];skill=s.facts['phase']
    facts=copy.deepcopy(s.facts if target_facts is None else target_facts)
    _validate_target_facts(s,facts)
    if (plan['caster']!=s.entry.actor or plan['target']!=s.facts['target']or plan['skill_id']!=skill
        or plan.get('resolved_spell')not in(None,skill)or len(plan['hits'])!=1
        or plan['hits'][0]['skill_id']!=skill or type(plan['hits'][0]['hit'])is not bool
        or tuple(plan['expected_hp'])!=tuple(facts['target_powers'][0])
        or tuple(plan['expected_dingli'])!=tuple(facts['target_powers'][3])):
        raise ValueError('真人主击源方命中结果身份或单leaf不符')
    hit=plan['hits'][0]['hit']
    if not hit and(plan['damage']or plan['dingli_damage']):raise ValueError('未命中不能携带伤害')
    if player_hit_actors is not None:
        if (root not in (CHANGSHENG_BURST,CHANGSHENG_RIGHT,CHANGSHENG_HIGH,CHANGSHENG_BASIC,CONGLONG_TAOTIE,XUEYI_WEIMAN,CONGLONG_HUALONG,SHENWEI_POJUN) or type(player_hit_actors)is not tuple
                or any(type(actor)is not int or actor<=0 for actor in player_hit_actors)
                or len(player_hit_actors)!=len(set(player_hit_actors)) or len(player_hit_actors)>10000):
            raise ValueError('惊尘寰凤仪人数必须来自去重真人命中回执')
    builder=Builder(s.entry.profile,s.before_state,facts);builder.add('before_damage')
    completion_facts={}
    if root in(WEIMING,TAIBAI_TIANFENG):
        from native_career_manual_groups import completion
        completion_facts=completion(s.entry,s.phase,builder.state,facts,plan)
    if hit or root==TAIBAI_TIANFENG:
        extra=completion_facts if root==TAIBAI_TIANFENG else{}
        if root==WUDU_BLACK:
            current,maximum=plan['new_dingli']
            extra['target_dingli_broken']=maximum>0 and current==0
        if root==TAIBAI_FENGLEI:
            dp=plan['new_dingli']
            extra.update(target_broken=dp[1]>0 and dp[0]==0,target_superarmor=facts['target_super_armor'],
                         now=target_committed_at)
        if root==YIHUA_WUYUN:
            from native_player_combat_yihua_wuyun import source_mingyu_facts
            extra=source_mingyu_facts(s,plan,facts,mingyu_receipt,request_token)
        if root==DAOSHENG:
            from native_player_combat_daosheng import hit_facts
            extra.update(hit_facts(source,plan))
        if root==DRIVER and facts['driver_parent_root'] in (DAOSHENG,ROOT):
            extra['now']=plan['quoted_at']
        hit_plan=builder.add('hit',hit=hit,damage=plan['damage'],killed=plan['killed'],actual_hit_count=int(hit),
            critical=plan['hits'][0]['critical'],blocked=plan['hits'][0]['blocked'],
            target_new_hp=tuple(plan['new_hp']),target_new_dingli=tuple(plan['new_dingli']),
            **({'player_target_count':len(player_hit_actors),
                'last_phase':facts['last_phase'] if root in(CHANGSHENG_HIGH,SHENWEI_POJUN) else False}
               if player_hit_actors is not None else {}),**extra)
        if root==DAOSHENG and extra['drinking_triggered']:
            from native_career_self_conditions import consume_daosheng_drinking
            for action in hit_plan.actions:
                consume_daosheng_drinking(s.entry,action,builder.state,dict(facts,**extra))
    if root==DRIVER and facts['driver_parent_root']==ROOT:
        from native_career_driver_parent import grant_heguang_launch_yang
        grant_heguang_launch_yang(builder,facts['ordinal'],facts['generation'],facts['flow'])
        from native_player_combat_heguang_driver_area import grant_yang
        grant_yang(builder,source,plan)
    if root==CONGLONG_HUALONG:
        from native_player_combat_conglong_hualong import finish_builder
        finish_builder(builder,s.phase)
    batch=builder.finish();_allowed(batch,root=root,facts=facts)
    state=copy.deepcopy(builder.state)
    if plan['damage']>0:
        from native_career_public_combat import impact
        impact(state,dict(facts,now=plan['quoted_at']),plan)
    result=SourceResult(_SEAL,s,batch,state,batch.power_changes(),hit,facts,'')
    return replace(result,signature=_result_signature(result))


def validate_result(result,*,stage='settle'):
    if type(result)is not SourceResult or result.seal is not _SEAL or result.signature!=_result_signature(result):
        raise ValueError('真人主击源方结果签名改变')
    validate_source(result.source,stage=stage)
    _validate_target_facts(result.source,result.facts)
    result.batch.validate(result.source.entry.profile,result.source.before_state,result.facts)
    _allowed(result.batch,root=result.source.facts['root'],facts=result.facts)
    return True
