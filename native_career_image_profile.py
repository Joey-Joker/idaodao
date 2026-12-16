"""Post-original-Store profile replacement revokes old images in same scope.

No writer/timer. Old original raw0 frames have a scoped,source-qualified
outbox;already queued oldspawn/removal frames are consumed without fallback.
"""
from dataclasses import dataclass
import copy,hashlib,json
from native_puppet_protocol import PuppetState,build_puppet_sync
from native_career_image_owner import ImageOwner,NS
from native_career_image_transport import retire
_SEAL=object();ATTR='_career_image_profile_cleanup'
@dataclass(frozen=True)
class Cleanup:
 seal:object;owner:object;controller:object;connection:object;scope:tuple;nonce:str;gender:int;packet:bytes;token:str;store_identity:object
def _same(row):
 b=row.owner;c=b.owner.c;e=row.controller;role=getattr(c,'role',{})
 raw=bytes.fromhex(role.get('model',''));gender=int.from_bytes(raw[:4],'big')if len(raw)>=4 else None
 if(c.active[0].entry_skills is not e or e.actor!=row.scope[0]or role.get('actor_id')!=e.actor or role.get('career')!=9 or gender!=row.gender
    or getattr(c,'session_nonce',None)!=row.nonce or getattr(c,'connection',None)is not row.connection):return False
 if not c.scene_ready:return False
 if c.npcs.scene!=row.scope[2]:return False
 ins=b.owner.store.state.travel.get('instance');mid=ins['map_id']if ins else((b.owner.store.state.travel.get('location')or{}).get('map_id')or getattr(b.owner,'map_id',None)or getattr(c.npcs,'map_id',None))
 return(row.scope[1],row.scope[3])==(mid,ins['id']if ins else 0)
def rebind_identical(e,new_profile):
 """A no-op dict replacement preserves exact semantic source/transport.

 Called only when profile fingerprints are equal,before e.profile=p. This
 changes the object-binding address,not a skill grant/lease/ready fact.
 """
 c=getattr(getattr(e,'_career_cast_owner',None),'c',None)or getattr(getattr(e,'_career_tick_owner',None),'c',None)
 owner=getattr(c,'career_image_owner',None)if c is not None else None
 if type(owner)is not ImageOwner or owner.e is not e:return False
 from native_career_mechanic_state import profile_fingerprint
 if profile_fingerprint(e.profile)!=profile_fingerprint(new_profile):raise ValueError('Semantic profile changes require actual image retirement')
 if id(e.profile)!=owner._binding[1]or new_profile is not getattr(c,'profile',None):raise ValueError('Original unchanged profile binding required')
 row=Cleanup(_SEAL,owner,e,owner.connection,owner.scope,owner.nonce,owner.gender,b'','unchanged',owner.owner.store.state)
 if not _same(row):return False
 owner._binding=(id(c),id(new_profile),e.actor,owner.gender,owner.nonce);return True
def after_profile_store(e,new_profile,*,committed_store):
 """Call from real update_profile BEFORE its own oldstate reset/replacement.

 The resource/profile caller already committed its original transaction.
 No mere True/success flag or invented Store instance is accepted.
 """
 b=getattr(getattr(e,'_career_cast_owner',None),'c',None)
 if b is None:b=getattr(getattr(e,'_career_tick_owner',None),'c',None)
 c=b
 if c is None:return()
 owner=getattr(c,'career_image_owner',None)
 if type(owner)is not ImageOwner or owner.e is not e:return()
 if committed_store is not owner.owner.store.state:raise ValueError('Actual original committed profile Store required')
 if new_profile is not getattr(c,'profile',None)and new_profile is not e.profile:raise ValueError('Actual selected profile replacement required')
 # Last installed immutable snapshot survives legitimate Entry.reset before
 # the actual fusion profile update. It never grants exists to a new owner.
 blob=owner._last_image_blob
 if blob is not None and(type(blob)is not str or hashlib.sha256(blob.encode()).hexdigest()!=owner._last_image_blob_sha):raise ValueError('Original installed image snapshot changed')
 snapshot=json.loads(blob)if type(blob)is str else{}
 from native_career_mechanic_state import profile_fingerprint
 if(snapshot.get('entities')and profile_fingerprint(new_profile)!=owner._last_image_profile_sha
    and committed_store is owner._last_image_store):raise ValueError('Changed profile requires its original successful Store before image cleanup')
 if snapshot and(tuple(snapshot.get('scope',()))!=owner.scope or snapshot.get('nonce')!=owner.nonce):raise ValueError('Original image cleanup snapshot source changed')
 states=[]
 for entity in snapshot.get('entities',{}).values():
  if entity.get('wire')and entity.get('phase')!='missing':
   states.append(PuppetState(entity['actor'],e.actor,entity['config'],0,int(entity['purpose']=='jieyu'),entity['index'],*entity['wire']))
 packet=build_puppet_sync(e.actor,states)if states else b''
 token='profile-image-cleanup:'+hashlib.sha256((owner.nonce+repr(owner.scope)+(blob or'')).encode()).hexdigest()
 row=Cleanup(_SEAL,owner,e,owner.connection,owner.scope,owner.nonce,owner.gender,packet,token,committed_store)
 # Retain only exact oldframe history to suppress already-queued transport.
 retire(c);c.career_image_owner=None
 if e.state is not None:e.state=copy.deepcopy(e.state);e.state.pop(NS,None)
 owner._jobs.clear();owner._queries.clear();owner._answers.clear();owner._sent.clear()
 rows=getattr(c,ATTR,None)
 if rows is None:rows={};setattr(c,ATTR,rows)
 if packet:rows[token]=dict(row=row,sent=False)
 while len(rows)>128:
  key=next((k for k,v in rows.items()if v['sent']or not _same(v['row'])),None)
  if key is None:raise ValueError('Bounded profile cleanup queue full;settle original outbox before more profile changes')
  rows.pop(key,None)
 return(row,)if packet else()
def poll_packets(c):
 out=[]
 for item in getattr(c,ATTR,{}).values():
  row=item['row']
  if row.seal is not _SEAL:raise ValueError('Actual source-qualified profile cleanup required')
  if not item['sent']and _same(row):out.append(row.packet)
 return out
def send_owned_response(c,connection,packet):
 for item in getattr(c,ATTR,{}).values():
  row=item['row']
  if row.packet!=packet:continue
  if row.seal is not _SEAL or row.owner.owner.c is not c:raise ValueError('Actual profile image cleanup binding changed')
  if item['sent']or not _same(row):return True # consume oldepoch;never fallback.
  if connection is not row.connection:raise ValueError('Original profile cleanup connection required')
  from native_local_server import wire
  connection.sendall(wire(packet));item['sent']=True;return True
 return False
