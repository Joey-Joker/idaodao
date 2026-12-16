"""Owned Wanxiang guard/counter on the original Incoming/ActionOwner Store.

Uses the actual learned BASIC first input11160002 numeric prefix,not the
multi-leaf BASIC command or a hidden C2S permission. Native counter/fifth-form
animation callbacks remain unrecovered. Missing duration/radius values below
are explicitly the reviewed LOCAL rules,not original server parameters.
"""
from dataclasses import dataclass,replace,asdict
import copy,hashlib,math,random
from native_career_state_patch import _freeze
from native_career_mechanic_state import profile_fingerprint
from native_career_mechanic_dispatch import Builder
from native_career_target_registry import bind,selected,within,validate as validate_target
from native_dungeon_damage import catalog_from_profile,_raw_node,player_from_profile,quote_attack,POLICY as DAMAGE_POLICY,damage_row
from native_career_damage_modifiers import bind as bind_math
from skill_protocol import build_cast_visual_probe
from native_dungeon_packets import append_damage_feedback

ROOT=11160101;BASIC=11160001;FIRST=11160002;POJUN=11160201;GUAN=11160901
STAMP='_owned_wanxiang_guard';RANMO='owned_guard_ranmo:';POLICY='LOCAL real paid Wanxiang guard-counter transaction v1'
_SEAL=object();WUQU=11414200;PJ=11414300;QISHA=11414100

def _hash(value):return hashlib.sha256(repr(_freeze(value)).encode()).hexdigest()
def _own(state):return(state or{}).get('career_semantics',{}).get('13',{})
def enabled(e):return e.profile.get('_description_semantics_enabled')is True and e.profile['id']==13 and ROOT in e.profile['skills']
def forms(e):
 from native_wanxiang_original_core_knacks import _forms
 return _forms(e.profile)

def adapt(e,plan,context,actions):
 """Before Sequence seal:stamp only the actual new ordinary guard Cast."""
 if not enabled(e):return plan
 # A new accepted Cast revokes the old reactive sequence. Detached only: the
 # old guard survives an IO failure of this new Cast's original Store.
 if plan.get('spell')!=ROOT:
  previous=_own(plan.get('state')).get('statuses',{}).get('guard')
  if previous and STAMP in previous:
   plan=copy.deepcopy(plan);_own(plan['state'])['statuses'].pop('guard',None)
 if plan.get('spell')==GUAN:
  owner=getattr(e,'_career_cast_owner',None)
  if owner is None:return plan
  bonus=ranmo_range_bonus(owner,e,context)
  if not bonus:return plan
  cast=owner.casts.get((GUAN,plan['flow']))
  if(not cast or cast.get('charged')is not False or cast['request']['spell_id']!=GUAN
   or cast['request']['request_flow']!=plan['flow']or cast['request']['selected_target_id']!=context['target']
   or plan['generation']!=e.generation+1):raise ValueError('Actual selected Guan paid request required')
  out=copy.deepcopy(plan)
  for stage in out['stages']:
   old=copy.deepcopy(stage['row']['selection']);maximum=old['distanceMax']or old['range']
   if type(maximum)not in(int,float)or maximum<=0:raise ValueError('Original Guan positive range required')
   stage['row']['selection']['distanceMax']=maximum+bonus
   stage['row']['_owned_guard_ranmo_range']=dict(original_selection=old,extra_cm=bonus,source_root=ROOT,
    target=context['target'],mark=copy.deepcopy(_own(e.state)['statuses'][RANMO+str(context['target'])]),
    policy='Original634Wuqu current description6m;installed actual guard counter mark;stacks with distinct636Wuqu source')
  return out
 if plan.get('spell')!=ROOT:return plan
 own=_own(plan['state']);guard=own.get('statuses',{}).get('guard')
 if guard is None:
  fifth=[a for a in actions if a['kind']=='followup_damage'and a.get('coefficient_from_root')==POJUN]
  if not fifth or QISHA in forms(e):return plan
  owner=getattr(e,'_career_cast_owner',None);cast=owner.casts.get((ROOT,plan['flow']))if owner else None
  if(len(fifth)!=1 or fifth[0].get('multiplier')!=2 or not cast or cast.get('charged')is not False
   or plan['generation']!=e.generation+1):raise ValueError('Actual new paid Wanxiang fifth Cast required')
  out=copy.deepcopy(plan)
  proof=dict(root=ROOT,flow=plan['flow'],generation=plan['generation'],actor=e.actor,scope=list(plan['scope']),
   profile=profile_fingerprint(e.profile),policy='LOCAL actual four-point/manual fifth;learned Pojun2x;player-centered500cm')
  out['_owned_wanxiang_fifth']=proof
  _own(out['state'])['statuses']['owned_wanxiang_fifth']=dict(proof,source=ROOT,until=context['now']+3)
  return out
 owner=getattr(e,'_career_cast_owner',None);cast=None if owner is None else owner.casts.get((ROOT,plan['flow']))
 if(owner is None or owner.c.active[0].entry_skills is not e or owner.c.profile is not e.profile
  or owner.mall.actor!=e.actor or not cast or cast.get('charged')is not False
  or cast['request']['spell_id']!=ROOT or cast['request']['request_flow']!=plan['flow']
  or plan['scope']!=tuple(context['scope'])or plan['generation']!=e.generation+1
  or QISHA in forms(e)or guard.get('stage')!=min(4,context['powers'][10][0]+1)
  or guard.get('source')!=ROOT or guard.get('active_at')!=context['now']):raise ValueError('Actual new ordinary Wanxiang guard Cast required')
 out=copy.deepcopy(plan);g=_own(out['state'])['statuses']['guard']
 g[STAMP]=dict(root=ROOT,flow=plan['flow'],generation=plan['generation'],actor=e.actor,scope=list(plan['scope']),
  profile=profile_fingerprint(e.profile),initial_stage=g['stage'],policy=POLICY)
 return out

