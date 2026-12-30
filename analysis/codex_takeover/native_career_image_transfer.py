"""队友原技能命中请求→本体所属Tick/Store→攻击方回执。

LOCAL只转移原计算器实际HP伤害；本体定力/控制不由镜像转移。攻击方
原费用先付款，后续阶段在已有Entry.poll等待回执，原本体奖励唯一。
"""
from native_dungeon_damage import damage_row
from dataclasses import dataclass,replace
from contextlib import contextmanager
import copy,time
from native_career_image_owner import _hash,NS
from native_career_image_remote import Request,Selection,cast_selection,from_context,facts,validate
from native_career_team_effects import FRESH_SECONDS
from native_raid_team import RaidTeam
from native_career_mechanic_state import profile_fingerprint

POLICY='LOCAL real peer image primary HP transfer;source NPC owner Store;one current issued phase;no control/DP reflection'
OUT='remote_image_hits';ACK='remote_image_acks';DONE='remote_image_done';_SEAL=object()


@dataclass(frozen=True)
class Pending:
    seal:object
    owner:object
    entry:object
    phase:object
    raw:bytes
    selection:object
    row:dict
    result:dict
    drinking:tuple
    offer:dict
    signature:str
    def __deepcopy__(self,memo):return self


def _signature(p):return _hash((id(p.owner),id(p.entry),id(p.phase),p.raw.hex(),p.selection.token,p.row,p.result,p.offer))


def _pending(e):return getattr(e,'_remote_image_pending',None)


def _all_pending(e):
    first=_pending(e)
    return (first,*getattr(e,'_remote_image_queue',()))if first is not None else()


def _finished(p):
    e=p.entry;queue=tuple(row for row in _all_pending(e)if row is not p)
    if queue:e._remote_image_pending=queue[0];e._remote_image_queue=queue[1:]
    else:
        p.phase['done']=True;e._remote_image_pending=None;e._remote_image_retry=None


def _discard_children(p,state,*,installed=False):
    children=tuple(row for row in _all_pending(p.entry)if row.offer.get('parent_key')==p.offer['key']and _ack(row)is None)
    for row in children:state.get('status',{}).get(OUT,{}).pop(row.offer['key'],None)
    if installed:
        remaining=tuple(row for row in _all_pending(p.entry)if row not in children)
        p.entry._remote_image_pending=remaining[0]if remaining else None
        p.entry._remote_image_queue=remaining[1:]


def _valid(p):
    if type(p)is not Pending or p.seal is not _SEAL or p.signature!=_signature(p):raise ValueError('Actual original remote image phase required')
    if(p.owner.c.active[0].entry_skills is not p.entry or p.entry.issued.get(p.raw)is not p.phase
        or p.entry.scope!=p.selection.recipient_scope or profile_fingerprint(p.entry.profile)!=p.offer['attacker_profile']
        or p.entry.generation!=p.phase['generation']or p.phase.get('done')or p.entry.clock()>=p.offer['until']+5):
        raise ValueError('Remote image source phase retired')
    if p.phase.get('valid')is False and _ack(p)is None:raise ValueError('Remote image source phase cancelled before commit')
    return True


def blocked(e):
    p=_pending(e)
    return p is not None and not p.phase.get('done')


def interrupt_for_cast(e,callback,*args,**kwargs):
    p=_pending(e)
    if p is None:return callback(*args,**kwargs)
    team=p.owner.c.team
    # 与源方HP提交共用队伍锁：先确认已提交命中，否则仅在新技能成功付款后撤销。
    with team.registry.lock:
        team.registry._peer(team.lease,owner=True);completed=[];ack=None;retry_raws=[]
        while True:
            ready=next(((row,value)for row in _all_pending(e)if(value:=_ack(row))is not None),None)
            if ready is None:break
            p,ack=ready
            try:completed.extend(settle(p,ack))
            except OSError as error:
                from skill_support import build_cast_failure
                e.last_result=dict(accepted=False,reason=str(error),spell=args[0],flow=args[1])
                return [*completed,build_cast_failure(args[0],args[1])]
            if not ack['accepted']:retry_raws.append(p.raw)
        p=_pending(e)
        generation=e.generation
        result=callback(*args,**kwargs)
        if e.generation!=generation:
            completed=[packet for packet in completed if packet not in retry_raws]
            if p is not None and _pending(e)is p:
                e.state.setdefault('status',{}).pop(OUT,None)
                p.phase['done']=True;p.phase['remote_cancelled']=True
                e._remote_image_pending=None;e._remote_image_retry=None;e._remote_image_queue=()
            team.refresh_effects()
        return [*completed,*(result or[])]if completed else result


