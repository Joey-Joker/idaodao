"""Context facts from the current authenticated socket/combat owners.

No native readers, synthetic party members or fabricated original Buff IDs.
Unknown native target states remain unknown. The existing local control ledger
can prove a local control lease; its origin is retained separately from native
Air/category predicates. Other owners keep their effects to prevent doubling.
"""
import copy,math
from native_career_target_registry import bind,selected,point


def _scalar_groups(profile,root,row):
    operations=[]
    for plan in profile.get('_career_enhancement',{}).get('plans',()):
        if plan.get('skill_id')==row['id']:operations.extend(plan['scalar_operations'])
    operations.extend(row.get('_entry_inherited_scalar',{}).get('operations',()))
    return sorted({op['group_id']for op in operations if op['field']in(4,5)})


def augment(owner,controller,context,*,root,flow,generation,ordinal=0,phase=None,event_id=None,row=None,nearby_by_pose=None):
    """Caller is the existing learned/issued-phase owner, not arbitrary C2S."""
    scope=context.get('scope')
    if (type(scope)is not tuple or len(scope)!=4 or scope[0]!=controller.actor
        or owner.c.active[0].entry_skills is not controller or owner.mall.actor!=controller.actor):
        raise ValueError('Career mechanic fact owner changed')
    if any(type(v)is not int or v<0 for v in(flow,generation,ordinal))or flow>65535:
        raise ValueError('Career mechanic event identity invalid')
    from native_career_event_read import values
    read_state,now,read_scope=values(controller,context)
    if type(now)not in(int,float)or not math.isfinite(now):raise ValueError('Career mechanic clock invalid')
    out=copy.deepcopy(context)
    out.update(root=root,flow=flow,generation=generation,ordinal=ordinal,phase=phase,
        now=now,accepted=True,event_id=event_id or f'{scope}:{root}:{flow}:{generation}:{ordinal}:{phase}')
    out['actor_generation']=id(controller)
    out['position']=point(context['position'])
    out['fact_origins']={}
    if controller.profile['id']==0 and root==18114001:
        out['legacy_yin_gain_applied']=False
        out['wuji_hit_gain_owner']=True
    # Only the owner's local action lock is established here. Original Air is
    # separately projected by native_air_fact, never inferred from height.
    out['controlled']=controller.controlled(controller.actor,context=out)
    out['source_controlled']=out['controlled']
    out['fact_origins']['controlled']='current server-owned control ledger'
    if type(context.get('original_native_is_air'))is bool:
        out['source_airborne']=context['original_native_is_air']
        out['fact_origins']['source_airborne']='original guarded native IsAir fields'
    if controller.profile['id']==7 and root==12107001:
        from native_zhenwu_mechanics import CLOUD_BODY_MAX_HEIGHT_CM
        height=context.get('native_height')
        out['low_airborne']=(context.get('original_native_is_air')is True
            and type(height)in(int,float)and math.isfinite(height)and 0<height<=CLOUD_BODY_MAX_HEIGHT_CM)
        out['fact_origins']['low_airborne']='LOCAL first-jump height boundary;original guarded IsAir and fresh owned terrain height'
    target=context.get('target')
    planning_player_target=None
    from native_career_entity_runtime import friend_target
    friend=friend_target(owner,controller,root,target or 0,flow=flow)
    if friend is not None:
        out.update(target_position=friend['position'],target_generation=friend['generation'],
            target_powers={0:tuple(friend['hp'])},target_count=0,target_player_count=0,player_target_count=0,
            target_alive=True,target_is_enemy=False,target_is_player=False,original_owned_sister_target=True)
    elif target:
        registry=bind(owner,controller,context);snapshot=selected(registry,target,snapshot=False)
        from native_player_combat_targets import PlayerTarget
        if type(snapshot)is PlayerTarget:planning_player_target=snapshot
        out.update(target_generation=snapshot.generation,target_position=snapshot.physical,
            target_powers={0:tuple(snapshot.before['hp']),3:tuple(snapshot.before.get('dingli',(0,0)))},target_is_player=False,
            target_is_boss=registry.private and snapshot.before.get('target_is_boss',True),distance=math.dist(out['position'][:3],snapshot.physical[:3]),
            target_count=1,target_player_count=0,target_alive=True,target_is_enemy=True)
        if root==18105001:
            from native_zhenwu_array_damage import active_mark
            out['shouzhong_qisha_marked']=active_mark(snapshot,now) is not None
            out['fact_origins']['shouzhong_qisha_marked']='committed original 181536 on the current registered NPC generation'
        out['distance_cm']=out['distance'];out['player_target_count']=0
        dp=snapshot.before.get('dingli',(0,0));out['target_broken']=bool(dp[1]>0 and dp[0]==0)
        out['fact_origins']['target_generation']=('local current private spawn object lifetime token'
            if registry.private else'original existing public spawn generation')
        armor=[snapshot.before[k]for k in('super_armor','superarmor')if type(snapshot.before.get(k))is bool]
        if armor:
            out['target_superarmor']=out['target_super_armor']=any(armor)
            out['fact_origins']['target_superarmor']='actual registered combat owner super_armor/superarmor boolean fields'
        for key in('target_is_elite','target_control_immune'):
            source={'target_is_elite':'is_elite','target_super_armor':'super_armor',
                    'target_superarmor':'super_armor','target_control_immune':'control_immune'}[key]
            if type(snapshot.before.get(source))is bool:
                out[key]=snapshot.before[source]
                out['fact_origins'][key]='actual registered combat owner explicit field '+source
        # Local control leases belong to the current scene or the sealed event view.
        leases=None
        if read_scope==scope and read_state is not None:
            leases=read_state.get('status',{}).get('career_controls',{}).get(str(target))
        if leases and now<leases.get('until',0):
            kind=leases.get('control')
            out['target_knocked_down']=kind=='knockdown'
            out['target_airborne']=kind in('airborne','knockup','launch')
            out['fact_origins']['target_airborne']='server-owned local control lease;not original native IsAir'
        from native_longshou_party import SharedNpcTarget
        if type(snapshot)is SharedNpcTarget:
            deadline=snapshot.before.get('career_airborne_until',0)
            out['shared_airborne_until']=deadline
            out['target_airborne']=now<deadline
            out['fact_origins']['target_airborne']='shared NPC owner committed airborne status'
        out['target_count_origin']='one explicitly selected registered hostile;area owner must replace with actual hit set'
        from native_player_combat_targets import project_facts as player_facts
        out=player_facts(snapshot,out)
    else:
        out.update(target_count=0,target_player_count=0,player_target_count=0)
    out['effect_owners']=dict(out.get('effect_owners',{}))
    from native_shenbing_hit import enabled as drinking_enabled
    if drinking_enabled(owner,root):out['effect_owners']['drinking']='existing'
    if getattr(controller,'bianfu_controller',None)is not None:
        out['effect_owners']['bianfu']='native_wudu_bianfu'
    if row is not None:out['phase_scalar_groups']=_scalar_groups(controller.profile,root,row)
    groups=controller.data.get('entries',{}).get(root,{}).get('input_groups',())
    actual=phase if type(phase)is int else row['id']if row else None
    matches=[(i+1,group.index(actual)+1)for i,group in enumerate(groups)if actual in group]
    if len(matches)==1:
        out['input_segment'],out['input_phase']=matches[0]
        out['fact_origins']['input_segment']='exact existing original Basic input_groups actual issued leaf'
    from native_career_owner_facts import augment as actual_owner_facts
    out=actual_owner_facts(owner,controller,out,row=row,planning_player_target=planning_player_target,detached=True,
                           nearby_by_pose=nearby_by_pose)
    from native_career_entity_runtime import augment as actual_entities
    out=actual_entities(owner,controller,out)
    from native_career_drinking_owner import context_owners as drinking_owners
    out=drinking_owners(controller.profile,root,out)
    from native_career_resource_claims import yihua_gain_facts
    out=yihua_gain_facts(controller,out,row)
    from native_career_image_damage import project_facts as image_target_facts
    out=image_target_facts(owner,controller,out)
    from native_career_self_conditions import facts as source_self_conditions
    out=source_self_conditions(controller,out)
    from native_career_known_self_buffs import facts as known_self_buff_facts
    out=known_self_buff_facts(controller,out)
    from native_taibai_yanhui import facts as yanhui_facts
    out=yanhui_facts(controller,out,row)
    from native_career_internal_injury import facts as internal_injury_facts
    out=internal_injury_facts(controller,out)
    from native_career_shendao_flaw import facts as shendao_flaw_facts
    out=shendao_flaw_facts(owner,controller,out)
    from native_wudu_description_source import facts as wudu_description_facts
    out=wudu_description_facts(controller,out)
    from native_shendao_description_source import facts as shendao_description_facts
    out=shendao_description_facts(controller,out)
    from native_shendao_fusion import facts as tianya_facts
    out=tianya_facts(owner,controller,out)
    from native_shaolin_team_source import cast_facts as shaolin_team_facts
    out=shaolin_team_facts(owner,controller,out)
    from native_shaolin_description_source import facts as shaolin_description_facts
    out=shaolin_description_facts(controller,out)
    from native_conglong_description_source import facts as conglong_description_facts
    out=conglong_description_facts(owner,controller,out,row)
    from native_xueyi_description_source import facts as xueyi_description_facts
    out=xueyi_description_facts(owner,controller,out,row)
    from native_tianxiang_team_source import facts as tianxiang_team_facts
    out=tianxiang_team_facts(owner,controller,out)
    from native_tianxiang_fusion import facts as tianxiang_fusion_facts
    out=tianxiang_fusion_facts(owner,controller,out)
    from native_wanxiang_team_source import facts as wanxiang_team_facts
    out=wanxiang_team_facts(owner,controller,out)
    from native_yihua_description_source import facts as yihua_description_facts
    out=yihua_description_facts(owner,controller,out)
    from native_changsheng_current_source import facts as changsheng_current_facts
    out=changsheng_current_facts(controller,out,row)
    from native_dungeon_healing import facts as received_healing_facts
    from native_gaibang_jianghu import facts as gaibang_spray_facts
    out=gaibang_spray_facts(owner,controller,out)
    from native_gaibang_mechanics import huwei_facts
    out=huwei_facts(controller,out,state=read_state)
    return received_healing_facts(owner,out)
