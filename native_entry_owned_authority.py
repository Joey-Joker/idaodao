"""Synchronous lease for an already preflighted identity-owned public cast.

No owner discovery by target, permanent rebinding, process access or IO. The
Coordinator supplies the owner selected by its existing identity route. Only
this request's snapshot/commit can dispatch to that owner's exact registry.
Issued child phases retain their existing normal feedback routing afterward.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import copy,hashlib,threading
from skill_protocol import decode_cast_request
from world_mob_combat import request_target,WorldCombatRejected

NOT_OWNED=object()
_MISSING=object()
_SEAL=object()
_ATTRIBUTE='_entry_request_world'

class OwnedEntryRejected(ValueError):pass

@dataclass
class _Lease:
    seal:object
    coordinator:object
    owner:object
    combat:object
    mall:object
    store:object
    skills:object
    cast:dict
    request:dict
    digest:str
    actor:int
    scene:str
    map_id:int
    target:int
    serial:int
    career:int
    thread:int
    committed:bool=False
    valid:bool=True

def _validate_lease(lease,*,allow_committed=False):
    if type(lease)is not _Lease or lease.seal is not _SEAL or not lease.valid:
        raise OwnedEntryRejected('owned_entry_invalid_request_lease')
    c=lease.coordinator;o=lease.owner;w=lease.combat;key=(lease.request['spell_id'],lease.request['request_flow'])
    if threading.get_ident()!=lease.thread:raise OwnedEntryRejected('owned_entry_wrong_socket_thread')
    if (getattr(c,_ATTRIBUTE,None)is not lease or getattr(o,'c',None)is not c or
        getattr(o,'combat',None)is not w or getattr(w,'c',None)is not c or getattr(w,'owner',None)is not o or
        getattr(getattr(o,'h',None),'mall',None)is not lease.mall):
        raise OwnedEntryRejected('owned_entry_owner_changed')
    if (len(getattr(c,'active',()))<3 or c.active[0]is not lease.skills or c.active[2]is not lease.mall or lease.mall.store is not lease.store or
        getattr(lease.skills,'actor',None)!=lease.actor or lease.mall.actor!=lease.actor or
        c.profile.get('id')!=lease.career or lease.skills.profile.get('id')!=lease.career or
        c.role.get('actor_id')!=lease.actor or c.role.get('career')!=lease.career):
        raise OwnedEntryRejected('owned_entry_actor_or_store_changed')
    if (getattr(c,'scene_ready',False)is not True or c.npcs.scene!=lease.scene or
        c.travel.location.get('map_id')!=lease.map_id or w.scene!=lease.scene or w.map_id!=lease.map_id or
        lease.store.state.travel.get('instance')is not None or getattr(c,'instance_id',0)!=0 or not w.active()):
        raise OwnedEntryRejected('owned_entry_public_scope_changed')
    if lease.store.state.powers[0][0]<=0:raise OwnedEntryRejected('owned_entry_player_dead')
    if (w.casts.get(key)is not lease.cast or lease.cast.get('serial')!=lease.serial or
        lease.cast.get('request')!=lease.request or lease.cast.get('hit')is not False or
        getattr(o,'cast_requests',{}).get(key)!=lease.digest):
        raise OwnedEntryRejected('owned_entry_preflight_changed')
    if lease.cast.get('charged')is not False and not(allow_committed and lease.committed):
        raise OwnedEntryRejected('owned_entry_already_committed')
    if lease.target:
        mob=w.state.get('mobs',{}).get(lease.target)
        if (not isinstance(mob,dict)or mob.get('actor')!=lease.target or lease.target not in w.visible or
            lease.target in c.npcs.by_actor or mob.get('service')is not False or mob.get('enemy')is not True or
            mob.get('visible')is not True or mob.get('alive')is not True or not mob.get('hp',(0,))[0]>0 or
            mob.get('generation')!=lease.cast.get('generation')or mob.get('scene')!=lease.scene or mob.get('map_id')!=lease.map_id):
            raise OwnedEntryRejected('owned_entry_target_generation_changed')
    return lease

def _validate(lease,*,allow_committed=False):
    try:return _validate_lease(lease,allow_committed=allow_committed)
    except OwnedEntryRejected:raise
    except (AttributeError,IndexError,KeyError,TypeError)as error:
        raise OwnedEntryRejected('owned_entry_incomplete_owner_context')from error

@contextmanager
def owned_entry_request(coordinator,owner,inner):
    """After owned.preflight returned None, bracket only Skills.handle_request.

    Validation failure raises OwnedEntryRejected; the Coordinator must translate
    it to an ordinary cast failure, rather than disconnect the whole session.
    """
    old=getattr(coordinator,_ATTRIBUTE,_MISSING)
    if old is not _MISSING and old is not None:raise OwnedEntryRejected('owned_entry_nested_request')
    if type(inner)is not bytes or len(inner)<28 or int.from_bytes(inner[4:8],'big')!=0x172:
        raise OwnedEntryRejected('owned_entry_expected_cast_request')
    try:
        req=decode_cast_request(inner);mall=coordinator.active[2];actor=mall.actor
        if int.from_bytes(inner[16:24],'big')!=actor:raise OwnedEntryRejected('owned_entry_foreign_request')
        w=getattr(owner,'combat',None)
        if w is None:raise OwnedEntryRejected('owned_entry_missing_owned_registry')
        key=(req['spell_id'],req['request_flow']);cast=w.casts.get(key)
        if type(cast)is not dict:raise OwnedEntryRejected('owned_entry_missing_preflight')
        try:target=request_target(req)
        except WorldCombatRejected:
            from native_career_bianfu_request import owns_canonical_recast
            if not owns_canonical_recast(w,inner,req):raise
            target=0 # An existing owned self-shield cancellation has no hostile aim.
        lease=_Lease(_SEAL,coordinator,owner,w,mall,mall.store,coordinator.active[0],cast,req,
            hashlib.sha256(inner).hexdigest(),actor,coordinator.npcs.scene,coordinator.travel.location['map_id'],
            target,cast.get('serial'),coordinator.profile['id'],threading.get_ident())
    except OwnedEntryRejected:raise
    except (ValueError,AttributeError,IndexError,KeyError,TypeError)as error:
        raise OwnedEntryRejected('owned_entry_invalid_preflight_context')from error
    setattr(coordinator,_ATTRIBUTE,lease)
    try:
        _validate(lease)
        yield lease
    finally:
        lease.valid=False
        if old is _MISSING:
            if hasattr(coordinator,_ATTRIBUTE):delattr(coordinator,_ATTRIBUTE)
        else:setattr(coordinator,_ATTRIBUTE,old)

def dispatch_owned_entry_authority(coordinator,action,proposal):
    """Return NOT_OWNED only when no lease exists; invalid leases fail closed."""
    lease=getattr(coordinator,_ATTRIBUTE,None)
    if lease is None:return NOT_OWNED
    if action not in('snapshot','commit')or type(proposal)is not dict:
        raise OwnedEntryRejected('owned_entry_invalid_authority_action')
    observe=action=='snapshot'and proposal.get('observe_only')is True
    _validate(lease,allow_committed=observe)
    # Read-only selected-skill guards need the exact preflighted cast to
    # retain its locked target. Keep flow0 for existing geometry observers.
    allowed_flows=(0,lease.request['request_flow'])if observe else(lease.request['request_flow'],)
    if (proposal.get('spell')!=lease.request['spell_id']or
        proposal.get('flow')not in allowed_flows or
        proposal.get('target',0)not in(0,lease.target)):
        raise OwnedEntryRejected('owned_entry_authority_request_mismatch')
    if action=='commit':
        if lease.committed:raise OwnedEntryRejected('owned_entry_duplicate_commit')
        if proposal.get('scope')!=(lease.actor,lease.map_id,lease.scene,0):
            raise OwnedEntryRejected('owned_entry_commit_scope_mismatch')
    from native_entry_world import authority
    result=authority(lease.combat,action,proposal)
    if action=='commit':lease.committed=True
    return result


@contextmanager
def owned_entry_atomic_rollback(coordinator):
    """Join the identity owner's existing atomic transaction on failure only.

    WorldMob owns its own HP/cast/CD checkpoint and Store commit. A basic
    phase or a learned Wudu Chuanfeng hit can additionally change Entry's
    ledger before that outer commit fails. Generic/landing hits can initialize
    that ledger from None without an issued Entry phase. This context keeps
    those pure transient values retryable; it never writes a Store or grants a
    phase. A replaced active controller, role, effect or movement is not undone.
    Monotonic Entry.serial is intentionally absent from the checkpoint.
    """
    checkpoint=None
    try:
        active=coordinator.active
        skills=active[0];entry=skills.entry_skills;mall=active[2]
        actor=mall.actor;role=coordinator.role;career=coordinator.profile['id']
        if (entry is not None and entry.actor==actor and skills.actor==actor
            and role.get('actor_id')==actor and role.get('career')==career
            and entry.profile['id']==career):
            now=entry.clock()
            valid=any(type(phase)is dict and phase.get('valid')is True
                and phase.get('generation')==entry.generation and not phase.get('done')
                and phase.get('kind')in('open','default')
                and entry.data['entries'].get(phase.get('root'),{}).get('basic_attack')is True
                and now<=phase.get('expires',float('inf'))for phase in entry.issued.values())
            chuanfeng=entry.profile.get('id')==5 and 17130801 in entry.profile.get('skills',())
            if valid or chuanfeng:
                # One deepcopy preserves state/pending.plan.state aliases.
                fields=('state','pending','issued','seen','generation','scope','last_result')
                ledger=copy.deepcopy({name:getattr(entry,name)for name in fields})
                effect=active[1].bag.effect_handler
                effect_powers=copy.deepcopy(effect.powers)if getattr(effect,'actor_id',None)==actor and entry.effect is effect else None
                movement=getattr(coordinator,'movement',None)
                position=copy.deepcopy(movement.position)if movement is not None and getattr(movement,'actor',None)==actor else _MISSING
                checkpoint=(skills,entry,mall,mall.store,actor,role,career,ledger,effect,effect_powers,movement,position)
    except (AttributeError,IndexError,KeyError,TypeError):
        # Unrelated/partial identity contexts have no Entry basic ledger to join.
        checkpoint=None
    try:
        yield
    except Exception:
        if checkpoint is not None:
            skills,entry,mall,store,actor,role,career,ledger,effect,powers,movement,position=checkpoint
            current=getattr(coordinator,'active',())
            same=(len(current)>=3 and current[0]is skills and current[2]is mall
                and getattr(skills,'entry_skills',None)is entry and getattr(skills,'actor',None)==actor
                and getattr(entry,'actor',None)==actor and getattr(mall,'actor',None)==actor and mall.store is store
                and getattr(coordinator,'role',None)is role and role.get('actor_id')==actor
                and role.get('career')==career and type(getattr(coordinator,'profile',None))is dict
                and coordinator.profile.get('id')==career and type(getattr(entry,'profile',None))is dict
                and entry.profile.get('id')==career)
            if same:
                for name,value in ledger.items():setattr(entry,name,value)
                current_effect=getattr(getattr(current[1],'bag',None),'effect_handler',None)
                if (powers is not None and current_effect is effect and entry.effect is effect
                    and getattr(effect,'actor_id',None)==actor):
                    effect.powers=copy.deepcopy(powers)
                if (position is not _MISSING and getattr(coordinator,'movement',None)is movement
                    and getattr(movement,'actor',None)==actor):
                    movement.position=copy.deepcopy(position)
        raise
