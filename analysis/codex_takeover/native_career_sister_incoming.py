"""Original NPC scheduled attack adaptation;no writer or independent AI.

LOCAL recipient policy:the original private NPC attack slot may choose its
confirmed owned sister when she is closer than her living owner. A shared
Source selects the actual receiver thread before this policy runs. Original
coefficient/range checks and the receiver's personal Store still apply.
"""
from dataclasses import dataclass,replace
import copy,hashlib,math,random
from native_career_state_patch import _freeze
from native_career_sister_owner import SisterOwner
from native_career_friendly_damage import bind_incoming
from native_dungeon_damage import quote_npc_attack,POLICY,DamageRejected
from native_dungeon_packets import build_npc_attack
from skill_protocol import build_cast_visual_probe

_SEAL=object();RECIPIENT='LOCAL existing private NPC attack slot;closer living owned sister;original single-target range'
def _hash(v):return hashlib.sha256(repr(_freeze(v)).encode()).hexdigest()

def prepare_owner_death(owner,e,final_store,*,state=None,event_id):
 """Join removal to the already quoted final incoming Store,even HP0.

 Must be prepared before Store then installed after common ActionOwner with
 action=actual sealed installed proposal. Does not wait for dead-gated tick.
 """
 service=getattr(owner.c,'sister_owner',None)
 if service is None:return None
 if type(service)is not SisterOwner or service.owner is not owner or service.e is not e:raise ValueError('Actual sister death owner binding required')
 if type(final_store)is not type(owner.store.state):raise ValueError('Original final incoming Store required')
 hp=final_store.powers.get(0)
 if type(hp)not in(tuple,list)or len(hp)!=2 or hp[1]!=owner.store.state.powers[0][1]:raise ValueError('Final incoming HP maximum changed')
 if hp[0]!=0:return None
 if type(event_id)is not str or not event_id:raise ValueError('Original incoming death receipt required')
 return service.prepare_remove('owner-death:'+event_id,'owner_dead',state=state,store_draft=final_store)

@dataclass(frozen=True)
class Incoming:
 seal:object;service:object;proposal:object;quote:dict;capability:object;skill:int;flow:int;position:tuple;direction:float
 rng_before:object;rng_after:object;boss:object;boss_before:dict;packets:tuple;signature:str
 shared_source:object=None
 def __deepcopy__(self,memo):return self
def _signature(p):return _hash(dict(base=p.proposal.signature,quote=p.quote,cap=p.capability.signature,
 skill=p.skill,flow=p.flow,position=p.position,direction=p.direction,rng=(p.rng_before,p.rng_after),boss=id(p.boss),boss_before=p.boss_before,
 packets=[v.hex()for v in p.packets],shared=None if p.shared_source is None else p.shared_source.signature))

