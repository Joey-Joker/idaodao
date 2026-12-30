"""Current target-parasite clauses, with exact original Buff/numeric sources.

The current Knack50003 text is the older TARGET variant; the physical171101
self-buff belongs to a different later skill and is never borrowed. Pure
career namespace is the sole stack owner. Native171100/171102 are displays,
not a second counter or another Tracking20percent refund implementation.
"""
from dataclasses import replace
import copy,json,math,hashlib,struct
from pathlib import Path
from functools import lru_cache
from native_career_mechanic_state import profile_fingerprint
from native_career_target_registry import bind,selected,within
from native_dungeon_damage import catalog_from_profile,_raw_node

ROOT=17110001;ACTIVATE=17112001;CHILD=17110201;BUFF=171100;DEPTH=171102
POLICY='LOCAL current target-parasite source-qualified original17110201 numeric v1'
META='_owned_target_parasite';MARK='_owned_parasite_damage'

@lru_cache(maxsize=1)
def _definitions():
 raw=(Path(__file__).resolve().parent/'static/advanced_skills/wudu_full_domain_audit.json').read_bytes()
 if hashlib.sha256(raw).hexdigest()!='76142fb4d4585144dbed7a41365da68f71b1c7a394f155c4f63c19bd4155c0bb':raise ValueError('Original Wudu domain bytes changed')
 data=json.loads(raw)
 if data.get('source')!='analysis\\codex_takeover\\static\\cultivation\\runtime_20261101_004626\\events.jsonl'or data.get('sha256')!='628575d90de528129e6b35b44b028d54764cc53c7066f96f26a6513dd90b4e10':raise ValueError('Exact original Wudu domain source required')
 result={r['id']:r for r in data['actual_buff_rows']if r['id']in(BUFF,DEPTH)}
 if set(result)!={BUFF,DEPTH}:raise ValueError('Original parasite Buff rows unavailable')
 return result

