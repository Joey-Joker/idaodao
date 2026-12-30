"""贺楼机关所用的真实付费施法、来袭防御与风雷命中来源；没有独立写盘。"""
from dataclasses import dataclass
import copy
import hashlib
import json

from native_career_mechanic_state import profile_fingerprint

_SEAL=object()


def _hash(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class GuardProof:
    seal:object
    mechanic:object
    entry:object
    proposal:object
    context:dict
    facts:dict
    signature:str

    def __deepcopy__(self,memo):return self


def prepare_guard(owner,entry,proposal,context,draft):
    from native_dungeon_heloumingyue import Heloumingyue
    m=getattr(owner,'document_mechanics',None)
    if type(m)is not Heloumingyue or not m.active():return None
    job=m.state['job']
    if job is None or owner.clock()>=job['due']:return None
    sources=m.proposal['defensive_sources']['paid_career']
    roots=sources['general_roots'].get(str(entry.profile['id']),())
    if entry.profile['id']==13:roots=(sources['special_paths']['13']['root'],)
    if proposal['spell']not in roots:return None
    prefix=hashlib.sha256(repr((proposal['scope'],proposal['spell'],proposal['flow'],proposal['generation'])).encode()).hexdigest()
    facts=dict(attack_id=job['id'],root=proposal['spell'],receipt='entry:'+prefix+':cost',
        flow=proposal['flow'],generation=proposal['generation'],profile=profile_fingerprint(entry.profile),
        scope=tuple(context['scope']),entry_id=id(entry),token=m.token,epoch=m.epoch)
    proof=GuardProof(_SEAL,m,entry,proposal,copy.deepcopy(context),facts,_hash(facts))
    validate_guard(proof,m,draft)
    return proof


def validate_guard(proof,m,draft):
    from native_career_cast_bridge import validate_plan
    if(type(proof)is not GuardProof or proof.seal is not _SEAL or proof.mechanic is not m
       or _hash(proof.facts)!=proof.signature):raise ValueError('贺楼防御须来自真实原Entry付费草案')
    e=proof.entry;f=proof.facts;r=m.r;job=m.state['job']
    p=validate_plan(e,proof.proposal,proof.context)
    if(p is None or p.owner is not r or r.c.active[0].entry_skills is not e or r.c.profile is not e.profile
       or f['token']!=m.token or f['epoch']!=m.epoch or job is None or job['id']!=f['attack_id']
       or f['profile']!=profile_fingerprint(e.profile)or f['scope']!=tuple(proof.proposal['scope'])
       or f['generation']!=p.generation+1 or f['root']not in e.profile['skills']
       or f['receipt']not in draft.travel['instance']['casts']):
        raise ValueError('贺楼付费防御代际、费用Store或已学来源变化')
    cast=r.casts.get((f['root'],f['flow']))
    if cast is None or cast['charged']is not False:raise ValueError('贺楼防御要求本次尚未提交的原费用事务')
    return copy.deepcopy(f)


@dataclass(frozen=True)
class IncomingProof:
    seal:object
    mechanic:object
    hit:object
    defence:object
    transition:object
    quote:dict
    signature:str

    def __deepcopy__(self,memo):return self


def prepare_incoming(owner,hit,defence,transition,quote):
    from native_dungeon_heloumingyue import HeloumingyueHit
    if type(hit)is not HeloumingyueHit or hit.controller.r is not owner:
        raise ValueError('贺楼防御结算要求本次原Runtime机关来袭')
    proof=IncomingProof(_SEAL,hit.controller,hit,defence,transition,copy.deepcopy(quote),_hash(quote))
    validate_incoming(proof,hit.controller,hit)
    return proof


def validate_incoming(proof,m,hit):
    if(type(proof)is not IncomingProof or proof.seal is not _SEAL or proof.mechanic is not m
       or proof.hit is not hit or _hash(proof.quote)!=proof.signature):
        raise ValueError('贺楼来袭防御来源不符')
    hit.validate();job=m.state['job'];q=proof.quote
    if(q['caster']!=m.boss['actor']or q['target']!=m.r.mall.actor or q['skill_id']!=job['skill']
       or tuple(q['expected_hp'])!=tuple(m.r.store.state.powers[0])):
        raise ValueError('贺楼原来袭报价的身份或玩家HP变化')
    contact=m.boss['actor']in m.contacts(hit.job_id,hit.position)
    result=dict(attack_id=job['id'],contact=contact,paid_success=False,guard_root=None,
        guard_receipt=None,guard_flow=None,guard_generation=None,profile=profile_fingerprint(m.r.c.profile))
    d=proof.defence;t=proof.transition
    if d is None or t is None:return result
    from native_career_incoming import Controller,Transition
    if(type(d)is not Controller or type(t)is not Transition or t.controller is not d
       or d.owner is not m.r or d.attacker.actor!=m.boss['actor']or d.skill!=job['skill']
       or d.context.get('_heloumingyue_hit')is not hit or d.attack_quote!=q):
        raise ValueError('贺楼需要同一原IncomingController及完整报价')
    d.validate(t,{i:(v,mx)for i,v,mx in t.before_powers})
    e=d.entry;saved=m.state['guard']
    if saved is None:return result
    if e.profile['id']==13:
        from native_wanxiang_guard_counter import guard
    else:
        from native_career_counter_owner import guard
    current=guard(m.r,e,d.context,state=d._base_state)
    if current is None:return result
    root=current.stamp['root']if e.profile['id']==13 else current.root
    flow=current.stamp['flow']if e.profile['id']==13 else current.flow
    generation=current.stamp['generation']if e.profile['id']==13 else current.generation
    if(saved['attack_id']!=job['id']or saved['root']!=root or saved['flow']!=flow
       or saved['generation']!=generation or saved['profile']!=current.profile
       or saved['entry_id']!=id(e)or tuple(saved['scope'])!=tuple(d.scope)
       or not job['due']-.3<=saved['started']<job['due']):return result
    connected=any(h['hit']is True for h in q['hits'])
    applied=t.effects.applied
    success=False
    if root in(16102001,16130002):
        success=any(a['kind']=='owned_wuhen_counter'and a['source_root']==root for a in applied)
    elif root==13110001:
        success=any(a['kind']=='owned_drinking_control_counter'and a['source_root']==root
            and m.boss['actor']in a['actual_control_targets']for a in applied)
    elif root==11151301:
        success=t.damage_remaining==0 and any(a['kind']=='cancel_incoming_damage'
            and a.get('cause_skill')==root for a in t.batch.actions)
    else:
        kind='owned_wanxiang_counter'if root==11160101 else'owned_guard_counter_damage'
        receipts={a['receipt']for a in applied if a['kind']==kind and a['source_root']==root}
        success=any(v['receipt']in receipts and v['target']==m.boss['actor']
            and any(h['hit']is True for h in v['damage_plan']['hits'])for v in t.effects.quotes)
    result.update(paid_success=bool(contact and connected and success),guard_root=root,
        guard_receipt=saved['receipt'],guard_flow=flow,guard_generation=generation,profile=current.profile)
    return result


@dataclass(frozen=True)
class ExecuteProof:
    seal:object
    mechanic:object
    phase:object
    cast:object
    facts:dict
    signature:str

    def __deepcopy__(self,memo):return self


def prepare_execute(phase,target):
    from native_dungeon_heloumingyue import Heloumingyue
    if phase is None:return None
    m=getattr(phase.owner,'document_mechanics',None)
    if(type(m)is not Heloumingyue or not m.active()or m.state['mode']!='execute'
       or phase.issued['root']!=16107001 or target.actor_id!=m.boss['actor']):return None
    e=phase.controller;p=phase.issued;cast=phase.owner.casts.get((p['root'],p['flow']))
    facts=dict(root=p['root'],flow=p['flow'],generation=p['generation'],profile=profile_fingerprint(e.profile),
        target=target.actor_id,receipt=phase.facts['event_id'],entry_id=id(e),token=m.token,epoch=m.epoch,
        scope=tuple(phase.scope),skill=phase.actual_leaf or p['skill'])
    proof=ExecuteProof(_SEAL,m,phase,cast,facts,_hash(facts))
    validate_execute(proof,m,phase.owner.store.state)
    return proof


def validate_execute(proof,m,draft):
    from native_career_phase_bridge import Phase,_SEAL as PHASE_SEAL
    if(type(proof)is not ExecuteProof or proof.seal is not _SEAL or proof.mechanic is not m
       or _hash(proof.facts)!=proof.signature):raise ValueError('贺楼风雷须来自真实已付费primary Phase')
    phase=proof.phase;e=phase.controller;p=phase.issued;f=proof.facts;r=m.r;cast=proof.cast
    if(type(phase)is not Phase or phase.seal is not PHASE_SEAL or phase.owner is not r
       or e is not r.c.active[0].entry_skills or e.profile is not r.c.profile or e.profile['id']!=1
       or p['kind']!='default'or p['root']!=16107001 or p['root']not in e.profile['skills']
       or p.get('done')or not any(e.authorize(raw)is p for raw in e.issued)
       or e.generation!=p['generation']or e.state!=phase.before_state
       or cast is None or r.casts.get((p['root'],p['flow']))is not cast or cast['charged']is not True
       or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=p['generation']
       or f['profile']!=profile_fingerprint(e.profile)or f['epoch']!=m.epoch or f['token']!=m.token
       or f['target']!=m.boss['actor']or phase.facts.get('damage_source_actor')!=e.actor
       or phase.facts.get('derived_event')or phase.facts.get('career_derived_event')
       or tuple(e.scope)!=phase.scope or draft.powers[0][0]<=0):
        raise ValueError('贺楼风雷已付费施法、代际、真实主命中或角色来源变化')
    source=cast['entry_scope']
    if tuple(source[k]for k in('actor','map_id','scene','instance'))!=phase.scope:
        raise ValueError('贺楼风雷所属场景变化')
    return copy.deepcopy(f)
