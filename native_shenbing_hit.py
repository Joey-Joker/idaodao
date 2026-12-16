"""Accepted-hit adapter for original drinking conditions;no damage writer."""
from native_shenbing_passives import resources
from native_shenbing_passive_damage import project,quote,POLICY


def handles(root):return root in {r['skill_id']for r in resources()['drinking_roots']}


def enabled(owner,root):
    return bool(handles(root)and owner.store.state.shenbing['rows'].get(11,{}).get('level',0)>=4)


def quote_hit(owner,caster,target,*,root,resolved=None,context=None,flow=None,event_modifiers=None,career_modifiers=None):
    """Return a standard plan,or None for another original skill family.

    Invoke only after the existing owner authenticates a root/issued phase.
    Its normal target-generation/HP CAS and single writer remain authoritative.
    """
    if not enabled(owner,root):return None
    if root not in owner.c.profile.get('skills',()):raise ValueError('Drinking root not currently learned')
    if context is None:
        if type(flow)is not int:raise ValueError('Accepted drinking flow required')
        from native_world_mob_runtime import WorldMobRuntime
        if isinstance(owner,WorldMobRuntime):
            from native_entry_world import snapshot
            context=snapshot(owner,dict(spell=root,flow=flow,target=target.actor_id,observe_only=True))
        else:
            from native_entry_runtime import _snapshot
            context=_snapshot(owner,dict(spell=root,flow=flow,target=target.actor_id,observe_only=True))
    if context.get('target')!=target.actor_id:raise ValueError('Drinking target scope changed')
    pair=context.get('target_powers',{}).get(0)
    if pair is None or tuple(pair)!=(target.hp,target.max_hp):raise ValueError('Drinking target HP changed')
    entry=getattr(owner.c.active[0],'entry_skills',None);ids=[];groups=[]
    if entry is not None:
        state=entry.fresh_state(context['scope']);now=entry.clock()
        for buff in state.get('buffs',{}).get(str(target.actor_id),{}).values():
            if buff.get('until',0)<=now:continue
            if type(buff.get('id'))is int:ids.append(buff['id'])
            if buff.get('definition_captured')and type(buff.get('group'))is int:groups.append(buff['group'])
    rage=context.get('target_powers',{}).get(9)
    proposal=project(owner.store.state.shenbing,caster,target,root_skill=root,resolved_skill=resolved,
        target_rage=rage,target_buff_ids=ids,target_buff_groups=groups,
        owned_decorators=owner.c.profile.get('deco_ids',()),policy=POLICY)
    return quote(proposal,rng=owner.rng,now=owner.clock(),event_modifiers=event_modifiers,career_modifiers=career_modifiers)


def quote_player(owner,skill,caster,target,*,root,resolved_spell=None,context=None,flow=None,document_combat=None,remote_image=None,owned_image=None,**kwargs):
    from native_dungeon_mechanics import project
    if document_combat is None:
        caster=project(owner,caster)
        if owned_image is not None:
            from native_career_image_damage import validate
            validate(owned_image)
            if(owned_image.owner.owner.store is not owner.store or target.actor_id!=owned_image.target.actor
                or target.position!=tuple(owned_image.image['physical'])):raise ValueError('Owned mirror numeric subject or pose changed')
        elif remote_image is not None:
            from native_career_image_remote import validate
            validate(remote_image)
            if(remote_image.owner.store is not owner.store or target.actor_id!=remote_image.offer['subject']
                or target.position!=tuple(remote_image.offer['physical'])):raise ValueError('Remote mirror numeric subject or pose changed')
            # 镜像继承源连接已投影的战斗快照；同号本地NPC不拥有此目标。
        else:target=project(owner,target)
    else:
        from native_dungeon_combat import COMBAT_TYPES
        if type(document_combat)not in COMBAT_TYPES or document_combat.m.r.store is not owner.store or document_combat.m is not owner.document_mechanics:raise ValueError('当前久蚩暂存伤害所属owner不符')
        document_combat.validate_base();caster=document_combat.project(caster);target=document_combat.project(target)
    plan=quote_hit(owner,caster,target,root=root,resolved=resolved_spell if resolved_spell is not None else skill,
        context=context,flow=flow,event_modifiers=kwargs.get('event_modifiers'),career_modifiers=kwargs.get('career_modifiers'))
    if plan is not None:return plan
    from native_dungeon_damage import quote_player_attack
    if target.cannot_block_until and 'now' not in kwargs:kwargs['now']=owner.clock()
    return quote_player_attack(skill,caster,target,resolved_spell=resolved_spell,**kwargs)


def quote_selected(world,caster,cast,accepted_spell,*,event_modifiers=None,career_modifiers=None):
    """Original public single-target envelope around the accepted drinking hit."""
    from world_mob_combat import request_target,_mob,_context
    request=cast['request'];actor=request_target(request);mob=world.state['mobs'][actor]
    npc=_mob(mob,_context(world.state),generation=cast['generation'],service_actor_ids=world.c.npcs.by_actor)
    plan=quote_hit(world,caster,npc,root=request['spell_id'],resolved=accepted_spell,flow=request['request_flow'],
        event_modifiers=event_modifiers,career_modifiers=career_modifiers)
    if plan is None:raise ValueError('Owned drinking single-target quote required')
    receipt=f"{world.scene}:{world.mall.actor}:{cast['serial']}"
    if receipt in world.state['receipts']:raise ValueError('Duplicate drinking cast')
    return dict(context=_context(world.state),receipt=receipt,cast_serial=cast['serial'],request_flow=request['request_flow'],
        target=actor,template_id=mob['template_id'],generation=mob['generation'],expected_position=tuple(mob['physical_position']),
        damage_plan=plan,death_token=f"{world.scene}:{actor}:{mob['generation']}"if plan['killed']else None,
        resources_consumed=False,rewards=None)
