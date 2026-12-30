"""Exact installed public-world copy transition,not weaker image lifetime CAS.

The real World owner replaces its entire NPC graph after a hit,including
unhit NPC dicts. Preserve image and pending-ground target identities only
across that sealed,installed ActionOwner transition. A follow target killed
by that transition retires its pending ground through the original cleanup.
No writer,no native packet,no changed image lifetime/pose/nonce/profile.
"""
from dataclasses import dataclass,replace
import copy,hashlib,json
from native_career_mechanic_state import profile_fingerprint
from native_career_image_owner import NS,ImageOwner
from native_career_state_patch import _freeze

_SEAL=object();ATTR='_career_image_world_rebinds'
LIFETIME=('actor','generation','point_id','template_id','map_id','scene','original_definition')

def _hash(v):return hashlib.sha256(repr(_freeze(v)).encode()).hexdigest()
def _ns(state):return copy.deepcopy((state or{}).get(NS,{}))
def _source(owner,e,source):
 import native_career_action_owner as action
 from native_career_phase_bridge import Commit,_SEAL as PHASE_SEAL
 if type(source)is Commit:
  if(source.seal is not PHASE_SEAL or source.phase.owner is not owner or source.phase.controller is not e
   or source.phase.generation!=e.generation or not any(v is source.phase.issued for v in e.issued.values())):
   raise ValueError('Actual installed image-subject phase source required')
  source=source.action
 if(type(source)is not action.ActionsProposal or source.seal is not action._SEAL
  or source.owner is not owner or source.controller is not e or source.registry.private
  or source.payload_sha256!=action._fingerprint(source)
  or source.token not in getattr(e,'_career_action_installed',{})
  or source.generation!=e.generation or source.profile_sha256!=action._profile_stamp(e.profile)):
  raise ValueError('Exact sealed installed public ActionOwner transition required')
 if source.scope!=e.scope:raise ValueError('Image public transition scope changed')
 return source

def _image(owner,e):
 from native_career_image_runtime import get
 b=get(owner,e)
 if b is None:return None
 if type(b)is not ImageOwner:raise ValueError('Original exact image owner required')
 blob=b._last_image_blob
 if blob is None and not b._installed and not _ns(e.state):return None
 if(type(blob)is not str or hashlib.sha256(blob.encode()).hexdigest()!=b._last_image_blob_sha
  or b._last_image_profile_sha!=profile_fingerprint(e.profile)or not b._installed
  or json.loads(blob)!=json.loads(json.dumps(_ns(e.state)))):
  raise ValueError('Image installed namespace proof required for public copy transition')
 return b

@dataclass(frozen=True)
class Binding:
 purpose:str;actor:int;generation:int;old:object;new:object;entry:object;entry_lifetime:tuple;row_before:dict;ground:object
 def __deepcopy__(self,memo):return self
@dataclass(frozen=True)
class Rebind:
 seal:object;token:object;owner:object;controller:object;image:object;source:object;source_sha:str;scope:tuple;profile:str;nonce:object
 before_world:object;before_sha:str;after_world:object;after_sha:str;after_trimmed_sha:tuple;phase_receipt:object;store:object;bindings:tuple;signature:str
 def __deepcopy__(self,memo):return self

def _signature(p):
 return _hash((id(p.token),id(p.owner),id(p.controller),id(p.image),id(p.source),p.source_sha,p.scope,p.profile,p.nonce,
  id(p.before_world),p.before_sha,id(p.after_world),p.after_sha,p.after_trimmed_sha,p.phase_receipt,id(p.store),
  [(b.purpose,b.actor,b.generation,id(b.old),id(b.new),id(b.entry),b.entry_lifetime,b.row_before,id(b.ground))for b in p.bindings]))
def _rows(e):
 value=getattr(e,ATTR,None)
 if value is None:value={};setattr(e,ATTR,value)
 return value

