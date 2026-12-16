"""Approved Bianfu intents -> socket-owned transactional proposals.

It changes no controller, registry, resource or serial during preparation.
Native Buffs use the existing add_buff
implementation on a shallow controller clone and a detached ledger. Only an
explicit committed() call after the owner's successful Store write installs
anything. No thread, process access, disk write or independent timer exists.
"""
from collections import OrderedDict
from dataclasses import dataclass
import copy
import math

from native_bianfu_effects import effects_for_transition,cleanup_effects,POLICY
from native_wudu_bianfu import ENTRY
from native_buff_protocol import build_buff_remove
from native_dungeon_packets import build_npc_stop

_SEAL=object()


class LocalBridgeRejected(ValueError):pass


@dataclass(frozen=True)
class Registry:
    seal:object
    owner:object
    controller:object
    kind:str
    scope:tuple
    service_ids:frozenset
    event_read:object=None
    career:object=None
    incoming:object=None


@dataclass(frozen=True)
class TargetChange:
    actor:int
    node:object
    before:dict
    after:dict


@dataclass(frozen=True)
class Prepared:
    seal:object
    controller:object
    registry:object
    scope:tuple
    key:tuple
    transition:object
    entry_before:object
    entry_scope_before:object
    generation_before:int
    serial_before:int
    serial_after:int
    state_after:dict
    targets:tuple
    packets:tuple
    before_powers:dict
    changes:dict
    intents:dict

    def power_changes(self):return copy.deepcopy(self.changes)
    @property
    def all_packets(self):
        return tuple(self.transition.packets if self.transition is not None else ())+self.packets


def _scope(controller,context):
    scope=context.get('scope')
    if (not isinstance(scope,tuple)or len(scope)!=4 or scope[0]!=controller.actor
        or controller.profile.get('id')!=5):raise LocalBridgeRejected('foreign_local_bianfu_scope')
    return scope


def _point(value):
    if not isinstance(value,(tuple,list))or len(value)!=4:return None
    if any(type(v)not in(int,float)or not math.isfinite(v)for v in value[:3]):return None
    if type(value[3])is not int or not 0<=value[3]<128:return None
    return tuple(value)


def world_registry(owner,controller,context):
    """Bind an actual active public/identity combat registry, not C2S IDs."""
    scope=_scope(controller,context)
    if (not owner.active()or owner.c.active[0].entry_skills is not controller
        or owner.mall.actor!=controller.actor or scope!=(controller.actor,owner.map_id,owner.scene,0)):
        raise LocalBridgeRejected('world_registry_owner_unavailable')
    return Registry(_SEAL,owner,controller,'world',scope,frozenset(owner.c.npcs.by_actor))


def private_registry(owner,controller,context):
    """Bind the currently spawned actual private boss and instance identity."""
    scope=_scope(controller,context)
    member=getattr(owner,'shared_npc',None)
    if member is not None:
        from native_longshou_party_incoming import source_for,validate_source
        source=source_for(member)
        if source is None:
            from native_career_target_registry import bind,selected
            if member.encounter.npc is None:raise LocalBridgeRejected('shared_private_npc_unavailable')
            source=selected(bind(owner,controller,context),member.encounter.npc['actor'])
        else:validate_source(source)
        return Registry(_SEAL,owner,controller,'shared',scope,frozenset(owner.c.npcs.by_actor),incoming=source)
    if (not owner.active()or owner.c.active[0].entry_skills is not controller
        or owner.mall.actor!=controller.actor or not owner.boss
        or scope!=(controller.actor,owner.context['map_id'],owner.c.npcs.scene,owner.context['id'])):
        raise LocalBridgeRejected('private_registry_owner_unavailable')
    return Registry(_SEAL,owner,controller,'private',scope,
                    frozenset(getattr(owner.c.npcs,'by_actor',{})))


