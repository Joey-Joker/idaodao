"""爆魂受击遁离：原第二段报价、命中植蛊与原入站伤害共用一次Store。"""
from dataclasses import dataclass,replace,asdict
import copy,math
from native_career_target_registry import within,validate as validate_target
from native_career_mechanic_dispatch import Builder
from native_career_mechanic_facts import augment
from native_career_mechanic_state import profile_fingerprint
from native_dungeon_damage import catalog_from_profile,_raw_node,quote_attack,POLICY,damage_row
from native_career_damage_modifiers import bind as bind_math
from native_career_state_patch import _freeze
from native_dungeon_packets import append_damage_feedback
from skill_protocol import build_cast_visual_probe
import hashlib
from native_career_action_read import now as action_now, active as active_action

ROOT=17101001;SECOND=17101201;_SEAL=object()
SOURCE_POLICY='current Baohun incoming-triggered original17101201 circle460cm;one original incoming Store'
GROUND_ATTR='_wudu_baohun_incoming_ground'

def _hash(value):return hashlib.sha256(repr(_freeze(value)).encode()).hexdigest()

@dataclass(frozen=True)
class Ground:
 owner:object;entry:object;cast:object;lease:dict;scope:tuple;flow:int;event_id:str;profile:str;state:dict;store:object
 powers:dict;boss:dict;rng:object;quote:str;begin:dict;direction:float;points:tuple;ticket:object;terrain:object;signature:str
 boundary:object=None;deadline:float=None
 def __deepcopy__(self,memo):return self

def _ground_signature(j):
 return _hash((id(j.owner),id(j.entry),id(j.cast),j.lease,j.scope,j.flow,j.event_id,j.profile,j.state,id(j.store),
  j.powers,j.boss,j.rng,j.quote,j.begin,j.direction,j.points,j.ticket,id(j.terrain),id(j.boundary),j.deadline))

def _current_ground(j,*,quoted_rng=None):
 from native_career_motion_owner import _sample,MAX_DRIFT
 if(type(j)is not Ground or j.signature!=_ground_signature(j)or getattr(j.entry,GROUND_ATTR,None)is not j):
  raise ValueError('Original Baohun ground request required')
 o=j.owner;e=j.entry;boss=copy.deepcopy(o.boss);boss['phase']=j.boss['phase']
 action=active_action(o)
 if j.boundary is not None and (action is None or action.boundary is not j.boundary):
  raise ValueError('Baohun terrain original action boundary changed')
 powers=dict(o.c.active[1].bag.effect_handler.powers);powers.update(o.store.state.powers)
 if(e.state!=j.state or o.store.state is not j.store or powers!=j.powers or boss!=j.boss
  or e.scope!=j.scope or profile_fingerprint(e.profile)!=j.profile or o.terrain is not j.terrain
  or action_now(e)>=j.lease['incoming_until']or o.casts.get((ROOT,j.lease['flow']))is not j.cast
  or o.rng.getstate()!=(j.rng if quoted_rng is None else quoted_rng)):
  raise ValueError('Original Baohun incoming terrain source changed')
 sample=_sample(o,j.scope)
 if(sample['position'][3]!=j.begin['position'][3]
  or math.dist(sample['physical_position'][:2],j.begin['physical_position'][:2])>MAX_DRIFT):
  raise ValueError('Baohun retreat actual origin drifted')
 return sample

def discard(owner,e):
 j=getattr(e,GROUND_ATTR,None)
 if type(j)is Ground and j.owner is owner:
  getattr(e,'_wudu_baohun_ground_answers',{}).pop(j.ticket,None);setattr(e,GROUND_ATTR,None);return True
 return False

def incoming_ready(owner,e):
 j=getattr(e,GROUND_ATTR,None)
 if j is None:return True
 try:_current_ground(j)
 except (ValueError,OSError):discard(owner,e);return True
 if j.boundary is not None and e.clock()>=j.deadline:return True
 if j.ticket in getattr(e,'_wudu_baohun_ground_answers',{}):return True
 answer=j.terrain.take(j.ticket)
 if answer is None:return False
 if not hasattr(e,'_wudu_baohun_ground_answers'):e._wudu_baohun_ground_answers={}
 e._wudu_baohun_ground_answers[j.ticket]=copy.deepcopy(answer);return True

