"""Original Xueyi11113001 lifecycle on the existing owner transaction.

No writer/timer/native read. LOCAL typed2 RID allocation and authoritative
grounded presence require an actual post-Store sendall receipt;this is not
native physics observation. C2S vector words are never guessed as a point.
"""
from dataclasses import dataclass,replace,asdict
from collections import OrderedDict
import copy,hashlib,math,struct
from native_career_state_patch import make,apply,_freeze
from native_career_mechanic_state import profile_fingerprint
from native_entry_motion import sample,MAX_STEP,MAX_DRIFT
from npc_protocol import NpcSpawn,build_npc_leave
from native_dungeon_packets import build_unit_powers
from native_world_mob_runtime import actor_id as typed_npc_allocator
from native_xueyi_sister_source import TEMPLATE,original_config,build_candidate_spawn

NAMESPACE='career_sister_owner';POLICY='LOCAL grounded original11113001 sister after actual sendall;not native physics ACK'
SUMMON=11141068;RECALL=11141006;HANDS=11141007;_SEAL=object()

def _hash(v):return hashlib.sha256(repr(_freeze(v)).encode('utf8')).hexdigest()
def _branch(s):return(s or{}).get(NAMESPACE)
def _point(p):
 if type(p)not in(tuple,list)or len(p)!=4 or type(p[3])is not int or not 0<=p[3]<128 or any(type(v)not in(int,float)or not math.isfinite(v)for v in p[:3]):raise ValueError('Actual sister physical/wire point required')
 return tuple(p)
def _dist(a,b):return math.dist(a[:3],b[:3])if a[3]==b[3]else math.inf

@dataclass(frozen=True)
class Ground:
 seal:object;service:object;scope:tuple;generation:int;flow:int;root:int;origin:tuple;points:tuple;ticket:object;deadline:float;physical:tuple|None;wire:tuple|None;request_digest:str|None;cast_identity:int|None;source:str;signature:str
 def __deepcopy__(self,memo):return self
def _ground_hash(p):return _hash({k:v for k,v in vars(p).items()if k not in('seal','service','signature')})

@dataclass(frozen=True)
class Sent:
 seal:object;service:object;connection:object;scope:tuple;packet:bytes;pending:str;write_id:str;at:float
 def __deepcopy__(self,memo):return self

@dataclass(frozen=True)
class Proposal:
 seal:object;service:object;token:str;event:str;before_state:object;state:dict;patch:object;before_store:object;store_identity:object;after_store_state:object;generation:int;profile:str;serial_before:int;serial_after:int;packets:tuple;ground:object;receipt:object;applied:tuple;unexecuted_deferred:tuple;attacker:object;signature:str
 def __deepcopy__(self,memo):return self
def _signature(p):return _hash(dict(token=p.token,event=p.event,before=p.before_state,state=p.state,
 store=asdict(p.after_store_state),before_store=p.before_store,generation=p.generation,profile=p.profile,
 serial=(p.serial_before,p.serial_after),packets=[b.hex()for b in p.packets],ground=p.ground.signature if p.ground else None,
 receipt=(p.receipt.write_id,p.receipt.packet.hex())if p.receipt else None,applied=p.applied,deferred=p.unexecuted_deferred,
 attacker=None if p.attacker is None else(p.attacker.actor,p.attacker.generation,p.attacker.before),
 patch=(p.patch.root_created,tuple((v.path,v.before,v.after,v.ensure_dictionary)for v in p.patch.operations))))

