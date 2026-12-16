"""Actual phase/Incoming target-motion ground queue; no extra Store writer.

Pending caches geometry ONLY. Poll returns original phase raw or an opaque
incoming retry marker,never executes old effects/HP. Caller must freshly
re-quote its original event and bind the FINAL sealed ActionOwner. Actual
ActionOwner Store receipt is sole;movement adds only transient dedup.
"""
from dataclasses import dataclass
import copy,hashlib
import native_career_target_motion as motion
import native_career_action_owner as action_owner
from native_career_motion_owner import authorize_phase

_SEAL=object();ATTR='_career_target_motion_bridges'
@dataclass(frozen=True)
class Pending:
 seal:object;bridge:object;key:tuple;raw:object;phase:object;event_id:str;job:object;source:object
 def __deepcopy__(self,memo):return self
@dataclass(frozen=True)
class Prepared:
 seal:object;bridge:object;key:tuple;raw:object;phase:object;event_id:str;proposal:object;source:object;action:object
 @property
 def state(self):return self.proposal.state
 @property
 def after_store_state(self):return self.proposal.after_store_state
 def __deepcopy__(self,memo):return self

@dataclass(frozen=True)
class Unexecuted:
 seal:object;bridge:object;raw:object;phase:object;event_id:str;actions:tuple;reason:str
 @property
 def packets(self):return ()
 @property
 def unexecuted_deferred(self):return tuple(dict(a,executed=False,reason=self.reason,target_motion_unexecuted=True)for a in self.actions)
 def __deepcopy__(self,memo):return self

def _authorize(owner,e,raw,phase,context):
 if phase.get('kind')!='dedicated':return authorize_phase(owner,e,raw,phase,context)
 original=phase.get('dedicated_source')
 if(type(original)is not dict or original.get('packet')!=raw
    or phase.get('generation')!=e.generation):raise ValueError('Original dedicated target-motion source required')
 from native_career_dedicated_bridge import prepare_phase
 current=prepare_phase(owner,e,original['key'],original['cast'],raw,original['context'])
 if current is None or current.issued['skill']!=phase['skill']:raise ValueError('Dedicated target-motion source revoked')
 return True

def _current(owner,e,p):
 try:
  if p.phase.get('kind')=='dedicated':
   _authorize(owner,e,p.raw,p.phase,p.source.phase.facts);return True
  return e.authorize(p.raw)is p.phase and not p.phase.get('done')
 except(ValueError,KeyError):return False

def _source(owner,e,source,context,raw,phase):
 from native_career_phase_bridge import Commit as PhaseCommit,_SEAL as PHASE_SEAL
 from native_career_incoming import Transition,_SEAL as INCOMING_SEAL,_fingerprint
 if type(source)is PhaseCommit:
  p=source.phase
  if source.seal is not PHASE_SEAL or p.owner is not owner or p.controller is not e or p.issued is not phase or raw is None:raise ValueError('Actual current sealed phase quote required')
  _authorize(owner,e,raw,phase,context)
  action=source.action;event_id=p.facts['event_id']
  actions=p.builder.finish().actions if any(motion._operation(a) is not None for a in p.builder.actions)else ()
 elif type(source)is Transition:
  ctl=source.controller
  if source.seal is not INCOMING_SEAL or ctl.owner is not owner or ctl.entry is not e or source.payload_sha256!=_fingerprint(source)or raw is not None or phase is not None:raise ValueError('Actual sealed Incoming quote required;no fabricated phase')
  powers={i:(v,m)for i,v,m in source.before_powers};ctl.validate(source,powers)
  action=source.effects;actions=source.batch.actions;event_id=source.event_id
 elif type(source)is action_owner.ActionsProposal:
  # Explicitly allowed for the real tick/effect owner. It has no invented15F.
  if raw is not None or phase is not None:raise ValueError('Raw ActionOwner effect cannot claim an Entry phase')
  action=source;actions=context.get('target_motion_actions');event_id=context.get('event_id')
  if type(actions)not in(list,tuple):raise ValueError('Explicit actual same-event effect actions required')
 else:raise ValueError('Real phase Commit,Incoming Transition or ActionsProposal required')
 if type(action)is not action_owner.ActionsProposal or action.owner is not owner or action.controller is not e:raise ValueError('Actual sealed final ActionOwner required')
 action_owner.validate(action,cooldowns=owner.cooldowns)
 if type(event_id)is not str or not event_id or len(event_id)>256:raise ValueError('Actual bounded target-motion source event required')
 if tuple(context.get('scope',()))!=action.scope:raise ValueError('Final quote target-motion scope differs')
 from native_career_image_damage import filter_actions as filter_image_actions
 actions,_=filter_image_actions(owner,e,context,actions)
 selected=[copy.deepcopy(a)for a in actions if type(a)is dict and motion._operation(a)is not None]
 return action,selected,event_id

