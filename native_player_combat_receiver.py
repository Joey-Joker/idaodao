"""原切磋普通主击受方：完整防护报价、独立Store草稿和唯一提交后安装。

职业→蝙蝠盾→神兵沿用本角色原owner；LOCAL切磋致命保留1气血在这些
防护之后计算。源方只提供已封印副本和RNG状态，不读取远端Entry/Store。
"""
from dataclasses import replace,asdict,dataclass
import copy,math,random
from native_dungeon_damage import player_from_profile
from native_dungeon_packets import build_unit_powers
import family_league as league
import family_manor_battle as manor_battle
import family_free_war
import family_free_war_report
from native_player_combat_transfer import Prepared,TransferRejected
from native_player_combat_incoming import ROOT,attack_facts,Unsupported,preflight_snapshot
from native_player_combat_skills import WEIMING,DAOSHENG,DRIVER,HEGUANG,DAFA,WUJI,GUIXUAN,CHANGSHENG_BURST,CHANGSHENG_RIGHT,CONGLONG_TAOTIE,SHENWEI_ARROW,WUDU_BLACK,TAIBAI_FENGLEI,check as check_skill
import native_player_combat_damage as damage
import native_combat_effect_pipeline as pipeline
import native_career_incoming as career
import native_career_action_owner as actions
import native_bianfu_local_bridge as bianfu
import native_career_speed_runtime as speed
import native_career_self_conditions as self_break
import native_player_combat_control as control
import native_player_combat_daosheng_wuqu as daosheng_wuqu
from native_player_combat_skills import CHANGSHENG_HIGH,TIANXIANG_BLOOD,CONGLONG_BAXIA,XUEYI_WEIMAN

POLICY='LOCAL original duel;career then Bianfu then God then lethal HP1'


@dataclass(frozen=True)
class SecondContact:
    defender:object
    incoming:dict
    rolls:tuple
    hit:bool
    at:float


def _blocked_counter(owner,e,relation,blocker):
    """Keep 18110401's target operation when 18110501 does not cast."""
    from native_zhenwu_visual_resources import clear_counter_target

    before=copy.deepcopy(e.state);before_serial=e.serial
    retained=owner.store.state
    state=copy.deepcopy(relation.target_snapshot.state)
    packets=[]
    if relation.counter['origin']['brace']:
        clear_counter_target(state,e.actor,packets)
    install_brace=control.prepare_brace_without_hit(owner,e,relation,state,packets)
    proposed=copy.deepcopy(retained)

    def validate():
        relation.service.validate(relation,relation.target)
        if owner.store.state is not retained or e.state!=before or e.serial!=before_serial:
            raise TransferRejected('上善反击前置受方状态已改变')

    def install():
        if owner.store.state is not proposed:raise ValueError('上善反击前置须在受方提交后安装')
        e.state=state
        if install_brace is not None:install_brace()

    return Prepared(proposed,validate,install,dict(plan=None,counter=None,hit=False,blocked_counter_child=blocker),tuple(packets))


def purepreflight(snapshot,at,root=ROOT,*,skill_facts=None):
    """源owner仅凭已签名副本拒绝首片尚无跨玩家接收方的状态。"""
    return preflight_snapshot(snapshot,at,attack_facts(root)if skill_facts is None else skill_facts)


