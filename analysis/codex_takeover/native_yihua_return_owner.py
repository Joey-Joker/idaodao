"""踏雪破军七秒自动回返，原前进阶段和同一保存事务提供来源。

No new issued DEFAULT/C2S child is manufactured. The already paid original
packet is a typed historical source for one return movement visual. Original
MotionOwner four native terrain points/CAS/receipt and Tick oneStore remain
sole writers. Issuance never proves forward/return physical arrival.
"""
from dataclasses import dataclass,replace
import copy,math,hashlib
from native_career_mechanic_state import profile_fingerprint
from native_career_sequence import _sha,_row_stamp
from native_career_target_registry import point,bind
from native_entry_motion import sample,COMMIT_SECONDS

ROOT=20004001;GROUP=20009130;ATTR='_career_yihua_return';KEY='career_yihua_return';HISTORY='_career_yihua_return_history';_SEAL=object()
POLICY='LOCAL Taxue original7s auto return;paid Pojun+forward31 sameStore/fresh observed pose/original4point ground;no extra damage or fee'
class AwaitReturn(ValueError):pass
@dataclass(frozen=True)
class CastSource:
 seal:object;key:str;owner:object;entry:object;cast:object;plan:object;scope:tuple;profile:str;session:object;connection:object
 flow:int;generation:int;origin:tuple;wire:tuple;row_stamp:str;due:float;until:float;signature:str
 def __deepcopy__(self,memo):return self
@dataclass(frozen=True)
class Forward:
 seal:object;cast:object;phase:object;motion:object;action_token:object;signature:str
 def __deepcopy__(self,memo):return self
@dataclass(frozen=True)
class Authority:
 seal:object;owner:object;controller:object;scope:tuple;kind:str;root:int;skill:int;flow:int;generation:int;ordinal:int
 packet:bytes;direction:float;behavior:int;phase:object;cast_plan:object;original_context:dict;before_generation:int
 row_hash:str;profile_hash:str;forward:object;signature:str
 def __deepcopy__(self,memo):return self
class Service:
 def __init__(self,c):
  from native_career_motion_owner import CareerMotionOwner
  self.cast=c;self.forward=None;self.motion=CareerMotionOwner(c.owner,c.entry);self.authority=None;self.job=None;self.prepared=None;self.done=False

def enabled(e):return e.profile.get('id')==9 and e.profile.get('_description_semantics_enabled')is True and ROOT in e.profile.get('skills',())
def _selected(e):
 from native_knack_effects import expand_groups
 return GROUP in e.profile.get('_knack_deco_groups',())and set(expand_groups([GROUP]))<=set(e.profile.get('deco_ids',()))
def _cast_hash(c):return _sha((c.key,id(c.owner),id(c.entry),id(c.cast),c.cast.payload_sha256,id(c.plan.get('_career_sequence')),c.scope,c.profile,c.session,id(c.connection),c.flow,c.generation,c.origin,c.wire,c.row_stamp,c.due,c.until,POLICY))
def _forward_hash(f):return _sha((id(f.cast),id(f.phase),id(f.motion),f.motion.proposal.payload_sha256,id(f.action_token)))
def _authority_hash(a):
 from native_career_motion_owner import _hash
 return _sha((id(a.forward),a.scope,a.root,a.skill,a.flow,a.generation,a.ordinal,a.packet,a.direction,a.behavior,a.row_hash,a.profile_hash,a.kind,_hash(a.original_context)))