@contextmanager
def receiver_commit_scope(p):
    from native_xueyi_autonomous_image import ACK_ACTION
    if not p.context.get('remote_image_incoming')and not any(a.get('kind')==ACK_ACTION for a in p.action.applied):
        yield;return
    with p.owner.c.team.registry.lock:yield


@contextmanager
def projection(p):
    _valid(p)
    if getattr(p.entry,'_remote_image_projection',None)is not None:raise ValueError('Remote image projection is already active')
    p.entry._remote_image_projection=p
    try:yield
    finally:p.entry._remote_image_projection=None


def projected(owner,e,actor):
    p=getattr(e,'_remote_image_projection',None)
    if p is None:return None
    _valid(p)
    if p.owner is not owner or p.selection.offer['actor']!=actor:return None
    return p.selection


def _adapt_drinking(hit,actor):
    import native_career_drinking_owner as drinking
    original=hit.projection.original
    target=replace(original.target,actor_id=actor,kind='puppet')
    original=replace(original,target=target)
    projected=replace(hit.projection,original=original,signature='')
    projected=replace(projected,signature=drinking._plan_hash(projected))
    result=copy.deepcopy(hit.result);result['target']=actor
    value=replace(hit,projection=projected,result=result,signature='')
    return replace(value,signature=drinking._hit_hash(value))


def _quote(owner,e,phase,row,context,p,state,changes,rng=None,*,fact_overrides=None,builder=None):
    from native_career_phase_sources import caster as actual_caster
    from native_dungeon_damage import Combatant,CombatStats
    import native_career_phase_bridge as bridge
    source=p.offer;combat=source['combat']
    caster=owner._player(context['position'])if context['private']else owner._caster(owner._sample())
    caster,_,_=actual_caster(e,caster,row)
    npc=Combatant(source['subject'],'npc',*combat['hp'],dingli=combat['dingli'][0],max_dingli=combat['dingli'][1],
        level=combat['level'],position=tuple(source['physical']),stats=CombatStats(**combat['stats']),hp_floor=combat['hp_floor'],
        broken_dingli_multiplier=combat['broken_dingli_multiplier'])
    prepared=bridge.prepare(owner,e,phase,row,context,state,changes,rng=rng,fact_overrides=fact_overrides,builder=builder)
    from native_career_sister_image import quote as sister_quote
    sister=sister_quote(prepared,row)
    if sister is not None:
        sister=copy.deepcopy(sister);sister['target']=source['actor']
        sister.update(remote_image_primary=True,remote_subject=source['subject'],remote_source_lease=source['source_lease'])
        return sister,(),prepared.rng.getstate()
    opts=bridge.quote_arguments(prepared)
    if opts.get('career_modifiers')is not None:opts['career_modifiers']=replace(opts['career_modifiers'],target=npc.actor_id)
    if opts.get('event_modifiers')is not None:
        event=opts['event_modifiers'];opts['event_modifiers']=replace(event,identity=replace(event.identity,target=npc.actor_id))
    projected_facts=dict(prepared.facts,target=npc.actor_id)
    numeric=replace(prepared,facts=projected_facts)
    plan=bridge.quote_player(numeric,numeric.quote_owner,row['id'],caster,npc,root=phase['root'],context=projected_facts,
        policy='offline-dungeon-combat-v1',rng=numeric.rng,aggregate_combo=False,remote_image=p,**opts)
    plan=copy.deepcopy(plan);plan['target']=source['actor']
    plan.update(remote_image_primary=True,remote_subject=source['subject'],remote_source_lease=source['source_lease'])
    from native_career_sister_image_coattack import quote as quote_coattack
    quote_coattack(prepared,row,p,plan)
    return plan,tuple(_adapt_drinking(h,source['actor'])for h in numeric.drinking_hits),numeric.rng.getstate()


def _in_shape(owner,e,raw,phase,context):
    from native_career_area_owner import select_targets
    if getattr(e,'_remote_image_geometry_phase',None)is not None:raise ValueError('Remote image geometry already resolving')
    e._remote_image_geometry_phase=phase
    try:
        selection=select_targets(owner,e,raw,dict(context,_remote_image_geometry=True))
        return selection is None or context['target']in selection.actors
    finally:e._remote_image_geometry_phase=None


