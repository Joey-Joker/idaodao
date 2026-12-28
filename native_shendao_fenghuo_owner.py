# Production before SHA256 c02c7b54710202b2af6bbcdf9f4aa3b896a10e161336cba42d2368ed90849f18
"""追加断中流后保留原已付费天地风火的有限剩余阶段，同一socket/Store结算。"""
from native_dungeon_damage import damage_row
import copy,math,os
from dataclasses import dataclass,replace
from native_career_mechanic_state import profile_fingerprint
from native_career_sequence import _sha
from native_career_action_read import now as action_now
from native_career_target_registry import bind,within,selected,validate as validate_target

ROOT=19130001;DUAN=19120001;ATTR='_shendao_fenghuo_owner';_SEAL=object()
POLICY='LOCAL original paid Fenghuo finite remaining stages survive only additional Duan;original375ms cadence/500cm body;one owning Store'

def enabled(e):return e.profile.get('_description_semantics_enabled')is True and e.profile['id']==8
def _status(e):return(e.state or{}).get('career_semantics',{}).get('8',{}).get('statuses',{}).get('fenghuo')

@dataclass(frozen=True)
class Source:
 seal:object;owner:object;entry:object;commit:object;paid:object;scope:tuple;profile:str;nonce:object
 flow:int;generation:int;start:float;until:float;stages:tuple;generations:object;private_target:object;direction:float;signature:str

def _signature(s):return _sha((id(s.owner),id(s.entry),id(s.commit),id(s.paid),s.scope,s.profile,s.nonce,s.flow,s.generation,s.start,s.until,s.stages,s.generations,s.private_target,s.direction))

class Service:
 def __init__(self,e):self.e=e;self.source=None;self.done=set();self.active=False;self.generation=0;self.next=0;self.pending=None;self.issued={};self.wire_flow=0xC000;self.last_completion=None
 def valid(self):
  s=self.source;e=self.e;status=_status(e)
  if not s:return False
  o=s.owner;cast=o.casts.get((ROOT,s.flow))
  return(s.seal is _SEAL and s.signature==_signature(s)and enabled(e)and profile_fingerprint(e.profile)==s.profile
   and e.scope==s.scope and e.generation==self.generation and o.c.active[0].entry_skills is e and o.c.profile is e.profile
   and getattr(o.c,'session_nonce',None)==s.nonce and o.c.scene_ready and o.active()and o.store.state.powers[0][0]>0
   and s.commit.action.token in getattr(e,'_career_action_installed',{})and cast is s.paid and cast.get('charged')is True
   and cast.get('entry_controller')==id(e)and cast.get('entry_generation')==s.generation
   and((status and status.get('cast_key')==f'{ROOT}:{s.flow}:{s.generation}'and status['until']==s.until)
       or status is None and s.until<=action_now(e)<=s.until+.25)
   and action_now(e)<=s.until+.25)
 def poll(self):
  if not self.active:return []
  if not self.valid():self.active=False;self.pending=None;return []
  if self.pending:return[self.pending['raw']]if action_now(self.e)>=self.pending['retry']else[]
  if action_now(self.e)<self.next:return []
  remaining=[(i,s)for i,s in enumerate(self.source.stages,1)if i not in self.done]
  if not remaining:self.active=False;return []
  i,stage=remaining[0]
  from skill_protocol import build_cast_visual_probe
  from skill_behavior_protocol import with_behavior
  self.wire_flow=(self.wire_flow+1)&65535
  raw=with_behavior(build_cast_visual_probe(ROOT,self.e.actor,self.wire_flow,routine=0x101,caster_direction=self.source.direction),stage.get('override')or stage['behavior'])
  self.pending=dict(raw=raw,ordinal=i,stage=stage,retry=action_now(self.e),flow=self.wire_flow)
  self.issued[raw]=self.pending
  if len(self.issued)>32:self.issued.pop(next(iter(self.issued)))
  return[raw]

