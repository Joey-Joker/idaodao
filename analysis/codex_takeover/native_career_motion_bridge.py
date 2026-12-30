"""Current issued-phase motion adapter. Original raw retains authority.

Ground pending never charges,sends,changes namespaces or advances phase.
Only modified visual bytes join the original damage Store after ground is
ready. Original phase plus optional sealed first-Cast actions are consumed;
no rewritten phase or fabricated hidden grant is accepted.
"""
from dataclasses import dataclass,replace
import copy,hashlib,os
import native_career_motion_owner as motion
from native_career_mechanic_state import profile_fingerprint
from native_entry_motion import sample
from native_career_action_read import active,now as action_now

_SEAL=object();ATTR='_career_motion_bridge'
@dataclass(frozen=True)
class Pending:
 seal:object;bridge:object;key:tuple;raw:bytes;phase:object;job:object
 def __deepcopy__(self,memo):return self
@dataclass(frozen=True)
class Prepared:
 seal:object;bridge:object;key:tuple;raw:bytes;phase:object;proposal:object
 @property
 def visual(self):return self.proposal.packet
 @property
 def unexecuted_deferred(self):return self.proposal.unexecuted_deferred
 def __deepcopy__(self,memo):return self

class Bridge:
 def __init__(self,owner,e):self.owner=owner;self.e=e;self.service=motion.CareerMotionOwner(owner,e);self.rows={};self.failures=[];self.fallback_keys=set()
 def key(self,packet,phase):return(phase['root'],phase['flow'],phase['generation'],phase['ordinal'],hashlib.sha256(packet).hexdigest())
 def check(self,raw,phase,context):
  if self.owner.c.active[0].entry_skills is not self.e or self.owner.c.profile is not self.e.profile or self.e.authorize(raw)is not phase:raise motion.MotionRejected('Original live motion packet/phase/controller required')
  return motion.authorize_phase(self.owner,self.e,raw,phase,context)
 def refresh_row(self,row):
  old=row['pending'].job
  if old.authority.root==18103001:
   from native_player_combat_weiming import refresh_motion
  elif old.authority.root==16107001:
   from native_taibai_fenglei_motion import refresh_motion
  else:
   from native_player_combat_wuji import refresh_motion
  action=active(self.owner)
  job=self.service.refresh(refresh_motion(self.service,old))if action is None else self.service.refresh_action(old,action)
  if job is not old:
   row['pending']=replace(row['pending'],job=job);row['prepared']=None
  return row
 def begin(self,packet,phase,context,actions):
  authority=self.check(packet,phase,context);key=self.key(packet,phase)
  if key in self.fallback_keys:
   self.fallback_keys.discard(key);return None
  if key in self.rows:
   row=self.refresh_row(self.rows[key]);p=row.get('prepared')
   if p is not None:self.service.validate(p.proposal);return p
   p=self.service.poll_prepare(row['pending'].job)
   if p is None:
    row['notified']=False # Generic retry yielded to a fresh ground wait.
    return row['pending']
   result=Prepared(_SEAL,self,key,packet,phase,p);row['prepared']=result;return result
  all_actions=list(copy.deepcopy(actions));all_actions.extend(first_cast_actions(self.owner,self.e,phase))
  from native_changsheng_shadow_owner import motion_actions as cs_shadow_motion
  all_actions=cs_shadow_motion(self.owner,self.e,phase,all_actions)
  # The same concrete Cast action may also be explicitly supplied by caller.
  unique=[];seen=set()
  for a in all_actions:
   h=motion._hash(a)
   if h not in seen:seen.add(h);unique.append(a)
  action,extra,deferred=motion._motion_actions(unique)
  if action is None:return None
  # Motion can modify only its own ledger; never pre-apply a career hit NS.
  state=self.e.fresh_state(tuple(context['scope']));ctx=copy.deepcopy(context);ctx.pop('store_draft',None)
  job=self.service.begin(authority,unique,state,ctx)
  pending=Pending(_SEAL,self,key,packet,phase,job);self.rows[key]=dict(pending=pending,prepared=None,notified=False)
  p=self.service.poll_prepare(job)
  if p is None:return pending
  result=Prepared(_SEAL,self,key,packet,phase,p);self.rows[key]['prepared']=result;return result
 def _check(self,p):
  if type(p)is not Prepared or p.seal is not _SEAL or p.bridge is not self or self.rows.get(p.key,{}).get('prepared')is not p:raise motion.MotionRejected('Actual registered prepared motion bridge required')
  if p.proposal.job.authority.packet!=p.raw or p.proposal.job.authority.phase is not p.phase:raise motion.MotionRejected('Original motion authority bytes/phase changed')
 def validate(self,p):
  self._check(p)
  return self.service.validate(p.proposal)
 def poll_one(self,key,row,*,notify=True):
  if self.rows.get(key)is not row:return []
  try:
   row=self.refresh_row(row)
   p=row['prepared']
   if p is None:
    q=self.service.poll_prepare(row['pending'].job)
    if q is None:return []
    p=Prepared(_SEAL,self,key,row['pending'].raw,row['pending'].phase,q);row['prepared']=p
   self.validate(p)
   if row['notified']:return []
   if notify:row['notified']=True
   return [p.raw]
  except (ValueError,OSError)as error:
   self.failures.append(dict(root=key[0],flow=key[1],generation=key[2],ordinal=key[3],error=str(error),motion_issued=False,arrival_verified=False))
   self.failures=self.failures[-32:];self.service.discard(row['pending'].job);self.rows.pop(key,None)
   if os.environ.get('TD_FAST_MOVEMENT')=='1' and isinstance(error, motion.MotionRejected):
    if self.e.authorize(row['pending'].raw) is row['pending'].phase:
     self.fallback_keys.add(key)
     return [row['pending'].raw]
   return []
 def poll(self):
  return [raw for key,row in tuple(self.rows.items())for raw in self.poll_one(key,row)]
 def retry_notification(self,raw,*,queued=True):
  """Generic phase_guard owns retries;avoid a duplicate bridge.poll replay."""
  found=False
  for row in self.rows.values():
   if row['pending'].raw!=raw:continue
   row['notified']=bool(queued);found=True
  return found
 def abandon(self,raw,reason):
  for key,row in list(self.rows.items()):
   if row['pending'].raw!=raw:continue
   self.service.discard(row['pending'].job);self.rows.pop(key,None)
   self.failures.append(dict(root=key[0],flow=key[1],generation=key[2],ordinal=key[3],error=str(reason),
    motion_issued=False,arrival_verified=False));self.failures=self.failures[-32:]


