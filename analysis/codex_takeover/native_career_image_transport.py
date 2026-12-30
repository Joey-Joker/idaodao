"""Exact original image outbox history;late queued frames never fall through.

Only packets remembered after their real original Store install are owned.
ACKed/retired/oldscene frames are consumed without a second socket write.
"""
from dataclasses import dataclass
import hashlib
_SEAL=object();ATTR='_career_image_retired_owners'
@dataclass(frozen=True)
class Frame:
 seal:object;owner:object;packet:bytes;token:str;sha256:str
def remember(owner,packet,token):
 from native_career_image_owner import ImageOwner
 if type(owner)is not ImageOwner or type(packet)is not bytes or type(token)is not str:raise ValueError('Actual image original outbox frame required')
 branch=(owner.e.state or{}).get('career_image_owner',{});out=branch.get('outbox')
 if not out or out['token']!=token or out['packet']!=packet.hex()or owner.owner.store.state is not owner._last_image_store:raise ValueError('Only actual Store-installed image outbox may enter transport history')
 owner._image_transport_history[packet]=Frame(_SEAL,owner,packet,token,hashlib.sha256(packet).hexdigest())
 # Existing original socket loop drains each bounded response batch before
 # handling newC2S;1024 sealed original frames cover that in-flight boundary.
 while len(owner._image_transport_history)>1024:owner._image_transport_history.pop(next(iter(owner._image_transport_history)))
def retire(c):
 owner=getattr(c,'career_image_owner',None)
 if owner is None:return
 rows=getattr(c,ATTR,None)
 if rows is None:rows=[];setattr(c,ATTR,rows)
 if not any(x is owner for x in rows):rows.append(owner)
 if len(rows)>32:del rows[:-32]
def send_owned_response(c,connection,packet):
 current=getattr(c,'career_image_owner',None);owners=([current]if current is not None else[])+list(getattr(c,ATTR,()))
 for owner in owners:
  record=getattr(owner,'_image_transport_history',{}).get(packet)
  if record is None:continue
  if type(record)is not Frame or record.seal is not _SEAL or record.owner is not owner or record.packet!=packet or record.sha256!=hashlib.sha256(packet).hexdigest():raise ValueError('Sealed image transport history changed')
  # A known old frame remains handled even after ACK/profile/scene reset.
  # It must never reach LocalServer's ordinary fallback sendall.
  if owner is not current:return True
  try:
   owner._live();out=(owner.e.state or{}).get('career_image_owner',{}).get('outbox')
   if not out or out['token']!=record.token or out['packet']!=packet.hex()or owner.owner.clock()>=out['until']:return True
  except ValueError:return True
  owner.send_packet(connection,packet);return True
 return False
