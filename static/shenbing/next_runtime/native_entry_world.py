"""Owned entry phases against original, explicitly selected public monsters.

Uses the same EntrySkills ledger as private instances. Original scalar reach
and point collision follow the existing offline world policy; no nearest
target, quest credit, loot or sibling-vector aggregate is introduced.
"""
import copy,hashlib,math,time
from dataclasses import replace
from native_entry_skills import POLICY,damaging
from native_entry_runtime import _metadata
from native_dungeon_damage import quote_player_attack,_raw_node,DamageRejected
from native_dungeon_packets import build_unit_powers
from native_skill_cooldowns import binding as cd_binding,build_skill_cooldown
from world_mob_combat import _context,_mob,request_target,apply_quote,WorldCombatRejected
from static.world_mobs.world_mob_packets import accepted_identity,hit_feedback

def controller(w):
    return getattr(w.c.active[0],'entry_skills',None)

def snapshot(w,request):
    e=controller(w)
    if (e is None or e.actor!=w.mall.actor or e.profile['id']!=w.c.profile['id']
        or not w.active() or w.store.state.powers[0][0]<=0):raise ValueError('entry_world_owner_inactive')
    if not request.get('observe_only')and not e.handles(request['spell']):raise ValueError('entry_world_root_not_learned')
    sample=w._sample()
    if not sample:raise ValueError('fresh_native_position_unavailable')
    cast=w.casts.get((request.get('spell'),request.get('flow')))
    target=request.get('target')or 0
    if cast:
        try:locked=request_target(cast['request'])
        except WorldCombatRejected:locked=0
        if target and locked!=target:raise ValueError('entry_world_target_changed')
        target=locked
    from native_wudu_xp_area import handles as xp_area
    if xp_area(e,request.get('spell')):target=0
    from native_bianfu_entry import handles as bianfu_handles
    if bianfu_handles(e,request.get('spell')):target=0
    mob=w.state['mobs'].get(target)if target else None
    if target:
        if not cast or not mob:raise ValueError('entry_world_selected_target_unavailable')
        _mob(mob,_context(w.state),generation=cast['generation'],service_actor_ids=w.c.npcs.by_actor)
        if target not in w.visible:raise ValueError('entry_world_target_not_visible')
    position=tuple(sample['physical_position'])+(sample['position'][3],)
    powers=copy.deepcopy(w.c.active[1].bag.effect_handler.powers);powers.update(w.store.state.powers)
    from native_common_skills import equipment_snapshot
    facts=getattr(w.c,'skill_facts',None)
    scope=(e.actor,w.map_id,w.scene,0)
    return dict(scope=scope,powers=powers,target=target or None,target_powers={0:tuple(mob['hp'])}if mob else {},
        target_is_player=False,distance=math.dist(position[:3],mob['physical_position'][:3])if mob else 0,
        position=position,battle=bool(target),private=False,equipment=equipment_snapshot(w.store.state),
        native_grounded=bool(facts and facts.grounded(scope,sample)),native_height=facts.height(scope,sample)if facts else None,
        native_status=copy.deepcopy(sample.get('native_status',{})))