def empty_registry(owner,controller,context):
    """An explicit trusted owner with no eligible combat registry yet.

    Allows self-support on a valid public map with disabled/no monster data,
    or between private bosses, without inventing targets from service NPCs.
    A newly populated registry invalidates this proposal before the write.
    """
    scope=_scope(controller,context);c=owner.c
    if (c.active[0].entry_skills is not controller or c.active[2].actor!=controller.actor
        or not c.scene_ready or c.npcs.scene!=scope[2]):
        raise LocalBridgeRejected('empty_registry_owner_unavailable')
    if scope[3]:
        if (not getattr(owner,'context',None)or owner.context.get('id')!=scope[3]
            or owner.context.get('map_id')!=scope[1]or getattr(owner,'boss',None)is not None):
            raise LocalBridgeRejected('private_registry_is_not_empty')
    else:
        if (c.travel.location.get('map_id')!=scope[1]
            or getattr(owner,'state',{}).get('mobs')or getattr(c,'instance_id',0)):
            raise LocalBridgeRejected('world_registry_is_not_empty')
    return Registry(_SEAL,owner,controller,'empty',scope,frozenset(getattr(c.npcs,'by_actor',{})))


def _registry_rows(registry):
    if type(registry)is not Registry or registry.seal is not _SEAL:
        raise LocalBridgeRejected('unsealed_target_registry')
    owner=registry.owner;e=registry.controller
    if registry.event_read is not None:
        registry.event_read.validate(e)
        from native_career_action_owner import validate
        validate(registry.career,cooldowns=owner.cooldowns)
    context=dict(scope=registry.scope)
    if registry.kind=='shared':
        from native_longshou_party import SharedNpcTarget
        if type(registry.incoming)is SharedNpcTarget:
            from native_career_target_registry import validate,selected
            validate(registry.incoming)
            target=selected(registry.incoming.registry,registry.incoming.actor)
            return ((target.actor,target),)
        from native_longshou_party_incoming import validate_source
        target=validate_source(registry.incoming,check_snapshots=not registry.incoming.attack['target_committed'])
        return ((target.actor,target),)
    if registry.kind=='world':
        current=world_registry(owner,e,context)
        if current.service_ids!=registry.service_ids:raise LocalBridgeRejected('service_registry_changed')
        return tuple((actor,node)for actor,node in owner.state['mobs'].items())
    if registry.kind=='private':
        current=private_registry(owner,e,context)
        if current.service_ids!=registry.service_ids:raise LocalBridgeRejected('service_registry_changed')
        from native_dungeon_units import rows
        return rows(owner)
    if registry.kind=='empty':
        current=empty_registry(owner,e,context)
        if current.service_ids!=registry.service_ids:raise LocalBridgeRejected('service_registry_changed')
        return ()
    raise LocalBridgeRejected('unknown_target_registry')


def _logical_node(registry,actor,node):
    if registry.kind=='shared':return node.before
    if registry.event_read is None:return node
    registry.event_read.window.target(actor,node)
    p=registry.career;out=copy.deepcopy(registry.event_read.targets[actor])
    out.update(dict(p.private_nodes).get(actor,{}))
    for patch in p.primitive.targets:
        if patch.target.actor==actor:out.update(copy.deepcopy(patch.changes))
    return out


def _eligible(registry,origin,radius,now,*,event_geometry=False):
    rows=[]
    for actor,node in _registry_rows(registry):
        if actor==registry.scope[0]or actor in registry.service_ids:continue
        if type(actor)is not int or registry.kind!='shared'and not isinstance(node,dict):continue
        live=node;node=_logical_node(registry,actor,node)
        if registry.kind=='world':
            if (actor not in registry.owner.visible or node.get('visible')is not True
                or node.get('service')is not False or node.get('enemy')is not True
                or node.get('alive')is not True or node.get('scene')!=registry.scope[2]
                or node.get('map_id')!=registry.scope[1]):continue
            position=_point(node.get('physical_position'));wire=_point(node.get('wire_position'))
        else:
            if registry.kind!='shared'and live is not registry.owner.boss and registry.owner.boss['hp'][0]<=0:continue
            if node.get('visible',True)is not True or node.get('service',False)is not False:
                continue
            if node.get('enemy',True)is not True or node.get('alive',True)is not True:continue
            if event_geometry:
                if node.get('step')and now<node['step']['begin']:
                    raise LocalBridgeRejected('target_motion_precedes_retained_segment')
                from native_dungeon_units import position as unit_position
                physical,wire_point=unit_position(node,now)
                position=_point(physical);wire=_point(wire_point)
            else:position=_point(node.get('physical'));wire=_point(node.get('wire'))
        if not node.get('hp',(0,))[0]>0 or position is None or wire is None:continue
        if position[3]!=origin[3]or math.dist(position[:3],origin[:3])>radius:continue
        rows.append((actor,live,position,wire))
    return rows