@dataclass(frozen=True)
class Guard:
 seal:object;owner:object;entry:object;scope:tuple;cast:object;lease:dict;stamp:dict;profile:str
 def __deepcopy__(self,memo):return self

def guard(owner,e,context,*,state=None):
 if not enabled(e)or QISHA in forms(e):return None
 from native_career_event_read import get,values
 view=get(e,context);current,now,entry_scope=values(e,context)
 if view is not None and state is not None and state!=view.state:raise ValueError('历史防御来源不能替换原捕获状态')
 own=_own(current if state is None else state);g=own.get('statuses',{}).get('guard');scope=tuple(context['scope'])
 if not g or now>=g.get('until',0):return None
 meta=g.get(STAMP)
 if(type(meta)is not dict or meta.get('policy')!=POLICY or meta.get('root')!=ROOT or meta.get('actor')!=e.actor
  or meta.get('scope')!=list(scope)or own.get('scope')!=list(scope)or meta.get('profile')!=profile_fingerprint(e.profile)
  or meta.get('generation')!=e.generation or g.get('source')!=ROOT or g.get('stage')not in(1,2,3,4)):
  raise ValueError('Actual original Wanxiang guard source/scope/generation required')
 cast=owner.casts.get((ROOT,meta['flow']))
 if(owner.c.active[0].entry_skills is not e or owner.c.profile is not e.profile or owner.mall.actor!=e.actor
  or not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
  or cast.get('entry_generation')!=meta['generation']or cast['created']>now):raise ValueError('Original paid Wanxiang guard receipt required')
 source=(cast.get('entry_scope')or{})
 if tuple(source.get(k)for k in('actor','map_id','scene','instance'))!=scope:raise ValueError('Actual guard original scene changed')
 if not any(p.get('root')==ROOT and p.get('flow')==meta['flow']and p.get('generation')==e.generation
  and e.authorize(raw,event_read=view)is p for raw,p in e.issued.items()):raise ValueError('Original Wanxiang issued Cast was revoked')
 return Guard(_SEAL,owner,e,scope,cast,copy.deepcopy(g),copy.deepcopy(meta),profile_fingerprint(e.profile))

