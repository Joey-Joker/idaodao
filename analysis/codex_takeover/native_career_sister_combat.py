"""Real original issued-parent sister coattack;one existing owner Store.

Original single learned/issued coefficient and existing arithmetic are reused.
LOCAL missing sister coefficient:the actual parent leaf1:1. No extra cost,
hidden child admission,player-kind disguise,standalone RNG or writer.
"""
from dataclasses import dataclass,replace,asdict
import copy,hashlib,math,random
from native_career_state_patch import _freeze
from native_career_target_registry import bind,selected,validate as validate_target
from native_career_mechanic_dispatch import Builder
from native_career_damage_modifiers import bind as bind_math
from native_career_friendly_damage import bind_coattack,validate_quote as validate_cap
from native_dungeon_damage import quote_attack,POLICY,damage_row
from native_career_action_owner import _coefficient
from native_dungeon_packets import append_damage_feedback,build_unit_dead
from npc_protocol import build_npc_turn
from skill_protocol import build_cast_visual_probe

_SEAL=object()
SISTER_ONLY=frozenset((11141037,11141045))
COATTACK=frozenset((11141018,11141026))
def _hash(v):return hashlib.sha256(repr(_freeze(v)).encode()).hexdigest()

@dataclass(frozen=True)
class Coattack:
 seal:object;service:object;base:object;phase:object;raw:bytes;target:object;capability:object
 original_hp:tuple;staged_hp:tuple;quote:dict;batch:object;rng_before:object;rng_after:object
 world_before:object;world_after:object;death_requests:tuple;changes:dict;signature:str
 def __deepcopy__(self,memo):return self

@dataclass(frozen=True)
class CoattackGroup:
 seal:object;parts:tuple
 @property
 def rng_after(self):return self.parts[-1].rng_after
 @property
 def world_after(self):return self.parts[-1].world_after
 def __deepcopy__(self,memo):return self
def _signature(p):return _hash(dict(base=p.base.signature,phase=id(p.phase),raw=p.raw.hex(),target=(p.target.actor,p.target.generation,p.target.before),
 cap=p.capability.signature,original_hp=p.original_hp,staged_hp=p.staged_hp,quote=p.quote,
 batch=(p.batch.before_namespace,p.batch.after_namespace,p.batch.actions_blob,p.batch.after_powers),
 rng=(p.rng_before,p.rng_after),world=(p.world_before,p.world_after),deaths=p.death_requests,changes=p.changes))