def _owned(row,actor,scope):
    return (row.get('source')==actor and row.get('bianfu_source')==ENTRY
            and tuple(row.get('bianfu_scope',()))==scope)


def _remove(state,actor,buff,scope,packets):
    rows=state.get('buffs',{}).get(str(actor),{});old=rows.get(str(buff))
    if old is None or not _owned(old,actor,scope):return
    if old.get('native'):packets.append(build_buff_remove(actor,buff,old['serial']))
    del rows[str(buff)]
    if not rows:state['buffs'].pop(str(actor),None)


def _prepare(controller,transition,context,registry,draft_state,bundle,key,*,event_time=None,allocator_start=None):
    scope=_scope(controller,context);now=controller.clock()if event_time is None else event_time
    if registry is not None and (registry.controller is not controller or registry.scope!=scope):
        raise LocalBridgeRejected('foreign_effect_registry')
    if key in getattr(controller,'_bianfu_local_applied',{}):
        raise LocalBridgeRejected('duplicate_local_effect')
    state=copy.deepcopy(draft_state if draft_state is not None else controller.fresh_state(scope))
    detached=copy.copy(controller);detached.serial=controller.serial if allocator_start is None else allocator_start;packets=[]
    speed=state.get('status',{}).get('bianfu_native_speed')
    if speed is not None and speed['scope']==scope and now>=speed['until']:
        _remove(state,controller.actor,speed['buff'],scope,packets)
        state['status'].pop('bianfu_native_speed')
    for row in bundle['remove_native_buffs']:_remove(state,controller.actor,row['buff'],scope,packets)
    for row in bundle['native_buffs']:
        if row['target']!=controller.actor or row['source']!=controller.actor:
            raise LocalBridgeRejected('foreign_support_buff')
        milliseconds=max(0,math.ceil((row['until']-now)*1000))
        if not milliseconds:continue
        old=state.get('buffs',{}).get(str(controller.actor),{}).get(str(row['buff']))
        if old is not None and not _owned(old,controller.actor,scope):
            raise LocalBridgeRejected('foreign_support_buff_collision')
        # Existing resource-bound codec on a cloned allocator, detached state.
        detached.add_buff(state,controller.actor,row['buff'],milliseconds,packets)
        added=state['buffs'][str(controller.actor)][str(row['buff'])]
        if not added['native']:raise LocalBridgeRejected('native_support_definition_unavailable')
        added.update(bianfu_source=ENTRY,bianfu_scope=scope,until=row['until'],bianfu_policy=POLICY)
    status=state.setdefault('status',{})
    if bundle.get('remove_speed'):status.pop('bianfu_native_speed',None)
    for row in bundle['speed']:
        if now<row['until']:
            # DA3从原场景步速合成一次；不另建会重复相乘的通用速度租约。
            status['bianfu_native_speed']=dict(buff=row['buff'],until=row['until'],scope=scope,
                native_multiplier=row['multiplier'],apply_extra_multiplier=False,source=ENTRY,
                serial=state['buffs'][str(controller.actor)][str(row['buff'])]['serial'],policy=POLICY)
    effects=bundle['controls']+bundle['threat']
    if effects and registry is None:raise LocalBridgeRejected('trusted_target_registry_required')
    origin=_point(context.get('position'))
    if effects and origin is None:raise LocalBridgeRejected('fresh_owned_position_required')
    changes={}
    for intent in effects:
        for actor,node,position,wire in _eligible(registry,origin,intent['radius_cm'],now,event_geometry=event_time is not None):
            if actor not in changes:
                logical=_logical_node(registry,actor,node)
                changes[actor]=[node,copy.deepcopy(logical),copy.deepcopy(logical)]
            after=changes[actor][2]
            if 'kind'in intent:
                if (after.get('control_immune')is True or now<after.get('super_armor_until',0)):
                    continue
                until=max(after.get('bianfu_control_until',0),intent['until'])
                control=dict(until=until,kind=intent['kind'],source=ENTRY,scope=scope,
                             native_animation_verified=False,policy=POLICY)
                after.update(bianfu_control_until=until,bianfu_control=control)
                if event_time is not None and registry.kind=='private'and after.get('step'):
                    after.update(physical=position,wire=wire)
                if 'step'in after:after['step']=None
                if 'next_attack'in after:after['next_attack']=max(after['next_attack'],until)
                status.setdefault('bianfu_controls',{})[str(actor)]=control
                packets.append(build_npc_stop(actor,tuple(int(v)for v in wire[:3])+(wire[3],),0.))
            else:
                threat=after.setdefault('bianfu_threat',{})
                value=threat.get(str(controller.actor),1.)
                if type(value)not in(int,float)or not math.isfinite(value)or value<0:
                    raise LocalBridgeRejected('invalid_owned_threat')
                threat[str(controller.actor)]=value*intent['multiplier']
                after['bianfu_threat_policy']='local-baseline1-when-no-prior-score;retain-only-valid-target'
    target_changes=tuple(TargetChange(actor,*values)for actor,values in sorted(changes.items())
                         if values[1]!=values[2])
    status.setdefault('bianfu_local_events',[]).append(repr(key))
    status['bianfu_local_events']=status['bianfu_local_events'][-256:]
    return Prepared(_SEAL,controller,registry,scope,key,transition,copy.deepcopy(controller.state),
        controller.scope,controller.generation,controller.serial,detached.serial,state,
        target_changes,tuple(packets),copy.deepcopy(context['powers']),
        transition.power_changes()if transition is not None else{},copy.deepcopy(bundle))