def prepare_world_install(owner,e,new_world,*,source):
 """AFTER source Store+Action install,BEFORE original World assignment.

 Pass actual ActionProposal or installed PhaseCommit;never a source dict,
 raw quote or a client's same-generation claim. Capture original live dicts.
 """
 if e.profile.get('id')!=9 or e.profile.get('_description_semantics_enabled')is not True:return None
 b=_image(owner,e)
 if b is None:return None
 original_source=source;source=_source(owner,e,source)
 phase_receipt=None
 from native_career_phase_bridge import Commit
 if type(original_source)is Commit:
  # The original effect-only DEFAULT appends its accepted phase receipt
  # after assigning the copied graph.This exact producer is not an arbitrary
  # ledger append exemption;derive it from the actual issued phase+Cast.
  issued=original_source.phase.issued;cast=owner.casts.get((issued['root'],issued['flow']))
  if(cast is None or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=issued['generation']
   or type(cast.get('entry_prefix'))is not str or len(cast['entry_prefix'])!=64):
   raise ValueError('Actual original public Entry phase Cast receipt required')
  phase_receipt='entry:'+cast['entry_prefix']+f':{issued["ordinal"]}:{issued["skill"]}'
 if owner.state!=source.before_world:raise ValueError('Installed source original public graph baseline differs')
 expected=copy.deepcopy(source.after_world_state)
 if type(expected)is not dict or type(new_world)is not dict:raise ValueError('Actual installed public graph required')
 for patch in source.primitive.targets:
  node=expected['mobs'].get(patch.target.actor)
  if node is None:raise ValueError('Installed primitive target absent from world transition')
  node.update(copy.deepcopy(patch.changes))
 if new_world!=expected:raise ValueError('Public graph is not exact installed ActionOwner result')
 bindings=[]
 for purpose,row in _ns(e.state).get('entities',{}).items():
  actor=row.get('subject');old=owner.state.get('mobs',{}).get(actor);new=new_world.get('mobs',{}).get(actor)
  if row.get('phase')in('missing','removing','cleanup')or owner.clock()>=row.get('until',0)or old is None or new is None:continue
  # Death is cleanup,not permission to preserve this image through respawn.
  if old.get('alive')is not True or new.get('alive')is not True or old['hp'][0]<=0 or new['hp'][0]<=0:continue
  if row.get('subject_identity')!=id(old)or row.get('subject_generation')!=old.get('generation'):
   raise ValueError('Image subject was already replaced before approved world copy')
  if any(old.get(k)!=new.get(k)for k in LIFETIME):raise ValueError('World install changed image subject spawn/template lifetime')
  entry=owner.entries.get(old['point_id'])
  if not entry or(entry.get('actor'),entry.get('generation'),entry.get('point_id'))!=(actor,old['generation'],old['point_id']):
   raise ValueError('Actual public spawn entry lifetime required')
  ground=b._jobs[row['job']]if row['phase']=='ground'else None
  if ground is not None:
   b._ground_identity(ground)
   ground_old=owner.state['mobs'].get(ground.target.actor);ground_new=new_world['mobs'].get(ground.target.actor)
   if ground.target.node is not ground_old or ground.target.generation!=ground_old['generation']:
    raise ValueError('Image pending ground subject differs from approved world copy')
   # 漱玉可让大音跟随另一个目标；地形目标与幻象本体分别验证同代生命期。
   if ground_new is not None and any(ground_old.get(k)!=ground_new.get(k)for k in LIFETIME):
    raise ValueError('World install changed pending image ground target lifetime')
  bindings.append(Binding(purpose,actor,old['generation'],old,new,entry,(actor,old['generation'],old['point_id']),copy.deepcopy(row),ground))
 trimmed=copy.deepcopy(new_world)
 for key in('receipts','deaths'):trimmed[key]=trimmed[key][-512:]
 allowed=[_hash(trimmed)]
 if phase_receipt is not None and phase_receipt not in new_world['receipts']:
  appended=copy.deepcopy(trimmed);appended['receipts']=[*new_world['receipts'],phase_receipt][-512:];allowed.append(_hash(appended))
 p=Rebind(_SEAL,object(),owner,e,b,source,source.payload_sha256,e.scope,profile_fingerprint(e.profile),b.nonce,
  owner.state,_hash(owner.state),new_world,_hash(new_world),tuple(allowed),phase_receipt,owner.store.state,tuple(bindings),'')
 p=replace(p,signature=_signature(p));_rows(e)[p.token]=p
 while len(_rows(e))>64:_rows(e).pop(next(iter(_rows(e))))
 validate_before_world(p);return p

