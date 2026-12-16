"""Actual Blood Pojun two explosions,source numeric leaf121042/radius350.

Only the real selected physical decorator+positive first original hit+its
actual primary Store can schedule. Two LOCAL .5s current pulses use Tick's
original ActionOwner/RNG/death/reward Store. Numeric-only leaf projection
never grants child C2S/behavior;no recursive hit callbacks or extra root fees.
"""
from dataclasses import dataclass,replace
import copy,math
from native_career_mechanic_state import profile_fingerprint
from native_career_target_registry import selected,within,point
from native_career_sequence import _sha,_row_stamp

ROOT=12104001;LEAF=12104201;GROUP=12104101;KEY='career_tianxiang_explosions';CAP='tx_explosion_cap';_SEAL=object();LIMIT=128
POLICY='original physical12104101->numeric12104201/ref1round350;LOCAL2extra explosions every.5;single actualTick Store'
@dataclass(frozen=True)
class Source:
 seal:object;key:str;owner:object;entry:object;phase:object;scope:tuple;profile:str;session:object;flow:int;generation:int
 target:object;primary:dict;center:tuple;row:dict;row_stamp:str;generation_map:tuple;until:float;signature:str
 def __deepcopy__(self,memo):return self

def _hash(c):return _sha((c.key,id(c.owner),id(c.entry),id(c.phase.builder),c.scope,c.profile,c.session,c.flow,c.generation,c.target.actor,c.target.generation,id(c.target.node),c.primary,c.center,c.row,c.row_stamp,c.generation_map,c.until,POLICY))
def _tables(e):
 for name in('_tx_explosion_pending','_tx_explosion_committed'):
  if not hasattr(e,name):setattr(e,name,{})
 return e._tx_explosion_pending,e._tx_explosion_committed
def _bounded(rows):
 while len(rows)>LIMIT:rows.pop(next(iter(rows)))
def enabled(e):return e.profile.get('id')==7 and e.profile.get('_description_semantics_enabled')is True
def _selected(e):
 from native_knack_effects import expand_groups
 return GROUP in e.profile.get('_knack_deco_groups',())and set(expand_groups([GROUP]))<=set(e.profile.get('deco_ids',()))
def capture(p,primary):
 if(p is None or not enabled(p.controller)or p.issued['root']!=ROOT or not primary or primary.get('damage',0)<=0 or primary.get('derived_event')):return
 e=p.controller
 if not _selected(e):return
 request=[a for a in p.builder.actions if a.get('kind')=='periodic_area_damage'and a.get('source_root')==ROOT and a.get('coefficient_from_root')==ROOT and a.get('additional_hits')==2 and a.get('interval_seconds')==.5 and a.get('trigger_recursive')is False and a.get('charge_again')is False]
 if not request:return
 if len(request)!=1 or request[0].get('target')!=p.facts['target']:raise ValueError('Exact current Blood2explosion request required')
 from native_career_phase_bridge import Phase,_SEAL as PHASE_SEAL
 from native_career_target_registry import bind
 from native_career_phase_sources import catalog
 if type(p)is not Phase or p.seal is not PHASE_SEAL or not any(q is p.issued for q in e.issued.values()):raise ValueError('Actual issued Blood primary Phase required')
 target=selected(bind(p.owner,e,p.facts),p.facts['target']);row=e.stage_row(ROOT,LEAF)
 g=row['selection']
 if((g['cooperatorType'],g['refPoint'],g['method'],g['modelType'],g['range'])!=(1,1,5,2,350)or LEAF not in e.row(ROOT)['subSkills']['values']or catalog(e,row)[1]!=(LEAF,)):raise ValueError('Original physical-bound explosion leaf/round350 changed')
 if(primary.get('caster')!=e.actor or primary.get('target')!=target.actor or primary['damage']!=primary['expected_hp'][0]-primary['new_hp'][0]):raise ValueError('Actual monotone Blood primary HP loss required')
 cast=p.owner.casts.get((ROOT,p.issued['flow']))
 if not cast or cast.get('charged')is not True or cast.get('entry_generation')!=p.generation:raise ValueError('Actual paid Blood root required')
 key='tx-explosion:'+_sha((p.scope,p.issued['flow'],p.generation,p.issued['ordinal'],target.actor,target.generation,primary))
 c=Source(_SEAL,key,p.owner,e,p,p.scope,profile_fingerprint(e.profile),getattr(p.owner.c,'session_nonce',None),p.issued['flow'],p.generation,target,copy.deepcopy(primary),target.physical,copy.deepcopy(row),_row_stamp(e,ROOT,LEAF),tuple(sorted(cast.get('generation_map',{}).items())),p.facts['now']+1.5,'');c=replace(c,signature=_hash(c))
 pending,_=_tables(e);pending[key]=c;_bounded(pending)
 p.builder.state.setdefault('status',{}).setdefault(KEY,{})[key]=dict(cap=key,next=p.facts['now']+.5,remaining=2,index=0)
 p.builder.actions[:]=[a for a in p.builder.actions if a not in request]

