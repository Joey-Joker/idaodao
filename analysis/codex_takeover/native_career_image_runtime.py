"""Yihua image hooks for the existing Cast/Phase/tick/transport owners.

No Store writer/timer/socket listener. The server uses send_packet IN PLACE
OF its original one sendall;promotion is a proposal for its next transaction.
"""
import copy
from native_career_image_owner import ImageOwner,Prepared,POLICY,NS
ATTR='career_image_owner'

def attach(owner,e,connection,context,*,local_mapping_policy):
 old=getattr(owner.c,ATTR,None)
 if old is not None:
  if type(old)is not ImageOwner or old.owner is not owner or old.e is not e or old.connection is not connection or old.scope!=tuple(context['scope']):raise ValueError('Image owner must reset on actual owner/connection/scene change')
  old._live();return old
 value=ImageOwner(owner,e,connection,context,local_mapping_policy=local_mapping_policy);setattr(owner.c,ATTR,value);return value
def get(owner,e):
 value=getattr(owner.c,ATTR,None)
 if value is None:return None
 if type(value)is not ImageOwner or value.owner is not owner or value.e is not e:raise ValueError('Actual image runtime binding changed')
 value._live();return value
def prepare(owner,e,source):
 value=get(owner,e)
 return value.prepare_source(source)if value is not None and source is not None else None
def next_prepare(owner,e,*,state=None,store_draft=None):
 value=get(owner,e)
 if value is None:return None
 out=(e.state or{}).get(NS,{}).get('outbox')
 if out:
  receipt=next((r for r in value._sent.values()if r.token==out['token']),None)
  if receipt is not None and owner.clock()<out['until']:
   try:return value.prepare_transport(receipt,state=state,store_draft=store_draft)
   except ValueError:
    # A replaced/dead subject cannot become exists;the normal lifecycle poll
    # prepares actual removal instead. No successful transport is fabricated.
    pass
 return value.prepare_poll(state=state,store_draft=store_draft)
def validate_store_draft(p,draft):return p.owner.validate_store_draft(p,draft)if p is not None else True
def with_store_draft(p,draft):return p.owner.with_store_draft(p,draft)if p is not None else None
def merge_state(p,state):return p.owner.merge_state(p,state)if p is not None else copy.deepcopy(state)
def installed(owner,e,p):
 if p is None:return dict(packets=(),handled_actions=(),unexecuted_deferred=())
 if type(p)is not Prepared or p.owner is not get(owner,e):raise ValueError('Actual image prepared owner changed')
 result=p.owner.install_after_store(p,committed_store=owner.store.state)
 owner.emit('career_image_lifecycle_committed',operation=p.event,source_event=p.token,
     handled=list(p.handled_actions),unexecuted=list(p.unexecuted_deferred),policy=POLICY,
     arrival_verified=False,enemy_avatar_copied=False)
 return result
def augment(owner,e,context,*,purpose=None):
 value=get(owner,e)
 return value.augment(context,purpose=purpose)if value is not None else copy.deepcopy(context)
def owns_packet(owner,e,packet):
 value=get(owner,e);return bool(value is not None and value.owns_packet(packet))
def send_packet(owner,e,connection,packet):
 value=get(owner,e)
 if value is None:raise ValueError('No actual image transport owner')
 return value.send_packet(connection,packet)
