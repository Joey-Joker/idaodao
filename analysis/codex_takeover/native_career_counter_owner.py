"""Paid current guard counters on the original Incoming/ActionOwner Store.

No hidden learned permission,independent timer/writer,copied damage formula or
recursive callback. Missing attack classification is explicit LOCAL ordinary
nonpiercing; the near cutoff is 300cm generally and 500cm for Shangshan.
Registered per-skill booleans take precedence.
Original positive prefixes are numeric evidence,not recovered callback links.
"""
from dataclasses import dataclass,replace,asdict
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json,math,random,struct
from native_career_action_read import now as action_now
from native_career_state_patch import _freeze
from native_career_mechanic_state import profile_fingerprint
from native_career_mechanic_dispatch import Builder
from native_career_target_registry import bind,selected,within,validate as validate_target
from native_dungeon_damage import catalog_from_profile,_raw_node,player_from_profile,quote_attack,POLICY,damage_row
from native_career_damage_modifiers import bind as bind_math
from native_player_combat_skills import SHANGSHAN_COUNTER
from native_zhenwu_mechanics import SHANGSHAN_COUNTER_RANGE_CM
from skill_protocol import build_cast_visual_probe
from native_dungeon_packets import append_damage_feedback,build_unit_powers

SPECS={0:(18110001,'shangshan_guard'),1:(16102001,'wuhen'),3:(13110001,'drinking_parry'),8:(19191001,'parry'),12:(11151301,'guard')}
NEAR=300
CLASS_POLICY='LOCAL current original ordinary NPC attack nonpiercing is counterable;near<=300cm/ranged>300cm;registered facts win'
SHANGSHAN_CLASS_POLICY=(f'LOCAL ordinary nonpiercing NPC attack is counterable;near<={SHANGSHAN_COUNTER_RANGE_CM}cm/'
 f'ranged>{SHANGSHAN_COUNTER_RANGE_CM}cm using original 18110401 reach;registered facts win')
SOURCE=Path(__file__).resolve().parent/'static/feature_resources/runtime_20261029_082307/skills.json'
SOURCE_SHA='a846fa8b1abc1e578dc83afb69212fad519e3ab218ccd640ba586a3fedeb4c2e';_SEAL=object()
def _hash(v):return hashlib.sha256(repr(_freeze(v)).encode()).hexdigest()

@dataclass(frozen=True)
class Guard:
 seal:object;owner:object;entry:object;scope:tuple;root:int;flow:int;generation:int;lease:dict;profile:str;cast:object

def guard(owner,e,context,*,state=None,at=None):
 spec=SPECS.get(e.profile['id'])
 if not spec or e.profile.get('_description_semantics_enabled')is not True:return None
 from native_career_event_read import get,values
 view=get(e,context);current,now,scope=values(e,context)
 if at is not None:
  if view is not None or not 0<=at<=now:raise ValueError('真人守势必须使用本次来袭报价时点')
  now=at
 if view is not None and state is not None and state!=view.state:raise ValueError('历史防御来源不能替换原捕获状态')
 ns=((current if state is None else state)or{}).get('career_semantics',{}).get(str(e.profile['id']),{})
 if e.profile['id']==1 and 16130002 in e.profile.get('skills',()):spec=(16130002,'jiandang_counter')
 s=ns.get('statuses',{}).get(spec[1])
 if not s or tuple(ns.get('scope',()))!=tuple(context.get('scope',()))or s.get('until',0)<=now:return None
 if s.get('source')!=spec[0]or spec[0]not in e.profile.get('skills',()):return None
 generation=s['generation']if spec[0]==16130002 else e.generation
 rolled=False
 wuhen=spec[0]==16102001
 if wuhen:
  if ns['profile']!=profile_fingerprint(e.profile):return None
  generation=s['generation']
  rolled=generation!=e.generation
  # The paid guard follows successfully installed entries until consumed or expired.
  if rolled and (generation>e.generation or not any(p['generation']==e.generation for p in e.issued.values())):return None
 if spec[0]==18110001:
  from native_zhenwu_visual_resources import shangshan_generation_matches
  generation=int(s['cast_key'].split(':')[1])
  if not shangshan_generation_matches(e,s,generation):return None
  rolled=generation!=e.generation
 candidates=[]
 for(root,flow),cast in owner.casts.items():
  if(root!=spec[0]or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
   or cast.get('entry_generation')!=generation or cast['created']>now):continue
  if wuhen and (flow!=s['flow'] or cast.get('wuhen_interruption')!=e.interruption_serial):continue
  if spec[0]==16130002 and (flow!=s['flow'] or ns.get('profile')!=profile_fingerprint(e.profile)):continue
  if e.profile['id']in(3,8,12)and(s.get('flow'),s.get('generation'))!=(flow,e.generation):continue
  if spec[0]==18110001 and s['cast_key']!=f'{root}:{generation}:{flow}':continue
  if rolled or wuhen:
   bound=cast['entry_scope']
   if (bound['actor'],bound['map_id'],bound['scene'],bound['instance'])!=scope:continue
  if spec[0]!=16130002 and not wuhen and not rolled and not any(p.get('root')==root and p.get('flow')==flow and p.get('generation')==e.generation
    and e.authorize(raw,event_read=view)is p for raw,p in e.issued.items()):continue
  candidates.append((flow,cast))
 if len(candidates)!=1:return None
 flow,cast=candidates[0];registry=bind(owner,e,context)
 return Guard(_SEAL,owner,e,registry.scope,spec[0],flow,e.generation if rolled else generation,copy.deepcopy(s),profile_fingerprint(e.profile),cast)

