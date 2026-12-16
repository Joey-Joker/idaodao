"""切磋与帮战风雷一剑的原始阶段、增距和受方压制。"""
from native_taibai_mechanics import FENGLEI, LOCAL_RULES, evaluate


def drinking_qualified(progress, decorators, snapshot, now):
    from native_shenbing_passives import original_drinking_quote
    actor = snapshot.lease.actor
    groups = [b['group'] for b in snapshot.state['buffs'].get(str(actor), {}).values()
              if b['until'] > now and b.get('definition_captured') is True and type(b.get('group')) is int]
    gate = original_drinking_quote(progress, root_skill=FENGLEI, learned_skills=(FENGLEI,),
                                   target=actor, target_hp=snapshot.context['powers'][0],
                                   target_buff_groups=groups, owned_decorators=decorators)
    # 风雷的三档气血条件都同时产生必会心和额外 100% 伤害。
    return bool(gate['precast_operations'])


def expected_node(relation):
    request=relation.service._reservation(relation).request
    if request.key.startswith('fenglei-area:'):
        from native_player_combat_fenglei_area import expected_node as area_node
        return area_node(relation)
    from native_dungeon_damage import _raw_node,node_from_profile
    from native_player_combat_weiming import reader
    from native_taibai_player_poxue import request_facts
    snapshot=relation.source_snapshot
    request=relation.service._reservation(relation).request
    facts=request_facts(relation,request.payload['source']['facts'],root=FENGLEI)
    entry=reader(snapshot.profile,relation.source.actor,relation.service.registry.clock)
    row=entry.stage_row(FENGLEI,FENGLEI)
    paid=snapshot.state['career_semantics']['1']['statuses'].get(
        f'cast:{FENGLEI}:{relation.flow}:{snapshot.generation}')
    node=_raw_node(row)
    if node['has_logic']:
        node['functions']=node_from_profile(snapshot.profile,FENGLEI)['functions']
    if paid and facts['now']<paid['until']:
        node['selection']['distanceMax']+=paid.get('range_add_cm',0)
    return node


def requested_controls(relation,facts,plan):
    from native_taibai_current_source import dash_control_contact
    if 'fenglei_pojun_area' in facts or plan['killed'] or plan.get('duel_defeat'):return False,False
    hit,=plan['hits']
    if not hit['hit']:return False,False
    dp,maximum=plan['new_dingli']
    snapshot=relation.source_snapshot
    hit=evaluate('hit',snapshot.profile,snapshot.state,dict(facts,hit=True,damage=plan['damage'],
                 target_broken=maximum>0 and dp==0,killed=plan['killed']))
    return dash_control_contact(plan),any(a['kind']=='control_request' and a['control']=='suppression' for a in hit.actions)


def allowed(action,*,cast,target,preview):
    kind=action['kind']
    if not cast:
        from native_taibai_mechanics import WUHEN,YANHUI
        if action in (
            dict(kind='cooldown',skill=WUHEN,reset=True,source_root=FENGLEI,trigger_root=FENGLEI),
            dict(kind='cooldown',skill=YANHUI,reset=True,source_root=FENGLEI,trigger_root=FENGLEI),
            dict(kind='area_damage_request',source='same_authorized_fenglei_leaf',quote_each_owned_target=True,
                 radius_cm=LOCAL_RULES['counter_radius_cm'],local_radius=True,source_root=FENGLEI)):
            return True
        if preview and action==dict(kind='requires_fact',fact='target_superarmor',effect='not_granted',source_root=FENGLEI):
            return True
        return action==dict(kind='control_request',target=target,control='suppression',
                            seconds=LOCAL_RULES['fenglei_suppression_seconds'],
                            immunity_and_boss_check_required=True,source_root=FENGLEI)
    if kind=='range_add_request':
        return action.get('centimeters') in (500,1000) and action==dict(
            kind=kind,skill=FENGLEI,centimeters=action['centimeters'],source_root=FENGLEI)
    return action in (
        dict(kind='movement',mode='through_target',feature='fenglei.pass_through',target=target,source_root=FENGLEI),
        dict(kind='delegate_range',group=16107100,source='selected_original_tail_distanceMax',source_root=FENGLEI),
        dict(kind='end_counter_window',cause_skill=FENGLEI,source_root=FENGLEI),
        dict(kind='action_hold_multiplier_request',multiplier=LOCAL_RULES['empowered_fenglei_hold_multiplier'],
             skill=FENGLEI,local_quantity=True,does_not_bypass_gcd=True,source_root=FENGLEI),
        dict(kind='cast_admission_override',skill=FENGLEI,recast=True,ignore_own_cooldown=True,
             preserve_initial_cooldown=True,max_extra_uses=1,source_root=FENGLEI))


def prepare_phase(service,raw,phase,context):
    import native_career_motion_bridge as motion
    e=service.entry;owner=service.host
    prepared=phase.get('player_fenglei_prepared')
    if prepared is not None:return prepared
    moving=motion.begin_or_ready(owner,e,raw,phase,context,[])
    if isinstance(moving,motion.Pending):return None
    if moving is None:raise ValueError('风雷已付款原阶段缺少穿目标动作')
    state=motion.merge_state(moving,e.fresh_state(context['scope']))
    motion.validate_store_draft(moving,owner.store.state)
    motion.install(moving,committed_store=owner.store.state)
    e.state=state
    prepared=(moving.visual,())
    phase['player_fenglei_prepared']=prepared
    return prepared