class Bridge:
 def __init__(self,owner,e):self.owner=owner;self.e=e;self.service=motion.TargetMotionOwner(owner,e);self.rows={};self.failures=[]
 def key(self,raw,phase,context,event):
  return(tuple(context['scope']),'phase',phase['root'],phase['flow'],phase['generation'],phase['ordinal'],hashlib.sha256(raw).hexdigest())if raw is not None else(tuple(context['scope']),'effect',event,context.get('flow'),self.e.generation)
 def _begin(self,source,context,action,actions,event,key,*,raw=None,phase=None,state=None,store_draft=None,world_draft=None):
  if not actions:
   old=self.rows.pop(key,None)
   if old:self.service.discard(old['pending'].job)
   return None
  ctx=copy.deepcopy(context)
  # Real area phases may have several deferred pulls and one selectedtarget.
  # Bind each to the SEALED prequote world snapshot,not a template/nearestNPC.
  from native_career_phase_bridge import Commit as PhaseCommit
  if type(source)is PhaseCommit and action.before_world is not None:
   generations=dict(ctx.get('target_generation_map',{}))
   for request in actions:
    actor=request.get('target');node=action.before_world['mobs'].get(actor)if type(actor)is int else None
    if node is not None:
     if actor in generations and generations[actor]!=node['generation']:raise ValueError('Primary area target generation contradicts sealed original world')
     generations[actor]=node['generation']
   ctx['target_generation_map']=generations
  auth=motion.authorize_effect(self.owner,self.e,action,actions,ctx)
  ctx['store_draft']=copy.deepcopy(action.after_store_state if store_draft is None else store_draft)
  if world_draft is not None:ctx['world_draft']=copy.deepcopy(world_draft)
  elif action.after_world_state is not None:ctx['world_draft']=copy.deepcopy(action.after_world_state)
  state=action.state if state is None else state;old=self.rows.get(key)
  if old is None:
   job=self.service.begin(auth,actions,state,ctx,registry=action.registry,receipt_owner='actual_action_owner')
  else:
   # No old full proposal is installed. Every re-entry already validated the
   # fresh entire original effect/HP/RNG quote and its new ActionOwner token.
   job=self.service.rebind(old['pending'].job,auth,actions,state,ctx,registry=action.registry)
  pending=Pending(_SEAL,self,key,raw,phase,event,job,source)
  # A fresh quote can need a ground reply the preceding quote did not wait for.
  row=dict(pending=pending,prepared=None,notified=False);self.rows[key]=row
  proposal=self.service.poll_prepare(job)
  if proposal is None:return pending
  p=Prepared(_SEAL,self,key,raw,phase,event,proposal,source,action);row['prepared']=p;return p
 def _decline(self,key,raw,phase,event,actions,reason):
  old=self.rows.pop(key,None)
  if old:self.service.discard(old['pending'].job)
  self.failures.append(dict(event=event,error=reason,motion_issued=False,target_motion_unexecuted=True));self.failures=self.failures[-32:]
  return Unexecuted(_SEAL,self,raw,phase,event,tuple(copy.deepcopy(actions)),str(reason))
 def begin(self,source,context,*,raw=None,phase=None,state=None,store_draft=None,world_draft=None):
  # Source authorization failures are NEVER downgraded to an allowed damage.
  action,selected,event=_source(self.owner,self.e,source,context,raw,phase);key=self.key(raw,phase,context,event)
  old=self.rows.get(key)
  terrain=getattr(self.owner,'terrain',None)
  if selected and(not callable(getattr(terrain,'request',None))or not callable(getattr(terrain,'take',None))):return self._decline(key,raw,phase,event,selected,'Original target terrain request/take owner unavailable')
  if old and old.get('failure'):return self._decline(key,raw,phase,event,selected,old['failure'])
  try:return self._begin(source,context,action,selected,event,key,
      raw=raw,phase=phase,state=state,store_draft=store_draft,world_draft=world_draft)
  except(ValueError,OSError)as error:
   # Only motion preparation failed. Recheck the REAL complete original quote
   # so stale HP/Store/namespace cannot borrow this graceful fallback.
   _source(self.owner,self.e,source,context,raw,phase)
   return self._decline(key,raw,phase,event,selected,str(error))
 def validate(self,p):
  if type(p)is not Prepared or p.seal is not _SEAL or p.bridge is not self or self.rows.get(p.key,{}).get('prepared')is not p:raise ValueError('Actual registered final target-motion quote required')
  if p.phase is not None:
   if not _current(self.owner,self.e,p):raise ValueError('Original target-motion issued phase revoked')
  action_owner.validate(p.action,cooldowns=self.owner.cooldowns);self.service.validate(p.proposal);return True
 def poll_ready_one(self,key,*,effects=False,notify=True):
  row=self.rows.get(key)
  if row is None:return []
  p=row['pending']
  if(row['prepared']is not None or row['notified']or(p.raw is None)is not effects):return []
  if p.phase is not None and not _current(self.owner,self.e,p):
   self.service.discard(p.job);self.rows.pop(key,None);return []
  try:
   if not self.service.geometry_poll(p.job):return []
  except(ValueError,OSError)as error:
   # Retry the same original event through a fresh full quote.
   row['failure']=str(error)
  if notify:row['notified']=True
  return [p if effects else p.raw]
 def poll_ready(self,*,effects=False):
  return [packet for key in tuple(self.rows)for packet in self.poll_ready_one(key,effects=effects)]
 def cancel(self):
  self.rows.clear();return self.service.on_new_cast()

