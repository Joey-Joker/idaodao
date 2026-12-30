"""狂蜂破军饮血范围伤害，复用同次真实主击的已防御伤害。"""
from dataclasses import dataclass,replace
import copy,hashlib,math
from native_career_state_patch import _freeze
from native_career_mechanic_state import profile_fingerprint
from native_career_target_registry import bind,selected,within,validate as validate_target

ROOT=17121901;KEY='_wudu_blood_area';_SEAL=object()
POLICY='LOCAL current Kuangfeng Pojun500cm source-centered area;one actual primary HP loss per neighbor;no second mitigation/critical/RNG/recursive soul'
def _hash(v):return hashlib.sha256(repr(_freeze(v)).encode()).hexdigest()

@dataclass(frozen=True)
class Source:
 seal:object;key:str;phase:object;profile:str;store:object;origin:object;target:object;primary:dict;signature:str
 def __deepcopy__(self,memo):return self

def _signature(s):return _hash((s.key,id(s.phase),s.profile,id(s.store),s.origin.actor,s.origin.generation,s.origin.before,
 s.target.actor,s.target.generation,s.target.before,s.primary))

def capture(p,primary):
 e=p.controller
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=5
  or p.issued['root']!=ROOT or not primary or primary['damage']<=0):return
 requests=[a for a in p.builder.actions if a['kind']=='area_damage_from_committed_hit'and a.get('source_root')==ROOT]
 if not requests:return
 if(len(requests)!=1 or 19003300 not in e.profile.get('_knack_deco_groups',())
  or requests[0]['damage']!=primary['damage']or requests[0]['center_target']!=primary['target']
  or requests[0]['radius_cm']!=500 or primary.get('derived_event')):
  raise ValueError('Exact actual Kuangfeng Pojun drinking hit required')
 if primary['career_drinking']['current_force_critical'] is not True:
  raise ValueError('Actual drinking threshold required')
 registry=bind(p.owner,e,p.facts);origin=selected(registry,primary['target'])
 cast=p.owner.casts[(ROOT,p.issued['flow'])]
 p.builder.actions[:]=[a for a in p.builder.actions if a not in requests]
 if not hasattr(e,'_wudu_blood_areas'):e._wudu_blood_areas={}
 for target in within(registry,origin.physical,500):
  if target.actor==origin.actor:continue
  if not registry.private and cast['generation_map'].get(target.actor)!=target.generation:continue
  key='wudu-blood:'+_hash((p.scope,p.issued['flow'],p.generation,p.issued['ordinal'],origin.actor,target.actor,target.generation))
  s=Source(_SEAL,key,p,profile_fingerprint(e.profile),p.owner.store.state,origin,target,copy.deepcopy(primary),'')
  s=replace(s,signature=_signature(s));e._wudu_blood_areas[key]=s
  p.builder.actions.append(dict(kind='owned_after_defense',source_root=ROOT,target=target.actor,target_generation=target.generation,
   amount=primary['damage'],trigger_recursive=False,counter_receipt=key,coefficient_policy=POLICY,**{KEY:key}))
 while len(e._wudu_blood_areas)>128:e._wudu_blood_areas.pop(next(iter(e._wudu_blood_areas)))

def _source(e,key,scope):
 s=getattr(e,'_wudu_blood_areas',{}).get(key)
 if s is None or s.seal is not _SEAL or s.signature!=_signature(s):raise ValueError('Actual Kuangfeng primary source required')
 p=s.phase;o=p.owner
 if(p.controller is not e or p.scope!=tuple(scope)or e.generation!=p.generation or e.state!=p.before_state
  or o.store.state is not s.store or profile_fingerprint(e.profile)!=s.profile or p.issued.get('valid')is not True
  or e.clock()>p.issued['expires']):raise ValueError('Actual Kuangfeng primary source changed')
 validate_target(s.origin);validate_target(s.target)
 if math.dist(s.origin.physical[:3],s.target.physical[:3])>500:raise ValueError('Actual target left drinking area')
 return s

def quote(e,owner,action,context,target,node):
 if KEY not in action:return None
 s=_source(e,action[KEY],context['scope']);p=s.phase
 if(owner is not p.owner or context['event_id']!=p.facts['event_id']or action['target']!=s.target.actor
  or target.generation!=s.target.generation or action['amount']!=s.primary['damage']or action['source_root']!=ROOT):
  raise ValueError('Exact same primary transaction required for drinking area')
 if context.get('world_draft')is None:raise ValueError('Actual public secondary drinking target required')
 original=context['world_draft']['mobs'][s.origin.actor]
 if tuple(original['hp'])!=tuple(s.primary['new_hp']):raise ValueError('Same transaction primary HP receipt missing')
 plan=copy.deepcopy(s.primary);hp=tuple(node['hp']);dp=tuple(node['dingli']);amount=s.primary['damage'];damage=min(hp[0],amount);newhp=(hp[0]-damage,hp[1])
 hit=copy.deepcopy(plan['hits'][0])
 # 邻近目标复制的是已结算总数，不能再用首段的原始攻击属性拆分。
 hit.pop('weather_attack_damage',None)
 hit.update(extra_attack_damage=0,source_path=['same_primary_drinking_area',s.key],raw_damage=amount,effective_defense=0,
  mitigation=1,hit_chance=1,block_chance=0,crit_chance=0,rolls=[],hit=True,blocked=False,critical=False,
  damage=damage,incoming_damage=amount,dingli_damage=0,new_hp=newhp[0],new_dingli=dp[0],already_defended=True)
 plan.update(target=target.actor,expected_hp=hp,new_hp=newhp,expected_dingli=dp,new_dingli=dp,damage=damage,
  incoming_damage=amount,dingli_damage=0,killed=newhp[0]==0,dingli_broken=False,hits=[hit],resources_consumed=False,
  cooldown_ms=0,mp_cost=0,derived_event=True,trigger_recursive=False,original_server_formula=False,
  feedback=dict(event37=[(target.actor,damage,newhp[0],0)],power_sync=dict(actor=target.actor,powers={0:newhp}),
   unit_dead_actor=target.actor if newhp[0]==0 else None),wudu_blood_area=s.key,notes=[POLICY])
 return plan

def validate_proposal(proposal):
 for q in proposal.quotes:
  key=q['damage_plan'].get('wudu_blood_area')
  if key is None:continue
  s=_source(proposal.controller,key,proposal.scope)
  if q['target']!=s.target.actor or q['generation']!=s.target.generation:raise ValueError('Drinking area target lifetime changed')