def record_cast(commit,proposal):
 e=commit.cast.controller
 if not enabled(e):return
 from native_career_cast_bridge import Commit,_SEAL as CAST,_payload
 if(type(commit)is not Commit or commit.seal is not CAST or commit.cast.payload_sha256!=_payload(commit.cast)
  or commit.action.token not in getattr(e,'_career_action_installed',{})or commit.cast.owner.store.state is not commit.store):raise ValueError('风火并行来源须为实际成功Cast Store')
 root=proposal['spell'];s=getattr(e,ATTR,None)
 if root==ROOT:
  o=commit.cast.owner;stages=tuple(copy.deepcopy(proposal['stages']));status=_status(e)
  if not status or tuple(x['skill']for x in stages)!=(19130101,*([19130201]*8),19130301):raise ValueError('天地风火须有原开始、8次本体与原结束阶段')
  s=Service(e);setattr(e,ATTR,s);ctx=commit.cast.mechanic_context
  source=Source(_SEAL,o,e,commit,o.casts[(ROOT,proposal['flow'])],tuple(proposal['scope']),profile_fingerprint(e.profile),getattr(o.c,'session_nonce',None),
   proposal['flow'],proposal['generation'],ctx['now'],status['until'],stages,copy.deepcopy(o.casts[(ROOT,proposal['flow'])].get('generation_map')),
   (ctx.get('target'),ctx.get('target_generation'))if proposal['scope'][3]else None,proposal['direction'],'')
  s.source=replace(source,signature=_signature(source));s.generation=proposal['generation'];return
 if s is None or s.source is None:return
 if root==DUAN and _status(e)and _status(e)['cast_key']==f'{ROOT}:{s.source.flow}:{s.source.generation}':
  s.generation=proposal['generation'];s.active=True;s.pending=None
 else:s.active=False;s.source=None;s.pending=None

def record_phase(commit):
 if commit is None:return
 p=commit.phase;e=p.controller;s=getattr(e,ATTR,None)
 if not s or not s.source or p.issued['root']!=ROOT or p.issued.get('kind')!='default':return
 if(p.owner is not s.source.owner or p.issued['flow']!=s.source.flow or p.issued['generation']!=s.source.generation
  or commit.action.token not in getattr(e,'_career_action_installed',{})or p.owner.store.state is not commit.store):raise ValueError('风火已完成阶段须来自本次实际提交')
 ordinal=p.issued['ordinal'];s.done.add(ordinal);s.next=action_now(e)+s.source.stages[ordinal-1]['hold']

def poll(e):
 s=getattr(e,ATTR,None);return s.poll()if s else[]
def owns(owner,raw):
 e=owner.c.active[0].entry_skills;s=getattr(e,ATTR,None)
 return bool(s and s.source and s.source.owner is owner and raw in s.issued)

def _context(o,e):
 if getattr(o,'context',None)is not None:
  from native_entry_runtime import _snapshot
  return _snapshot(o,dict(spell=0,flow=0,target=0,observe_only=True))
 from native_entry_world import snapshot
 return snapshot(o,dict(spell=0,flow=0,target=0,observe_only=True))

def additional_source(p):
 e=p.controller;i=p.issued;s=getattr(e,ATTR,None)
 if e.profile['id']!=8 or i.get('kind')!='dedicated'or i['root']!=ROOT:return None
 if(not s or not s.valid()or s.source.owner is not p.owner or s.pending is None
    or(i['flow'],i['generation'],i['ordinal'],i['skill'])!=(s.source.flow,s.source.generation,s.pending['ordinal'],s.pending['stage']['skill'])
    or s.issued.get(s.pending['raw'])is not s.pending):raise ValueError('Actual paid Fenghuo continuation required for eagle')
 return s.source.paid

