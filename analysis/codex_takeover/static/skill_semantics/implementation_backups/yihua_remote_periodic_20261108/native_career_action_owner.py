"""One original-owner transaction for common effects and derived hits.

No writer/socket/task,hidden skill grant or fabricated coefficient. Actual
registered targets and original native_shenbing_hit/dungeon quotes only.
Missing coefficient/phase/other-party/revive requests are explicit deferred.
Caller folds private death/reward through its existing owner before Store;
public after_world_state/quotes are returned for that owner's single install.
"""
from dataclasses import dataclass,replace,asdict
from collections import OrderedDict
import copy,hashlib,math,pickle
import native_career_effects as effects
from native_career_state_patch import make,apply,validate_native_instances,_freeze
from native_career_target_registry import bind as bind_registry,selected,validate as validate_target,point
from native_career_mechanic_state import profile_fingerprint
from native_dungeon_damage import player_from_profile,npc_from_content,_resolve,_raw_node,DamageRejected,POLICY
from native_dungeon_packets import build_unit_powers
from npc_terrain import show_committed_damage
from native_career_damage_modifiers import bind as bind_modifiers
from native_shenbing_hit import quote_player
from world_mob_combat import _context,_mob,apply_quote

_SEAL=object();DAMAGE=frozenset(('counter_attack','followup_damage','owned_periodic_damage','soul_damage','owned_after_defense','remote_image_hp_damage'))
class DeferredAction(ValueError):pass
class StaleOwnerPosition(ValueError):pass
def _hash(v):return hashlib.sha256(repr(_freeze(v)).encode('utf8')).hexdigest()
def _profile_stamp(profile):return _hash(dict(identity=profile_fingerprint(profile),fight=profile.get('fight'),branches=profile.get('branches')))
def _view(s):return dict(powers=copy.deepcopy(s.powers),travel=copy.deepcopy(s.travel))
def _number(v,label,lo=0,hi=2**31-1):
    if type(v)not in(int,float)or not math.isfinite(v)or not lo<=v<=hi:raise ValueError('Career action '+label+' unavailable')
    return v
def _receipt(scope,context,action,index,target,generation):
    original=action.get('counter_receipt',action.get('empower_receipt',context['event_id']))
    identity=(scope,original,action.get('source_root',context.get('root')),action.get('kind'),index,target,generation)
    return 'career:'+_hash(identity)
def _sample(owner,context,private):
    sample=owner._sample()
    position=tuple(sample[0])if private and sample else tuple(sample['physical_position'])+(sample['position'][3],)if sample else None
    if position is None or point(context.get('position'))!=point(position):
        raise StaleOwnerPosition('Career action fresh owner position changed')
    return point(position)
def _rng_state(rng):
    if not callable(getattr(rng,'getstate',None))or not callable(getattr(rng,'setstate',None)):raise DeferredAction('Pure cloneable original RNG owner required')
    return rng.getstate()
def _coefficient(controller,action,context,source):
    from native_zhenwu_fusion import coefficient as zhenwu_fusion_coefficient
    fusion=zhenwu_fusion_coefficient(controller,action,context,source)
    if fusion is not None:return fusion
    from native_shaolin_fusion import coefficient as shaolin_fusion_coefficient
    fusion=shaolin_fusion_coefficient(controller,action,context,source)
    if fusion is not None:return fusion
    from native_tianxiang_current_source import coefficient as tianxiang_current_coefficient
    tianxiang=tianxiang_current_coefficient(controller,action,context,source)
    if tianxiang is not None:return tianxiang
    from native_tangmen_followups import coefficient as tangmen_followup_coefficient
    tangmen=tangmen_followup_coefficient(controller,action,context,source)
    if tangmen is not None:return tangmen
    from native_zhenwu_array_damage import coefficient as zhenwu_array_coefficient
    zhenwu_array=zhenwu_array_coefficient(controller,action,context,source)
    if zhenwu_array is not None:return zhenwu_array
    from native_changsheng_shadow_chain import coefficient as cs_shadow_chain_coefficient
    cs_chain=cs_shadow_chain_coefficient(controller,action,context,source)
    if cs_chain is not None:return cs_chain
    from native_yihua_dayin_owner import coefficient as yihua_dayin_coefficient
    dayin=yihua_dayin_coefficient(controller,action,context,source)
    if dayin is not None:return dayin
    from native_shaolin_array_owner import coefficient as shaolin_array_coefficient
    array=shaolin_array_coefficient(controller,action,context,source)
    if array is not None:return array
    from native_wudu_parasite_owner import coefficient as wudu_parasite_coefficient
    parasite=wudu_parasite_coefficient(controller,action,context,source)
    if parasite is not None:return parasite
    from native_career_tianxiang_explosions import coefficient as tx_explosion_coefficient
    tx_explosion=tx_explosion_coefficient(controller,action,context,source)
    if tx_explosion is not None:return tx_explosion
    from native_career_additional_owner import coefficient as additional_coefficient
    additional=additional_coefficient(controller,action,context,source)
    if additional is not None:return additional
    if action.get('kind')=='soul_damage':
        from native_career_wudu_tracking import coefficient
        return coefficient(controller,action,context,source)
    root=action.get('coefficient_from_root',source)
    fallback=False
    if root not in controller.profile.get('skills',()):raise DeferredAction('Coefficient root is not currently learned;no hidden permission')
    leaf=action.get('authorized_leaf')
    if leaf is not None:
        if type(leaf)is not int or not any(p.get('root')==root and p.get('skill')==leaf and p.get('flow')==context.get('flow')
            and p.get('generation')==context.get('generation')and p.get('valid')is True and controller.clock()<=p.get('expires',0)
            for p in controller.issued.values()):raise DeferredAction('Exact leaf lacks current original issued-phase authorization')
    caster_data=player_from_profile(controller.profile,controller.actor,position=context['position']).skill_catalog
    def overlay(sid):
        if root in controller.rows and sid in controller.rows:
            node=_raw_node(controller.stage_row(root,sid))
            prior=caster_data['nodes'].get(str(sid),{})
            if node['has_logic']:node['functions']=copy.deepcopy(prior.get('functions',{}))
            caster_data['nodes'][str(sid)]=node
    overlay(root)
    branch=controller.profile.get('branches',{}).get(root)if leaf is None else None
    chosen=leaf if leaf is not None else branch
    if chosen is not None:overlay(chosen)
    spec=context.get('local_root_fallbacks',{}).get(source,context.get('local_root_fallbacks',{}).get(str(source)))
    if action.get('kind')=='owned_periodic_damage'and action.get('amount')is not None and action.get('coefficient_from_root')is None and type(spec)is not dict:
        raise DeferredAction('Absolute periodic amount has no proved coefficient;explicit learned-root fallback required,not raw HP subtraction')
    leaves,_=_resolve(root,caster_data,chosen,False,accepted_branch=branch is not None)
    if not leaves:
        if type(spec)is not dict or spec.get('policy')!='LOCAL source-root damage fallback':raise DeferredAction('No original single-root coefficient;explicit local learned-root fallback required')
        root=spec.get('root')
        if root not in controller.profile.get('skills',()):raise DeferredAction('Local coefficient fallback must be currently learned')
        leaf=None;overlay(root);leaves,_=_resolve(root,caster_data,None,False);fallback=True
    if len(leaves)!=1:raise DeferredAction('Exact single original damage leaf required;no variant/combo aggregation')
    overlay(leaves[0]['skill_id'])
    if action.get('original_child')is not None and leaf is None and action.get('policy')!='LOCAL source-root damage fallback':
        raise DeferredAction('Original followup child is not authorized;explicit current-root fallback policy required')
    return root,leaf,leaves[0]['skill_id'],fallback,caster_data

