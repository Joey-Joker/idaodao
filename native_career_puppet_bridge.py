"""Tangmen real session/terrain/Store/sendall bridge; no implicit writer.

The existing CareerPuppet is reused. Legacy on_ground_sample must be disabled
by the session owner. LOCAL native sync is ready only after this bridge's
bound sendall returns successfully and its transport proposal is committed.
Wire/physical Z remain separate; no guessed scalar or physics ACK.
"""
from dataclasses import dataclass,replace,is_dataclass,asdict
import copy,hashlib,math,pickle
from native_career_action_read import active as action_read,now as action_now
from native_career_puppet_owner import CareerPuppetOwner,LOCAL,NAMESPACE
from native_career_state_patch import make,apply,_freeze
from native_movement_state import MovementState
from native_entry_motion import sample,MAX_STEP,MAX_DRIFT

_SEAL=object();META='career_puppet_bridge';POLICY='LOCAL authoritative native sync after actual sendall;not native physics ACK'
def _data(v):
 if type(v)is bytes:return {'__bytes__':v.hex()}
 if is_dataclass(v):return _data(asdict(v))
 if type(v)is dict:return {k:_data(x)for k,x in v.items()}
 if type(v)is tuple:return tuple(_data(x)for x in v)
 if type(v)is list:return [_data(x)for x in v]
 return v
def _hash(v):return hashlib.sha256(repr(_freeze(_data(v))).encode()).hexdigest()
def _pos(v):
 if type(v)not in(list,tuple)or len(v)!=4 or any(type(x)not in(int,float)or not math.isfinite(x)for x in v)or type(v[3])is not int:raise ValueError('Exact physical/wire puppet point required')
 return tuple(v)
def _branch(s):return (s or{}).get(NAMESPACE,{}).get('4',{})
def _meta(s):return (s or{}).get(META,{})
@dataclass(frozen=True)
class GroundProof:
 seal:object;bridge:object;scope:tuple;generation:int;root:int;flow:int;origin:tuple;physical:tuple;wire:tuple;deadline:float;signature:str
 def __deepcopy__(self,memo):return self
@dataclass(frozen=True)
class GroundJob:
 seal:object;bridge:object;scope:tuple;generation:int;root:int;flow:int;origin:tuple;destination:tuple;points:tuple;ticket:object;deadline:float;signature:str
 xy_only:bool=False
 def __deepcopy__(self,memo):return self
@dataclass(frozen=True)
class SentReceipt:
 seal:object;bridge:object;connection:object;scope:tuple;packet:bytes;pending_event:str;write_id:str;at:float
 def __deepcopy__(self,memo):return self
@dataclass(frozen=True)
class Prepared:
 seal:object;bridge:object;event:str;before_state:object;state:dict;before_store:object;store_identity:object;after_store_state:object;context:dict;plan:object;ground:object;receipt:object;token:str;signature:str
 def __deepcopy__(self,memo):return self

def _signature(p):return _hash(dict(event=p.event,before=p.before_state,state=p.state,before_store=p.before_store,store=vars(p.after_store_state),context={k:v for k,v in p.context.items()if k!='movement'},movement=None if p.context.get('movement')is None else p.context['movement'].position,plan=vars(p.plan),ground=None if p.ground is None else p.ground.signature,receipt=None if p.receipt is None else(p.receipt.write_id,p.receipt.packet.hex()),token=p.token))
def _ground_signature(p):return _hash({k:v for k,v in vars(p).items()if k not in('seal','bridge','signature')})

