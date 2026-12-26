"""Socket-owner bridge for source-bound KongQueLing phases.

No Store writer, damage quote, root replay, background thread or client attach.
The existing public/private Entry accept transaction remains the only writer.
Prepare returns a detached candidate; committed installs it after that writer.
"""
import copy,math
import native_shenbing_active as active
import native_shenbing_active_motion as landing
from native_skill_cooldowns import build_skill_cooldown

MAX_JOBS=8
MAX_IO_RETRIES=3
RETRY_SECONDS=.25
_SEAL=object()


def controller(owner):
    current=getattr(owner.c,'active',())
    return getattr(current[0],'entry_skills',None)if current else None


def _public(owner):
    # These are the two real owner classes, not a duck-typed client claim.
    from native_world_mob_runtime import WorldMobRuntime
    from native_dungeon_runtime import DungeonRuntime
    if isinstance(owner,WorldMobRuntime):return True
    if isinstance(owner,DungeonRuntime):return False
    raise ValueError('shenbing_entry_socket_owner_required')


def _jobs(owner):
    if not hasattr(owner,'_shenbing_active_dispatch'):owner._shenbing_active_dispatch={}
    return owner._shenbing_active_dispatch


def _key(phase):return phase['generation'],phase['root'],phase['flow']


def _emit(owner,event,**values):
    try:owner.emit(event,**values)
    except OSError:pass


def _cast(owner,e,phase):
    cast=owner.casts.get((phase['root'],phase['flow']))
    if(not cast or not cast.get('charged')or cast.get('entry_controller')!=id(e)or
        cast.get('entry_generation')!=phase['generation']):raise ValueError('shenbing_phase_cast_authority')
    if cast.get('_shenbing_active_charged'):
        if _generation(owner,cast)!=cast['_shenbing_active_target_generation']:
            raise ValueError('shenbing_cast_target_generation_changed')
        if not _public(owner)and owner.boss is not cast['_shenbing_active_target_object']:
            raise ValueError('shenbing_private_cast_target_replaced')
    return cast


def _generation(owner,cast):
    if _public(owner):return cast['generation']
    boss=owner.boss
    if boss is None:raise ValueError('shenbing_private_target_missing')
    # Boss identity is runtime-only and replaced by reset/respawn. Never RID alone.
    return id(boss)


def _snapshot(owner,e,phase):
    cast=_cast(owner,e,phase);request=dict(spell=phase['root'],flow=phase['flow'],target=cast['entry_scope']['boss']or 0)
    if _public(owner):
        from native_entry_world import snapshot
        context=snapshot(owner,request)
        actual=dict(actor=e.actor,map_id=owner.map_id,scene=owner.scene,instance=0,boss=context['target'],generation=cast['generation'])
    else:
        from native_entry_runtime import _snapshot as snapshot
        context=snapshot(owner,request)
        actual=dict(actor=e.actor,map_id=context['scope'][1],scene=context['scope'][2],instance=context['scope'][3],boss=context['target'])
    if actual!=cast['entry_scope']:raise ValueError('shenbing_actual_phase_scope_changed')
    return context,_generation(owner,cast)


def _drop(owner,key,reason):
    record=_jobs(owner).pop(key,None)
    if record:
        e=controller(owner)
        if e is record['owner']and e.generation==key[0]:e.cancel('shenbing_'+str(reason)[:80])
        _emit(owner,'shenbing_active_cancelled',root=key[1],flow=key[2],reason=str(reason)[:128],policy=landing.POLICY)


def _defer(record,packet,phase):
    record['deferred'][phase['ordinal']]=(packet,phase)


def _result(owner,e,phase,packet,context,kind,candidate=None):
    # The opaque seal is process-local and never supplied by a packet/JSON.
    return dict(pending=False,packet=packet,issued_motion=False,air_seconds=0.,
        shenbing_context=context,shenbing_active_dispatch=True,
        decision=dict(seal=_SEAL,owner=owner,controller=e,phase=phase,kind=kind,
                      key=_key(phase),candidate=candidate,at=owner.clock()))