def incoming_facts(owner,e,context,*,skill,quote=None,state=None,incoming_source=None):
 out=copy.deepcopy(context);g=guard(owner,e,out,state=state)
 if g is None:return out
 registry=bind(owner,e,out)
 if incoming_source is None:t=selected(registry,out['attacker'])
 else:
  from native_dungeon_incoming_source import validate as validate_source
  t=validate_source(incoming_source,registry=registry)
  if t.actor!=out['attacker']:raise ValueError('只读来袭事实攻击者不符')
 if out.get('attacker_generation')!=t.generation:raise ValueError('Actual guard counter attacker lifetime required')
 if type(skill)is not int or skill<=0:raise ValueError('Actual original incoming skill required for counter')
 distance=math.dist(tuple(out['position'])[:3],t.physical[:3])
 registered=(t.before.get('attack_facts')or{}).get(str(skill),{})
 if type(registered)is not dict:raise ValueError('Registered original per-skill attack facts must be a dictionary')
 fields={}
 for key in('counterable','attack_is_ranged','pierces_immunity','pierces_control_immunity','attack_has_control'):
  value=registered.get(key,t.before.get(key))
  if value is not None and type(value)is not bool:raise ValueError('Registered counter fact must be explicit boolean')
  if value is not None:fields[key]=value
 pierce=fields.get('pierces_immunity',out.get('pierces_immunity',False))
 if type(pierce)is not bool:raise ValueError('Explicit or approved LOCAL immunity piercing classification required')
 ordinary=quote is None or quote.get('non_damaging')is False and quote.get('incoming_complete')is True
 fields.setdefault('counterable',ordinary and not pierce)
 shangshan=g.root==18110001
 near_limit,policy=(SHANGSHAN_COUNTER_RANGE_CM,SHANGSHAN_CLASS_POLICY) if shangshan else (NEAR,CLASS_POLICY)
 fields.setdefault('attack_is_ranged',distance>near_limit)
 fields.setdefault('pierces_immunity',pierce);fields.setdefault('pierces_control_immunity',out.get('pierces_control_immunity',False))
 fields.setdefault('attack_has_control',False) # Existing direct damage producer applies no control callback.
 out.update(fields);out.update(attack_distance=distance,counter_guard=dict(root=g.root,flow=g.flow,generation=g.generation,
  scope=g.scope,until=g.lease['until'],policy=policy),counter_classification_native_observed=False)
 origins=out.setdefault('fact_origins',{})
 for key in fields:origins[key]='actual registered combat owner attack_facts'if key in registered or type(t.before.get(key))is bool else policy
 return out

def pursuit_lease(e):
 if e.profile['id']!=0:return None
 lease=(e.state or{}).get('career_semantics',{}).get('0',{}).get('statuses',{}).get('shangshan_pursuit')
 return lease if lease and action_now(e)<lease['until'] else None

def pursuit_source(owner,e,scope):
 lease=pursuit_lease(e)
 if lease is None:return None
 from native_zhenwu_visual_resources import shangshan_generation_matches
 old=owner.casts.get((18110001,lease.get('owner_guard_flow')))
 paid_generation=lease.get('owner_guard_generation')
 if (not old or old.get('charged')is not True or old.get('entry_controller')!=id(e)
     or old.get('entry_generation')!=paid_generation or not shangshan_generation_matches(e,lease,paid_generation)
     or lease.get('source_profile_sha256')!=profile_fingerprint(e.profile)or tuple(lease.get('owner_scope',()))!=scope):
  return None
 receipt=(scope,lease['target'],lease['target_generation'],lease['original_incoming_event'])
 if getattr(e,'_career_incoming_receipts',{}).get(receipt,{}).get('installed'):return lease
 return None