@dataclass(frozen=True)
class ActionsProposal:
    seal:object
    token:object
    owner:object
    controller:object
    registry:object
    scope:tuple
    before_state:object
    state:dict
    primitive:object
    before_store:object
    store_patch_base:object
    after_store_state:object
    before_world:object
    after_world_state:object
    targets:tuple
    private_nodes:tuple
    quotes:tuple
    packets:tuple
    unexecuted_deferred:tuple
    applied:tuple
    death_requests:tuple
    power_changes:tuple
    rng_before:object
    rng_after:object
    position:tuple
    generation:int
    profile_sha256:str
    payload_sha256:str
    expected_external_targets:tuple=()
    external_bianfu:tuple=()
    external_bianfu_hashes:tuple=()
    expected_external_world_state:object=None
    external_wudu:tuple=()

def _fingerprint(p):
    # Seal the large detached graphs without expanding every scalar into a
    # sorted repr tuple on every validation. This digest is in-memory only.
    snapshots=(p.before_store,p.store_patch_base,p.after_store_state,p.before_world,
               p.after_world_state,p.expected_external_world_state)
    snapshots_sha=hashlib.sha256(pickle.dumps(snapshots,protocol=5)).hexdigest()
    return _hash(dict(scope=p.scope,before_state=p.before_state,snapshots=snapshots_sha,
        position=p.position,state=p.state,
        private_nodes=p.private_nodes,quotes=p.quotes,packets=tuple(b.hex()for b in p.packets),deferred=p.unexecuted_deferred,
        applied=p.applied,deaths=p.death_requests,powers=p.power_changes,rng_after=p.rng_after,
        expected_external_targets=p.expected_external_targets,external_bianfu_hashes=p.external_bianfu_hashes,
        external_wudu=tuple(v.payload for v in p.external_wudu)))

def _bianfu_fingerprint(b):
    t=b.transition
    transition=None if t is None else dict(owner=id(t.owner),key=t.key,before=asdict(t.before),after=asdict(t.after),kind=t.kind,
        expected=t.expected_powers,changes=t.changes,packets=[x.hex()for x in t.packets],unresolved=t.unresolved,
        remaining=t.damage_remaining,absorbed=t.absorbed,control=t.control,control_source=t.control_source,at=t.at)
    return _hash(dict(controller=id(b.controller),registry_owner=id(b.registry.owner)if b.registry else None,scope=b.scope,key=b.key,
        transition=transition,entry_before=b.entry_before,entry_scope=b.entry_scope_before,generation=b.generation_before,
        serial_before=b.serial_before,serial_after=b.serial_after,state=b.state_after,
        targets=[dict(actor=r.actor,node=id(r.node),before=r.before,after=r.after)for r in b.targets],
        packets=[x.hex()for x in b.packets],powers=b.before_powers,changes=b.changes,intents=b.intents))

def _merge_target(base,left,right):
    """Exact disjoint writes,with only the approved control-cutoff join."""
    patch=make(base,right);special=[op for op in patch.operations if op.path==('next_attack',)]
    if special and 'next_attack'in left and left.get('next_attack')!=base.get('next_attack'):
        old=_number(base.get('next_attack'),'original NPC cutoff',0,2**53)
        a=_number(left['next_attack'],'composed NPC cutoff',old,2**53)
        b=_number(right['next_attack'],'external NPC cutoff',old,2**53)
        out=apply(left,replace(patch,operations=tuple(op for op in patch.operations if op.path!=('next_attack',))))
        out['next_attack']=max(a,b);return out
    # Identical step=None writes are already idempotent. A changed live step
    # or any unrelated conflicting field remains an ordinary write conflict.
    return apply(left,patch)