def prepare(service,raw,context,*,state=None,store_draft=None,primary_quote=None,world_draft=None,rng_continuation=None,jiuchi=None):
 service._live();e=service.e;o=service.owner;phase=e.authorize(raw)
 if not phase or phase.get('kind')!='default'or phase.get('done'):raise ValueError('Actual unconsumed sister parent DEFAULT required')
 from native_xueyi_fusion import sync_guard
 guard=sync_guard(e,phase)
 if phase['root']not in COATTACK and not guard:return None
 source=service.e.state if state is None else state
 row=service.ledger(source);entity=row['entity']
 if entity is None or row['pending']:raise ValueError('Actual sent/acknowledged sister required')
 if phase['root']==11141026:
  from native_career_sequence import resolve_phase_row
  if resolve_phase_row(e,phase,context).get('_current_jingang_local_source'):return None
  ns=(source or{}).get('career_semantics',{}).get('11',{})
  guard=ns.get('statuses',{}).get(f'jingang:{phase["root"]}:{phase["generation"]}:{phase["flow"]}')
  if guard and tuple(ns.get('scope',()))==service.scope and guard.get('source')==phase['root']and guard.get('until',0)>service.owner.clock():
   return None # Actual accepted Jingang replacement has no sister coattack.
 registry=bind(o,e,context);target=selected(registry,context.get('target'))
 event=f'sister-hit:{phase["root"]}:{phase["flow"]}:{phase["generation"]}:{phase["ordinal"]}:{target.actor}:{target.generation}'
 if event in row['once']:return None
 if primary_quote is not None and primary_quote.get('new_hp',(1,))[0]==0:return None
 if registry.private:
  victim=o._npc(target.node)
  if primary_quote is not None:victim=replace(victim,hp=primary_quote['new_hp'][0],dingli=primary_quote['new_dingli'][0])
  if jiuchi is not None:
   jiuchi.validate_base();hp=jiuchi.staged_hp(target.actor)
   if tuple(store_draft.travel['instance']['hp'][str(target.actor)])!=hp:raise ValueError('Jiuchi sister draft target differs from staged impact')
   victim=jiuchi.project(replace(victim,hp=hp[0],max_hp=hp[1]))
 else:
  from world_mob_combat import _mob,_context
  victim=_mob(target.before,_context(dict(map_id=service.scope[1],scene=service.scope[2],owner=e.actor)),generation=target.generation,service_actor_ids=registry.service_ids)
  victim=e.modify_combatant(victim)
  if primary_quote is not None:victim=replace(victim,hp=primary_quote['new_hp'][0],dingli=primary_quote['new_dingli'][0])
 caster=service.defender()
 facts=service.augment(dict(context,root=phase['root'],flow=phase['flow'],generation=phase['generation'],ordinal=phase['ordinal'],
  phase=phase['skill'],now=o.clock(),event_id=event,accepted=True,target=target.actor,target_position=target.physical,
  target_is_player=False,target_count=1,target_is_enemy=True,target_control_immune=context.get('target_control_immune',target.before.get('control_immune')),
  position=service._live()['physical'],powers=copy.deepcopy(context.get('powers',{**o.c.active[1].bag.effect_handler.powers,**o.store.state.powers})),
  sister_attack_proven=True,damage_source_actor=entity['actor'],sister_parent_root=phase['root'],sister_parent_flow=phase['flow'],sister_parent_generation=phase['generation']))
 source=copy.deepcopy(source);builder=Builder(e.profile,source,facts);builder.add('before_damage')
 if guard:
  from native_career_sequence import resolve_phase_row
  from native_career_phase_sources import catalog as phase_catalog
  catalog,leaves,_=phase_catalog(e,resolve_phase_row(e,phase,context));actual_leaf=leaf=leaves[0]
 else:_,leaf,actual_leaf,_,catalog=_coefficient(e,dict(kind='followup_damage',coefficient_from_root=phase['root'],authorized_leaf=phase['skill']),facts,phase['root'])
 math_=bind_math(builder.modifiers,actor=caster.actor_id,target=target.actor,root=phase['root'],skill=actual_leaf,
  scope=(caster.actor_id,*service.scope[1:]),flow=phase['flow'],generation=phase['generation'],phase='actual-owned-sister-derived')
 cap=bind_coattack(service,phase['skill'],caster,victim,facts,parent_phase=phase,raw=raw,primary_quote=primary_quote,jiuchi=jiuchi)
 rng_before=o.rng.getstate();rng=random.Random();rng.setstate(rng_before if rng_continuation is None else rng_continuation)
 quote=quote_attack(phase['skill'],caster,victim,policy=POLICY,rng=rng,catalog_data=catalog,resolved_spell=leaf,
  aggregate_combo=False,career_modifiers=math_,friendly_actor=cap,now=o.clock())
 if quote['non_damaging']:raise ValueError('Original actual parent has no sister coefficient;no guessed hidden skill')
 quote.update(source_career_root=phase['root'],coefficient_from_root=phase['root'],derived_event=True,trigger_recursive=False,
  sister_actor=entity['actor'],source_policy='LOCAL same actual issued parent leaf coefficient1:1;original separate sister factor missing')
 if any(hit['hit']for hit in quote['hits']):
  builder.add('hit',hit=True,damage=quote['damage'],killed=quote['killed'],target_is_elite=False,drinking_triggered=False)
 batch=builder.finish();after=batch.apply_to_state(source);draft=copy.deepcopy(o.store.state if store_draft is None else store_draft)
 from native_xueyi_fusion import apply_heals,unclaimed
 healed,heal_packets=apply_heals(service,row,batch.actions)
 changes=batch.power_changes()
 for index,pair in changes.items():
  if index in(0,1,4):draft.powers[index]=pair
 row['once']=(row['once']+[event])[-256:]
 # Only actual server-authored facing,not an actor direction enum.
 direction=math.atan2(target.physical[1]-entity['position'][1],target.physical[0]-entity['position'][0])
 packet=build_cast_visual_probe(phase['skill'],entity['actor'],phase['flow'],routine=0x101,caster_direction=direction)
 if quote['damage']:
  packet=append_damage_feedback(packet,[damage_row(target.actor,quote)])
 packets=[build_npc_turn(entity['actor'],direction),packet,*heal_packets]
 before_world=None;after_world=None
 if registry.private:
  ins=draft.travel['instance'];actual=ins['hp'].get(str(target.actor))
  if tuple(actual or())!=tuple(quote['expected_hp']):raise ValueError('Same-Store sister target HP draft differs from exact staged primary')
  ins['hp'][str(target.actor)]=list(quote['new_hp'])
 else:
  before_world=copy.deepcopy(o.state);after_world=copy.deepcopy(o.state if world_draft is None else world_draft)
  node=after_world['mobs'][target.actor]
  if tuple(node['hp'])!=tuple(quote['expected_hp']):raise ValueError('Sister original world target HP changed')
  node['hp']=tuple(quote['new_hp']);node['dingli']=tuple(quote['new_dingli']);node['alive']=not quote['killed']
  # Genuine source actor remains the sister. The older player-only
  # apply_quote gate is not bypassed by changing caster/owner identities.
  # This sealed adapter performs only its actual quoted monotone transition.
  after_world['receipts']=[*after_world.get('receipts',()),event][-512:]
  if quote['killed']:
   token=f'{service.scope[2]}:{target.actor}:{target.generation}'
   if token in after_world.get('deaths',()):raise ValueError('Original public sister death already owned')
   after_world['deaths']=[*after_world.get('deaths',()),token]
 receipt='sister-coattack:'+_hash((service.scope,event))
 deaths=(dict(target=target.actor,generation=target.generation,private=registry.private,receipt=receipt,source_root=phase['root']),)if quote['killed']else()
 base=service._prepare('coattack',event,after,row,packets=packets,store_draft=draft,
  applied=[dict(kind='actual_sister_coattack',source_root=phase['root'],source_actor=entity['actor'],target=target.actor,damage=quote['damage']),*healed],
  deferred=unclaimed(batch.actions,healed))
 p=Coattack(_SEAL,service,base,phase,raw,target,cap,tuple(target.before['hp']),tuple(quote['expected_hp']),quote,batch,rng_before,rng.getstate(),before_world,after_world,deaths,changes,'')
 return replace(p,signature=_signature(p))

