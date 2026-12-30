"""Opt-in single drinking owner: original God0 base and God11 literals once.

Original gate/project/extra DoDamage remain sole source. Current description
force-critical uses existing typed PhaseModifiers100% hook after ordinary.8
cap;no shared formula change. Elite healing is a separate quoted owner,never
claimed by the old damage projection. No Store/native packet/process IO.
"""
from dataclasses import dataclass,replace
import copy,hashlib,math,pickle
from native_shenbing_passives import resources,original_drinking_quote
from native_shenbing_passive_damage import project as original_project,quote as original_quote,POLICY as ORIGINAL_POLICY
from native_career_mechanic_state import profile_fingerprint
from native_career_state_patch import make,apply,_freeze
from native_career_damage_modifiers import bind,validate_binding,PhaseModifiers
from shenbing_state import default_progress

_SEAL=object();POLICY='current-description-source-qualified-drinking-v1';NS='_career_drinking_rewards'
CAREERS={0:18105001,1:16107001,2:15314001,3:13102101,4:14114001,5:17121901,6:11003101,7:12104001,8:19104001,9:20002001,10:11118001,11:11141047,12:11151401,13:11160901}
EXECUTE_MARKERS={5:('wudu_blood_execute','wudu_force_crit'),6:('shaolin_blood_execute',),7:('tianxiang_blood_execute',),10:('conglong_blood_execute',),13:('wanxiang_blood_execute',)}
# Only currently delegated missing reward owners. Other ten careers retain
# their actual pure hit reward implementation and independent once receipts.
LOCAL_REWARDS={0:(10,50,False),4:(10,50,True),9:(30,0,False),11:(10,50,False)}

def _hash(v):return hashlib.sha256(repr(_freeze(v)).encode()).hexdigest()
def handles(root):return root in{r['skill_id']for r in resources()['drinking_roots']}
def enabled(profile,root):
 if profile.get('_description_semantics_enabled')is not True or root not in profile.get('skills',()):return False
 if profile.get('id')==0 and root==18114001:
  return 18114300 in profile.get('_knack_deco_groups',())and{18114300,18114301,18114302}<=set(profile.get('deco_ids',()))
 return CAREERS.get(profile.get('id'))==root and handles(root)
def _identity(profile,root,context):
 scope=context.get('scope');flow=context.get('flow');generation=context.get('generation')
 if type(scope)is not tuple or len(scope)!=4 or type(flow)is not int or not 0<=flow<65536 or type(generation)is not int or generation<0:raise ValueError('Actual drinking scope/flow/global generation required')
 if not enabled(profile,root):raise ValueError('Current description drinking owner not enabled/learned')
 return scope,flow,generation

def context_owners(profile,root,context):
 if not enabled(profile,root):return context
 out=copy.deepcopy(context)
 owners=out.setdefault('effect_owners',{});owners['drinking']='existing'
 # Do NOT set drinking_heal. Parent must remove its old blanket alias;ten
 # pure career heal owners remain active,others use explicit reward proposal.
 effects=list(out.get('existing_effects',()))
 for marker in EXECUTE_MARKERS.get(profile['id'],()):
  if marker not in effects:effects.append(marker)
 out['existing_effects']=effects;out['drinking_owner_policy']=POLICY
 return out

def _second_stage(profile,root,state,context):
 if profile['id']!=6:return True,None
 own=(state or{}).get('career_semantics',{}).get('6',{});lease=own.get('statuses',{}).get('bodhi_window_second')
 now=context.get('now')
 receipt=f'{root}:{context["flow"]}:{context["generation"]}'
 if(tuple(own.get('scope',()))==tuple(context['scope'])and type(lease)is dict and lease.get('cast_receipt')==receipt
    and type(now)in(int,float)and type(lease.get('until'))in(int,float)and now<lease['until']):return True,None
 return False,'Shaolin second-stage owned lease unavailable;first/unknown stage has no current drinking base'

@dataclass(frozen=True)
class DrinkingPlan:
 seal:object;profile_sha256:str;career:int;scope:tuple;flow:int;generation:int;phase:str;original:object;base_gate:dict;stage_eligible:bool;diagnostics:tuple;force_crit:bool;signature:str
 def __deepcopy__(self,memo):return self