def _get(owner,e):
 rows=getattr(e,ATTR,None)
 if rows is None:rows={};setattr(e,ATTR,rows)
 old=rows.get(id(owner))
 if old is None:old=Bridge(owner,e);rows[id(owner)]=old
 if type(old)is not Bridge or old.owner is not owner or old.e is not e:raise ValueError('Actual target-motion bridge runtime mismatch')
 return old

def begin_or_ready(owner,e,source,context,*,packet=None,phase=None,state=None,store_draft=None,world_draft=None):
 from native_tianxiang_current_source import show_finishing
 if phase is not None and packet is not None and show_finishing(e,packet,phase,context):return None
 return _get(owner,e).begin(source,context,raw=packet,phase=phase,state=state,store_draft=store_draft,world_draft=world_draft)
def poll(e):return [raw for b in getattr(e,ATTR,{}).values()for raw in b.poll_ready()]
def poll_effects(e):return [marker for b in getattr(e,ATTR,{}).values()for marker in b.poll_ready(effects=True)]
def errors(e):return [copy.deepcopy(x)for b in getattr(e,ATTR,{}).values()for x in b.failures]
def validate(p):
 if type(p)is not Prepared or p.seal is not _SEAL:raise ValueError('Sealed final target-motion bridge required')
 return p.bridge.validate(p)
def merge_state(p,current):validate(p);return p.bridge.service.merge_state(p.proposal,current)
def validate_store_draft(p,draft):validate(p);return p.bridge.service.validate_store_draft(p.proposal,draft)
def merge_store_draft(p,draft):
 # actual_action_owner mode adds no new casts list:the FINAL source Store is
 # already sole durable receipt owner. This never installs old cached HP.
 validate_store_draft(p,draft);return copy.deepcopy(draft)
def release_shared(p):
 if type(p)is not Prepared:return None
 validate(p)
 proposal=p.proposal
 path,=proposal.paths
 if type(path.target)is not motion.SharedNpcTarget:raise ValueError('Shared NPC motion requires its reserved target')
 result=dict(actor=path.target.actor,generation=path.target.generation,expected_hp=path.expected_hp,
  physical=path.physical_path,wire=path.wire_path,duration=path.duration,direction=path.direction,
  action=copy.deepcopy(path.action),reason=path.reason,packets=proposal.packets,source_event=p.event_id)
 p.bridge.service.discard(proposal.job);p.bridge.rows.pop(p.key)
 return result

def cancel_effect(e,owner,event):
 b=getattr(e,ATTR,{}).get(id(owner))
 if b is None:return
 for key,row in list(b.rows.items()):
  pending=row['pending']
  if pending.raw is None and pending.event_id==event:
   b.service.discard(pending.job);b.rows.pop(key)

def install(p,*,committed_store):
 if type(p)is not Prepared or p.seal is not _SEAL or p.bridge.rows.get(p.key,{}).get('prepared')is not p:raise ValueError('Registered target-motion proposal required')
 current=(p.phase is None or(_current(p.bridge.owner,p.bridge.e,p)if p.phase.get('kind')=='dedicated'
          else p.bridge.e.authorize(p.raw)is p.phase))
 if not current:
  p.bridge.service.discard(p.proposal.job);p.bridge.rows.pop(p.key,None)
  return dict(packets=(),cancelled=True,reason='Original phase revoked after Store',arrival_verified=False)
 result=p.bridge.service.install_after_store(p.proposal,committed_store=committed_store)
 p.bridge.rows.pop(p.key,None);return result

def cancel(e,*,owner=None):return tuple(packet for b in getattr(e,ATTR,{}).values()if owner is None or b.owner is owner for packet in b.cancel())
def tick(e,*,owner=None):return tuple(packet for b in getattr(e,ATTR,{}).values()if owner is None or b.owner is owner for packet in b.service.poll())
def blocks_ai(e,owner,actor):
 b=getattr(e,ATTR,{}).get(id(owner));return bool(b and b.service.blocks_ai(actor))