def prepare(owner,packet,phase,context):
    """At native_entry_motion.prepare entry, after original actual scope CAS.

    None means this is not our source-owned phase. A rejected owned phase is
    cancelled and stays pending, so the original writer cannot emit/hit it.
    """
    if phase.get('root')not in active.ROOTS.values()or phase.get('kind')!='default':return None
    e=controller(owner);key=_key(phase)
    try:
        if e is None or e.authorize(packet)is not phase or phase.get('done'):raise ValueError('shenbing_phase_not_authorized')
        cast=_cast(owner,e,phase)
        actual,generation=_snapshot(owner,e,phase)
        if tuple(actual['scope'])!=tuple(context['scope'])or actual['target']!=context['target']:
            raise ValueError('shenbing_supplied_context_changed')
        routed=active.phase_context(e,phase,context)
        if not phase.get('shenbing_active'):raise ValueError('shenbing_original_phase_route_missing')
        row=e.stage_row(phase['root'],phase['skill'])
        reason=e.range_reason(phase['root'],row,routed)
        if reason:raise ValueError(reason)
        e.check(row,e.fresh_state(context['scope']),routed)
        meta=phase['shenbing_active'];route=meta['route']
        if route=='ground'or meta['target_mode']=='self':
            return _result(owner,e,phase,packet,routed,'plain')
        records=_jobs(owner);record=records.get(key)
        if phase['skill']==landing.MOTION_SKILL:
            if record is None:
                if len(records)>=MAX_JOBS:raise ValueError('shenbing_landing_job_bound')
                native=landing.native_record(owner.terrain,context['scope'])
                job=landing.begin(phase,context,native,target_generation=generation,now=owner.clock(),policy=landing.load_policy())
                ticket=owner.terrain.request(context['scope'][2],e.actor,context['scope'][1],[job['point']],native['sample']['position'][2])
                if ticket is None:raise ValueError('shenbing_native_ground_query_unavailable')
                direction=cast['request']['caster_direction']
                if type(direction)not in(int,float)or not math.isfinite(direction):raise ValueError('shenbing_direction_invalid')
                record=dict(owner=e,job=job,ticket=ticket,answer=None,direction=direction,deferred={},retry_at=0.,io_failures=0,
                            anchor_packet=packet,anchor_phase=phase)
                records[key]=record
            if record['owner']is not e:raise ValueError('shenbing_landing_controller_changed')
            _defer(record,packet,phase)
            if record['answer']is None:record['answer']=owner.terrain.take(record['ticket'])
            native=landing.native_record(owner.terrain,context['scope'])
            # Validate freshness/timeout even while a native terrain answer waits.
            landing._validate(record['job'],context,native,generation,owner.clock())
            if record['answer']is None:return dict(pending=True,shenbing_active_dispatch=True)
            candidate=landing.resolve(record['job'],context,native,record['answer'],target_generation=generation,now=owner.clock())
            visual=landing.build_packet(candidate,packet,record['direction'])
            return _result(owner,e,phase,visual,routed,'motion',candidate)
        # Every other air stage must be the canonical final damage leaf.
        calls=active.material()['routers'][str(phase['root'])]['routes']['air']
        if phase['skill']!=calls[-1]['skill']:raise ValueError('shenbing_unknown_air_phase')
        if(record is None or record['owner']is not e or
            e.authorize(record['anchor_packet'])is not record['anchor_phase']):raise ValueError('shenbing_final_without_owned_motion')
        _defer(record,packet,phase)
        native=landing.native_record(owner.terrain,context['scope'])
        if record['job']['state']=='need_ground':
            landing._validate(record['job'],context,native,generation,owner.clock())
            return dict(pending=True,shenbing_active_dispatch=True)
        candidate=landing.observe(record['job'],context,native,target_generation=generation,now=owner.clock())
        if not landing.permits_final_damage(candidate,context,native,target_generation=generation,now=owner.clock()):
            return dict(pending=True,shenbing_active_dispatch=True)
        return _result(owner,e,phase,packet,routed,'final',candidate)
    except (ValueError,OSError)as error:
        _drop(owner,key,str(error))
        if e is not None and e.generation==phase.get('generation'):e.cancel('shenbing_phase_rejected')
        _emit(owner,'shenbing_active_rejected',root=phase['root'],skill=phase.get('skill'),reason=str(error)[:128])
        return dict(pending=True,shenbing_active_dispatch=True)


