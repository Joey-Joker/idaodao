"""无迹·破军真人击退：原受方 Store 安装意图，受方线程查询地形并签发路径。

600cm 和600cm/s为明确的 LOCAL 规则；原真人 BC_MOVE7 不证明击飞动画或到达。
"""
from dataclasses import dataclass,replace
import copy,math

from native_career_mechanic_state import profile_fingerprint,selected_knack
from native_player_combat_skills import WUJI
from native_player_combat_wuji import HIT,request_facts
from native_zhenwu_mechanics import WUJI_POJUN_KNOCKBACK_CM as DISTANCE
from native_entry_motion import MAX_DRIFT,QUERY_SECONDS
import native_player_combat_control as control

POLICY='LOCAL Wuji Pojun600cm grounded player knockback at600cm/s;native animation and arrival unverified'
SPEED=600;SLOT='knockback';ATTR='_player_wuji_knockback';_SEAL=object()


@dataclass(frozen=True)
class Prepared:
    seal:object;token:object;owner:object;entry:object;relation:object;transition:object
    store:object;store_snapshot:object;before_store:object;before_state:dict;before_scope:tuple
    generation:int;profile:str;nonce:object;origin:tuple;wire:tuple;direction:float;signature:str
    def __deepcopy__(self,memo):return self


@dataclass(frozen=True)
class Motion:
    prepared:Prepared;terrain:object;cancellation:int;until:float;ticket:str|None=None
    points:tuple=();begin:tuple|None=None;lease:object=None;path:tuple=();signature:str=''


def _signature(p):
    return control._sha((id(p.token),id(p.owner),id(p.entry),id(p.relation),p.relation.token,
        id(p.transition),p.transition.payload_sha256,id(p.store),p.store_snapshot,id(p.before_store),
        p.before_state,p.before_scope,p.generation,p.profile,p.nonce,p.origin,p.wire,p.direction,POLICY))


def _motion_signature(g):
    return control._sha((g.prepared.signature,id(g.terrain),g.cancellation,g.until,g.ticket,
        g.points,g.begin,id(g.lease),g.path,POLICY))


def _sealed(p):
    if type(p)is not Prepared or p.seal is not _SEAL or p.signature!=_signature(p):
        raise ValueError('无迹真人击退提案封印改变')


def prepare(owner,e,relation,transition,incoming,original,plan,proposed,facts,event_id):
    profile=relation.source_snapshot.profile
    if (relation.root!=WUJI or profile['id']!=0 or profile.get('_description_semantics_enabled')is not True
        or not selected_knack(profile,18114300)):
        return None
    facts=request_facts(relation,facts)
    from native_career_incoming import Controller,Transition,_SEAL as INCOMING_SEAL,_fingerprint,protect_incoming_dingli
    from native_career_action_owner import ActionsProposal
    if (type(transition)is not Transition or transition.seal is not INCOMING_SEAL
        or transition.payload_sha256!=_fingerprint(transition) or type(transition.effects)is not ActionsProposal
        or type(transition.controller)is not Controller or transition.controller.owner is not owner
        or transition.controller.entry is not e or transition.controller.player_source.relation is not relation
        or not any(s.controller is transition.controller and s.transition is transition for s in incoming.stages)
        or incoming.scope!=transition.scope or incoming.event_id!=event_id or relation.request_token!=event_id
        or original!=transition.controller.attack_quote or original.get('incoming_complete')is not True
        or (original['caster'],original['target'],original['skill_id'])!=(relation.source.actor,e.actor,HIT)
        or len(original['hits'])!=1 or type(original['hits'][0]['hit'])is not bool
        or plan['hits']!=protect_incoming_dingli(original,transition)['hits']
        or tuple(plan['new_hp'])!=incoming.hp_after or tuple(proposed.powers[0])!=incoming.hp_after):
        raise ValueError('无迹真人击退须绑定原受方命中与同一 Store')
    at=original['quoted_at'];context=transition.controller.context
    from native_taibai_player_poxue_effects import suppresses_control_output
    source=relation.source_snapshot
    if (not original['hits'][0]['hit'] or plan['killed'] or plan['duel_defeat'] or incoming.hp_after[0]<=0
        or suppresses_control_output(source.state,source.lease.actor,source.context['scope'],at)
        or control._resisted(e,transition,incoming,at)
        or control.superarmor(e,transition.effects.state,incoming.scope,at)
        or control._array_ward(owner,e,incoming.scope,context['position'],at)):
        return None
    origin=tuple(context['position']);source=relation.source_snapshot.context
    dx,dy=origin[0]-source['position'][0],origin[1]-source['position'][1]
    direction=math.atan2(dy,dx) if math.hypot(dx,dy)>0 else source['original_native_facing_radians']
    if type(direction)not in(int,float) or not math.isfinite(direction):
        raise ValueError('无迹真人击退需要原来源实际朝向')
    p=Prepared(_SEAL,object(),owner,e,relation,transition,proposed,copy.deepcopy(proposed),owner.store.state,
        copy.deepcopy(e.state),e.scope,e.generation,profile_fingerprint(e.profile),owner.c.session_nonce,
        origin,tuple(context['wire_position']),direction,'')
    p=replace(p,signature=_signature(p));validate(p);return p