def _get(owner,e):
 b=getattr(e,ATTR,None)
 if b is None:b=Bridge(owner,e);setattr(e,ATTR,b)
 elif (os.environ.get('TD_FAST_MOVEMENT')=='1' and type(b)is Bridge and b.e is e
   and b.owner is not owner and getattr(b.owner,'c',None)is not None and getattr(b.owner,'c',None)is getattr(owner,'c',None)):
  for row in list(b.rows.values()):b.service.discard(row['pending'].job)
  b.rows.clear();b=Bridge(owner,e);setattr(e,ATTR,b)
 elif type(b)is not Bridge or b.owner is not owner or b.e is not e:raise motion.MotionRejected('Motion bridge actual runtime changed')
 return b

def first_cast_actions(owner,e,phase):
 """Read existing sealed accepted Cast only on its true physical first stage."""
 plan=(e.pending or{}).get('plan');p=(plan or{}).get('_career_cast')
 if p is None:return []
 from native_career_described_motion import first_cast_ordinal
 if phase['ordinal']!=first_cast_ordinal(e,plan):return []
 from native_career_cast_bridge import Cast,_SEAL as CAST_SEAL,_payload
 if(type(p)is not Cast or p.seal is not CAST_SEAL or p.owner is not owner or p.controller is not e
  or p.payload_sha256!=_payload(p)or p.scope!=e.scope or p.generation+1!=phase['generation']
  or plan['generation']!=phase['generation']or plan['spell']!=phase['root']or plan['flow']!=phase['flow']
  or p.profile_sha256!=profile_fingerprint(e.profile)):raise motion.MotionRejected('Original accepted first-Cast motion source changed')
 return copy.deepcopy(p.batch.actions)

