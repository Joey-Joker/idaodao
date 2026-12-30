"""Grounded LOCAL Shangshan superarmor retreat on its original Incoming Store.

Read jobs only. Pending attacks re-quote on the old NPC slot/RNG through the
existing runtime,not an independent timer/writer. Exact original guard must
still be active;no expired guard protection is invented while awaiting ground.
The original root visual carries31 only after Store;arrival remains unknown.
"""
from native_dungeon_damage import damage_row
from dataclasses import dataclass,replace
import copy,math,hashlib,struct
from native_career_state_patch import _freeze
from native_career_mechanic_state import profile_fingerprint
from native_career_motion_owner import _sample,MAX_DRIFT,MAX_STEP,QUERY_SECONDS
from native_career_target_registry import selected
from native_career_incoming import Deferred
from skill_protocol import build_cast_visual_probe
from common_motion_protocol import append_events
from skill_movement_protocol import build_move_event,MovePoint
from native_dungeon_packets import append_damage_feedback
from native_career_action_read import now as action_now, active as active_action

ROOT=18110001;FEATURE='shangshan.jingangsui_backstep'
ATTR='_career_counter_ground';_SEAL=object()
POLICY='LOCAL existing300cm grounded retreat on original paid Shangshan superarmor counter;native counter/backstep behavior unresolved'

def _hash(v):return hashlib.sha256(repr(_freeze(v)).encode()).hexdigest()
def _powers(o):
 p=copy.deepcopy(o.c.active[1].bag.effect_handler.powers);p.update(o.store.state.powers);return p

@dataclass(frozen=True)
class Ground:
 seal:object;owner:object;entry:object;key:tuple;guard:object;event_id:str;incoming_flow:int;target:object;store:object
 state:dict;powers:dict;rng:object;quote_hash:str;before_boss:dict;quoted_phase:int;begin:dict;direction:float;direction_origin:str
 points:tuple;ticket:object;terrain:object;deadline:float;signature:str
 boundary:object=None
 def __deepcopy__(self,memo):return self
 def __repr__(self):return f'Ground(key={self.key!r},ticket={self.ticket!r},deadline={self.deadline!r})'

class AwaitCounterGround(Deferred):
 def __init__(self,marker):
  self.marker=marker;super().__init__([dict(kind='caster_ground_wait',event=marker.event_id,feature=FEATURE)])

def _quote_hash(quote):
 # Only wall time changes on the original slot's fresh deterministic re-quote.
 q=copy.deepcopy(quote);q.pop('quoted_at',None);return _hash(q)

def _identity(target):
 from native_longshou_party import SharedNpcTarget
 return ('shared',target.member.instance,target.member.encounter.owner_lease.token,target.generation)if type(target)is SharedNpcTarget else('npc',id(target.node))

def _signature(j):return _hash((id(j.owner),id(j.entry),j.key,id(j.guard.cast),j.guard.scope,j.guard.root,
 j.guard.flow,j.guard.generation,j.guard.lease,j.guard.profile,j.event_id,j.incoming_flow,j.target.actor,j.target.generation,
 _identity(j.target),id(j.store),j.state,j.powers,j.rng,j.quote_hash,j.before_boss,j.quoted_phase,j.begin,j.direction,
 j.direction_origin,j.points,j.ticket,id(j.terrain),j.deadline,id(j.boundary)))