def validate(p):
    if p is None:return True
    _sealed(p);e=p.entry
    if (p.owner.store.state is not p.before_store or p.store!=p.store_snapshot or e.state!=p.before_state
        or e.scope!=p.before_scope or e.generation!=p.generation or profile_fingerprint(e.profile)!=p.profile
        or p.owner.c.active[0].entry_skills is not e or p.owner.c.session_nonce!=p.nonce):
        raise ValueError('无迹真人击退受方准备态改变')
    return True


def installed(p,*,committed_store):
    if p is None:return False
    _sealed(p);e=p.entry;service=p.owner.c.player_combat;t=p.transition
    receipt=getattr(e,'_career_incoming_receipts',{}).get(t.receipt)
    if (committed_store is not p.store or p.owner.store.state is not p.store or p.store!=p.store_snapshot
        or service is None or service.entry is not e or service.host is not p.owner
        or e.generation!=p.generation or e.scope!=t.scope or profile_fingerprint(e.profile)!=p.profile
        or p.owner.c.active[0].entry_skills is not e or p.owner.c.session_nonce!=p.nonce
        or not receipt or receipt['token']is not t.token or receipt.get('installed')is not True
        or t.effects.token not in getattr(e,'_career_action_installed',{})
        or receipt.get('player_wuji_motion_installed')):
        raise ValueError('无迹真人击退须在准确唯一 Store 与来袭效果安装后安装')
    close(service)
    g=Motion(p,p.owner.terrain,e.cancellation_serial,e.clock()+QUERY_SECONDS)
    service.wuji_motion=replace(g,signature=_motion_signature(g))
    receipt['player_wuji_motion_installed']=p.token
    return True


def close(service):
    g=service.wuji_motion
    if g is None:return
    if g.ticket is not None:g.terrain.cancel_height(g.ticket)
    if g.lease is not None:
        e=service.entry;state=copy.deepcopy(e.state)
        status=state.get('status',{});layers=status.get(control.LAYERS,{})
        if layers.get(SLOT)==g.lease.row:layers.pop(SLOT)
        rows=status.get('career_controls',{})
        if rows.get(str(e.actor))==g.lease.row:
            if layers:rows[str(e.actor)]=copy.deepcopy(max(layers.values(),key=lambda row:row['until']))
            else:rows.pop(str(e.actor))
        e.state=state
        if getattr(e,ATTR,None)is g.lease:delattr(e,ATTR)
    service.wuji_motion=None


def _reject(service,reason):
    service.host.emit('player_wuji_knockback_rejected',source_event=service.wuji_motion.prepared.relation.request_token,
                      reason=reason,policy=POLICY,arrival_verified=False)
    close(service)
    return ()


def _current(service,g):
    p=g.prepared;e=service.entry;owner=service.host;now=e.clock()
    _sealed(p)
    if g.signature!=_motion_signature(g):raise ValueError('无迹真人击退地形任务封印改变')
    if (service.closed or service.entry is not p.entry or owner is not p.owner or owner.terrain is not g.terrain
        or e.scope!=p.transition.scope or e.generation!=p.generation or e.cancellation_serial!=g.cancellation
        or owner.c.active[0].entry_skills is not e or owner.c.session_nonce!=p.nonce
        or profile_fingerprint(e.profile)!=p.profile or not owner.c.scene_ready or not owner.active()
        or owner.store.state.powers[0][0]<=0):
        return None,'receiver_lifetime_changed'
    if owner.mall.actor!=e.actor or owner.map_id!=p.before_scope[1] or owner.scene!=p.before_scope[2]:
        return None,'receiver_scene_changed'
    manager=service.manager.transfers;job=manager.jobs.get(p.relation.request_token)
    if (job is None or job.request.target is not service.tx.binding or not job.target_committed
        or job.status not in('acknowledged','settled') or job.ack is None or not job.ack.accepted):
        return None,'committed_hit_retired'
    manager._check(job)
    from native_player_combat_transfer import TransferRejected
    from native_player_combat_relation import Rejected
    from native_raid_team import TeamRejected
    try:
        manager._live(job.request.source);manager._live(job.request.target)
        relations=service.manager.relations;r=p.relation
        if r.battlefield is None:
            valid=(relations.members.get(r.source.token)==r.duel and relations.members.get(r.target.token)==r.duel)
        else:valid=relations._battlefield(r.source,r.target)==r.battlefield
        if g.lease is None:
            from native_taibai_player_poxue_effects import published_control_suppressed
            if published_control_suppressed(relations,r.source.token,now):return None,'source_control_output_suppressed'
    except (TransferRejected,Rejected,TeamRejected):return None,'combat_lifetime_changed'
    if not valid:return None,'combat_lifetime_changed'
    receipt=getattr(e,'_career_incoming_receipts',{}).get(p.transition.receipt)
    if not receipt or receipt.get('player_wuji_motion_installed')is not p.token:return None,'hit_receipt_retired'
    if g.lease is not None:
        live=control._live_one(e,e.state,e.scope,now,ATTR,SLOT)
        if live is None or live[0]is not g.lease:return None,'knockback_control_cleared'
    sample=owner._sample()
    if sample is None:return None,'fresh_native_position_unavailable'
    origin=tuple(sample['physical_position'])+(sample['position'][3],)
    if origin[3]!=p.origin[3]:return None,'receiver_layer_changed'
    state=e.fresh_state(e.scope)
    if (control._immune_lease(e,state,e.scope,now) or control.superarmor(e,state,e.scope,now)
        or control._array_ward(owner,e,e.scope,origin,now)):
        return None,'latest_control_immunity'
    return sample,''


