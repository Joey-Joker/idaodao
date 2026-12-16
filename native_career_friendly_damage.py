"""Sealed actual SisterOwner exception for the existing offline calculator.

No formula duplication/role spoof/hidden-skill grant. Both actors remain real
typed2 NPCs. Only confirmed sister lifetime+actual hostile registry and an
original paid issued parent phase may form the coattack exception.
"""
from dataclasses import dataclass,replace,asdict
import copy,hashlib
from native_career_state_patch import _freeze
from native_career_mechanic_state import profile_fingerprint
from native_career_target_registry import bind,selected,validate as validate_target
from native_career_sister_owner import SisterOwner

_SEAL=object();POLICY='LOCAL original-owned-sister-typed2-friendly-calculator-capability-v1'

@dataclass(frozen=True)
class Friendly:
 seal:object;service:object;scope:tuple;direction:str;skill:int;caster:object;target:object;hostile:object
 entity:dict;revision:int;generation:int;profile:str;expires:float;parent:object;raw:bytes|None;primary_quote:dict|None;signature:str
 jiuchi:object=None
 shared_source:object=None
 def __deepcopy__(self,memo):return self

def _view(c):return dict(actor=c.actor_id,kind=c.kind,hp=(c.hp,c.max_hp),dingli=(c.dingli,c.max_dingli),
 position=c.position,stats=asdict(c.stats),level=c.level,enemy=c.enemy,visible=c.visible,alive=c.alive,learned=c.learned_skills)
def _hostile_identity(target):
 from native_longshou_party import SharedNpcTarget
 if type(target)is SharedNpcTarget:return(target.actor,target.generation,target.member.encounter.npc_identity,target.before)
 return(target.actor,target.generation,id(target.node),target.before)

def _signature(p):
 value=dict(service=id(p.service),scope=p.scope,direction=p.direction,skill=p.skill,caster=_view(p.caster),target=_view(p.target),
  hostile=_hostile_identity(p.hostile),entity=p.entity,revision=p.revision,
  generation=p.generation,profile=p.profile,expires=p.expires,parent=id(p.parent),raw=None if p.raw is None else p.raw.hex(),primary=p.primary_quote,
  jiuchi=p.jiuchi.fingerprint()if p.jiuchi is not None else None,
  shared_source=None if p.shared_source is None else p.shared_source.signature)
 return hashlib.sha256(repr(_freeze(value)).encode()).hexdigest()
def _sealed(p):return replace(p,signature=_signature(p))

def _hostile(service,combatant):
 r=selected(bind(service.owner,service.e,dict(scope=service.scope)),combatant.actor_id)
 if combatant.kind!='npc'or combatant.enemy is not True or(combatant.hp,combatant.max_hp)!=tuple(r.before['hp'])or tuple(combatant.position)!=r.physical:
  raise ValueError('Actual current hostile NPC combatant HP/position required')
 if r.registry.private:
  from native_longshou_party import SharedNpcTarget
  if type(r)is SharedNpcTarget:
   from native_longshou_party_incoming import source_for,validate_source,_caster
   source=source_for(r.member)
   if source is None:raise ValueError('Shared sister incoming requires actual receiver source')
   validate_source(source,registry=r.registry)
   actual=_caster(source.attack)
  else:actual=service.owner._npc(r.node)
  if combatant!=actual:raise ValueError('Original private NPC stats/identity changed')
 return r

def _jiuchi_target(service,target,combat,*,dingli=None):
 from native_dungeon_combat import COMBAT_TYPES
 if type(combat)not in COMBAT_TYPES or combat.m.r is not service.owner or combat.scope!=service.scope:
  raise ValueError('Actual same-Store Jiuchi companion target proof required')
 combat.validate_base()
 saved=selected(bind(service.owner,service.e,dict(scope=service.scope)),target.actor_id)
 actual=service.owner._npc(saved.node);hostile=_hostile(service,actual)
 hp=combat.staged_hp(target.actor_id)
 expected=combat.project(replace(actual,hp=hp[0],max_hp=hp[1],dingli=actual.dingli if dingli is None else dingli))
 if target!=expected:raise ValueError('Jiuchi companion target differs from proved staged HP/projection')
 return hostile