def _current(j,*,quoted_rng=None):
 import native_career_counter_owner as counter
 if type(j)is not Ground or j.seal is not _SEAL or j.signature!=_signature(j)or getattr(j.entry,ATTR,None)is not j:raise ValueError('Actual registered counter terrain job required')
 o=j.owner;e=j.entry;g=j.guard
 if(o.store.state is not j.store or e.state!=j.state or _powers(o)!=j.powers or o.terrain is not j.terrain
  or o.c.active[0].entry_skills is not e or o.c.profile is not e.profile or profile_fingerprint(e.profile)!=g.profile
  or e.generation!=g.generation or e.scope!=g.scope or o.casts.get((ROOT,g.flow))is not g.cast
  or not o.active()or not o.c.scene_ready or o.rng.getstate()!=(j.rng if quoted_rng is None else quoted_rng)):raise ValueError('Counter terrain source state/profile/lifetime changed')
 action=active_action(o)
 if j.boundary is not None and (action is None or action.boundary is not j.boundary):
  raise ValueError('Counter terrain original action boundary changed')
 if (j.boundary is None and e.clock()>=j.deadline) or action_now(e)>=g.lease['until']:
  raise ValueError('Actual counter guard/terrain admission expired')
 registry=j.target.registry
 if j.boundary is not None:
  from native_career_target_registry import bind
  registry=bind(o,e,action.context(dict(scope=g.scope)))
 live=selected(registry,j.target.actor);node=copy.deepcopy(live.before)
 from native_longshou_party import SharedNpcTarget
 shared=type(j.target)is SharedNpcTarget
 if shared:
  from native_longshou_party_incoming import source_for,validate_source
  source=source_for(o.shared_npc);validate_source(source)
  if(_identity(live)!=_identity(j.target)or node!=j.target.before or source.attack['npc']!=j.before_boss
   or source.attack['phase']!=j.quoted_phase):raise ValueError('Shared original NPC changed during counter terrain')
 elif j.target.registry.private:
  # The dungeon _attack wrapper may rewind the phase before the same slot retries.
  boss=copy.deepcopy(o.boss)
  if boss.get('phase')not in(j.before_boss.get('phase'),j.quoted_phase)or o._npc_phase()!=j.quoted_phase:
   raise ValueError('Original incoming phase source changed')
  boss['phase']=j.before_boss.get('phase');node['phase']=j.target.before.get('phase')
  if(live.node is not j.target.node or live.generation!=j.target.generation or node!=j.target.before
    or o.boss is not j.target.node or boss!=j.before_boss):
   raise ValueError('Actual incoming NPC lifetime/HP/AI changed during counter ground')
 else:
  from native_family_npc_combat import owns_attack
  if(live.node is not j.target.node or live.generation!=j.target.generation or node!=j.target.before
    or not owns_attack(o,live,j.event_id,j.incoming_flow)):
   raise ValueError('Original public NPC or attack slot changed during counter ground')
 from native_career_owner_facts import _controls
 if not _controls(e,g.scope,live,action_now(e),j.state)[0]:raise ValueError('Original counter target armor expired')
 current=counter.guard(o,e,dict(scope=g.scope),state=j.state)
 if current is None or current.cast is not g.cast or current.lease!=g.lease:raise ValueError('Actual original guard was revoked')
 s=_sample(o,g.scope)
 if(s['position'][3]!=j.begin['position'][3]or math.dist(s['physical_position'][:2],j.begin['physical_position'][:2])>MAX_DRIFT):raise ValueError('Actual counter physical origin drifted')
 return s

def discard(owner,e):
 if e.profile['id']==5:
  from native_wudu_baohun_incoming import discard as wudu_discard
  return wudu_discard(owner,e)
 j=getattr(e,ATTR,None)
 if type(j)is Ground and j.owner is owner:
  getattr(e,'_career_counter_ground_answers',{}).pop(j.ticket,None)
  setattr(e,ATTR,None);return True
 return False