def installed(commit):
 if commit is None or not enabled(commit.phase.controller)or commit.phase.issued['root']!=ROOT:return
 from native_career_phase_bridge import Commit,_SEAL as PHASE_SEAL
 from native_career_action_owner import _fingerprint
 if type(commit)is not Commit or commit.seal is not PHASE_SEAL:raise ValueError('Actual Blood explosion phase Store required')
 p=commit.phase;e=p.controller;a=commit.action;pending,done=_tables(e)
 if a.token not in getattr(e,'_career_action_installed',{})or p.owner.store.state is not commit.store or a.payload_sha256!=_fingerprint(a):raise ValueError('Actual installed Blood ActionOwner Store required')
 for key in a.state.get('status',{}).get(KEY,{}):
  c=pending.get(key)
  if c is None or c.phase.builder is not p.builder:continue
  if c.signature!=_hash(c):raise ValueError('Actual Blood explosion source changed')
  if p.facts['private']:
   hp=a.store_patch_base.travel['instance']['hp'].get(str(c.target.actor))
   if tuple(hp or())!=tuple(c.primary['new_hp']):raise ValueError('Actual source Blood HP missing from sameStore')
  else:
   n=(a.after_world_state or{}).get('mobs',{}).get(c.target.actor)
   if not n or n['generation']!=c.target.generation or n['hp'][0]>c.primary['new_hp'][0]:raise ValueError('Actual source Blood World HP missing')
  done[key]=(c,a.token);_bounded(done);pending.pop(key,None)
  cursor=getattr(e,'_career_tick_cursor',None);due=a.state['status'][KEY][key]['next']
  if cursor and tuple(cursor['scope'])==c.scope and cursor['profile']==c.profile and cursor['next_at']>due:e._career_tick_cursor=dict(cursor,next_at=due)

def _cap(e,key,facts):
 _,done=_tables(e);pair=done.get(key)
 if not pair:raise ValueError('Actual committed explosion source missing')
 c,token=pair;o=c.owner
 if(c.seal is not _SEAL or c.entry is not e or c.signature!=_hash(c)or c.profile!=profile_fingerprint(e.profile)or not _selected(e)
  or c.scope!=e.scope or c.scope!=tuple(facts['scope'])or c.generation!=e.generation or getattr(o.c,'session_nonce',None)!=c.session
  or token not in getattr(e,'_career_action_installed',{})or not e.clock()<c.until or o.c.active[0].entry_skills is not e or o.c.profile is not e.profile
  or not o.active()or not o.c.scene_ready or o.c.npcs.scene!=c.scope[2]or o.store.state.powers[0][0]<=0 or _row_stamp(e,ROOT,LEAF)!=c.row_stamp):raise ValueError('Explosion source scope/profile/generation/expiry changed')
 cast=o.casts.get((ROOT,c.flow))
 if not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=c.generation:raise ValueError('Actual Blood cast lifetime changed')
 return c

def _center(c,registry):
 try:
  t=selected(registry,c.target.actor)
  if t.generation!=c.target.generation:raise ValueError('Original explosion target respawned')
  return t.physical
 except ValueError:
  node=registry.owner.boss if registry.private else registry.owner.state['mobs'].get(c.target.actor)
  if not node or(node is not c.target.node if registry.private else node.get('generation')!=c.target.generation):raise ValueError('Original explosion center lifetime changed')
  if node['hp'][0]!=0:raise
  return c.center