def committed(owner,phase,result,*,accepted=True):
    """Call after the real writer succeeds, with its reason-is-None outcome.

    This callback performs no failing IO. Store failure must bypass it. A
    motion committed too late is discarded; it never grants a damage token.
    """
    if not result or not result.get('shenbing_active_dispatch')or result.get('pending'):return False
    decision=result.get('decision',{});e=controller(owner)
    if(decision.get('seal')is not _SEAL or decision.get('owner')is not owner or
        decision.get('controller')is not e or decision.get('phase')is not phase):raise ValueError('shenbing_foreign_commit_decision')
    if decision.get('used'):return True
    decision['used']=True;key=decision['key'];record=_jobs(owner).get(key)
    if not accepted:
        _drop(owner,key,'original_phase_rejected');return True
    if not phase.get('done'):raise ValueError('shenbing_commit_before_original_phase_receipt')
    kind=decision['kind']
    if kind=='plain':return True
    if record is None or record['owner']is not e:return True
    if kind=='motion':
        try:record['job']=landing.issued(decision['candidate'],now=owner.clock())
        except ValueError as error:_drop(owner,key,str(error));return True
        record['deferred'].pop(phase['ordinal'],None)
        _emit(owner,'shenbing_active_motion_issued',root=phase['root'],flow=phase['flow'],policy=landing.POLICY,native_position_verified=False)
    elif kind=='final':
        _jobs(owner).pop(key,None)
        _emit(owner,'shenbing_active_landed_phase_committed',root=phase['root'],flow=phase['flow'],policy=landing.POLICY,native_position_verified=True)
    return True


def poll(owner):
    """Retry owned original phase packets through owner.accepted, never root172.

    Both DungeonRuntime and WorldMobRuntime already call entry_motion.poll.
    No new loop, client target, damage arithmetic or Store path is added.
    """
    packets=[];e=controller(owner)
    for key,record in list(_jobs(owner).items()):
        if(record['owner']is not e or e is None or e.generation!=key[0]or
            e.authorize(record['anchor_packet'])is not record['anchor_phase']):
            _drop(owner,key,'controller_replaced');continue
        phase=record['job']['phase']
        try:
            context,generation=_snapshot(owner,e,phase)
            landing._validate(record['job'],context,landing.native_record(owner.terrain,context['scope']),generation,owner.clock())
        except ValueError as error:_drop(owner,key,str(error));continue
        if owner.clock()<record['retry_at']:continue
        for ordinal,(packet,issued)in sorted(list(record['deferred'].items())):
            if _jobs(owner).get(key)is not record:break
            if e.authorize(packet)is not issued or issued.get('done'):
                if issued.get('done'):record['deferred'].pop(ordinal,None);continue
                _drop(owner,key,'phase_expired_or_revoked');break
            try:packets.extend(owner.accepted([packet]))
            except OSError as error:
                record['io_failures']+=1;record['retry_at']=owner.clock()+RETRY_SECONDS
                _emit(owner,'shenbing_active_phase_io_retry',root=key[1],flow=key[2],error=str(error)[:128])
                if record['io_failures']>=MAX_IO_RETRIES:_drop(owner,key,'phase_commit_retry_bound')
                break
    return packets