def _plan_hash(p):
 o=p.original
 # The detached combatants include the full damage catalog. Seal that graph
 # directly for this in-memory plan instead of rebuilding it with asdict.
 combatants=hashlib.sha256(pickle.dumps((o.caster,o.target),protocol=5)).hexdigest()
 return _hash(dict(profile=p.profile_sha256,career=p.career,scope=p.scope,flow=p.flow,generation=p.generation,phase=p.phase,
  combatants=combatants,root=o.root_skill,resolved=o.resolved_skill,gate=o.gate,supplement=o.supplemental,operations=o.operations,
  base=p.base_gate,stage=p.stage_eligible,diagnostics=p.diagnostics,force=p.force_crit))
def validate_plan(p):
 if type(p)is not DrinkingPlan or p.seal is not _SEAL or p.signature!=_plan_hash(p):raise ValueError('Sealed exact original drinking projection required')
 return True

def prepare(profile,progress,caster,target,*,root,resolved=None,context,state=None,target_rage=None,target_buff_ids=(),target_buff_groups=(),owned_decorators=()):
 if not enabled(profile,root):return None
 scope,flow,generation=_identity(profile,root,context)
 if context.get('root',root)!=root or scope[0]!=caster.actor_id or context.get('target')!=target.actor_id:raise ValueError('Original drinking actor/target scope mismatch')
 if tuple(context.get('target_powers',{}).get(0,()))!=(target.hp,target.max_hp):raise ValueError('Original drinking HP CAS mismatch')
 if root==18114001:
  # 破军长提示授权精英终结。精英低血量报价沿用离线已有的 20% 门槛。
  if resolved not in(18115201,18115401):raise ValueError('Actual Wuji damage phase required')
  from native_shenbing_passive_damage import Projection
  force=(target.kind=='npc' and context.get('target_is_elite') is True
         and target.hp*100<=target.max_hp*20)
  operations=tuple(dict(function='ModifyEventSkill',arguments=args)for args in
   (['CritRatio','Add','999','None','0'],['TotalDamage','Mul','1','None','0']))if force else()
  base=dict(precast_operations=list(operations),logic_operations=[],original_operations=False,
   policy='LOCAL Wuji Pojun elite target only; retained 20 percent damage gate',
   root_skill=root,resolved_skill=resolved,target=target.actor_id,expected_hp=(target.hp,target.max_hp))
  data=copy.deepcopy(caster.skill_catalog);fields=data['nodes'][str(resolved)]['fields']
  if force:
   for name in('m_nLifeDamageValue','m_fLifeDamageFactor','m_fGongLiDamageFactor'):fields[name]*=2
  actual=Projection(ORIGINAL_POLICY,replace(caster,skill_catalog=data),target,root,resolved,base,(),operations)
  p=DrinkingPlan(_SEAL,profile_fingerprint(profile),profile['id'],scope,flow,generation,str(context.get('phase',resolved)),actual,base,True,
   ('LOCAL elite-finisher damage gate;native Wuji callback and God11 extension unavailable',),force,'')
  return replace(p,signature=_plan_hash(p))
 actual=original_project(progress,caster,target,root_skill=root,resolved_skill=resolved,target_rage=target_rage,
  target_buff_ids=target_buff_ids,target_buff_groups=target_buff_groups,owned_decorators=owned_decorators,policy=ORIGINAL_POLICY)
 god_decos={v for row in resources()['drinking_native']['rose_decorators_by_level'].values()for v in row}
 base=original_drinking_quote(default_progress(),root_skill=root,resolved_skill=resolved,learned_skills=caster.learned_skills,target=target.actor_id,
  target_hp=(target.hp,target.max_hp),target_rage=target_rage,target_buff_ids=target_buff_ids,target_buff_groups=target_buff_groups,
  owned_decorators=[v for v in owned_decorators if v not in god_decos])
 eligible,why=_second_stage(profile,root,state,context);diagnostics=()if why is None else(why,)
 force=eligible and any(o['function']=='ModifyEventSkill'and o['arguments']==['CritRatio','Add','999','None','0']for o in actual.gate['precast_operations'])
 if not eligible:
  # Current Shaolin contract explicitly restricts to second input;do not
  # silently grant a missing native child or infer it from the C2S flow.
  neutral=replace(actual.caster,skill_catalog=copy.deepcopy(caster.skill_catalog),stats=caster.stats,adapter_notes=caster.adapter_notes)
  actual=replace(actual,caster=neutral,supplemental=(),operations=())
 elif force:
  actual=replace(actual,caster=replace(actual.caster,stats=replace(actual.caster.stats,crit_rate=caster.stats.crit_rate),
   adapter_notes=(*(n for n in actual.caster.adapter_notes if not n.startswith('local CritRatio addition retains shared80percent')),'current source-qualified CritRatio Add999 force-critical via typed phase hook')))
 p=DrinkingPlan(_SEAL,profile_fingerprint(profile),profile['id'],scope,flow,generation,str(context.get('phase',actual.resolved_skill)),actual,base,eligible,diagnostics,force,'')
 return replace(p,signature=_plan_hash(p))