def prepare_attack(owner,e,skill,flow,player_position,*,is_area_damage,shared_source=None):
 """Called only inside original _attack's selected sid iteration.

 Returns None when original player recipient wins;range/unsupported damage
 also leaves the original loop free to continue. No player resource is spent.
 The final exact original AI schedule update remains with caller.
 """
 service=getattr(owner.c,'sister_owner',None)
 if service is None:return None
 if type(service)is not SisterOwner or service.owner is not owner or service.e is not e:raise ValueError('Original sister incoming owner changed')
 if not service.scope[3]:return None
 service._live();row=service.ledger();entity=row['entity'];boss=owner.boss if shared_source is None else shared_source.attack['npc']
 if not entity or row['pending']or boss is None:return None
 from native_career_action_read import now as action_now
 now=action_now(owner)
 if type(is_area_damage)is not bool:raise ValueError('Explicit existing direct/area producer classification required')
 if shared_source is None:
  if flow!=((owner.flow+1)&65535):raise ValueError('Actual next original NPC flow required')
 else:
  from native_longshou_party_incoming import validate_source
  validate_source(shared_source)
  if(shared_source.member.runtime is not owner or shared_source.skill!=skill or shared_source.flow!=flow):raise ValueError('Actual receiver shared sister source required')
 if now<boss['skill_ready'].get(skill,0):return None
 player=service._live()['physical']
 if tuple(player_position)!=tuple(player):raise ValueError('Current actual owner pose required')
 if shared_source is None:caster=owner._npc()
 else:
  from native_longshou_party_incoming import _caster
  caster=_caster(shared_source.attack)
 sister=service.defender()
 if caster.position[3]!=sister.position[3]or caster.position[3]!=player[3]:return None
 if math.dist(caster.position[:3],sister.position[:3])>=math.dist(caster.position[:3],player[:3]):return None
 direction=math.atan2(sister.position[1]-caster.position[1],sister.position[0]-caster.position[0])
 data=owner._npc_data()if shared_source is None else shared_source.attack['data'];provider=owner.attack_provider
 if shared_source is not None:
  job=shared_source.attack['job']
  if job is not None:
   stage=job['stages'][job['index']]
   if not job['open']or not stage['damaging']or skill!=stage['skill_id']:raise ValueError('Actual shared open NPC stage required')
   direction=job['direction']
   if stage['cast_ms']and not provider.inside_windup(skill,caster.position,sister.position,direction):return None
 elif provider is not None:
  options={r['skill_id']:r for r in owner._phase_attack_choices()}
  job=boss.get('battle_sequence')
  if job is None:
   if skill not in options:raise ValueError('Actual unlocked original NPC attack source required')
  else:
   stage=job['stages'][job['index']]
   if not job['open']or not stage['damaging']or skill!=stage['skill_id']or now<boss['next_attack']:
    raise ValueError('Actual open original NPC attack stage required')
   option=options.get(job['root'])
   # Other scripted stages stay with the original mechanic owner.
   if option is None or skill!=job['root']and(option.get('source_kind')!='original_numbered_npc_sequence'
      or option['stages']!=job['stages']):return None
   direction=job['direction']
   if stage['cast_ms']and not provider.inside_windup(skill,caster.position,sister.position,direction):return None
 else:
  from native_dungeon_damage import npc_basic_skill
  allowed=set(boss['row']['skills'])|{62105,npc_basic_skill(boss['row'])}
  for row in owner.recommendations or():
   if row['map_id']==owner.context['map_id']and row['boss_id']==boss['row']['boss_id']:
    allowed.add(row['basic']['skill_id'])
  if skill not in allowed:raise ValueError('Actual legacy NPC scheduled skill required')
 if str(skill)not in data['nodes']:return None
 context=dict(scope=service.scope,attacker_generation=id(boss)if shared_source is None else shared_source.attack['generation'],is_area_damage=is_area_damage,
  event_id=f'sister-npc:{service.scope[2]}:{service.scope[3]}:{boss["actor"]}:{id(boss)}:{skill}:{flow}')
 cap=bind_incoming(service,skill,caster,sister,context)
 rng_before=owner.rng.getstate()if shared_source is None else shared_source.attack['rng_before'];rng=random.Random();rng.setstate(rng_before)
 try:q=quote_npc_attack(skill,caster,sister,policy=POLICY,rng=rng,catalog_data=data,incoming=True,aggregate_combo=False,friendly_actor=cap,now=now)
 except DamageRejected:return None
 if q['non_damaging']:return None
 draft=None
 if shared_source is not None:
  from native_dungeon_leizang import Leizang
  if type(owner.document_mechanics)is Leizang:
   draft=copy.deepcopy(owner.store.state)
   owner.document_mechanics.stage_boundary(draft)
 proposal=service.prepare_damage(q,context,store_draft=draft)
 if proposal is None:return None
 damage=proposal.applied[0]['damage'];hp=max(0,sister.hp-damage)
 attack=(tuple(build_npc_attack(skill,caster.actor_id,flow,routine=0x101,direction=direction,target=sister.actor_id,
  damage=damage,current_hp=hp,maximum_hp=sister.max_hp,critical=int(any(h['critical']for h in q['hits']))))if damage else
  (build_cast_visual_probe(skill,caster.actor_id,flow,routine=0x101,caster_direction=direction),))
 packets=attack+proposal.packets
 p=Incoming(_SEAL,service,proposal,q,cap,skill,flow,tuple(player_position),direction,rng_before,rng.getstate(),boss,copy.deepcopy(boss),packets,'',shared_source)
 return replace(p,signature=_signature(p))

def validate(p):
 if type(p)is not Incoming or p.seal is not _SEAL or p.signature!=_signature(p):raise ValueError('Sealed original sister incoming required')
 p.service.validate(p.proposal)
 if p.shared_source is None:
  if p.service.owner.boss is not p.boss or p.boss!=p.boss_before or p.service.owner.rng.getstate()!=p.rng_before:raise ValueError('Original sister NPC source/AI/RNG changed')
 else:
  from native_longshou_party_incoming import validate_source
  validate_source(p.shared_source)
  if p.boss is not p.shared_source.attack['npc']or p.boss!=p.boss_before:raise ValueError('Shared sister NPC source changed')
 from native_career_friendly_damage import validate_quote
 validate_quote(p.capability,p.skill,p.capability.caster,p.capability.target,incoming=True)
 return True

def installed(p,*,committed_store,action=None):
 if type(p)is not Incoming or p.seal is not _SEAL or p.signature!=_signature(p):raise ValueError('Sealed committed sister incoming required')
 owner=p.service.owner
 if p.shared_source is None:
  if owner.boss is not p.boss or p.boss!=p.boss_before or owner.rng.getstate()!=p.rng_before:raise ValueError('Original sister incoming source changed before install')
 else:
  from native_longshou_party_incoming import validate_source
  validate_source(p.shared_source,check_snapshots=False)
  if p.boss is not p.shared_source.attack['npc']or p.boss!=p.boss_before:raise ValueError('Shared sister incoming source changed before install')
 result=p.service.install_after_store(p.proposal,committed_store=committed_store,action=action)
 if p.shared_source is None:owner.rng.setstate(p.rng_after)
 return dict(result,packets=p.packets,quote=copy.deepcopy(p.quote),flow=p.flow,recipient_policy=RECIPIENT,
  native_physics_observed=False)
