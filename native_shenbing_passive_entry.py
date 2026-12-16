"""Owned Entry/Store bridge for conditional Shenbing passives.

No durable write, network send, input injection or extra resource debit lives
here. Both existing public/private Entry authorities prepare after combining
their original costs, validate just before THEIR single Store commit, then
install after success. This bridge never promotes a hidden/unlearned root.
"""
from dataclasses import dataclass
import copy,hashlib,json,math,secrets,time
from native_shenbing_passives import (PassiveRejected,resources,effects,new_ledger,
    quote_after_cast,_scope,_pool)
from native_shenbing_combat_runtime import (ROSE_SCHEMA,runtime_part,replace_part,
    validate_runtime)
from native_dungeon_packets import build_unit_powers
from native_buff_protocol import build_buff_remove
from shenbing_state import validate_progress

POLICY='offline-shenbing-passive-entry-v1'

def _key(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)
def _progress(value):validate_progress(value);return _key(value)
def _time(value):
    if type(value)not in(int,float)or not math.isfinite(value)or not 0<=value<=2**53:
        raise PassiveRejected('invalid_passive_entry_clock')
    return float(value)
def _identity(proposal):
    return _key({k:proposal.get(k)for k in('spell','flow','generation','scope','costs','expected_powers','_ordinary_acceptance')})

@dataclass(frozen=True)
class AcceptedRoot:
    owner:object
    key:tuple
    cast:dict
    packet:bytes
    identity:str

def _accepted_root(owner,key,cast,packet):
    """Actual owner cast table AND actual Skills-issued root visual required."""
    from static.world_mobs.world_mob_packets import accepted_identity
    if type(key)is not tuple or len(key)!=2 or getattr(owner,'casts',{}).get(key)is not cast:
        raise PassiveRejected('ordinary_passive_cast_not_owned')
    if cast.get('charged')or cast.get('charge_failed')or cast.get('hit'):raise PassiveRejected('ordinary_passive_cast_not_chargeable')
    skills=owner.c.active[0];info=accepted_identity(packet)
    if(info['caster']!=owner.mall.actor or info['request_flow']!=key[1]or info['skill_id']!=key[0]
       or packet not in getattr(skills,'seen',{}).get(key,())):
        raise PassiveRejected('ordinary_passive_root_not_issued')
    if key[0]not in owner.c.profile.get('skills',()):raise PassiveRejected('ordinary_passive_root_not_learned')
    if not owner.active():raise PassiveRejected('ordinary_passive_owner_inactive')
    identity=_key(dict(key=key,serial=cast.get('serial'),created=cast.get('created'),
        instance=cast.get('instance'),scene=cast.get('scene'),generation=cast.get('generation')))
    return AcceptedRoot(owner,key,cast,packet,identity)

def project_black_state(controller,state,scope,progress):
    """Detached fresh-state overlay BEFORE original Entry.check/CostExtra.

    Exactly one original1199068-group marker at the current God12 rank; zero
    at rank0. This logical owner marker has no invented native icon/packet.
    Return(remapped_state,removal_packets). Repeated projection is idempotent.
    Caller retains all other groups and their original state/version/serials.
    """
    scope=_scope(scope)
    if controller.actor!=scope[0]:raise PassiveRejected('black_marker_foreign_actor')
    spec=effects(progress);out=copy.deepcopy(state);packets=[]
    marker=spec['concentrate_marker_buff'];known={r['buff_id']for r in resources()['black']['native_marker_by_level'].values()}
    if type(out)is not dict or type(out.get('buffs'))is not dict:raise PassiveRejected('black_marker_entry_state')
    rows=out['buffs'].setdefault(str(controller.actor),{})
    for key,row in list(rows.items()):
        if row.get('id')in known or row.get('group')==1199068:
            if(row.get('id')==marker and row.get('shenbing_policy')==POLICY and row.get('until')==float('inf')
               and row.get('group')==1199068 and row.get('categories_complete')is True
               and row.get('layers')==1 and row.get('source')==controller.actor):
                continue
            if row.get('native'):packets.append(build_buff_remove(controller.actor,row['id'],row['serial']))
            del rows[key]
    if marker is not None and str(marker)not in rows:
        rows[str(marker)]=dict(id=marker,group=1199068,category=0,categories=[0,0,0,0],effective_categories=[0,0,0,0],
            definition_captured=True,extra_categories_captured=False,native=False,serial=0,
            until=float('inf'),source=controller.actor,layers=1,shenbing_policy=POLICY,
            categories_complete=True,category_policy='offline-god12-logical-marker-has-no-extra-categories',
            lifetime_policy='offline-owned-god12-scene-marker')
    if not rows:out['buffs'].pop(str(controller.actor),None)
    return out,tuple(packets)