def _verify_bianfu_target(p,b,row,snapshot,canonical):
    from native_wudu_bianfu import ENTRY as BIANFU_ENTRY
    if row.node is not snapshot.node or row.before!=snapshot.before:raise ValueError('BF/Action original TargetSnapshot differs')
    allowed={'bianfu_control_until','bianfu_control','step','next_attack','bianfu_threat','bianfu_threat_policy'}
    changed={k for k in set(row.before)|set(row.after)if k not in row.before or k not in row.after or row.before[k]!=row.after[k]}
    if not changed<=allowed:raise ValueError('BF target changes outside proved control/threat fields;HP is quote-only')
    expected=copy.deepcopy(row.before)
    for intent in canonical['controls']+canonical['threat']:
        if snapshot.physical[3]!=p.position[3]or math.dist(snapshot.physical[:3],p.position[:3])>intent['radius_cm']:continue
        if 'kind'in intent:
            if expected.get('control_immune')is True or b.transition.at<expected.get('super_armor_until',0):continue
            until=max(expected.get('bianfu_control_until',0),intent['until'])
            control=dict(until=until,kind=intent['kind'],source=BIANFU_ENTRY,
                scope=p.scope,native_animation_verified=False,policy=canonical['policy'])
            expected.update(bianfu_control_until=until,bianfu_control=control)
            if 'step'in expected:expected['step']=None
            if 'next_attack'in expected:expected['next_attack']=max(expected['next_attack'],until)
        else:
            threat=expected.setdefault('bianfu_threat',{});value=threat.get(str(p.controller.actor),1.)
            _number(value,'original BF threat',0,2**53);threat[str(p.controller.actor)]=value*intent['multiplier']
            expected['bianfu_threat_policy']='local-baseline1-when-no-prior-score;retain-only-valid-target'
    if expected!=row.after:raise ValueError('BF target after-state differs from original sealed transition intents')

def precompose_bianfu(p,prepared):
    """BEFORE Store:authorize one exact BF-after target graph and re-seal.

    BF remains its own committed() owner. It must install after the shared
    Store and before this Action proposal. No arbitrary target mutation is
    accepted at install;only the exact approved BF-after state is accepted.
    """
    import native_bianfu_local_bridge as bridge
    from native_bianfu_effects import effects_for_transition
    if p.external_bianfu:raise ValueError('BF target composition already sealed for this action transaction')
    validate(p,cooldowns=p.owner.cooldowns)
    if type(prepared)is not bridge.Prepared or prepared.seal is not bridge._SEAL:raise ValueError('Sealed native BF Prepared required')
    if(prepared.controller is not p.controller or prepared.scope!=p.scope or prepared.registry is None
        or prepared.registry.owner is not p.owner or prepared.registry.controller is not p.controller
        or prepared.registry.scope!=p.scope or prepared.registry.kind!=('private'if p.registry.private else'world')):
        raise ValueError('BF/Action actual owner/controller/scope differs')
    if(prepared.entry_before!=p.before_state or prepared.entry_scope_before!=p.primitive.before_scope
        or prepared.generation_before!=p.generation or prepared.serial_before!=p.primitive.before_serial):
        raise ValueError('BF/Action original controller snapshot differs')
    bridge.validate(prepared,prepared.before_powers)
    canonical=effects_for_transition(prepared.transition)if prepared.transition is not None else prepared.intents
    if prepared.transition is None and prepared.targets:raise ValueError('BF cleanup cannot invent target changes')
    if canonical!=prepared.intents:raise ValueError('BF original transition intents changed')
    targets={t.actor:t for t in p.targets};external=[];final={}
    world=copy.deepcopy(p.after_world_state);private_nodes=dict(copy.deepcopy(p.private_nodes))
    expected_world=copy.deepcopy(p.before_world)
    primitive_changes={patch.target.actor:patch.changes for patch in p.primitive.targets}
    for row in prepared.targets:
        target=targets.setdefault(row.actor,selected(p.registry,row.actor))
        _verify_bianfu_target(p,prepared,row,target,canonical)
        base=target.before
        current=copy.deepcopy(private_nodes.get(row.actor,base)if p.registry.private else world['mobs'][row.actor if row.actor in world['mobs']else str(row.actor)])
        own=copy.deepcopy(base);own.update(copy.deepcopy(primitive_changes.get(row.actor,{})))
        current=_merge_target(base,current,own)
        combined=_merge_target(base,current,row.after);final[row.actor]=combined
        external.append((row.actor,copy.deepcopy(row.before),copy.deepcopy(row.after)))
        if p.registry.private:private_nodes[row.actor]=combined
        else:
            world['mobs'][row.actor if row.actor in world['mobs']else str(row.actor)]=combined
            expected_world['mobs'][row.actor if row.actor in expected_world['mobs']else str(row.actor)]=copy.deepcopy(row.after)
    state=apply(p.state,make(p.before_state,prepared.state_after));validate_native_instances(state,p.controller.actor)
    # FX install must not lower a precomposed longer BF next_attack deadline.
    primitive_targets=tuple(replace(patch,changes={k:copy.deepcopy(final.get(patch.target.actor,{}).get(k,v))for k,v in patch.changes.items()})
        for patch in p.primitive.targets)
    primitive=replace(p.primitive,targets=primitive_targets,payload_sha256='')
    primitive=replace(primitive,payload_sha256=effects._fingerprint(primitive))
    result=replace(p,state=state,primitive=primitive,targets=tuple(targets.values()),private_nodes=tuple(private_nodes.items()),
        after_world_state=world,expected_external_targets=tuple(external),external_bianfu=(prepared,),
        external_bianfu_hashes=(_bianfu_fingerprint(prepared),),expected_external_world_state=expected_world,payload_sha256='')
    return replace(result,payload_sha256=_fingerprint(result))