def pre_quote_values(defence,values,context):
 """Only an actual current frontal original NPC quote gets100percent block."""
 g=guard(defence.owner,defence.entry,context,state=defence._base_state)
 if g is None or context.get('incoming_front')is not True:return values
 out=dict(values);out['block_chance_override']=1.;return out

def _catalog(e,leaf):
 if BASIC not in e.profile['skills']or POJUN not in e.profile['skills']:raise ValueError('Actual Wanxiang learned numeric roots required')
 groups=e.data['entries'][BASIC].get('input_groups',())
 if not groups or list(groups[0])!=[FIRST]:raise ValueError('Exact original Wanxiang first basic input required')
 row=e.stage_row(BASIC,FIRST)if leaf==FIRST else e.row(POJUN)
 from native_entry_skills import damaging
 if leaf not in(FIRST,POJUN)or row['id']!=leaf or not damaging(row):raise ValueError('Original single positive counter numeric row required')
 data=catalog_from_profile(e.profile);base=_raw_node(e.row(ROOT));num=_raw_node(row)
 base.update(fields=copy.deepcopy(num['fields']),has_logic=False,functions={},declared_subskills=[],
  selection=dict(distanceMin=0,distanceMax=2500,range=2500))
 base['source']=POLICY+';numeric-only original'+str(leaf)+';native counter callback unknown'
 data['nodes'][str(ROOT)]=base
 return data,dict(source_root=BASIC if leaf==FIRST else POJUN,source_leaf=leaf,
  original_words24_29=row['words'][24:29],original_definition=row.get('definition'),
  policy='LOCAL learned basic first input for flying ink'if leaf==FIRST else'LOCAL existing learned Pojun2x fifth-form rule',
  hidden_skill_learned=False,native_counter_callback_recovered=False)

@dataclass(frozen=True)
class Plan:
 seal:object;defence:object;guard:object;batch:object;state:dict;actions:tuple;store:object;powers:dict
 targets:tuple;quotes:tuple;packets:tuple;applied:tuple;deaths:tuple;rng_before:object;rng_after:object;signature:str
 jiuchi:object=None
 def __deepcopy__(self,memo):return self

def _signature(p):return _hash((id(p.defence),id(p.guard.cast),p.guard.scope,p.guard.lease,p.guard.stamp,p.guard.profile,
 p.defence.attack_quote,p.state,p.actions,asdict(p.store),p.powers,[(t.actor,t.generation,t.before)for t in p.targets],
 p.quotes,[v.hex()for v in p.packets],p.applied,p.deaths,p.rng_before,p.rng_after,p.jiuchi.fingerprint()if p.jiuchi is not None else None))