def critical_modifiers(p,existing=None):
 validate_plan(p);o=p.original
 if existing is not None:
  validate_binding(existing,actor=o.caster.actor_id,target=o.target.actor_id,root=o.root_skill,skill=o.resolved_skill,scope=p.scope,flow=p.flow,generation=p.generation)
  return replace(existing,force_crit=True,unblockable=True)if p.force_crit else existing
 if not p.force_crit:return None
 return bind(dict(force_crit=True,unblockable=True),actor=o.caster.actor_id,target=o.target.actor_id,root=o.root_skill,skill=o.resolved_skill,
  scope=p.scope,flow=p.flow,generation=p.generation,phase=p.phase)

@dataclass(frozen=True)
class DrinkingHit:
 seal:object;projection:DrinkingPlan;result:dict;signature:str
 @property
 def damage_plan(self):return copy.deepcopy(self.result)
 def __deepcopy__(self,memo):return self

def _hit_hash(h):return _hash(dict(plan=h.projection.signature,result=h.result))
def validate_hit(h):
 if type(h)is not DrinkingHit or h.seal is not _SEAL or h.signature!=_hit_hash(h):raise ValueError('Sealed actual drinking hit quote required')
 validate_plan(h.projection);return True

def quote(p,*,rng,now=None,event_modifiers=None,career_modifiers=None,document_combat=None):
 math=critical_modifiers(p,career_modifiers)
 result=original_quote(p.original,rng=rng,now=now,event_modifiers=event_modifiers,career_modifiers=math)
 base_crit=any(o['function']=='ModifyEventSkill'and o['arguments']==['CritRatio','Add','999','None','0']for o in p.base_gate['precast_operations'])
 result['career_drinking']=dict(policy=POLICY,root=p.original.root_skill,resolved=p.original.resolved_skill,scope=p.scope,flow=p.flow,generation=p.generation,
  selected_original_operations=copy.deepcopy(p.original.operations),base_threshold_selected=base_crit and p.stage_eligible,
  god_extended_gate=p.force_crit and not base_crit,current_force_critical=p.force_crit,stage_eligible=p.stage_eligible,
  original_extra_DoDamage_count=len(p.original.supplemental),base_and_god_not_summed=True,heal_executed=False,diagnostics=list(p.diagnostics))
 if p.original.root_skill==18114001:
  result['shenbing_drinking'].update(original_operands_retained=False,policy=p.base_gate['policy'])
  result['career_drinking']['current_description_extension']=True
  result['career_drinking']['description_operations']=result['career_drinking'].pop('selected_original_operations')
 if document_combat is not None:
  from native_dungeon_heloumingyue_combat import Combat
  if type(document_combat)is not Combat:raise ValueError('贺楼风雷处决需要同批已认证事务')
  result=document_combat.execution_plan(result)
 h=DrinkingHit(_SEAL,p,result,'');return replace(h,signature=_hit_hash(h))

