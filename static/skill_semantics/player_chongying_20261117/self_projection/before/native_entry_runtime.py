"""Socket-owner adapter for explicitly reconstructed career entry families.

Only original leaf coefficients enter the existing damage calculator. Entry
and phase Store proposals commit before owned transient statuses advance.
No hidden child is learned, no arbitrary client child becomes an authority.
"""
import copy,hashlib,math,struct,time
from dataclasses import replace
from native_entry_skills import POLICY,CONTROL,fields,damaging,healing
from native_dungeon_damage import quote_player_attack,catalog_from_profile,DamageRejected
from native_dungeon_packets import append_damage_feedback,build_unit_powers,build_unit_dead,build_npc_stop
from native_skill_cooldowns import binding as cd_binding,build_skill_cooldown
from skill_support import build_cast_failure
import dungeon_journal

def controller(r):
    active=getattr(r.c,'active',())or[]
    return getattr(active[0],'entry_skills',None)if active else None
def _snapshot(r,request):
    e=controller(r)
    if e is None or e.actor!=r.mall.actor or r.c.profile['id']!=e.profile['id']or not r.c.scene_ready:raise ValueError('entry_role_scene_unavailable')
    if not request.get('observe_only')and not e.handles(request['spell']):raise ValueError('entry_not_learned')
    if r.store.state.powers[0][0]<=0:raise ValueError('player_dead')
    private=r.active();ctx=r.context if private else None;cosmetic=None
    if r.context and not private:
        from fashion_private_scene import context as fashion_room_context
        cosmetic=fashion_room_context(r,e,request)
        if cosmetic is None:raise ValueError('entry_instance_loading')
        ctx=cosmetic;private=True
    location=r.store.state.travel.get('location')or{}
    mid=ctx['map_id']if ctx else location.get('map_id');scene=r.c.npcs.scene
    if not mid and not private and r.c.scene_ready:
        travel=getattr(r.c,'travel',None);current=getattr(travel,'location',None)
        candidate=current.get('map_id')if isinstance(current,dict)else None
        if type(candidate)is int and candidate>0 and candidate==getattr(r.c.npcs,'map_id',None):mid=candidate
    if not mid:raise ValueError('entry_map_unavailable')
    native=r.entry_sample(scene,r.mall.actor,mid)
    if not native:raise ValueError('fresh_native_position_unavailable')
    cosmetic_battle=None
    if cosmetic is not None:
        from fashion_private_scene import battle as fashion_room_battle
        cosmetic_battle=fashion_room_battle(e,request['spell'],native,observe_only=request.get('observe_only')is True)
    image_cast=r.casts.get((request.get('spell'),request.get('flow')))
    from native_career_image_entry import target as image_target,context as image_context
    requested_target=image_target(image_cast,request.get('target',0))
    from native_dungeon_units import target as unit_target,request_target
    if not requested_target and image_cast is not None:
        requested_target=request_target(image_cast['request'])
    from native_career_image_remote import cast_selection as remote_selection
    remote=remote_selection(r,e,request.get('spell'),request.get('flow'))
    from native_tianxiang_fusion import stopping as liufeng_stopping
    if liufeng_stopping(e,request.get('spell')):requested_target=0
    from native_longshou_party_combat import service as shared_service,node as shared_node
    shared=shared_service(r)if private else None
    shared_actor=shared.member.encounter.npc['actor']if shared is not None and shared.member.encounter.npc is not None else 0
    b=(shared_node(r,requested_target or shared_actor)if shared_actor else None)if shared is not None else unit_target(r,requested_target)if private else None
    from native_zhenpai_recast import input_owned as town_root
    if b is not None and b['hp'][0]<=0 and town_root(e,request.get('spell')):requested_target=0;b=None
    target=b['actor']if b and b['hp'][0]>0 else None
    if private and target and not requested_target:
        from native_dungeon_quwuyi import Quwuyi
        mechanic=getattr(r,'document_mechanics',None)
        if type(mechanic)is Quwuyi and not mechanic.target_allowed(b):target=None
        from native_dungeon_jiaowang import Jiaowang
        from native_dungeon_conglongyu import Conglongyu
        from native_dungeon_sisters import Sisters
        from native_dungeon_heloumingyue import Heloumingyue
        if type(mechanic)in(Jiaowang,Conglongyu,Sisters,Heloumingyue):
            projected=r._npc(b)
            if not projected.visible or not projected.enemy:target=None
    if private and b is not r.boss and r.boss and r.boss['hp'][0]<=0:raise ValueError('boss_encounter_complete')
    from native_career_entity_runtime import friend_target
    friend=friend_target(r,e,request.get('spell'),0 if liufeng_stopping(e,request.get('spell'))else request.get('target',0),flow=request.get('flow'))
    if r.intros and r.boss and r.intros.blocked(r.boss['row']['boss_id']):raise ValueError('boss_introduction')
    if requested_target and (target or private)and requested_target!=target and friend is None and remote is None:raise ValueError('foreign_selected_target')
    if friend is not None:target=friend['actor']
    powers=copy.deepcopy(r.effect.powers);powers.update(r.store.state.powers)
    physical=tuple(native['physical_position'])+(native['position'][3],)
    context=dict(scope=(r.mall.actor,mid,scene,ctx['id']if ctx else 0),powers=powers,target=target,target_is_player=False,target_is_boss=bool(b and b.get('target_is_boss',True)),
        distance=math.dist(physical[:3],friend['position'][:3]if friend else b['physical'][:3])if target else 0,position=physical,
        wire_position=tuple(native['position']),battle=cosmetic_battle if cosmetic is not None else bool(b and b.get('aggro')),private=private)
    if target:context['target_powers']={0:tuple(friend['hp']if friend else b['hp'])}
    if friend is not None:context.update(original_owned_sister_target=True,target_position=friend['position'],target_is_enemy=False,target_is_boss=False)
    context=image_context(image_cast,context,root=request.get('spell'),flow=request.get('flow'))
    if e.common and e.common_entries:context['equipment']=e.common.equipment_snapshot(r.store.state,now=r.store.wall_clock())
    context['native_status']=copy.deepcopy(native.get('native_status',{}))
    context['native_position_sequence']=native.get('placement_sequence',0)
    facts=getattr(r.c,'skill_facts',None)
    if facts is not None:
        context['native_grounded']=facts.grounded(context['scope'],native)
        if hasattr(facts,'height'):context['native_height']=facts.height(context['scope'],native)
    from native_air_fact import project as project_air
    from native_career_cast_bridge import bind_owner
    bind_owner(r,e,context)
    from native_facing_fact import project as project_facing
    from native_follow_mode_fact import project as project_follow
    return project_follow(project_facing(project_air(context,native),native),native)