def prepare(controller,transition,context,*,registry=None,draft_state=None,action_read=None):
    """Quote auxiliary Buffs/control; shield quote stays owned by its caller."""
    scope=_scope(controller,context)
    if transition.owner is not controller.bianfu_controller._owner:
        raise LocalBridgeRejected('foreign_shield_transition')
    qscope=transition.after.scope or transition.before.scope or transition.key[0]
    if qscope!=scope:raise LocalBridgeRejected('transition_scope_changed')
    controller.bianfu_controller.validate(transition,context['powers'])
    event_time=None
    if action_read is not None:
        from native_career_action_read import get
        from native_career_action_defense import at
        from native_leizang_stacks_read import get as stack_read
        from native_juezhi_event_read import get as juezhi_read
        read=get(controller,context) or stack_read(controller,context) or juezhi_read(controller,context)
        if read is not action_read:
            raise LocalBridgeRejected('foreign_action_read')
        event_time=at(action_read,controller.bianfu_controller,scope)
        if transition.at!=event_time:raise LocalBridgeRejected('shield_action_time_changed')
    return _prepare(controller,transition,context,registry,draft_state,
                    effects_for_transition(transition),transition.key,event_time=event_time)


def prepare_periodic(controller,context,*,registry=None):
    """A pure timer quote, never an automatic resource mutation or backlog."""
    scope=_scope(controller,context)
    from native_dungeon_healing import received
    owner=registry.owner if registry is not None else getattr(controller,'_bianfu_local_owner',None)
    transition=controller.bianfu_controller.quote_periodic(scope,context['powers'],expected_hp=context['powers'][0],
        received_heal=lambda amount:received(owner,amount))
    return prepare(controller,transition,context,registry=registry)if transition is not None else None