def should_skip_legacy_cast(e,plan):
 """Before original encode_legacy_motion: preparation ownership,not issuance."""
 p=plan.get('_career_cast')
 if p is None:return False
 from native_career_cast_bridge import validate_plan
 cast=validate_plan(e,plan,p.original_context)
 if cast is None:return False
 action,_,_=motion._motion_actions(cast.batch.actions)
 return action is not None

def capability_facts(owner,e,context):
 """Actual bound terrain/preparation capability only; never arrival or motion-active."""
 if owner.c.active[0].entry_skills is not e or owner.c.profile is not e.profile or e.actor!=owner.mall.actor:raise motion.MotionRejected('Actual career motion controller owner unavailable')
 s=sample(owner,tuple(context['scope']));out=copy.deepcopy(context)
 token='ground-preparation:'+motion._hash((tuple(context['scope']),context.get('root'),context.get('flow'),context.get('generation',e.generation+1),s['position']))
 out.update(pose_verified=True,forward_motion_owner_verified=True,backstep_owner_verified=True,backstep_motion_token=token,
  career_motion_preparation_only=True,career_motion_arrival_verified=False,career_motion_capability_policy='bound actual original terrain owner;not issued movement/native physics proof')
 root=out.get('root');own=(e.state or{}).get('career_semantics',{}).get(str(e.profile['id']),{})
 if tuple(own.get('scope',()))==tuple(context['scope']):
  tag={20004001:'taxue',12111001:'umbrella_return'}.get(root)
  lease=own.get('statuses',{}).get(tag)if tag else None
  if lease and action_now(e)<lease['until']:
   out['return_motion_owner_verified']=True
   out.setdefault('fact_origins',{})['return_motion_owner_verified']='actual own prior ground anchor and existing scoped terrain preparation owner;not arrival'
 if root==14122001:
  from native_career_puppet_bridge import PuppetBridge
  bridge=getattr(owner.c,'puppet_bridge',None)
  if type(bridge)is PuppetBridge and bridge.controller is e and bridge.owner is owner:
   puppet=bridge.augment(context).get('puppet')
   if puppet and puppet['mode']=='placed'and puppet['pose_fresh']is True and puppet['arrived']is True:
    out.update(swap_owner_verified=True,swap_destination=puppet['position'])
    out.setdefault('fact_origins',{})['swap_destination']='actual original puppet transport-confirmed physical ground anchor;new player path still requires scoped terrain'
 return out

def begin_or_ready(owner,e,packet,phase,context,actions):
 from native_tianxiang_current_source import show_finishing
 if show_finishing(e,packet,phase,context):return None
 # Common moves already have an original phase owner. Intrinsic inputs such
 # as HS rolls and sprint do not appear in the learned career skill list.
 if phase['root'] in e.common_entries:
  return None
 return _get(owner,e).begin(packet,phase,context,actions)
def poll(e):
 b=getattr(e,ATTR,None)
 if type(b)is not Bridge:return []
 if (e.profile['id']==5 or e.profile.get('_description_semantics_enabled')is True)and b.rows and b.owner.active():
  from native_dungeon_runtime import DungeonRuntime
  pose=b.owner.wudu_entry_pose if isinstance(b.owner,DungeonRuntime) else b.owner.basic_attack_pose
  with pose():return b.poll()
 return b.poll()