def prepare_tick(e,state,facts,registry):
 out=copy.deepcopy(state);records=out.setdefault('status',{}).setdefault(KEY,{});actions=[]
 if not enabled(e):return out,actions
 for key,r in list(records.items()):
  try:c=_cap(e,key,facts);center=_center(c,registry)
  except(ValueError,KeyError):records.pop(key,None);continue
  if r['remaining']<=0:records.pop(key,None);continue
  if facts['now']<r['next']:continue
  targets=within(registry,center,350)
  for t in targets:
   if not registry.private and dict(c.generation_map).get(t.actor)!=t.generation:continue
   actions.append(dict(kind='owned_periodic_damage',source_root=ROOT,coefficient_from_root=ROOT,**{CAP:key},target=t.actor,target_generation=t.generation,pulse_index=r['index']+1,pulse_center=list(center),counter_receipt=key+':'+str(r['index']+1),trigger_recursive=False,resources_consumed=False,coefficient_policy=POLICY))
  r.update(next=facts['now']+.5,remaining=r['remaining']-1,index=r['index']+1)
 return out,actions

def _action(e,action,context):
 c=_cap(e,action.get(CAP),context);r=(e.state or{}).get('status',{}).get(KEY,{}).get(c.key)
 allowed={'kind','source_root','coefficient_from_root',CAP,'target','target_generation','pulse_index','pulse_center','counter_receipt','trigger_recursive','resources_consumed','coefficient_policy'}
 if(set(action)!=allowed or action.get('counter_receipt')!=c.key+':'+str(action.get('pulse_index'))or action.get('resources_consumed')is not False or action.get('coefficient_policy')!=POLICY
  or action.get('source_root')!=ROOT or action.get('coefficient_from_root')!=ROOT or action.get('kind')!='owned_periodic_damage'or action.get('trigger_recursive')is not False
  or not r or not 0<r['remaining']<=2 or action.get('pulse_index')!=r['index']+1 or context['now']<r['next']):raise ValueError('Exact current due explosion budget required')
 from native_career_target_registry import bind
 registry=bind(c.owner,e,context);center=_center(c,registry);target=selected(registry,action.get('target'))
 if(tuple(action.get('pulse_center',()))!=center or target.generation!=action.get('target_generation')or target.physical[3]!=center[3]or math.dist(target.physical[:3],center[:3])>350
  or not registry.private and dict(c.generation_map).get(target.actor)!=target.generation):raise ValueError('Actual same-generation explosion radius target changed')
 return c,center

def next_due(state,now):
 due=[r['next']for r in state.get('status',{}).get(KEY,{}).values()if r.get('remaining',0)>0]
 return max(now,min(due))if due else None

def coefficient(e,action,context,source):
 if CAP not in action:return None
 c,center=_action(e,action,context)
 from native_dungeon_damage import _raw_node,player_from_profile
 data=player_from_profile(e.profile,e.actor,position=context['position']).skill_catalog;base=_raw_node(e.stage_row(ROOT,ROOT));native=_raw_node(c.row)
 base.update(fields=copy.deepcopy(native['fields']),selection=dict(distanceMin=0,distanceMax=350,range=350),has_logic=False,functions={},declared_subskills=[])
 base['source']=POLICY;data['nodes'][str(ROOT)]=base
 return ROOT,None,ROOT,False,data

def caster(e,action,context,value):
 if CAP not in action:return value
 _,center=_action(e,action,context)
 return replace(value,position=point(center),attack_source_actor=0,adapter_notes=(*value.adapter_notes,POLICY))

def metadata(action):
 return {CAP:action[CAP],'tx_explosion_pulse':action['pulse_index'],'tx_explosion_center':action['pulse_center']}if CAP in action else{}

def validate_proposal(p):
 seen=set()
 for q in p.quotes:
  plan=q['damage_plan'];key=plan.get(CAP)
  if key is None:continue
  identity=(key,plan['tx_explosion_pulse'],q['target'])
  if identity in seen:raise ValueError('One actual source explosion pulse cannot hit same target twice')
  seen.add(identity)
  c=_cap(p.controller,key,dict(scope=p.scope,now=p.controller.clock()))
  center=_center(c,p.registry);target=selected(p.registry,q['target'])
  record=p.before_state.get('status',{}).get(KEY,{}).get(key)
  if(not record or record['remaining']<=0 or plan['tx_explosion_pulse']!=record['index']+1 or tuple(plan['tx_explosion_center'])!=center
   or target.generation!=q['generation']or target.physical[3]!=center[3]or math.dist(target.physical[:3],center[:3])>350
   or not p.registry.private and dict(c.generation_map).get(q['target'])!=q['generation']):raise ValueError('Explosion quoted source/pulse/center/generation changed')