def incoming_ready(owner,e,*,event_id=None):
 """Original poll only;True means re-quote current NPC event,never install."""
 if e.profile['id']==5:
  from native_wudu_baohun_incoming import incoming_ready as wudu_incoming_ready
  return wudu_incoming_ready(owner,e)
 j=getattr(e,ATTR,None)
 if j is None:return True
 if type(j)is not Ground:raise ValueError('Actual counter ground owner required')
 if j.guard.scope!=e.scope:
  discard(j.owner,e);return True
 if j.owner is not owner:raise ValueError('Actual counter ground owner required')
 try:_current(j)
 except (ValueError,OSError):
  discard(owner,e);return True
 if event_id is not None and j.event_id!=event_id:return False
 if j.boundary is not None and e.clock()>=j.deadline:return True
 # Retain the terrain answer until the original attack is re-quoted and committed.
 answer=getattr(e,'_career_counter_ground_answers',{}).get(j.ticket)
 if answer is None:
  answer=j.terrain.take(j.ticket)
  if answer is None:return False
  if not hasattr(e,'_career_counter_ground_answers'):e._career_counter_ground_answers={}
  e._career_counter_ground_answers[j.ticket]=copy.deepcopy(answer)
 return True

def _source(p,event_id):
 import native_career_counter_owner as counter
 counter.validate(p);d=p.defence;g=p.guard
 matches=[a for a in p.actions if a.get('kind')=='delegate_mechanic'and a.get('feature')==FEATURE]
 if not matches:return None
 if(len(matches)!=1 or g.root!=ROOT or g.entry.profile['id']!=0
  or matches[0].get('source_root')!=ROOT or matches[0].get('mode')!='original_counter_backstep'
  or len(p.quotes)!=1):raise ValueError('Actual described Shangshan superarmor backstep source required')
 if not p.quotes[0]['damage_plan']['hits']:raise ValueError('Original counter quote required before retreat')
 key=(g.scope,g.root,g.flow,g.generation,d.skill,d.flow,p.target.actor,p.target.generation,
      d.attack_quote['skill_id'],d.context['position'])
 if not d.registry.private:
  if event_id is None:raise ValueError('Original public incoming event required for counter retreat')
  key=(*key,event_id)
 return matches[0],key

def _unexecuted(p,action,reason):
 """Keep the terrain denial for retries until the attack Store commits."""
 import native_career_counter_owner as counter
 out=replace(p,actions=tuple(a for a in p.actions if a is not action),
  applied=(*p.applied,dict(kind='owned_counter_retreat_unexecuted',feature=FEATURE,source_root=ROOT,
   reason=reason,arrival_verified=False,motion_issued=False,damage_owner_preserved=True)),signature='')
 return replace(out,signature=counter._signature(out))

def retreat_points(wire,direction,prefix):
 return tuple(dict(key=f'{prefix}:{i}',x=round(wire[0]+math.cos(direction)*100*i),
   y=round(wire[1]+math.sin(direction)*100*i),layer=wire[3])for i in range(4))


def current_retreat(sample,origin,path):
 if(sample is None or sample['position'][3]!=origin[3]
  or math.dist(sample['physical_position'][:2],origin[:2])>MAX_DRIFT
  or abs(sample['physical_position'][2]-origin[2])>MAX_STEP):return None
 return (tuple(round(v)for v in sample['position']),*path[1:])


def grounded_path(owner,scope,points,s,answer,*,origin_tolerance=MAX_STEP):
 if(type(answer)is not dict or answer.get('scene')!=scope[2]or type(answer.get('points'))not in(list,tuple)or len(answer['points'])!=4):raise ValueError('Original counter terrain scene/count mismatch')
 rows={r.get('key'):r for r in answer['points']if type(r)is dict};path=[];physical_path=[];previous=None
 if len(rows)!=4:raise ValueError('Counter terrain key collision')
 for i,q in enumerate(points):
  r=rows.get(q['key'])
  if not r or r.get('ok')is not True or any(r.get(k)!=q[k]for k in('x','y'))or r.get('layer',q['layer'])!=q['layer']:raise ValueError('Counter terrain point binding failed')
  z=r.get('physical_z');wz=r.get('wire_z')
  if any(type(v)not in(int,float)or not math.isfinite(v)for v in(z,wz)):raise ValueError('Counter terrain height unproved')
  if i==0 and abs(z-s['physical_position'][2])>origin_tolerance or previous is not None and abs(z-previous)>MAX_STEP:raise ValueError('Counter terrain exceeds grounded step limit')
  previous=z;path.append((q['x'],q['y'],round(wz),q['layer']))
  physical_path.append((q['x'],q['y'],z,q['layer']))
 path[0]=tuple(round(v)for v in s['position'])
 physical_path[0]=tuple(s['physical_position'])+(s['position'][3],)
 from native_dungeon_tangxuanling_motion import constrain
 physical_path,path=constrain(owner,physical_path,path)
 from native_dungeon_jiuchi_motion import constrain as jiuchi_constrain
 _,path=jiuchi_constrain(owner,physical_path,path)
 return [tuple(round(v)for v in point)for point in path]