class PuppetBridge:
 def __init__(self,owner,controller,connection,context,*,legacy_ground_disabled=False):
  c=owner.c;role=getattr(c,'role',None)
  if not legacy_ground_disabled:raise ValueError('Session owner must disable old CareerPuppet.on_ground_sample first')
  if type(role)is not dict or role.get('career')!=4 or role.get('actor_id')!=controller.actor or c.active[0].entry_skills is not controller or c.profile is not controller.profile:raise ValueError('Actual selected Tangmen role/Entry required')
  if not callable(getattr(connection,'sendall',None)):raise ValueError('Actual session connection sendall required')
  nonce=getattr(c,'session_nonce',None)
  if type(nonce)is not str or not nonce:raise ValueError('Actual session nonce required')
  self.owner=owner;self.controller=controller;self.connection=connection;self.scope=tuple(context['scope']);self.nonce=nonce
  self.lifecycle=CareerPuppetOwner(role,self.scope,c.shadow,state=controller.state,connection_id=nonce,position_policy=LOCAL)
  self._installed=set();self._sent={};self._serial=0;self._jobs={}
  self._live()
 def _live(self):
  o=self.owner;c=o.c;e=self.controller
  if c.active[0].entry_skills is not e or c.profile is not e.profile or c.shadow is not self.lifecycle.shadow or c.session_nonce!=self.nonce or c.role.get('actor_id')!=e.actor or c.role.get('career')!=4:raise ValueError('Actual Tangmen connection/role/puppet binding changed')
  if self.lifecycle._binding()!=self.lifecycle._static_binding or int.from_bytes(bytes.fromhex(c.role.get('model',''))[:4],'big')!=self.lifecycle.gender:raise ValueError('Actual original puppet config/gender binding changed')
  action=action_read(o)
  if action is None:s=sample(o,self.scope)
  else:
   if action.observation is None:raise ValueError('伙伴动作缺少原生位置观测')
   observation=action.observation.validate(o,action.boundary);facts=observation.facts()
   if not facts['available']:raise ValueError('伙伴动作没有边界前有效的原生位置观测')
   s=pickle.loads(observation._payload)
   if(s['position'][3]!=action.position[3]or math.dist(s['physical_position'],action.position[:3])>MAX_DRIFT):
    raise ValueError('伙伴原生观测偏离动作位置')
  wire=_pos(s['position']);physical=_pos((*s['physical_position'],wire[3]))
  if any(type(x)is not int for x in wire):raise ValueError('Original puppet wire coordinates must be integers')
  return dict(wire=wire,physical=physical)
 def _context(self,event_id,*,ground=None,actions=(),transport=None):
  s=self._live();m=MovementState(self.controller.actor,s['wire']);m.sampled=True
  ctx=dict(scope=self.scope,now=action_now(self.owner),event_id=event_id,position=list(s['wire']),movement=m)
  if ground is None:ground=dict(owner=self.controller.actor,scope=self.scope,verified=True,position=list(s['wire']),source='actual scoped terrain.player_sample',version=_hash(s))
  ctx['ground']=ground
  if actions:ctx['actions']=copy.deepcopy(actions)
  if transport is not None:ctx['transport']=transport
  return ctx,s
 def _proof(self,p,*,after_store=False):
  from native_dungeon_jiaowang_motion import GroundedDisplacement,validate_grounded
  if type(p)is GroundedDisplacement:return validate_grounded(self,p,after_store=after_store)
  if type(p)is not GroundProof or p.seal is not _SEAL or p.bridge is not self or _ground_signature(p)!=p.signature or p.scope!=self.scope or p.generation!=self.controller.generation or self.owner.clock()>=p.deadline:raise ValueError('Actual placement ground proof revoked/expired')
  live=self._live()
  if live['physical'][3]!=p.origin[3]or math.dist(live['physical'][:2],p.origin[:2])>MAX_DRIFT:raise ValueError('Placement ground source drifted')
  return p
 def begin_placement(self,destination,context):
  """Actual typed selection destination required;never invent a forward offset."""
  if context.get('root')!=14110001 or type(context.get('flow'))is not int or tuple(context.get('scope',()))!=self.scope:raise ValueError('Actual Tangmen placement cast source required')
  p=_pos(destination);s=self._live();start=s['physical']
  if p[3]!=start[3]or math.dist(start[:3],p[:3])>2200:raise ValueError('Original Tangmen22m placement limit')
  points=tuple(dict(key=f'puppet-place:{context["flow"]}:{i}',x=round(start[0]+(p[0]-start[0])*i/3),y=round(start[1]+(p[1]-start[1])*i/3),layer=p[3])for i in range(4))
  key=(self.scope,self.controller.generation,context['flow'],p)
  if key in self._jobs:return self._jobs[key]
  if len(self._jobs)>=8:raise ValueError('Bounded placement terrain queue full')
  ticket=self.owner.terrain.request(self.scope[2],self.scope[0],self.scope[1],list(points),s['wire'][2])
  if not ticket:raise ValueError('Actual original placement terrain query unavailable')
  j=GroundJob(_SEAL,self,self.scope,self.controller.generation,14110001,context['flow'],start,p,points,ticket,self.owner.clock()+1.5,'');j=replace(j,signature=_ground_signature(j));self._jobs[key]=j;return j
 def coattack_ground(self,context):
  """当前主人已采样地面是 LOCAL 合击再安置点；仍须原发送确认。"""
  from native_tangmen_followups import COATTACK,own
  shape=own(self.controller.state).get('statuses',{}).get('xingshen')
  if context.get('root')not in COATTACK or not shape or not action_now(self.owner)<shape['until']or tuple(context['scope'])!=self.scope:
   raise ValueError('Actual active Shape coattack ground source required')
  row=self.owner.casts.get((context['root'],context['flow']))
  if not row or row.get('charged')is not False:raise ValueError('Actual uncharged coattack Cast required')
  s=self._live();p=GroundProof(_SEAL,self,self.scope,self.controller.generation,context['root'],context['flow'],
   s['physical'],s['physical'],s['wire'],self.owner.clock()+1.5,'')
  return replace(p,signature=_ground_signature(p))
 def poll_placement(self,j):
  if type(j)is not GroundJob or j.bridge is not self or j.seal is not _SEAL or _ground_signature(j)!=j.signature or j.generation!=self.controller.generation or self.owner.clock()>=j.deadline:raise ValueError('Actual placement terrain job expired/revoked')
  s=self._live()
  if s['physical'][3]!=j.origin[3]or math.dist(s['physical'][:2],j.origin[:2])>MAX_DRIFT:raise ValueError('Placement origin changed')
  answer=self.owner.terrain.take(j.ticket)
  if answer is None:return None
  if type(answer)is not dict or answer.get('scene')!=self.scope[2]or type(answer.get('points'))not in(list,tuple)or len(answer['points'])!=4 or any(type(r)is not dict for r in answer['points']):raise ValueError('Exact placement ground reply required')
  prev=j.origin[2];rows={r.get('key'):r for r in answer['points']}
  if len(rows)!=4:raise ValueError('Placement ground keys duplicate')
  for q in j.points:
   r=rows.get(q['key'])
   if not r or r.get('ok')is not True or any(r.get(k)!=q[k]for k in('x','y'))or r.get('layer',q['layer'])!=q['layer']:raise ValueError('Placement ground point mismatch')
   z=r.get('physical_z');wz=r.get('wire_z')
   if any(type(v)not in(int,float)or not math.isfinite(v)for v in(z,wz))or abs(z-prev)>MAX_STEP:raise ValueError('Placement native ground step/Z unavailable')
   prev=z
  if not j.xy_only and abs(z-j.destination[2])>MAX_STEP:raise ValueError('Requested placement not on native ground')
  if math.dist(j.origin[:3],(j.destination[0],j.destination[1],z))>2200:raise ValueError('Actual placed ground exceeds original22m limit')
  last=j.points[-1];p=GroundProof(_SEAL,self,self.scope,j.generation,j.root,j.flow,j.origin,(last['x'],last['y'],z,last['layer']),(last['x'],last['y'],round(wz),last['layer']),j.deadline,'')
  self._jobs={k:v for k,v in self._jobs.items()if v is not j};return replace(p,signature=_ground_signature(p))
 def begin_xy_placement(self,x,y,layer,context):
  # Original targetPosition gives signed XY/layer; its encoded Z has a
  # provider-dependent divisor. Obtain physical and wire Z from native terrain.
  s=self._live();job=self.begin_placement((x,y,s['physical'][2],layer),context)
  if job.xy_only:return job
  updated=replace(job,xy_only=True,signature='');updated=replace(updated,signature=_ground_signature(updated))
  self._jobs={k:updated if v is job else v for k,v in self._jobs.items()}
  return updated
 def augment(self,context,*,placement=None):
  self._live();out=copy.deepcopy(context)
  if tuple(out.get('scope',()))!=self.scope:raise ValueError('Foreign Tangmen facts scope')
  snap=self.lifecycle.snapshot(action_now(self.owner))
  if snap is not None:
   meta=_meta(self.controller.state);pose=meta.get('confirmed')
   if not pose or tuple(pose['wire'])!=tuple(snap['position'])or pose['revision']!=snap['revision']and snap['pose_fresh']:raise ValueError('Puppet wire/physical ground source unavailable')
   snap['position']=copy.deepcopy(pose['physical']);snap['position_policy']=POLICY;snap['client_physics_observed']=False
   out['puppet']=snap
  else:out.pop('puppet',None)
  if placement is not None:
   self._proof(placement)
   if out.get('root')!=placement.root or out.get('flow')!=placement.flow:raise ValueError('Placement cast flow differs from queried source')
   out['placement_owner_verified']=True;out['requested_puppet_position']=placement.physical
  return out
 def prepare_ground(self,event_id,*,state=None,store_draft=None):
  snap=self.lifecycle.snapshot(action_now(self.owner));pending=_branch(self.controller.state).get('pending')
  if pending:return None # exact outbox retry/transport owns this state;no per-movement writer
  if snap and snap.get('cosmetic_hidden')is True:return None
  event='initialize'if not self.lifecycle.shadow.created else'resync_existing'if snap is None or not snap['pose_fresh']else'owner_ground'
  if event=='owner_ground':
   wire=self._live()['wire'];old=tuple(snap['position'])
   if wire[3]==old[3]and math.dist(wire[:3],old[:3])<=self.lifecycle.config_row['return_distance']:return None
  return self._prepare(event,event_id,state=state,store_draft=store_draft)
 def prepare_actions(self,actions,context,state,*,placement=None,store_draft=None):
  if tuple(context.get('scope',()))!=self.scope:raise ValueError('Actual puppet action scope required')
  out=[]
  for a in actions:
   a=copy.deepcopy(a)
   if a.get('kind')=='delegate_mechanic'and a.get('feature')in('puppet.place','shape.reposition'):
    self._proof(placement)
    if tuple(a.get('position',()))!=placement.physical or context.get('root')!=placement.root or context.get('flow')!=placement.flow:raise ValueError('Puppet action ground/source differs')
    a['position']=list(placement.wire)
   out.append(a)
  return self._prepare('actions',context['event_id'],state=state,actions=out,ground=placement,store_draft=store_draft)
 def prepare_tick(self,event_id,*,state=None,store_draft=None):return self._prepare('tick',event_id,state=state,store_draft=store_draft)
 def prepare_displacement(self,proof,*,store_draft):
  from native_dungeon_jiaowang_motion import validate_grounded
  validate_grounded(self,proof)
  return self._prepare('displacement',proof.token,ground=proof,store_draft=store_draft)
 def prepare_remove(self,event_id,*,state=None,store_draft=None):return self._prepare('remove',event_id,state=state,store_draft=store_draft)
 def prepare_reset_scene(self,event_id,*,old_scene_released_owner_verified=False,state=None,store_draft=None):
  if old_scene_released_owner_verified is not True:raise ValueError('Actual original old scene release required')
  return self._prepare('reset_scene',event_id,state=state,store_draft=store_draft,released=True)
 def _prepare(self,event,event_id,*,state=None,actions=(),ground=None,receipt=None,store_draft=None,released=False):
  before=copy.deepcopy(self.controller.state);state=copy.deepcopy((before if before is not None else self.controller.fresh_state(self.scope))if state is None else state)
  transport=None
  if receipt is not None:
   if type(receipt)is not SentReceipt or receipt.seal is not _SEAL or receipt.bridge is not self or receipt.connection is not self.connection or receipt.scope!=self.scope or self._sent.get(receipt.write_id)is not receipt:raise ValueError('Only this bridge actual successful sendall receipt accepted')
   transport=dict(connection_id=self.nonce,scope=self.scope,success=True,packet_sha256=hashlib.sha256(receipt.packet).hexdigest(),pending_event=receipt.pending_event,write_id=receipt.write_id)
  g=None
  if ground is not None:
   self._proof(ground);g=dict(owner=self.scope[0],scope=self.scope,verified=True,position=list(ground.wire),source='actual owned terrain query;physical/wire kept separate',version=ground.signature)
  ctx,s=self._context(event_id,ground=g,actions=actions,transport=transport)
  if released:ctx['old_scene_released_owner_verified']=True
  plan=self.lifecycle.prepare(event,state,ctx);after=plan.proposed_state(state)
  if event=='reset_scene':after[META]={}
  meta=after.setdefault(META,{});pending=_branch(after).get('pending')
  if plan.packets and pending:
   wire=tuple(pending['position']);prior=meta.get('confirmed')
   if ground is not None and wire==ground.wire:physical=ground.physical
   elif wire==s['wire']:physical=s['physical']
   elif prior and wire==tuple(prior['wire']):physical=prior['physical']
   else:raise ValueError('Pending native sync has no actual physical/ground provenance')
   meta['pending']=dict(token=pending['token'],physical=physical,wire=wire)
  if event=='transport':
   pose=meta.get('pending');entity=_branch(after).get('entity')
   if not pose or pose['token']!=receipt.pending_event or not entity or tuple(entity['position'])!=tuple(pose['wire']):raise ValueError('Delivered puppet physical ground provenance unavailable')
   meta['confirmed']=dict(physical=pose['physical'],wire=pose['wire'],revision=_branch(after)['revision']);meta.pop('pending',None)
  token='puppet:'+_hash((self.scope,event,event_id,plan.plan_id));store=copy.deepcopy(store_draft or self.owner.store.state)
  if self.scope[3]:
   ins=store.travel.get('instance')
   if not ins or ins['id']!=self.scope[3]or ins['map_id']!=self.scope[1]:raise ValueError('Puppet private sameStore scope changed')
   if token in ins['casts']:raise ValueError('Puppet durable receipt already committed')
   ins['casts']=(ins['casts']+[token])[-256:]
  p=Prepared(_SEAL,self,event,before,after,copy.deepcopy(vars(self.owner.store.state)),self.owner.store.state,store,ctx,plan,ground,receipt,token,'')
  return replace(p,signature=_signature(p))
 def validate(self,p):
  if type(p)is not Prepared or p.seal is not _SEAL or p.bridge is not self or _signature(p)!=p.signature or p.token in self._installed:raise ValueError('Sealed unconsumed actual puppet bridge proposal required')
  self._live()
  if self.controller.state!=p.before_state or vars(self.owner.store.state)!=p.before_store:raise ValueError('Puppet sameStore/controller CAS changed')
  if p.ground is not None:self._proof(p.ground)
  p.plan.validate(self.lifecycle,p.before_state or{},p.context);return True
 def merge_state(self,p,current):return apply(current,make(p.before_state,p.state))
 def validate_store_draft(self,p,draft):
  self.validate(p)
  if self.scope[3]and p.token not in(draft.travel.get('instance')or{}).get('casts',()):raise ValueError('Puppet sameStore durable receipt missing')
  return True
 def install_after_store(self,p,*,committed_store,store_commit_id):
  if type(p)is not Prepared or p.bridge is not self or p.seal is not _SEAL or p.signature!=_signature(p)or p.token in self._installed:raise ValueError('Sealed unconsumed puppet bridge required')
  self._live()
  if committed_store is not self.owner.store.state or committed_store is p.store_identity:raise ValueError('Actual successful original Store state replacement required')
  if self.scope[3]and p.token not in(committed_store.travel.get('instance')or{}).get('casts',()):raise ValueError('Puppet original Store receipt not committed')
  if p.ground is not None:self._proof(p.ground,after_store=True)
  after=self.merge_state(p,self.controller.state)
  from native_career_puppet_owner import snapshot_ledger
  snap=snapshot_ledger(p.plan.after,self.scope,self.lifecycle.policy,action_now(self.owner))
  packets,events=self.lifecycle.install_committed(p.plan,after,store_commit_id=store_commit_id)
  self.controller.state=after;self.controller.scope=self.scope;self._installed.add(p.token)
  if len(self._installed)>256:self._installed={p.token}
  if p.receipt is not None:self._sent.pop(p.receipt.write_id,None)
  return dict(packets=packets,events=events,state=copy.deepcopy(after),ready=bool(snap and snap['pose_fresh']and snap['mode']!='missing'),position_policy=POLICY)
 def pending_outbox(self):self._live();return self.lifecycle.pending_outbox(self.owner.clock())
 def owns_packet(self,packet):
  return type(packet)is bytes and packet in self.pending_outbox()
 def send_packet(self,connection,packet):
  """Replace the original single packet sendall call,not an extra send.

  Only the exact already-Store-committed puppet outbox can produce a receipt.
  A raised sendall never creates success,even if the OS sent a partial frame.
  """
  self._live()
  if connection is not self.connection or packet not in self.pending_outbox():raise ValueError('Actual bound committed puppet packet only')
  pending=_branch(self.controller.state).get('pending')
  if not pending:raise ValueError('No committed native puppet pending source')
  for old in self._sent.values():
   if old.packet==packet and old.pending_event==pending['token']:return old # retry acknowledgement,not duplicate socket write
  from native_local_server import wire
  if len(self._sent)>=8:raise ValueError('Bounded successful transport receipts require settlement')
  connection.sendall(wire(packet))
  self._serial+=1;rid=self.nonce+':puppet-write:'+str(self._serial)
  r=SentReceipt(_SEAL,self,connection,self.scope,packet,pending['token'],rid,self.owner.clock());self._sent[rid]=r;return r
 def prepare_transport(self,receipt,*,state=None,store_draft=None):
  if type(receipt)is not SentReceipt:raise ValueError('Sealed actual sendall receipt required')
  if action_now(self.owner)<receipt.at:raise ValueError('伙伴发送确认不能回填到实际sendall之前')
  pending=_branch(self.controller.state).get('pending')
  if pending and self.owner.clock()>=pending['expires']:raise ValueError('Native sync receipt expired;resync required')
  return self._prepare('transport','transport:'+receipt.write_id,state=state,receipt=receipt,store_draft=store_draft)