def prepare(defence,batch,state,context,actions):
 """Pure original NPC event; all quoted effects join its one final Store."""
 from native_career_incoming import Controller
 if type(defence)is not Controller:raise ValueError('Actual original incoming Controller required')
 defence._validate_owner();e=defence.entry;o=defence.owner
 if not enabled(e)or defence.attack_quote is None:return None
 batch.validate(e.profile,defence._base_state,context)
 if state!=batch.apply_to_state(defence._base_state):raise ValueError('Exact incoming namespace required')
 g=guard(o,e,context,state=defence._base_state)
 if g is None:return None
 requested=[];fifth=[];remaining=[]
 for a in actions:
  if a['kind']=='counter_attack'and a.get('source_root')==ROOT:requested.append(copy.deepcopy(a))
  elif a['kind']=='followup_damage'and a.get('source_root')==ROOT and a.get('coefficient_from_root')==POJUN:fifth.append(copy.deepcopy(a))
  else:remaining.append(copy.deepcopy(a))
 if not requested:return None
 if(len(requested)!=1 or len(fifth)>1 or context.get('hit')is not True
  or context.get('incoming_front')is not True and context.get('block_success')is not True):raise ValueError('One actual connected guard block required')
 row=requested[0]
 if(row.get('coefficient_from_root')!=BASIC or row.get('trigger_recursive')is not False
  or row.get('target')!=defence.attacker.actor or not row.get('counter_receipt')):raise ValueError('Exact original flying ink request required')
 groups=forms(e);after=copy.deepcopy(state);powers={i:(v,m)for i,v,m in batch.after_powers};original_powers=dict(powers)
 draft=copy.deepcopy(o.store.state);rng_before=o.rng.getstate();rng=copy.deepcopy(o.rng)
 from native_dungeon_combat import begin as begin_jiuchi
 jiuchi=begin_jiuchi(o,draft)
 from native_dungeon_heloumingyue_combat import Combat as HeloumingyueCombat
 if type(jiuchi)is HeloumingyueCombat:jiuchi.authorize_incoming(context['_heloumingyue_hit'])
 targets={};quotes=[];packets=[];applied=[];deaths=[];nodes={};actual_counter_hit=False
 if not defence.registry.private:raise ValueError('No original public NPC incoming producer;not invented')
 origin=defence.position
 candidate=tuple(within(defence.registry,origin,500))if PJ in groups else(defence.attacker,)
 candidate=tuple(t for t in candidate if t.physical[3]==origin[3]and math.dist(t.physical[:3],origin[:3])<=2500)
 receipt='wx-guard:'+_hash((g.scope,g.stamp,context['event_id'],defence.attacker.actor,defence.attacker.generation))
 # Automatic continuation belongs to the original paid Cast, not incoming root0.
 next_guard=_own(after).get('statuses',{}).get('guard')
 if next_guard is not None:next_guard.update(source=ROOT,**{STAMP:copy.deepcopy(g.stamp)})
 for mode,leaf,mult,determ in [('counter',FIRST,row['multiplier'],row['determination_multiplier'])]+([('fifth',POJUN,2,1)]if fifth else[]):
  mode_begin=len(quotes)
  catalog,policy=_catalog(e,leaf)
  for t in candidate:
   node=nodes.setdefault(t.actor,copy.deepcopy(t.before));targets[t.actor]=t
   if node['hp'][0]<=0:continue
   facts=copy.deepcopy(context);facts.update(root=ROOT,flow=g.stamp['flow'],generation=g.stamp['generation'],ordinal=1,
    phase='owned-guard-counter:'+context['event_id']+':'+mode,
    target=t.actor,target_generation=t.generation,target_alive=True,target_is_enemy=True,target_is_player=False,
    target_powers={0:tuple(node['hp'])},target_hp_before=tuple(node['hp']),distance_cm=math.dist(origin[:3],t.physical[:3]),
    event_id=context['event_id']+':'+mode+':'+str(t.actor),powers=dict(powers),accepted=True,
    is_counterattack=True,damage_source_actor=e.actor,derived_event=True,career_derived_event=True)
   builder=Builder(e.profile,after,facts);builder.add('before_damage')
   values=dict(builder.modifiers);values['damage_multiplier']=values.get('damage_multiplier',1)*mult
   values['dingli_multiplier']=values.get('dingli_multiplier',1)*determ
   from native_career_target_conditions import amplify
   values=amplify(e,t.actor,values,registry=defence.registry)
   clone=copy.copy(e);clone.state=copy.deepcopy(after)
   caster=clone.modify_combatant(player_from_profile(e.profile,e.actor,hp=powers[0],dingli=powers.get(3),position=origin))
   npc=clone.modify_combatant(replace(o._npc(t.node),hp=node['hp'][0],max_hp=node['hp'][1],dingli=node['dingli'][0],max_dingli=node['dingli'][1]))
   if jiuchi is not None:npc=jiuchi.project(npc)
   math_=bind_math(values,actor=e.actor,target=t.actor,root=ROOT,skill=ROOT,scope=g.scope,flow=g.stamp['flow'],generation=g.stamp['generation'],phase='actual-wanxiang-'+mode)
   q=quote_attack(ROOT,caster,npc,policy=DAMAGE_POLICY,rng=rng,catalog_data=catalog,aggregate_combo=False,career_modifiers=math_,now=e.clock())
   q.update(source_career_root=ROOT,coefficient_from_root=policy['source_root'],derived_event=True,trigger_recursive=False,counter_source_policy=policy)
   hit=any(h['hit']for h in q['hits'])
   if mode=='counter'and hit and not actual_counter_hit:
    builder.add('hit',counter_receipt=row['counter_receipt'],hit=True,damage=q['damage'],killed=q['killed'],critical=any(h['critical']for h in q['hits']))
    actual_counter_hit=True
   cb=builder.finish();after=cb.apply_to_state(after);powers={i:(v,m)for i,v,m in cb.after_powers};remaining.extend(cb.actions)
   if mode=='counter'and hit and q['damage']>0 and WUQU in groups:
    _own(after)['statuses'][RANMO+str(t.actor)]=dict(source=ROOT,until=e.clock()+10,target=t.actor,target_generation=t.generation,
     owner_scope=list(g.scope),profile=g.profile,incoming_actor=defence.attacker.actor,incoming_generation=defence.attacker.generation,
     incoming_event=context['event_id'],cast=copy.deepcopy(g.stamp),policy='LOCAL current634Wuqu actual flying ink damage;10s mark;no invented native Buff')
   if mode=='fifth'and hit and q['damage']>0 and not q['killed']:
    remaining.append(dict(kind='control_request',source_root=ROOT,target=t.actor,target_generation=t.generation,
     control='suppression',seconds=1 if PJ in groups else 2,policy='LOCAL existing control2s;634Pojun half1s;native fifth knockdown animation unrecovered'))
   node.update(hp=tuple(q['new_hp']),dingli=tuple(q['new_dingli']),aggro=True)
   saved=draft.travel['instance']['hp'].get(str(t.actor))
   if tuple(saved or())!=tuple(q['expected_hp']):raise ValueError('Original NPC HP CAS changed during guard quote')
   draft.travel['instance']['hp'][str(t.actor)]=list(q['new_hp'])
   token=receipt+':'+mode+':'+str(t.actor)
   quote=dict(context=dict(owner=e.actor,map_id=g.scope[1],scene=g.scope[2]),receipt=token,target=t.actor,generation=t.generation,
    template_id=t.before.get('template_id'),expected_position=t.physical,damage_plan=q,
    death_token=f'{g.scope[2]}:{t.actor}:{t.generation}'if q['killed']else None,derived_event=True,resources_consumed=False,rewards=None)
   quotes.append(quote)
   packet=build_cast_visual_probe(ROOT,e.actor,g.stamp['flow'],routine=0x101)
   if q['damage']:packet=append_damage_feedback(packet,[damage_row(t.actor,q)])
   packets.append(packet)
   if q['killed']:deaths.append(dict(receipt=token,target=t.actor,generation=t.generation,private=True,quote=quote,requires_existing_death_owner=True))
   applied.append(dict(kind='owned_wanxiang_'+mode,source_root=ROOT,target=t.actor,receipt=token,
    coefficient_policy=policy,native_counter_animation_verified=False))
  if jiuchi is not None:
   from native_dungeon_combat import advance
   advance(jiuchi,draft,receipt+':'+mode,[q['damage_plan']for q in quotes[mode_begin:]],rng)
   for actor,node in nodes.items():node['hp']=tuple(draft.travel['instance']['hp'][str(actor)])
 # Real current registry contains NPCs, never substitutes its count for players.
 if fifth and PJ in groups:applied.append(dict(kind='owned_wanxiang_fifth_player_bonus',actual_players=0,bonus_granted=False,
  policy='LOCAL10percent per extra actual player,cap27.5percent/15s;no current real hostile-player producer'))
 applied.append(dict(kind='owned_wanxiang_counter_selection',source_root=ROOT,actual_targets=len(candidate),
  radius_cm=500 if PJ in groups else 2500,center='actual player position'if PJ in groups else'actual attacker',shenyun_once=actual_counter_hit))
 draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
 changes={i:v for i,v in powers.items()if v!=original_powers[i]}
 for i,v in changes.items():
  if i in(0,1,4):draft.powers[i]=v
 p=Plan(_SEAL,defence,g,batch,after,tuple(remaining),draft,changes,tuple(targets.values()),tuple(quotes),tuple(packets),tuple(applied),tuple(deaths),rng_before,rng.getstate(),'')
 p=replace(p,jiuchi=jiuchi)
 return replace(p,signature=_signature(p))