def _phase(o,e,s,job,ctx,builder,rng,count):
 from native_career_mechanic_facts import augment
 from native_career_mechanic_dispatch import Builder
 from native_career_phase_bridge import Phase,_SEAL as PHASE,bind_math
 src=s.source;stage=job['stage'];row=stage['row']
 facts=augment(o,e,ctx,root=ROOT,flow=src.flow,generation=src.generation,ordinal=stage.get('semantic_ordinal',job['ordinal']),phase=row['id'],row=row,
  event_id=f'owned-fenghuo:{src.flow}:{src.generation}:{job["ordinal"]}:{ctx.get("target")or 0}')
 facts.update(target_count=count,target_player_count=0,player_target_count=0,in_combat=facts.get('battle')is True,
  damage_source='owner',damage_source_actor=e.actor,last_phase=job['ordinal']==len(src.stages),damage_attempt=bool(ctx.get('target')))
 if builder is None:builder=Builder(e.profile,e.fresh_state(ctx['scope']),facts)
 before=builder.add('before_damage',**facts);values=dict(before.modifiers)
 for action in before.actions:
  if action['kind']=='combat_stat_modifier'and action.get('exact_component_only'):
   for key in('external_attack_multiplier','internal_attack_multiplier'):
    if key in action:values[key]=values.get(key,1)*action[key]
 from native_career_target_conditions import amplify
 if ctx.get('target'):values=amplify(e,ctx['target'],values,registry=bind(o,e,ctx))
 from native_shendao_team_source import damage_values
 values=damage_values(o,e,facts,values,builder.state)
 modifier=bind_math(values,actor=e.actor,target=facts['target'],root=ROOT,skill=row['id'],scope=ctx['scope'],flow=src.flow,generation=src.generation,phase='owned-fenghuo:'+str(job['ordinal']))if ctx.get('target')else None
 quoted=copy.copy(o);quoted.rng=rng
 issued=dict(root=ROOT,flow=src.flow,generation=src.generation,ordinal=job['ordinal'],skill=row['id'],kind='dedicated')
 return Phase(PHASE,o,e,issued,e.scope,copy.deepcopy(e.state),e.generation,e.serial,profile_fingerprint(e.profile),builder,facts,rng,quoted,modifier,None,(),row['id'])