def authority(w,action,proposal):
    if action=='snapshot':return snapshot(w,proposal)
    if action!='commit':raise ValueError('Invalid public entry authority action')
    e=controller(w);sid=proposal['spell'];flow=proposal['flow'];key=(sid,flow)
    context=snapshot(w,dict(spell=sid,flow=flow,target=0))
    if context['scope']!=proposal['scope']:raise ValueError('Entry public scope changed before commit')
    from native_shenbing_active_dispatch import charge_prepare as prepare_shenbing_charge,charge_committed as committed_shenbing_charge
    shenbing_charge=prepare_shenbing_charge(w,proposal,context)
    cast=w.casts.get(key)
    if cast is None or cast['charged']:raise ValueError('Entry public preflight missing or repeated')
    from native_bianfu_entry import charge_metadata,validate_before_store as validate_bianfu,committed as committed_bianfu
    mp,cd=_metadata(e,sid);mp,cd,recast=charge_metadata(e,proposal,mp,cd);binding=cd_binding(sid);cdkey=binding['cd_id']if binding else sid
    if not recast and w.clock()<w.cooldowns.get(cdkey,0):raise ValueError('cooldown')
    old=e.pending
    if old and old['plan']['spell']==sid and not recast:
        from native_basic_attacks import completed_segment
        if e.data['entries'][sid].get('basic_attack'):
            if not completed_segment(e,w):raise ValueError('offline_action_hold')
        elif w.clock()<old['next_at']:
            from native_roll_completion import completed_single_roll
            if not completed_single_roll(e,w):raise ValueError('offline_action_hold')
    changed=copy.deepcopy(proposal['costs']);proposed=copy.deepcopy(w.store.state)
    for index in changed:
        if tuple(context['powers'].get(index,()))!=tuple(proposal.get('expected_powers',{}).get(index,())):
            raise ValueError('Entry public resource changed before commit')
    current,maximum=changed.get(1,proposed.powers[1])
    if current<mp:raise ValueError('insufficient_mp')
    if mp:changed[1]=(current-mp,maximum)
    for index,pair in changed.items():
        if index in(0,1,4):proposed.powers[index]=tuple(pair)
    from native_shenbing_passive_entry import prepare as rose_prepare,validate_before_store as rose_validate,committed as rose_committed
    rose=rose_prepare(e,proposal,context,w.store,proposed,changed)
    if rose is not None:proposed,changed=rose.after_state,rose.changes
    packets=[build_unit_powers(e.actor,powers=changed)]if changed else[]
    if binding and cd and 'bianfu_transition'not in proposal:packets.append(build_skill_cooldown(binding,total_ms=cd))
    resets=[]
    for reset in proposal.get('common_cooldown_resets',[]):
        if(sid!=1105013 or w.c.profile['id']!=3 or reset.get('skill_group')!=13121001
            or reset.get('operation')!='Replace'or type(reset.get('value'))is not int or reset['value']!=0
            or reset.get('source_skill')!=1105013):raise ValueError('Unproved original Common cooldown reset')
        target_binding=cd_binding(13121001);resets.append((13121001,target_binding))
        if target_binding:packets.append(build_skill_cooldown(target_binding,total_ms=0,remaining_ms=0))
    scope=dict(actor=e.actor,map_id=w.map_id,scene=w.scene,instance=0,boss=context['target'],generation=cast['generation'])
    prefix=hashlib.sha256(repr((proposal['scope'],sid,flow,proposal['generation'],cast['serial'])).encode()).hexdigest()
    validate_bianfu(e,proposal,context['powers'])
    rose_validate(e,rose,proposal,context)
    if rose is not None or 'bianfu_transition'in proposal or any(i in(0,1,4)for i in changed):w.store._commit(proposed)
    rose_committed(e,rose)
    committed_bianfu(e,proposal,context['powers'])
    w.c.active[1].bag.effect_handler.powers.update(changed)
    cast.update(charged=True,entry_controller=id(e),entry_generation=proposal['generation'],entry_scope=scope,entry_prefix=prefix)
    if not recast:w.cooldowns[cdkey]=w.clock()+cd/1000
    for group,target_binding in resets:
        w.cooldowns.pop(target_binding['cd_id']if target_binding else group,None)
        active=getattr(w,'active_cd_bindings',None)
        if active is not None and target_binding:active.pop(target_binding['cd_id'],None)
    w.emit('career_world_entry_cost_committed',spell=sid,flow=flow,changes=changed,policy=POLICY)
    return scope,committed_shenbing_charge(w,proposal,shenbing_charge,packets)

def owns_visual(w,packet):
    e=controller(w)
    return bool(e and len(packet)>=24 and int.from_bytes(packet[4:8],'big')==0x15f
        and int.from_bytes(packet[16:24],'big')==e.actor and packet in e.issued)