def validate(p):
 if type(p)is CoattackGroup:
  if p.seal is not _SEAL or not p.parts:raise ValueError('Actual sealed sister group required')
  for part in p.parts:validate(part)
  return True
 if type(p)is not Coattack or p.seal is not _SEAL or p.signature!=_signature(p):raise ValueError('Sealed actual sister coattack required')
 p.service.validate(p.base);validate_target(p.target)
 validate_cap(p.capability,p.phase['skill'],p.capability.caster,p.capability.target)
 if p.service.owner.rng.getstate()!=p.rng_before:raise ValueError('Sister shared original RNG changed')
 if p.world_before is not None and p.service.owner.state!=p.world_before:raise ValueError('Sister original World target graph changed')
 return True

def absorb(p,builder):
 """Append to the caller's detached Builder,never the live Entry.

 The original player hit must already be resolved. Finish's usual merged
 powers and ActionOwner install own the resulting namespace exactly once.
 """
 validate(p)
 if type(p)is CoattackGroup:
  for part in p.parts:draft=absorb(part,builder)
  return draft
 if(builder.profile is not p.service.e.profile or builder.context.get('scope')!=p.service.scope
  or builder.finish().after_namespace!=p.batch.before_namespace
  or tuple((i,*v)for i,v in sorted(builder.powers.items()))!=p.batch.before_powers):
  raise ValueError('Exact already-resolved parent Builder required')
 builder.state=copy.deepcopy(p.base.state)
 builder.powers={i:(cur,mx)for i,cur,mx in p.batch.after_powers}
 from native_xueyi_fusion import unclaimed
 builder.actions.extend(unclaimed(p.batch.actions,p.base.applied));builder.events.extend(p.batch.events)
 return copy.deepcopy(p.base.after_store_state)