def cast_facts(owner,e,context):
 """Actual uncharged second Shangshan request against its original attacker."""
 out=copy.deepcopy(context)
 if e.profile['id']!=0 or out.get('root')!=18110001:return out
 lease=pursuit_lease(e)
 if lease is None:return out
 root=18110001;flow=out.get('flow');cast=owner.casts.get((root,flow));scope=tuple(out.get('scope',()))
 if(not cast or cast.get('charged')is not False or cast['request']['spell_id']!=root or cast['request']['request_flow']!=flow
  or pursuit_source(owner,e,scope) is None):
  raise ValueError('Actual committed same-profile Shangshan pursuit source required')
 t=selected(bind(owner,e,out),out.get('target'))
 if(t.actor!=lease.get('target')or t.generation!=lease.get('target_generation')
  or cast['request'].get('selected_target_id')not in(0,t.actor)):raise ValueError('Original pursuit attacker lifetime/selection changed')
 from native_zhenwu_mechanics import SHANGSHAN_PURSUIT_RANGE_CM,SHANGSHAN_PURSUIT_HEIGHT_CM,SHANGSHAN_PURSUIT_STOP_CM
 origin=out['position'];destination=t.physical;distance=math.dist(origin[:3],destination[:3])
 if (origin[3]!=destination[3] or abs(origin[2]-destination[2])>SHANGSHAN_PURSUIT_HEIGHT_CM
     or distance>SHANGSHAN_PURSUIT_RANGE_CM):
  raise ValueError('上善追打目标超出原射程、高差或场景层')
 out.update(pursuit_owner_eligible=True,pursuit_target_generation=t.generation,pursuit_already_near=distance<=SHANGSHAN_PURSUIT_STOP_CM)
 out.setdefault('fact_origins',{})['pursuit_owner_eligible']='actual paid guard, installed incoming receipt and original 18110201 selection'
 return out

@lru_cache(maxsize=1)
def _prefixes():
 raw=SOURCE.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise ValueError('Original counter coefficient prefix source changed')
 sources={18110201,SHANGSHAN_COUNTER,19170201}
 rows={r['id']:r for r in json.loads(raw)['rows']if r.get('id')in sources}
 if set(rows)!=sources:raise ValueError('Original pursuit or counter numeric source unavailable')
 return rows

def _catalog(e,root):
 leaf=SHANGSHAN_COUNTER if root==18110001 else 19170201
 if root==19191001 and leaf not in e.profile['skills']:raise ValueError('Approved eagle counter numeric source must currently be learned')
 captured=_prefixes()[leaf];words=captured['words'];f32=lambda i:struct.unpack('<f',struct.pack('<I',words[i]))[0]
 if words[24]<=0 or not any(words[i]for i in(25,26,28)):raise ValueError('Positive original counter numeric words required')
 data=catalog_from_profile(e.profile);node=_raw_node(e.row(root));data['nodes'][str(root)]=node
 original=copy.deepcopy(node.get('declared_subskills',[]));node['declared_subskills']=[*original,leaf]
 selection=copy.deepcopy(node.get('selection')or{})
 if not selection.get('range')and not selection.get('distanceMax'):selection.update(range=500,distanceMin=0,distanceMax=500)
 data['nodes'][str(leaf)]=dict(id=leaf,fields=dict(m_eLifeDamageType=words[24],m_nLifeDamageValue=words[25],
  m_fLifeDamageFactor=f32(26),m_fLifeDamageParam=f32(27),m_fGongLiDamageFactor=f32(28)),
  selection=selection,declared_subskills=[],has_logic=False,functions={},cost_mp=0,cooldown={},
  original_skill_word4=words[4],source='numeric-only original captured prefix;native callback unknown')
 policy=dict(command_root=root,coefficient_leaf=leaf,source_file=str(SOURCE.name),source_sha256=SOURCE_SHA,
  source_definition=captured['definition'],source_words24_29=words[24:29],original_command_children=original,
  policy='Original 18110301 single-target counter child 18110501 numeric fields'if root==18110001 else'LOCAL original currently learned Yingji19170201 coefficient for described eagle retaliation',
  original_callback_recovered=False,hidden_skill_learned=False,original_ai_mapping_recovered=False)
 return data,leaf,policy

def shangshan_counter_blocker(source_state,source,target,now,*,target_state=None):
 """Original PreCast/NeedsStatus of 18110501 on this contact's Buffs."""
 own=source_state['buffs'].get(str(source),{})
 roll=own.get('1059')
 if roll and now<roll['until']:return 1059
 marker=own.get('180002')
 if marker and marker['source']==source and now<marker['until']:return 180002
 other=source_state if target_state is None else target_state
 dodge=other['buffs'].get(str(target),{}).get('161140')
 if dodge and now<dodge['until']:return 161140
 return None