def prepare_actions(owner,controller,actions,state,context,registry=None,cooldowns=None):
    """Detached proposal. state is the prepared transient controller draft.

    Optional context.store_draft is an existing owner's already prepared Store
    state (e.g.post incoming HP). This adapter never writes it or the Store.
    Context derived_event/career_derived_event forbids every derived child hit.
    """
    if type(actions)not in(list,tuple)or len(actions)>512:raise ValueError('Bounded career actions required')
    if any(type(a)is not dict for a in actions):raise ValueError('Typed career action required')
    if not isinstance(context.get('event_id'),str)or not context['event_id']:raise ValueError('Actual original career event receipt required')
    scope=context.get('scope')
    registry=registry or bind_registry(owner,controller,context)
    if registry.owner is not owner or registry.controller is not controller or registry.scope!=scope:raise ValueError('Action actual target registry binding changed')
    now=_number(context.get('now',controller.clock()),'clock',0,2**53)
    position=_sample(owner,context,registry.private)
    from native_career_image_damage import filter_actions as filter_image_actions
    actions,image_deferred=filter_image_actions(owner,controller,context,actions)
    from native_career_sister_passive import filter_status_actions
    actions,sister_passive_handled=filter_status_actions(owner,controller,actions,state)
    import native_career_wudu_tracking as wudu_tracking
    tracking=wudu_tracking.prepare(owner,controller,actions,state,context)
    if tracking is not None:
        actions=list(tracking.actions)
        context=dict(context,store_draft=tracking.store,_career_wudu_tracking=tracking)
    from native_career_tangmen_channels import route_action as tangmen_action
    actions=[tangmen_action(controller,a,context)for a in actions]
    from native_tianxiang_team_source import route as tianxiang_team_route
    actions=tianxiang_team_route(controller,actions,state,context)
    from native_wanxiang_team_source import route as wanxiang_team_route
    actions=wanxiang_team_route(controller,actions,state,context)
    from native_career_additional_owner import validate_actions as validate_additional
    validate_additional(controller,actions,context)
    from native_shaolin_array_owner import validate_actions as validate_shaolin_array
    validate_shaolin_array(controller,actions,context)
    from native_yihua_dayin_owner import validate_actions as validate_yihua_dayin
    validate_yihua_dayin(controller,actions,context)
    primitive_actions=[a for a in actions if a.get('kind')not in DAMAGE and a.get('kind')not in('heal_target','revive_target')]
    from native_career_sequence_immunity import route as sequence_immunity
    from native_career_combat_closure import phase_actions as combat_phase_actions
    primitive_actions=combat_phase_actions(controller,primitive_actions,state,context)
    state,primitive_actions=sequence_immunity(controller,primitive_actions,state,context)
    primitive=effects.prepare(controller,primitive_actions,state,context,registry=registry,cooldowns=cooldowns,
        allocator_start=context.get('_career_allocator_start'),cooldown_base=context.get('_career_initial_cooldowns'))
    transient=copy.deepcopy(primitive.state);ledger=transient.setdefault('status',{}).setdefault('career_action_receipts',[])
    before_store=copy.deepcopy(owner.store.state);after_store=copy.deepcopy(context.get('store_draft',before_store))
    store_patch_base=copy.deepcopy(after_store)
    if type(after_store)is not type(before_store):raise ValueError('Original Store draft type changed')
    original_world=None if registry.private else copy.deepcopy(owner.state)
    after_world=copy.deepcopy(context.get('world_draft',original_world))
    if not registry.private and _context(after_world)!=_context(owner.state):raise ValueError('Prepared public world scope changed')
    targets={p.target.actor:p.target for p in primitive.targets}
    private_nodes={a:copy.deepcopy(t.before)for a,t in targets.items()}if registry.private else{}
    quotes=[];packets=[];deferred=[dict(a,executed=False)for a in primitive.deferred];applied=list(primitive.applied);deaths=[];powers={}
    rng_before=None;rng_after=None;rng=None
    staged_rng=context.get('_career_original_rng_after')
    if staged_rng is not None:
        if type(staged_rng)is not tuple:raise ValueError('Original primary quote RNG continuation must be a state tuple')
        rng_before=_rng_state(owner.rng);rng=copy.deepcopy(owner.rng)
        try:rng.setstate(staged_rng)
        except (TypeError,ValueError,OverflowError)as exc:raise ValueError('Invalid original primary quote RNG continuation')from exc
        rng_after=rng.getstate()
    clone=copy.copy(controller);clone.state=transient;clone.scope=scope
    hp=after_store.powers.get(0)
    if type(hp)not in(tuple,list)or len(hp)!=2 or hp[0]<=0:heal_alive=False
    else:heal_alive=True
    for index,action in enumerate(actions):
        if type(action)is not dict:raise ValueError('Typed career action required')
        kind=action.get('kind')
        if kind not in DAMAGE and kind not in('heal_target','revive_target'):continue
        source=action.get('source_root',context.get('root'))
        if type(source)is not int or source not in controller.profile.get('skills',()):raise ValueError('Action source must be a currently learned authenticated root')
        if kind=='revive_target':deferred.append(dict(action,reason='separate proved revive source/owner required',executed=False));continue
        if kind=='heal_target':
            target=action.get('target',controller.actor)
            if target in('self','source','EventSource'):target=controller.actor
            if target in('party','team'):
                from native_solo_team import SoloTeam
                from native_raid_team import RaidTeam
                team=getattr(owner.c,'team',None)
                own=type(team)is SoloTeam and team.actor==controller.actor and bool(team.team_id)
                if type(team)is RaidTeam and team.c is owner.c and team.actor==controller.actor:
                    own=bool(team.own_membership()[0])
                if not own:
                    deferred.append(dict(action,reason='actual active current self membership required',executed=False));continue
                target=controller.actor
            if target!=controller.actor:deferred.append(dict(action,reason='other real party members not implemented;no fake member',executed=False));continue
            if not heal_alive:deferred.append(dict(action,reason='heal_target cannot revive HP0',executed=False));continue
            current,maximum=after_store.powers[0]
            if action.get('expected_hp')is not None and tuple(action['expected_hp'])!=(current,maximum):raise ValueError('Heal actual staged HP CAS changed')
            amount=action.get('amount')
            if type(amount)is not int or amount<=0:raise ValueError('Positive quoted self heal amount required')
            receipt=_receipt(scope,context,action,index,target,'player')
            if receipt in ledger:continue
            after_store.powers[0]=(min(maximum,current+amount),maximum);powers[0]=after_store.powers[0];ledger.append(receipt)
            applied.append(dict(kind=kind,target=target,receipt=receipt,amount=after_store.powers[0][0]-current,source_root=source));continue
        if context.get('derived_event')is True or context.get('career_derived_event')is True or action.get('trigger_recursive')is True:
            deferred.append(dict(action,reason='derived-event recursion forbidden',executed=False));continue
        target_id=action.get('target',context.get('target'))
        if target_id in('hit','selected','EventTarget'):target_id=context.get('target')
        target=selected(registry,target_id);targets.setdefault(target.actor,target)
        receipt=_receipt(scope,context,action,index,target.actor,target.generation)
        if receipt in ledger:continue
        if registry.private:
            node=private_nodes.setdefault(target.actor,copy.deepcopy(target.before))
            prior=after_store.travel.get('instance',{}).get('hp',{}).get(str(target.actor))
            if prior is not None:node['hp']=tuple(prior)
        else:node=after_world['mobs'][target.actor if target.actor in after_world['mobs']else str(target.actor)]
        if node['hp'][0]<=0:deferred.append(dict(action,reason='target already killed by preceding quoted action',executed=False));continue
        maximum_range=action.get('maximum_range_cm')
        if maximum_range is not None and(position[3]!=target.physical[3]or math.dist(position[:3],target.physical[:3])>_number(maximum_range,'maximum range',0,10000)):
            deferred.append(dict(action,reason='actual target outside additional action range',executed=False));continue
        shaolin_fusion_bonuses={};yihua_fusion_bonuses={};wanxiang_fusion_bonuses={}
        if kind=='remote_image_hp_damage':
            from native_career_image_transfer import quote as remote_image_quote
            plan=remote_image_quote(owner,controller,action,context,target,node);coef=source;fallback=False
        elif kind=='owned_after_defense':
            from native_career_periodic_owner import quote as periodic_quote
            from native_wudu_blood_area import quote as wudu_blood_quote
            plan=wudu_blood_quote(controller,owner,action,context,target,node)
            if plan is None:plan=periodic_quote(controller,owner,action,context,target,node)
            coef=source;fallback=False
        else:
            try:
                coef,leaf,actual_leaf,fallback,catalog=_coefficient(controller,action,context,source)
                if rng is None:rng_before=_rng_state(owner.rng);rng=copy.deepcopy(owner.rng)
                caster=player_from_profile(controller.profile,controller.actor,hp=after_store.powers[0],dingli=context.get('powers',{}).get(3),position=position)
                caster=replace(caster,skill_catalog=catalog)
                from native_tangmen_followups import caster as tangmen_followup_caster
                caster=tangmen_followup_caster(controller,action,context,caster)
                from native_zhenwu_array_damage import caster as zhenwu_array_caster
                from native_zhenwu_fusion import caster as zhenwu_fusion_caster
                caster=zhenwu_fusion_caster(controller,action,context,caster)
                caster=zhenwu_array_caster(controller,action,context,caster)
                from native_career_tianxiang_explosions import caster as tx_explosion_caster
                caster=tx_explosion_caster(controller,action,context,caster)
                from native_shaolin_array_owner import caster as shaolin_array_caster
                caster=shaolin_array_caster(controller,action,context,caster)
                from native_shaolin_fusion import caster as shaolin_fusion_caster
                caster=shaolin_fusion_caster(controller,action,context,caster)
                from native_yihua_dayin_owner import caster as yihua_dayin_caster
                caster=yihua_dayin_caster(controller,action,context,caster)
                from native_changsheng_shadow_chain import caster as cs_shadow_chain_caster
                caster=cs_shadow_chain_caster(controller,action,context,caster)
                caster=effects.modify_combatant(clone,caster)
                npc=(npc_from_content(node['row'],target.actor,hp=node['hp'],dingli=node['dingli'],position=target.physical)if registry.private
                     else _mob(node,_context(after_world),generation=target.generation,service_actor_ids=registry.service_ids))
                npc=effects.modify_combatant(clone,npc)
                values=dict(damage_multiplier=_number(action.get('multiplier',1),'derived multiplier',0,1000),
                    dingli_damage_multiplier=_number(action.get('determination_multiplier',1),'derived Dingli multiplier',0,1000))
                from native_wudu_fusion import soul_bonus as jihun_soul_bonus
                jihun_until=jihun_soul_bonus(controller,state,context)if kind=='soul_damage'else None
                if jihun_until is not None:values['damage_multiplier']*=1.25
                from native_shaolin_fusion import damage_values as shaolin_fusion_damage
                values,shaolin_fusion_bonuses=shaolin_fusion_damage(owner,controller,action,state,context,values)
                from native_shendao_fusion import eagle_damage as tianya_eagle_damage
                values=tianya_eagle_damage(controller,action,context,values)
                from native_yihua_fusion import derived_values as yihua_fusion_damage
                values,yihua_fusion_bonuses=yihua_fusion_damage(owner,controller,state,dict(context,now=now,position=position),target,values)
                from native_career_target_conditions import amplify as target_condition_damage
                values=target_condition_damage(controller,target.actor,values,registry=registry)
                from native_career_internal_injury import derived_modifiers as injury_modifiers
                values=injury_modifiers(clone,context,values)
                from native_career_combat_closure import additional_modifiers as combat_additional_modifiers
                values=combat_additional_modifiers(controller,action,context,values)
                from native_tangmen_followups import damage_values as tangmen_damage_values
                values=tangmen_damage_values(controller,action,context,values)
                from native_tianxiang_current_source import damage_values as tianxiang_current_values
                values=tianxiang_current_values(controller,action,context,values)
                from native_wanxiang_original_core_knacks import derived_modifiers as original_wanxiang_derived
                values=original_wanxiang_derived(controller,context,values)
                from native_wanxiang_fusion import derived as moqian_derived
                values,wanxiang_fusion_bonuses=moqian_derived(controller,state,now,values)
                modifiers=bind_modifiers(values,actor=controller.actor,target=target.actor,root=coef,skill=actual_leaf,scope=scope,
                    flow=context.get('flow'),generation=context.get('generation'),phase='career_derived:'+receipt)
                qctx=dict(context,target=target.actor,target_powers={0:tuple(node['hp'])},derived_event=True,career_derived_event=True)
                # quote_player uses owner.rng only through explicit rng kwargs.
                # Drinking quote_hit internally reads owner.rng,so bind a shallow
                # original owner view with the cloned RNG as well.
                quote_owner=copy.copy(owner);quote_owner.rng=rng
                plan=quote_player(quote_owner,coef,caster,npc,root=coef,resolved_spell=leaf,context=qctx,policy=POLICY,rng=rng,
                    aggregate_combo=False,now=now,career_modifiers=modifiers)
                if plan.get('non_damaging')is True:raise DeferredAction('Original root has no usable coefficients')
            except (DamageRejected,DeferredAction)as exc:
                deferred.append(dict(action,reason=str(exc),executed=False));continue
        plan=copy.deepcopy(plan);plan.update(derived_event=True,trigger_recursive=False,source_career_root=source,coefficient_from_root=coef,
            coefficient_policy=action.get('coefficient_policy')or(__import__('native_career_periodic_owner').POLICY if kind=='owned_after_defense'else'current original description KNIFE4/.216;LOCAL3800cm source mark envelope'if kind=='soul_damage'else'explicit LOCAL learned-root fallback'if fallback or action.get('policy')=='LOCAL source-root damage fallback'else'original existing learned root/exact issued leaf'))
        if kind=='soul_damage'and jihun_until is not None:plan['jihun_slayer_until']=jihun_until
        plan.update(shaolin_fusion_bonuses)
        plan.update(yihua_fusion_bonuses)
        plan.update(wanxiang_fusion_bonuses)
        from native_shendao_fusion import eagle_metadata
        plan.update(eagle_metadata(controller,action))
        from native_career_tianxiang_explosions import metadata as tx_explosion_metadata
        plan.update(tx_explosion_metadata(action))
        from native_shaolin_array_owner import metadata as shaolin_array_metadata
        plan.update(shaolin_array_metadata(action))
        from native_shaolin_fusion import MARK as SHAOLIN_FUSION_MARK
        if SHAOLIN_FUSION_MARK in action:plan[SHAOLIN_FUSION_MARK]=action[SHAOLIN_FUSION_MARK]
        from native_yihua_dayin_owner import metadata as yihua_dayin_metadata
        plan.update(yihua_dayin_metadata(action))
        from native_changsheng_shadow_chain import metadata as cs_shadow_chain_metadata
        plan.update(cs_shadow_chain_metadata(action))
        quote=dict(context=_context(after_world)if not registry.private else dict(owner=controller.actor,map_id=scope[1],scene=scope[2]),
            receipt=receipt,target=target.actor,generation=target.generation,template_id=node.get('template_id'),
            expected_position=target.physical,damage_plan=plan,death_token=f'{scope[2]}:{target.actor}:{target.generation}'if plan['killed']else None,
            resources_consumed=False,rewards=None,derived_event=True)
        if registry.private:
            ctx=after_store.travel.get('instance')
            if not ctx or(ctx['map_id'],ctx['id'])!=(scope[1],scope[3]):raise ValueError('Actual private Store instance changed')
            prior=ctx['hp'].get(str(target.actor))
            if prior is not None and tuple(prior)!=tuple(plan['expected_hp']):raise ValueError('Private staged target HP CAS changed')
            if prior is None and plan['expected_hp'][0]!=plan['expected_hp'][1]:raise ValueError('Missing nonfull private saved HP')
            if receipt in ctx['casts']:raise ValueError('Private derived receipt already committed')
            ctx['hp'][str(target.actor)]=list(plan['new_hp']);ctx['casts']=(ctx['casts']+[receipt])[-256:]
            node.update(hp=tuple(plan['new_hp']),dingli=tuple(plan['new_dingli']),aggro=True)
        else:
            if kind=='remote_image_hp_damage':
                from native_career_image_transfer import apply_world as remote_image_world
                after_world,_=remote_image_world(after_world,quote)
            else:after_world,_=apply_quote(after_world,quote)
        ledger.append(receipt);quotes.append(quote);applied.append(dict(kind=kind,target=target.actor,receipt=receipt,derived_event=True,source_root=source))
        packets.append(build_unit_powers(target.actor,hp=plan['new_hp'],dingli=plan['new_dingli']))
        if plan['killed']:deaths.append(dict(receipt=receipt,target=target.actor,generation=target.generation,private=registry.private,quote=quote,requires_existing_death_owner=True))
    transient['status']['career_action_receipts']=ledger[-512:]
    if powers:packets.append(build_unit_powers(controller.actor,powers=powers))
    if rng is not None:rng_after=rng.getstate()
    validate_native_instances(transient,controller.actor)
    p=ActionsProposal(_SEAL,object(),owner,controller,registry,scope,copy.deepcopy(controller.state),transient,primitive,before_store,store_patch_base,after_store,
        original_world,after_world,tuple(targets.values()),tuple((a,n)for a,n in private_nodes.items()),tuple(quotes),tuple(packets),tuple(deferred),
        tuple(applied),tuple(deaths),tuple(sorted(powers.items())),rng_before,rng_after,position,controller.generation,_profile_stamp(controller.profile),'')
    if tracking is not None:
        powers.update(tracking.changes);applied.extend(tracking.handled)
        p=replace(p,power_changes=tuple(sorted(powers.items())),applied=tuple(applied),external_wudu=(tracking,))
    if image_deferred:p=replace(p,unexecuted_deferred=(*p.unexecuted_deferred,*image_deferred))
    if sister_passive_handled:p=replace(p,applied=(*p.applied,*sister_passive_handled))
    return replace(p,payload_sha256=_fingerprint(p))