def prepare_incoming(owner,controller,incoming,context,*,action_read=None):
    """Auxiliary break effects beside the existing ordered incoming quote.

    The shield's quote remains owned by the incoming pipeline. Its retained
    pre-stage pools, rather than the final HP, authenticate the auxiliary plan.
    """
    if action_read is not None:
        from native_career_action_defense import validate as validate_action
        validate_action(action_read,context['scope'])
        if action_read.owner is not owner or action_read.entry is not controller:
            raise LocalBridgeRejected('foreign_action_incoming_owner')
    shield=getattr(controller,'bianfu_controller',None)
    if shield is None:return ()
    result=[]
    for stage in incoming.stages:
        if stage.controller is not shield:continue
        bundle=effects_for_transition(stage.transition)
        if not any(bundle[k]for k in('native_buffs','remove_native_buffs','speed','remove_speed','threat','controls')):continue
        ctx=dict(context,powers={i:(cur,maximum)for i,cur,maximum in stage.before})
        registry=(private_registry(owner,controller,ctx)if ctx.get('private')
                  else world_registry(owner,controller,ctx))
        result.append(prepare(controller,stage.transition,ctx,registry=registry,action_read=action_read))
    return tuple(result)


def prepare_sequence_incoming(sequence,incoming):
    """真实顺序批次的原破盾副作用；不把中间盾状态安装到live。"""
    from native_incoming_defense_sequence import DefenseSequence
    if type(sequence)is not DefenseSequence:raise LocalBridgeRejected('owned_defense_sequence_required')
    sequence.validate_pending(incoming)
    prepared=[]
    for stage in incoming.stages:
        if stage.controller.kind not in('shield','poll'):continue
        bundle=effects_for_transition(stage.transition)
        if not any(bundle[k]for k in('native_buffs','remove_native_buffs','speed','remove_speed','threat','controls')):continue
        if bundle['native_buffs']:raise LocalBridgeRejected('incoming_sequence_cannot_open_support_buff')
        position=(sequence.position_at(stage.controller.at)if bundle['controls']or bundle['threat']
                  else sequence.context['position'])
        ctx=dict(sequence.context,position=position,powers={i:(cur,maximum)for i,cur,maximum in stage.before})
        registry=(private_registry(sequence.owner,sequence.entry,ctx)if sequence.registry.private
                  else world_registry(sequence.owner,sequence.entry,ctx))
        prepared.append(_prepare(sequence.entry,stage.transition,ctx,registry,sequence.entry_before,bundle,
            stage.transition.key,event_time=stage.controller.at))
    return tuple(prepared)


def prepare_window_incoming(window,incoming,career,*,replay=False):
    """原完整窗口中，职业副作用之后的BF几何、Entry与序号来源。"""
    from dataclasses import replace
    from native_incoming_defense_sequence import _Step
    from native_career_event_read import EventReadWindow
    from native_combat_effect_pipeline import validate as validate_incoming,_thaw
    if type(window)is not EventReadWindow or window.defense is None:raise LocalBridgeRejected('actual_combined_window_required')
    if not replay:window.defense.validate_pending(incoming)
    else:validate_incoming(incoming,window.scope,_thaw(incoming.before))
    view=career.event_read
    if view is None or view.window is not window:raise LocalBridgeRejected('original_career_snapshot_required')
    result=[]
    for stage in incoming.stages:
        step=stage.controller
        if type(step)is not _Step or step.kind not in('shield','poll'):continue
        if step.sequence is not window.defense:raise LocalBridgeRejected('foreign_defense_step')
        bundle=effects_for_transition(stage.transition)
        if not any(bundle[k]for k in('native_buffs','remove_native_buffs','speed','remove_speed','threat','controls')):continue
        if bundle['native_buffs']:raise LocalBridgeRejected('incoming_sequence_cannot_open_support_buff')
        ctx=dict(window.context,position=view.position,powers=_thaw(stage.before))
        registry=replace(private_registry(window.owner,window.entry,ctx),event_read=view,career=career,incoming=incoming)
        result.append(_prepare(window.entry,stage.transition,ctx,registry,career.state,bundle,stage.transition.key,
            event_time=step.at,allocator_start=career.primitive.after_serial))
    return tuple(result)