def hit_facts(h,context):
 validate_hit(h);p=h.projection;o=p.original;r=h.result
 if context.get('root')!=o.root_skill or tuple(context.get('scope',()))!=p.scope or context.get('target')!=o.target.actor_id or context.get('flow')!=p.flow or context.get('generation')!=p.generation:raise ValueError('Drinking hit facts foreign source')
 out=copy.deepcopy(context);positive=type(r['damage'])is int and r['damage']>0
 out.update(hit=positive,damage=r['damage'],killed=r['killed'],critical=positive and any(x['critical']for x in r['hits']),blocked=positive and any(x['blocked']for x in r['hits']),
  drinking_triggered=positive and p.force_crit,blood_triggered=positive and p.force_crit,target_hp_before=tuple(r['expected_hp']),target_new_hp=tuple(r['new_hp']))
 # No inferred target_is_elite/boss/player flags;unknown remains unknown.
 return out

@dataclass(frozen=True)
class RewardPlan:
 seal:object;controller:object;before:dict;state:dict;powers_before:dict;power_changes:tuple;actions:tuple;deferred:tuple;profile_sha256:str;source:DrinkingHit;signature:str
 def __deepcopy__(self,memo):return self

def _reward_hash(p):return _hash(dict(before=p.before,state=p.state,powers=p.powers_before,changes=p.power_changes,actions=p.actions,deferred=p.deferred,profile=p.profile_sha256,hit=p.source.signature))
def prepare_rewards(e,h,state,context):
 """Missing four delegated reward families only;existing pure rewards stay sole.

 Requires actual positive killed quote+explicitelite+target lifetime. Parent
 merges power_changes/actions/scene-localreceipt into its SAME Store proposal.
 """
 facts=hit_facts(h,context);p=h.projection;o=p.original
 if e.actor!=o.caster.actor_id or profile_fingerprint(e.profile)!=p.profile_sha256:raise ValueError('Current drinking reward actor/profile changed')
 before=copy.deepcopy(state);after=copy.deepcopy(state);powers=copy.deepcopy(context['powers']);changes={};actions=[];deferred=[]
 # 道生与移花的描述都把精英终结奖励独立于低血量饮血门槛。
 if p.career in LOCAL_REWARDS and facts['hit']and facts['killed']and(facts['drinking_triggered']or p.career in(0,9)):
  elite=context.get('target_is_elite');generation=context.get('target_generation')
  if type(elite)is not bool:deferred.append(dict(kind='drinking_elite_reward',executed=False,missing='actual target_is_elite fact'))
  elif elite and(type(generation)is not int or generation<=0):deferred.append(dict(kind='drinking_elite_reward',executed=False,missing='actual target generation/lifetime'))
  elif elite:
   ns=after.setdefault(NS,dict(scope=p.scope,receipts=[]))
   if tuple(ns.get('scope',()))!=p.scope:raise ValueError('Drinking reward foreign scene;fresh state required')
   receipt=_hash((p.scope,p.flow,p.generation,o.root_skill,o.target.actor_id,generation))
   if receipt not in ns['receipts']:
    heal,xp,cd=LOCAL_REWARDS[p.career];cur,maximum=powers[0]
    if cur>0:
     from native_dungeon_healing import received
     amount=received(getattr(e,'_career_cast_owner',None),maximum*heal//100)
     changes[0]=(min(maximum,cur+amount),maximum)
    if xp:
     if 4 in powers:changes[4]=(min(powers[4][1],powers[4][0]+xp),powers[4][1])
     else:deferred.append(dict(kind='drinking_xp_reward',executed=False,missing='existing XP pool4;never fabricate'))
    if cd:actions.append(dict(kind='cooldown',skill=o.root_skill,reset=True,source_root=o.root_skill))
    ns['receipts']=(ns['receipts']+[receipt])[-512:]
 return_reward=RewardPlan(_SEAL,e,before,after,powers,tuple(sorted(changes.items())),tuple(actions),tuple(deferred),p.profile_sha256,h,'')
 return replace(return_reward,signature=_reward_hash(return_reward))

def materialize_reward(p,state,context):
 if type(p)is not RewardPlan or p.seal is not _SEAL or p.signature!=_reward_hash(p):raise ValueError('Sealed drinking reward required')
 validate_hit(p.source)
 if p.controller.actor!=p.source.projection.original.caster.actor_id or profile_fingerprint(p.controller.profile)!=p.profile_sha256 or context.get('powers')!=p.powers_before:raise ValueError('Drinking reward original profile/pools changed')
 hit_facts(p.source,context);return apply(state,make(p.before,p.state))