def prepare(owner,e,relation,*,caster,event_modifiers,career_modifiers,rng_state,event_id,source_facts=None,
            second_probe=False,second_contact=None,manor_commander=False,manor_guard_defence=False):
    relation.service.validate(relation,relation.target)
    root=relation.root;skill=source_facts['phase']if source_facts is not None else root
    check_skill(root,skill,counter=relation.counter is not None)
    from native_player_combat_heguang import request_facts,incoming_facts
    request_facts(relation,source_facts)
    heguang_area=root==DRIVER and 'heguang_player_geometry' in relation.driver
    confirmed_heguang_apply=heguang_area and 'heguang_contact' in relation.driver
    if confirmed_heguang_apply and second_contact is None:
        raise TransferRejected('和光破军驱影接触回执缺少受方封存命中')
    skill_facts=incoming_facts(relation)
    if root==XUEYI_WEIMAN:
        from native_player_combat_xueyi_area import wuqu_suppression
        controlled=wuqu_suppression(relation.source_snapshot.profile,source_facts)
        skill_facts.update(attack_has_control=controlled,incoming_control_ordinary=controlled)
    if root==TIANXIANG_BLOOD:
        from native_tianxiang_current_source import blood_wuqu_requested
        controlled=blood_wuqu_requested(relation.source_snapshot.profile,source_facts)
        skill_facts.update(attack_has_control=controlled,incoming_control_ordinary=controlled)
    from native_player_combat_wudu_soul import BURST as WUDU_SOUL_BURST,request_facts as wudu_soul_facts
    if source_facts is not None and WUDU_SOUL_BURST in source_facts:
        wudu_soul_facts(relation,source_facts)
        skill_facts.update(attack_has_control=False,incoming_control_ordinary=False)
    from native_zhenwu_shouzhong_swords import LEAVES as SWORD_LEAVES
    if root==DAFA and skill in SWORD_LEAVES:
        skill_facts=dict(skill_facts,attack_is_ranged=True)
    shadow_heguang=root==DRIVER and relation.driver['parent']==HEGUANG
    from native_entry_world import snapshot
    try:context=snapshot(owner,dict(spell=root,flow=relation.flow,target=0,observe_only=True))
    except ValueError as error:
        if str(error)not in('entry_world_owner_inactive','fresh_native_position_unavailable'):raise
        raise TransferRejected(str(error))from error
    current=relation.target_snapshot
    if(e is not owner.c.active[0].entry_skills or id(e)!=current.entry_id
       or e.profile!=current.profile or e.fresh_state(context['scope'])!=current.state
       or any(context[k]!=current.context[k]for k in('scope','position','wire_position','powers'))):
        raise TransferRejected('原切磋受方Entry、属性、状态或实际资源已改变')
    powers=copy.deepcopy(context['powers']);scope=context['scope']
    if root==CHANGSHENG_HIGH:
        from native_player_combat_changsheng_high import request_facts as high_facts,WUQU
        from native_career_mechanic_state import selected_knack
        facts=high_facts(relation,source_facts)
        controlled=(selected_knack(relation.source_snapshot.profile,WUQU)
                    or facts['changsheng_high_fengling'] and facts['last_phase'])
        skill_facts.update(attack_has_control=controlled,incoming_control_ordinary=controlled)
    if root==CHANGSHENG_BURST:
        from native_player_combat_changsheng_burst import immediate_wuqu,wuqu_facts
        wuqu_skill=wuqu_facts(relation,source_facts)
        if wuqu_skill is not None and (immediate_wuqu(e,relation,wuqu_skill,e.clock())
                                      or not wuqu_skill['changsheng_burst_fengling']):
            skill_facts.update(attack_has_control=True,incoming_control_ordinary=True)
    if relation.weiming_shadow is not None:
        from native_player_combat_weiming_shadow import check_target,project_caster
        check_target(e,relation,current.state)
        caster=project_caster(relation,caster)
    node=caster.skill_catalog['nodes'][str(skill)]
    if relation.counter is not None:
        from native_dungeon_damage import _reach
        from native_player_combat_skills import SHANGSHAN_COUNTER
        minimum,maximum=_reach(node,({'node':caster.skill_catalog['nodes'][str(SHANGSHAN_COUNTER)]},))
    else:
        from native_player_combat_phase import _selection_bounds
        minimum,maximum=_selection_bounds(node['selection'])
    if heguang_area or root==HEGUANG and relation.zhenwu_area is not None:
        from native_player_combat_heguang import POJUN_AREA_BROAD_PHASE_CM,POJUN_SHADOW_MAX_CM
        maximum=POJUN_SHADOW_MAX_CM if heguang_area else POJUN_AREA_BROAD_PHASE_CM
    hit_position=second_contact.defender.position if confirmed_heguang_apply else context['position']
    if root==TAIBAI_FENGLEI and 'fenglei_pojun_area' in source_facts:
        from native_player_combat_fenglei_area import request_facts as area_facts,contains,MARK
        area_facts(relation,source_facts)
        if not contains(source_facts[MARK]['center'],hit_position):
            raise TransferRejected('风雷破军受方已离开饮血目标中心范围')
        skill_facts.update(attack_has_control=False,incoming_control_ordinary=False)
    distance=math.dist(caster.position[:3],hit_position[:3])
    from native_entry_skills import exceeds_selection_height
    if(caster.position[3]!=hit_position[3]
       or not minimum<=distance<=maximum
       or exceeds_selection_height(node['selection'],caster.position,hit_position)):
        raise TransferRejected('原切磋目标超出本段范围、高差或物理层')
    if root==WUDU_BLACK:
        from native_wudu_description_source import in_black_area
        if not in_black_area(relation.source_snapshot.profile,node['selection'],caster.position,hit_position,source_facts['black_direction']):
            raise TransferRejected('黑雾刀法目标已移出前方矩形')
    if root==SHENWEI_ARROW:
        from native_shenwei_description_source import arrow_width,in_front
        width=arrow_width(relation.source_snapshot.profile)
        if not in_front(caster.position,hit_position,source_facts['shenwei_arrow_direction'],node['selection']['range'],width):
            raise TransferRejected('贯甲箭目标不在前方范围')
    if relation.counter is not None:
        from native_player_combat_counter import blocked_child
        blocker=blocked_child(relation,e.clock())
        if blocker is not None:return _blocked_counter(owner,e,relation,blocker)
    target_facts=None
    if source_facts is not None:
        from native_player_combat_phase import rebase_target,quote_source
        target_facts=rebase_target(source_facts,current)
        if confirmed_heguang_apply:
            if (tuple(source_facts['target_position'])!=tuple(second_contact.defender.position)
                or context['position'][3]!=second_contact.defender.position[3]):
                raise TransferRejected('和光破军驱影原接触姿态与当前目标物理层不符')
            target_facts.update(target_position=tuple(source_facts['target_position']),
                distance=source_facts['distance'],distance_cm=source_facts['distance_cm'],
                target_distance=source_facts['distance'],attack_distance=source_facts['attack_distance'],
                target_wire_position=tuple(source_facts['target_wire_position']))
        if root==DAOSHENG and target_facts['target_dingli_broken'] is True and self_break.enabled(e):
            was_broken=self_break.facts(e,context)['source_dingli_broken']
            target_facts.update(target_broken=was_broken,target_dingli_broken=was_broken)
        if root==DRIVER and relation.driver['parent']==DAFA:
            from native_career_driver_parent import dafa_front
            if not dafa_front(relation.driver['origin'],context['position'],relation.driver['direction']):
                raise TransferRejected('道法驱影对手不在影子前方范围')
        if shadow_heguang and not heguang_area and relation.driver['anchor']!=relation.target.actor:
            from native_career_driver_parent import heguang_near
            if not heguang_near(relation.driver['center'],context['position']):
                raise TransferRejected('和光驱影对手已离开选定目标周围')
        if root==CHANGSHENG_BURST:
            from native_player_combat_changsheng_burst import validate_target_facts
            validate_target_facts(source_facts,context)
        if root==CHANGSHENG_RIGHT:
            from native_player_combat_changsheng_right import validate_target_facts
            validate_target_facts(source_facts,context)
        if root==CHANGSHENG_HIGH:
            from native_player_combat_changsheng_high import validate_target_facts
            validate_target_facts(source_facts,context)
        if root==15322450:
            from native_player_combat_shenwei_pojun import validate_target_facts
            validate_target_facts(source_facts,context)
        if root==CONGLONG_TAOTIE:
            from native_player_combat_conglong_taotie import validate_target_facts
            validate_target_facts(source_facts,context)
        if relation.zhenwu_area is not None or root==DAFA and 'area_geometry' in source_facts:
            from native_player_combat_zhenwu_area import check_target
            check_target(source_facts,context['position'])
        if relation.wanxiang_counter is not None:
            from native_player_combat_wanxiang_counter import modifiers as wanxiang_modifiers
            career_modifiers=wanxiang_modifiers(relation.source_snapshot.profile,relation.source_snapshot.before,target_facts)
        elif relation.zhenwu_area is None:
            career_modifiers=quote_source(relation.source_snapshot.profile,relation.source_snapshot.before,target_facts)
            if heguang_area:
                from native_player_combat_heguang import pojun_area_multiplier
                career_modifiers=replace(career_modifiers,damage_factor=career_modifiers.damage_factor*
                    pojun_area_multiplier(target_facts['heguang_damage_count']))
    eligibility=purepreflight(current,e.clock(),root,skill_facts=skill_facts)
    if eligibility['blocked']:raise Unsupported(eligibility['blocked'])
    retained_store=owner.store.state;retained_copy=copy.deepcopy(retained_store)
    rng=random.Random();rng.setstate(rng_state)
    defender=player_from_profile(e.profile,e.actor,hp=powers[0],dingli=powers[3],position=context['position'])
    defender=e.modify_combatant(defender,context=context)
    drinking=None
    if root==DAOSHENG:
        import native_player_combat_drinking as drink
        drinking=drink.prepare(source_facts[drink.PROGRESS],caster,defender,
            source_profile=relation.source_snapshot.profile,source_facts=source_facts,
            request_digest=relation.daosheng,target_snapshot=current,career_modifiers=career_modifiers,
            now=e.clock(),policy=drink.POLICY)
        caster=drinking.caster;career_modifiers=drinking.career
        skill_facts['incoming_unblockable']=career_modifiers is not None and career_modifiers.unblockable
    if root==WUJI:
        import native_player_combat_drinking as drink
        drinking=drink.prepare_wuji(caster,defender,source_profile=relation.source_snapshot.profile,
            source_facts=source_facts,request_digest=drink._sha(source_facts),target_snapshot=current,
            career_modifiers=career_modifiers,now=e.clock())
        caster=drinking.caster;career_modifiers=drinking.career
        skill_facts['incoming_unblockable']=career_modifiers is not None and career_modifiers.unblockable
    ctl=career.Controller(owner,e,context,attacker=relation.source.actor,skill=skill,
                          flow=relation.flow,action_owner=actions,player_source=relation,player_drinking=drinking)
    if second_contact is not None and e.profile['id']==1:
        contact_modifiers=second_contact.incoming.get('incoming_modifiers')
        # 人数报价沿原接触命中，接触之后的新腾空不能改写本次规避判定。
        ctl.context['yanhui_contact_evading']=(contact_modifiers is not None
            and contact_modifiers.hit_chance_override==0)
    original_packets=()
    if root==WEIMING and relation.weiming_shadow is None:
        from native_player_combat_weiming import target_state
        _,ctl._base_state,original_packets=target_state(e,relation,skill)
    elif root==DRIVER and relation.driver['parent']==WEIMING:
        from native_player_combat_driver import weiming_target
        original_packets=weiming_target(e,relation,ctl._base_state)
    if relation.counter is not None and relation.counter['origin']['brace']:
        from native_zhenwu_visual_resources import clear_counter_target
        counter_packets=[]
        clear_counter_target(ctl._base_state,e.actor,counter_packets)
        original_packets=tuple(counter_packets)
    defender=ctl.pre_quote_stats(defender)
    quote_args=ctl.quote_arguments()
    if second_contact is not None:
        frozen=second_contact.defender
        if ((defender.actor_id,defender.hp,defender.max_hp,defender.dingli,defender.max_dingli)!=(
            frozen.actor_id,frozen.hp,frozen.max_hp,frozen.dingli,frozen.max_dingli)
            or defender.position!=frozen.position and not confirmed_heguang_apply):
            raise TransferRejected('破军二段接触后原受方气血、定力或姿态改变')
        defender=frozen
        quote_args=second_contact.incoming
    at=e.clock() if second_contact is None else second_contact.at
    defended = defender
    if manor_guard_defence:
        from family_manor_guard_combat import DEFENCE_FACTOR
        defended = replace(defender, hp_damage_multiplier=defender.hp_damage_multiplier*DEFENCE_FACTOR)
    if root==SHENWEI_ARROW:
        from native_shenwei_player_armor import apply_pojun_damage
        career_modifiers=apply_pojun_damage(relation,skill,target_facts['target_state'],at,career_modifiers)
    original=damage.quote(relation,relation.target,skill,caster,defended,rng=rng,now=at,
        event_modifiers=event_modifiers,career_modifiers=career_modifiers,drinking=drinking,**quote_args)
    if second_probe or second_contact is not None:
        hit,=original['hits']
        if second_contact is not None and (tuple(hit['rolls']),hit['hit'])!=(second_contact.rolls,second_contact.hit):
            raise ValueError('破军二段人数倍率改变原受方命中抽取')
    if root==TAIBAI_FENGLEI or root==DRIVER and relation.driver['parent']==DAOSHENG:
        target_facts['target_super_armor']=control.superarmor(e,ctl._base_state,scope,original['quoted_at'])
    if root==WUDU_BLACK:
        skill_facts=incoming_facts(relation,attack_quote=original)
    ctl.attach_player_quote(original)
    shield=getattr(e,'bianfu_controller',None);god=getattr(owner.c,'shenbing_combat',None)
    controller_scopes={god:current.view_key[1]} if god is not None and relation.battlefield is not None else None
    incoming=pipeline.quote(scope,event_id,original['incoming_damage'],powers,(ctl,shield,god),
                            controller_scopes=controller_scopes)
    shield_stage=next((s for s in incoming.stages if s.controller is shield),None)
    facts=dict(skill_facts,incoming_quote=original)
    at=e.clock()
    if shield_stage is not None:
        facts['bianfu_transition']=shield_stage.transition;at=shield_stage.transition.at
    eligibility=preflight_snapshot(current,at,facts)
    if not eligibility['ready']:raise Unsupported((*eligibility['blocked'],*eligibility['required_quotes']))
    auxiliary=bianfu.prepare_incoming(owner,e,incoming,context)
    transition=next(s.transition for s in incoming.stages if s.controller is ctl)
    transition=ctl.compose_auxiliary(transition,auxiliary)
    incoming=replace(incoming,stages=tuple(replace(s,transition=transition)if s.controller is ctl else s
                                        for s in incoming.stages))
    from native_player_combat_counter import intent as counter_intent
    counter=counter_intent(transition,relation,original)
    baoyu=None
    if e.profile['id']==4:
        from native_player_combat_baoyu import intent as baoyu_intent
        baoyu=baoyu_intent(transition,relation)
    defeat=incoming.killed
    if defeat and relation.battlefield is None:
        incoming=replace(incoming,after=tuple((i,1,mx)if i==0 else(i,v,mx)for i,v,mx in incoming.after),
                         feedback_damage=max(0,powers[0][0]-1))
    effective = original
    if root==16106001:
        from native_taibai_player_feiyan import completion_dingli
        effective=dict(original,new_dingli=completion_dingli(relation,source_facts,original['new_dingli']))
    effective = career.protect_incoming_dingli(effective, transition)
    changes=incoming.power_changes();final_dp=effective['new_dingli']
    if 3 in changes:
        cur,maximum=changes[3]
        loss=0 if counter is not None else effective['expected_dingli'][0]-effective['new_dingli'][0]
        final_dp=(max(0,min(maximum,cur-loss)),maximum)
    elif counter is not None:final_dp=original['expected_dingli']
    changes[3]=tuple(final_dp)
    if (root==CONGLONG_BAXIA and second_contact is not None and second_contact.hit
        and current.profile['id']==2 and source_facts['target_count']==1):
        from native_career_mechanic_state import selected_knack
        if selected_knack(relation.source_snapshot.profile,11111012):
            # 原长提示未注明基数。沿用本地职业资源百分比规则，按上限取整。
            rage,maximum=changes.get(9,powers[9])
            changes[9]=(max(0,rage-maximum//10),maximum)
    hp_lost=max(0,powers[0][0]-incoming.hp_after[0])
    league_side=relation.battlefield[1] if relation.battlefield is not None and isinstance(relation.battlefield[1],league.CombatSide) else None
    manor_side=relation.battlefield[1] if relation.battlefield is not None and isinstance(relation.battlefield[1],manor_battle.CombatSide) else None
    free_war = relation.battlefield is not None and isinstance(relation.battlefield[1], family_free_war.CombatSide)
    receiver_policy = (league.PVP_POLICY if league_side else 'manor challenge' if manor_side else 'family free war' if free_war
                       else 'xiaoye final' if relation.battlefield is not None else POLICY)
    plan=dict(effective,damage=hp_lost if relation.battlefield is not None else incoming.feedback_damage,
              new_hp=incoming.hp_after,new_dingli=tuple(final_dp),
              killed=defeat and relation.battlefield is not None,
              duel_defeat=defeat and relation.battlefield is None,
              receiver_policy=receiver_policy)
    if plan['duel_defeat']:
        duel=relation.service.duels[relation.duel]
        plan['duel_elapsed_seconds']=relation.service.registry.clock()-duel.starts
    mingyu_absorption=None
    from native_player_combat_yihua_wuyun import prepare_mingyu_absorption
    mingyu_absorption=prepare_mingyu_absorption(relation,source_facts,powers,plan,rng,changes,event_id)
    if root==DAOSHENG:
        from native_player_combat_daosheng import receipt,RECEIPT
        plan['target_dingli_broken']=(final_dp[1]>0 and final_dp[0]==0
            and (original['expected_dingli'][0]>0 or target_facts['target_dingli_broken'] is True))
        plan[RECEIPT]=receipt(drinking,relation,original)
    elif root==WUJI:
        plan['player_wuji_drinking']=dict(policy=drinking.policy,qualified=drinking.qualified,
            expected_hp=tuple(original['expected_hp']),projection=drinking.signature)
    proposed=god.replace_state(retained_store,incoming)if god is not None else copy.deepcopy(retained_store)
    proposed.powers[0]=incoming.hp_after
    for index,pair in changes.items():
        if index in(0,1,4):proposed.powers[index]=pair
    proposed=ctl.merge_store_proposal(transition,proposed)
    if relation.battlefield is not None:
        if league_side:
            league.record_hit(proposed.social,relation.source.actor,league_side,hp_lost,plan['killed'])
            if plan['killed']:
                proposed.social['league_revive_at']=math.ceil(owner.store.wall_clock())+league.REVIVE_SECONDS
        elif manor_side:
            now = owner.store.wall_clock()
            manor_battle.record_hit(proposed.social, manor_side, int(now), relation.source.actor,
                                    hp_lost, plan['killed'], commander=manor_commander)
            if plan['killed']:
                from native_family_npc_combat import REVIVE_SECONDS
                proposed.social['manor_revive_at'] = math.ceil(now) + REVIVE_SECONDS
                plan['manor_achievement_event'] = manor_battle.KILL_ACHIEVEMENT_EVENTS[manor_side.raid]
        elif free_war:
            family_free_war_report.record_hit(proposed.social['free_war_stats'], relation.battlefield,
                                              relation.source.actor, scope[1], int(owner.store.wall_clock()),
                                              hp_lost, plan['killed'])
            if plan['killed']:
                from native_family_npc_combat import REVIVE_SECONDS
                proposed.social['free_war_revive_at'] = math.ceil(owner.store.wall_clock()) + REVIVE_SECONDS
                proposed.social['free_war_ward'] = None
        else:
            from family_xiaoye import record_pvp_damage
            record_pvp_damage(proposed.social,relation.source.actor,relation.battlefield[0],hp_lost)
            if plan['killed']:
                from native_family_npc_combat import REVIVE_SECONDS
                proposed.social['xiaoye_revive_at']=math.ceil(owner.store.wall_clock())+REVIVE_SECONDS
    projected_speed=speed.incoming(owner,e,transition,proposed)
    if isinstance(projected_speed,speed.Unavailable):raise Unsupported(('self_speed_owner_unavailable:'+projected_speed.reason,))
    broken=self_break.prepare_incoming(owner,e,incoming,original,plan,proposed,final_dingli=final_dp)
    controlled=control.prepare(owner,e,relation,transition,incoming,original,plan,proposed,source_facts,event_id)
    from native_player_combat_wuji_motion import prepare as prepare_wuji_motion,validate as validate_wuji_motion,installed as install_wuji_motion
    wuji_motion=prepare_wuji_motion(owner,e,relation,transition,incoming,original,plan,proposed,source_facts,event_id)
    wuqu=daosheng_wuqu.prepare(owner,e,relation,transition,incoming,original,plan,proposed,source_facts,event_id)
    from native_player_combat_heguang import prepare_player_slow
    slow=prepare_player_slow(e,relation,transition,original,plan,source_facts)
    if controlled is not None and target_facts is not None:target_facts['target_control_immune']=controlled.resisted
    if root==CHANGSHENG_BURST and controlled is not None:
        plan['changsheng_burst_wuqu_applied']=bool(controlled.slots)
    if root==GUIXUAN and relation.battlefield is not None and controlled is None:
        target_facts['target_control_immune']=control._resisted(e,transition,incoming,original['quoted_at'])
    packets=original_packets+tuple(incoming.packets)+tuple(p for a in auxiliary for p in a.packets)
    if controlled is not None:packets+=tuple(controlled.packets)
    if slow is not None:packets+=slow[0]
    if projected_speed is not None:packets+=tuple(projected_speed.packets)
    packets+=(build_unit_powers(e.actor,powers={**changes,0:incoming.hp_after}),)
    if plan['killed']:
        from native_dungeon_packets import build_unit_dead
        packets+=(build_unit_dead(e.actor,timestamp=int(owner.store.wall_clock())),)
        if league_side:
            from intro_protocol import build_generic_event
            packets+=(build_generic_event(1,league.EVENT,league.REVIVE_NOTICE),)
        elif manor_side is not None and not manor_side.raid:
            row = proposed.social['manor_combat'][str(manor_side.instance)]
            if not manor_battle.personal_morale(row):
                from intro_protocol import build_generic_event
                packets += (build_generic_event(1, manor_battle.EVENT, manor_battle.PERSONAL_EXHAUSTED_NOTICE),)
    effect=owner.c.active[1].bag.effect_handler
    from native_career_public_combat import NS as combat_status,renewed
    receiver_combat=None
    if not second_probe and plan['damage']>0:
        receiver_combat=renewed(current.state['status'].get(combat_status),scope,plan['quoted_at'],
            source_root=root,flow=relation.flow,source_actor=relation.source.actor,source_entry=relation.source_snapshot.entry_id)
    installed=False

    def validate():
        if installed:raise ValueError('原切磋受方已安装，不能重放')
        if owner.store.state is not retained_store or owner.store.state!=retained_copy:
            raise TransferRejected('原切磋受方Store在提交前改变')
        relation.service.validate(relation,relation.target)
        from native_conglong_team_source import pvp_qisha_sources
        if pvp_qisha_sources(relation)!=original['conglong_mowu_sources']:
            raise TransferRejected('从龙陌雾来源在真人伤害提交前改变')
        if league_side is not None and league.pvp_identity(owner)!=league_side:
            raise TransferRejected('天地风云联赛当前场次或战斗时段已变更。')
        if manor_side is not None and manor_battle.pvp_identity(owner)!=manor_side:
            raise TransferRejected('领地战当前场次或战斗时段已变更。')
        actual=dict(effect.powers);actual.update(owner.store.state.powers)
        if actual!=powers or e.state!=ctl._before_live_state:
            raise TransferRejected('原切磋受方powers或状态在提交前改变')
        pipeline.validate(incoming,scope,actual)
        for a in auxiliary:bianfu.validate(a,a.before_powers)
        speed.validate(projected_speed);self_break.validate(broken);control.validate(controlled)
        daosheng_wuqu.validate(wuqu)
        validate_wuji_motion(wuji_motion)
        actions.validate_store_draft(transition.effects,proposed)
        return True

    def install():
        nonlocal installed
        if installed or owner.store.state is not proposed:raise ValueError('原切磋受方须唯一准确Store提交后安装')
        pipeline.committed(incoming)
        for a in auxiliary:bianfu.committed(a,a.before_powers)
        ctl.install_after_store(transition)
        effect.powers.update(proposed.powers)
        effect.powers.update(changes)
        self_break.installed(broken,committed_store=proposed)
        committed_speed=projected_speed
        if root==16109001 and projected_speed is not None:
            from native_taibai_player_poxue_effects import bind_committed_speed
            committed_speed=bind_committed_speed(projected_speed,transition)
        speed.installed(owner,e,committed_speed,())
        control.installed(controlled,committed_store=proposed)
        daosheng_wuqu.installed(wuqu,committed_store=proposed)
        install_wuji_motion(wuji_motion,committed_store=proposed)
        if e.profile['id']==7:
            from native_player_combat_tianxiang_threshold import installed as install_threshold
            install_threshold(owner,e,relation,transition,committed_store=proposed)
        if e.profile['id']==9:
            from native_player_combat_yihua_huajian import installed as install_huajian
            install_huajian(owner,e,relation,transition,committed_store=proposed)
        if slow is not None:slow[1]()
        if receiver_combat is not None:e.state['status'][combat_status]=receiver_combat
        installed=True

    if relation.weiming_shadow is not None:
        plan['original_numeric_leaf']=relation.weiming_shadow[0]
        plan['damage_source_actor']=relation.weiming_shadow[2]
    if target_facts is not None:
        # Complete Entry state is sealed and used locally. Scene-lifetime Buffs
        # may use infinite deadlines, while an ACK carries finite hit facts.
        target_facts.pop('target_state')
    value=dict(plan=plan,after_rng=rng.getstate(),defeat=defeat,counter=counter,
               hit=any(h['hit']for h in original['hits']),policy=POLICY,
               target_facts=target_facts,source_modifiers=asdict(career_modifiers)if career_modifiers is not None else None)
    if mingyu_absorption is not None:value['mingyu_absorption']=mingyu_absorption
    if (relation.counter is not None and plan['damage'] and not relation.counter['origin']['armor']
        and control.COUNTER_DOWN in controlled.slots):
        from native_zhenwu_target_visuals import shangshan_counter_hit
        visual=shangshan_counter_hit(plan,relation.flow,caster.position,context['position'])
        packets+=(visual,)
        value['counter_visual']=visual
    if baoyu is not None:value['baoyu_wuqu']=baoyu
    if getattr(ctl,'baohun_reaction',None) and not (plan['killed'] or plan['duel_defeat']):
        value['baohun_reaction']=ctl.baohun_reaction
    if e.profile['id']==3:
        from native_player_combat_gaibang_counter import intent as drinking_intent
        reaction=drinking_intent(transition,relation,original)
        if reaction is not None:value['gaibang_counter']=reaction
    if e.profile['id']==13:
        from native_player_combat_wanxiang_counter import intent as wanxiang_intent
        reaction=wanxiang_intent(transition,relation,original)
        if reaction is not None:value['wanxiang_counter']=reaction
    if root==GUIXUAN:
        from native_player_combat_zhenwu_area import gather_intent
        value['guixuan_gather']=gather_intent(relation,transition,incoming,plan,source_facts)
    validate()
    draft=Prepared(proposed,validate,install,value,packets,changes)
    if second_probe:return draft,SecondContact(defender,quote_args,tuple(hit['rolls']),hit['hit'],at)
    return draft
