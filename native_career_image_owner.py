"""Actual Yihua image lifecycle; one original owner's Store and outbox.

LOCAL mapping/identity/behind-offset policy is explicit. Native DA3/type9,
config/model and index representation are original. No native observation,
enemy-avatar/combo copy, independent writer or timer is manufactured here.
"""
from dataclasses import dataclass,replace,asdict
from pathlib import Path
import copy,hashlib,json,math
from native_career_state_patch import make,apply,_freeze
from native_career_target_registry import bind,selected,validate as validate_target,point
from native_entry_motion import sample,MAX_STEP
from native_puppet_protocol import PuppetState,build_puppet_sync
from native_career_puppet_owner import config_candidates

NS='career_image_owner';POLICY='LOCAL yihua current-description original-model mapping v1'
POSE_POLICY='LOCAL authoritative original DA3 sendall;not native physics observation'
MAP={'dayin':dict(root=20003001,index=0,feature='dayin.image_pull_area',image_kind='dayin'),
     'jieyu':dict(root=20013001,index=2,feature='jieyu.create_image',image_kind='mirror')}
SECONDS=5.;BEHIND_CM=100.;QUERY_SECONDS=1.5;_SEAL=object()
def _hash(v):return hashlib.sha256(repr(_freeze(v)).encode()).hexdigest()
def _branch(s):return copy.deepcopy((s or{}).get(NS,{}))
def _store(s):return asdict(s)
def _number(v):
 if type(v)not in(int,float)or not math.isfinite(v):raise ValueError('Finite image value required')
 return v
def _source(owner,e,source):
 import native_career_cast_bridge as cast
 import native_career_phase_bridge as phase
 import native_career_action_owner as action
 if type(source)is cast.Commit and source.seal is cast._SEAL:
  p=source.cast
  if p.owner is not owner or p.controller is not e or p.payload_sha256!=cast._payload(p):raise ValueError('Actual image cast source changed')
  context=p.mechanic_context;operations=p.batch.actions;generation=p.generation+1
 elif type(source)is phase.Commit and source.seal is phase._SEAL:
  p=source.phase
  if p.owner is not owner or p.controller is not e or p.generation!=e.generation or p.issued.get('done')or not any(v is p.issued for v in e.issued.values()):raise ValueError('Actual image phase source required')
  context=p.facts;operations=p.builder.finish().actions;generation=p.generation
 else:raise ValueError('Actual sealed original Cast/Phase Commit required')
 action.validate(source.action,cooldowns=owner.cooldowns)
 if source.action.owner is not owner or source.action.controller is not e:raise ValueError('Actual image action owner required')
 if context.get('generation')!=generation or tuple(context.get('scope',()))!=source.action.scope:raise ValueError('Original image full cast serial/scope differs')
 return context,operations,source.action,source.store

@dataclass(frozen=True)
class Ground:
 seal:object;owner:object;actor:int;scope:tuple;target:object;origin:tuple;destination:tuple;points:tuple;ticket:object;deadline:float;token:str
 def __deepcopy__(self,memo):return self
@dataclass(frozen=True)
class Sent:
 seal:object;owner:object;connection:object;scope:tuple;packet:bytes;token:str;write_id:int;at:float
 def __deepcopy__(self,memo):return self
@dataclass(frozen=True)
class Prepared:
 seal:object;owner:object;event:str;before:dict;after:dict;state:dict;before_store:object;store_identity:object;after_store_state:object;source:object;targets:tuple;jobs:tuple;packets:tuple;receipt:object;token:str;handled_actions:tuple;unexecuted_deferred:tuple;signature:str
 def __deepcopy__(self,memo):return self
def _signature(p):
 return _hash(dict(event=p.event,before=p.before,after=p.after,state=p.state,store=p.before_store,afterstore=_store(p.after_store_state),source=None if p.source is None else p.source.payload_sha256,targets=[(t.actor,t.generation,t.before)for t in p.targets],jobs=[g.token for g in p.jobs],packets=[x.hex()for x in p.packets],receipt=None if p.receipt is None else(p.receipt.write_id,p.receipt.token,p.receipt.packet.hex()),token=p.token,handled=p.handled_actions,deferred=p.unexecuted_deferred))