def _check(p,*,merge=False,after_store=False):
    if type(p)is not ActionsProposal or p.seal is not _SEAL:raise ValueError('Sealed career action proposal required')
    e=p.controller
    if p.token in getattr(e,'_career_action_installed',{}):raise ValueError('Career action already installed')
    if e.generation!=p.generation or _profile_stamp(e.profile)!=p.profile_sha256:raise ValueError('Career action source generation/profile changed')
    if e.scope!=p.primitive.before_scope and not(merge and p.primitive.before_scope is None and e.scope==p.scope):raise ValueError('Career action transient scope changed')
    if _fingerprint(p)!=p.payload_sha256:raise ValueError('Career action proposal payload changed')
    if len(p.external_bianfu)!=len(p.external_bianfu_hashes)or any(_bianfu_fingerprint(b)!=h for b,h in zip(p.external_bianfu,p.external_bianfu_hashes)):
        raise ValueError('Approved BF source proposal changed')
    if not merge and e.state!=p.before_state:raise ValueError('Career action transient source changed')
    if p.rng_before is not None and _rng_state(p.owner.rng)!=p.rng_before:raise ValueError('Career action original RNG changed')
    if not after_store and vars(p.owner.store.state)!=vars(p.before_store):raise ValueError('Career action original Store changed')
    if not after_store and p.before_world is not None and p.owner.state!=p.before_world:raise ValueError('Career action public world changed')
    from native_career_wudu_tracking import validate as validate_tracking
    for tracking in p.external_wudu:validate_tracking(tracking,after_store=after_store)
    if not after_store:
        from native_career_image_transfer import incoming as remote_image_incoming
        for q in p.quotes:
            row=q['damage_plan'].get('remote_image_request')
            if row is not None and row not in remote_image_incoming(p.owner,e):raise ValueError('Remote image request changed before original HP Store')
        from native_tianxiang_team_source import validate_proposal as validate_tianxiang_team
        validate_tianxiang_team(p)
        from native_wanxiang_team_source import validate_proposal as validate_wanxiang_team
        validate_wanxiang_team(p)
        from native_zhenwu_array_damage import validate_proposal as validate_zhenwu_array
        validate_zhenwu_array(p)
        from native_zhenwu_fusion import validate_proposal as validate_zhenwu_fusion
        validate_zhenwu_fusion(p)
        from native_career_periodic_owner import validate_proposal as validate_periodic
        validate_periodic(p)
        from native_wudu_fusion import validate_derived as validate_jihun_derived
        validate_jihun_derived(p)
        from native_shaolin_array_owner import validate_proposal as validate_shaolin_array_proposal
        validate_shaolin_array_proposal(p)
        from native_shaolin_fusion import validate_proposal as validate_shaolin_fusion_proposal
        validate_shaolin_fusion_proposal(p)
        from native_shendao_fusion import validate_proposal as validate_tianya_proposal
        validate_tianya_proposal(p)
        from native_yihua_dayin_owner import validate_proposal as validate_yihua_dayin_proposal
        validate_yihua_dayin_proposal(p)
        from native_yihua_fusion import validate_derived as validate_yihua_fusion_derived
        validate_yihua_fusion_derived(p)
        from native_xueyi_autonomous import validate_proposal as validate_sister_autonomous
        validate_sister_autonomous(p)
        from native_wanxiang_fusion import validate_proposal as validate_moqian
        validate_moqian(p)
    return True