def accept(owner,e,raw,phase):
    cast=owner.casts.get((phase['root'],phase['flow']))
    if not cast or type(cast.get('image_alias'))is not Request:return None
    if phase.get('done'):return []
    if phase['kind']!='default':return [raw]
    previous=_pending(e)
    if previous is not None:
        if previous.raw==raw:return []
        raise ValueError('Prior remote image phase has not settled')
    from native_entry_runtime import _snapshot
    from native_entry_world import snapshot
    context=(_snapshot if getattr(owner,'context',None)else snapshot)(owner,dict(spell=phase['root'],flow=phase['flow'],target=0))
    from native_xueyi_sister_command import prepare_context as inverse_context
    if inverse_context(owner,e,raw,phase,context):return []
    p=cast_selection(owner,e,phase['root'],phase['flow'])
    from native_career_sequence import phase_context
    row,context=phase_context(e,phase,context)
    from native_career_phase_sources import can_damage
    import native_career_phase_bridge as bridge
    worker=bridge.working_controller(e,phase);state=e.fresh_state(context['scope']);packets=[];changes={}
    hit_shape=_in_shape(owner,e,raw,phase,context)if can_damage(e,row)else False
    retry=getattr(e,'_remote_image_retry',None)
    if retry and retry['raw']==raw:
        rng=copy.deepcopy(owner.rng);rng.setstate(retry['rng_before']);visual=retry['visual']
    else:
        rng=None
        if row['id']!=phase['root']:worker.check(row,state,context)
        from native_career_phase_precast import prepare as actual_precast
        state,context,visual,extra,costs=actual_precast(worker,e,phase,row,state,context,raw)
        packets.extend(extra);changes.update(costs)
        if row['id']!=phase['root']:
            _,costs=worker.operations(row,'CostExtraFunc',state,context,packets);changes.update(costs)
            _,costs=worker.operations(row,'LogicFunc',state,context,packets);changes.update(costs)
        from native_career_image_damage import isolate_original_target_effects,sanitize_original_packets
        fx_context=dict(context,root=phase['root'],flow=phase['flow'],generation=phase['generation'])
        state,removed=isolate_original_target_effects(owner,e,fx_context,e.fresh_state(context['scope']),state)
        packets,_=sanitize_original_packets(owner,e,fx_context,packets,removed)
    rng_before=retry['rng_before']if retry and retry['raw']==raw else owner.rng.getstate()
    from native_career_image_area import prepare as prepare_mixed_area
    mixed=prepare_mixed_area(owner,e,raw,phase,row,context,p,state,changes,visual,rng_before,worker,packets)
    if mixed is not None:return mixed
    if not can_damage(e,row)or not hit_shape:
        phase_context=copy.deepcopy(context)
        if can_damage(e,row)and not hit_shape:
            phase_context.update(target=None,target_powers={},distance=0,distance_cm=0)
            for name in('remote_image_token','target_is_remote_image','target_is_owned_image','target_generation','target_position'):
                phase_context.pop(name,None)
        prepared=bridge.prepare(owner,e,phase,row,phase_context,state,changes)
        from native_entry_effects import apply as apply_effects
        apply_effects(worker,e.profile,phase['root'],row,state,phase_context,None,packets,changes,now=e.clock(),phase=phase)
        prepared=bridge.finish(prepared,state,phase_context,None,changes,copy.deepcopy(owner.store.state),allocator_start=worker.serial)
        owner.store._commit(prepared.store);result=bridge.installed(prepared)
        e.state=result['state'];owner.c.active[1].bag.effect_handler.powers.update(prepared.changes)
        phase['done']=True
        if prepared.changes:
            from native_dungeon_packets import build_unit_powers
            packets.append(build_unit_powers(e.actor,powers=prepared.changes))
        return [visual,*packets,*result['packets']]
    plan,drinking,rng_after=_quote(owner,e,phase,row,context,p,state,changes,rng=rng)
    validate(p)
    from native_career_sister_image import validate_result as validate_sister_result,visual as sister_visual
    validate_sister_result(e,phase,plan);visual=sister_visual(e,phase,context,visual)
    key='remote-hit:'+_hash((e.actor,owner.c.session_nonce,p.key,p.offer['combat_revision'],phase['root'],phase['flow'],phase['generation'],phase['ordinal']))
    offer=dict(key=key,attacker=e.actor,attacker_scope=context['scope'],attacker_generation=id(e),attacker_profile=profile_fingerprint(e.profile),
        source_lease=p.offer['source_lease'],source_scope=p.offer['source_scope'],source_generation=p.offer['source_generation'],
        image=p.offer['actor'],image_identity=p.offer['identity'],subject=p.offer['subject'],subject_generation=p.offer['subject_generation'],
        subject_identity=p.offer['subject_identity'],combat_revision=p.offer['combat_revision'],source_root=p.offer['source_root'],
        root=phase['root'],skill=row['id'],flow=phase['flow'],generation=phase['generation'],ordinal=phase['ordinal'],
        expected_hp=tuple(plan['expected_hp']),new_hp=tuple(plan['new_hp']),damage=plan['damage'],
        plan=copy.deepcopy(plan),origin=tuple(context['position']),created=e.clock(),until=min(p.offer['until'],phase['expires']),policy=POLICY)
    pending=Pending(_SEAL,owner,e,phase,raw,p,row,plan,drinking,offer,'');pending=replace(pending,signature=_signature(pending))
    from native_career_sister_image_coattack import companions
    children=companions(pending)
    state.setdefault('status',{})[OUT]={key:offer,**{child.offer['key']:child.offer for child in children}}
    draft=copy.deepcopy(owner.store.state)
    for index,pair in changes.items():
        if index in(0,1,4):draft.powers[index]=tuple(pair)
    owner.store._commit(draft)
    e.state=state;e.serial=worker.serial;owner.c.active[1].bag.effect_handler.powers.update(changes)
    owner.rng.setstate(rng_after);e._remote_image_pending=pending;e._remote_image_queue=children
    e._remote_image_retry=dict(raw=raw,rng_before=rng_before,visual=visual)
    if changes:
        from native_dungeon_packets import build_unit_powers
        packets.append(build_unit_powers(e.actor,powers=changes))
    owner.c.team.refresh_effects()
    owner.emit('remote_image_hit_requested',key=key,skill=row['id'],damage=plan['damage'],subject=offer['subject'],image=offer['image'])
    return packets