def _metadata(e,spell):
    row=e.row(spell);cd=row.get('cdLength',0);mp=row.get('costMP',0)
    if type(cd)not in(int,float)or not math.isfinite(cd)or cd<0:raise ValueError('Original cooldown invalid')
    if type(mp)is not int or mp<0:raise ValueError('Original MP cost invalid')
    return mp,int(min(2**31-1,cd))


def air_rush_cost(e,context):
    amount,_=_metadata(e,1103200)
    current,maximum=context['powers'][1]
    if current<amount:raise ValueError('insufficient_mp')
    return current-amount,maximum

def authority(r,action,proposal):
    if action=='dedicated_driver':
        world=getattr(r.c,'world_mobs',None)
        from native_career_driver_parent import cast_authority
        return cast_authority(world if r.context is None and world is not None and world.active()else r,proposal)
    if action=='dedicated_wudu':
        world=getattr(r.c,'world_mobs',None)
        from native_career_dedicated_bridge import wudu_authority
        return wudu_authority(world if r.context is None and world is not None and world.active()else r,proposal)
    from native_entry_owned_authority import dispatch_owned_entry_authority,NOT_OWNED
    owned=dispatch_owned_entry_authority(r.c,action,proposal)
    if owned is not NOT_OWNED:return owned
    world=getattr(r.c,'world_mobs',None)
    if r.context is None and world is not None and world.active():
        from native_entry_world import authority as world_authority
        return world_authority(world,action,proposal)
    e=controller(r)
    if action=='snapshot':return _snapshot(r,proposal)
    if action!='commit'or e is None:raise ValueError('Invalid entry authority action')
    sid=proposal['spell'];flow=proposal['flow'];key=(sid,flow)
    context=_snapshot(r,dict(spell=sid,flow=flow,target=0))
    if context['scope']!=proposal['scope']:raise ValueError('Entry scope changed before commit')
    from native_common_skills import validate_mount_replacement_commit
    validate_mount_replacement_commit(e,proposal,context)
    from literal_skill_books import commit_context as cosmetic_commit_context
    context=cosmetic_commit_context(r.terrain,proposal,context)
    from fashion_weather_skills import validate_commit as validate_weather
    validate_weather(e,proposal,context)
    from fashion_spatial_skills import validate_commit as validate_fashion_spatial
    validate_fashion_spatial(e,proposal,context)
    from fashion_peach_skills import validate_commit as validate_peach
    validate_peach(e,proposal,context)
    from fashion_prologue_skills import validate_commit as validate_prologue
    validate_prologue(e,proposal,context)
    from native_shenbing_active_dispatch import charge_prepare as prepare_shenbing_charge,charge_committed as committed_shenbing_charge
    shenbing_charge=prepare_shenbing_charge(r,proposal,context)
    for index in proposal['costs']:
        if tuple(context['powers'].get(index,()))!=tuple(proposal['expected_powers'].get(index,())):raise ValueError('Entry resource changed before commit')
    # Revalidate current resource pairs,MP/CD and expected controller version.
    from native_bianfu_entry import charge_metadata,validate_before_store as validate_bianfu,committed as committed_bianfu
    mp,cd=_metadata(e,sid);mp,cd,recast=charge_metadata(e,proposal,mp,cd)
    from native_career_sequence import charge_metadata as career_charge_metadata
    mp,cd,career_recast=career_charge_metadata(e,proposal,mp,cd);recast=recast or career_recast
    from native_zhenpai_recast import charge_metadata as town_charge_metadata
    mp,cd,town_recast=town_charge_metadata(e,proposal,mp,cd);recast=recast or town_recast;now=r.clock()
    if not recast and now<r.cooldowns.get(r._cd_key(sid),0):raise ValueError('cooldown')
    old=e.pending
    if old and old['plan']['spell']==sid and not recast:
        from native_basic_attacks import completed_segment
        if e.data['entries'][sid].get('basic_attack'):
            if not completed_segment(e,r):raise ValueError('offline_action_hold')
        elif now<old['next_at']:
            from native_roll_completion import completed_common_phase,ROLLS
            if not completed_common_phase(e,r,ROLLS|{1101700,1101800}):raise ValueError('offline_action_hold')
    cast=r.casts.get(key)
    if cast and(cast['accepted']or cast['charged']):raise ValueError('entry_flow_already_accepted')
    if not cast:
        cast=dict(request=dict(selected_target_id=0,target_raw='',target_type=3,caster_direction=proposal['direction']),charged=False,hit=False,accepted=False)
        r.casts[key]=cast
    prefix=hashlib.sha256(repr((proposal['scope'],sid,flow,proposal['generation'])).encode()).hexdigest()
    receipt='entry:'+prefix+':cost';private=context['private']
    if private and receipt in r.context['casts']:raise ValueError('entry_cost_receipt_duplicate')
    proposed=copy.deepcopy(r.store.state);changes=copy.deepcopy(proposal['costs'])
    current,maximum=proposed.powers[1]
    # Compiled Mana costs and original costMP share a single proposal.
    current=changes.get(1,(current,maximum))[0]
    if current<mp:raise ValueError('insufficient_mp')
    if mp and sid!=1103200:changes[1]=(current-mp,maximum)
    for index,pair in changes.items():
        if index in(0,1,4):proposed.powers[index]=tuple(pair)
    if private:proposed.travel['instance']['casts']=(proposed.travel['instance']['casts']+[receipt])[-256:]
    from native_shenbing_passive_entry import prepare as rose_prepare,validate_before_store as rose_validate,committed as rose_committed
    rose=rose_prepare(e,proposal,context,r.store,proposed,changes)
    if rose is not None:proposed,changes=rose.after_state,rose.changes
    packets=[]
    binding=cd_binding(sid)
    if cd and binding and 'bianfu_transition'not in proposal:packets.append(build_skill_cooldown(binding,total_ms=cd))
    resets=[]
    for reset in proposal.get('common_cooldown_resets',[]):
        if(sid!=1105013 or r.c.profile['id']!=3 or reset.get('skill_group')!=13121001
            or reset.get('operation')!='Replace'or type(reset.get('value'))is not int or reset['value']!=0
            or reset.get('source_skill')!=1105013):raise ValueError('Unproved original Common cooldown reset')
        target_binding=cd_binding(13121001);resets.append((13121001,target_binding))
        if target_binding:packets.append(build_skill_cooldown(target_binding,total_ms=0,remaining_ms=0))
    local_fx=None
    if 'bianfu_transition'in proposal:
        import native_bianfu_local_bridge as local_bridge
        registry=(local_bridge.private_registry(r,e,context)if private and(r.boss is not None or getattr(r,'shared_npc',None)is not None)
                  else local_bridge.empty_registry(r,e,context))
        local_fx=local_bridge.prepare(e,proposal['bianfu_transition'],context,
            registry=registry,draft_state=proposal['state'])
        proposal['state']=local_fx.state_after
        proposal['packets'].extend(local_fx.packets)
        local_bridge.validate(local_fx,context['powers'])
    try:
        validate_bianfu(e,proposal,context['powers'])
        rose_validate(e,rose,proposal,context)
        from native_career_cast_bridge import prepare_commit as prepare_career,installed as install_career
        career=prepare_career(r,e,proposal,context,proposed,changes,bianfu=local_fx,
            initial_cooldowns={r._cd_key(sid):now+cd/1000}if not recast else{})
        if career is not None:proposed,changes=career.store,career.changes
        from native_dungeon_jiuchi import Jiuchi
        if type(getattr(r,'document_mechanics',None))is Jiuchi:r.document_mechanics.gate_proposal(proposal,context,career)
        # One final pool transition owns one SYNC1. Encode before the Store;
        # the earlier draft may differ after description/passive composition.
        power_packet=build_unit_powers(r.mall.actor,powers=changes)if changes else None
        if career is not None or rose is not None or private or 'bianfu_transition'in proposal or any(index in(0,1,4)for index in changes):r._commit(proposed)
        rose_committed(e,rose)
    except (ValueError,OSError):r.casts.pop(key,None);raise
    # Custom0 is an existing non-saved career pool. Virtual named atoms and
    # buffs are scene transient;none is silently assigned a guessed wire ID.
    committed_bianfu(e,proposal,context['powers'])
    if local_fx is not None:local_bridge.committed(local_fx,context['powers'])
    packets.extend(install_career(r,e,proposal,career))
    if power_packet is not None:packets.insert(0,power_packet)
    r.effect.powers.update(changes);r._cancel_followups('career_entry',except_key=key)
    scope=dict(actor=r.mall.actor,scene=context['scope'][2],map_id=context['scope'][1],instance=context['scope'][3],boss=context['target'])
    cast.update(accepted=True,charged=True,hit=False,entry_controller=id(e),entry_generation=proposal['generation'],entry_scope=scope,
        entry_prefix=prefix,instance=r.instance,scene=r.scene)
    if not recast:r.cooldowns[r._cd_key(sid)]=now+cd/1000
    if career is not None:r.cooldowns.update(dict(career.action.primitive.cooldown_after))
    if binding and cd:r.active_cd_bindings[binding['cd_id']]=binding
    for group,target_binding in resets:
        r.cooldowns.pop(r._cd_key(group),None)
        if target_binding:r.active_cd_bindings.pop(target_binding['cd_id'],None)
    r.emit('career_entry_cost_committed',spell=sid,flow=flow,policy=POLICY,changes=changes,receipt=receipt if private else None)
    from native_zhenpai_recast import committed as town_committed
    packets=town_committed(r,e,proposal,packets)
    return dict(scope),committed_shenbing_charge(r,proposal,shenbing_charge,packets)