def validate(p,*,cooldowns=None):
    _check(p);effects.validate(p.primitive,cooldowns=cooldowns)
    for t in p.targets:validate_target(t)
    if p.external_bianfu:
        import native_bianfu_local_bridge as bridge
        for b in p.external_bianfu:bridge.validate(b,b.before_powers)
    _sample(p.owner,dict(position=p.position),p.registry.private)
    return True
def merge_state(p,current_state):
    _check(p,merge=True,after_store=True)
    result=apply(current_state,make(p.before_state,p.state));validate_native_instances(result,p.controller.actor);return result
def merge_store_state(p,current_store):
    """Compose touched HP/travel with another disjoint owner Store draft."""
    _check(p,merge=True,after_store=True);view=apply(_view(current_store),make(_view(p.store_patch_base),_view(p.after_store_state)))
    result=copy.deepcopy(current_store);result.powers=view['powers'];result.travel=view['travel'];return result
@dataclass(frozen=True)
class OwnerRngDraft:
    seal:object
    token:object
    rng:object
def staged_owner_rng(p):
    """Let existing death/reward owner quote after derived hits,still pure."""
    _check(p)
    rng=copy.deepcopy(p.owner.rng);rng.setstate(p.rng_after if p.rng_after is not None else _rng_state(p.owner.rng))
    return OwnerRngDraft(_SEAL,p.token,rng)