def record_cast(prepared,proposal):
 if prepared is None:return
 e=prepared.cast.controller
 if not enabled(e):return
 # Other accepted skills do not cancel the description's seven-second return.
 if proposal.get('spell')!=ROOT:return
 if not _selected(e)or not prepared.action.state['career_semantics']['9']['counters'].get('taxue_auto'):setattr(e,ATTR,None);return
 from native_career_cast_bridge import Commit,_SEAL as CAST_SEAL,_payload
 from native_career_sequence import _get,Sequence,_SEAL as SEQ_SEAL,_payload as seq_payload
 if type(prepared)is not Commit or prepared.seal is not CAST_SEAL:raise ValueError('Actual sealed return Cast required')
 o=prepared.cast.owner;s=_get(proposal)
 if(type(s)is not Sequence or s.seal is not SEQ_SEAL or s.token not in getattr(e,'_career_sequence_receipts',{})or seq_payload(s)!=s.payload_sha256
  or prepared.action.token not in getattr(e,'_career_action_installed',{})or o.store.state is not prepared.store or _payload(prepared.cast)!=prepared.cast.payload_sha256):raise ValueError('Actual paid Pojun Cast Store source missing')
 origin=point(prepared.cast.mechanic_context['position']);wire=None
 # Sealed actual preStore Cast snapshot owns physical origin. Destination
 # wireZ is established later by its own native ground query,not guessed.
 now=prepared.cast.mechanic_context['now'];key='yihua-return:'+_sha((proposal['scope'],proposal['flow'],proposal['generation'],origin,wire))
 c=CastSource(_SEAL,key,o,e,prepared.cast,proposal,tuple(proposal['scope']),profile_fingerprint(e.profile),getattr(o.c,'session_nonce',None),getattr(o.c,'connection',None),proposal['flow'],proposal['generation'],origin,wire,_row_stamp(e,ROOT,ROOT),now+7,now+12,'')
 setattr(e,ATTR,Service(replace(c,signature=_cast_hash(c))))

def _cast(e,context,*,after_store=False,forward=True):
 s=getattr(e,ATTR,None)
 if type(s)is not Service:raise ValueError('Actual return Cast source missing')
 c=s.cast;o=c.owner
 from native_career_cast_bridge import _payload
 if(c.seal is not _SEAL or c.signature!=_cast_hash(c)or c.entry is not e or not enabled(e)or not _selected(e)or c.profile!=profile_fingerprint(e.profile)
  or e.scope!=c.scope or tuple(context['scope'])!=c.scope or c.session!=getattr(o.c,'session_nonce',None)
  or o.c.active[0].entry_skills is not e or o.c.profile is not e.profile or not o.active()or not o.c.scene_ready or o.c.npcs.scene!=c.scope[2]
  or o.store.state.powers[0][0]<=0 or e.clock()>=c.until or _payload(c.cast)!=c.cast.payload_sha256 or _row_stamp(e,ROOT,ROOT)!=c.row_stamp):raise ValueError('Original return source scope/profile/nonce/expiry changed')
 cast=o.casts.get((ROOT,c.flow))
 if not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=c.generation:raise ValueError('Original paid return cast lifetime changed')
 bind(o,e,context)
 if forward:
  f=s.forward
  if(type(f)is not Forward or f.seal is not _SEAL or f.cast is not c or f.signature!=_forward_hash(f)
   or f.action_token not in getattr(e,'_career_action_installed',{})or f.motion.bridge.service.installed.get(f.motion.proposal.token)is not True
   or f.motion.proposal.receipt not in(e.state or{}).get('status',{}).get('career_motion_receipts',())):raise ValueError('Actual original forward Motion+HP sameStore receipt required')
  from native_career_motion_owner import _payload as motion_payload,_job_hash
  if motion_payload(f.motion.proposal)!=f.motion.proposal.payload_sha256 or _job_hash(f.motion.proposal.job)!=f.motion.proposal.job.signature:raise ValueError('Sealed historical forward source changed')
  if s.done and not after_store:raise ValueError('Original return already consumed')
 return s

def prepare_builder(e,phase,facts,builder):
 if not enabled(e)or phase['root']!=ROOT or not _selected(e):return builder
 s=_cast(e,facts,forward=False)
 b=getattr(e,'_career_motion_bridge',None)
 rows=[]if b is None else list(b.rows.values())
 if not any(r.get('prepared')is not None and r['pending'].phase is phase for r in rows):return builder
 builder.state.setdefault('status',{}).setdefault(KEY,{})[s.cast.key]=dict(next=s.cast.due,until=s.cast.until,consumed=False)
 return builder