def accept(owner,raw,*,completion=None):
 e=owner.c.active[0].entry_skills;s=getattr(e,ATTR,None)
 if not owns(owner,raw):return None
 job=s.issued[raw]
 if s.pending is not job or not s.valid():return[]
 src=s.source;ctx=_context(owner,e);registry=bind(owner,e,ctx);stage=job['stage'];body=stage['skill']==19130201
 targets=within(registry,ctx['position'],500)if body else()
 if src.generations is not None:targets=tuple(t for t in targets if src.generations.get(t.actor)==t.generation)
 if src.private_target:targets=tuple(t for t in targets if(t.actor,t.generation)==src.private_target)
 ctx=dict(ctx,target=None,target_powers={});rng=copy.deepcopy(owner.rng);builder=None;phase=None
 world=None if ctx['private']else copy.deepcopy(owner.state);draft=copy.deepcopy(owner.store.state)
 receipt='owned-fenghuo:'+_sha((src.scope,src.flow,src.generation,job['ordinal']))
 receipts=draft.travel['instance']['casts']if ctx['private']else world['receipts']
 if receipt in receipts:return[]
 quotes=[];deaths=[];damages=[];tails=[]
 from native_career_phase_sources import caster as source_caster
 from native_career_phase_bridge import quote_player,resolved_hit,finish,installed
 from world_mob_combat import _mob,_context as world_context,apply_quote
 from native_dungeon_packets import build_unit_powers,build_unit_dead,append_damage_feedback
 for target in targets:
  phase=_phase(owner,e,s,job,dict(ctx,target=target.actor),builder,rng,len(targets));builder=phase.builder
  caster=owner._player(ctx['position'])if ctx['private']else owner._caster(owner._sample());caster,_,_=source_caster(e,caster,stage['row'])
  npc=owner._npc(target.node)if ctx['private']else _mob(target.before,world_context(world),generation=target.generation,service_actor_ids=registry.service_ids)
  plan=quote_player(phase,phase.quote_owner,stage['skill'],caster,npc,root=ROOT,context=phase.facts,rng=rng,career_modifiers=phase.math,aggregate_combo=False,policy='offline-dungeon-combat-v1')
  resolved_hit(phase,plan)
  q=dict(context=world_context(world)if world is not None else dict(owner=e.actor,map_id=src.scope[1],scene=src.scope[2]),receipt=receipt+':'+str(target.actor),
   target=target.actor,generation=target.generation,template_id=target.before.get('template_id'),expected_position=target.physical,damage_plan=plan,
   death_token=f'{src.scope[2]}:{target.actor}:{target.generation}'if plan['killed']else None)
  quotes.append(q)
  if ctx['private']:
   ins=draft.travel['instance'];ins['hp'][str(target.actor)]=list(plan['new_hp'])
   if plan['killed']:
    from native_dungeon_units import prepare_death
    prepare_death(owner,draft,target.node,rng);deaths.append(target.actor)
  else:world,_=apply_quote(world,q)
  if plan['damage']:damages.append(damage_row(target.actor,plan))
  tails.append(build_unit_powers(target.actor,hp=plan['new_hp'],dingli=plan['new_dingli']))
  if plan['killed']:
   import time
   tails.append(build_unit_dead(target.actor,timestamp=int(time.time())))
 if phase is None:
  phase=_phase(owner,e,s,job,ctx,None,rng,0);phase.builder.add('hit',**dict(phase.facts,hit=False,damage=0))
 if ctx['private']:draft.travel['instance']['casts']=(receipts+[receipt])[-256:]
 else:world['receipts']=(receipts+[receipt])[-512:]
 commit=finish(phase,e.fresh_state(ctx['scope']),ctx,None,{},draft,world_draft=world,resolved=True,primary_deaths=tuple(deaths),primary_quotes=tuple(quotes))
 from native_career_target_motion_bridge import begin_or_ready,Pending,Prepared,validate_store_draft
 motion_context=dict(phase.facts,target_motion_actions=phase.builder.finish().actions,
  target_generation_map={t.actor:t.generation for t in targets})
 motion=begin_or_ready(owner,e,commit.action,motion_context,store_draft=commit.store)
 if isinstance(motion,Pending):return[]
 if isinstance(motion,Prepared):validate_store_draft(motion,commit.store)
 if not s.valid()or s.pending is not job:raise ValueError('风火剩余阶段来源在Store前改变')
 for target in targets:validate_target(target)
 try:
  if ctx['private']:owner._commit(commit.store)
  else:owner.store._commit(commit.store);owner.mall._restore()
 except OSError:
  if completion is not None:raise
  job['retry']=action_now(e)+.25;return[]
 result=installed(commit);owner.c.active[1].bag.effect_handler.powers.update(result['changes'])
 if ctx['private']:
  if quotes:
   from native_dungeon_units import install_hits
   tails.extend(install_hits(owner,quotes,derived=result['quotes'],effects=commit.action))
   for q in quotes:
    plan=q['damage_plan'];owner.emit('dungeon_player_hit',instance=owner.instance,stage=owner.index+1,spell=ROOT,resolved=plan['resolved_spell'],damage=plan['damage'],hp=tuple(plan['new_hp']),policy=POLICY)
 else:
  cast=owner.casts[(ROOT,src.flow)];owner._install_hit(result['world'],[*quotes,*result['quotes']],(ROOT,src.flow),dict(cast,entry_controller=id(e)),dict(skill_id=ROOT))
 from native_career_target_runtime import installed as install_motion
 result['packets'].extend(install_motion(owner,e,motion))
 s.done.add(job['ordinal']);s.pending=None;s.next=max(action_now(e),src.start+job['ordinal']*.375)if body and job['ordinal']<9 else action_now(e)
 if not body:s.active=False
 owner.emit('career_shendao_fenghuo_committed',ordinal=job['ordinal'],targets=[t.actor for t in targets],damage=sum(q['damage_plan']['damage']for q in quotes),policy=POLICY)
 feedback=append_damage_feedback(raw,damages,caster=e.actor,skill_id=ROOT,request_flow=job['flow'])if damages else raw
 if damages:
  from npc_terrain import show_native_damage_if_missing
  show_native_damage_if_missing(owner.terrain,ctx['scope'],feedback)
 live=os.environ.get('TD_FAST_MOVEMENT')=='1'
 bar_tail=[]
 if live and not body:
  from skill_protocol import build_cast_visual_probe
  from skill_cast_routines import FINISH
  bar_tail.append(build_cast_visual_probe(19130201,e.actor,src.flow,routine=FINISH,caster_direction=src.direction))
 if live and body and not damages:
  packets=[*tails,*result['packets'],*([build_unit_powers(e.actor,powers=result['changes'])]if result['changes']else[])]
 else:
  packets=[*bar_tail,feedback,*tails,*result['packets'],*([build_unit_powers(e.actor,powers=result['changes'])]if result['changes']else[])]
 if completion is not None:
  from native_entry_fenghuo_action import complete_hit
  s.last_completion=complete_hit(completion,s,job,commit,receipt,quotes,packets)
 return packets