def prepare_phase(phase,primary,store_draft,*,world_draft=None,primary_quotes=(),jiuchi=None):
 """Finish's single-selected-target hook,after actual owner hit resolved.

 Multi-target primary_batch with primary=None is deliberately not guessed.
 No sibling is emitted for a non-damaging source,a whiff or an already dead
 original target. The real raw must still be in the actual issued ledger.
 """
 if phase is None:return None
 e=phase.controller;service=getattr(phase.owner.c,'sister_owner',None)
 from native_xueyi_fusion import sync_guard
 guard=sync_guard(e,phase.issued)
 from native_career_sister_owner import SisterOwner
 if(type(service)is not SisterOwner or service.owner is not phase.owner or service.e is not e
  or phase.issued['root']not in COATTACK and not guard):return None
 # 队友镜像主击/共击由各自已提交的源方回执结算；不能写本地同编号NPC。
 if phase.facts.get('target_is_remote_image'):return None
 facts=dict(phase.facts)
 if guard:
  entity=service.ledger()['entity']
  if entity is None or service.ledger()['pending']:return None
  from native_career_target_registry import within
  targets=within(bind(phase.owner,e,facts),entity['position'],500)
  cast=phase.owner.casts[(phase.issued['root'],phase.issued['flow'])]
  raw=next(r for r,p in e.issued.items()if p is phase.issued);parts=[]
  state=phase.builder.state;powers=dict(phase.builder.powers);rng=phase.rng.getstate();world=world_draft;draft=store_draft
  primaries={q['target']:q['damage_plan']for q in primary_quotes}
  if primary:primaries[primary['target']]=primary
  for target in targets:
   if not target.registry.private and cast['generation_map'].get(target.actor)!=target.generation:continue
   original=primaries.get(target.actor)
   if original and original.get('killed'):continue
   ctx=dict(facts,target=target.actor,target_position=target.physical,target_generation=target.generation,powers=powers)
   part=prepare(service,raw,ctx,state=state,store_draft=draft,primary_quote=original,world_draft=world,rng_continuation=rng,jiuchi=jiuchi)
   if part is None:continue
   parts.append(part);state=part.base.state;draft=part.base.after_store_state;world=part.world_after;rng=part.rng_after
   powers={i:(cur,mx)for i,cur,mx in part.batch.after_powers}
  return CoattackGroup(_SEAL,tuple(parts))if parts else None
 if primary_quotes:
  if type(primary_quotes)not in(tuple,list):raise ValueError('Actual original primary quote batch required')
  cast=phase.owner.casts.get((phase.issued['root'],phase.issued['flow']))
  selected_actor=(cast or{}).get('request',{}).get('selected_target_id')
  candidates=[q for q in primary_quotes if type(q)is dict and q.get('target')==selected_actor]
  if len(candidates)>1:raise ValueError('Ambiguous actual selected-target primary alias')
  if not candidates:return None
  wrapped=candidates[0];primary=wrapped.get('damage_plan')
  t=selected(bind(phase.owner,e,facts),selected_actor)
  if wrapped.get('generation')!=t.generation or tuple(wrapped.get('expected_position',()))!=t.physical:raise ValueError('Actual batch selected sister target lifetime changed')
  facts.update(target=selected_actor,target_position=t.physical,target_generation=t.generation,
   distance=math.dist(facts['position'][:3],t.physical[:3]))
 if(not primary or primary.get('non_damaging')is True or primary.get('damage',0)<=0 or primary.get('killed')is True):return None
 row=service.ledger()
 if not row['entity']or row['pending']:return None
 raw=next((raw for raw,item in e.issued.items()if item is phase.issued),None)
 if raw is None:raise ValueError('Actual sister parent raw no longer issued')
 return prepare(service,raw,dict(facts,powers=dict(phase.builder.powers)),
  state=phase.builder.state,store_draft=store_draft,primary_quote=primary,
  world_draft=world_draft,rng_continuation=phase.rng.getstate(),jiuchi=jiuchi)

def stage_impact(p,jiuchi):
 """同一次妹妹范围攻击全部报价后，先结算久蚩机制再交还原Store。"""
 if p is None or jiuchi is None:return p
 validate(p);parts=list(p.parts)if type(p)is CoattackGroup else[p];last=parts[-1]
 draft=copy.deepcopy(last.base.after_store_state)
 from native_dungeon_combat import advance
 rng=copy.deepcopy(last.service.owner.rng);rng.setstate(last.rng_after)
 advance(jiuchi,draft,last.base.token+':impact',[part.quote for part in parts],rng)
 last=replace(last,base=last.service.bind_store(last.base,draft),rng_after=rng.getstate(),signature='')
 parts[-1]=replace(last,signature=_signature(last))
 return CoattackGroup(_SEAL,tuple(parts))if type(p)is CoattackGroup else parts[0]