def prepare(p,*,event_id=None):
 """Before ActionOwner.prepare;returns resealed CounterPlan or awaits ground."""
 source=_source(p,event_id)
 if source is None:return p
 action,key=source;d=p.defence;o=d.owner;e=d.entry;g=p.guard
 j=getattr(e,ATTR,None)
 if j is not None and j.key!=key:discard(o,e);j=None
 if j is None:
  begin=_sample(o,g.scope);c=d.context
  angle=c.get('original_native_facing_radians');origin='original guarded native logical facing at actual current owned pose'
  if angle is None:
   angle=g.cast['request'].get('caster_direction');origin='LOCAL original current guard C2S castFloat facing fallback;not native current facing'
  if type(angle)not in(int,float)or not math.isfinite(angle):raise ValueError('Original owned numeric facing required for counter retreat')
  direction=angle+math.pi;wire=begin['position']
  points=retreat_points(wire,direction,f'counter-retreat:{g.flow}:{g.generation}:{d.flow}')
  ticket=o.terrain.request(g.scope[2],g.scope[0],g.scope[1],list(points),wire[2])
  if not ticket:return _unexecuted(p,action,'Original owned counter terrain unavailable')
  # Runtime advances NPC RNG before this quotation;the outer attack wrapper
  # restores it on Await,so retain that wrapper's actual before-NPC snapshot.
  from native_longshou_party import SharedNpcTarget
  shared=type(p.target)is SharedNpcTarget
  solo=d.registry.private and not shared
  rng=getattr(o,'_career_counter_rng_before',None) if solo else p.rng_before
  if rng is None:raise ValueError('Original NPC pre-quote RNG continuation capture required')
  boss=copy.deepcopy(o.boss if solo else p.target.before)
  prior=getattr(o,'_career_counter_before_boss',None) if solo else None
  if prior is not None:
   if(type(prior)is not tuple or len(prior)!=2 or prior[0]is not o.boss or type(prior[1])is not dict):raise ValueError('Actual original pre-NPC boss capture required')
   normalized=copy.deepcopy(boss);normalized['phase']=prior[1].get('phase')
   if normalized!=prior[1]:raise ValueError('Unquoted original NPC mutation before counter ground')
   boss=copy.deepcopy(prior[1])
  phase=o._npc_phase() if solo else d.shared_npc_source.attack['phase'] if shared else None
  boundary=active_action(o)
  boundary=None if boundary is None else boundary.boundary
  deadline=e.clock()+QUERY_SECONDS if boundary is not None else min(e.clock()+QUERY_SECONDS,g.lease['until'])
  j=Ground(_SEAL,o,e,key,g,event_id or f'npc-counter:{d.skill}:{d.flow}',d.flow,p.target,o.store.state,
   copy.deepcopy(e.state),_powers(o),rng,_quote_hash(d.attack_quote),boss,phase,begin,direction,origin,points,ticket,o.terrain,
   deadline,'',boundary)
  j=replace(j,signature=_signature(j))
  setattr(e,ATTR,j);raise AwaitCounterGround(j)
 # The re-quote consumes the original NPC RNG before this helper,while the
 # retained pre-NPC continuation remains owned by the original outer wrapper.
 s=_current(j,quoted_rng=p.rng_before)
 if _quote_hash(d.attack_quote)!=j.quote_hash:
  raise ValueError('Fresh original incoming quote changed before counter retreat')
 if j.boundary is not None and e.clock()>=j.deadline:
  return _unexecuted(p,action,'Original counter terrain query timeout')
 answers=getattr(e,'_career_counter_ground_answers',{})
 answer=answers.get(j.ticket)
 if answer is None:
  answer=j.terrain.take(j.ticket)
  if answer is not None:
   if not hasattr(e,'_career_counter_ground_answers'):e._career_counter_ground_answers={}
   e._career_counter_ground_answers[j.ticket]=copy.deepcopy(answer)
 if answer is None:raise AwaitCounterGround(j)
 try:path=grounded_path(o,g.scope,j.points,s,answer)
 except ValueError as exc:return _unexecuted(p,action,str(exc))
 if len(path)==1:return _unexecuted(p,action,'Document control prevents counter displacement')
 packet=append_events(build_cast_visual_probe(ROOT,e.actor,g.flow,routine=0x101),[build_move_event([MovePoint(*v)for v in path],j.direction)])
 plan=p.quotes[0]['damage_plan']
 if plan['damage']:packet=append_damage_feedback(packet,[damage_row(p.target.actor,plan)])
 if len(p.packets)!=1:raise ValueError('One actual original counter visual required for backstep')
 state=copy.deepcopy(p.state);receipt='counter-retreat:'+_hash(key)
 st=state.setdefault('status',{});ledger=st.setdefault('career_counter_motion_receipts',[])
 if receipt in ledger:raise ValueError('Original counter retreat already committed')
 st['career_counter_motion_receipts']=(ledger+[receipt])[-256:]
 st['career_counter_motion_issued']=dict(root=ROOT,flow=g.flow,generation=g.generation,scope=g.scope,
  endpoint=path[-1],arrival_verified=False,policy=POLICY,direction_origin=j.direction_origin)
 store=p.store
 if d.registry.private:
  store=copy.deepcopy(store);ins=store.travel['instance']
  if receipt in ins['casts']:raise ValueError('Original counter retreat durable receipt already consumed')
  ins['casts']=(ins['casts']+[receipt])[-256:]
 applied=(*p.applied,dict(kind='owned_counter_retreat',feature=FEATURE,source_root=ROOT,receipt=receipt,policy=POLICY,
  arrival_verified=False,origin=tuple(s['physical_position'])+(s['position'][3],),path=tuple(path),
  direction=j.direction,packet=packet.hex()))
 import native_career_counter_owner as counter
 out=replace(p,state=state,store=store,packets=(packet,),actions=tuple(a for a in p.actions if a is not action),applied=applied,signature='')
 return replace(out,signature=counter._signature(out))