def publish(c,e,value):
    if e.scope!=value['scope']:return value
    status=(e.state or{}).get('status',{})
    value[ACK]=copy.deepcopy(status.get(ACK,{}))
    from native_career_sister_image import available as sister_available
    from native_career_sister_image_coattack import available as coattack_available
    for p in _all_pending(e):
        if(p.owner.c is c and p.entry is e and not p.phase.get('done')and p.phase.get('valid')is not False and e.generation==p.phase['generation']
            and profile_fingerprint(e.profile)==p.offer['attacker_profile']
            and e.clock()<p.offer['until']and status.get(OUT,{}).get(p.offer['key'])==p.offer
            and sister_available(e,p.result)and coattack_available(e,p.result)):
            _valid(p)
            value[OUT]=(*value.get(OUT,()),copy.deepcopy(p.offer))
    return value


def incoming(owner,e):
    team=getattr(owner.c,'team',None)
    image=getattr(owner.c,'career_image_owner',None)
    if type(team)is not RaidTeam or image is None or image.owner is not owner:return ()
    # 刚登录/换场景尚未提交Entry状态时没有本场景已交付的幻象可受击。
    if e.scope!=image.scope:return ()
    current={r['identity']:r for r in __import__('native_career_image_team').publish(owner.c,e,dict(scope=e.scope)).get('yihua_mirrors',())}
    now=e.clock();rows=[]
    for peer in team.registry.combat_peers(team.lease):
        if not 0<=team.registry.clock()-peer['published_at']<=FRESH_SECONDS or peer['hp'][0]<=0:continue
        for request in peer.get(OUT,()):
            row=current.get(request['image_identity'])
            if(row is None or request['source_lease']!=team.lease.token or request['source_generation']!=id(e)
                or tuple(request['source_scope'])!=tuple(e.scope)or request['attacker_generation']!=peer['generation']
                or request['attacker']!=peer['scope'][0]or tuple(request['attacker_scope'])!=tuple(peer['scope'])
                or not request['created']<=now<request['until']):continue
            if(peer['scope'][1]!=e.scope[1]or peer['scope'][3]!=e.scope[3]
                or request['subject_generation']!=row['subject_generation']):continue
            rows.append(dict(copy.deepcopy(request),attacker_lease=peer['lease_token'],current_combat_revision=row['combat_revision'],current_hp=row['hp']))
    return tuple(rows)


def due(owner,e,now):
    seen=(e.state or{}).get('status',{}).get(ACK,{})
    return any(row['key']not in seen for row in incoming(owner,e))