class ImageOwner:
 """Prepare/validate -> original Store -> install -> original sendall -> receipt.

 Creation first commits a ground-pending request with the actual cast. The
 existing poll then resolves terrain and prepares a native outbox. Only a
 successful actual bound sendall receipt makes augment().image usable.
 """
 def __init__(self,owner,e,connection,context,*,local_mapping_policy):
  if local_mapping_policy!=POLICY:raise ValueError('Explicit LOCAL image mapping policy required')
  self.owner=owner;self.e=e;self.connection=connection;self.scope=tuple(context['scope']);self.policy=POLICY
  c=owner.c;role=getattr(c,'role',None)
  if type(role)is not dict or role.get('career')!=9 or role.get('actor_id')!=e.actor:raise ValueError('Actual selected Yihua role required')
  raw=bytes.fromhex(role.get('model',''))
  if len(raw)<4 or int.from_bytes(raw[:4],'big')not in(0,1,2):raise ValueError('Actual Yihua gender prefix required')
  self.gender=int.from_bytes(raw[:4],'big');self.nonce=getattr(c,'session_nonce',None)
  if type(self.nonce)is not str or not self.nonce or not callable(getattr(connection,'sendall',None)):raise ValueError('Actual image connection/session required')
  configs=config_candidates(9,self.gender)['candidates'];self.configs={k:next(x for x in configs if x['index']==v['index'])for k,v in MAP.items()}
  self._binding=(id(c),id(e.profile),e.actor,self.gender,self.nonce);self._installed=set();self._jobs={};self._queries={};self._answers={};self._sent={};self._write=0
  self._last_image_blob=None;self._last_image_blob_sha=None;self._last_image_store=None;self._last_image_profile_sha=None;self._image_transport_history={}
  self._live()
 def _live(self,*,need_sample=False):
  c=self.owner.c;e=self.e;role=getattr(c,'role',{})
  raw=bytes.fromhex(role.get('model',''))
  gender=int.from_bytes(raw[:4],'big')if len(raw)>=4 else None
  if (id(c),id(c.profile),role.get('actor_id'),gender,getattr(c,'session_nonce',None))!=self._binding or role.get('career')!=9 or c.active[0].entry_skills is not e or c.profile is not e.profile:raise ValueError('Image role/profile/connection rebound')
  registry=bind(self.owner,e,dict(scope=self.scope))
  if need_sample:sample(self.owner,self.scope)
  return registry
 def _base(self,state=None):
  self._live();state=copy.deepcopy(self.e.state if state is None else state)or{};b=_branch(state)
  if b and(tuple(b.get('scope',()))!=self.scope or b.get('nonce')!=self.nonce):raise ValueError('Old image scene/session requires explicit reset')
  if not b:b=dict(scope=self.scope,nonce=self.nonce,source_actor=self.e.actor,revision=0,entities={},once=[],outbox=None)
  return state,b
 def _allocate(self,b,purpose,key):
  occupied={self.e.actor,*getattr(self.owner.c.npcs,'by_actor',{}),*(x['actor']for x in b['entities'].values())}
  shadow=getattr(self.owner.c,'shadow',None)
  if shadow is not None:occupied.update(actor for index,actor,config in shadow.bindings)
  occupied.update(t.actor for t in self._targets())
  for ordinal in range(16):
   value=(0x1f<<48)|int.from_bytes(hashlib.sha256(repr(('LOCAL-yihua-image-rid',self.scope,self.nonce,purpose,key,ordinal)).encode()).digest()[:6],'big')
   if value not in occupied:return value
  raise ValueError('Bounded LOCAL image RID collision allocation exhausted')
 def _targets(self):
  r=self._live()
  from native_career_target_registry import _rows,_target
  return tuple(t for actor,node in _rows(r)if(t:=_target(r,actor,node))is not None)
 def _packet(self,entity,raw):
  return build_puppet_sync(self.e.actor,[PuppetState(entity['actor'],self.e.actor,entity['config'],raw,int(entity['purpose']=='jieyu'),entity['index'],*entity['wire'])])
 def _query(self,purpose,actor,target,token):
  terrain=self.owner.terrain
  if not callable(getattr(terrain,'request',None))or not callable(getattr(terrain,'take',None)):raise ValueError('Original image terrain request/take unavailable')
  origin=point(target.physical);destination=origin
  if purpose=='dayin':
   row=target.before;angle=row.get('owned_facing_radians')
   if row.get('owned_facing_verified')is not True or type(row.get('owned_facing_origin'))is not str:raise ValueError('Dayin behind-target placement requires actual owned NPC facing')
   _number(angle);destination=(round(origin[0]-BEHIND_CM*math.cos(angle)),round(origin[1]-BEHIND_CM*math.sin(angle)),origin[2],origin[3])
  self._queries={k:g for k,g in self._queries.items()if self.owner.clock()<g.deadline}
  if token in self._queries:
   g=self._queries[token]
   if g.target.node is not target.node or g.target.generation!=target.generation or g.origin!=origin or g.destination!=destination:raise ValueError('Exact image ground retry source changed')
   return g
  if len(self._queries)>=16:raise ValueError('Bounded image original ground query queue full')
  points=tuple(dict(key=_hash((token,i)),x=round(origin[0]+(destination[0]-origin[0])*i/3),y=round(origin[1]+(destination[1]-origin[1])*i/3),layer=origin[3])for i in range(4))
  ticket=terrain.request(self.scope[2],self.e.actor,self.scope[1],list(points),round(target.wire[2]))
  if not ticket:raise ValueError('Original image terrain query unavailable')
  g=Ground(_SEAL,self,actor,self.scope,target,origin,destination,points,ticket,self.owner.clock()+QUERY_SECONDS,token);self._queries[token]=g;return g
 def _ground(self,g):
  self._ground_identity(g)
  if self.owner.clock()>=g.deadline:raise ValueError('Image ground query expired')
  current=selected(self._live(),g.target.actor)
  if current.node is not g.target.node or current.generation!=g.target.generation:raise ValueError('Image subject lifetime replaced')
  if current.physical!=g.origin:raise ValueError('Image subject moved before native spawn ground')
  if g.token in self._answers:return copy.deepcopy(self._answers[g.token])
  answer=self.owner.terrain.take(g.ticket)
  if answer is None:return None
  if type(answer)is not dict or answer.get('scene')!=self.scope[2]or type(answer.get('points'))not in(list,tuple)or len(answer['points'])!=4:raise ValueError('Exact original image ground reply required')
  rows={r.get('key'):r for r in answer['points']if type(r)is dict};prev=g.origin[2]
  if len(rows)!=4:raise ValueError('Image ground point keys repeated')
  for q in g.points:
   row=rows.get(q['key'])
   if not row or row.get('ok')is not True or any(row.get(k)!=q[k]for k in('x','y'))or row.get('layer',q['layer'])!=q['layer']:raise ValueError('Image ground point mismatched')
   z=_number(row.get('physical_z'));wz=_number(row.get('wire_z'))
   if abs(z-prev)>MAX_STEP:raise ValueError('Image ground step unsafe')
   prev=z
  if abs(z-g.destination[2])>MAX_STEP:raise ValueError('Image destination ground mismatched')
  result=dict(physical=(g.points[-1]['x'],g.points[-1]['y'],z,g.origin[3]),wire=(g.points[-1]['x'],g.points[-1]['y'],round(wz),g.origin[3]));self._answers[g.token]=copy.deepcopy(result);return result
 def _ground_identity(self,g):
  if type(g)is not Ground or g.seal is not _SEAL or g.owner is not self or g.scope!=self.scope or not(self._jobs.get(g.token)is g or self._queries.get(g.token)is g):raise ValueError('Actual registered image ground job required')
  expected=tuple(dict(key=_hash((g.token,i)),x=round(g.origin[0]+(g.destination[0]-g.origin[0])*i/3),y=round(g.origin[1]+(g.destination[1]-g.origin[1])*i/3),layer=g.origin[3])for i in range(4))
  if g.points!=expected:raise ValueError('Immutable original image ground points changed')
  return True
 def _plan(self,event,b,state,*,source=None,draft=None,targets=(),jobs=(),packets=(),receipt=None,handled=(),deferred=()):
  before=_branch(self.e.state);b['revision']+=1;after=copy.deepcopy(state);after[NS]=copy.deepcopy(b)
  token='image:'+_hash((self.scope,event,b['revision'],b))
  p=Prepared(_SEAL,self,event,before,b,after,_store(self.owner.store.state),self.owner.store.state,copy.deepcopy(self.owner.store.state if draft is None else draft),source,tuple(targets),tuple(jobs),tuple(packets),receipt,token,tuple(copy.deepcopy(handled)),tuple(copy.deepcopy(deferred)),'')
  return replace(p,signature=_signature(p))
 def prepare_source(self,source):
  context,operations,action,draft=_source(self.owner,self.e,source)
  if tuple(context['scope'])!=self.scope:raise ValueError('Image cast foreign scope')
  state,b=self._base(action.state);now=self.owner.clock();handled=[];deferred=[];jobs=[];targets=[];packets=[]
  for purpose,mapping in MAP.items():
   matching=[a for a in operations if a.get('kind')=='delegate_mechanic'and a.get('feature')==mapping['feature']]
   if not matching:continue
   from native_yihua_fusion import selected as fusion_selected,QISHA
   source_roots=(mapping['root'],QISHA)if purpose=='jieyu'and fusion_selected(self.e.profile)==QISHA else(mapping['root'],)
   if len(matching)!=1 or context.get('root')not in source_roots or context.get('root')not in self.e.profile.get('skills',()):raise ValueError('Exact learned image source root/action required')
   request=matching[0];key=f'{context["root"]}:{context["generation"]}:{context["flow"]}';once=purpose+':'+key
   if once in b['once']:continue
   old=b['entities'].get(purpose)
   # Independent ground requests may wait behind the single transport outbox.
   # A replacement cannot overwrite the entity carried by an unsent frame.
   if b['outbox']and(b['outbox']['purpose']==purpose or old and old['phase']in('active','transport')and old.get('wire')):
    raise ValueError('该幻象的原发送队列尚未完成，不能覆盖已提交实体')
   subject=request.get('target',request.get('subject'))
   if subject!=context.get('target'):raise ValueError('Image subject differs from sealed original selected target')
   target=selected(self._live(),subject);actor=self._allocate(b,purpose,key);job_token='image-ground:'+_hash((self.scope,once,actor,target.generation,target.physical))
   try:ground=self._query(purpose,actor,target,job_token)
   except(ValueError,OSError)as exc:
    deferred.append(dict(request,executed=False,reason=str(exc),image_owner_unexecuted=True));continue
   if old and old['phase']in('active','transport')and old.get('wire'):
    packets.append(self._packet(old,0))
   config=self.configs[purpose]
   b['entities'][purpose]=dict(purpose=purpose,image_kind=mapping['image_kind'],actor=actor,source_actor=self.e.actor,scope=self.scope,subject=subject,subject_generation=target.generation,subject_identity=id(target.node),config=config['config'],index=config['index'],npc=config['npc'],parent_cast=key,source_root=context['root'],generation=context['generation'],flow=context['flow'],created_at=now,until=now+SECONDS,phase='ground',job=ground.token,physical=None,wire=None,hp=(1000,1000),revision=b['revision']+1,policy=POLICY,enemy_avatar_copied=False,combo_inherited=False)
   b['once']=(b['once']+[once])[-128:];jobs.append(ground);targets.append(target);handled.append(request)
  if not handled and not deferred:return None
  if packets:b['outbox']=dict(token='image-replace:'+_hash((context['event_id'],packets[0].hex())),packet=packets[0].hex(),purpose=None,operation='remove',until=now+SECONDS)
  return self._plan('source',b,state,source=action,draft=draft,targets=targets,jobs=jobs,packets=packets,handled=handled,deferred=deferred)
 def prepare_poll(self,*,state=None,store_draft=None):
  state,b=self._base(state);now=self.owner.clock();packets=[];deferred=[];changed=False;targets=[]
  if b['outbox']:
   pending_row=b['entities'].get(b['outbox']['purpose']);pending_valid=True
   if pending_row and b['outbox']['operation']in('spawn','displacement'):
    try:
     t=selected(self._live(),pending_row['subject']);pending_valid=t.generation==pending_row['subject_generation']and id(t.node)==pending_row['subject_identity']and self.owner.store.state.powers[0][0]>0
    except ValueError:pending_valid=False
   if now<b['outbox']['until']and pending_valid:return None
   # Delivery deadline elapsed:never promote ready. Raw0 cleanup must follow.
   b['outbox']=None;changed=True
   for row in b['entities'].values():
    if row['phase']in('transport','removing'):row['phase']='cleanup'
  for purpose,row in b['entities'].items():
   alive=self.owner.store.state.powers.get(0,(0,0))[0]>0
   try:
    target=selected(self._live(),row['subject']);valid=target.generation==row['subject_generation']and id(target.node)==row['subject_identity']
   except ValueError:valid=False
   if not alive or not valid or now>=row['until']or row['phase']=='cleanup':
    if row['phase']in('missing','removing'):continue
    if row.get('wire'):
     packet=self._packet(row,0);row['phase']='removing';b['outbox']=dict(token='image-remove:'+_hash((row['actor'],row['revision'],now)),packet=packet.hex(),purpose=purpose,operation='remove',until=now+SECONDS);packets.append(packet)
    else:row['phase']='missing'
    changed=True;break
   if row['phase']!='ground':continue
   ground=self._jobs.get(row['job'])
   if ground is None:row['phase']='cleanup'if row.get('wire')else'missing';changed=True;continue
   try:pose=self._ground(ground)
   except(ValueError,OSError)as exc:row['phase']='cleanup'if row.get('wire')else'missing';changed=True;deferred.append(dict(kind='image_spawn_unexecuted',actor=row['actor'],source_root=row['source_root'],reason=str(exc)));continue
   if pose is None:continue
   row.update(physical=pose['physical'],wire=pose['wire'],phase='transport');packet=self._packet(row,2)
   b['outbox']=dict(token='image-spawn:'+_hash((row['actor'],row['parent_cast'],pose)),packet=packet.hex(),purpose=purpose,operation='spawn',until=row['until']);packets.append(packet);targets.append(target);changed=True;break
  if not changed:return None
  return self._plan('poll',b,state,draft=store_draft,targets=targets,packets=packets,deferred=deferred)
 def prepare_displacement(self,proof,*,store_draft):
  from native_dungeon_jiaowang_motion import validate_grounded
  validate_grounded(self,proof);state,b=self._base();row=b['entities']['dayin']
  packet=self._packet(dict(row,wire=proof.wire),2);row['phase']='transport'
  b['outbox']=dict(token=proof.token,packet=packet.hex(),purpose='dayin',operation='displacement',
   physical=proof.physical,wire=proof.wire,until=row['until'])
  return self._plan('displacement',b,state,draft=store_draft,packets=(packet,))
 def prepare_transport(self,receipt,*,state=None,store_draft=None):
  self._receipt(receipt);state,b=self._base(state);out=b['outbox']
  if not out or out['token']!=receipt.token or out['packet']!=receipt.packet.hex()or self.owner.clock()>=out['until']:raise ValueError('Image transport expired/replaced')
  row=b['entities'].get(out['purpose'])
  if row:
   if out['operation']in('spawn','displacement'):
    target=selected(self._live(),row['subject'])
    if target.generation!=row['subject_generation']or id(target.node)!=row['subject_identity']:raise ValueError('Image delivered subject lifetime replaced')
    if out['operation']=='displacement':
     row.update(physical=tuple(out['physical']),wire=tuple(out['wire']),revision=row['revision']+1)
    row.update(phase='active',transport_write=receipt.write_id,pose_origin=POSE_POLICY,client_observed=False)
   else:row['phase']='missing'
  elif out['operation']=='remove':
   for row in b['entities'].values():
    if row['phase']=='removing':row['phase']='missing'
  b['outbox']=None
  return self._plan('transport',b,state,draft=store_draft,receipt=receipt)
 def prepare_remove(self,*,state=None,store_draft=None):
  state,b=self._base(state);states=[]
  for row in b['entities'].values():
   if row['phase']=='missing':continue
   if row.get('wire'):
    states.append(PuppetState(row['actor'],self.e.actor,row['config'],0,int(row['purpose']=='jieyu'),row['index'],*row['wire']));row['phase']='removing'
   else:row['phase']='missing'
  if not states and b['outbox']is None and b==_branch(self.e.state):return None
  packets=(build_puppet_sync(self.e.actor,states),)if states else()
  b['outbox']=dict(token='image-remove-all:'+_hash((self.scope,b['revision'],self.owner.clock())),packet=packets[0].hex(),purpose=None,operation='remove',until=self.owner.clock()+SECONDS)if packets else None
  return self._plan('remove',b,state,draft=store_draft,packets=packets)
 def prepare_reset(self,*,old_scene_released_owner_verified=False,state=None,store_draft=None):
  if old_scene_released_owner_verified is not True:raise ValueError('Actual old scene release owner proof required')
  self._live();state=copy.deepcopy(self.e.state if state is None else state)or{}
  b=dict(scope=self.scope,nonce=self.nonce,source_actor=self.e.actor,revision=0,entities={},once=[],outbox=None)
  return self._plan('reset',b,state,draft=store_draft)
 def _receipt(self,r):
  if type(r)is not Sent or r.seal is not _SEAL or r.owner is not self or r.connection is not self.connection or r.scope!=self.scope or self._sent.get(r.write_id)is not r:raise ValueError('Only actual image sendall receipt accepted')
 def validate(self,p):
  self._sealed(p);self._live()
  if _branch(self.e.state)!=p.before or _store(self.owner.store.state)!=p.before_store:raise ValueError('Image namespace/original Store CAS changed')
  if p.source is not None:
   from native_career_action_owner import validate
   validate(p.source,cooldowns=self.owner.cooldowns)
  for t in p.targets:validate_target(t)
  for g in p.jobs:self._ground_identity(g)
  if p.receipt is not None:self._receipt(p.receipt)
  out=p.after.get('outbox')
  if out and out['operation']in('spawn','displacement')and self.owner.clock()>=out['until']:raise ValueError('Image native spawn/displacement expired before Store')
  if p.event=='source'and any(self.owner.clock()>=g.deadline for g in p.jobs):raise ValueError('Image cast ground source expired before Store')
  if p.event=='transport'and any(r['phase']=='active'and self.owner.clock()>=r['until']for r in p.after['entities'].values()):raise ValueError('Image delivered lifetime expired before Store')
  return True
 def _sealed(self,p):
  if type(p)is not Prepared or p.seal is not _SEAL or p.owner is not self or p.signature!=_signature(p)or p.token in self._installed:raise ValueError('Sealed unconsumed image proposal required')
 def merge_state(self,p,current):
  self._sealed(p);current=copy.deepcopy(current)or{}
  if NS not in current and not p.before:current[NS]={}
  return apply(current,make({NS:p.before},{NS:p.after}))
 def with_store_draft(self,p,draft):
  self.validate(p);self._store_scope(draft)
  p=replace(p,after_store_state=copy.deepcopy(draft),signature='');return replace(p,signature=_signature(p))
 def _store_scope(self,draft):
  ins=draft.travel.get('instance')
  if (ins['id']if ins else 0)!=self.scope[3]or ins and ins['map_id']!=self.scope[1]:raise ValueError('Image sameStore scene/instance changed')
 def validate_store_draft(self,p,draft):
  self.validate(p);self._store_scope(draft)
  if _store(draft)!=_store(p.after_store_state):raise ValueError('Final image sameStore draft not presealed')
  return True
 def install_after_store(self,p,*,committed_store):
  self._sealed(p);self._live();self._store_scope(committed_store)
  if committed_store is not self.owner.store.state or committed_store is p.store_identity or _store(committed_store)!=_store(p.after_store_state):raise ValueError('Actual approved successful original Store required')
  if p.source is not None and p.source.token not in getattr(self.e,'_career_action_installed',{}):raise ValueError('Original image source ActionOwner must install first')
  if p.receipt is not None:self._receipt(p.receipt)
  after=self.merge_state(p,self.e.state);packets=p.packets
  # A slow original disk commit can cross the lease boundary after successful
  # prevalidation. Never emit the now-stale native spawn or extend its lease.
  out=p.after.get('outbox');expired_spawn=bool(out and out['operation']in('spawn','displacement')and self.owner.clock()>=out['until'])
  if expired_spawn:
   row=after[NS]['entities'][out['purpose']];row['phase']='cleanup'if out['operation']=='displacement'or row.get('transport_write')else'missing';after[NS]['outbox']=None;packets=()
  for row in after[NS]['entities'].values():
   if row['phase']=='active'and self.owner.clock()>=row['until']:row['phase']='cleanup'
  self.e.state=after;self.e.scope=self.scope
  self._last_image_blob=json.dumps(after[NS],sort_keys=True,separators=(',',':'),allow_nan=False)
  self._last_image_blob_sha=hashlib.sha256(self._last_image_blob.encode()).hexdigest()
  self._last_image_store=committed_store
  from native_career_mechanic_state import profile_fingerprint
  self._last_image_profile_sha=profile_fingerprint(self.e.profile)
  self._jobs.update((g.token,g)for g in p.jobs);self._jobs={k:v for k,v in self._jobs.items()if any(r.get('job')==k and r['phase']=='ground'for r in p.after['entities'].values())}
  self._installed.add(p.token)
  if len(self._installed)>512:self._installed={p.token}
  if p.receipt is not None:self._sent.pop(p.receipt.write_id,None)
  current=p.after.get('outbox');self._sent={k:r for k,r in self._sent.items()if current and r.token==current['token']}
  self._queries={k:g for k,g in self._queries.items()if k in self._jobs};self._answers={k:v for k,v in self._answers.items()if k in self._jobs}
  current=after[NS].get('outbox')
  if current:
   from native_career_image_transport import remember
   for packet in packets:
    if packet.hex()==current['packet']:remember(self,packet,current['token'])
  return dict(state=copy.deepcopy(after),packets=packets,handled_actions=p.handled_actions,unexecuted_deferred=p.unexecuted_deferred,arrival_verified=False,expired_spawn_dropped=expired_spawn)
 def pending_outbox(self):
  self._live();b=_branch(self.e.state);out=b.get('outbox')
  return(bytes.fromhex(out['packet']),)if out and self.owner.clock()<out['until']else()
 def owns_packet(self,packet):return packet in self.pending_outbox()
 def send_packet(self,connection,packet):
  if connection is not self.connection or packet not in self.pending_outbox():raise ValueError('Actual bound committed image outbox only')
  out=_branch(self.e.state)['outbox']
  for r in self._sent.values():
   if r.token==out['token']and r.packet==packet:return r
  if len(self._sent)>=8:raise ValueError('Bounded image transport receipt queue full')
  from native_local_server import wire
  connection.sendall(wire(packet));self._write+=1;r=Sent(_SEAL,self,connection,self.scope,packet,out['token'],self._write,self.owner.clock());self._sent[r.write_id]=r;return r
 def augment(self,context,*,purpose=None):
  self._live();out=copy.deepcopy(context)
  if tuple(out.get('scope',()))!=self.scope:raise ValueError('Foreign image fact scope')
  now=self.owner.clock();facts=[]
  for key,row in _branch(self.e.state).get('entities',{}).items():
   if row['phase']!='active'or now>=row['until']:continue
   try:t=selected(self._live(),row['subject'])
   except ValueError:continue
   if t.generation!=row['subject_generation']or id(t.node)!=row['subject_identity']or self.owner.store.state.powers[0][0]<=0:continue
   facts.append(dict(actor=row['actor'],source_actor=self.e.actor,scope=self.scope,subject=row['subject'],image_kind=row['image_kind'],parent_cast=row['parent_cast'],position=row['physical'],identity_verified=True,pose_fresh=True,alive=True,revision=row['revision'],until=row['until'],position_policy=POSE_POLICY,client_observed=False,enemy_avatar_copied=False,combo_inherited=False,purpose=key,hp=row['hp']))
  out['images']=facts;out.pop('image',None)
  chosen=next((f for f in facts if f['purpose']==purpose),None)if purpose else next((f for f in facts if f['actor']==out.get('target')),None)
  chosen=chosen or next((f for f in facts if f['purpose']=='dayin'),None)or(facts[0]if facts else None)
  if chosen:out['image']=copy.deepcopy(chosen)
  return out