def validate(p):
 if type(p)is not Plan or p.seal is not _SEAL or p.signature!=_signature(p):raise ValueError('Sealed owned Wanxiang counter required')
 p.defence._validate_owner()
 for t in p.targets:validate_target(t)
 g=guard(p.guard.owner,p.guard.entry,p.defence.context,state=p.defence._base_state)
 if(g is None or g.cast is not p.guard.cast or g.lease!=p.guard.lease or p.guard.owner.rng.getstate()!=p.rng_before):raise ValueError('Original Wanxiang guard/RNG changed')
 return True

def compose_action(p,action):
 validate(p)
 import native_career_action_owner as a
 a.validate(action,cooldowns=p.guard.owner.cooldowns)
 if(action.owner is not p.guard.owner or action.controller is not p.guard.entry or action.scope!=p.guard.scope
  or action.rng_before!=p.rng_before or action.rng_after is None):raise ValueError('Original one-Store ActionOwner required')
 targets={t.actor:t for t in action.targets};nodes=dict(action.private_nodes);final=action.after_store_state
 for t in p.targets:
  targets[t.actor]=t;allq=[q['damage_plan']for q in (*p.quotes,*action.quotes)if q['target']==t.actor]
  if not allq:continue
  last=allq[-1]
  from native_dungeon_combat import healed_hp,final_quoted_hp
  hp=final_quoted_hp(action,t.actor)
  if hp!=tuple(last['new_hp'])and not healed_hp(action,t.actor,hp):raise ValueError('Same-Store final guard NPC HP differs')
  node=copy.deepcopy(nodes.get(t.actor,t.before));node.update(hp=hp,dingli=tuple(last['new_dingli']),aggro=True);nodes[t.actor]=node
 power=dict(p.powers);power.update(dict(action.power_changes))
 out=replace(action,targets=tuple(targets.values()),private_nodes=tuple(nodes.items()),quotes=p.quotes+action.quotes,
  store_patch_base=copy.deepcopy(p.guard.owner.store.state),packets=p.packets+action.packets,applied=p.applied+action.applied,
  death_requests=p.deaths+action.death_requests,power_changes=tuple(sorted(power.items())),payload_sha256='')
 return replace(out,payload_sha256=a._fingerprint(out))