def _retreat(defence,lease,cast):
 from native_career_motion_owner import _sample,MAX_STEP
 from native_career_counter_motion import AwaitCounterGround
 o=defence.owner;e=defence.entry;scope=defence.scope
 quote=copy.deepcopy(defence.attack_quote);quote.pop('quoted_at',None);stamp=_hash(quote)
 j=getattr(e,GROUND_ATTR,None)
 if j is not None and(j.cast is not cast or j.flow!=defence.flow):discard(o,e);j=None
 if j is None:
  begin=_sample(o,scope);angle=defence.context.get('original_native_facing_radians',cast['request']['caster_direction'])
  if type(angle)not in(int,float)or not math.isfinite(angle):raise ValueError('Actual owned Baohun facing required')
  direction=angle+math.pi;wire=begin['position']
  points=tuple(dict(key=f'baohun-retreat:{lease["flow"]}:{lease["generation"]}:{defence.flow}:{i}',
   x=round(wire[0]+math.cos(direction)*300*i/3),y=round(wire[1]+math.sin(direction)*300*i/3),layer=wire[3])for i in range(4))
  ticket=o.terrain.request(scope[2],scope[0],scope[1],list(points),wire[2])
  if not ticket:return None,'original owned terrain unavailable'
  prior=o._career_counter_before_boss
  if prior[0]is not o.boss:raise ValueError('Original pre-incoming NPC snapshot required')
  action=active_action(o)
  boundary=None if action is None else action.boundary
  from native_career_motion_owner import QUERY_SECONDS
  deadline=None if boundary is None else e.clock()+QUERY_SECONDS
  j=Ground(o,e,cast,copy.deepcopy(lease),scope,defence.flow,f'baohun:{lease["flow"]}:{defence.flow}',
   profile_fingerprint(e.profile),copy.deepcopy(e.state),o.store.state,defence._actual_powers(),copy.deepcopy(prior[1]),
   o._career_counter_rng_before,stamp,begin,direction,points,ticket,o.terrain,'',boundary,deadline)
  j=replace(j,signature=_ground_signature(j));setattr(e,GROUND_ATTR,j);raise AwaitCounterGround(j)
 sample=_current_ground(j,quoted_rng=o.rng.getstate())
 if stamp!=j.quote:raise ValueError('Original deterministic Baohun incoming quote changed')
 if j.boundary is not None and e.clock()>=j.deadline:
  return None,'original Baohun terrain query timeout'
 answer=getattr(e,'_wudu_baohun_ground_answers',{}).get(j.ticket)
 if answer is None:raise AwaitCounterGround(j)
 if(type(answer)is not dict or answer.get('scene')!=scope[2]or len(answer.get('points',()))!=4):
  return None,'original terrain scene/count mismatch'
 rows={r.get('key'):r for r in answer['points']};path=[];physical_path=[];previous=None
 for q in j.points:
  r=rows.get(q['key'])
  if(not r or r.get('ok')is not True or any(r.get(k)!=q[k]for k in('x','y'))or r.get('layer',q['layer'])!=q['layer']):
   return None,'original terrain point binding failed'
  z=r.get('physical_z');wz=r.get('wire_z')
  if any(type(v)not in(int,float)or not math.isfinite(v)for v in(z,wz)):
   return None,'original terrain height unproved'
  if(previous is None and abs(z-sample['physical_position'][2])>MAX_STEP or previous is not None and abs(z-previous)>MAX_STEP):
   return None,'original terrain step exceeds grounded limit'
  previous=z;path.append((q['x'],q['y'],round(wz),q['layer']))
  physical_path.append((q['x'],q['y'],z,q['layer']))
 path[0]=tuple(round(v)for v in sample['position'])
 physical_path[0]=tuple(sample['physical_position'])+(sample['position'][3],)
 from native_dungeon_jiuchi_motion import constrain
 _,path=constrain(o,physical_path,path)
 if len(path)<2:return None,'Jiuchi control prevents Baohun retreat'
 path=[tuple(round(v)for v in point[:3])+(point[3],)for point in path]
 return (path,j.direction),None

@dataclass(frozen=True)
class Counter:
 seal:object;defence:object;cast:object;lease:dict;profile:str;state:dict;actions:tuple
 store:object;powers:dict;quotes:tuple;packets:tuple;targets:tuple;deaths:tuple;rng_before:object;rng_after:object;signature:str