def poll_one(e,key,row,*,notify=True):
 b=getattr(e,ATTR,None)
 if type(b)is not Bridge:return []
 if (e.profile['id']==5 or e.profile.get('_description_semantics_enabled')is True)and b.owner.active():
  from native_dungeon_runtime import DungeonRuntime
  pose=b.owner.wudu_entry_pose if isinstance(b.owner,DungeonRuntime)else b.owner.basic_attack_pose
  with pose():return b.poll_one(key,row,notify=notify)
 return b.poll_one(key,row,notify=notify)
def errors(e):
 b=getattr(e,ATTR,None);return copy.deepcopy(b.failures)if type(b)is Bridge else[]
def validate(p):
 if type(p)is not Prepared or p.seal is not _SEAL:raise motion.MotionRejected('Sealed prepared motion bridge required')
 return p.bridge.validate(p)
def _check(p):
 if type(p)is not Prepared or p.seal is not _SEAL:raise motion.MotionRejected('Sealed prepared motion bridge required')
 p.bridge._check(p)
def merge_state(p,current):validate(p);return p.bridge.service.merge_state(p.proposal,current)
def merge_store_draft(p,store):_check(p);return p.bridge.service.merge_store_draft(p.proposal,store)
def validate_store_draft(p,store):_check(p);return p.bridge.service.validate_store_draft(p.proposal,store)
def install(p,*,committed_store):
 if type(p)is not Prepared or p.seal is not _SEAL or p.bridge.rows.get(p.key,{}).get('prepared')is not p:raise motion.MotionRejected('Registered prepared motion bridge required')
 result=p.bridge.service.install_after_store(p.proposal,committed_store=committed_store)
 p.bridge.rows.pop(p.key,None)
 # Original accepted owner already emits visual+damage feedback once.
 result.update(packets=(),raw=p.raw,visual=p.visual);return result

def owns_phase(e,phase,packet=None):
 """Session must suppress old motion owners from begin through settlement."""
 from native_wanxiang_original_attack_knacks import stationary_phase
 if stationary_phase(e,phase,packet):return True
 b=getattr(e,ATTR,None)
 if type(b)is Bridge:
  for r in b.rows.values():
   pending=r['pending']
   if pending.phase is phase and(packet is None or pending.raw==packet):return True
 return motion.owns_phase(e,phase,e.scope)

def retry_notification(e,raw,*,queued=True):
 b=getattr(e,ATTR,None)
 return b.retry_notification(raw,queued=queued)if type(b)is Bridge else False

def abandon(e,raw,reason):
 b=getattr(e,ATTR,None)
 if type(b)is Bridge:b.abandon(raw,reason)

def _incoming_failure(capture,error):
 service=capture.service;owner=service.owner;e=service.controller
 b=getattr(e,ATTR,None)
 if type(b)is Bridge and b.service is service:
  b.failures.append(dict(root=0,flow=capture.expected_flow,generation=capture.generation,ordinal=0,
   error='incoming rebase observation: '+str(error),motion_issued=False,arrival_verified=False));b.failures=b.failures[-32:]

def capture_incoming(owner,e,*,strict=False,family=None):
 b=getattr(e,ATTR,None)
 if type(b)is not Bridge or b.owner is not owner or not b.rows:return None
 try:return b.service.capture_incoming(family=family)
 except(ValueError,OSError)as error:
  if strict:raise
  b.failures.append(dict(root=0,flow=0,generation=e.generation,ordinal=0,error='incoming capture: '+str(error),motion_issued=False,arrival_verified=False));b.failures=b.failures[-32:]
  return None

def committed_incoming(capture,plan,original_npc_quote,*,strict=False):
 if capture is None:return None
 if type(capture)is not motion.IncomingStart:raise motion.MotionRejected('Actual pending-motion incoming capture required')
 try:return capture.service.committed_incoming(capture,plan,original_npc_quote)
 except(ValueError,OSError)as error:
  if strict:raise
  _incoming_failure(capture,error);return None

def discard_incoming(capture):
 if type(capture)is motion.IncomingStart:return capture.service.discard_incoming(capture)
 return False