def ranmo_range_bonus(owner,e,context,target=None):
 """Only an installed incoming receipt and unchanged real marked spawn gives6m."""
 if not enabled(e)or WUQU not in forms(e)or context.get('root')!=GUAN:return 0
 actor=context.get('target')if target is None else target
 mark=_own(e.state).get('statuses',{}).get(RANMO+str(actor))
 if not mark or e.clock()>=mark['until']:return 0
 t=selected(bind(owner,e,context),actor);scope=tuple(context['scope'])
 if(mark.get('target_generation')!=t.generation or mark.get('target')!=actor
  or mark.get('owner_scope')!=list(scope)or mark.get('profile')!=profile_fingerprint(e.profile)):return 0
 key=(scope,mark['incoming_actor'],mark['incoming_generation'],mark['incoming_event'])
 if not getattr(e,'_career_incoming_receipts',{}).get(key,{}).get('installed'):raise ValueError('Original installed guard-counter receipt required')
 stamp=mark.get('cast')or{};cast=owner.casts.get((ROOT,stamp.get('flow')))
 if(not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
  or cast.get('entry_generation')!=stamp.get('generation')or stamp.get('profile')!=mark['profile']
  or stamp.get('scope')!=list(scope)):raise ValueError('Original paid flying ink mark source revoked')
 return 600