def prepare_tick(owner,e,state,context):
    current=incoming(owner,e)
    if not current:return state,[]
    result=copy.deepcopy(state);acks=result.setdefault('status',{}).setdefault(ACK,{})
    routed=[];used=[]
    for row in current:
        if row['key']in acks:continue
        # 同一Tick只接受一笔HP CAS，第二笔留到最新本体快照重新报价。
        if routed:break
        from native_career_sister_image_coattack import parent_acceptance
        parent=parent_acceptance(row,acks)
        if parent is None:continue
        accepted=parent and(row.get('transfer_kind')in('periodic','mixed_area','sister_coattack','sister_autonomous','followup','tangmen_owned')or row['combat_revision']==row['current_combat_revision'])
        ack=dict(key=row['key'],attacker_lease=row['attacker_lease'],attacker_generation=row['attacker_generation'],
            attacker_scope=row['attacker_scope'],image_identity=row['image_identity'],source_scope=e.scope,
            accepted=accepted,plan=receiver_plan(row)if accepted else None,at=e.clock(),until=row['until']+5)
        acks[row['key']]=ack;used.append(row)
        if accepted:routed.append(dict(kind='remote_image_hp_damage',source_root=row['source_root'],target=row['subject'],
            counter_receipt=row['key'],remote_image_request=row))
    while len(acks)>256:acks.pop(next(iter(acks)))
    context['remote_image_incoming']=tuple(used)
    return result,routed


def quote(owner,e,action,context,target,node,state,*,document_combat=None):
    row=action['remote_image_request']
    if row not in incoming(owner,e):raise ValueError('Remote image committed attacker source changed')
    if row['subject']!=target.actor or row.get('transfer_kind')not in('periodic','mixed_area','sister_coattack','sister_autonomous','followup','tangmen_owned')and row['combat_revision']!=row['current_combat_revision']:
        raise ValueError('Remote image subject changed')
    floor=0
    if target.registry.private:
        npc=replace(owner._npc(target.node),hp=node['hp'][0],max_hp=node['hp'][1])
        floor=(document_combat.project(npc)if document_combat is not None else npc).hp_floor
    plan=receiver_plan(row,hp=node['hp'],hp_floor=floor)
    if row.get('transfer_kind')in('periodic','mixed_area','sister_coattack','sister_autonomous','followup','tangmen_owned'):
        state['status'][ACK][row['key']].update(plan=copy.deepcopy(plan),hp_floor=floor)
    if tuple(node['hp'])!=tuple(plan['expected_hp'])or plan['caster']!=outgoing_actor(row)or plan['target']!=row['image']:
        raise ValueError('Remote image exact HP/source CAS changed')
    plan.update(target=target.actor,new_dingli=tuple(node['dingli']),expected_dingli=tuple(node['dingli']),
        dingli_damage=0,dingli_broken=False,remote_image_request=row,actual_remote_image=True)
    if row.get('transfer_kind')=='periodic':plan['historical_after_defense']=False;plan['remote_historical_after_defense']=True
    return plan


def finish_actions(action,context):
    used=context.get('remote_image_incoming',())
    if not used:return action
    actual={q['damage_plan']['remote_image_request']['key']for q in action.quotes
            if q['damage_plan'].get('actual_remote_image')is True}
    state=copy.deepcopy(action.state);changed=False
    for row in used:
        ack=state['status'][ACK][row['key']]
        if ack['accepted']and row['key']not in actual:
            # 同Store较早的真实伤害已致死：没有执行这笔请求，不能发成功回执。
            ack.update(accepted=False,plan=None);changed=True
    if not changed:return action
    from native_career_action_owner import _fingerprint
    action=replace(action,state=state,payload_sha256='')
    return replace(action,payload_sha256=_fingerprint(action))


def apply_world(world,quote):
    plan=quote['damage_plan'];row=plan['remote_image_request'];node=world['mobs'][quote['target']]
    if(plan['caster']!=outgoing_actor(row)or plan['target']!=row['subject']or tuple(node['hp'])!=tuple(plan['expected_hp'])
        or quote['receipt']in world['receipts']or node['generation']!=quote['generation']):raise ValueError('Remote image public HP owner changed')
    out=copy.deepcopy(world);out['mobs'][quote['target']].update(hp=tuple(plan['new_hp']),alive=not plan['killed'])
    out['receipts']=[*out['receipts'],quote['receipt']][-512:]
    if plan['killed']:out['deaths']=[*out['deaths'],quote['death_token']][-512:]
    return out,([quote['death_token']]if plan['killed']else[])


