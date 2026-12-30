"""Actual original Feique landing batch/whiff, one enclosing owner Store.

The original landing sphere and its cast-generation locks supply targets for
child 17104301. Wuqu adds knockup on a successful landing hit.
Private expired landing is a LOCAL completed empty second stage only while
the original source/scene remain alive. Scene/death cleanup never refunds.
"""
from dataclasses import dataclass,replace
import copy
from native_career_dedicated_bridge import enabled,_effect
from native_career_cast_bridge import _hash
from native_career_mechanic_dispatch import Builder
from native_career_mechanic_facts import augment
from native_career_mechanic_state import profile_fingerprint
from native_career_phase_bridge import Phase,_SEAL as PHASE_SEAL,resolved_hit,finish,installed as install_phase
from native_career_damage_modifiers import bind as bind_math
from native_dungeon_packets import append_damage_feedback,build_unit_powers,build_unit_dead
from native_dungeon_damage import catalog_from_profile,damage_row
from native_zhenwu_dungeon import signature
from native_career_action_read import now as action_now
from world_mob_combat import quote_selected_cast,apply_batch_quote,_context
import native_career_action_owner as actions

ROOT=17104001;CHILD=17104301;_SEAL=object()
POLICY='offline-current-description-actual-feique-landing-v1'

def _paid(cast,wudu,key):
    recorded=cast.get('dedicated_paid_costs')
    if recorded is not None:return dict(recorded)
    old=wudu.last_result or{}
    change=old.get('power_change')
    if(old.get('accepted')is True and(old.get('spell'),old.get('flow'))==key
       and type(change)in(tuple,list)and len(change)==3):return {9:change[0]-change[2]}
    return {}

def public_source(owner,e,key,cast,packet,job):
    if not enabled(e,ROOT):return False
    if(key[0]!=ROOT or owner.casts.get(key)is not cast or not cast.get('charged')
       or owner.landings.get(cast['serial'])is not job or job['key']!=key
       or owner._landing_invalid(job)is not None or owner.clock()<job['due']
       or signature(packet)!=(CHILD,e.actor,key[1],0x101)):
        raise ValueError('Actual original public Feique landing job required')
    return True

def _phase(owner,e,ctx,skill,key,builder,rng,*,target_count,paid,ordinal=1):
    facts=augment(owner,e,ctx,root=ROOT,flow=key[1],generation=e.generation,ordinal=ordinal,phase=skill,
        event_id=f'feique-landing:{key[1]}:{e.generation}:{ctx.get("target")or 0}')
    facts.update(phase_role='landing',actual_skill_id=CHILD,target_count=target_count,
        target_count_origin='confirmed original landing hits reconciled with the same original RNG',paid_costs=paid,damage_source='owner')
    if builder is None:builder=Builder(e.profile,e.fresh_state(ctx['scope']),facts)
    before=builder.add('before_damage',**facts)if facts.get('target')else None
    values=dict(before.modifiers)if before else{}
    modifier=bind_math(values,actor=e.actor,target=facts['target'],root=ROOT,skill=CHILD,scope=ctx['scope'],
        flow=key[1],generation=e.generation,phase='dedicated-public-landing')if facts.get('target')else None
    quoted=copy.copy(owner);quoted.rng=rng
    return Phase(PHASE_SEAL,owner,e,dict(root=ROOT,flow=key[1],generation=e.generation,ordinal=ordinal,skill=CHILD,kind='dedicated'),
        e.scope,copy.deepcopy(e.state),e.generation,e.serial,profile_fingerprint(e.profile),builder,facts,rng,quoted,modifier,None,(),CHILD)

@dataclass(frozen=True)
class Landing:
    seal:object;owner:object;entry:object;key:tuple;cast:object;job:object;packet:bytes
    context:dict;selection:object;commit:object;feedback:tuple;quotes:tuple;private:bool;payload:str
    @property
    def store(self):return self.commit.store
    def __deepcopy__(self,memo):return self

def _fingerprint(p):
    return _hash(dict(key=p.key,context=p.context,selection=p.selection,action=p.commit.action.payload_sha256,
        feedback=[x.hex()for x in p.feedback],quotes=list(p.quotes),private=p.private))