def charge_prepare(owner,proposal,context):
    """Pre-Store hook in the actual private/public authority, not its router."""
    root=proposal['spell']
    if root not in active.ROOTS.values():return None
    e=controller(owner)
    if root not in active.entry_resources(e.profile)['entries']:raise ValueError('shenbing_root_not_currently_owned')
    binding=active.cooldown(root);now=owner.clock()
    groups={g['id']:int(g['duration_ms'])for g in binding['groups']if g['duration_ms']>0}
    if any(now<owner.cooldowns.get(('shenbing-active-group',group),0)for group in groups):raise ValueError('cooldown')
    peacock=getattr(owner.c,'shenbing_ground',None)
    cd_ms=binding['native_cd_ms']
    if peacock is not None:
        if now<peacock.cooldowns.get(e.actor,0):raise ValueError('cooldown')
        if peacock.pending and peacock.pending['scope']==tuple(context['scope']):
            raise ValueError('peacock_ground_target_pending')
        plan=peacock._rank()
        if plan.target_root!=root:raise ValueError('peacock_target_rank_mismatch')
        cd_ms=peacock.effective_cooldown_ms(plan)
        cooldown_packet=peacock.cooldown_update(plan,cd_ms,total=cd_ms if cd_ms>0 else plan.cooldown)
        if 120 in groups:
            if cd_ms>0:groups[120]=cd_ms
            else:groups.pop(120,None)
    else:cooldown_packet=build_skill_cooldown(binding,total_ms=binding['native_cd_ms'])
    fresh=active.before_plan(e,root,context,air_motion_supported=True)['shenbing_active_route']
    planned=proposal.get('shenbing_active')
    if(not planned or any(planned.get(k)!=fresh[k]for k in('root','name','calls','source','policy'))):
        raise ValueError('shenbing_actual_root_branch_changed_before_charge')
    cast=owner.casts.get((root,proposal['flow']))
    if _public(owner)and cast is None:raise ValueError('shenbing_public_preflight_required')
    return dict(seal=_SEAL,owner=owner,controller=e,root=root,flow=proposal['flow'],generation=proposal['generation'],
        scope=tuple(context['scope']),at=now,groups=groups,binding=binding,cd_ms=cd_ms,
        target_generation=_generation(owner,cast),target_object=None if _public(owner)else owner.boss,
        packet=cooldown_packet,peacock=peacock,used=False)


def charge_committed(owner,proposal,token,packets):
    """Only after original root cost writer succeeds; single existing CD ledger."""
    if token is None:return packets
    e=controller(owner)
    if(token.get('seal')is not _SEAL or token.get('owner')is not owner or token.get('controller')is not e or
        (proposal['spell'],proposal['flow'],proposal['generation'])!=(token['root'],token['flow'],token['generation'])):
        raise ValueError('shenbing_foreign_root_commit')
    if token['used']:return packets
    cast=_cast(owner,e,dict(root=token['root'],flow=token['flow'],generation=token['generation']))
    if cast.get('_shenbing_active_charged'):raise ValueError('shenbing_root_cost_already_committed')
    token['used']=True;cast['_shenbing_active_charged']=True
    cast['_shenbing_active_target_generation']=token['target_generation']
    # Retain the old object so Python cannot recycle its id after respawn.
    cast['_shenbing_active_target_object']=token['target_object']
    for group,duration in token['groups'].items():owner.cooldowns[('shenbing-active-group',group)]=token['at']+duration/1000
    binding=token['binding'];cd_ms=token['cd_ms']
    if cd_ms>0:
        owner.cooldowns[binding['cd_id']]=token['at']+cd_ms/1000
        if token['peacock'] is not None:
            token['peacock'].cooldowns[e.actor]=owner.cooldowns[binding['cd_id']]
    else:
        owner.cooldowns.pop(binding['cd_id'],None)
        owner.cooldowns.pop(('shenbing-active-group',120),None)
        if token['peacock'] is not None:
            token['peacock'].cooldowns.pop(e.actor,None)
    if token['peacock'] is None:
        active_bindings=getattr(owner,'active_cd_bindings',None)
        if active_bindings is not None:active_bindings[binding['cd_id']]=copy.deepcopy(binding)
    elif cd_ms!=binding['native_cd_ms']:
        stale=build_skill_cooldown(binding,total_ms=binding['native_cd_ms'])
        packets=[p for p in packets if p!=stale]
    if token['packet']not in packets:packets=[*packets,token['packet']]
    return packets