def receiver_plan(row,*,hp=None,hp_floor=0):
    if row.get('transfer_kind')=='sister_autonomous':
        from native_xueyi_autonomous_image import receiver_plan as original
    elif row.get('transfer_kind')=='tangmen_owned':
        from native_tangmen_owned_image import receiver_plan as original
    elif row.get('transfer_kind')=='followup':
        from native_career_image_followup import receiver_plan as original
    else:
        from native_career_sister_image_coattack import receiver_plan as original
    return original(row,hp=hp,hp_floor=hp_floor)


def outgoing_actor(row):
    if row.get('transfer_kind')=='sister_autonomous':
        from native_xueyi_autonomous_image import outgoing_actor as original
    elif row.get('transfer_kind')=='tangmen_owned':
        from native_tangmen_owned_image import outgoing_actor as original
    elif row.get('transfer_kind')=='followup':
        from native_career_image_followup import outgoing_actor as original
    else:
        from native_career_sister_image_coattack import outgoing_actor as original
    return original(row)


def validate_tick(owner,e,context):
    current=incoming(owner,e)
    if any(row not in current for row in context.get('remote_image_incoming',())):
        raise ValueError('Remote image source changed before receiver Store')
    used=context.get('remote_image_incoming',())
    if not used:return
    registry=owner.c.team.registry
    with registry.lock:
        for row in used:
            peer=registry.peers[row['attacker_lease']]
            live=sum(value['until']>e.clock()for value in peer.image_receipts.values())
            if live>=256 and row['key']not in peer.image_receipts:raise ValueError('Remote image receipt queue full before HP Store')


def installed_tick(p):
    used=p.context.get('remote_image_incoming',())
    if not used:return
    import native_career_tick_owner as ticks
    if(type(p)is not ticks.Tick or p.seal is not ticks._SEAL or ticks._payload(p)!=p.payload_sha256
        or p.owner.store.state is not p.store or p.action.token not in getattr(p.controller,'_career_action_installed',{})):
        raise ValueError('Remote image receipt requires installed source HP transaction')
    e=p.controller;team=p.owner.c.team;registry=team.registry
    with registry.lock:
        registry._peer(team.lease,owner=True)
        for request in used:
            ack=e.state['status'][ACK][request['key']]
            peer=registry.peers.get(request['attacker_lease'])
            if peer is None or peer.connection.fileno()<0:continue
            # 已提交结果定向原连接；不因之后离队丢失，不转给重登的同RID。
            if(peer.lease.actor!=request['attacker']or peer.scene!=request['attacker_scope'][2]
                or peer.combat is None or peer.combat['generation']!=request['attacker_generation']):continue
            for key,value in list(peer.image_receipts.items()):
                if value['until']<=e.clock():del peer.image_receipts[key]
            peer.image_receipts[request['key']]=dict(copy.deepcopy(ack),source_lease=team.lease.token,
                source_generation=id(e),recipient_nonce=peer.nonce)


def _ack(p):
    team=p.owner.c.team
    with team.registry.lock:
        peer=team.registry._peer(team.lease,owner=True)
        ack=peer.image_receipts.get(p.offer['key'])
        if(ack is not None and ack['source_lease']==p.offer['source_lease']and ack['source_generation']==p.offer['source_generation']
            and ack['attacker_lease']==team.lease.token and ack['attacker_generation']==id(p.entry)
            and tuple(ack['source_scope'])==tuple(p.offer['source_scope'])and tuple(ack['attacker_scope'])==p.selection.recipient_scope
            and ack['image_identity']==p.offer['image_identity']and p.entry.clock()<ack['until']
            and peer.scene==p.selection.recipient_scope[2]and peer.nonce==ack['recipient_nonce']==p.owner.c.session_nonce):
            return copy.deepcopy(ack)
    return None


def _consume_ack(p,ack):
    team=p.owner.c.team
    with team.registry.lock:
        peer=team.registry._peer(team.lease,owner=True)
        if peer.image_receipts.get(p.offer['key'])!=ack:raise ValueError('Original remote image receipt changed after Store')
        del peer.image_receipts[p.offer['key']]


