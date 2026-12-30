"""Human-approved LOCAL flaw gameplay, never an invented original producer.

Only real paid authored-damage phases with original hit proof create pending proposals. The
existing Phase/Action/Store owner activates a private source receipt after its
commit. JSON namespace rows alone never establish layers or a damage bonus.
No native Buff/template,damage roll,writer,timer,fee or learned child is added.
"""
from dataclasses import dataclass
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math
from native_career_mechanic_state import NAMESPACE,profile_fingerprint
from native_career_target_registry import bind,selected,within

PRODUCERS=frozenset((19101001,19120001));CONSUMER=19108001;FORM=19113100
POLICY='human-approved-LOCAL-shendao-paid-primary-flaw1-cap3-refresh15-v1'
PREFIX='LOCAL_flaw:';FACT='_shendao_flaw_lifetimes';ATTR='_career_shendao_flaw_sources'
CONNECTION='_shendao_flaw_nonce_sha256'
_SEAL=object()
APPROVAL_SHA='634e26de115fd4ede05ca4163162a7d64782cafa8624dd8b706fccde6f13afbb'

def _blob(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def _hash(v):return hashlib.sha256(_blob(v).encode('utf8')).hexdigest()
def enabled(e):return e.profile.get('id')==8 and e.profile.get('_description_semantics_enabled')is True
def _tag(actor):return PREFIX+str(actor)
def _statuses(state):return(state or{}).get(NAMESPACE,{}).get('8',{}).get('statuses',{})

@lru_cache(maxsize=1)
def approval():
 raw=(Path(__file__).resolve().parent/'static/skill_semantics/shendao_flaw_user_rule.json').read_bytes()
 if hashlib.sha256(raw).hexdigest()!=APPROVAL_SHA:raise ValueError('Exact human-approved local flaw rule required')
 d=json.loads(raw)
 if(d.get('human_approved')is not True or d.get('producer_roots')!=sorted(PRODUCERS)
  or(d.get('gain'),d.get('maximum_layers'),d.get('refresh_seconds'),d.get('consume_layers'))!=(1,3,15,1)
  or(d.get('consumer_root'),d.get('consumer_form'))!=(CONSUMER,FORM)):
  raise ValueError('Human-approved local flaw parameters changed')
 return d

def _nonce(owner):
 value=getattr(owner.c,'session_nonce',None)
 return value if type(value)is str and len(value)==32 and all(c in'0123456789abcdef'for c in value)else None

def _stamp(t):
 b=t.before;r=t.registry
 if r.private:
  original=b.get('row',{});template=original.get('boss_id')
  if type(template)is not int or template<=0:raise ValueError('Original private NPC template required for flaw lifetime')
  return dict(kind='private',actor=t.actor,generation=t.generation,template=template,map_id=r.scope[1],scene=r.scope[2],instance=r.scope[3])
 if type(b.get('point_id'))not in(str,int)or type(b.get('template_id'))is not int or b['template_id']<=0:
  raise ValueError('Actual public point/template required for flaw lifetime')
 return dict(kind='world',actor=t.actor,generation=t.generation,point=str(b['point_id']),template=b['template_id'],map_id=b['map_id'],scene=b['scene'],instance=0)

@dataclass(frozen=True)
class _Source:
 seal:object;token:object;key:str;phase:object;owner:object;controller:object;builder:object
 scope:tuple;nonce:str;profile:str;target:dict;row_blob:str;tag:str;until:float
 issued_identity:tuple;cast:object;request_blob:str;receipt:str;kind:str
 def __deepcopy__(self,memo):return self

class _Sources:
 def __init__(self,e):self.seal=_SEAL;self.controller=e;self.active={};self.sources=OrderedDict();self.casts=OrderedDict();self.seen={}

def _sources(e,*,create=False):
 obj=getattr(e,ATTR,None)
 if obj is None and create:obj=_Sources(e);setattr(e,ATTR,obj)
 if obj is not None and(type(obj)is not _Sources or obj.seal is not _SEAL or obj.controller is not e):
  raise ValueError('Private flaw source registry replaced')
 return obj

def _source_identity(p):return tuple(p.issued.get(k)for k in('root','flow','generation','ordinal','skill','kind'))
def _receipt(p,cast):return'entry:'+cast['entry_prefix']+f':{p.issued["ordinal"]}:{p.issued["skill"]}'
def _once_key(p,stamp):return _blob((p.scope,_nonce(p.owner),p.issued['root'],p.issued['flow'],p.generation,stamp))

def _source_live(q,owner,e,scope,target,*,require_done=True):
 if(type(q)is not _Source or q.seal is not _SEAL or q.controller is not e or q.owner is not owner
  or q.scope!=tuple(scope)or q.nonce!=_nonce(owner)or q.profile!=profile_fingerprint(e.profile)
  or q.target!=_stamp(target)or q.issued_identity!=_source_identity(q.phase)
  or q.request_blob!=_blob(q.cast.get('request'))or q.cast.get('charged')is not True
  or q.cast.get('entry_controller')!=id(e)or q.cast.get('entry_generation')!=q.issued_identity[2]
  or q.receipt!=_receipt(q.phase,q.cast)):return False
 if require_done:
  if q.phase.issued.get('done')is not True:return False
  receipts=(owner.store.state.travel.get('instance')or{}).get('casts',())if scope[3]else owner.state['receipts']
  if q.receipt not in receipts:return False
 return True

def _read(owner,e,state,scope,target):
 """None is an untrusted/incomplete row,zero is proved absence/stale lifetime."""
 if _nonce(owner)is None:return None,None,'Actual connection nonce unavailable'
 row=_statuses(state).get(_tag(target.actor));sources=_sources(e)
 q=sources.sources.get(sources.active.get(_tag(target.actor)))if sources else None
 if q and(q.scope!=tuple(scope)or q.nonce!=_nonce(owner)or q.profile!=profile_fingerprint(e.profile)or q.target!=_stamp(target)):
  return 0,None,'Old source lifecycle differs'
 if q and owner.clock()>=q.until:return 0,None,'Original sealed15second lifetime expired'
 if row is None:
  return(0,None,None)if q is None or q.row_blob=='null'else(None,None,'Committed flaw row missing from namespace')
 if q is None or q.row_blob!=_blob(row)or row.get('proof_key')!=q.key:
  return None,None,'Namespace flaw row has no matching private active source'
 if not _source_live(q,owner,e,scope,target):return None,None,'Original paid phase/Store receipt is not committed'
 n=row.get('layers')
 if type(n)is not int or not 1<=n<=3 or row.get('until')!=q.until:return None,None,'Original sealed flaw row bounds changed'
 return n,row,None

def facts(owner,e,context,*,state=None):
 if not enabled(e):return context
 approval();out=copy.deepcopy(context);reg=bind(owner,e,out);nonce=_nonce(owner)
 if(out.get('root')in(*PRODUCERS,CONSUMER)and str(out.get('event_id','')).startswith('cast:')and nonce is not None):
  out[FACT]={str(t.actor):_stamp(t)for t in within(reg,out['position'],10000)}
  out[CONNECTION]=hashlib.sha256(nonce.encode('ascii')).hexdigest()
 target=out.get('target')
 try:t=selected(reg,target)if target else None
 except ValueError:t=None
 if t is None:n,row,why=0,None,'No actual living hostile selected'
 else:n,row,why=_read(owner,e,e.state if state is None else state,reg.scope,t)
 out['target_flaw_stacks']=n
 out.setdefault('fact_origins',{})['target_flaw_stacks']=dict(policy=POLICY,approval_sha256=APPROVAL_SHA,
  actual_committed_source=row.get('proof_key')if row else None,unknown=why,native_producer_recovered=False)
 return out

def _phase(p,primary):
 from native_career_phase_bridge import Phase,_SEAL as PHASE
 from native_career_cast_bridge import Cast,_SEAL as CAST,_payload
 if type(p)is not Phase or p.seal is not PHASE:raise ValueError('Actual original flaw Phase required')
 e=p.controller;o=p.owner;i=p.issued
 if(e.state!=p.before_state or e.scope!=p.scope or e.generation!=p.generation or e.serial!=p.serial
  or profile_fingerprint(e.profile)!=p.profile_sha256 or not any(x is i for x in e.issued.values())
  or i.get('kind')!='default'or i.get('done')or i.get('valid')is not True or o.clock()>i.get('expires',0)):
  raise ValueError('Flaw actual issued phase lifecycle changed')
 nonce=_nonce(o)
 if nonce is None:return None
 cast=o.casts.get((i['root'],i['flow']));request=cast.get('request',{})if cast else{}
 if(not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
  or cast.get('entry_generation')!=p.generation or(request.get('spell_id'),request.get('request_flow'))!=(i['root'],i['flow'])):
  raise ValueError('Actual paid typed original flaw Cast required')
 registry=_sources(e);record=registry.casts.get((i['root'],i['flow'],p.generation))if registry else None
 c=record['cast']if record else None
 if(type(c)is not Cast or c.seal is not CAST or c.controller is not e or c.owner is not o
  or c.scope!=p.scope or c.generation+1!=p.generation or c.profile_sha256!=p.profile_sha256
  or c.payload_sha256!=_payload(c)):raise ValueError('Sealed source Cast lifetime snapshot required')
 if record['request']is not cast or record['request_blob']!=_blob(request):
  raise ValueError('Actual typed source Cast request receipt changed')
 if c.mechanic_context.get(CONNECTION)!=hashlib.sha256(nonce.encode('ascii')).hexdigest():
  raise ValueError('Flaw connection differs from actual paid source Cast')
 reg=bind(o,e,p.facts);t=selected(reg,p.facts.get('target'));stamp=_stamp(t)
 if c.mechanic_context.get(FACT,{}).get(str(t.actor))!=stamp:raise ValueError('Flaw target spawn/template differs from original paid Cast')
 if(primary.get('caster')!=e.actor or primary.get('target')!=t.actor
  or tuple(primary.get('expected_hp',()))!=tuple(t.before['hp'])or p.actual_leaf is None
  or type(primary.get('damage'))is not int or primary['damage']<0
  or not any(h.get('hit')is True and h.get('skill_id')==p.actual_leaf for h in primary.get('hits',()))):
  raise ValueError('Actual original authored-damage primary hit proof required')
 return e,o,cast,t,stamp

def cast_installed(owner,e,proposal,prepared):
 """Register the actual sealed source Cast only after its original cost Store."""
 if prepared is None or not enabled(e)or _nonce(owner)is None:return
 from native_career_cast_bridge import Commit,Cast,_SEAL as CAST,_payload
 from native_career_action_owner import ActionsProposal,_SEAL as ACTION,_fingerprint
 if type(prepared)is not Commit or prepared.seal is not CAST:raise ValueError('Actual flaw source Cast commit required')
 c=prepared.cast;a=prepared.action
 if(type(c)is not Cast or c.seal is not CAST or c is not proposal.get('_career_cast')or c.owner is not owner or c.controller is not e
  or c.payload_sha256!=_payload(c)or type(a)is not ActionsProposal or a.seal is not ACTION or a.owner is not owner or a.controller is not e
  or a.scope!=c.scope or a.payload_sha256!=_fingerprint(a)or a.token not in getattr(e,'_career_action_installed',{})
  or owner.store.state is not prepared.store):raise ValueError('Actual source Cast Action/Store install required')
 root=proposal['spell'];flow=proposal['flow']
 if root not in(*PRODUCERS,CONSUMER):return
 request=owner.casts.get((root,flow));decoded=request.get('request',{})if request else{}
 if(decoded.get('spell_id'),decoded.get('request_flow'))!=(root,flow):return
 if c.mechanic_context.get(CONNECTION)!=hashlib.sha256(_nonce(owner).encode('ascii')).hexdigest():
  raise ValueError('Flaw source connection nonce changed during cost Store')
 sources=_sources(e,create=True)
 sources.casts[(root,flow,c.generation+1)]=dict(cast=c,request=request,request_blob=_blob(decoded),token=a.token)
 while len(sources.casts)>256:sources.casts.popitem(last=False)

def _set(p,cast,t,stamp,row,kind):
 token=object();key='flaw:'+_hash((id(token),id(p),_source_identity(p),stamp,row))
 if row is not None:row=dict(row,proof_key=key)
 q=_Source(_SEAL,token,key,p,p.owner,p.controller,p.builder,p.scope,_nonce(p.owner),p.profile_sha256,
  stamp,_blob(row),_tag(t.actor),row['until']if row else p.owner.clock()+15,
  _source_identity(p),cast,_blob(cast['request']),_receipt(p,cast),kind)
 own=p.builder.state.setdefault(NAMESPACE,{}).setdefault('8',{})
 statuses=own.setdefault('statuses',{})
 if row is None:statuses.pop(q.tag,None)
 else:statuses[q.tag]=row
 pending=getattr(p.builder,'_shendao_flaw_pending',None)
 if pending is None:pending={};p.builder._shendao_flaw_pending=pending
 pending[q.tag]=q
 return q

def original_hit_facts(p,primary):
 """Exact original hit record,not HP loss/utility contact,for these3roots."""
 if(p is None or not enabled(p.controller)or p.issued['root']not in(*PRODUCERS,CONSUMER)
  or not primary or not any(h.get('hit')is True for h in primary.get('hits',()))):return{}
 return dict(hit=True)if _phase(p,primary)is not None else{}

def record_hit(p,primary,before_count,hit_plan):
 """After the real pure hit;only detached state/actions change until install."""
 if(p is None or not enabled(p.controller)or p.issued['root']not in(*PRODUCERS,CONSUMER)or not primary
  or not any(h.get('hit')is True for h in primary.get('hits',()))):return
 approval()
 if(hit_plan is None or type(before_count)is not int or p.builder.actions[before_count:]!=hit_plan.actions
  or not p.builder.events or p.builder.events[-1]!=('hit',hit_plan.event_key,hit_plan.duplicate)):
  raise ValueError('Actual pure original hit/action segment required for flaw')
 result=_phase(p,primary)
 if result is None:
  p.builder.actions.append(dict(kind='requires_fact',fact='actual_connection_nonce',source_root=p.issued['root'],feature=POLICY));return
 e,o,cast,t,stamp=result;root=p.issued['root'];sources=_sources(e);once=_once_key(p,stamp)
 pending=getattr(p.builder,'_shendao_flaw_pending',{}).get(_tag(t.actor))
 already=bool(sources and once in sources.seen or pending and _once_key(pending.phase,pending.target)==once)
 if already and primary.get('killed')is not True:
  if any(a.get('kind')=='target_status_change'and a.get('status')=='flaw'for a in hit_plan.actions):
   raise ValueError('Flaw source already committed/proposed for this actual cast-target')
  return
 n,row,why=_read(o,e,p.builder.state,p.scope,t)
 if n is None:
  p.builder.actions.append(dict(kind='requires_fact',fact='private_flaw_source',source_root=root,reason=why));return
 own=p.builder.state.setdefault(NAMESPACE,{}).setdefault('8',{})
 seen=own.setdefault('counters',{}).setdefault('LOCAL_flaw_cast_targets',{})
 seen_key=_blob((root,p.issued['flow'],p.generation,t.actor,t.generation))
 # Only this actual generation can still issue a hit;older generations never
 # re-earn after its15s mark expires. At most255original selected targets.
 for k,v in list(seen.items()):
  if v!=p.generation:del seen[k]
 if len(seen)>255:raise ValueError('Bounded current flaw cast target receipts exceeded')
 requests=[a for a in hit_plan.actions if a.get('kind')=='target_status_change'and a.get('status')=='flaw']if root==CONSUMER else[]
 if requests:
  wanted=dict(kind='target_status_change',source_root=CONSUMER,target=t.actor,status='flaw',
   expected_before=n,consumed_layers=1,single_owner_cas_required=True)
  from native_knack_effects import expand_groups
  if(FORM not in e.profile.get('_knack_deco_groups',())or not set(expand_groups([FORM]))<=set(e.profile.get('deco_ids',()))
   or requests!=[wanted]or n<1 or row is None):raise ValueError('Exact committed current Kuang Wuqu flaw consume required')
  remove=before_count+hit_plan.actions.index(requests[0]);del p.builder.actions[remove]
 if primary.get('killed')is True:
  if row or _tag(t.actor)in _statuses(p.builder.state):_set(p,cast,t,stamp,None,'target_death')
  return
 if root in PRODUCERS:
  seen[seen_key]=p.generation
  _set(p,cast,t,stamp,dict(layers=min(3,n+1),until=o.clock()+15,source=root,flow=p.issued['flow'],
   generation=p.generation,scope=list(p.scope),target_stamp=stamp,profile=p.profile_sha256,policy=POLICY),'gain')
 elif root==CONSUMER:
  if not requests:return
  seen[seen_key]=p.generation
  new=dict(row,layers=n-1)if n>1 else None
  _set(p,cast,t,stamp,new,'consume')

def installed(prepared):
 """After original Store+Action install;the original caller still marks done."""
 if prepared is None:return
 from native_career_phase_bridge import Commit,_SEAL as PHASE
 if type(prepared)is not Commit or prepared.seal is not PHASE:raise ValueError('Actual committed flaw Phase owner required')
 p=prepared.phase;e=p.controller
 pending=getattr(p.builder,'_shendao_flaw_pending',{})
 if not pending:return
 from native_career_action_owner import ActionsProposal,_SEAL as ACTION,_fingerprint
 a=prepared.action
 if(type(a)is not ActionsProposal or a.seal is not ACTION or a.controller is not e or a.owner is not p.owner
  or a.scope!=p.scope or a.generation!=p.generation or a.payload_sha256!=_fingerprint(a)
  or p.owner.store.state is not prepared.store
  or a.token not in getattr(e,'_career_action_installed',{})):
  raise ValueError('Flaw source activates only after exact actual Action/Store install')
 registry=_sources(e,create=True)
 for tag,q in pending.items():
  if(q.builder is not p.builder or q.scope!=p.scope or q.owner is not p.owner or q.controller is not e
   or q.nonce!=_nonce(p.owner)or q.profile!=profile_fingerprint(e.profile)
   or q.row_blob!=_blob(_statuses(e.state).get(tag))):raise ValueError('Committed flaw source row/lifecycle differs')
  registry.sources[q.key]=q;registry.active[tag]=q.key;registry.seen[_once_key(q.phase,q.target)]=q.issued_identity[2]
 for key,generation in list(registry.seen.items()):
  if generation!=p.generation:del registry.seen[key]
 while len(registry.sources)>512:
  key,_=registry.sources.popitem(last=False)
  for tag,value in list(registry.active.items()):
   if value==key:del registry.active[tag]

def prune(owner,e,state,context):
 """Optional existing tick draft cleanup;never writes or revokes live grants."""
 if not enabled(e):return state
 reg=bind(owner,e,context);out=copy.deepcopy(state);statuses=_statuses(out)
 for tag,row in list(statuses.items()):
  if not tag.startswith(PREFIX):continue
  target=int(tag[len(PREFIX):])
  try:t=selected(reg,target);n,_,_=_read(owner,e,state,reg.scope,t)
  except ValueError:n=0
  if n==0:del statuses[tag]
 return out

def owner_death_installed(owner,e,*,committed_store):
 """Existing final Incoming post-Store cleanup,no independent writer/timer."""
 if not enabled(e):return False
 if owner.c.active[0].entry_skills is not e or owner.c.profile is not e.profile or owner.mall.actor!=e.actor:
  raise ValueError('Actual owner/controller required for flaw death cleanup')
 if committed_store is not owner.store.state or committed_store.powers.get(0,(1,1))[0]!=0:
  raise ValueError('Actual committed owner HP0 required for flaw cleanup')
 sources=_sources(e)
 statuses=_statuses(e.state)
 for tag in list(statuses):
  if tag.startswith(PREFIX):del statuses[tag]
 if sources is not None:sources.active.clear();sources.sources.clear();sources.casts.clear();sources.seen.clear()
 return True

def lifecycle_revoke(e,reason):
 """The existing lifecycle owner retires only this helper's private grants."""
 sources=_sources(e)
 if sources is None:return False
 sources.active.clear();sources.sources.clear();sources.casts.clear();sources.seen.clear()
 return True