def bind_incoming(service,skill,caster,target,context):
 if type(service)is not SisterOwner:raise ValueError('Actual original SisterOwner required')
 service._live();row=service.ledger()
 if tuple(context.get('scope',()))!=service.scope or target!=service.defender():raise ValueError('Exact actual sister defender required')
 hostile=_hostile(service,caster)
 if not hostile.registry.private:raise ValueError('Original public NPC incoming producer unavailable')
 if str(skill)not in service.owner._npc_data()['nodes']:raise ValueError('Original NPC skill resource required')
 if context.get('attacker_generation')!=hostile.generation:raise ValueError('Actual original attacker generation required')
 from native_longshou_party import SharedNpcTarget
 source=None
 if type(hostile)is SharedNpcTarget:
  from native_longshou_party_incoming import source_for,validate_source
  source=source_for(hostile.member);validate_source(source,registry=hostile.registry)
 return _sealed(Friendly(_SEAL,service,service.scope,'incoming',skill,caster,target,hostile,row['entity'],row['revision'],
  service.e.generation,profile_fingerprint(service.e.profile),service.owner.clock()+1,None,None,None,'',shared_source=source))

def bind_coattack(service,skill,caster,target,context,*,parent_phase,raw,primary_quote=None,jiuchi=None):
 if type(service)is not SisterOwner:raise ValueError('Actual original SisterOwner required')
 service._live();e=service.e;row=service.ledger();phase=parent_phase
 from native_xueyi_fusion import sync_guard
 if(caster!=service.defender()or tuple(context.get('scope',()))!=service.scope
  or e.authorize(raw)is not phase or phase.get('kind')!='default'or phase.get('valid')is not True
  or phase.get('done')or phase.get('generation')!=e.generation or phase.get('skill')!=skill
  or phase.get('root')not in e.profile.get('skills',())or not(phase.get('root')in(11141018,11141026,11141037,11141045)or sync_guard(e,phase))):
  raise ValueError('Exact original issued sister coattack parent required')
 cast=service.owner.casts.get((phase['root'],phase['flow']))
 if not cast or cast.get('entry_controller')!=id(e)or cast.get('charged')is not True or cast.get('entry_generation')!=e.generation:
  raise ValueError('Original paid same-generation Xueyi cast required')
 if(context.get('flow')!=phase['flow']or context.get('generation')!=phase['generation']or context.get('root')!=phase['root']):
  raise ValueError('Sister coattack original root/flow/generation differs')
 if primary_quote is None:hostile=_hostile(service,target)if jiuchi is None else _jiuchi_target(service,target,jiuchi)
 else:
  # Original primary quote is still detached. Its exact expected HP must
  # match the actual hostile registry;only its same-target monotonically
  # reduced HP/Dingli may seed the sibling quote in this same Store.
  from native_dungeon_damage import POLICY as DAMAGE_POLICY
  q=primary_quote
  if service.scope[3]:
   saved=selected(bind(service.owner,e,dict(scope=service.scope)),target.actor_id)
   actual=service.owner._npc(saved.node)
  else:
   from world_mob_combat import _mob,_context
   registry=bind(service.owner,e,dict(scope=service.scope));saved=selected(registry,target.actor_id)
   actual=_mob(saved.before,_context(service.owner.state),generation=saved.generation,service_actor_ids=registry.service_ids)
   actual=e.modify_combatant(actual)
  hostile=_hostile(service,actual)
  if(type(q)is not dict or q.get('policy')!=DAMAGE_POLICY or q.get('caster')!=e.actor or q.get('target')!=target.actor_id
   or q.get('skill_id')not in(phase['root'],phase['skill'])or tuple(q.get('expected_hp',()))!=(actual.hp,actual.max_hp)
   or tuple(q.get('expected_dingli',()))!=(actual.dingli,actual.max_dingli)):
   raise ValueError('Actual original parent primary quote required for staged sister target')
  hp=q.get('new_hp');dp=q.get('new_dingli')
  if(type(hp)not in(tuple,list)or len(hp)!=2 or type(dp)not in(tuple,list)or len(dp)!=2
   or hp[1]!=actual.max_hp or dp[1]!=actual.max_dingli or not 0<hp[0]<=actual.hp or not 0<=dp[0]<=actual.dingli):
   raise ValueError('Same-Store staged primary HP/Dingli changed')
  if jiuchi is None:
   if target!=replace(actual,hp=hp[0],dingli=dp[0]):raise ValueError('Same-Store staged primary HP/Dingli changed')
  else:hostile=_jiuchi_target(service,target,jiuchi,dingli=dp[0])
  primary_quote=copy.deepcopy(q)
 return _sealed(Friendly(_SEAL,service,service.scope,'outgoing',skill,caster,target,hostile,row['entity'],row['revision'],
  e.generation,profile_fingerprint(e.profile),min(service.owner.clock()+1,phase['expires']),phase,raw,primary_quote,'',copy.deepcopy(jiuchi)))