def prepare_window_terminal(window,state,powers,serial,at):
    """最终神兵裁定HP0后，纯准备原护盾及残留辅助来源的死亡清理。"""
    from native_career_event_read import EventReadWindow
    if type(window)is not EventReadWindow or powers[0][0]!=0 or window.defense is None:
        raise LocalBridgeRejected('original_lethal_window_required')
    e=window.entry;shield=window.defense.shield
    if shield is None:return None
    transition=shield._quote_clear_at('dead',state=window.defense.shield_working,at=at)
    owned=tuple((buff,row['serial'])for buff,row in state.get('buffs',{}).get(str(e.actor),{}).items()
                if _owned(row,e.actor,window.scope))
    if transition is None and not owned and not state.get('status',{}).get('bianfu_native_speed'):return None
    key=transition.key if transition is not None else(window.scope,'cleanup','dead',owned)
    context=dict(window.context,scope=window.scope,powers=powers)
    return _prepare(e,transition,context,None,state,cleanup_effects(window.scope,at,'dead'),key,
                    event_time=at,allocator_start=serial)


def replay_window_prepared(proposal):
    """重新运行原辅助算法，封存前不信任可修改的after/packets。"""
    p=proposal.registry.career;view=proposal.registry.event_read;window=view.window
    candidates=prepare_window_incoming(window,proposal.registry.incoming,p,replay=True)
    return next(x for x in candidates if x.transition is proposal.transition)


def prepare_owner_poll(controller,context,*,registry=None):
    """Replacement owner poll: death, then expiry, then at most one tick."""
    _scope(controller,context);shield=controller.bianfu_controller
    dead=context['powers'][0][0]<=0
    transition=shield.quote_clear('dead')if dead else shield.quote_expire()
    if transition is not None:return prepare(controller,transition,context,registry=registry)
    if dead:return prepare_cleanup(controller,context,'dead')
    speed=(controller.state or{}).get('status',{}).get('bianfu_native_speed')
    if speed is not None and controller.clock()>=speed['until']:
        now=controller.clock();scope=context['scope']
        bundle=dict(policy=POLICY,scope=list(scope),at=now,native_buffs=[],
            remove_native_buffs=[],speed=[],remove_speed=[],threat=[],controls=[])
        return _prepare(controller,None,context,registry,controller.state,bundle,
                        (scope,'speed_expired',speed['buff'],speed['serial'],speed['until']),event_time=now)
    return prepare_periodic(controller,context,registry=registry)


def _bound_poll_context(controller,owner):
    """Snapshot the exact owner captured by a committed cast."""
    if getattr(owner,'context',None)is not None:
        from native_entry_runtime import _snapshot
        context=_snapshot(owner,dict(spell=ENTRY,flow=0,target=0,observe_only=True))
        registry=(private_registry(owner,controller,context)if owner.boss is not None or getattr(owner,'shared_npc',None) is not None
                  else empty_registry(owner,controller,context))
    else:
        from native_entry_world import snapshot
        context=snapshot(owner,dict(spell=ENTRY,flow=0,target=0,observe_only=True))
        registry=world_registry(owner,controller,context)
    return context,registry