def _check(p):
 if(type(p)is not Rebind or p.seal is not _SEAL or _signature(p)!=p.signature
  or _rows(p.controller).get(p.token)is not p):raise ValueError('Registered unchanged world-copy image proof required')
 e=p.controller
 if(e.scope!=p.scope or profile_fingerprint(e.profile)!=p.profile or p.image.nonce!=p.nonce
  or p.owner.store.state is not p.store or _source(p.owner,e,p.source)is not p.source
  or p.source.payload_sha256!=p.source_sha or _image(p.owner,e)is not p.image):
  raise ValueError('Image world-copy source/lifecycle proof changed')
 return True

def validate_before_world(p):
 if p is None:return True
 _check(p)
 if p.owner.state is not p.before_world or _hash(p.owner.state)!=p.before_sha or _hash(p.after_world)!=p.after_sha:
  raise ValueError('Exact original world-copy CAS changed')
 for b in p.bindings:
  if(p.owner.state['mobs'].get(b.actor)is not b.old or p.after_world['mobs'].get(b.actor)is not b.new
   or p.owner.entries.get(b.entry_lifetime[2])is not b.entry
   or tuple(b.entry.get(k)for k in('actor','generation','point_id'))!=b.entry_lifetime
   or _ns(p.controller.state)['entities'].get(b.purpose)!=b.row_before):
   raise ValueError('Exact original image subject dict/entry changed')
  if b.ground is not None:
   p.image._ground_identity(b.ground)
   if p.image._jobs.get(b.ground.token)is not b.ground:
    raise ValueError('Image pending ground changed before approved world copy')
 return True

def after_world_install(p,*,state=None):
 """After original World install AND final Entry e.state assignment.

 All checks precede namespace mutation. The verified old→new dict identity
 changes,or a ground target killed by this transition enters cleanup.
 Original life/revision/source remain untouched.
 """
 if p is None:return None
 _check(p);e=p.controller
 if p.owner.state is not p.after_world or _hash(p.owner.state)not in(p.after_sha,*p.after_trimmed_sha):
  raise ValueError('Original owner did not install exact approved world graph')
 current=e.state if state is None else state;branch=_ns(current)
 if branch!=_ns(e.state):raise ValueError('Final Entry image namespace differs from installed owner')
 ground_updates=[];ground_retirements=[]
 for b in p.bindings:
  if(p.owner.state['mobs'].get(b.actor)is not b.new or p.owner.entries.get(b.entry_lifetime[2])is not b.entry
   or tuple(b.entry.get(k)for k in('actor','generation','point_id'))!=b.entry_lifetime
   or branch['entities'].get(b.purpose)!=b.row_before):raise ValueError('Final image subject copy lifetime changed')
  if b.ground is not None:
   p.image._ground_identity(b.ground)
   if p.image._jobs.get(b.ground.token)is not b.ground:
    raise ValueError('Image pending ground changed during approved world copy')
   node=p.after_world['mobs'].get(b.ground.target.actor)
   if node is None or node.get('alive')is not True or node['hp'][0]<=0:
    # 本次已提交主击杀死跟随目标；原轮询负责撤下已发送的幻象。
    ground_retirements.append(b)
   else:
    from native_career_target_registry import selected
    target=selected(p.image._live(),b.ground.target.actor)
    if target.node is not node:raise ValueError('Image ground target is not the installed world copy')
    ground_updates.append((b.ground,replace(b.ground,target=target)))
 after=copy.deepcopy(current)
 for b in p.bindings:after[NS]['entities'][b.purpose]['subject_identity']=id(b.new)
 for b in ground_retirements:
  row=after[NS]['entities'][b.purpose];row['phase']='cleanup'if row.get('wire')else'missing'
 e.state=after
 blob=json.dumps(after.get(NS,{}),sort_keys=True,separators=(',',':'),allow_nan=False)
 p.image._last_image_blob=blob;p.image._last_image_blob_sha=hashlib.sha256(blob.encode()).hexdigest()
 for before,ground in ground_updates:
  p.image._jobs[ground.token]=ground
  if p.image._queries.get(ground.token)is before:p.image._queries[ground.token]=ground
 for b in ground_retirements:
  p.image._jobs.pop(b.ground.token,None);p.image._queries.pop(b.ground.token,None);p.image._answers.pop(b.ground.token,None)
 _rows(e).pop(p.token,None)
 return copy.deepcopy(after)
