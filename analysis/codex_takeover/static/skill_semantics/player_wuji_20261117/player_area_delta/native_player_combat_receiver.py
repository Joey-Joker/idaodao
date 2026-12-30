"""原切磋普通主击受方：完整防护报价、独立Store草稿和唯一提交后安装。

职业→蝙蝠盾→神兵沿用本角色原owner；LOCAL切磋致命保留1气血在这些
防护之后计算。源方只提供已封印副本和RNG状态，不读取远端Entry/Store。
"""
from dataclasses import replace,asdict
import copy,math,random
from native_dungeon_damage import player_from_profile
from native_dungeon_packets import build_unit_powers
from native_player_combat_transfer import Prepared,TransferRejected
from native_player_combat_incoming import ROOT,attack_facts,Unsupported,preflight_snapshot
from native_player_combat_skills import WEIMING,DAOSHENG,DRIVER,WUJI,check as check_skill
import native_player_combat_damage as damage
import native_combat_effect_pipeline as pipeline
import native_career_incoming as career
import native_career_action_owner as actions
import native_bianfu_local_bridge as bianfu
import native_career_speed_runtime as speed
import native_career_self_conditions as self_break
import native_player_combat_control as control
import native_player_combat_daosheng_wuqu as daosheng_wuqu

POLICY='LOCAL original duel;career then Bianfu then God then lethal HP1'


def purepreflight(snapshot,at,root=ROOT,*,skill_facts=None):
    """源owner仅凭已签名副本拒绝首片尚无跨玩家接收方的状态。"""
    return preflight_snapshot(snapshot,at,attack_facts(root)if skill_facts is None else skill_facts)


def prepare(owner,e,relation,*,caster,event_modifiers,career_modifiers,rng_state,event_id,source_facts=None):
    relation.service.validate(relation,relation.target)
    root=relation.root;skill=source_facts['phase']if source_facts is not None else root
    check_skill(root,skill)
    from native_player_combat_heguang import request_facts,incoming_facts
    request_facts(relation,source_facts)
    skill_facts=incoming_facts(relation)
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
    selection=caster.skill_catalog['nodes'][str(skill)]['selection']
    distance=math.dist(caster.position[:3],context['position'][:3])
    if(caster.position[3]!=context['position'][3]
       or not selection['distanceMin']<=distance<=selection['distanceMax']):
        raise TransferRejected('原切磋和光目标超出原范围或物理层')
    target_facts=None
    if source_facts is not None:
        from native_player_combat_phase import rebase_target,quote_source
        target_facts=rebase_target(source_facts,current)
        career_modifiers=quote_source(relation.source_snapshot.profile,relation.source_snapshot.before,target_facts)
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
    original_packets=()
    if root==WEIMING:
        from native_player_combat_weiming import target_state
        _,ctl._base_state,original_packets=target_state(e,relation,skill)
    defender=ctl.pre_quote_stats(defender)
    original=damage.quote(relation,relation.target,skill,caster,defender,rng=rng,now=e.clock(),
        event_modifiers=event_modifiers,career_modifiers=career_modifiers,drinking=drinking,**ctl.quote_arguments())
    if root==DRIVER and relation.driver['parent']==DAOSHENG:
        target_facts['target_super_armor']=control.superarmor(e,ctl._base_state,scope,original['quoted_at'])
    ctl.attach_player_quote(original)
    shield=getattr(e,'bianfu_controller',None);god=getattr(owner.c,'shenbing_combat',None)
    incoming=pipeline.quote(scope,event_id,original['incoming_damage'],powers,(ctl,shield,god))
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
    defeat=incoming.killed
    if defeat:
        incoming=replace(incoming,after=tuple((i,1,mx)if i==0 else(i,v,mx)for i,v,mx in incoming.after),
                         feedback_damage=max(0,powers[0][0]-1))
    changes=incoming.power_changes();final_dp=original['new_dingli']
    if 3 in changes:
        cur,maximum=changes[3]
        loss=original['expected_dingli'][0]-original['new_dingli'][0]
        final_dp=(max(0,min(maximum,cur-loss)),maximum)
    changes[3]=tuple(final_dp)
    plan=dict(original,damage=incoming.feedback_damage,new_hp=incoming.hp_after,new_dingli=tuple(final_dp),
              killed=False,duel_defeat=defeat,receiver_policy=POLICY)
    if root==DAOSHENG:
        from native_player_combat_daosheng import receipt,RECEIPT
        plan[RECEIPT]=receipt(drinking,relation,original)
    elif root==WUJI:
        plan['player_wuji_drinking']=dict(policy=drinking.policy,qualified=drinking.qualified,
            expected_hp=tuple(original['expected_hp']),projection=drinking.signature)
    proposed=god.replace_state(retained_store,incoming)if god is not None else copy.deepcopy(retained_store)
    proposed.powers[0]=incoming.hp_after
    for index,pair in changes.items():
        if index in(0,1,4):proposed.powers[index]=pair
    proposed=ctl.merge_store_proposal(transition,proposed)
    projected_speed=speed.incoming(owner,e,transition,proposed)
    if isinstance(projected_speed,speed.Unavailable):raise Unsupported(('self_speed_owner_unavailable:'+projected_speed.reason,))
    broken=self_break.prepare_incoming(owner,e,incoming,original,plan,proposed,final_dingli=final_dp)
    controlled=control.prepare(owner,e,relation,transition,incoming,original,plan,proposed,source_facts,event_id)
    wuqu=daosheng_wuqu.prepare(owner,e,relation,transition,incoming,original,plan,proposed,source_facts,event_id)
    if controlled is not None:target_facts['target_control_immune']=controlled.resisted
    packets=original_packets+tuple(incoming.packets)+tuple(p for a in auxiliary for p in a.packets)
    if controlled is not None:packets+=tuple(controlled.packets)
    if projected_speed is not None:packets+=tuple(projected_speed.packets)
    packets+=(build_unit_powers(e.actor,powers={**changes,0:incoming.hp_after}),)
    effect=owner.c.active[1].bag.effect_handler
    installed=False

    def validate():
        if installed:raise ValueError('原切磋受方已安装，不能重放')
        if owner.store.state is not retained_store or owner.store.state!=retained_copy:
            raise TransferRejected('原切磋受方Store在提交前改变')
        relation.service.validate(relation,relation.target)
        actual=dict(effect.powers);actual.update(owner.store.state.powers)
        if actual!=powers or e.state!=ctl._before_live_state:
            raise TransferRejected('原切磋受方powers或状态在提交前改变')
        pipeline.validate(incoming,scope,actual)
        for a in auxiliary:bianfu.validate(a,a.before_powers)
        speed.validate(projected_speed);self_break.validate(broken);control.validate(controlled)
        daosheng_wuqu.validate(wuqu)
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
        speed.installed(owner,e,projected_speed,())
        control.installed(controlled,committed_store=proposed)
        daosheng_wuqu.installed(wuqu,committed_store=proposed)
        installed=True

    value=dict(plan=plan,after_rng=rng.getstate(),defeat=defeat,
               hit=any(h['hit']for h in original['hits']),policy=POLICY,
               target_facts=target_facts,source_modifiers=asdict(career_modifiers)if career_modifiers is not None else None)
    validate()
    return Prepared(proposed,validate,install,value,packets,changes)