def prepare_bound_poll(controller):
    """Prepare one periodic/expiry quote for the exact committed owner."""
    owner=getattr(controller,'_bianfu_local_owner',None)
    if owner is None:return None
    if (owner.c.active[0].entry_skills is not controller or owner.mall.actor!=controller.actor):
        raise LocalBridgeRejected('bound_poll_owner_changed')
    if owner.store.state.powers[0][0]<=0:
        # Ordinary cast snapshots correctly reject dead players. Cleanup is
        # separately authenticated to the same controller/Store and cannot
        # spend, heal, control targets or resurrect anyone.
        if controller.scope is None:return None
        powers=copy.deepcopy(controller.effect.powers);powers.update(owner.store.state.powers)
        return prepare_owner_poll(controller,dict(scope=controller.scope,powers=powers))
    context,registry=_bound_poll_context(controller,owner)
    return prepare_owner_poll(controller,context,registry=registry)


def prepare_bound_speed_expiry(controller):
    """Revoke an expired Qisha speed source without advancing shield timers."""
    owner=getattr(controller,'_bianfu_local_owner',None)
    if owner is None:return None
    if (owner.c.active[0].entry_skills is not controller or owner.mall.actor!=controller.actor):
        raise LocalBridgeRejected('bound_poll_owner_changed')
    marker=(controller.state or{}).get('status',{}).get('bianfu_native_speed')
    if marker is None or controller.clock()<marker['until']:return None
    context,registry=_bound_poll_context(controller,owner)
    now=controller.clock();scope=context['scope']
    bundle=dict(policy=POLICY,scope=list(scope),at=now,native_buffs=[],
        remove_native_buffs=[],speed=[],remove_speed=[],threat=[],controls=[])
    return _prepare(controller,None,context,registry,controller.state,bundle,
        (scope,'speed_expired',marker['buff'],marker['serial'],marker['until']),event_time=now)


def prepare_cleanup(controller,context,reason,*,draft_state=None):
    scope=_scope(controller,context)
    # Scene teardown can run after travel committed and the old hostile
    # registry is inactive. Revocation only needs the installed self ledger.
    state=controller.state if draft_state is None else draft_state
    if state is None or controller.scope!=scope:return None
    owned=tuple((buff,row['serial'])for buff,row in
                state.get('buffs',{}).get(str(controller.actor),{}).items()
                if _owned(row,controller.actor,scope))
    speed=state.get('status',{}).get('bianfu_native_speed')
    if not owned and not speed:return None
    key=(scope,'cleanup',reason,owned)
    return _prepare(controller,None,context,None,state,
                    cleanup_effects(scope,controller.clock(),reason),key)


def validate(proposal,current_powers,*,shield=True):
    if type(proposal)is not Prepared or proposal.seal is not _SEAL:
        raise LocalBridgeRejected('unsealed_local_effect_proposal')
    e=proposal.controller
    if (e.state!=proposal.entry_before or e.scope!=proposal.entry_scope_before
        or e.generation!=proposal.generation_before or e.serial!=proposal.serial_before
        or proposal.key in getattr(e,'_bianfu_local_applied',{})):
        raise LocalBridgeRejected('local_entry_state_changed')
    if current_powers!=proposal.before_powers:raise LocalBridgeRejected('local_powers_changed')
    if shield and proposal.transition is not None:
        e.bianfu_controller.validate(proposal.transition,current_powers)
    if proposal.registry is not None:
        current=dict(_registry_rows(proposal.registry))
        for row in proposal.targets:
            live=current.get(row.actor)
            identity=(live is not None and live.member is row.node.member and live.generation==row.node.generation
                if proposal.registry.kind=='shared'else live is row.node)
            if not identity or _logical_node(proposal.registry,row.actor,live)!=row.before:
                raise LocalBridgeRejected('local_target_generation_or_position_changed')
            if proposal.registry.kind=='world'and row.actor not in proposal.registry.owner.visible:
                raise LocalBridgeRejected('local_target_visibility_changed')
    return True