def record_phase(commit):
 if commit is None or not enabled(commit.phase.controller)or commit.phase.issued['root']!=ROOT:return
 p=commit.phase;e=p.controller
 try:s=_cast(e,p.facts,forward=False)
 except ValueError:return
 if s.cast.key not in commit.action.state.get('status',{}).get(KEY,{}):return
 m=commit.motion
 if(m is None or m.phase is not p.issued or m.proposal.job.authority.kind!='phase'or m.proposal.job.authority.root!=ROOT
  or commit.action.token not in getattr(e,'_career_action_installed',{})or p.owner.store.state is not commit.store):return
 f=Forward(_SEAL,s.cast,p,m,commit.action.token,'');s.forward=replace(f,signature=_forward_hash(f))
 cursor=getattr(e,'_career_tick_cursor',None)
 if cursor and tuple(cursor['scope'])==s.cast.scope and cursor['profile']==s.cast.profile and cursor['next_at']>s.cast.due:e._career_tick_cursor=dict(cursor,next_at=s.cast.due)

def validate_authority(a,after_store=False):
 if type(a)is not Authority or a.seal is not _SEAL or a.signature!=_authority_hash(a):raise ValueError('Actual typed historical return authority required')
 e=a.controller;s=_cast(e,a.original_context,after_store=after_store)
 if s.authority is not a or a.forward is not s.forward or a.packet!=s.forward.motion.proposal.packet or a.scope!=s.cast.scope or a.generation!=s.cast.generation:raise ValueError('Actual original consumed forward packet source changed')
 from native_career_motion_owner import _packet_identity,_stamp
 _packet_identity(a.packet,e,ROOT,a.flow)
 if a.profile_hash!=_stamp(e):raise ValueError('Return current profile changed')
 return e

def owned_anchor(a,action,position):
 if type(a)is not Authority:return False
 validate_authority(a,after_store=True);c=a.forward.cast
 if action.get('source_root')!=ROOT or action.get('source_return_key')!=c.key or point(position)!=c.origin:raise ValueError('Exact original accepted return pose required')
 return True

def prepare_tick(e,state,context,store_draft):
 if not enabled(e):return state,None
 out=copy.deepcopy(state);records=out.setdefault('status',{}).setdefault(KEY,{})
 for key,r in list(records.items()):
  try:s=_cast(e,context)
  except(ValueError,KeyError):records.pop(key,None);continue
  if key!=s.cast.key or r['consumed']:continue
  if context['now']<r['next']:continue
  c=s.cast;native=sample(c.owner,c.scope);current=point((*native['physical_position'],native['position'][3]))
  if current[3]!=c.origin[3]or math.dist(current[:3],c.origin[:3])>3000:raise ValueError('Original return freshnativepose outside same-layer30m')
  if math.dist(current[:3],c.origin[:3])<1:raise AwaitReturn('Return waits fresh native observation of original forward displacement;not guessed arrival')
  r['consumed']=True
  out['career_semantics']['9']['statuses'].pop('taxue',None)
  out['career_semantics']['9']['counters'].pop('taxue_auto',None)
  from native_career_motion_owner import _hash,_stamp,_job_hash
  from native_career_motion_owner import _events
  original_packet=s.forward.motion.proposal.packet
  behavior=next((int.from_bytes(v[1:5],'big')for v in _events(original_packet)if v[0]==59),s.forward.motion.proposal.job.authority.behavior)
  a=Authority(_SEAL,c.owner,e,c.scope,'historical_return',ROOT,ROOT,c.flow,c.generation,1,original_packet,0.,behavior,None,c.plan,copy.deepcopy(context),c.generation,_hash(e.stage_row(ROOT,ROOT)),_stamp(e),s.forward,'')
  a=replace(a,signature=_authority_hash(a))
  if s.job is not None:
   old=s.job;actual=s.motion._actual_powers()
   # Only geometry is reusable. Every retry requotes the FULL fresh original
   # Tick state/Store/resources,including real Incoming or MP regeneration.
   # No old namespace/reward/resource snapshot is ever installed over it.
   samepose=(point(native['position'])==point(old.begin['position'])and tuple(native['physical_position'])==tuple(old.begin['physical_position']))
   reusable=(samepose and old.terrain is c.owner.terrain and c.owner.clock()<old.deadline)
   changed=(old.state!=out or old.store_base!=store_draft or old.before_state!=e.state or old.before_store!=c.owner.store.state or old.before_powers!=actual)
   if changed:
    if reusable:
     new=replace(old,authority=a,state=copy.deepcopy(out),before_state=copy.deepcopy(e.state),before_scope=e.scope,
      before_store=copy.deepcopy(c.owner.store.state),store_base=copy.deepcopy(store_draft),before_powers=copy.deepcopy(actual),signature='')
     new=replace(new,signature=_job_hash(new))
     for k,v in list(s.motion.jobs.items()):
      if v is old:s.motion.jobs[k]=new
     s.job=new;s.prepared=None;s.authority=a
    else:s.motion.discard(old);s.job=None;s.prepared=None;s.authority=None
  if s.job is None:
   s.authority=a;ctx=dict(context,store_draft=store_draft);action=dict(kind='movement',mode='return_anchor',position=list(c.origin),source_root=ROOT,source_return_key=c.key)
   s.job=s.motion.begin(s.authority,[action],out,ctx)
  if s.prepared is None:s.prepared=s.motion.poll_prepare(s.job)
  if s.prepared is None:raise AwaitReturn('Return awaits original native fourpoint ground')
  s.motion.validate(s.prepared)
  return copy.deepcopy(s.prepared.state),s.prepared
 return out,None