@dataclass(frozen=True)
class CounterPlan:
 seal:object;defence:object;guard:object;target:object;batch:object;before_state:dict;state:dict;actions:tuple
 store:object;powers:dict;quotes:tuple;packets:tuple;applied:tuple;deaths:tuple;rng_before:object;rng_after:object;signature:str
 extra_targets:tuple=()
 def __deepcopy__(self,memo):return self
def _signature(p):return _hash(dict(defence=(id(p.defence),p.defence.skill,p.defence.flow,p.defence.attack_quote),
 guard=(id(p.guard.owner),id(p.guard.entry),id(p.guard.cast),p.guard.scope,p.guard.root,p.guard.flow,p.guard.generation,p.guard.lease,p.guard.profile),
 target=(p.target.actor,p.target.generation,p.target.before),batch=(p.batch.before_namespace,p.batch.after_namespace,p.batch.actions_blob),
 extra_targets=[(t.actor,t.generation,t.before)for t in p.extra_targets],
 before=p.before_state,state=p.state,actions=p.actions,store=asdict(p.store),powers=p.powers,quotes=p.quotes,
 packets=[v.hex()for v in p.packets],applied=p.applied,deaths=p.deaths,rng=(p.rng_before,p.rng_after)))

def prepare(defence,batch,state,context,actions):
 """Before original ActionOwner.prepare;returns detached actual counter only."""
 from native_career_incoming import Controller
 if type(defence)is not Controller:raise ValueError('Actual original incoming Controller required')
 defence._validate_owner();e=defence.entry;o=defence.owner;quote=defence.attack_quote
 if quote is None:return None
 batch.validate(e.profile,defence._base_state,context)
 if state!=batch.apply_to_state(defence._base_state):raise ValueError('Exact incoming candidate namespace required for counter')
 g=(defence.player_guard if defence.player_source is not None and e.profile['id']==0
    else guard(o,e,context,state=defence._base_state))
 if g is None:return None
 requested=[];remaining=[]
 for a in actions:
  is_counter=(g.root in(16102001,16130002)and a['kind']=='counter_skill_request'and a.get('cause_skill')==g.root
   or g.root==18110001 and a['kind']=='delegate_mechanic'and a.get('feature')=='shangshan.counter'
   or g.root==13110001 and a['kind']=='sequence_request'and a.get('branch')=='parry_counter'
   or g.root==19191001 and a['kind']=='entry_branch'and a.get('stage')=='eagle_counter')
  (requested if is_counter else remaining).append(copy.deepcopy(a))
 statuses=state.get('career_semantics',{}).get(str(e.profile['id']),{}).get('statuses',{})
 pursuit=statuses.get('shangshan_pursuit')if g.root==18110001 else None
 old_pursuit=defence._base_state.get('career_semantics',{}).get('0',{}).get('statuses',{}).get('shangshan_pursuit')
 pursuit_new=bool(pursuit and not old_pursuit and pursuit.get('target')==defence.attacker.actor)
 # 真人的反向命中由另一连接执行，近身分支仍以原受击批次为准。
 near_counter=g.root==18110001 and any(a['kind']=='delegate_mechanic'and a.get('feature')=='shangshan.counter'for a in batch.actions)
 brace=near_counter and (pursuit_new or pursuit and pursuit.get('owner_guard_flow')==g.flow
  and pursuit.get('owner_guard_generation')==g.cast['entry_generation'] and tuple(pursuit.get('owner_scope',()))==g.scope)
 if not requested and not pursuit_new and not brace:return None
 if(len(requested)>1 or context.get('hit')is not True or requested and context.get('counterable')is not True):raise ValueError('One actual connected counterable original NPC event required')
 t=selected(defence.registry,defence.attacker.actor)
 if context.get('target')!=t.actor or quote['caster']!=t.actor or quote['target']!=e.actor:raise ValueError('Actual incoming counter target changed')
 row=requested[0]if requested else{}
 if g.root in(13110001,19191001)and(row.get('flow'),row.get('generation'))!=(g.flow,g.generation):raise ValueError('Original charged parry branch source changed')
 if requested and g.root==18110001 and row.get('accepted_owner_cast')!=g.lease['cast_key']:raise ValueError('Actual Shangshan counter source changed')
 blocker=(shangshan_counter_blocker(defence._base_state,e.actor,t.actor,context['now'])
          if near_counter and defence.player_source is None else None)
 if blocker is not None:
  requested.clear()
  remaining=[a for a in remaining if a.get('feature') not in ('shangshan.counter_control','shangshan.jingangsui_backstep')]
 after=copy.deepcopy(state)
 if pursuit_new:
  window=after['career_semantics']['0']['statuses']['shangshan_pursuit']
  window.update(target_generation=t.generation,
   owner_guard_flow=g.flow,owner_guard_generation=g.cast['entry_generation'],owner_scope=g.scope,
   source_profile_sha256=g.profile,original_incoming_event=context['event_id'],source_policy='actual charged guard/installed incoming target lifetime')
  if g.generation!=g.cast['entry_generation']:window['roll_entry']=g.lease['roll_entry']
 brace_action=None
 if pursuit_new or brace:
  event=after['career_semantics']['0']['statuses']['shangshan_pursuit']['original_incoming_event']
  brace_action=dict(kind='zhenwu_shangshan_pursuit_buffs',source_root=g.root,
   incoming_event=event,active=True,new_window=pursuit_new,near_counter=bool(brace),
   counter_target=t.actor,counter_is_player=defence.player_source is not None,
   brace_target_control=bool(brace and defence.player_source is None and any(
    a.get('feature')=='shangshan.counter_control' and a['kind']=='control' for a in batch.actions)))
  remaining.append(brace_action)
 powers={i:(v,m)for i,v,m in batch.after_powers};draft=copy.deepcopy(o.store.state)
 rng_before=o.rng.getstate();rng=random.Random();rng.setstate(rng_before);packets=[];quotes=[];applied=[];deaths=[];extra_targets=()
 from native_dungeon_heloumingyue_combat import begin as begin_heloumingyue
 document=begin_heloumingyue(o,draft)if context.get('_heloumingyue_hit')is not None else None
 if document is not None:document.authorize_incoming(context['_heloumingyue_hit'])
 receipt='guard-counter:'+_hash((g.scope,g.root,g.flow,g.generation,context['event_id'],t.actor,t.generation))
 if not requested:
  applied.append(dict(kind='owned_shangshan_pursuit_window'if pursuit_new else'owned_shangshan_counter_brace',
   source_root=g.root,target=t.actor,generation=t.generation,receipt=receipt))
  if blocker is not None:
   applied.append(dict(kind='shangshan_counter_child_blocked',source_root=g.root,child=SHANGSHAN_COUNTER,buff=blocker))
 elif g.root==13110001:
  # 格反原文只有闪躲和击飞。成功控制是命中事实，不借虎尾系数添加伤害。
  radius=500
  origin=context['position'];direction=g.cast['request']['caster_direction'];connected=[]
  for candidate in within(defence.registry,origin,radius):
   dx=candidate.physical[0]-origin[0];dy=candidate.physical[1]-origin[1]
   if dx*math.cos(direction)+dy*math.sin(direction)<-1e-9:continue
   if(candidate.before.get('control_immune')is True or candidate.before.get('super_armor')is True or candidate.before.get('superarmor')is True
      or action_now(e)<candidate.before.get('super_armor_until',0)):continue
   connected.append(candidate)
  facts=dict(context,root=g.root,flow=g.flow,generation=g.generation,ordinal=1,
   powers=dict(powers),branch='parry_counter',target_count=len(connected),is_counterattack=True)
  builder=Builder(e.profile,after,facts)
  for candidate in connected:
   builder.add('hit',target=candidate.actor,target_generation=candidate.generation,
    target_is_boss=defence.registry.private,target_is_player=False,hit=True,damage=0,killed=False,
    event_id=context['event_id']+':drinking-control:'+str(candidate.actor))
  counter_batch=builder.finish();after=counter_batch.apply_to_state(after)
  powers={i:(v,m)for i,v,m in counter_batch.after_powers}
  remaining=[a for a in remaining if not(a['kind']=='area_multiplier_request'and a.get('source_root')==g.root)]
  remaining.extend(counter_batch.actions)
  applied.append(dict(kind='owned_drinking_control_counter',source_root=g.root,receipt=receipt,
   actual_control_targets=[v.actor for v in connected],radius_cm=radius,
   policy='LOCAL current cast forward half-volume;500cm radius, Pojun1000cm;successful original NPC-control lock only;no HP counter damage',
   native_counter_animation_verified=False))
 elif g.root in(16102001,16130002):
  if row.get('no_extra_damage_guessed')is not True:raise ValueError('Wuhen has no described additional damage source')
  packets.append(build_cast_visual_probe(g.root,e.actor,g.flow,routine=0x101))
  applied.append(dict(kind='owned_wuhen_counter',source_root=g.root,receipt=receipt,no_extra_damage_guessed=True))
 else:
  facts=copy.deepcopy(context);facts.update(root=g.root,flow=g.flow,generation=g.generation,ordinal=1,
   event_id=context['event_id']+':counter',powers=dict(powers),is_counterattack=True,branch='eagle_counter',
   accepted=True,damage_source_actor=e.actor,derived_event=True,career_derived_event=True)
  builder=Builder(e.profile,after,facts);before_damage=builder.add('before_damage');instant=[]
  counter_values=dict(builder.modifiers)
  for action in before_damage.actions:
   if(action['kind']=='combat_stat_modifier'and 'seconds'not in action and 'duration'not in action
    and(action.get('exact_component_only')is True or action.get('passive_skill')in e.profile.get('skills',()))):
    for field in('external_attack_multiplier','internal_attack_multiplier'):
     if field in action:counter_values[field]=counter_values.get(field,1)*action[field]
    instant.append(action)
  data,leaf,policy=_catalog(e,g.root)
  caster=player_from_profile(e.profile,e.actor,hp=powers[0],dingli=powers.get(3),position=context['position'])
  clone=copy.copy(e);clone._career_mirror_source=e;clone.state=copy.deepcopy(after);caster=clone.modify_combatant(caster)
  from native_longshou_party import SharedNpcTarget
  shared=type(t)is SharedNpcTarget
  if shared:npc=o._npc(t.before)
  elif defence.registry.private:npc=o._npc(t.node)
  else:
   from world_mob_combat import _mob,_context
   npc=_mob(t.before,_context(o.state),generation=t.generation,service_actor_ids=defence.registry.service_ids)
  npc=clone.modify_combatant(npc)
  if document is not None:npc=document.project(npc)
  from native_career_target_conditions import amplify as target_condition_damage
  counter_mods=target_condition_damage(e,t.actor,counter_values,registry=defence.registry)
  math_=bind_math(counter_mods,actor=e.actor,target=t.actor,root=g.root,skill=leaf,scope=g.scope,
   flow=g.flow,generation=g.generation,phase='actual-paid-guard-counter')
  plan=quote_attack(g.root,caster,npc,policy=POLICY,rng=rng,catalog_data=data,resolved_spell=leaf,aggregate_combo=False,career_modifiers=math_,now=action_now(e))
  plan.update(source_career_root=g.root,coefficient_from_root=g.root,derived_event=True,trigger_recursive=False,counter_source_policy=policy)
  if g.root==18110001:
   if brace_action is not None and plan['killed']:brace_action['brace_target_control']=False
   for action in remaining:
    if action.get('feature')!='shangshan.counter_control':continue
    if plan['killed']:remaining.remove(action)
    else:
     from native_zhenwu_visual_resources import SHANGSHAN_COUNTER_TARGET_BUFFS
     action.update(original_counter_defender=True,seconds=SHANGSHAN_COUNTER_TARGET_BUFFS[0][1]/1000)
    break
  actual_hit=any(h['hit']for h in plan['hits'])
  if actual_hit:builder.add('hit',hit=True,damage=plan['damage'],killed=plan['killed'],critical=any(h['critical']for h in plan['hits']))
  counter_batch=builder.finish();after=counter_batch.apply_to_state(after);powers={i:(v,m)for i,v,m in counter_batch.after_powers}
  for action in counter_batch.actions:
   if action in instant:continue
   if(g.root==19191001 and action['kind']=='area_damage_request'and action.get('coefficient_leaf')==19170201
    and action.get('exclude_primary_target')is True and action.get('radius_cm')==500):
    extra_targets=tuple(sorted((v for v in within(defence.registry,t.physical,500)if v.actor!=t.actor),key=lambda v:v.actor))
    applied.append(dict(kind='owned_counter_area_selection',source_root=g.root,center=t.actor,radius_cm=500,
     actual_extra_targets=len(extra_targets),target_ids=[v.actor for v in extra_targets],excluded_original_target=True,
     policy='actual same-layer registered targets within500cm of original attacker;original learned19170201 coefficients;no recursive hit callbacks'))
   else:remaining.append(action)
  # Current prose grants20 on successful parry;TALANG refresh/control remains
  # conditioned on an actual eagle hit. A miss is not fabricated into a hit.
  if g.root==19191001 and not actual_hit:
   cur,mx=powers[9];powers[9]=(min(mx,cur+20),mx)
   applied.append(dict(kind='owned_parry_resource',source_root=g.root,amount=20,actual_counter_hit=False,policy='current description successful parry20;no fabricated hit/CD refresh'))
  visual=19170201 if g.root==19191001 else g.root
  packet=build_cast_visual_probe(visual,e.actor,g.flow,routine=0x101)
  q=dict(context=dict(owner=e.actor,map_id=g.scope[1],scene=g.scope[2]),receipt=receipt,target=t.actor,generation=t.generation,
   template_id=t.before.get('template_id'),expected_position=t.physical,damage_plan=plan,
   death_token=f'{g.scope[2]}:{t.actor}:{t.generation}'if plan['killed']else None,derived_event=True,resources_consumed=False,rewards=None)
  quotes.append(q)
  if shared:
   if tuple(t.before['hp'])!=tuple(plan['expected_hp']):raise ValueError('Shared counter NPC HP snapshot changed')
  elif defence.registry.private:
   ins=draft.travel['instance'];saved=ins['hp'].get(str(t.actor))
   if tuple(saved or())!=tuple(plan['expected_hp']):raise ValueError('Actual counter private HP CAS changed')
   ins['hp'][str(t.actor)]=list(plan['new_hp'])
  else:
   from native_family_npc_combat import owns_attack
   if g.root not in(18110001,19191001) or not owns_attack(o,t,context['event_id'],defence.flow):
    raise ValueError('Public guard counter requires the original family NPC attack')
  if plan['killed']:deaths.append(dict(receipt=receipt,target=t.actor,generation=t.generation,
   private=defence.registry.private and not shared,shared=shared,quote=q,requires_existing_death_owner=True))
  applied.append(dict(kind='owned_guard_counter_damage',source_root=g.root,receipt=receipt,coefficient_policy=policy,native_counter_animation_verified=False))
  for target in extra_targets:
   # Selection is centered on the struck NPC, so the secondary may be more
   # than500cm from the player. Extend only this sealed quote's scalar reach;
   # keep the actual player origin and original19170201 damage fields.
   splash_data=copy.deepcopy(data)
   distance=math.dist(context['position'][:3],target.physical[:3])
   reach=math.ceil(distance)+1
   for sid in(g.root,leaf):
    splash_data['nodes'][str(sid)]['selection'].update(distanceMin=0,distanceMax=reach,range=reach)
   if type(target)is SharedNpcTarget:npc=o._npc(target.before)
   elif defence.registry.private:npc=o._npc(target.node)
   else:
    from world_mob_combat import _mob,_context
    npc=_mob(target.before,_context(o.state),generation=target.generation,service_actor_ids=defence.registry.service_ids)
   npc=clone.modify_combatant(npc)
   mods=target_condition_damage(e,target.actor,counter_values,registry=defence.registry)
   math_=bind_math(mods,actor=e.actor,target=target.actor,root=g.root,skill=leaf,scope=g.scope,
    flow=g.flow,generation=g.generation,phase='actual-paid-guard-counter-splash:'+str(target.actor))
   splash=quote_attack(g.root,caster,npc,policy=POLICY,rng=rng,catalog_data=splash_data,
    resolved_spell=leaf,aggregate_combo=False,career_modifiers=math_,now=action_now(e))
   splash.update(source_career_root=g.root,coefficient_from_root=g.root,derived_event=True,trigger_recursive=False,
    counter_source_policy=policy,counter_splash=dict(center_actor=t.actor,center_position=t.physical,radius_cm=500,
     excluded_primary=True,original_permission_root=g.root,coefficient_leaf=leaf))
   extra_receipt=receipt+':'+str(target.actor)
   q=dict(context=dict(owner=e.actor,map_id=g.scope[1],scene=g.scope[2]),receipt=extra_receipt,
    target=target.actor,generation=target.generation,template_id=target.before.get('template_id'),
    expected_position=target.physical,damage_plan=splash,
    death_token=f'{g.scope[2]}:{target.actor}:{target.generation}'if splash['killed']else None,
    derived_event=True,resources_consumed=False,rewards=None)
   if type(target)is SharedNpcTarget:
    if tuple(target.before['hp'])!=tuple(splash['expected_hp']):raise ValueError('Shared counter splash HP snapshot changed')
   elif defence.registry.private:
    saved=draft.travel['instance']['hp'].get(str(target.actor))
    if tuple(saved or())!=tuple(splash['expected_hp']):raise ValueError('Actual counter splash private HP CAS changed')
    draft.travel['instance']['hp'][str(target.actor)]=list(splash['new_hp'])
   quotes.append(q)
   if splash['killed']:
    deaths.append(dict(receipt=extra_receipt,target=target.actor,generation=target.generation,
     private=defence.registry.private and type(target)is not SharedNpcTarget,shared=type(target)is SharedNpcTarget,
     quote=q,requires_existing_death_owner=True))
   # No Builder.hit on secondary targets: the original counter consumes one
   # guard,awards20 once,and cannot recursively create another splash.
  feedback=[damage_row(q['target'],q['damage_plan'])for q in quotes if q['damage_plan']['damage']]
  if (g.root==18110001 and plan['damage'] and not context['attacker_super_armor']
     and any(a.get('original_counter_defender')is True for a in remaining)
     and not(t.before.get('control_immune')is True or t.before.get('super_armor')is True
          or t.before.get('superarmor')is True or context['now']<t.before.get('super_armor_until',0))):
   from native_zhenwu_target_visuals import shangshan_counter_hit
   packet=shangshan_counter_hit(plan,g.flow,context['position'],t.physical)
  elif feedback:packet=append_damage_feedback(packet,feedback)
  packets.append(packet)
  packets.extend(build_unit_powers(q['target'],hp=q['damage_plan']['new_hp'],dingli=q['damage_plan']['new_dingli'])for q in quotes[1:])
 if defence.registry.private:draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
 changes={i:v for i,v in powers.items()if v!={j:(cur,mx)for j,cur,mx in batch.after_powers}[i]}
 for i,v in changes.items():
  if i in(0,1,4):draft.powers[i]=v
 p=CounterPlan(_SEAL,defence,g,t,batch,copy.deepcopy(state),after,tuple(remaining),draft,changes,tuple(quotes),tuple(packets),tuple(applied),tuple(deaths),rng_before,rng.getstate(),'',extra_targets)
 return replace(p,signature=_signature(p))