def _source(owner,e,issued,context):
 if issued.get('root')not in SISTER_ONLY:return None
 if not context.get('target'):return None
 from native_career_sister_image import source as mirror_source
 mirror=mirror_source(owner,e,issued,context)
 if mirror is not None:return mirror
 from native_career_sister_owner import SisterOwner
 service=getattr(owner.c,'sister_owner',None)
 if type(service)is not SisterOwner or service.owner is not owner or service.e is not e:raise ValueError('Actual original sister-only source missing')
 raw=next((r for r,p in e.issued.items()if p is issued),None)
 if raw is None or e.authorize(raw)is not issued:raise ValueError('Actual paid sister-only issued source required')
 registry=bind(owner,e,context);target=selected(registry,context.get('target'))
 if registry.private:victim=owner._npc(target.node)
 else:
  from world_mob_combat import _mob,_context
  victim=e.modify_combatant(_mob(target.before,_context(owner.state),generation=target.generation,service_actor_ids=registry.service_ids))
 caster=service.defender()
 facts=service.augment(dict(context,root=issued['root'],flow=issued['flow'],generation=issued['generation'],
  sister_attack_proven=True,damage_source_actor=caster.actor_id,damage_source='original-owned-sister',
  sister_parent_root=issued['root'],sister_parent_flow=issued['flow'],sister_parent_generation=issued['generation']))
 cap=bind_coattack(service,issued['skill'],caster,victim,facts,parent_phase=issued,raw=raw)
 return service,raw,caster,victim,facts,cap

def source_facts(owner,e,issued,context):
 """Phase.prepare only,after authenticated actual sibling-only DEFAULT."""
 source=_source(owner,e,issued,context)
 return source[4]if source is not None else context

def source_catalog(controller,row):
 """Optional PhaseSources.catalog override for the two original commands.

 Exact original command root/selection/CD/behavior remain unchanged. Its
 missing sister AI damage link uses the approved LOCAL same-career currently
 learned basic's first original positive coefficient,not a learned child.
 Original sister AI11113001 has43/44/57/61/83/84/etc action operands,but no
 proved37/45 -> damage action mapping. That distinction is retained.
 """
 root=row.get('id')
 if(controller.profile.get('_description_semantics_enabled')is not True or controller.profile['id']!=11 or root not in SISTER_ONLY):return None
 if root not in controller.profile.get('skills',())or 11141018 not in controller.profile.get('skills',()):raise ValueError('Sister command fallback requires its currently learned original basic')
 from native_dungeon_damage import catalog_from_profile,_raw_node,_resolve
 catalog=catalog_from_profile(controller.profile);command=_raw_node(row)
 catalog['nodes'][str(root)]=command
 real,_=_resolve(root,catalog,None,False)
 if real:return catalog,tuple(v['skill_id']for v in real),('original sister command damage captured',)
 if 11141019 not in controller.rows:raise ValueError('Actual original learned basic coefficient row missing')
 basic=controller.stage_row(11141018,11141019);node=_raw_node(basic);catalog['nodes']['11141019']=node
 if root==11141045:
  # 指令以姐姐的原1500cm选距发出；妹妹数值源700cm不是此指令的施距。
  node['selection']=dict(node['selection'],range=10000,distanceMax=10000)
 leaves,_=_resolve(11141019,catalog,None,False)
 if len(leaves)!=1 or leaves[0]['skill_id']!=11141019:raise ValueError('Original local sibling fallback is not one positive basic leaf')
 fields=leaves[0]['node']['fields']
 if not any(float(fields.get(k,0))>0 for k in('m_nLifeDamageValue','m_fLifeDamageFactor','m_fGongLiDamageFactor')):raise ValueError('Original sibling fallback has no positive coefficient')
 catalog['sister_source_policy']=dict(command_root=root,coefficient_learned_root=11141018,coefficient_leaf=11141019,
  coefficient_raw_sha256=basic.get('raw_sha256'),policy='LOCAL same-career learned basic coefficient fallback;original sister AI damage mapping unresolved',
  ai_id=11113001,ai_evidence='static/skill_semantics/xueyi_sister_ai_source_audit.json',hidden_skill_learned=False,
  original_command_declared_subskills=copy.deepcopy(command.get('declared_subskills',[])),
  numeric_projection='LOCAL catalog-only coefficient edge;not original CastSkill/subskill or C2S permission')
 # Existing calculator enforces numeric dependency membership before taking
 # resolved_spell. Retain the unmodified original edge list above;this extra
 # *local arithmetic-only* edge never enters Entry.rows/profile/learn packets.
 command['declared_subskills']=[*command.get('declared_subskills',[]),11141019]
 return catalog,(11141019,),('LOCAL same-career learned11141018 coefficient11141019;not original37/45 AI association',)