def enabled(profile):return profile.get('id')==5 and profile.get('_description_semantics_enabled')is True
def _own(state):return state.get('career_semantics',{}).get('5',{})
def _dump(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def _tag(target):return 'parasite:'+str(target)

def apply(event,profile,state,context,base):
 """Builder wrapper. No I/O/owner mutation; re-evaluate only a stale mark."""
 if base is None or not enabled(profile)or base.duplicate:return base
 base.validate(profile,state,context);target=context.get('target');before=state
 lease=_own(state).get('statuses',{}).get(_tag(target));scope=list(context['scope'])
 if lease and(lease.get(META,{}).get('scope')!=scope or lease.get(META,{}).get('target_generation')!=context.get('target_generation')
  or lease.get(META,{}).get('profile')!=profile_fingerprint(profile)):
  before=copy.deepcopy(state);_own(before)['statuses'].pop(_tag(target),None)
  from native_wudu_mechanics import evaluate
  base=evaluate(event,profile,before,context)
 after=base.install(before);actions=base.actions;root=context.get('root');statuses=_own(after).get('statuses',{})
 if event=='cast'and root==ROOT:
  maximum=2000 if base.modifiers.get('cast_range_multiplier')==2 else 1000
  if context['distance']>maximum:raise ValueError('target_out_of_range')
  mark=statuses.get(_tag(target))
  if(mark is None or context.get('target_alive')is not True or context.get('target_is_enemy')is not True
   or type(context.get('target_generation'))is not int or context['target_generation']<=0):raise ValueError('Actual living parasite target spawn required')
  mark[META]=dict(root=ROOT,flow=context['flow'],generation=context['generation'],actor=context['scope'][0],scope=scope,
   target=target,target_generation=context['target_generation'],profile=profile_fingerprint(profile),policy=POLICY)
 if event=='cast'and root==ACTIVATE:
  pending=statuses.get('parasite_detonation:'+str(target))
  if pending:
   original=_own(before)['statuses'].get(_tag(target))
   if not original or META not in original:raise ValueError('Actual original owned parasite source required')
   pending[META]=copy.deepcopy(original[META]);pending['source']=ROOT
   routed=[]
   for action in actions:
    if action['kind']in('parasite_damage','extra_parasite_damage'):
     extra=action['kind']=='extra_parasite_damage'
     routed.append(dict(kind='followup_damage',source_root=ACTIVATE,target=target,coefficient_from_root=ACTIVATE,
      multiplier=1 if extra else max(1,pending['stacks']),trigger_recursive=False,
      coefficient_policy=POLICY+';extra one base hit'if extra else POLICY+';one base per actual depth up to10',
      **{MARK:dict(meta=copy.deepcopy(original[META]),stacks=pending['stacks'],variant=pending['variant'],extra=extra)}))
    elif action['kind']!='area_detonation':routed.append(action)
   routed.append(dict(kind='remove_parasite_status',source_root=ACTIVATE,target=target,**{META:copy.deepcopy(original[META])}))
   actions=routed
 if(event=='hit'and context.get('hit')is True and context.get('killed')is True
  and type(context.get('damage'))is int and context['damage']>0):
  old=_own(before).get('statuses',{}).get(_tag(target))
  if old and META in old:
   actions.append(dict(kind='remove_parasite_status',source_root=root,target=target,**{META:copy.deepcopy(old[META])},
    _owned_parasite_death=dict(root=root,flow=context['flow'],generation=context['generation'],ordinal=context.get('ordinal',0))))
 for action in actions:
  if action['kind']=='target_status'and action.get('status')in('parasite','parasite_depth'):
   mark=statuses.get(_tag(action['target']))
   if not mark or META not in mark:raise ValueError('Current owned parasite namespace required')
   action[META]=copy.deepcopy(mark[META]);action['until']=mark['until']
 # No hidden state reset,second stack counter or20percent resource credit.
 return replace(base,before_namespace=_dump(state.get('career_semantics',{})),after_namespace=_dump(after.get('career_semantics',{})),actions_blob=_dump(actions))

def _source(e,meta,context,registry,*,new=False):
 if(type(meta)is not dict or meta.get('root')!=ROOT or meta.get('policy')!=POLICY
  or meta.get('actor')!=e.actor or meta.get('scope')!=list(registry.scope)
  or meta.get('profile')!=profile_fingerprint(e.profile)):raise ValueError('Current parasite source scope/profile required')
 target=selected(registry,meta['target'])
 if target.generation!=meta.get('target_generation'):raise ValueError('Parasite original target spawn replaced')
 owner=registry.owner;cast=owner.casts.get((ROOT,meta['flow']))
 if(not cast or cast['request']['spell_id']!=ROOT or cast['request']['request_flow']!=meta['flow']
  or new and(cast.get('charged')is not False or meta['generation']!=e.generation+1)
  or not new and(cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
   or cast.get('entry_generation')!=meta['generation'])):raise ValueError('Actual original parasite Cast receipt required')
 return target

def _old_owned_instance(e,row,target,scope):
 """A previous display owned by this exact helper,not any same Buff ID.

 Profile/target-generation can legitimately differ on a replacement. Exact
 actor/scope/policy/id/native serial and the dedicated creation tags cannot.
 The generic lifecycle also consumes these tags after an actual profile save.
 """
 meta=row.get(META)
 return bool(type(meta)is dict and row.get('id')in(BUFF,DEPTH)and row.get('group')==row.get('id')
  and row.get('source')==e.actor and row.get('native')is True and row.get('definition_captured')is True
  and type(row.get('serial'))is int and 0<row['serial']<=e.serial
  and row.get('career_effect_source')==ROOT and tuple(row.get('career_effect_scope',()))==tuple(scope)
  and row.get('career_effect_policy')==POLICY and meta.get('policy')==POLICY
  and meta.get('root')==ROOT and meta.get('actor')==e.actor and meta.get('target')==target
  and meta.get('scope')==list(scope)and type(meta.get('target_generation'))is int and meta['target_generation']>0
  and type(meta.get('generation'))is int and 0<meta['generation']<=e.generation
  and type(meta.get('profile'))is str and len(meta['profile'])==64)

def materialize(e,action,state,context,registry,clone,packets):
 """Effects primitive adapter; clone is its existing detached allocator."""
 if not enabled(e.profile):return None
 kind=action['kind'];status=action.get('status')
 if not(kind=='target_status'and status in('parasite','parasite_depth')or kind=='remove_parasite_status'):return None
 meta=action.get(META);target=_source(e,meta,context,registry,new=kind=='target_status'and status=='parasite')
 if action.get('target')!=target.actor:raise ValueError('Actual parasite action target changed')
 from native_buff_protocol import build_buff_remove
 rows=state.setdefault('buffs',{}).setdefault(str(target.actor),{})
 if kind=='remove_parasite_status':
  death=action.get('_owned_parasite_death')
  if death is not None:
   if(death!={k:context.get(k,0)for k in('root','flow','generation','ordinal')}
    or death['generation']!=e.generation or action.get('source_root')!=context['root']):raise ValueError('Actual original lethal Phase required')
   if context.get('private'):
    hp=context['store_draft'].travel['instance']['hp'].get(str(target.actor))
   else:
    mob=(context.get('world_draft')or{}).get('mobs',{}).get(target.actor)
    hp=mob.get('hp')if mob else None
   if not hp or hp[0]!=0:raise ValueError('Actual same-Store primary death HP0 required')
  elif context.get('root')!=ACTIVATE or action.get('source_root')!=ACTIVATE:raise ValueError('Only actual Shenyi consumes target parasite')
  for bid in(BUFF,DEPTH):
   old=rows.get(str(bid))
   if old is None:continue
   if old.get('source')!=e.actor or old.get(META)!=meta:raise ValueError('Foreign parasite Native instance not removed')
   if old.get('native'):packets.append(build_buff_remove(target.actor,bid,old['serial']))
   del rows[str(bid)]
  return target
 if status=='parasite':
  # Expired cached icons,legal new casts and source-owned old-spawn/profile
  # displays are replaced in this detached proposal only. On IO failure the
  # old exact Native instances/namespace remain installed and untouched.
  for bid in(BUFF,DEPTH):
   old=rows.get(str(bid))
   if old is None or old.get(META)==meta:continue
   if not _old_owned_instance(e,old,target.actor,registry.scope):raise ValueError('Foreign or unknown parasite instance not replaced')
   packets.append(build_buff_remove(target.actor,bid,old['serial']));del rows[str(bid)]
 mark=_own(state).get('statuses',{}).get(_tag(target.actor))
 if(not mark or mark.get(META)!=meta or mark['until']!=action.get('until')or e.clock()>=mark['until']
  or action.get('stacks')!=mark['stacks']or type(mark['stacks'])is not int or not 0<=mark['stacks']<=10):raise ValueError('Sole pure parasite stack/lifetime owner changed')
 bid=BUFF if status=='parasite'else DEPTH
 old=rows.get(str(bid))
 if old and(old.get('source')!=e.actor or old.get(META,meta)!=meta):raise ValueError('Foreign parasite Native instance collision')
 definition=_definitions()[bid]
 if(definition.get('id')!=bid or definition.get('param')!=0 or definition.get('maxStack')!=(1 if bid==BUFF else 10)):
  raise ValueError('Exact original parasite Buff definition required')
 clone.add_buff(state,target.actor,bid,max(1,math.ceil((mark['until']-e.clock())*1000)),packets)
 rows[str(bid)].update(layers=1 if bid==BUFF else mark['stacks'],**{META:copy.deepcopy(meta)},
  native_stack_display_verified=False,policy=POLICY,career_effect_source=ROOT,career_effect_scope=registry.scope,career_effect_policy=POLICY)
 return target

def coefficient(e,action,context,source):
 spec=action.get(MARK)
 if spec is None:return None
 if(not enabled(e.profile)or source!=ACTIVATE or action['kind']!='followup_damage'
  or context.get('root')!=ACTIVATE or action.get('coefficient_from_root')!=ACTIVATE):raise ValueError('Actual Shenyi parasite damage action required')
 owner=getattr(e,'_career_cast_owner',None)
 if owner is None:raise ValueError('Actual parasite combat owner unavailable')
 registry=bind(owner,e,context);target=_source(e,spec['meta'],context,registry)
 recipient=selected(registry,action['target'])
 if(spec['variant']!=17110301 and recipient.actor!=target.actor
  or spec['variant']==17110301 and(recipient.physical[3]!=target.physical[3]
   or math.dist(recipient.physical[:3],target.physical[:3])>800)):
  raise ValueError('Actual source-bound parasite explosion target geometry required')
 mark=_own(e.state).get('statuses',{}).get(_tag(target.actor))
 if(not mark or mark.get(META)!=spec['meta']or mark['stacks']!=spec['stacks']or mark['variant']!=spec['variant']
  or e.clock()>=mark['until']):raise ValueError('Actual live parasite stack receipt required')
 if type(spec.get('extra'))is not bool or type(spec.get('stacks'))is not int or not 0<=spec['stacks']<=10:raise ValueError('Bounded actual parasite stack variant required')
 expected=1 if spec['extra']else max(1,spec['stacks'])
 if spec['extra']and(spec['variant']!=17110201 or spec['stacks']!=10):raise ValueError('Only current ten-stack Qisha grants one extra base hit')
 if action.get('multiplier')!=expected:
  cap=getattr(e,'_career_parasite_requotes',{}).get(context.get('_owned_parasite_requote'))
  if(spec['extra']or spec['variant']!=17110301 or action.get('multiplier')!=expected*1.5 or cap is None
   or cap.controller is not e or cap.owner is not owner or cap.scope!=registry.scope or len(_actual_hits(cap))<=3):
   raise ValueError('Only actual prior sealed >3-hit quote authorizes parasite bonus')
  from native_career_action_owner import validate as validate_action
  validate_action(cap,cooldowns=owner.cooldowns)
 cast=owner.casts.get((ACTIVATE,context['flow']))
 if(not cast or cast.get('charged')is not False or cast['request']['spell_id']!=ACTIVATE
  or context['generation']!=e.generation+1):raise ValueError('Actual new original Shenyi Cast required')
 children=e.row(ROOT)['subSkills']['values']
 if children!=[17110101,CHILD]:raise ValueError('Exact original two-child parasite family required')
 original=e.stage_row(ROOT,CHILD)
 if original['words'][24:29]!=[6,20,1045220557,1048576000,0]:raise ValueError('Original parasite second numeric source changed')
 data=catalog_from_profile(e.profile);row=_raw_node(e.row(ACTIVATE));numeric=_raw_node(original)
 row.update(fields=copy.deepcopy(numeric['fields']),declared_subskills=[],has_logic=False,functions={})
 # The activation keeps its original3000cm marked-target gate. Explosion
 # recipients can lie another LOCAL800cm beyond that target,not be silently
 # rejected as though the source-centered area were player-centered.
 if spec['variant']==17110301:row['selection']=dict(row['selection'],distanceMin=0,distanceMax=3800,range=3800)
 data['nodes'][str(ACTIVATE)]=row
 return ACTIVATE,None,ACTIVATE,False,data

def cast_actions(e,proposal,actions,context):
 if not enabled(e.profile)or proposal.get('spell')!=ACTIVATE:return actions
 result=[];owner=getattr(e,'_career_cast_owner',None)
 for action in actions:
  spec=action.get(MARK)
  if not spec:result.append(action);continue
  registry=bind(owner,e,context);target=_source(e,spec['meta'],context,registry)
  if spec['variant']!=17110301 or spec['extra']:result.append(action);continue
  for other in within(registry,target.physical,800):
   result.append(dict(action,target=other.actor,target_generation=other.generation,maximum_range_cm=10000,
    policy=POLICY+';LOCAL existing800cm explosion centered original marked target;no paralysis'))
 return result

def _actual_hits(action):
 return frozenset(q['target']for q in action.quotes if q['damage_plan'].get('source_career_root')==ACTIVATE
  and q['damage_plan'].get('coefficient_from_root')==ACTIVATE
  and q['damage_plan'].get('coefficient_policy','').startswith(POLICY)
  and q['damage_plan']['damage']>0 and any(h['hit']for h in q['damage_plan']['hits']))

def _final_power_packets(e,packets):
 """Entry authority sends the final combined changes once after this proposal.

 Remove only our actor's precisely decoded type26 Custom0 from intermediate
 Tracking packets;retain every other index/reason and every unrelated packet.
 """
 from native_dungeon_packets import build_unit_powers
 out=[]
 for p in packets:
  if(len(p)<28 or int.from_bytes(p[4:8],'big')!=0xda3 or int.from_bytes(p[12:20],'big')!=e.actor
   or p[20]!=1 or p[22]!=26):out.append(p);continue
  mask=int.from_bytes(p[23:27],'big');count=p[27]
  if not mask&(1<<9):out.append(p);continue
  if mask>=1<<15 or count!=mask.bit_count()or len(p)!=28+count*8:raise ValueError('Exact owned intermediate Custom0 packet required')
  pairs={};offset=28
  for i in range(15):
   if mask&(1<<i):
    pair=struct.unpack_from('>ii',p,offset);offset+=8
    if i!=9:pairs[i]=pair
  if pairs:out.append(build_unit_powers(e.actor,powers=pairs,reason=p[21]))
 return tuple(out)

def _single_final_sync(e,action):
 # The actual Tracking receipt/consume/delta stays untouched. Its original
 # renderer returns packets separately at install,so normalize that sealed
 # packet list as well rather than changing the arithmetic/sole refund owner.
 from native_career_wudu_tracking import fingerprint
 external=[]
 for tracking in action.external_wudu:
  packets=_final_power_packets(e,tracking.packets)
  revised=replace(tracking,packets=packets,payload='')
  external.append(replace(revised,payload=fingerprint(revised)))
 return replace(action,packets=_final_power_packets(e,action.packets),external_wudu=tuple(external))

def finish_cast_actions(e,proposal,action,context,routed):
 """More than3 REAL hits: deterministic original-RNG re-quote, then refill.

 The first pass has no writes/installation. The exact same inputs and RNG are
 replayed once with1.5 only after the real hit set qualifies; no extra rolls,
 callback recursion or guess from geometric candidate count. Final HP/deaths
 alone go to the existing Store owner. Tracking's20percent stays independent.
 """
 if not enabled(e.profile)or proposal.get('spell')!=ACTIVATE:return action
 burst=[a for a in routed if a.get(MARK)and a[MARK]['variant']==17110301 and not a[MARK]['extra']]
 if not burst:return action
 import native_career_action_owner as a
 a.validate(action,cooldowns=action.owner.cooldowns);hits=_actual_hits(action)
 if len(hits)<=3:
  out=replace(_single_final_sync(e,action),payload_sha256='')
  return replace(out,payload_sha256=a._fingerprint(out))
 if any(v.get('kind')=='owned_parasite_many_hit'for v in action.applied):raise ValueError('Parasite bonus already quoted')
 expanded=[dict(v,multiplier=v['multiplier']*1.5)if v in burst else v for v in routed]
 key=hashlib.sha256(repr((id(action.token),action.scope,context['flow'],context['generation'],sorted(hits))).encode()).hexdigest()
 caps=getattr(e,'_career_parasite_requotes',None)
 if caps is None:caps={};e._career_parasite_requotes=caps
 caps[key]=action
 while len(caps)>16:del caps[next(iter(caps))]
 replay_context=dict(context,_owned_parasite_requote=key)
 repeated=a.prepare_actions(action.owner,e,expanded,proposal['state'],replay_context,registry=action.registry,cooldowns=action.owner.cooldowns)
 if(_actual_hits(repeated)!=hits or repeated.rng_after!=action.rng_after
  or repeated.rng_before!=action.rng_before or repeated.before_store!=action.before_store):raise ValueError('Deterministic actual parasite hit/RNG set changed')
 maximum=context['powers'][9][1];powers=dict(repeated.power_changes);powers[9]=(maximum,maximum)
 out=replace(_single_final_sync(e,repeated),power_changes=tuple(sorted(powers.items())),applied=(*repeated.applied,
  dict(kind='owned_parasite_many_hit',source_root=ACTIVATE,actual_hit_targets=sorted(hits),damage_multiplier=1.5,
   refill_custom0=True,policy='Current Wudu50004 >3 actual explosion hits;existing approved LOCAL1.5')),
  payload_sha256='')
 return replace(out,payload_sha256=a._fingerprint(out))