def _signature(p):
 return _hash((id(p.defence),id(p.cast),p.lease,p.profile,p.state,p.actions,asdict(p.store),p.powers,p.quotes,
  tuple(packet.hex()for packet in p.packets),tuple((t.actor,t.generation,t.before)for t in p.targets),p.deaths,p.rng_before,p.rng_after))

def validate(p):
 if type(p)is not Counter or p.seal is not _SEAL or p.signature!=_signature(p):raise ValueError('Original Baohun incoming proposal required')
 d=p.defence;e=d.entry;o=d.owner;d._validate_owner()
 live=e.state['career_semantics']['5']['statuses'].get('baohun_armed')
 if(live!=p.lease or action_now(e)>=live['incoming_until']or profile_fingerprint(e.profile)!=p.profile
  or o.casts.get((ROOT,live['flow']))is not p.cast or o.rng.getstate()!=p.rng_before):
  raise ValueError('Original paid Baohun incoming source changed')
 for target in p.targets:validate_target(target)
 return True

def prepare(defence,batch,state,context,actions):
 e=defence.entry;o=defence.owner
 requested=[a for a in actions if a['kind']=='authorized_followup'and a.get('source_root')==ROOT]
 if not requested:return None
 defence._validate_owner();batch.validate(e.profile,defence._base_state,context)
 lease=defence._base_state['career_semantics']['5']['statuses']['baohun_armed']
 if(len(requested)!=1 or requested[0].get('skill')!=SECOND or context.get('hit')is not True
  or context['damage']<=0 or action_now(e)>=lease['incoming_until']or lease['generation']!=e.generation):
  raise ValueError('Actual timely damaging hit during paid Baohun required')
 cast=o.casts.get((ROOT,lease['flow']))
 if(not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
  or cast.get('entry_generation')!=e.generation):raise ValueError('Actual original paid Baohun cast required')
 if not defence.registry.private:raise ValueError('Actual public NPC incoming source required')
 motion,motion_reason=_retreat(defence,lease,cast)
 row=e.stage_row(ROOT,SECOND);shape=row['selection']
 if(shape['method'],shape['modelType'],shape['range'])!=(2,2,460):raise ValueError('Original second Baohun round selection changed')
 targets=tuple(within(defence.registry,context['position'],460))
 draft=copy.deepcopy(o.store.state);after=copy.deepcopy(state);rng=copy.deepcopy(o.rng);rng_before=o.rng.getstate()
 powers={i:(v,m)for i,v,m in batch.after_powers};quotes=[];packets=[];deaths=[]
 remaining=[a for a in actions if a not in requested and not(a['kind']=='retreat'and a.get('source_root')==ROOT)]
 from native_career_effects import modify_combatant
 from native_career_target_conditions import amplify
 data=catalog_from_profile(e.profile);data['nodes'][str(ROOT)]=_raw_node(e.row(ROOT));data['nodes'][str(SECOND)]=_raw_node(row)
 for target in targets:
  facts=augment(o,e,dict(context,target=target.actor,powers=powers),root=ROOT,flow=lease['flow'],
   generation=e.generation,phase=SECOND,ordinal=2,row=row,event_id=context['event_id']+':baohun:'+str(target.actor))
  facts.update(phase_role='second',target_count=len(targets),damage_source='owner')
  builder=Builder(e.profile,after,facts);builder.add('before_damage')
  clone=copy.copy(e);clone._career_mirror_source=e;clone.state=builder.state
  caster=modify_combatant(clone,o._player(context['position']));npc=modify_combatant(clone,o._npc(target.node))
  values=amplify(e,target.actor,builder.modifiers,registry=defence.registry)
  math_=bind_math(values,actor=e.actor,target=target.actor,root=ROOT,skill=SECOND,scope=defence.scope,
   flow=lease['flow'],generation=e.generation,phase='actual-Baohun-incoming-second')
  plan=quote_attack(ROOT,caster,npc,policy=POLICY,rng=rng,catalog_data=data,resolved_spell=SECOND,
   aggregate_combo=False,career_modifiers=math_,now=action_now(e))
  plan.update(source_career_root=ROOT,coefficient_from_root=ROOT,coefficient_policy=SOURCE_POLICY,derived_event=True,trigger_recursive=False)
  if plan['damage']>0 and any(h['hit']for h in plan['hits']):
   builder.add('hit',hit=True,damage=plan['damage'],killed=plan['killed'],critical=any(h['critical']for h in plan['hits']))
  result=builder.finish();after=result.apply_to_state(after);powers={i:(v,m)for i,v,m in result.after_powers};remaining.extend(result.actions)
  receipt='baohun-incoming:'+_hash((defence.scope,lease['flow'],e.generation,context['event_id'],target.actor,target.generation))
  ins=draft.travel['instance'];saved=ins['hp'].get(str(target.actor))
  if tuple(saved or target.before['hp'])!=tuple(plan['expected_hp']):raise ValueError('Baohun original HP journal changed')
  ins['hp'][str(target.actor)]=list(plan['new_hp']);ins['casts']=(ins['casts']+[receipt])[-256:]
  q=dict(context=dict(owner=e.actor,map_id=defence.scope[1],scene=defence.scope[2]),receipt=receipt,
   target=target.actor,generation=target.generation,template_id=target.before.get('template_id'),expected_position=target.physical,
   damage_plan=plan,death_token=f'{defence.scope[2]}:{target.actor}:{target.generation}'if plan['killed']else None,
   derived_event=True,resources_consumed=False,rewards=None)
  quotes.append(q)
  if plan['killed']:deaths.append(dict(receipt=receipt,target=target.actor,generation=target.generation,private=True,quote=q,requires_existing_death_owner=True))
 visual=build_cast_visual_probe(SECOND,e.actor,lease['flow'],routine=0x101,caster_direction=cast['request']['caster_direction'])
 if motion is not None:
  from common_motion_protocol import append_events
  from skill_movement_protocol import build_move_event,MovePoint
  path,direction=motion;visual=append_events(visual,[build_move_event([MovePoint(*v)for v in path],direction)])
 after.setdefault('status',{})['wudu_baohun_incoming_motion']=dict(root=ROOT,flow=lease['flow'],generation=e.generation,
  issued=motion is not None,endpoint=motion[0][-1]if motion else None,unexecuted_reason=motion_reason,
  arrival_verified=False,policy='LOCAL described immediate backward retreat300cm;original owned terrain and same incoming Store')
 connected=[damage_row(q['target'],q['damage_plan'])for q in quotes if q['damage_plan']['damage']]
 if connected:visual=append_damage_feedback(visual,connected)
 packets.append(visual)
 changes={i:v for i,v in powers.items()if v!={j:(cur,mx)for j,cur,mx in batch.after_powers}[i]}
 for i,v in changes.items():
  if i in(0,1,4):draft.powers[i]=v
 p=Counter(_SEAL,defence,cast,copy.deepcopy(lease),profile_fingerprint(e.profile),after,tuple(remaining),draft,changes,
  tuple(quotes),tuple(packets),targets,tuple(deaths),rng_before,rng.getstate(),'')
 return replace(p,signature=_signature(p))