def with_owner_rng(p,draft):
    """Re-seal staged original-owner reward RNG;no new roll/reward writer."""
    _check(p)
    if type(draft)is not OwnerRngDraft or draft.seal is not _SEAL or draft.token is not p.token:raise ValueError('Original action-bound owner RNG draft required')
    result=replace(p,rng_before=p.rng_before if p.rng_before is not None else _rng_state(p.owner.rng),rng_after=_rng_state(draft.rng),payload_sha256='')
    return replace(result,payload_sha256=_fingerprint(result))
def _validate_store_content(p,draft,death_owner_prepared):
    if type(draft)is not type(p.before_store):raise ValueError('Original action Store draft type changed')
    if apply(_view(draft),make(_view(p.store_patch_base),_view(p.after_store_state)))!=_view(draft):raise ValueError('Career action exact touched Store state not committed/prepared')
    required={d['receipt']for d in p.death_requests if d['private']}
    if not required<=set(death_owner_prepared):raise ValueError('Private death/reward must be prepared by existing owner before Store')
    dead=set((draft.travel.get('instance')or{}).get('dead',()))
    if any(d['private']and d['target']not in dead for d in p.death_requests):raise ValueError('Original private death journal target not committed/prepared')
    for tracking in p.external_wudu:
        if tracking.context['private']and any(receipt not in draft.travel['instance']['casts']for _,_,receipt in tracking.soul_receipts):
            raise ValueError('Actual Tracking consume receipt missing from same Store')
    return True