def owns_visual(r,packet):
    e=controller(r)
    return bool(e and len(packet)>=24 and int.from_bytes(packet[4:8],'big')==0x15f and int.from_bytes(packet[16:24],'big')==e.actor and packet in e.issued)
def accept(r,packet):
    from native_career_phase_guard import invoke
    e=controller(r);phase=e.authorize(packet)if e is not None else None
    if phase and phase['kind']=='default' and r.active() and (e.profile['id']==5 or e.profile.get('_description_semantics_enabled')is True):
        with r.wudu_entry_pose():
            return invoke(r,e,packet,_accept)
    return invoke(r,e,packet,_accept)


def _accept(r,packet):
    e=controller(r)
    if e is None or not owns_visual(r,packet):return None
    phase=e.authorize(packet)
    if phase is None:return []
    key=(phase['root'],phase['flow']);cast=r.casts.get(key)
    if not cast or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=phase['generation']:return []
    from native_longshou_party_combat import gate_phase
    if gate_phase(r,e,packet,phase):return []
    from native_career_image_transfer import accept as accept_remote_image
    remote_result=accept_remote_image(r,e,packet,phase)
    if remote_result is not None:return remote_result
    try:context=_snapshot(r,dict(spell=key[0],flow=key[1],target=cast['entry_scope']['boss']or 0,
        observe_only=bool(phase.get('literal_book_anchor')and e.data['entries'][key[0]].get('literal_temporary_sources')
            or phase.get('mount_replacement_serial')and e.data['entries'][key[0]].get('mount_replacement'))))
    except ValueError:e.cancel('scope_unavailable');cast['hit']=True;return []
    actual=dict(actor=e.actor,map_id=context['scope'][1],scene=context['scope'][2],instance=context['scope'][3],boss=context['target'])
    if actual!=cast['entry_scope']:e.cancel('scope_changed');cast['hit']=True;return []
    if phase['kind']!='default':
        from native_changsheng_fusion_puppet import open_visual as fusion_puppet_open
        opened=fusion_puppet_open(r,e,phase,packet)
        if opened is not None:return opened
        from native_basic_attack_motion import accept_open as accept_basic_open
        basic_open=accept_basic_open(r,packet,phase,context)
        from native_zhenwu_target_visuals import phase_visual as zhenwu_phase_visual,phase_packets
        return basic_open if basic_open is not None else phase_packets(e,phase,[zhenwu_phase_visual(e,phase,packet,context)])
    receipt='entry:'+cast['entry_prefix']+f':{phase["ordinal"]}:{phase["skill"]}'
    if phase.get('done')or context['private']and receipt in r.context['casts']:return []
    context['_chuanfeng_phase_receipt']=receipt
    from native_changsheng_fusion_puppet import wait_phase as fusion_puppet_wait
    if fusion_puppet_wait(r,e,packet,phase,context):return []
    from native_xueyi_sister_command import prepare_context as xueyi_command_context
    if xueyi_command_context(r,e,packet,phase,context):return []
    from native_career_umbrella_source import prepare_context as umbrella_context
    waiting,context=umbrella_context(r,e,packet,phase,context)
    if waiting:return []
    import native_career_motion_bridge as description_motion
    description_move=None
    from native_career_sister_combat import SISTER_ONLY,source_visual
    sister_only=e.profile.get('_description_semantics_enabled')is True and e.profile['id']==11 and phase['root']in SISTER_ONLY
    if e.profile.get('_description_semantics_enabled')is True and not sister_only:
        description_move=description_motion.begin_or_ready(r,e,packet,phase,context,[])
        if isinstance(description_move,description_motion.Pending):return []
    from native_entry_motion import prepare as prepare_motion,committed as committed_motion
    motion=None if sister_only or description_motion.owns_phase(e,phase,packet)else prepare_motion(r,packet,phase,context)
    if motion and motion.get('pending'):return []
    if motion and motion.get('shenbing_context') is not None:context=motion['shenbing_context']
    visual=description_move.visual if description_move is not None else motion['packet']if motion else packet
    from native_basic_attack_motion import prepare as prepare_basic_motion,committed as committed_basic_motion
    basic_motion=None if sister_only or description_motion.owns_phase(e,phase,packet)else prepare_basic_motion(r,visual,phase,context)
    if basic_motion:visual=basic_motion['packet']
    if sister_only:visual=source_visual(r,e,phase,visual,context)
    from native_career_description_selection import phase_visual as description_phase_visual
    visual=description_phase_visual(e,phase,visual,context)
    from native_career_sequence import phase_context
    row,context=phase_context(e,phase,context)
    if e.data['entries'][phase['root']].get('literal_book'):
        context=dict(context,literal_book_root=phase['literal_book_anchor'])
    import native_career_phase_bridge as career_bridge
    worker=career_bridge.working_controller(e,phase)
    state=e.fresh_state(context['scope']);status_packets=[];changes={};reason=None
    reason=e.range_reason(key[0],row,context)
    if reason is None and motion and (key[0] in (1101800,1103200) or row.get('career_flight_stage') or motion.get('document_motion_blocked')):
        reason=motion.get('reason')
    try:
        if row['id']!=phase['root']and e.data['entries'][phase['root']].get('literal_book'):
            from literal_skill_books import context_now as cosmetic_context
            context=cosmetic_context(row,context)
        if reason is None and phase['skill']!=key[0]:worker.check(row,state,context)
        if reason is None:
            from native_career_phase_precast import prepare as prepare_actual_precast
            state,context,visual,precast_packets,precast_costs=prepare_actual_precast(worker,e,phase,row,state,context,visual)
            status_packets.extend(precast_packets);changes.update(precast_costs)
        if reason is None and phase['skill']!=key[0]:
            _,extra_costs=worker.operations(row,'CostExtraFunc',state,context,status_packets);changes.update(extra_costs)
            _,extra=worker.operations(row,'LogicFunc',state,context,status_packets);changes.update(extra)
        if reason is None and key[0]==1103200 and motion and motion.get('issued_motion'):
            changes[1]=air_rush_cost(e,context)
    except ValueError as exc:reason=str(exc)
    from native_zhenwu_target_visuals import phase_visual as zhenwu_phase_visual
    visual=zhenwu_phase_visual(e,phase,visual,context)
    from native_career_prepare_visual import phase_visual as prepare_phase_visual
    visual=prepare_phase_visual(e,phase,visual,context)
    if reason is None:
        from native_career_image_area import automatic as automatic_image_area
        automatic=automatic_image_area(r,e,packet,phase,row,context,state,changes,visual,worker,status_packets,motion=description_move)
        if automatic is not None:
            if basic_motion:committed_basic_motion(r,basic_motion)
            if motion:committed_motion(r,phase,motion,accepted=True)
            return automatic
    career_phase=career_bridge.prepare(r,e,phase,row,context,state,changes)if reason is None else None
    from native_dungeon_units import target as unit_target,stage_hits,committed_hp,position as unit_position
    from native_longshou_party_combat import service as shared_service,node as shared_node
    shared=shared_service(r)if context['private']else None
    plan=None;b=(shared_node(r,context['target'])if context['target']else None)if shared is not None else unit_target(r,context['target'])if context['private']else None;reply=visual
    from native_career_phase_sources import can_damage as career_can_damage,caster as career_caster
    career_batch=None
    if reason is None and career_phase is not None and shared is None:
        from native_career_primary_batch import quote as quote_career_batch
        from native_career_action_owner import StaleOwnerPosition
        try:
            career_batch=quote_career_batch(r,e,packet,visual,phase,row,context,state,changes)
            if career_batch is not None:
                career_phase=career_batch.phase;plan=career_batch.primary;reply=career_batch.feedback[0]
                if plan is not None:b=unit_target(r,career_batch.quotes[0]['target'])
        except StaleOwnerPosition:raise
        except (ValueError,DamageRejected)as exc:reason=str(exc);career_phase=None
    if career_batch is not None:pass
    elif reason is None and b and(career_can_damage(e,row)if career_phase is not None else damaging(row)):
        try:
            caster=r._player(context['position'])
            if career_phase is not None:caster,_,_=career_caster(e,caster,row)
            else:
                data=copy.deepcopy(caster.skill_catalog)
                from native_dungeon_damage import _raw_node
                data['nodes'][str(row['id'])]=_raw_node(row)
                # The exact selected leaf is quoted,never the entry's full graph.
                caster=replace(caster,learned_skills=(*caster.learned_skills,row['id']),skill_catalog=data)
            if shared is None:npc=r._npc(b)
            else:
                from native_dungeon_damage import npc_from_content
                npc=npc_from_content(b['row'],b['actor'],hp=b['hp'],dingli=b['dingli'],position=b['physical'])
                npc=e.modify_combatant(npc)
            if b.get('step'):
                npc=replace(npc,position=unit_position(b,r.clock())[0])
            from native_shenbing_hit import quote_player as quote_shenbing_hit
            from native_entry_event_bridge import quote_arguments
            from native_career_image_damage import quote_player as quote_image_primary
            plan=quote_image_primary(career_phase,career_bridge.quote_owner(career_phase,r),row['id'],caster,npc,root=key[0],context=context,policy='offline-dungeon-combat-v1',rng=career_bridge.quote_rng(career_phase,r),aggregate_combo=False,
                **career_bridge.quote_arguments(career_phase,quote_arguments(e,phase,context)))
            if plan['damage']:reply=append_damage_feedback(visual,[(b['actor'],plan['damage'],plan['new_hp'][0],int(any(h['critical']for h in plan['hits'])))])
            from native_career_image_damage import quoted_hit as image_quoted_hit,feedback as image_feedback
            image_hit=image_quoted_hit(career_phase)if career_phase is not None else None
            if image_hit is not None:reply=image_feedback(image_hit,visual)
        except (DamageRejected,ValueError) as exc:reason=getattr(exc,'code',str(exc))
    proposed=copy.deepcopy(r.store.state)
    if reason:
        state=e.fresh_state(context['scope']);status_packets=[];changes={};plan=None
    else:
        from native_entry_effects import apply
        apply(worker,r.c.profile,key[0],row,state,context,plan,status_packets,changes,now=r.clock())
        if motion and motion.get('issued_motion'):
            state['air_until']=r.clock()+motion.get('air_seconds',0)
            if motion.get('air_seconds',0)>0:state['status']['owned_air_geometry']=True
    from native_entry_motion import clear_failed_air_state
    clear_failed_air_state(r,phase,motion,state,status_packets)
    from native_career_image_damage import isolate_original_target_effects,sanitize_original_packets
    state,removed_image_effects=isolate_original_target_effects(r,e,context,e.fresh_state(context['scope']),state)
    status_packets,removed_image_wire=sanitize_original_packets(r,e,context,status_packets,removed_image_effects)
    if removed_image_effects or removed_image_wire:r.emit('career_image_original_effects_unexecuted',effects=list(removed_image_effects),packets=list(removed_image_wire))
    from native_basic_attack_hit_effects import prepare as prepare_basic_hit,committed as committed_basic_hit
    basic_hit=prepare_basic_hit(r,phase,row,context,plan)
    for index,pair in changes.items():
        if index in(0,1,4):proposed.powers[index]=tuple(pair)
    from native_career_image_damage import subject_plan
    settlement_plan=subject_plan(career_phase,plan)if plan and career_batch is None else plan
    private_hits=(career_batch.quotes if career_batch is not None else (dict(target=b['actor'],damage_plan=settlement_plan),)if plan else ())
    from native_dungeon_combat import begin as begin_jiuchi,validate as validate_jiuchi,installed as install_jiuchi
    jiuchi=(career_phase.heloumingyue if career_phase is not None and career_phase.heloumingyue is not None
        else begin_jiuchi(r,proposed)if context['private']else None)
    primary_deaths=stage_hits(r,proposed,private_hits,career_bridge.quote_rng(career_phase,r),jiuchi=jiuchi,
        impact_receipt=career_batch.selection.receipt if career_batch is not None else receipt)if context['private']and shared is None else ()
    if context['private']:proposed.travel['instance']['casts']=(proposed.travel['instance']['casts']+[receipt])[-256:]
    # Even a whiff gets one phase receipt;retry after a failed commit is safe.
    career=career_bridge.finish(career_phase,state,context,plan,changes,proposed,
        allocator_start=worker.serial,primary_deaths=primary_deaths,
        resolved=career_batch is not None,motion=description_move,primary_quotes=career_batch.quotes if career_batch is not None else(),jiuchi=jiuchi)if reason is None else None
    if career_batch is not None:
        from native_career_primary_batch import validate as validate_career_batch
        validate_career_batch(career_batch)
    if career is not None:proposed,changes=career.store,career.changes
    jiuchi_transition=jiuchi.seal(proposed)if jiuchi is not None and career is None else None
    validate_jiuchi(jiuchi_transition,proposed)
    from native_career_target_runtime import phase_prepare as prepare_target_motion,pending as target_pending,installed as install_target_motion
    target_move=prepare_target_motion(r,e,career,packet,phase)
    if target_pending(target_move):return []
    from native_career_image_damage import prepare_subject_settlement,validate_subject_settlement
    image_settlement=prepare_subject_settlement(career_phase,plan)if plan else None
    if image_settlement is not None:validate_subject_settlement(image_settlement)
    if reason is None and(phase.get('literal_stop_source')is not None
        or e.data['entries'][phase['root']].get('literal_book')and row['id']!=phase['root']):
        from fashion_speed_skills import stage as stage_cosmetic_speed
        state=stage_cosmetic_speed(e,state,context,status_packets)
    if reason is None and row['id']!=phase['root']and e.data['entries'][phase['root']].get('literal_book'):
        from literal_skill_books import phase_battle_valid
        if not phase_battle_valid(r.terrain,e,row,phase,context):return [build_cast_failure(phase['root'],phase['flow'])]
    def finish_phase(state=state):
        if career is not None or context['private']or any(i in(0,1,4)for i in changes)or reason is None and(phase.get('literal_stop_source')is not None
            or e.data['entries'][phase['root']].get('literal_book')and row['id']!=phase['root']):r._commit(proposed)
        career_result=career_bridge.installed(career)
        document_packets=install_jiuchi(jiuchi_transition)
        if career_result is not None:state=career_result['state'];status_packets.extend(career_result['packets'])
        if reason is None:
            from native_career_wudu_baohun import first_stage_committed
            first_stage_committed(e,phase,state)
        from fashion_temporary_skills import changes as temporary_changes
        status_packets.extend(temporary_changes(e,e.state,state))
        if reason is None and worker is not e and career_result is None:e.serial=worker.serial
        e.state=state;r.effect.powers.update(changes);phase['done']=True
        if basic_motion:committed_basic_motion(r,basic_motion)
        if motion:committed_motion(r,phase,motion,accepted=reason is None)
        result=[reply,*status_packets]
        if reason is None:
            from native_dungeon_mechanics import action_committed as document_action_committed
            result.extend(document_action_committed(r))
        if b and shared is None and e.controlled(b['actor']):
            b['aggro']=True
            if b.get('step'):
                b['physical'],b['wire']=unit_position(b,r.clock());b['step']=None
                result.append(build_npc_stop(b['actor'],b['wire'],0.))
            if b is r.boss and r.pending_height and r.pending_height['kind']=='move':r.pending_height=None
        if changes:result.append(build_unit_powers(e.actor,powers=changes))
        if plan and shared is None:
            if career_result is not None:
                final_plan=next((q['damage_plan']for q in reversed(career_result['quotes'])if q['target']==b['actor']),plan)
                final_hp=committed_hp(r,b,final_plan)
                final_dingli=final_plan['new_dingli']
                if any(p.target.actor==b['actor']and 'dingli'in p.changes for p in career.action.primitive.targets):
                    # 同事务的定力效果已接续原伤害并安装，不能再用效果前报价覆盖。
                    final_dingli=b['dingli']
                if image_settlement is not None:final_dingli=image_settlement.expected_dingli
                b['hp']=tuple(final_hp);b['dingli']=tuple(final_dingli)
            else:b['hp']=committed_hp(r,b,plan);b['dingli']=tuple(plan['new_dingli'])
            b['aggro']=True
            result.append(build_unit_powers(b['actor'],hp=b['hp'],dingli=b['dingli']))
            if b is r.boss and r.wudu_tracking and not(career is not None and career.action.external_wudu):result.extend(r.wudu_tracking.after_hit(key[0],plan))
            r.emit('dungeon_player_hit',instance=r.instance,stage=r.index+1,spell=key[0],resolved=row['id'],damage=plan['damage'],hp=b['hp'],policy=POLICY)
            if plan['killed']:
                result.append(build_unit_dead(b['actor'],timestamp=int(time.time())))
                if b is r.boss:r.next_stage=r.clock()+3
                from native_career_wudu_baohun import keep_roll_after_kill
                if not keep_roll_after_kill(r,e,phase):e.cancel('boss_defeated')
                cast['hit']=True
        for hit in private_hits if shared is None else():
            node=unit_target(r,hit['target'])
            if node is b:continue
            quote=hit['damage_plan']
            final_plan=next((q['damage_plan']for q in reversed(career_result['quotes'])if q['target']==node['actor']),quote)if career_result is not None else quote
            node['hp']=committed_hp(r,node,final_plan)
            final_dingli=final_plan['new_dingli']
            if career is None or not any(p.target.actor==node['actor']and 'dingli'in p.changes for p in career.action.primitive.targets):node['dingli']=tuple(final_dingli)
            node['aggro']=True
            result.append(build_unit_powers(node['actor'],hp=node['hp'],dingli=node['dingli']))
            if quote['killed']:
                result.append(build_unit_dead(node['actor'],timestamp=int(time.time())))
                if node is r.boss:r.next_stage=r.clock()+3
        if phase['last']:cast['hit']=True
        from native_dungeon_jiaowang_combat import installed as install_jiaowang
        result.extend(install_jiaowang(r,([plan]if plan else[])+[q['damage_plan']for q in private_hits]))
        result.extend(document_packets)
        result.extend(install_target_motion(r,e,target_move))
        result.extend(committed_basic_hit(r,basic_hit))
        from native_dungeon_combat import finish_targets
        result.extend(finish_targets(career.action.jiuchi if career is not None else jiuchi_transition))
        r.emit('career_entry_phase_committed',root=key[0],skill=row['id'],flow=key[1],ordinal=phase['ordinal'],reason=reason,receipt=receipt if context['private']else None,policy=POLICY,
               coefficient_policy=__import__('native_career_phase_sources').coefficient_policy(row))
        from native_zhenwu_target_visuals import phase_packets
        from native_xueyi_sister_command import order_packets as order_xueyi_command
        return phase_packets(e,phase,order_xueyi_command(e,phase,result))

    if shared is not None and shared.pending is not None:
        from native_longshou_party_combat import stage_phase
        return stage_phase(r,phase,packet,context,plan,career,private_hits,proposed,finish_phase)
    return finish_phase()