def compose_action(p,action):
 validate(p)
 import native_career_action_owner as owner_actions
 owner_actions.validate(action,cooldowns=p.defence.owner.cooldowns)
 if(action.owner is not p.defence.owner or action.controller is not p.defence.entry or action.rng_before!=p.rng_before):
  raise ValueError('Baohun must join the original incoming ActionOwner')
 targets={t.actor:t for t in action.targets};nodes=dict(action.private_nodes)
 for target in p.targets:
  targets[target.actor]=target;plans=[q['damage_plan']for q in(*p.quotes,*action.quotes)if q['target']==target.actor]
  if not plans:continue
  from native_dungeon_combat import healed_hp,final_quoted_hp
  hp=final_quoted_hp(action,target.actor)
  if hp!=tuple(plans[-1]['new_hp'])and not healed_hp(action,target.actor,hp):raise ValueError('Baohun final quoted HP differs')
  node=copy.deepcopy(nodes.get(target.actor,target.before));node.update(hp=hp,dingli=tuple(plans[-1]['new_dingli']),aggro=True);nodes[target.actor]=node
 powers=dict(p.powers);powers.update(dict(action.power_changes))
 out=replace(action,targets=tuple(targets.values()),private_nodes=tuple(nodes.items()),quotes=p.quotes+action.quotes,
  store_patch_base=copy.deepcopy(p.defence.owner.store.state),packets=p.packets+action.packets,
  applied=(*action.applied,dict(kind='owned_baohun_incoming_second',source_root=ROOT,policy=SOURCE_POLICY)),
  death_requests=p.deaths+action.death_requests,power_changes=tuple(sorted(powers.items())),payload_sha256='')
 return replace(out,payload_sha256=owner_actions._fingerprint(out))