def quote_source(phase,skill,target,**kwargs):
 """Replace the primary calculator source for assist/inverse,never add DPS.

 Shared caller still owns HP/RNG/target/Store/death. It must use returned
 actual source actor in the native visual. Missing teleport animation is
 not imitated with player motion or an invented behind-target coordinate.
 """
 if phase is None or phase.issued['root']not in SISTER_ONLY:return None
 service,raw,caster,victim,facts,cap=_source(phase.owner,phase.controller,phase.issued,phase.facts)
 if(target!=victim or skill!=phase.issued['skill']or phase.facts.get('damage_source_actor')!=caster.actor_id
  or phase.facts.get('sister_attack_proven')is not True):raise ValueError('Actual sister-only quote source/target changed')
 if kwargs.get('rng')is not phase.rng or kwargs.get('aggregate_combo',False)is not False:raise ValueError('Original same-flow single sister quote RNG required')
 from native_career_sequence import resolve_phase_row
 row=resolve_phase_row(phase.controller,phase.issued,phase.facts)
 catalog,leaves,notes=source_catalog(phase.controller,row)
 if len(leaves)!=1:raise ValueError('Sister-only quote needs one exact coefficient')
 actual=leaf=leaves[0]
 if phase.actual_leaf!=actual:raise ValueError('Original sister-only actual leaf changed')
 opts=dict(kwargs);opts.update(catalog_data=catalog,resolved_spell=leaf,friendly_actor=cap,aggregate_combo=False)
 # The real issued owner's selected event operands travel to its explicitly
 # commanded sister source only after validating the original identities.
 event=opts.get('event_modifiers')
 if event is not None:
  from native_skill_event_modifiers import validate_binding
  identity=event.identity
  validate_binding(event,actor=phase.controller.actor,target=target.actor_id,root=phase.issued['root'],skill=skill,
   scope=phase.scope,flow=phase.issued['flow'],generation=phase.issued['generation'],phase=identity.phase)
  opts['event_modifiers']=replace(event,identity=replace(identity,actor=caster.actor_id,scope=(caster.actor_id,*phase.scope[1:])))
 mods=opts.get('career_modifiers')
 if mods is not None and mods.actor==phase.controller.actor:
  from native_career_damage_modifiers import validate_binding
  validate_binding(mods,actor=phase.controller.actor,target=target.actor_id,root=phase.issued['root'],skill=actual,
   scope=phase.scope,flow=phase.issued['flow'],generation=phase.issued['generation'])
  opts['career_modifiers']=replace(mods,actor=caster.actor_id,scope=(caster.actor_id,*phase.scope[1:]))
 q=quote_attack(skill,caster,victim,**opts)
 q.update(actual_sister_source=True,source_career_root=phase.issued['root'],sister_actor=caster.actor_id,
  source_policy=copy.deepcopy(catalog.get('sister_source_policy','original sibling command coefficient')),
  native_teleport_animation_verified=False)
 return q

def source_visual(owner,e,issued,visual,context):
 """Native real sibling cast source,no player event31 or false terrain."""
 source=_source(owner,e,issued,context)
 if source is None:return visual
 service,raw,caster,target,facts,cap=source
 from native_dungeon_packets import _cast_layout
 if 31 in _cast_layout(visual)[3]:raise ValueError('Sister-only movement needs original NPC terrain owner;player event31 forbidden')
 direction=math.atan2(target.position[1]-caster.position[1],target.position[0]-caster.position[0])
 count=visual[32];routine=int.from_bytes(visual[35+8*count:37+8*count],'big')
 return build_cast_visual_probe(issued['skill'],caster.actor_id,issued['flow'],routine=routine,caster_direction=direction)