def _feedback(p,plan):
    from native_dungeon_packets import append_damage_feedback,_cast_layout
    from native_item_effects import build_power_sync
    base=p.entry._remote_image_retry['visual']
    if p.offer.get('transfer_kind')=='sister_coattack':
        from native_career_sister_image_coattack import visual
        base=visual(p)
    if not plan['damage']:return [base]
    subject=p.offer['subject'];actor=p.offer['image']
    visual=append_damage_feedback(base,[damage_row(subject,plan)],
        caster=plan['caster'],skill_id=p.row['id'],request_flow=p.phase['flow'])
    targets,*_=_cast_layout(visual);offset=33+8*(len(targets)-1)
    if targets[-1]!=subject:raise ValueError('Original remote image feedback target slot changed')
    visual=visual[:offset]+actor.to_bytes(8,'big')+visual[offset+8:]
    return [visual,build_power_sync(actor,{0:tuple(plan['new_hp'])})]


def _remember_feedback(p,packets):
    rows=p.entry.__dict__.setdefault('_remote_image_frames',{})
    for packet in packets:
        if int.from_bytes(packet[4:8],'big')==0x15f:
            rows[packet]=dict(owner=p.owner,entry=p.entry,phase=p.phase,scope=p.selection.recipient_scope,
                key=p.offer['key'],until=p.offer['until']+5,accepted=False,sent=False)
    while len(rows)>512:rows.pop(next(iter(rows)))


def accepted_feedback(owner,packet):
    e=getattr(owner.c.active[0],'entry_skills',None)
    row=getattr(e,'_remote_image_frames',{}).get(packet)if e is not None else None
    if row is None or row['owner']is not owner:return None
    if(row['accepted']or row['entry']is not e or e.scope!=row['scope']
        or row['key']not in (e.state or{}).get('status',{}).get(DONE,())):return []
    row['accepted']=True;return [packet]


def send_owned_response(c,connection,packet):
    e=c.active[0].entry_skills if c.active else None
    row=getattr(e,'_remote_image_frames',{}).get(packet)if e is not None else None
    if row is None:return False
    if(connection is not c.connection or row['sent']or row['entry']is not e or e.scope!=row['scope']
        or e.clock()>=row['until']
        or row['key']not in (e.state or{}).get('status',{}).get(DONE,())):return True
    c.team.registry._peer(c.team.lease,owner=True)
    from native_local_server import wire
    connection.sendall(wire(packet));row['sent']=True;return True