def validate_store_draft(p,draft,*,death_owner_prepared=()):
    """Mandatory pre-write final Store/death-content check,no writer."""
    _check(p,merge=True)
    return _validate_store_content(p,draft,death_owner_prepared)
def install_after_store(p,*,cooldowns=None,merge=True,committed_store=None,death_owner_prepared=()):
    """No writer. Returns packets/world/quotes for original owner's installation."""
    _check(p,merge=merge,after_store=True)
    if committed_store is not None and committed_store is not p.owner.store.state:raise ValueError('Actual current original Store state required after successful commit')
    committed_store=p.owner.store.state
    # Final defense repeats the mandatory pre-Store content check. Existing
    # owner rewards may add fields,but cannot overwrite this action's HP.
    _validate_store_content(p,committed_store,death_owner_prepared)
    world=copy.deepcopy(p.after_world_state);nodes=({a:copy.deepcopy(n)for a,n in p.private_nodes}if p.registry.private else world['mobs'])
    approved={actor:after for actor,before,after in p.expected_external_targets}
    for b in p.external_bianfu:
        if b.key not in getattr(p.controller,'_bianfu_local_applied',{}):raise ValueError('Approved same-transaction BF must install before Action owner')
    if p.external_bianfu and not p.registry.private and p.owner.state!=p.expected_external_world_state:
        raise ValueError('Public graph differs from exact approved external BF world state')
    # Preflight all target identity before primitive can change any controller.
    for t in p.targets:
        live=selected(p.registry,t.actor)
        expected=approved.get(t.actor,t.before)
        if live.node is not t.node or live.generation!=t.generation or live.before!=expected:raise ValueError('Post-Store actual target graph differs from exact approved external state')
    merged=merge_state(p,p.controller.state)if merge else copy.deepcopy(p.state)
    primitive=p.primitive
    if(p.external_bianfu and primitive.before_serial!=p.controller.serial
       and primitive.after_serial!=primitive.before_serial):
        # Only the exact same-Store BF auxiliary allocator may already have
        # advanced here. Its sealed proposal/receipt was checked above;the
        # career primitive continues after that allocator without a second
        # allocation or relaxing ordinary effects' serial CAS.
        expected=max(b.serial_after for b in p.external_bianfu)
        if(p.controller.serial!=expected or primitive.after_serial<expected
           or any(b.serial_before!=primitive.before_serial for b in p.external_bianfu)):
            raise ValueError('Same-Store BF allocator continuation changed')
        primitive=replace(primitive,before_serial=expected)
    if merge and primitive.before_scope is None and p.controller.scope==p.scope:
        # The enclosing authenticated first-event proposal may already have
        # installed this same scope after the shared Store. Permit only the
        # initial None -> exact bound scope adoption,never foreign scopes.
        primitive=replace(primitive,before_scope=p.scope)
    primitive_packets=effects.install(primitive,cooldowns=cooldowns,target_nodes=nodes,merge_state=True)
    p.controller.state=merged
    if p.registry.private:
        for target in nodes:
            node=nodes[target]
            live=next(t for t in p.targets if t.actor==target).node
            before=approved.get(target,next(t for t in p.targets if t.actor==target).before)
            # Install only explicit precomposed changes. Never restore the old
            # pre-BF step,next_attack,threat or unchanged HP from a full copy.
            installed=apply(live,make(before,node))
            for key in set(live)-set(installed):live.pop(key,None)
            for key,value in installed.items():
                if key not in live or live[key]!=value:live[key]=copy.deepcopy(value)
    if p.rng_after is not None:p.owner.rng.setstate(p.rng_after)
    receipts=getattr(p.controller,'_career_action_installed',None)
    if receipts is None:receipts=OrderedDict();p.controller._career_action_installed=receipts
    receipts[p.token]=True
    while len(receipts)>512:receipts.popitem(last=False)
    from native_career_wudu_tracking import installed as install_tracking
    tracking_packets=[]
    for tracking in p.external_wudu:tracking_packets.extend(install_tracking(tracking,committed_store=committed_store,action=p))
    if p.quotes:show_committed_damage(p.owner.terrain,p.scope,(q['damage_plan'] for q in p.quotes))
    return dict(packets=tuple(primitive_packets)+p.packets+tuple(tracking_packets),after_world_state=world,quotes=copy.deepcopy(p.quotes),
        death_requests=copy.deepcopy(p.death_requests),power_changes=dict(p.power_changes),unexecuted_deferred=copy.deepcopy(p.unexecuted_deferred))