def apply_source_world(phase,world,wrapped):
 """Public original wrapper for a *real* sister-only primary caster.

 Keeps world.owner as the authenticated player and damage.caster as sister;
 never lies to the older player-only apply_quote gate. Same exact target,
 monotone pools,source scope,receipt and original death token are required.
 """
 from world_mob_combat import _context
 service,raw,caster,target,facts,cap=_source(phase.owner,phase.controller,phase.issued,phase.facts)
 if phase.scope[3]:raise ValueError('Public sister source World required')
 validate_cap(cap,phase.issued['skill'],caster,target)
 if _context(world)!=dict(owner=phase.controller.actor,map_id=phase.scope[1],scene=phase.scope[2]):raise ValueError('Original sister World scope changed')
 quote=wrapped.get('damage_plan');actor=target.actor_id;node=world['mobs'].get(actor)
 if(type(quote)is not dict or quote.get('actual_sister_source')is not True or quote.get('policy')!=POLICY
  or quote.get('caster')!=caster.actor_id or quote.get('target')!=actor or quote.get('skill_id')!=phase.issued['skill']
  or wrapped.get('target')!=actor or wrapped.get('generation')!=cap.hostile.generation
  or tuple(wrapped.get('expected_position',()))!=cap.hostile.physical or _context(wrapped.get('context'))!=_context(world)
  or not node or node.get('alive')is not True or tuple(node['hp'])!=tuple(quote['expected_hp'])or tuple(node['dingli'])!=tuple(quote['expected_dingli'])):
  raise ValueError('Actual original public sister quote target/HP changed')
 hp=quote['new_hp'];dp=quote['new_dingli']
 if(hp[1]!=node['hp'][1]or dp[1]!=node['dingli'][1]or not 0<=hp[0]<=node['hp'][0]
  or not 0<=dp[0]<=node['dingli'][0]or node['hp'][0]-hp[0]!=quote['damage']):raise ValueError('Original public sister pool transition changed')
 receipt=wrapped.get('receipt');token=f'{phase.scope[2]}:{actor}:{cap.hostile.generation}'if hp[0]==0 else None
 if(type(receipt)is not str or not receipt or receipt in world.get('receipts',())or wrapped.get('death_token')!=token
  or token is not None and token in world.get('deaths',())):raise ValueError('Original sister World duplicate receipt/death')
 out=copy.deepcopy(world);out['mobs'][actor].update(hp=tuple(hp),dingli=tuple(dp),alive=hp[0]>0)
 out['receipts']=[*out.get('receipts',()),receipt][-512:];out['deaths']=[*out.get('deaths',()),*([token]if token else [])]
 return out,([token]if token else [])