def validate_quote(capability,skill,caster,target,*,incoming=False):
 from native_xianhe_preparation import TrapStrike,validate_trap_quote
 if type(capability)is TrapStrike:return validate_trap_quote(capability,skill,caster,target,incoming)
 from native_xueyi_autonomous_image import Strike as AutonomousImage,validate_cap as validate_autonomous_image
 if type(capability)is AutonomousImage:return validate_autonomous_image(capability,skill,caster,target,incoming)
 from native_career_sister_image_coattack import Source as MirrorCoattack,validate_cap as validate_coattack
 if type(capability)is MirrorCoattack:return validate_coattack(capability,skill,caster,target,incoming)
 from native_career_sister_image import Strike as MirrorStrike,validate_cap as validate_mirror
 if type(capability)is MirrorStrike:return validate_mirror(capability,skill,caster,target,incoming)
 from native_changsheng_fusion_puppet import Strike,validate_cap
 if type(capability)is Strike:return validate_cap(capability,skill,caster,target,incoming)
 p=capability
 if type(p)is not Friendly or p.seal is not _SEAL or type(p.service)is not SisterOwner or p.signature!=_signature(p):raise ValueError('Sealed friendly sister capability required')
 s=p.service;s._live();e=s.e;row=s.ledger()
 if p.shared_source is not None:
  from native_longshou_party_incoming import validate_source
  validate_source(p.shared_source,registry=p.hostile.registry)
  if not incoming or p.direction!='incoming'or p.shared_source.skill!=skill:
   raise ValueError('Shared sister capability requires original incoming skill')
 if(s.scope!=p.scope or e.generation!=p.generation or profile_fingerprint(e.profile)!=p.profile
  or p.shared_source is None and s.owner.clock()>=p.expires
  or row['revision']!=p.revision or row['entity']!=p.entity or row['pending']
  or skill!=p.skill or caster!=p.caster or target!=p.target or caster.kind!='npc'or target.kind!='npc'):
  raise ValueError('Friendly sister HP/position/scope/profile/quote changed')
 validate_target(p.hostile)
 if p.jiuchi is not None:p.jiuchi.validate_base()
 if incoming:
  if p.direction!='incoming'or target!=s.defender()or caster.enemy is not True or target.enemy is not False:
   raise ValueError('Actual hostile NPC to owned sister incoming only')
 else:
  if p.direction!='outgoing'or caster!=s.defender()or target.enemy is not True or caster.enemy is not False:
   raise ValueError('Actual owned sister to hostile NPC only')
  if p.raw is None:
   from native_xueyi_autonomous import validate_cap
   validate_cap(p.parent,skill,caster,target)
  elif e.authorize(p.raw)is not p.parent or p.parent.get('done')or p.parent.get('valid')is not True:raise ValueError('Original sister coattack parent consumed/revoked')
 return p.direction


def bind_autonomous(source,skill,caster,target,*,jiuchi=None):
 from native_xueyi_autonomous import validate_cap
 validate_cap(source,skill,caster,target);service=source.service;e=service.e;row=service.ledger()
 hostile=_hostile(service,target)if jiuchi is None else _jiuchi_target(service,target,jiuchi)
 return _sealed(Friendly(_SEAL,service,service.scope,'outgoing',skill,caster,target,hostile,row['entity'],row['revision'],
  e.generation,profile_fingerprint(e.profile),source.expires,source,None,None,'',copy.deepcopy(jiuchi)))