class SisterOwner:
 def __init__(self,owner,controller,connection,context,*,old_scene_released=False):
  if old_scene_released is not True:raise ValueError('Actual original D47/new scene release required for sister absent bootstrap')
  if not callable(getattr(connection,'sendall',None)):raise ValueError('Actual original session sendall required')
  self.owner=owner;self.e=controller;self.connection=connection;self._connection=connection;self.scope=tuple(context['scope'])
  self.nonce=getattr(owner.c,'session_nonce',None)
  if type(self.nonce)is not str or not self.nonce:raise ValueError('Actual session nonce required')
  self.initial_profile=profile_fingerprint(controller.profile);self.jobs={};self.installed=OrderedDict();self.sent={};self.serial=0
  self._live();self.initial=dict(owner=controller.actor,scope=self.scope,revision=1,entity=None,pending=None,
   ready_at=controller.clock(),once=[],hands=False,policy=POLICY,scene_released_source='original accepted D47')
 def _live(self,*,allow_dead=False):
  o=self.owner;c=o.c;e=self.e;role=getattr(c,'role',None)
  if(type(role)is not dict or role.get('career')!=11 or role.get('actor_id')!=e.actor
   or c.active[0].entry_skills is not e or c.profile is not e.profile or o.mall.actor!=e.actor
   or c.session_nonce!=self.nonce or self.connection is not self._connection or c.scene_ready is not True or c.npcs.scene!=self.scope[2]
   or e.profile.get('_description_semantics_enabled')is not True or profile_fingerprint(e.profile)!=self.initial_profile):
   raise ValueError('Actual sister career/role/connection/scope changed')
  from native_career_target_registry import bind
  bind(o,e,dict(scope=self.scope))
  if not allow_dead and o.store.state.powers[0][0]<=0:raise ValueError('Dead owner cannot command sister')
  # Removal/outbox cleanup after the *same* lethal Store must not call the
  # motion sample's living-player admission. No dead position is invented;
  # these paths never spawn or move an actor. Spawn ACK separately rejects
  # dead owners before it can create presence.
  if allow_dead and o.store.state.powers[0][0]<=0:return dict(wire=None,physical=None,geometry_unavailable='dead cleanup only')
  s=sample(o,self.scope);wire=_point(s['position']);physical=_point((*s['physical_position'],wire[3]))
  if any(type(v)is not int for v in wire):raise ValueError('Original sampled sister wire coordinates required')
  return dict(wire=wire,physical=physical)
 def ledger(self,state=None):
  row=copy.deepcopy(_branch(self.e.state if state is None else state)or self.initial)
  if row['owner']!=self.e.actor or tuple(row['scope'])!=self.scope:raise ValueError('Sister ledger scope changed')
  return row
 def _collisions(self):
  c=self.owner.c;used={self.e.actor};used.update(getattr(c.npcs,'by_actor',{}))
  for w in(self.owner,getattr(c,'world_mobs',None),getattr(c,'dungeon',None)):
   if w is None:continue
   used.update(getattr(w,'visible',()))
   state=getattr(w,'state',{})
   if type(state)is dict:used.update(state.get('mobs',{}))
   boss=getattr(w,'boss',None)
   if boss:used.add(boss['actor'])
  for name in('shadow','puppet_owner','image_owner','sister_owner'):
   obj=getattr(c,name,None);rid=getattr(obj,'actor',None)
   if type(rid)is int:used.add(rid)
  return used
 def _allocate(self,revision):
  # Reuse existing local typed2 SHA allocator with an explicit distinct domain;
  # do not claim these high bits/instance numbers came from an official server.
  used=self._collisions()
  for salt in range(256):
   rid=typed_npc_allocator('offline-career-sister:'+self.nonce+':'+self.scope[2],self.scope[1],self.e.actor,revision*256+salt)
   if rid not in used:return rid
  raise ValueError('Bounded local sister RID collision resolution exhausted')
 def begin_summon(self,context):
  live=self._live()
  from native_xueyi_fusion import summon_root
  root=summon_root(self.e.profile)
  if context.get('root')!=root or root not in self.e.profile['skills']or type(context.get('flow'))is not int or tuple(context.get('scope',()))!=self.scope:raise ValueError('Original learned summon source required')
  row=self.ledger()
  if row['entity']or row['pending']or self.owner.clock()<row['ready_at']:raise ValueError('Sister present/pending/original30s rest active')
  p=live['physical'];destination=p;request_digest=None;cast_identity=None
  source='LOCAL actual player feet fallback;no proven point in this original request;no forward offset'
  cast=self.owner.casts.get((root,context['flow']))
  if cast is not None:
   from native_skill_target_point import decode
   request=cast['request'];selected_point=decode(request)if request.get('target_type')==2 else None;request_digest=_hash(request);cast_identity=id(cast)
   if selected_point is not None:
    layer=selected_point['terrain_layer'];x=selected_point['x'];y=selected_point['y']
    if layer!=p[3]or math.hypot(x-p[0],y-p[1])>2500:raise ValueError('Original summon point layer/25m range required')
    # Encoded Z is deliberately unused. Only actual original terrain query
    # may convert height;no /2 guess or forward-position reconstruction.
    destination=(x,y,p[2],layer);source=selected_point['source']+';original C2S XY/layer with native-query Z,encoded_z unused'
  key=(self.scope,self.e.generation,context['flow'])
  if key in self.jobs:return self.jobs[key]
  if len(self.jobs)>=8:raise ValueError('Bounded sister terrain job queue full')
  points=tuple(dict(key=f'sister-ground:{context["flow"]}:{i}',x=round(p[0]+(destination[0]-p[0])*i/3),y=round(p[1]+(destination[1]-p[1])*i/3),layer=p[3])for i in range(4))
  ticket=self.owner.terrain.request(self.scope[2],self.scope[0],self.scope[1],list(points),live['wire'][2])
  if not ticket:raise ValueError('Original terrain owner query unavailable')
  j=Ground(_SEAL,self,self.scope,self.e.generation,context['flow'],root,p,points,ticket,self.owner.clock()+1.5,None,None,request_digest,cast_identity,source,'')
  j=replace(j,signature=_ground_hash(j));self.jobs[key]=j;return j
 def ground(self,j):
  self._ground(j);live=self._live();answer=self.owner.terrain.take(j.ticket)
  if answer is None:return None
  rows=answer.get('points')if type(answer)is dict else None
  if type(answer)is not dict or answer.get('scene')!=self.scope[2]or type(rows)not in(tuple,list)or len(rows)!=4:raise ValueError('Exact original sister terrain reply required')
  found={r.get('key'):r for r in rows if type(r)is dict}
  if len(found)!=4:raise ValueError('Sister terrain keys invalid')
  prior=j.origin[2]
  for q in j.points:
   r=found.get(q['key'])
   if not r or r.get('ok')is not True or any(r.get(k)!=q[k]for k in('x','y','layer')):raise ValueError('Sister terrain point binding changed')
   z=r.get('physical_z');wz=r.get('wire_z')
   if any(type(v)not in(int,float)or not math.isfinite(v)for v in(z,wz))or abs(z-prior)>MAX_STEP:raise ValueError('Sister terrain ground step invalid')
   prior=z
  proof=replace(j,physical=(q['x'],q['y'],z,q['layer']),wire=(q['x'],q['y'],round(wz),q['layer']),signature='')
  return replace(proof,signature=_ground_hash(proof))
 def _ground(self,p,*,after_store=False):
  if type(p)is not Ground or p.service is not self or p.seal is not _SEAL or _ground_hash(p)!=p.signature or p.scope!=self.scope or self.owner.clock()>=p.deadline:raise ValueError('Sealed fresh original sister ground proof required')
  if self.e.generation not in((p.generation,p.generation+1)if after_store else(p.generation,)):raise ValueError('New cast revoked sister ground')
  if p.request_digest is not None:
   cast=self.owner.casts.get((p.root,p.flow))
   if cast is None or id(cast)!=p.cast_identity or _hash(cast['request'])!=p.request_digest:raise ValueError('Original sister request/typed point changed')
  live=self._live()
  if live['physical'][3]!=p.origin[3]or math.dist(live['physical'][:2],p.origin[:2])>MAX_DRIFT:raise ValueError('Sister original source pose drifted')
  return p
 def augment(self,context,*,ground=None):
  self._live();out=self._facts(context,self.ledger(),self.owner.clock())
  if ground is not None:
   self._ground(ground)
   if ground.physical is None or ground.flow!=out.get('flow')or out.get('root')!=ground.root:raise ValueError('Queried sister summon root/flow required')
   out.update(summon_position=ground.physical,summon_ground_owner_verified=True,
    summon_position_origin=ground.source)
  return out
 def _facts(self,context,row,now):
  out=copy.deepcopy(context)
  if tuple(out.get('scope',()))!=self.scope:raise ValueError('Sister facts foreign scope')
  entity=row['entity'];pending=row['pending']
  available=entity is not None and not pending and entity['hp'][0]>0
  snap=dict(identity_verified=True,state_verified=True,pose_fresh=True,owner=self.e.actor,scope=self.scope,
   revision_kind='presence_transition',revision=row['revision'],exists=available,
   position_policy=POLICY,client_physics_observed=False)
  if available:snap.update(copy.deepcopy(entity))
  out.update(sister=snap,rest_ready_owner_verified=now>=row['ready_at'],sister_exit_owner_verified=row.get('last_exit_revision')==row['revision'],
   sister_rest_ready_at=row['ready_at'],
   sister_landing_owner_verified=bool(available and row.get('landing_parent')),sister_landing_parent=row.get('landing_parent'),
   sister_sacrifice_owner_admitted=available,sister_owner_pending=bool(pending))
  out['xueyi_resource_mapping']=dict(owner=self.e.actor,scope=self.scope,light=9,shadow=10,
   policy='offline_explicit_custom0_light_custom1_shadow',source_verified=False)
  out['in_house']=False;out.setdefault('fact_origins',{})['in_house']='LOCAL existing actual public-mob/private-dungeon owner;housing runtime not admitted'
  out['fact_origins']['sister']='actual selected11113001 owner/Store/sendall lifecycle;LOCAL ground simulation,not native observation'
  return out
 def friend_target(self,actor,*,root):
  """Exact11141007 exception,not a hostile-registry or damage permission."""
  self._live();row=self.ledger();entity=row['entity']
  if root!=HANDS or entity is None or row['pending']or actor!=entity['actor']:raise ValueError('Only original hands skill may target its actual owned sister')
  return dict(actor=actor,scope=self.scope,generation=entity['generation'],position=entity['position'],
   hp=entity['hp'],target_is_enemy=False,target_is_player=False,target_alive=True,
   original_owned_sister_target=True,source=POLICY)
 def _prepare(self,event,event_id,state,branch,*,packets=(),ground=None,receipt=None,store_draft=None,applied=(),deferred=(),serial_after=None):
  self._live(allow_dead=event in('remove','reset','transport'));before=copy.deepcopy(self.e.state)
  out=copy.deepcopy(state);out[NAMESPACE]=branch
  token='sister:'+_hash((self.scope,event,event_id,branch['revision'],branch.get('pending')))
  draft=copy.deepcopy(self.owner.store.state if store_draft is None else store_draft)
  if self.scope[3]:
   ins=draft.travel.get('instance')
   if not ins or(ins['id'],ins['map_id'])!=(self.scope[3],self.scope[1]):raise ValueError('Sister original Store instance changed')
   if token in ins['casts']:raise ValueError('Sister original receipt duplicate')
   ins['casts']=(ins['casts']+[token])[-256:]
  p=Proposal(_SEAL,self,token,event,before,out,make(before,out),copy.deepcopy(asdict(self.owner.store.state)),self.owner.store.state,draft,
   self.e.generation,self.initial_profile,self.e.serial,self.e.serial if serial_after is None else serial_after,tuple(packets),ground,receipt,tuple(applied),tuple(deferred),None,'')
  return replace(p,signature=_signature(p))
 def _exit(self,row,event,reason,*,at=None):
  entity=row['entity']or(row.get('pending')or{}).get('entity')
  if not entity:return ()
  packet=build_npc_leave(entity['actor']);revision=row['revision']+1
  from native_xueyi_fusion import rest_seconds
  now=self.owner.clock()if at is None else at
  row.update(entity=None,hands=False,revision=revision,ready_at=now+rest_seconds(self.e.profile),
   last_exit_revision=revision,last_exit_reason=reason)
  row.pop('follow_outbox',None)
  row['pending']=dict(kind='remove',token=_hash((self.scope,event,entity['actor'])),packets=[packet.hex()],expires=now+5)
  return(packet,)
 def _remove_presence_buff(self,state,packets):
  from native_buff_protocol import build_buff_remove
  rows=state.get('buffs',{}).get(str(self.e.actor),{});b=rows.get('231004')
  if b and b.get('source')==self.e.actor and b.get('sister_owner_scope')==self.scope:
   if b.get('native'):packets.append(build_buff_remove(self.e.actor,231004,b['serial']))
   rows.pop('231004')
 def restore(self,row,action):
  entity=row['entity']
  if(not entity or row['pending']or action.get('actor')!=entity['actor']or tuple(action.get('expected_hp',()))!=tuple(entity['hp'])
   or action.get('expected_revision')!=row['revision']or action.get('all_states')is not True or action.get('all_learned_sister_cooldowns')is not True):
   raise ValueError('Restore exact owned sister HP/lifetime changed')
  entity['hp']=(entity['hp'][1],entity['hp'][1]);entity['statuses']={};entity['cooldowns']={}
  return build_unit_powers(entity['actor'],hp=entity['hp'])
 def prepare_actions(self,batch,context,state,*,ground=None,store_draft=None):
  from native_career_mechanic_dispatch import Batch
  if type(batch)is not Batch or batch.career!=11 or batch.scope!=self.scope or batch.profile_sha256!=self.initial_profile:raise ValueError('Actual Xueyi mechanic Batch required')
  batch.validate(self.e.profile,self.e.fresh_state(self.scope),context)
  if state.get('career_semantics',{})!=__import__('json').loads(batch.after_namespace):raise ValueError('Same quoted Xueyi namespace must accompany sister actions')
  self._live();row=self.ledger();packets=[];applied=[];deferred=[];event=context['event_id'];state=copy.deepcopy(state)
  if event in row['once']:return None
  for a in batch.actions:
   feature=a.get('feature');kind=a['kind']
   if kind=='delegate_mechanic'and feature=='summon.native_landing':
    self._ground(ground)
    from native_xueyi_fusion import summon_root
    if ground.physical is None or tuple(a.get('requested',()))!=ground.physical or context.get('root')!=ground.root or ground.root!=summon_root(self.e.profile)or row['entity']or row['pending']or self.owner.clock()<row['ready_at']:raise ValueError('Actual sister summon ground/admission changed')
    rid=self._allocate(row['revision']);hp=store_draft.powers[0][1]if store_draft is not None else self.owner.store.state.powers[0][1]
    # LOCAL1000/1000 inheritance pending original ratio denominator evidence.
    entity=dict(actor=rid,template=TEMPLATE,owner=self.e.actor,hp=(hp,hp),position=ground.physical,wire=ground.wire,
     summoned_at=self.owner.clock(),parent_cast=a['parent_cast'],source_root=ground.root,generation=row['revision']+1,statuses={},cooldowns={},
     inherited_stats_policy='LOCAL ratio1000/1000 from original SisterCfg;not recovered denominator')
    # Native iInstanceID is the map spawn identity,not the u64 saved dungeon
    # run ID. No original sister spawn-point identity exists:LOCAL zero.
    packet=build_candidate_spawn(NpcSpawn(rid,TEMPLATE,*ground.wire,name='雪衣妹妹',level=self.e.profile['level'],hp=(hp,hp),instance_id=0,camp=14,nature=3),self.e.actor)
    row['pending']=dict(kind='spawn',token=_hash((self.scope,event,rid)),entity=entity,packets=[packet.hex()],parent=a['parent_cast'],expires=self.owner.clock()+5)
    packets.append(packet);applied.append(a)
   elif kind=='delegate_mechanic'and feature=='sister.recall':
    entity=row['entity']
    if not entity or row['pending']or a.get('actor')!=entity['actor']or a.get('expected_revision')!=row['revision']or self.owner.clock()-entity['summoned_at']<35:raise ValueError('Original sister recall35s/lifetime admission changed')
    packets.extend(self._exit(row,event,'recall'));self._remove_presence_buff(state,packets);applied.append(a)
   elif kind=='delegate_mechanic'and feature=='sister.hands':
    entity=row['entity'];live=self._live()
    if not entity or row['pending']or a.get('actor')!=entity['actor']or _dist(live['physical'],entity['position'])>100:raise ValueError('Actual sister hands100cm admission changed')
    row['hands']=a['enabled'];applied.append(dict(a,server_pair_state=True))
    deferred.append(dict(a,executed=False,reason='Original owner cast retained;paired sister animation operand not yet recovered'))
   elif kind=='restore_owned_sister':
    packets.append(self.restore(row,a));applied.append(dict(a,server_owned_states_cleared=True))
   elif kind=='sacrifice_owned_sister':
    entity=row['entity'];hp=self.owner.store.state.powers[0]
    if not entity or row['pending']or a.get('actor')!=entity['actor']or tuple(a.get('expected_hp',()))!=tuple(entity['hp'])or a.get('expected_revision')!=row['revision']or hp[0]<=0 or hp[0]*10>=hp[1]:raise ValueError('Actual living owner/sister sacrifice admission changed')
    amount=min(entity['hp'][0],entity['hp'][1]//2)
    bonus=hp[1]*5//100
    from native_dungeon_healing import received
    heal=received(self.owner,amount+bonus)
    if a.get('transfer')!=amount or a.get('longzhu_heal')!=bonus or store_draft is None or store_draft.powers[0]!=(min(hp[1],hp[0]+heal),hp[1]):raise ValueError('Sister sacrifice and current Longzhu5percent heal must share one Store')
    counters=state.get('career_semantics',{}).get('11',{}).get('counters',{})
    if counters.get('rebirth_ready_at')!=self.owner.clock()+180:raise ValueError('Original180s sister rebirth restriction missing')
    packets.extend(self._exit(row,event,'sacrifice'));self._remove_presence_buff(state,packets);applied.append(a)
   else:deferred.append(copy.deepcopy(a))
  if not applied:return None
  row['once']=(row['once']+[event])[-256:]
  return self._prepare('actions',event,state,row,packets=packets,ground=ground,store_draft=store_draft,applied=applied,deferred=deferred)
 def validate(self,p):
  if type(p)is not Proposal or p.service is not self or p.seal is not _SEAL or p.signature!=_signature(p)or p.token in self.installed:raise ValueError('Sealed unconsumed sister proposal required')
  self._live(allow_dead=p.event in('remove','reset','transport'))
  if self.e.state!=p.before_state or asdict(self.owner.store.state)!=p.before_store or self.owner.store.state is not p.store_identity or self.e.generation!=p.generation or self.e.serial!=p.serial_before:raise ValueError('Sister preStore lifecycle/resource/state changed')
  if p.ground:self._ground(p.ground)
  if p.attacker is not None:
   from native_career_target_registry import validate
   validate(p.attacker)
  return True
 def bind_store(self,p,draft):
  self.validate(p);q=replace(p,after_store_state=copy.deepcopy(draft),signature='')
  if self.scope[3]and q.token not in q.after_store_state.travel['instance']['casts']:q.after_store_state.travel['instance']['casts']=(q.after_store_state.travel['instance']['casts']+[q.token])[-256:]
  return replace(q,signature=_signature(q))
 def merge_state(self,p,current):return apply(current,p.patch)
 def install_after_store(self,p,*,committed_store,action=None):
  if type(p)is not Proposal or p.service is not self or p.seal is not _SEAL or p.signature!=_signature(p)or p.token in self.installed:raise ValueError('Sealed unconsumed sister proposal required')
  self._live(allow_dead=p.event in('remove','reset','transport'))
  if committed_store is not self.owner.store.state or committed_store is p.store_identity or committed_store!=p.after_store_state:raise ValueError('Sister exact shared Store must succeed before packets/install')
  serial_ok=self.e.serial==p.serial_before
  if action is not None:
   from native_career_action_owner import ActionsProposal,_SEAL as ACTION_SEAL,_fingerprint
   serial_ok=(type(action)is ActionsProposal and action.seal is ACTION_SEAL
    and action.payload_sha256==_fingerprint(action)and action.owner is self.owner and action.controller is self.e
    and action.scope==self.scope and action.token in getattr(self.e,'_career_action_installed',{})
    and action.primitive.before_serial==p.serial_before and action.primitive.after_serial==self.e.serial
    and action.primitive.after_serial>=p.serial_after)
  if self.e.generation not in(p.generation,p.generation+1)or not serial_ok:raise ValueError('Sister current cast/allocator changed')
  # Only explicit diff,never restore another effect namespace/HP after Store.
  self.e.state=self.merge_state(p,self.e.state);self.e.scope=self.scope;self.e.serial=max(self.e.serial,p.serial_after)
  self.installed[p.token]=True
  while len(self.installed)>512:self.installed.popitem(last=False)
  if p.receipt:self.sent.pop(p.receipt.write_id,None)
  from native_career_sister_transport import register_committed
  register_committed(self,p)
  return dict(packets=p.packets,applied=p.applied,unexecuted_deferred=p.unexecuted_deferred,native_physics_observed=False)
 def pending_outbox(self):
  self._live(allow_dead=True);p=self.ledger()['pending'];return tuple(bytes.fromhex(v)for v in p['packets'])if p else()
 def send_packet(self,connection,packet):
  self._live(allow_dead=True)
  if connection is not self.connection or packet not in self.pending_outbox():raise ValueError('Only actual sameStore committed sister outbox may send')
  pending=self.ledger()['pending']
  for r in self.sent.values():
   if r.pending==pending['token']and r.packet==packet:return r
  from native_local_server import wire
  connection.sendall(wire(packet));self.serial+=1;rid=self.nonce+':sister-write:'+str(self.serial)
  from native_career_sister_transport import sent as record_sent
  record_sent(self,packet)
  r=Sent(_SEAL,self,connection,self.scope,packet,pending['token'],rid,self.owner.clock());self.sent[rid]=r;return r
 def prepare_transport(self,r,*,state=None,store_draft=None):
  self._live(allow_dead=True)
  if type(r)is not Sent or r.seal is not _SEAL or r.service is not self or r.connection is not self.connection or self.sent.get(r.write_id)is not r:raise ValueError('Real successful bound sister sendall receipt required')
  row=self.ledger();pending=row['pending']
  if not pending or pending['token']!=r.pending or r.packet.hex()not in pending['packets']:raise ValueError('Current sister outbox receipt required')
  state=copy.deepcopy(self.e.state if state is None else state);packets=[];clone=copy.copy(self.e)
  clone._career_mirror_source=self.e
  if pending['kind']=='spawn':
   row.update(entity=pending['entity'],revision=row['revision']+1,landing_parent=pending['parent']);row['entity']['summoned_at']=r.at
   counts=state['career_semantics']['11']['counters'];birth=counts['summon_pending']
   if birth['parent_cast']!=pending['parent']:raise ValueError('妹妹出生诀要必须来自同次已提交召唤')
   if birth['qisha']:counts['birth_qisha']=dict(actor=row['entity']['actor'],summoned_at=r.at)
   if self.owner.store.state.powers[0][0]<=0:raise ValueError('Cannot confirm sister spawn for a dead owner;remove pending object')
   clone.add_buff(state,self.e.actor,231004,0,packets,lifetime='scene')
   buff=state['buffs'][str(self.e.actor)]['231004']
   if not buff.get('definition_captured')or not buff.get('native'):raise ValueError('Original SisterCfg231004 presence Buff unavailable')
   buff.update(sister_owner_scope=self.scope,sister_owner_policy=POLICY)
  row['pending']=None
  return self._prepare('transport',r.write_id,state,row,receipt=r,store_draft=store_draft,packets=packets,serial_after=clone.serial)
 def prepare_remove(self,event_id,reason='owner_reset',*,state=None,store_draft=None,at=None):
  self._live(allow_dead=True);row=self.ledger();state=copy.deepcopy(self.e.state if state is None else state)
  packets=list(self._exit(row,event_id,reason,at=at));self._remove_presence_buff(state,packets)
  if not packets:return None
  return self._prepare('remove',event_id,state,row,packets=packets,store_draft=store_draft)
 def prepare_expiry(self,event_id):
  row=self.ledger();pending=row['pending']
  if pending and pending['kind']=='spawn'and self.owner.clock()>=pending['expires']:
   return self.prepare_remove(event_id,'unconfirmed_spawn_timeout')
  return None
 def defender(self):
  """LOCAL original player-like inherited stats;typed2 identity unchanged.

  Existing offline calculator supports NPC->player-role models. Sister's
  original base is ManNPC/player-like,so this is a numeric adapter only;
  it never changes the wire RID or registers a fake player actor.
  """
  self._live();row=self.ledger();entity=row['entity']
  if entity is None or row['pending']:raise ValueError('Actual transport-confirmed sister required for incoming quote')
  from native_dungeon_damage import player_from_profile
  # Keep a genuine typed2 NPC Combatant. Same-kind calculation requires the
  # separately sealed friendly-NPC capability,not a forged player kind.
  base=player_from_profile(self.e.profile,self.e.actor,hp=entity['hp'],position=entity['position'])
  result=replace(base,actor_id=entity['actor'],kind='npc',enemy=False,learned_skills=(),branches={},skill_catalog=None,
   adapter_notes=(*base.adapter_notes,'LOCAL sister inherited owner combat stats1:1;original primary/secondary conversion incomplete;typed2 remains NPC'))
  # Pure module's committed light100 lease is the numeric owner for this
  # friendly actor. Generic hostile-only FX cannot own this same stat again.
  from native_career_sister_passive import modify
  return modify(self,result)
 def prepare_damage(self,original_npc_quote,context,*,store_draft=None):
  """Consume a real original NPC quote targeting this exact sister lifetime.

  Caller owns the original attack/phase/RNG validation and advances RNG only
  after its shared Store. This owner never applies an extra attack roll and
  never deducts the player's HP. Complete incoming quote is mandatory so20%
  area reduction is applied before sister HP truncation,exactly once.
  """
  self._live();row=self.ledger();entity=row['entity'];q=original_npc_quote
  from native_dungeon_damage import POLICY as DAMAGE_POLICY
  from native_career_target_registry import bind,selected
  if entity is None or row['pending']or type(q)is not dict or q.get('policy')!=DAMAGE_POLICY:
   raise ValueError('Actual living sister/original NPC damage quote required')
  if(tuple(context.get('scope',()))!=self.scope or q.get('target')!=entity['actor']
   or tuple(q.get('expected_hp',()))!=tuple(entity['hp'])or q.get('non_damaging')is not False
   or q.get('incoming_quote_mode')is not True or q.get('incoming_complete')is not True):
   raise ValueError('Complete original pre-clamp sister incoming HP quote required')
  attacker=selected(bind(self.owner,self.e,context),q.get('caster'))
  if context.get('attacker_generation')!=attacker.generation:raise ValueError('Actual incoming sister attacker lifetime required')
  area=context.get('is_area_damage')
  if type(area)is not bool:raise ValueError('Actual incoming area/direct classification required')
  if context.get('sister_area_reduction_owner')not in(None,'native_career_sister_owner'):raise ValueError('Sister area reduction already owned elsewhere')
  event=context.get('event_id')
  if type(event)is not str or not event:raise ValueError('Actual original NPC event identity required')
  if event in row['once']:return None
  amount=q.get('incoming_damage')
  if type(amount)is not int or amount<0:raise ValueError('Original pre-clamp sister damage required')
  from native_xueyi_fusion import area_multiplier
  reduction=area_multiplier(self.e.profile)
  damage=min(entity['hp'][0],max(1,round(amount*reduction))if area and amount else amount)
  entity['hp']=(entity['hp'][0]-damage,entity['hp'][1]);state=copy.deepcopy(self.e.state)
  packets=[build_unit_powers(entity['actor'],hp=entity['hp'])]
  if entity['hp'][0]==0:
   from native_career_action_read import now as action_now
   packets.extend(self._exit(row,event,'sister_defeated',at=action_now(self.owner)));self._remove_presence_buff(state,packets)
  row['once']=(row['once']+[event])[-256:]
  p=self._prepare('incoming',event,state,row,packets=packets,store_draft=store_draft,
   applied=[dict(kind='original_npc_sister_damage',attacker=attacker.actor,attacker_generation=attacker.generation,
    source_skill=q['skill_id'],damage=damage,area_multiplier=reduction if area else 1,
    incoming_quote_policy=DAMAGE_POLICY,server_actor=entity['actor'],expected_hp=q['expected_hp'])])
  p=replace(p,attacker=attacker,signature='');return replace(p,signature=_signature(p))