def cast_actions(e,proposal,actions,context):
 """634Pojun's actual manual/four-point fifth uses current player-centered area.

 No player movement is produced. Native fifth motion/animation is unrecovered.
 This operates after Sequence validation, before the original ActionOwner.
 """
 if not enabled(e)or proposal.get('spell')!=ROOT:return actions
 owner=getattr(e,'_career_cast_owner',None);cast=owner.casts.get((ROOT,proposal['flow']))if owner else None
 if proposal.get('_owned_wanxiang_fifth') is not None and cast.get('player_relation')is not None:
  from native_career_sequence import validate as validate_sequence
  validate_sequence(e,proposal)
  return [a for a in actions if not(a['kind']=='followup_damage'and a.get('coefficient_from_root')==POJUN)]
 if PJ not in forms(e):return actions
 original=[a for a in actions if a['kind']=='followup_damage'and a.get('source_root')==ROOT and a.get('coefficient_from_root')==POJUN]
 if not original:return actions
 if len(original)!=1 or original[0].get('multiplier')!=2:raise ValueError('One original learned-Pojun fifth request required')
 from native_career_sequence import validate as validate_sequence
 validate_sequence(e,proposal)
 owner=getattr(e,'_career_cast_owner',None);cast=owner.casts.get((ROOT,proposal['flow']))if owner else None
 if(not cast or cast.get('charged')is not False or cast['request']['spell_id']!=ROOT
  or proposal['generation']!=e.generation+1):raise ValueError('Actual new fifth Cast required')
 out=[copy.deepcopy(a)for a in actions if a is not original[0]]
 for target in within(bind(owner,e,context),context['position'],500):
  out.append(dict(original[0],target=target.actor,target_generation=target.generation,maximum_range_cm=500,
   coefficient_policy=POLICY+';owned manual/fourpoint fifth original Pojun2x;LOCAL current-player500cm',
   _owned_wanxiang_fifth=True))
 return out

def fifth_controls(e,quotes):
 controls=[]
 for q in quotes:
  p=q['damage_plan']
  if(p.get('source_career_root')!=ROOT or p.get('coefficient_from_root')!=POJUN or p['damage']<=0
   or p['killed']or not any(h['hit']for h in p['hits'])):continue
  controls.append(dict(kind='control_request',source_root=ROOT,target=q['target'],target_generation=q['generation'],
   feature='wanxiang.fifth_control',
   control='suppression',seconds=1 if PJ in forms(e)else 2,
   policy='LOCAL existing fifth2s;634Pojun half1s;native knockdown animation unrecovered'))
 return controls


def finish_cast_actions(e,proposal,action,context):
 """Materialize fifth control only after its original real positive quotes.

 Adds no Store writer and no extra quote. The same sealed ActionOwner installs
 controls/Stop only after its already-prepared HP/death Store succeeds.
 """
 if not enabled(e)or proposal.get('spell')!=ROOT:return action
 import native_career_action_owner as owner
 owner.validate(action,cooldowns=action.owner.cooldowns)
 if action.shared_cast_quotes:
  action=owner._seal_proposal(replace(action,shared_cast_control_base=copy.deepcopy(action.state)))
 controls=fifth_controls(e,action.quotes)
 if not controls:return action
 import native_career_effects as effects
 extra=effects.prepare(e,controls,action.state,context,registry=action.registry,cooldowns=action.owner.cooldowns,
  allocator_start=action.primitive.after_serial)
 if extra.deferred or extra.after_serial!=action.primitive.after_serial:raise ValueError('Fifth only original server control/Stop,not another allocator')
 merged={p.target.actor:p for p in action.primitive.targets}
 for p in extra.targets:
  previous=merged.get(p.target.actor)
  merged[p.target.actor]=effects.TargetPatch(p.target,dict(previous.changes if previous else{},**p.changes))
 primitive=replace(action.primitive,state=extra.state,packets=action.primitive.packets+extra.packets,
  targets=tuple(merged.values()),applied=action.primitive.applied+extra.applied,payload_sha256='')
 primitive=replace(primitive,payload_sha256=effects._fingerprint(primitive))
 targets={t.actor:t for t in action.targets};nodes=dict(action.private_nodes)
 for p in extra.targets:
  targets[p.target.actor]=p.target
  if action.registry.private:
   node=copy.deepcopy(nodes.get(p.target.actor,p.target.before));node.update(p.changes);nodes[p.target.actor]=node
 out=replace(action,primitive=primitive,state=extra.state,targets=tuple(targets.values()),private_nodes=tuple(nodes.items()),
  applied=action.applied+extra.applied,payload_sha256='')
 return replace(out,payload_sha256=owner._fingerprint(out))
