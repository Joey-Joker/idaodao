"""Real uncharged original request ->sister terrain ->original Entry replay.

Same existing AwaitGround family;no hidden skill/raw15F is manufactured.
Shared Entry integration remains an explicit owner hunk.
"""
import copy
from native_career_puppet_request import AwaitGround
from native_career_sister_runtime import SisterRuntime
ROOT=11141068

def _rows(e):
 if not hasattr(e,'_career_sister_requests'):e._career_sister_requests={}
 return e._career_sister_requests

def facts(e,context):
 if e.profile['id']!=11:return context
 owner=e._career_cast_owner;runtime=getattr(owner.c,'sister_runtime',None)
 if type(runtime)is not SisterRuntime:raise ValueError('Actual scene-bound SisterRuntime required')
 service=runtime.ensure()
 if service is None or service.owner is not owner or service.e is not e:raise ValueError('Actual selected sister lifecycle required')
 if context['root']!=ROOT:return service.augment(context)
 key=(ROOT,context['flow']);cast=owner.casts.get(key)
 if not cast or cast.get('charged'):raise ValueError('Original uncharged sister summon request required')
 row=_rows(e).get(key);req=cast['request']
 if row is None:
  if len(_rows(e))>=4:raise ValueError('Bounded actual sister request queue full')
  job=service.begin_summon(context)
  row=dict(owner=owner,service=service,cast=cast,request=copy.deepcopy(req),generation=e.generation,
   scope=context['scope'],job=job,proof=None,direction=req['caster_direction'],target=req['selected_target_id'],sequence=req['sequence_id'])
  _rows(e)[key]=row
 if(row['owner']is not owner or row['service']is not service or row['cast']is not cast
  or row['request']!=req or row['generation']!=e.generation or row['scope']!=context['scope']):
  _rows(e).pop(key,None);raise ValueError('Original sister request lifecycle changed')
 if row['proof']is None:row['proof']=service.ground(row['job'])
 if row['proof']is None:raise AwaitGround('Awaiting original sister summon terrain')
 return service.augment(context,ground=row['proof'])

def prepare(owner,e,source):
 if source is None or e.profile['id']!=11:return None
 from native_career_cast_bridge import Commit,_SEAL
 if type(source)is not Commit or source.seal is not _SEAL or source.cast.owner is not owner or source.cast.controller is not e:raise ValueError('Actual original sister cast Commit required')
 runtime=getattr(owner.c,'sister_runtime',None)
 if type(runtime)is not SisterRuntime:raise ValueError('Actual selected sister runtime required')
 service=runtime.ensure();context=source.cast.mechanic_context;row=_rows(e).get((context['root'],context['flow']))
 return service.prepare_actions(source.cast.batch,context,source.action.state,
  ground=row['proof']if row else None,store_draft=source.store)

def installed(owner,e,p,*,action=None):
 if p is None:return[]
 result=p.service.install_after_store(p,committed_store=owner.store.state,action=action)
 for key,row in list(_rows(e).items()):
  if row['proof']is p.ground:_rows(e).pop(key,None)
 return list(result['packets'])

def poll(e):
 for key,row in list(getattr(e,'_career_sister_requests',{}).items()):
  if row['generation']!=e.generation:
   _rows(e).pop(key,None);continue
  packets=e.handle_entry(*key,row['direction'],row['target'],sequence_id=row['sequence'])
  if not e.last_result.get('pending_ground'):_rows(e).pop(key,None)
  return packets,True
 return[],False