def compose_action(p,action):
 """Seal the sibling quote into the common owner;no second installer.

 Called after absorb() and common prepare_actions(),before original reward
 preparation. Original derived hits continue after sister HP/RNG and keep
 their later final HP. Every target keeps its actual preStore registry CAS.
 """
 validate(p)
 parts=p.parts if type(p)is CoattackGroup else(p,)
 p=parts[-1]
 import native_career_action_owner as a
 a.validate(action,cooldowns=p.service.owner.cooldowns)
 if(action.owner is not p.service.owner or action.controller is not p.service.e or action.scope!=p.service.scope
  or action.state.get('career_sister_owner')!=p.base.state.get('career_sister_owner')
  or action.rng_before!=p.rng_before or action.rng_after is None):raise ValueError('Same original sister/common transaction required')
 nodes=dict(action.private_nodes);world=copy.deepcopy(action.after_world_state)
 targets={t.actor:t for t in action.targets};quotes=[];deaths=[];packets=[];applied=[]
 for part in parts:
  prior=targets.get(part.target.actor)
  if prior is not None and(prior.node is not part.target.node or prior.before!=part.target.before):raise ValueError('Common sister target snapshot changed')
  targets[part.target.actor]=part.target
  retired=action.jiuchi is not None and part.target.actor in action.jiuchi.payload['retired']
  if retired:final_hp=tuple(action.jiuchi.payload['hp'][str(part.target.actor)])
  else:final_hp=tuple(action.after_store_state.travel['instance']['hp'][str(part.target.actor)])if action.registry.private else tuple(world['mobs'][part.target.actor]['hp'])
  subsequent=[q['damage_plan']for q in action.quotes if q['target']==part.target.actor]
  expected_final=tuple(subsequent[-1]['new_hp'])if subsequent else tuple(part.quote['new_hp'])
  from native_dungeon_combat import healed_hp
  if final_hp!=expected_final and not healed_hp(action,part.target.actor,final_hp):raise ValueError('Common same-Store sister final HP differs')
  if action.registry.private:
   node=copy.deepcopy(nodes.get(part.target.actor,part.target.before));node.update(hp=final_hp,
    dingli=tuple(subsequent[-1]['new_dingli'])if subsequent else tuple(part.quote['new_dingli']),aggro=True);nodes[part.target.actor]=node
  q=dict(context=dict(owner=p.service.e.actor,map_id=p.service.scope[1],scene=p.service.scope[2]),
   receipt=part.base.token,target=part.target.actor,generation=part.target.generation,template_id=part.target.before.get('template_id'),
   expected_position=part.target.physical,damage_plan=copy.deepcopy(part.quote),death_token=f'{p.service.scope[2]}:{part.target.actor}:{part.target.generation}'if part.quote['killed']else None,
   resources_consumed=False,rewards=None,derived_event=True,actual_sister_source=True)
  quotes.append(q);deaths.extend(dict(d,quote=q,requires_existing_death_owner=True)for d in part.death_requests)
  packets.extend(part.base.packets);applied.extend(part.base.applied)
 out=replace(action,targets=tuple(targets.values()),private_nodes=tuple(nodes.items()),
  quotes=tuple(quotes)+action.quotes,packets=tuple(packets)+action.packets,
  applied=tuple(applied)+action.applied,death_requests=tuple(deaths)+action.death_requests,payload_sha256='')
 return replace(out,payload_sha256=a._fingerprint(out))

def bind_store(p,draft,*,death_owner_prepared=()):
 validate(p)
 if{d['receipt']for d in p.death_requests}-set(death_owner_prepared):raise ValueError('Original owner must prepare sister kill/death/reward before Store')
 if p.service.scope[3]and tuple(draft.travel['instance']['hp'].get(str(p.target.actor),()))!=tuple(p.quote['new_hp']):raise ValueError('Final shared Store sister target HP changed')
 q=replace(p,base=p.service.bind_store(p.base,draft),signature='');return replace(q,signature=_signature(q))

def install_after_store(p,*,committed_store,death_owner_prepared=(),action=None):
 if type(p)is not Coattack or p.seal is not _SEAL or p.signature!=_signature(p):raise ValueError('Sealed committed sister coattack required')
 if{d['receipt']for d in p.death_requests}-set(death_owner_prepared):raise ValueError('Original sister kill/death owner receipt missing')
 s=p.service;o=s.owner
 if o.rng.getstate()!=p.rng_before:raise ValueError('Sister shared original RNG already changed')
 # The caller's original primary install may already have installed its
 # staged HP;only that exact old/staged/final transition may be completed.
 if s.scope[3]:
  node=o.boss
  if node is not p.target.node or tuple(node['hp'])not in(p.original_hp,p.staged_hp,tuple(p.quote['new_hp'])):raise ValueError('Sister committed original target lifecycle/HP changed')
 else:
  if o.state not in(p.world_before,p.world_after):raise ValueError('Sister committed original World lifecycle changed')
 # Finish all effect/target checks before consuming the sister receipt or
 # mutating Entry. Parent may have installed only its exact staged primary.
 result=s.install_after_store(p.base,committed_store=committed_store,action=action)
 if s.scope[3]:
  node=o.boss
  node['hp']=tuple(p.quote['new_hp']);node['dingli']=tuple(p.quote['new_dingli'])
  from native_dungeon_jiaowang_combat import installed as install_jiaowang
  result=dict(result,packets=[*result['packets'],*install_jiaowang(o,[p.quote])])
 o.rng.setstate(p.rng_after);o.c.active[1].bag.effect_handler.powers.update(p.changes)
 return dict(result,quote=copy.deepcopy(p.quote),after_world_state=copy.deepcopy(p.world_after),
  death_requests=copy.deepcopy(p.death_requests),power_changes=copy.deepcopy(p.changes),actions=p.batch.actions,
  coefficients_policy='LOCAL actual parent single coefficient1:1',native_attack_animation_verified=False)