def next_due(state,now):
 due=[r['next']for r in state.get('status',{}).get(KEY,{}).values()if not r.get('consumed')]
 return max(now,min(due))if due else None

def merge_store(prepared,draft):
 if prepared is None:return draft
 s=getattr(prepared.job.authority.controller,ATTR,None)
 if type(s)is not Service or s.prepared is not prepared:raise ValueError('Actual original return motion draft required')
 return s.motion.merge_store_draft(prepared,draft)
def validate_store(prepared,draft):
 if prepared is not None:getattr(prepared.job.authority.controller,ATTR).motion.validate_store_draft(prepared,draft)

def installed_tick(tick):
 p=tick.yihua_return_motion
 if p is None:return[]
 e=tick.controller;s=_cast(e,tick.context,after_store=True)
 if s.prepared is not p or tick.owner.store.state is not tick.store or tick.action.token not in getattr(e,'_career_action_installed',{}):raise ValueError('Actual return final Tick Store required')
 s.motion.install_after_store(p,committed_store=tick.owner.store.state);s.done=True
 rows=getattr(tick.owner.c,HISTORY,None)
 if rows is None:rows={};setattr(tick.owner.c,HISTORY,rows)
 rows[p.packet]=(s,tick.action.token)
 while len(rows)>64:rows.pop(next(iter(rows)))
 tick.owner.emit('career_yihua_return_committed',root=ROOT,flow=s.cast.flow,generation=s.cast.generation,source=s.cast.key,arrival_verified=False,policy=POLICY)
 return[p.packet]

def accepted(owner,packet):
 row=getattr(owner.c,HISTORY,{}).get(packet)
 if row is None:return None
 s,token=row
 try:
  _cast(s.cast.entry,dict(scope=s.cast.scope),after_store=True)
  if not s.done or token not in getattr(s.cast.entry,'_career_action_installed',{}):return[]
 except(ValueError,KeyError,TypeError,IndexError,AttributeError):return[]
 return[packet]

def send_owned_response(c,connection,packet):
 row=getattr(c,HISTORY,{}).get(packet)
 if row is None:return False
 s,token=row
 if getattr(s,'sent',False):return True
 if connection is not s.cast.connection or getattr(c,'connection',None)is not connection:return True
 if not accepted(s.cast.owner,packet):return True
 from native_local_server import wire
 connection.sendall(wire(packet));s.sent=True;return True


def ground_spec(a,action):
 if type(a)is not Authority:return None
 validate_authority(a);owned_anchor(a,action,point(action['position']))
 return dict(signed_distance_cm=1300,allow_zero_behavior=True,
  policy=POLICY+';historical baseline ground-owner11061 fallback retained;native Taxue behavior/physics arrival unresolved')