def prepare_public(owner,key,cast,packet,sample,job):
    e=owner.c.active[0].entry_skills
    if not enabled(e,ROOT):return None
    public_source(owner,e,key,cast,packet,job)
    from native_entry_world import snapshot
    # The original shape owns all actual candidates; stale UI selection must
    # not narrow that set or make an empty surrounding cast acquire a target.
    ctx=snapshot(owner,dict(spell=0,flow=0,target=0,observe_only=True))
    from world_mob_targeting import resolve_targets
    caster=owner._caster(sample)
    chosen=resolve_targets(owner.state,caster,cast['request'],owner.state['mobs'],accepted_spell=CHILD,
        phase='landing',self_buffs={171041},service_actor_ids=owner.c.npcs.by_actor,generation_map=cast['generation_map'])
    caster=replace(caster,learned_skills=tuple(set(caster.learned_skills)|{CHILD}))
    catalog=catalog_from_profile(e.profile)
    source_rng=copy.deepcopy(owner.rng);count=len(chosen['targets'])
    paid=_paid(cast,owner._advanced(),key)
    for attempt in range(3):
        rng=copy.deepcopy(source_rng);builder=None;p=None;quotes=[];damages=[];tail=[]
        for target in chosen['targets']:
            facts=dict(ctx,target=target['actor'])
            p=_phase(owner,e,facts,CHILD,key,builder,rng,target_count=count,paid=paid);builder=p.builder
            request=dict(cast['request'],spell_id=CHILD,selected_target_id=target['actor'])
            quote=quote_selected_cast(owner.state,caster,request,owner.state['mobs'],accepted_spell=CHILD,
                cast_serial=cast['serial'],target_generation=target['generation'],receipts=owner.state['receipts'],
                service_actor_ids=owner.c.npcs.by_actor,rng=rng,catalog_data=catalog,career_modifiers=p.math,now=owner.clock())
            plan=quote['damage_plan'];quotes.append(quote);resolved_hit(p,plan)
            if plan['damage']:damages.append(damage_row(target['actor'],plan))
            tail.append(build_unit_powers(target['actor'],hp=plan['new_hp'],dingli=plan['new_dingli']))
            if plan['killed']:
                import time
                tail.append(build_unit_dead(target['actor'],timestamp=int(time.time())))
        actual=sum(any(hit['hit']for hit in quote['damage_plan']['hits'])for quote in quotes)
        if actual==count:break
        count=actual
    else:raise ValueError('Actual Feique landing hit-count quote did not converge before Store')
    if p is None:
        p=_phase(owner,e,ctx,CHILD,key,None,rng,target_count=0,paid=paid)
        resolved_hit(p,None)
    receipt=f'{owner.scene}:{e.actor}:{cast["serial"]}'
    batch=dict(context=_context(owner.state),receipt=receipt,quotes=quotes,selection=chosen,resources_consumed=False,rewards=None)
    world,_=apply_batch_quote(owner.state,batch)
    feedback=append_damage_feedback(packet,damages,caster=e.actor,skill_id=CHILD,request_flow=key[1])if damages else packet
    commit=finish(p,e.fresh_state(ctx['scope']),ctx,None,{},copy.deepcopy(owner.store.state),world_draft=world,resolved=True)
    draft=Landing(_SEAL,owner,e,key,cast,job,packet,ctx,chosen,commit,(feedback,*tail),tuple(quotes),False,'')
    return replace(draft,payload=_fingerprint(draft))

def _private_empty_source(owner,e,key,cast,pending):
    w=owner.c.active[0].wudu_advanced;b=owner.boss
    if(owner.casts.get(key)is not cast or cast.get('landing')is not pending or not cast.get('charged')
       or not owner.active()or not b or b['hp'][0]<=0 or owner.store.state.powers[0][0]<=0
       or (owner.instance,owner.scene,b['actor'])!=(pending['instance'],pending['scene'],pending['boss'])
       or action_now(owner)<pending['deadline']or pending.get('emitting')is True or key not in w._seen
       or owner._sample()is None):raise ValueError('Original expired live private Feique landing required')
    current=w._buffs.get(171041)
    if current is not None and tuple(current)!=tuple(pending['marker']):raise ValueError('Original Feique marker replaced')
    if owner.intros and owner.intros.blocked(b['row']['boss_id']):raise ValueError('Private Feique introduction blocked')
    return True

def prepare_private_empty(owner,key,cast,pending):
    e=owner.c.active[0].entry_skills
    if not enabled(e,ROOT):return None
    _private_empty_source(owner,e,key,cast,pending)
    from native_career_dedicated_bridge import snapshot
    ctx=snapshot(owner,e,*key);ctx['target']=None;ctx['target_powers']={}
    p=_phase(owner,e,ctx,CHILD,key,None,copy.deepcopy(owner.rng),target_count=0,paid=_paid(cast,owner.c.active[0].wudu_advanced,key))
    resolved_hit(p,None)
    commit=finish(p,e.fresh_state(ctx['scope']),ctx,None,{},copy.deepcopy(owner.store.state),resolved=True)
    draft=Landing(_SEAL,owner,e,key,cast,pending,b'',ctx,None,commit,(),(),True,'')
    return replace(draft,payload=_fingerprint(draft))

def validate(p):
    if type(p)is not Landing or p.seal is not _SEAL or p.payload!=_fingerprint(p):raise ValueError('Sealed Feique landing required')
    if p.private:_private_empty_source(p.owner,p.entry,p.key,p.cast,p.job)
    else:public_source(p.owner,p.entry,p.key,p.cast,p.packet,p.job)
    actions.validate(p.commit.action,cooldowns=p.owner.cooldowns)
    actions.validate_store_draft(p.commit.action,p.store)
    return True

def installed(p):
    if type(p)is not Landing or p.seal is not _SEAL or p.payload!=_fingerprint(p):raise ValueError('Sealed Feique landing commit required')
    result=install_phase(p.commit);_effect(p.owner).powers.update(result['changes'])
    feedback=[*p.feedback,*result['packets']]
    if result['changes']:feedback.append(build_unit_powers(p.entry.actor,powers=result['changes']))
    return feedback,result['world'],[*p.quotes,*result['quotes']]