def validate(p):
 if type(p)is not CounterPlan or p.seal is not _SEAL or p.signature!=_signature(p):raise ValueError('Sealed current owned guard counter required')
 p.defence._validate_owner();validate_target(p.target)
 for target in p.extra_targets:validate_target(target)
 if any(a['kind']=='owned_counter_area_selection'for a in p.applied):
  current_targets=tuple(sorted((v for v in within(p.defence.registry,p.target.physical,500)if v.actor!=p.target.actor),key=lambda v:v.actor))
  if[(t.actor,t.generation,t.before)for t in current_targets]!=[(t.actor,t.generation,t.before)for t in p.extra_targets]:
   raise ValueError('Counter splash target membership changed before Store')
 current=guard(p.guard.owner,p.guard.entry,p.defence.context,state=p.defence._base_state)
 if(current is None or current.cast is not p.guard.cast or current.profile!=p.guard.profile or current.lease!=p.guard.lease
  or p.guard.owner.rng.getstate()!=p.rng_before):raise ValueError('Actual guard counter source/lease/RNG changed')
 return True

def compose_action(p,action):
 validate(p)
 import native_career_action_owner as a
 a.validate(action,cooldowns=p.guard.owner.cooldowns)
 if(action.owner is not p.guard.owner or action.controller is not p.guard.entry or action.scope!=p.guard.scope
  or action.rng_before!=p.rng_before or action.rng_after is None):raise ValueError('Counter must join original one ActionOwner transaction')
 targets={t.actor:t for t in action.targets};nodes=dict(action.private_nodes);world=action.after_world_state
 if not action.registry.private:
  from world_mob_combat import apply_quote
  for quote in p.quotes:
   world,_=apply_quote(world,quote)
 counter_targets={t.actor:t for t in(p.target,*p.extra_targets)}
 counter_plans={q['target']:q['damage_plan']for q in p.quotes}
 for actor,plan in counter_plans.items():
  t=counter_targets[actor];targets[t.actor]=t;plans=[q['damage_plan']for q in action.quotes if q['target']==t.actor]
  last=plans[-1]if plans else plan
  if not action.registry.private:continue
  from native_dungeon_combat import healed_hp,final_quoted_hp
  from native_longshou_party import SharedNpcTarget
  hp=tuple(last['new_hp'])if type(t)is SharedNpcTarget else final_quoted_hp(action,t.actor)
  if hp!=tuple(last['new_hp'])and not healed_hp(action,t.actor,hp):raise ValueError('Same-Store counter final NPC HP differs')
  node=copy.deepcopy(nodes.get(t.actor,t.before));node.update(hp=hp,dingli=tuple(last['new_dingli']),aggro=True);nodes[t.actor]=node
 power=dict(p.powers);power.update(dict(action.power_changes))
 counter_hit=struct.pack('>II',0x15f,SHANGSHAN_COUNTER)
 lead=tuple(raw for raw in p.packets if raw[8:16]!=counter_hit)
 visuals=tuple(raw for raw in p.packets if raw[8:16]==counter_hit)
 out=replace(action,targets=tuple(targets.values()),private_nodes=tuple(nodes.items()),quotes=p.quotes+action.quotes,
  after_world_state=world,
  store_patch_base=copy.deepcopy(p.guard.owner.store.state),
  packets=lead+action.packets+visuals,applied=p.applied+action.applied,death_requests=p.deaths+action.death_requests,
  power_changes=tuple(sorted(power.items())),payload_sha256='')
 return replace(out,payload_sha256=a._fingerprint(out))