def settle(p,ack):
    _valid(p);e=p.entry;owner=p.owner
    if ack!=_ack(p):raise ValueError('Actual current receiver ACK required')
    if not ack['accepted']:
        state=copy.deepcopy(e.state);state['status'].get(OUT,{}).pop(p.offer['key'],None)
        _discard_children(p,state)
        owner.store._commit(copy.deepcopy(owner.store.state));e.state=state
        _discard_children(p,e.state,installed=True)
        _consume_ack(p,ack)
        if p.offer.get('transfer_kind')in('mixed_area','sister_coattack'):
            _finished(p)
            return [] # 本地同事件已提交，源本体失效不能重放本地伤害。
        e._remote_image_pending=None
        return [p.raw]
    from native_career_image_area import acknowledged_plan
    confirmed=acknowledged_plan(p,ack)
    if owner.store.state.powers[0][0]<=0:
        state=copy.deepcopy(e.state);status=state.setdefault('status',{});status.get(OUT,{}).pop(p.offer['key'],None)
        status.setdefault(DONE,[]).append(p.offer['key']);status[DONE]=status[DONE][-256:]
        packets=_feedback(p,confirmed)
        _discard_children(p,state)
        owner.store._commit(copy.deepcopy(owner.store.state));e.state=state
        _discard_children(p,e.state,installed=True)
        _finished(p)
        _consume_ack(p,ack)
        _remember_feedback(p,packets)
        return packets
    import native_career_phase_bridge as bridge
    from native_entry_runtime import _snapshot
    from native_entry_world import snapshot
    projected=p
    if p.offer.get('transfer_kind')in('mixed_area','sister_coattack'):
        offer=copy.deepcopy(p.selection.offer);offer['combat']['hp']=tuple(confirmed['expected_hp'])
        selection=replace(p.selection,offer=offer)
        projected=replace(p,selection=selection,signature='');projected=replace(projected,signature=_signature(projected))
    with projection(projected):
        request=dict(spell=0,flow=0,target=0,observe_only=True)if p.offer.get('transfer_kind')in('mixed_area','sister_coattack')else dict(spell=p.phase['root'],flow=p.phase['flow'],target=0)
        context=(_snapshot if getattr(owner,'context',None)else snapshot)(owner,request)
        context=facts(projected.selection,context)
        state=e.fresh_state(context['scope'])
        overrides=p.offer.get('area_facts')
        phase=bridge.prepare(owner,e,p.phase,p.row,context,state,{},fact_overrides=overrides)
        phase.drinking_hits.extend(p.drinking)
        # 本体只共受HP；命中收益读取已经提交的结果，不再消费随机数。
        plan=copy.deepcopy(confirmed);plan['new_dingli']=plan['expected_dingli'];plan['dingli_damage']=0;plan['dingli_broken']=False
        if p.drinking:
            import native_career_drinking_owner as drinking
            phase.drinking_hits.clear()
            for hit in p.drinking:
                revised=replace(hit,result=copy.deepcopy(plan),signature='')
                phase.drinking_hits.append(replace(revised,signature=drinking._hit_hash(revised)))
        worker=bridge.working_controller(e,p.phase);effect_packets=[];changes={}
        from native_entry_effects import apply as apply_effects
        if p.offer.get('transfer_kind')!='sister_coattack':
            apply_effects(worker,e.profile,p.phase['root'],p.row,state,context,plan,effect_packets,changes,now=e.clock(),phase=p.phase)
        bridge.resolved_hit(phase,plan,sequence_complete=p.phase.get('last')is True and p.offer.get('transfer_kind')!='sister_coattack')
        status=phase.builder.state.setdefault('status',{});status.get(OUT,{}).pop(p.offer['key'],None)
        status.setdefault(DONE,[]).append(p.offer['key']);status[DONE]=status[DONE][-256:]
        if confirmed['killed']or not confirmed['damage']:_discard_children(p,phase.builder.state)
        prepared=bridge.finish(phase,state,context,plan,changes,copy.deepcopy(owner.store.state),resolved=True,allocator_start=worker.serial)
        if _ack(p)!=ack:raise ValueError('Receiver ACK changed before attacker Store')
        packets=_feedback(p,plan)+effect_packets
        owner.store._commit(prepared.store)
        result=bridge.installed(prepared);e.state=result['state'];owner.c.active[1].bag.effect_handler.powers.update(prepared.changes)
        if confirmed['killed']or not confirmed['damage']:_discard_children(p,e.state,installed=True)
        packets.extend(result['packets'])
        if prepared.changes:
            from native_dungeon_packets import build_unit_powers
            packets.append(build_unit_powers(e.actor,powers=prepared.changes))
        cast=owner.casts[(p.phase['root'],p.phase['flow'])]
        _finished(p)
        if p.phase.get('done')and(p.phase['last']or plan['killed']):cast['hit']=True
        _consume_ack(p,ack)
        _remember_feedback(p,packets)
        owner.emit('remote_image_hit_settled',key=p.offer['key'],damage=plan['damage'],killed=plan['killed'],subject=p.offer['subject'])
        from native_xueyi_sister_command import order_packets as sister_packet_order
        return sister_packet_order(e,p.phase,packets)


def expire(p):
    from skill_support import build_cast_failure
    e=p.entry
    state=copy.deepcopy(e.state);state['status'].get(OUT,{}).pop(p.offer['key'],None)
    p.owner.store._commit(copy.deepcopy(p.owner.store.state));e.state=state;_finished(p)
    return [build_cast_failure(p.phase['root'],p.phase['flow'])]


def poll(e):
    p=_pending(e)
    if p is None:
        from native_xueyi_autonomous_image import poll_dead
        try:return poll_dead(e)
        except OSError as exc:
            from native_career_tick_owner import _owner
            _owner(e).emit('autonomous_image_settlement_waiting',reason=str(exc));return []
    if(p.phase.get('done')or e.generation!=p.phase['generation']or e.issued.get(p.raw)is not p.phase
        or e.scope!=p.selection.recipient_scope or profile_fingerprint(e.profile)!=p.offer['attacker_profile']):
        e._remote_image_pending=None;e._remote_image_queue=()
        return []
    ready=next(((row,value)for row in _all_pending(e)if(value:=_ack(row))is not None),None)
    if ready is not None:
        p,ack=ready
        try:return settle(p,ack)
        except OSError as exc:
            p.owner.emit('remote_image_settlement_waiting',key=p.offer['key'],reason=str(exc));return []
    if e.clock()>=p.offer['until']or p.phase.get('valid')is False:
        return expire(p)
    return []
