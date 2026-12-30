"""Source-qualified old-profile release at the existing lifecycle boundary.

No new Store,spawn,transport ACK or D47 is fabricated. The accepted original
scene+session proof survives a same-scene Knack/stat profile refresh;only the
old owned entity/native presence lease is released. Real30s rest and180s ICD
remain. The next ordinary runtime.ensure binds the new profile as absent.
"""
from dataclasses import dataclass
import copy,hashlib
from native_career_state_patch import _freeze
from native_career_mechanic_state import profile_fingerprint
from native_career_sister_owner import SisterOwner,NAMESPACE

_SEAL=object()
def _hash(v):return hashlib.sha256(repr(_freeze(v)).encode()).hexdigest()
@dataclass(frozen=True)
class Change:
 seal:object;service:object;runtime:object;controller:object;old_profile:str;new_profile:str;new_career:int
 scope:tuple;scene:tuple;before_namespace:object;store:object;signature:str

def _signature(q):return _hash(dict(service=id(q.service),runtime=id(q.runtime),controller=id(q.controller),
 old=q.old_profile,new=q.new_profile,career=q.new_career,scope=q.scope,scene=q.scene,ns=q.before_namespace,store=id(q.store)))

def _boundary(e,s,r,new_profile):
 c=s.owner.c;r._thread()
 bootstrap=(e.scope is None and(e.state is None or NAMESPACE not in e.state)
  and not s.ledger()['entity']and not s.ledger()['pending'])
 if(s.e is not e or r.service is not s or c.sister_owner is not s or r.c is not c
  or c.active[0].entry_skills is not e or s.owner.mall.actor!=e.actor or c.role.get('actor_id')!=e.actor
  or c.role.get('career')!=11 or c.session_nonce!=s.nonce or r.connection is not s._connection or s.connection is not s._connection
  or c.scene_ready is not True or c.npcs.scene!=s.scope[2]
  or r.scene!=(e.actor,id(e),s.scope[1],s.scope[2])or e.scope!=s.scope and not bootstrap
  or s.initial_profile!=profile_fingerprint(e.profile)
  or c.profile is not e.profile and c.profile is not new_profile):raise ValueError('Actual old/new sister profile scene/session boundary required')
 if not s.owner.active():raise ValueError('Actual original sister profile combat owner unavailable')
 ins=s.owner.store.state.travel.get('instance')
 if(s.scope[3]and(not ins or(ins['id'],ins['map_id'])!=(s.scope[3],s.scope[1]))
  or not s.scope[3]and(ins or(s.owner.map_id,s.owner.scene)!=(s.scope[1],s.scope[2]))):raise ValueError('Original profile release scope changed')

def prepare(e,new_profile):
 if e.profile['id']!=11 or profile_fingerprint(e.profile)==profile_fingerprint(new_profile):return None
 owner=getattr(e,'_career_cast_owner',None)or getattr(e,'_career_tick_owner',None)
 c=getattr(owner,'c',None);r=getattr(c,'sister_runtime',None);s=getattr(r,'service',None)
 if s is None:return None
 if type(s)is not SisterOwner:raise ValueError('Actual old SisterOwner required for profile release')
 _boundary(e,s,r,new_profile)
 q=Change(_SEAL,s,r,e,profile_fingerprint(e.profile),profile_fingerprint(new_profile),new_profile['id'],s.scope,r.scene,
  copy.deepcopy((e.state or{}).get(NAMESPACE)),s.owner.store.state,'')
 return Change(**dict(vars(q),signature=_signature(q)))

def installed(q,new_profile):
 """After generic revoke(),before Entry assigns new_profile;transient only."""
 if q is None:return[]
 if type(q)is not Change or q.seal is not _SEAL or q.signature!=_signature(q):raise ValueError('Sealed source-qualified sister profile release required')
 e=q.controller;s=q.service;r=q.runtime;_boundary(e,s,r,new_profile)
 if(profile_fingerprint(new_profile)!=q.new_profile or s.owner.store.state is not q.store
  or _freeze((e.state or{}).get(NAMESPACE))!=_freeze(q.before_namespace)):raise ValueError('Original profile release proposal changed')
 state=copy.deepcopy(e.state);row=s.ledger(state);packets=[]
 bootstrap=q.before_namespace is None and(e.state is None or NAMESPACE not in e.state)and not row['entity']and not row['pending']
 if not bootstrap:
  old_pending=copy.deepcopy(row.get('pending'))
  packets=list(s._exit(row,'profile:'+q.new_profile,'profile_changed'))
  if not packets and old_pending and old_pending.get('kind')=='remove':packets.extend(bytes.fromhex(v)for v in old_pending['packets'])
 if state is not None:s._remove_presence_buff(state,packets)
 # Native leave will use the original lifecycle cleanup sender. No ACK is
 # asserted,and no old-profile outbox survives to pretend entity presence.
 row['pending']=None;row.pop('follow_outbox',None);row.pop('follow_motion',None)
 row['scene_released_source']='same accepted original D47/session;old sister released by profile lifecycle'
 if not bootstrap:state[NAMESPACE]=row
 if q.new_career==11:
  ns=(state or{}).get('career_semantics',{}).get('11',{})
  if ns:
   counters=ns.setdefault('counters',{})
   if row['ready_at']>s.owner.clock():counters['sister_ready_at']=max(counters.get('sister_ready_at',0),row['ready_at'])
 from native_xueyi_autonomous_image import retire_profile
 feedback=retire_profile(q,state)
 e.state=state
 if q.new_career==11 and state is not None:e._career_retained_namespace=copy.deepcopy(state.get('career_semantics',{}))
 from native_career_sister_transport import retire,register_profile_release
 retire(r);register_profile_release(q,packets)
 r.service=None;r.receipts.clear();s.jobs.clear();s.sent.clear()
 if getattr(s,'_follow_driver',None)is not None:s._follow_driver.revoke()
 s.owner.c.sister_owner=None;e._career_sister_requests={}
 # Keep r.scene,the actual pre-existing accepted D47 proof. The next ensure
 # reads new profile/role/current native ground and creates only absent facts.
 return packets+feedback