def committed(proposal,retained_before_powers,*,commit_shield=False):
    """Install ONLY after the single successful owner Store transaction.

    Existing cast authority already commits its shield before auxiliary FX;
    periodic authority can pass commit_shield=True to advance both here.
    """
    validate(proposal,retained_before_powers,shield=commit_shield)
    e=proposal.controller
    if commit_shield and proposal.transition is not None:
        e.bianfu_controller.commit(proposal.transition,retained_before_powers)
    e.state=copy.deepcopy(proposal.state_after);e.scope=proposal.scope
    e.serial=max(e.serial,proposal.serial_after)
    if proposal.registry is not None:e._bianfu_local_owner=proposal.registry.owner
    for row in proposal.targets:
        if proposal.registry.kind=='shared':continue
        # Preserve NPC object and unchanged nested resource/row identities.
        for key in set(row.before)-set(row.after):row.node.pop(key,None)
        for key,value in row.after.items():
            if key not in row.before or row.before[key]!=value:row.node[key]=copy.deepcopy(value)
    applied=getattr(e,'_bianfu_local_applied',None)
    if applied is None:applied=OrderedDict();e._bianfu_local_applied=applied
    applied[proposal.key]=True
    while len(applied)>256:applied.popitem(last=False)
    return proposal.power_changes()


def install_window_receipts(window,draft):
    """共同原ActionsProposal已一次安装后，只登记原BF辅助回执。"""
    from native_career_event_read import EventReadWindow
    from native_career_effects import window_install_state
    if(type(window)is not EventReadWindow or window.owner.store.state is not draft
       or vars(draft)!=vars(window.working_store)
       or window.entry.serial!=window.working_serial
       or window.final.token not in getattr(window.entry,'_career_action_installed',{})
       or window.entry.state!=window_install_state(window.final.primitive,window.working_state)):
        raise LocalBridgeRejected('original_window_action_store_install_required')
    applied=getattr(window.entry,'_bianfu_local_applied',None)
    if applied is None:applied=OrderedDict();window.entry._bianfu_local_applied=applied
    for b in window.final.event_bianfu:
        if b.controller is not window.entry or b.key in applied:raise LocalBridgeRejected('foreign_or_duplicate_window_bianfu')
        applied[b.key]=True
    while len(applied)>256:applied.popitem(last=False)
    if window.final.event_bianfu:window.entry._bianfu_local_owner=window.owner


def controlled(controller,actor,context=None):
    from native_career_event_read import values
    state,now,scope=values(controller,context or{})
    row=(state or{}).get('status',{}).get('bianfu_controls',{}).get(str(actor),{})
    return bool(row and row.get('scope')==scope and now<row.get('until',0))


def speed_source(controller,state,scope,now):
    """只投影已提交或同一施法草稿中自有的七杀掠夜Buff。"""
    marker=state.get('status',{}).get('bianfu_native_speed')
    if marker is None or marker['scope']!=scope or now>=marker['until']:return None
    from native_bianfu_effects import QISHA_SPEED_BUFF,QISHA_SPEED_MULTIPLIER
    from native_wudu_bianfu import QISHA,selected_variant
    row=state.get('buffs',{}).get(str(controller.actor),{}).get(str(QISHA_SPEED_BUFF))
    if (controller.profile['id']!=5 or ENTRY not in controller.profile['skills']
        or selected_variant(controller.profile)!=QISHA or marker['source']!=ENTRY
        or marker['policy']!=POLICY or marker['buff']!=QISHA_SPEED_BUFF
        or marker['native_multiplier']!=QISHA_SPEED_MULTIPLIER or marker['apply_extra_multiplier']is not False
        or row is None or not _owned(row,controller.actor,scope) or row['id']!=QISHA_SPEED_BUFF
        or row['native']is not True or row['serial']!=marker['serial'] or row['until']!=marker['until']):
        raise LocalBridgeRejected('owned_qisha_speed_source_changed')
    return dict(lease='bianfu_native_speed',kind='bianfu_speed_buff',source_root=ENTRY,
        buff=QISHA_SPEED_BUFF,buff_row=copy.deepcopy(row),marker=copy.deepcopy(marker),until=row['until'],
        modifiers={'speed_walk_multiplier':QISHA_SPEED_MULTIPLIER})