@dataclass(frozen=True)
class Prepared:
    policy:str
    controller_id:int
    store_id:int
    scope:tuple
    identity:str
    controller_generation:int
    expected_progress:str
    expected_runtime:dict
    expected_hp:tuple
    next_rose:dict
    after_state:object
    changes:dict
    packets:tuple
    receipt:str
    quote:dict
    requires_store:bool=True
    ordinary:object=None

class PassiveEntry:
    def __init__(self,controller,store,*,session_nonce=None,wall_clock=time.time):
        if controller.actor!=getattr(store,'actor',None):raise PassiveRejected('passive_entry_store_actor')
        nonce=secrets.token_hex(16)if session_nonce is None else session_nonce
        if type(nonce)is not str or not 1<=len(nonce)<=128:raise PassiveRejected('passive_entry_session_nonce')
        if not callable(wall_clock):raise PassiveRejected('passive_entry_wall_clock')
        self.controller=controller;self.store=store;self.actor=controller.actor;self.nonce=nonce;self.wall_clock=wall_clock
        self._last_installed=runtime_part(store.state.shenbing_runtime,'rose',actor=self.actor).get('last_cast_serial',0)

    def black_state(self,state,scope):
        return project_black_state(self.controller,state,scope,self.store.state.shenbing)

    def prepare(self,proposal,context,proposed,changes,*,epoch_now=None,_ordinary_proof=None):
        """Clone caller's cost/HP proposal and add Rose runtime+HP atomically.

        Call after originalCostExtra+MP have composed into proposed/changes,
        before packet encoding/Store._commit. None means no Rose transition.
        Even full-HP or ICD-blocked accepted drinking needs requires_store:
        it records a serial/receipt,preventing retries from healing later.
        """
        e=self.controller;source=self.store.state;root=proposal.get('spell')
        drink={r['skill_id']for r in resources()['drinking_roots']}
        if root not in drink:return None
        if not effects(source.shenbing)['heal']:return None
        if(_ordinary_proof is None and not e.handles(root))or root not in e.profile.get('skills',()):raise PassiveRejected('passive_entry_root_not_learned')
        scope=_scope(context['scope'])
        if scope[0]!=self.actor or tuple(proposal.get('scope',()))!=scope:raise PassiveRejected('passive_entry_scope')
        if type(proposal.get('generation'))is not int or proposal['generation']!=e.generation+1:
            raise PassiveRejected('passive_entry_generation')
        if type(proposal.get('flow'))is not int or not 0<=proposal['flow']<=65535:raise PassiveRejected('passive_entry_flow')
        hp=_pool(source.powers[0])
        if tuple(context['powers'].get(0,()))!=hp or tuple(proposal['expected_powers'].get(0,()))!=hp:
            raise PassiveRejected('passive_entry_hp_changed')
        base_hp=_pool(proposed.powers[0]);changed=copy.deepcopy(changes)
        if 0 in changed and tuple(changed[0])!=base_hp:raise PassiveRejected('passive_entry_proposed_hp_mismatch')
        if 0 not in changed and base_hp!=hp:raise PassiveRejected('passive_entry_unquoted_hp_change')
        before=validate_runtime(source.shenbing_runtime,actor=self.actor)
        old=runtime_part(before,'rose',actor=self.actor)
        now=_time(e.clock());epoch=_time(self.wall_clock()if epoch_now is None else epoch_now)
        receipt=hashlib.sha256(_key((self.nonce,scope,root,proposal['flow'],proposal['generation'],proposal.get('_ordinary_acceptance'))).encode()).hexdigest()
        if receipt in old.get('events',[]):raise PassiveRejected('duplicate_passive_entry_receipt')
        serial=old.get('last_cast_serial',0)+1
        if serial>=2**63:raise PassiveRejected('passive_entry_serial_exhausted')
        ledger=new_ledger(scope);ledger.update(version=old.get('version',0),last_cast_serial=serial-1,
            rose_ready_at=now+max(0,old.get('ready_at',0)-epoch))
        from native_dungeon_healing import received
        owner=getattr(e,'_dungeon_control_owner',None)
        quote=quote_after_cast(source.shenbing,ledger,scope=scope,cast_serial=serial,root_skill=root,
            learned_skills=e.profile['skills'],hp=base_hp,now=now,received_heal=lambda amount:received(owner,amount))
        after=dict(schema=ROSE_SCHEMA,actor=self.actor,version=old.get('version',0)+1,
            last_cast_serial=serial,ready_at=epoch+quote['ledger']['rose_ready_at']-now if quote['triggered']else old.get('ready_at',0),
            events=[*old.get('events',[]),receipt][-128:])
        result=copy.deepcopy(proposed)
        # Preserve a QLS proposal already folded into this same Store write.
        result.shenbing_runtime=replace_part(result.shenbing_runtime,'rose',after,actor=self.actor,expected=old)
        result.powers[0]=tuple(quote['new_hp'])
        if quote['new_hp']!=base_hp:changed[0]=tuple(quote['new_hp'])
        packets=(build_unit_powers(self.actor,powers={0:tuple(quote['new_hp'])}),)if quote['new_hp']!=base_hp else()
        return Prepared(POLICY,id(e),id(self.store),scope,_identity(proposal),e.generation,
            _progress(source.shenbing),before,hp,after,result,changed,packets,receipt,quote,True,_ordinary_proof)

    def prepare_accepted_root(self,owner,key,cast,packet,context,proposed,changes,*,epoch_now=None):
        """Same Store transition for the nine ordinary non-Entry roots.

        Invoke inside actual owner accepted-root charge path,with its exact
        issued root15F packet. A request/child/flow match alone is insufficient.
        The returned synthetic proposal is only an internal CAS identity; it
        never authorizes Entry.handles or adds a learned skill.
        """
        if key[0]not in{r['skill_id']for r in resources()['drinking_roots']}or not effects(self.store.state.shenbing)['heal']:
            return None,None
        if getattr(owner,'store',None)is not self.store or owner.c.active[0].entry_skills is not self.controller:
            raise PassiveRejected('ordinary_passive_foreign_store_controller')
        proof=_accepted_root(owner,key,cast,packet)
        proposal=dict(spell=key[0],flow=key[1],generation=self.controller.generation+1,
            scope=context['scope'],costs=copy.deepcopy(changes),expected_powers=copy.deepcopy(context['powers']),
            _ordinary_acceptance=proof.identity)
        plan=self.prepare(proposal,context,proposed,changes,epoch_now=epoch_now,_ordinary_proof=proof)
        return plan,proposal

    def validate_before_store(self,plan,proposal,context):
        if type(plan)is not Prepared or plan.policy!=POLICY:raise PassiveRejected('passive_entry_transition')
        e=self.controller;source=self.store.state
        if plan.controller_id!=id(e)or plan.store_id!=id(self.store)or e.actor!=self.actor:raise PassiveRejected('passive_entry_foreign_owner')
        if e.generation!=plan.controller_generation or _identity(proposal)!=plan.identity:raise PassiveRejected('passive_entry_proposal_changed')
        if _scope(context['scope'])!=plan.scope:raise PassiveRejected('passive_entry_scope_changed')
        if plan.ordinary is not None:
            proof=plan.ordinary;fresh=_accepted_root(proof.owner,proof.key,proof.cast,proof.packet)
            if fresh.identity!=proof.identity:raise PassiveRejected('ordinary_passive_cast_changed')
        if(plan.ordinary is None and not e.handles(proposal['spell']))or proposal['spell']not in e.profile.get('skills',()):raise PassiveRejected('passive_entry_root_not_learned')
        if _progress(source.shenbing)!=plan.expected_progress:raise PassiveRejected('passive_entry_progress_changed')
        if validate_runtime(source.shenbing_runtime,actor=self.actor)!=plan.expected_runtime:raise PassiveRejected('passive_entry_runtime_changed')
        if _pool(source.powers[0])!=plan.expected_hp or tuple(context['powers'].get(0,()))!=plan.expected_hp:
            raise PassiveRejected('passive_entry_hp_changed')
        if runtime_part(plan.after_state.shenbing_runtime,'rose',actor=self.actor)!=plan.next_rose:
            raise PassiveRejected('passive_entry_runtime_proposal_changed')
        if _progress(plan.after_state.shenbing)!=plan.expected_progress:raise PassiveRejected('passive_entry_progress_proposal_changed')
        if tuple(plan.after_state.powers[0])!=tuple(plan.quote['new_hp']):raise PassiveRejected('passive_entry_hp_proposal_changed')
        if 0 in plan.changes and tuple(plan.changes[0])!=tuple(plan.quote['new_hp']):raise PassiveRejected('passive_entry_power_feedback_changed')
        return True

    def committed(self,plan):
        """Install AFTER success,before Entry.handle_entry advances generation.

        Never writes the Store. Repeated calls reject rather than emit a second
        heal receipt. Existing owner may update all effect powers using changes;
        this also updates HP alone for standalone authorities without a bucket.
        """
        if type(plan)is not Prepared or plan.store_id!=id(self.store)or plan.controller_id!=id(self.controller):
            raise PassiveRejected('passive_entry_foreign_owner')
        if plan.next_rose['last_cast_serial']<=self._last_installed:raise PassiveRejected('passive_entry_already_installed')
        if runtime_part(self.store.state.shenbing_runtime,'rose',actor=self.actor)!=plan.next_rose:
            raise PassiveRejected('passive_entry_store_commit_required')
        if tuple(self.store.state.powers[0])!=tuple(plan.quote['new_hp']):raise PassiveRejected('passive_entry_store_hp_commit_required')
        self._last_installed=plan.next_rose['last_cast_serial']
        effect=getattr(self.controller,'effect',None)
        if effect is not None and 0 in plan.changes:effect.powers[0]=tuple(plan.changes[0])
        self.controller.emit('shenbing_rose_entry_committed',actor=self.actor,spell=plan.quote['root_skill'],
            heal=plan.quote['heal'],ready_at=plan.next_rose['ready_at'],cast_serial=self._last_installed,
            receipt=plan.receipt,policy=POLICY)
        return plan.packets

def bind(controller,store,*,session_nonce=None,wall_clock=time.time):
    old=getattr(controller,'shenbing_passive_entry',None)
    if type(old)is PassiveEntry and old.store is store and old.actor==controller.actor:return old
    bridge=PassiveEntry(controller,store,session_nonce=session_nonce,wall_clock=wall_clock)
    controller.shenbing_passive_entry=bridge
    return bridge

def prepare(controller,proposal,context,store,proposed,changes,*,epoch_now=None):
    return bind(controller,store).prepare(proposal,context,proposed,changes,epoch_now=epoch_now)
def prepare_accepted_root(owner,key,cast,packet,context,proposed,changes,*,epoch_now=None):
    controller=owner.c.active[0].entry_skills
    return bind(controller,owner.store).prepare_accepted_root(owner,key,cast,packet,context,proposed,changes,epoch_now=epoch_now)
def validate_before_store(controller,plan,proposal,context):
    return controller.shenbing_passive_entry.validate_before_store(plan,proposal,context)if plan is not None else True
def committed(controller,plan):
    return controller.shenbing_passive_entry.committed(plan)if plan is not None else()
