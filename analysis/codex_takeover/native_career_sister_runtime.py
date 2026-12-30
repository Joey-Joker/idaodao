"""Original session/poll/sendall adaptation for SisterOwner;no own writer.

The caller joins prepare_poll/prepare_actions into its existing one Store,
then calls installed. poll returns only already committed outbox bytes.
No background thread,timer,automatic input or independent save transaction.
"""
import copy,threading
from native_career_sister_owner import SisterOwner,NAMESPACE


class SisterRuntime:
 def __init__(self,coordinator,connection,emit):
  if not callable(getattr(connection,'sendall',None)):raise ValueError('Actual session connection required')
  self.c=coordinator;self.connection=connection;self.emit=emit;self.thread=threading.get_ident();self.service=None
  self.scene=None;self.closed=False;self.receipts={}
 def _thread(self):
  if self.closed or threading.get_ident()!=self.thread:raise ValueError('Original sister socket thread required')
 def enabled(self):
  c=self.c
  return bool(not self.closed and c.role and c.role.get('career')==11 and len(c.active)>2
   and c.profile.get('_description_semantics_enabled')is True and c.active[0].entry_skills.profile is c.profile)
 def _snapshot(self):
  c=self.c;e=c.active[0].entry_skills
  w=getattr(c,'world_mobs',None)
  if w is not None and w.active():
   from native_entry_world import snapshot
   return w,e,snapshot(w,dict(spell=0,flow=0,target=0,observe_only=True))
  owner=getattr(c,'dungeon',None)
  if owner is None or not owner.active():raise ValueError('Actual sister public/private combat owner unavailable')
  from native_entry_runtime import _snapshot
  return owner,e,_snapshot(owner,dict(spell=0,flow=0,target=0,observe_only=True))
 def scene_loaded(self,map_id):
  """Only call from actual accepted D47 after WorldNpcs sets its scene UUID."""
  self._thread();c=self.c
  if not c.scene_ready or not c.npcs or c.npcs.map_id!=map_id:raise ValueError('Actual loaded sister map required')
  token=(c.role['actor_id'],id(c.active[0].entry_skills),map_id,c.npcs.scene)
  if self.scene==token:return
  from native_career_sister_transport import retire
  retire(self)
  self.service=None;self.receipts.clear();self.scene=token
  # Accepted D47 can precede the first actual native ground sample. Bind on
  # the next existing poll/request once that sample is available.
 def ensure(self):
  self._thread()
  if not self.enabled()or not self.scene:return None
  owner,e,c=self._snapshot()
  if(self.scene[0],self.scene[1],self.scene[2],self.scene[3])!=(e.actor,id(e),c['scope'][1],c['scope'][2]):raise ValueError('Sister scope changed without accepted D47')
  if self.service is None:
   old=(e.state or{}).get(NAMESPACE)
   if old and tuple(old.get('scope',()))!=tuple(c['scope']):raise ValueError('Old sister namespace needs owning lifecycle reset before new scene')
   self.service=SisterOwner(owner,e,self.connection,c,old_scene_released=True)
   self.c.sister_owner=self.service
  elif self.service.owner is not owner:raise ValueError('Sister combat owner changed without scene release')
  return self.service
 def prepare_poll(self):
  """Detached only;existing Entry/tick owner must join its one Store."""
  service=self.ensure()
  if service is None:return None
  from native_career_action_read import active
  action=active(service.owner)
  for key,receipt in list(self.receipts.items()):
   pending=service.ledger()['pending']
   if not pending or pending['token']!=receipt.pending:
    if action is None:self.receipts.pop(key,None)
    continue
   return service.prepare_transport(receipt)
  if service.owner.store.state.powers[0][0]<=0:return service.prepare_remove('owner-dead:'+str(service.owner.clock()),'owner_dead')
  expiry=service.prepare_expiry('poll-expiry:'+str(service.owner.clock()))
  if expiry is not None:return expiry
  from native_career_sister_follow import driver
  return driver(service).prepare()
 def installed(self,proposal,*,committed_store,action=None):
  self._thread()
  if self.service is None or proposal.service is not self.service:raise ValueError('Actual prepared sister service required')
  result=self.service.install_after_store(proposal,committed_store=committed_store,action=action)
  if proposal.receipt:self.receipts.pop(proposal.receipt.write_id,None)
  follow=getattr(self.service,'_follow_driver',None)
  if follow is not None:follow.installed(proposal)
  return result
 def poll(self):
  try:
   service=self.ensure()
   if service is None:return[]
   follow=getattr(service,'_follow_driver',None)
   return list(service.pending_outbox())+([]if follow is None else list(follow.outbox()))
  except(ValueError,OSError)as error:
   self.emit('career_sister_binding_pending',reason=str(error),native_success_claimed=False)
   return[]
 def send_owned_response(self,connection,packet):
  self._thread()
  if connection is not self.connection:raise ValueError('Foreign sister transport connection')
  service=self.service
  if self.enabled()and service is not None:
   if not self.c.scene_ready or self.c.npcs.scene!=service.scope[2]:return False
   follow=getattr(service,'_follow_driver',None)
   if follow is not None and follow.send_if_owned(connection,packet):return True
  if not self.enabled()or service is None or packet not in service.pending_outbox():return False
  receipt=service.send_packet(connection,packet);self.receipts[receipt.write_id]=receipt;return True
 def augment(self,context,**kw):
  service=self.ensure();return service.augment(context,**kw)if service else copy.deepcopy(context)
 def invalidate(self,reason):
  """Caller must first prepare/remove in old scope or use real D47 release."""
  self._thread();service=self.service
  if service is not None and(service.ledger()['entity']or service.ledger()['pending']):
   raise ValueError('Sister lifecycle must release actual entity before invalidating '+str(reason))
  self.service=None;self.receipts.clear();self.scene=None
  if getattr(self.c,'sister_owner',None)is service:self.c.sister_owner=None
 def close(self):
  # Socket close releases this client's entire world;never save a phantom
  # alive sister for another connection or manufacture a final native ACK.
  if self.closed:return
  self._thread()
  from native_career_sister_transport import retire
  retire(self)
  self.service=None;self.receipts.clear();self.closed=True;self.connection=None


def augment(owner,e,context,**kw):
 runtime=getattr(owner.c,'sister_runtime',None)
 if runtime is None:return context
 if type(runtime)is not SisterRuntime:raise ValueError('Original session SisterRuntime required')
 service=runtime.ensure()
 if service is None:return context
 if service.owner is not owner or service.e is not e:raise ValueError('Actual sister owner binding mismatch')
 return service.augment(context,**kw)


def prepare_actions(owner,e,batch,state,context,store_draft,*,ground=None):
 runtime=getattr(owner.c,'sister_runtime',None)
 if runtime is None:return None
 if type(runtime)is not SisterRuntime:raise ValueError('Original session SisterRuntime required')
 service=runtime.ensure()
 if service is None:return None
 if service.owner is not owner or service.e is not e:raise ValueError('Sister original transaction owner changed')
 return service.prepare_actions(batch,context,state,ground=ground,store_draft=store_draft)