def poll(service):
    g=service.wuji_motion
    if g is None:return ()
    if service.entry.clock()>=g.until:
        close(service);return ()
    sample,reason=_current(service,g)
    if reason:return _reject(service,reason)
    p=g.prepared;e=service.entry;now=e.clock();owner=service.host
    if g.lease is not None:return ()
    origin=tuple(sample['physical_position'])+(sample['position'][3],)
    if math.dist(origin[:3],(g.begin or p.origin)[:3])>MAX_DRIFT:return _reject(service,'receiver_origin_drifted')
    if service.tx.active is not None:return ()
    if g.ticket is None:
        if g.terrain is None:return _reject(service,'terrain_owner_unavailable')
        key=p.relation.request_token[:24]
        points=tuple(dict(key=f'wuji-push:{key}:{i}',x=round(origin[0]+math.cos(p.direction)*DISTANCE*i/3),
            y=round(origin[1]+math.sin(p.direction)*DISTANCE*i/3),layer=origin[3])for i in range(4))
        ticket=g.terrain.request(e.scope[2],e.actor,e.scope[1],list(points),sample['position'][2])
        if ticket is None:return _reject(service,'terrain_request_unavailable')
        g=replace(g,ticket=ticket,points=points,begin=origin)
        service.wuji_motion=replace(g,signature=_motion_signature(g));return ()
    answer=g.terrain.take(g.ticket)
    if answer is None:return ()
    if math.dist(origin[:3],g.begin[:3])>12:return _reject(service,'receiver_moved_during_ground_query')
    from native_career_counter_motion import grounded_path
    try:path=tuple(grounded_path(owner,e.scope,g.points,sample,answer))
    except ValueError as error:return _reject(service,str(error))
    if len(path)<=1 or path[0]==path[-1]:return _reject(service,'ground_path_empty')
    from native_raid_actor_protocol import build_move
    direction=math.atan2(path[-1][1]-path[0][1],path[-1][0]-path[0][0])
    from native_raid_actor_protocol import build_stop
    packet=build_move(e.actor,path,direction,speed=SPEED)
    duration=math.dist(path[0][:2],path[-1][:2])/SPEED
    base=e.state;state=copy.deepcopy(base);status=state.setdefault('status',{})
    layers=status.setdefault(control.LAYERS,{});status.setdefault('career_controls',{})
    layers[SLOT]=dict(control=SLOT,until=now+duration,source=WUJI,scope=e.scope,generation=id(e),
        source_actor=p.relation.source.actor,source_flow=p.relation.flow,source_event=p.relation.request_token,
        buff_serial=None,cap=p.relation.request_token,native_animation_verified=False,policy=control.POLICY,
        motion_policy=POLICY)
    control._install_layers(e,owner,e.scope,base,state,e.serial,(SLOT,),now,path[0])
    e.cancel('player_knockback')
    g=replace(g,cancellation=e.cancellation_serial,until=now+duration,lease=getattr(e,ATTR),path=path)
    service.wuji_motion=replace(g,signature=_motion_signature(g))
    owner.emit('player_wuji_knockback_issued',source_event=p.relation.request_token,endpoint=path[-1],
               distance_cm=DISTANCE,policy=POLICY,arrival_verified=False)
    return (build_stop(e.actor,path[0],direction),packet)


def movement_request(c,mid,inner):
    if mid not in(4,0xc):return None
    service=c.player_combat
    if service is None or service.wuji_motion is None or service.wuji_motion.lease is None:return None
    with service.manager.registry.lock:
        g=service.wuji_motion
        if service.entry.clock()>=g.until:
            close(service);return None
        _,reason=_current(service,g)
        if reason:
            _reject(service,reason);return None
        if int.from_bytes(inner[16:24],'big')!=service.entry.actor:return []
        clone=copy.copy(c.movement);clone.observe(mid,inner)
        return []