def settle_after_store(action,state):
 motion=next((row for row in action.applied if row['kind']=='owned_counter_retreat'),None)
 if motion is None:return action.packets
 owner=action.owner;scope=action.scope
 # 保存后的运动用地形桥当前采样；本次伤害仍使用已提交的动作快照。
 sample=owner.terrain.player_sample(scope[2],scope[0],scope[1])if owner.terrain is not None else None
 path=current_retreat(sample,motion['origin'],motion['path'])
 packet=bytes.fromhex(motion['packet'])
 from native_dungeon_packets import _cast_layout
 from common_motion_protocol import _one
 _,count_at,_,_=_cast_layout(packet)
 offset=count_at+1;end=_one(packet,offset)
 event=b''if path is None else build_move_event([MovePoint(*p)for p in path],motion['direction'])
 result=bytearray(packet[:offset]+event+packet[end:])
 result[count_at]-=int(path is None);struct.pack_into('>I',result,0,len(result))
 if path is None:
  previous=(action.before_state or{}).get('status',{}).get('career_counter_motion_issued')
  if previous is None:state['status'].pop('career_counter_motion_issued',None)
  else:state['status']['career_counter_motion_issued']=copy.deepcopy(previous)
 return tuple(bytes(result)if raw==packet else raw for raw in action.packets)