def accept(w,packet):
    e=controller(w)
    if not owns_visual(w,packet):return None
    phase=e.authorize(packet)
    if phase is None:return []
    key=(phase['root'],phase['flow']);cast=w.casts.get(key)
    if not cast or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=phase['generation']:return []
    try:context=snapshot(w,dict(spell=key[0],flow=key[1],target=cast['entry_scope']['boss']or 0))
    except (ValueError,WorldCombatRejected):e.cancel('world_scope_unavailable');return []
    actual=dict(actor=e.actor,map_id=w.map_id,scene=w.scene,instance=0,boss=context['target'],generation=cast['generation'])
    if actual!=cast['entry_scope']:e.cancel('world_target_scope_changed');return []
    if phase['kind']!='default':
        from native_basic_attack_motion import accept_open as accept_basic_open
        basic_open=accept_basic_open(w,packet,phase,context)
        return basic_open if basic_open is not None else [packet]
    receipt='entry:'+cast['entry_prefix']+f':{phase["ordinal"]}:{phase["skill"]}'
    if phase.get('done')or receipt in w.state['receipts']:return []
    context['_chuanfeng_phase_receipt']=receipt
    from native_entry_motion import prepare,committed
    motion=prepare(w,packet,phase,context)
    if motion and motion['pending']:return []
    if motion and motion.get('shenbing_context') is not None:context=motion['shenbing_context']
    base_packet=motion['packet']if motion else packet
    from native_basic_attack_motion import prepare as prepare_basic_motion,committed as committed_basic_motion
    basic_motion=prepare_basic_motion(w,base_packet,phase,context)
    if basic_motion:base_packet=basic_motion['packet']
    row=e.stage_row(key[0],phase['skill']);state=e.fresh_state(context['scope']);status=[];changes={}
    reason=e.range_reason(key[0],row,context)
    try:
        if reason is None and row['id']!=key[0]:
            e.check(row,state,context);_,changes=e.operations(row,'CostExtraFunc',state,context,status)
            _,extra=e.operations(row,'LogicFunc',state,context,status);changes.update(extra)
    except ValueError as exc:reason=str(exc)
    newstate=None;quote=None;area_quotes=None;feedback=[base_packet]
    from native_wudu_xp_area import handles as xp_area,quote_phase
    from native_shenbing_penetration_runtime import handles as penetration_handles,quote_phase as penetration_phase
    if reason is None and xp_area(e,key[0]):
        try:newstate,area_quotes,feedback=quote_phase(w,e,cast,row,context,receipt,base_packet)
        except (ValueError,DamageRejected,WorldCombatRejected)as exc:reason=str(exc);newstate=None;area_quotes=None;feedback=[base_packet]
    elif reason is None and penetration_handles(e,key[0]):
        try:newstate,area_quotes,feedback=penetration_phase(w,e,cast,row,context,receipt,base_packet)
        except (ValueError,DamageRejected,WorldCombatRejected)as exc:reason=str(exc);newstate=None;area_quotes=None;feedback=[base_packet]
    elif reason is None and context['target']and damaging(row):
        try:
            sample=w._sample()
            if sample is None:raise ValueError('fresh_native_position_unavailable')
            caster=w._caster(sample);data=copy.deepcopy(caster.skill_catalog);data['nodes'][str(row['id'])]=_raw_node(row)
            caster=replace(caster,learned_skills=(*caster.learned_skills,row['id']),skill_catalog=data)
            mob=w.state['mobs'][context['target']]
            npc=_mob(mob,_context(w.state),generation=cast['generation'],service_actor_ids=w.c.npcs.by_actor)
            from native_shenbing_hit import quote_player as quote_shenbing_hit
            plan=quote_shenbing_hit(w,row['id'],caster,npc,root=key[0],context=context,policy='offline-dungeon-combat-v1',rng=w.rng,aggregate_combo=False)
            quote=dict(context=_context(w.state),receipt=receipt,cast_serial=cast['serial'],request_flow=key[1],
                target=mob['actor'],template_id=mob['template_id'],generation=mob['generation'],
                expected_position=tuple(mob['physical_position']),damage_plan=plan,
                death_token=f"{w.scene}:{mob['actor']}:{mob['generation']}"if plan['killed']else None)
            newstate,_=apply_quote(w.state,quote)
            entry=w.entries[mob['point_id']]
            if entry['actor']!=mob['actor']or entry['generation']!=mob['generation']:raise ValueError('stale_world_entry')
            if plan['damage']:
                feedback=hit_feedback(base_packet,target=mob['actor'],damage=plan['damage'],hp=plan['new_hp'],caster=e.actor,
                    skill_id=row['id'],request_flow=key[1],critical=int(any(h['critical']for h in plan['hits'])),dingli=plan['new_dingli'],
                    timestamp=int(time.time())if plan['killed']else None)
        except (ValueError,DamageRejected,WorldCombatRejected)as exc:reason=str(exc);quote=None;newstate=None;feedback=[base_packet]
    proposed=copy.deepcopy(w.store.state)
    if reason:state=e.fresh_state(context['scope']);status=[];changes={}
    else:
        from native_entry_effects import apply
        if area_quotes:
            from native_wudu_chuanfeng import entry_effect
            for area_quote in area_quotes:entry_effect(e,key[0],state,context,area_quote['damage_plan'],status)
        apply(e,w.c.profile,key[0],row,state,context,quote['damage_plan']if quote else None,status,changes,now=w.clock())
        if motion and motion.get('issued_motion'):
            state['air_until']=w.clock()+motion.get('air_seconds',0.)
            if motion.get('air_seconds',0)>0:state['status']['owned_air_geometry']=True
    from native_entry_motion import clear_failed_air_state
    clear_failed_air_state(w,phase,motion,state,status)
    from native_basic_attack_hit_effects import prepare as prepare_basic_hit,committed as committed_basic_hit
    basic_hit=prepare_basic_hit(w,phase,row,context,quote['damage_plan']if quote else None)
    for index,pair in changes.items():
        if index in(0,1,4):proposed.powers[index]=tuple(pair)
    if any(i in(0,1,4)for i in changes):w.store._commit(proposed)
    # All encodings, CAS and durable pool changes precede transient mob/ledger
    # installation. Public monsters already use scene-local HP/receipts.
    if area_quotes is not None:
        w._install_hit(newstate,area_quotes,key,cast,accepted_identity(packet))
        cast['hit']=bool(phase['last'])
    elif quote:
        w._install_hit(newstate,[quote],key,cast,accepted_identity(packet))
        cast['hit']=bool(phase['last']or quote['damage_plan']['killed'])
        if quote['damage_plan']['killed']:e.cancel('world_target_defeated')
    else:
        w.state['receipts']=[*w.state['receipts'],receipt][-512:]
        if phase['last']:cast['hit']=True
    e.state=state;w.c.active[1].bag.effect_handler.powers.update(changes);phase['done']=True
    if basic_motion:committed_basic_motion(w,basic_motion)
    committed(w,phase,motion,accepted=reason is None)
    feedback.extend(committed_basic_hit(w,basic_hit))
    if changes:feedback.append(build_unit_powers(e.actor,powers=changes))
    w.emit('career_world_entry_phase_committed',root=key[0],skill=row['id'],flow=key[1],ordinal=phase['ordinal'],reason=reason,policy=POLICY,
           coefficient_policy=row.get('_local_basic_attack_damage',{}).get('policy','original-row'))
    return [*feedback,*status]
