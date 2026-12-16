"""Source-qualified extra damage requests on the existing ActionOwner Store.

No new issued skill,writer,resource charge or native animation is created.
Opaque capabilities stay on the actual controller;JSON actions/context carry
only keys. Original numeric fields are quoted as a derived current-root view.
"""
from dataclasses import dataclass,replace
import copy,json,math
from native_career_action_owner import _hash
from native_career_mechanic_state import profile_fingerprint
from native_career_target_registry import bind,selected,within,validate as validate_target
from native_dungeon_damage import _raw_node,player_from_profile
from native_entry_skills import damaging

_SEAL=object();ATTR='_career_additional_sources';KEY='additional_source_key';CTX='_career_additional_keys'
KINDS=frozenset(('additional_hit_request','area_damage_request'))
POLICY='source-qualified original numeric-only additional hit;no hidden issue/no recursive primary'
SOURCES=frozenset(((1,16107001),(3,13102101),(3,13115001),(8,19191001),(8,19290001),(13,11160301),(13,11160901)))
SOURCES=SOURCES|{(8,r)for r in(19107001,19170201,19104001,19120001,19101001,19106001,19130001,19108001,19140001,19190001)}

@dataclass(frozen=True)
class Source:
 seal:object;key:str;phase:object;builder:object;controller:object;owner:object;scope:tuple
 root:int;flow:int;generation:int;ordinal:int;profile:str;store:object;request:str;primary:dict
 source_target:object;target:object;coefficient_leaf:int;row:dict;multiplier:float;maximum_range:float
 first_cast:object;signature:str
 def __deepcopy__(self,memo):return self

def _rows(e):
 rows=getattr(e,ATTR,None)
 if rows is None:rows={};setattr(e,ATTR,rows)
 return rows
def _request(a):return json.dumps(a,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def _signature(c):return _hash((c.key,id(c.phase),id(c.builder),id(c.controller),id(c.owner),c.scope,c.root,c.flow,c.generation,c.ordinal,c.profile,id(c.store),c.request,c.primary,c.source_target.actor,c.source_target.generation,c.source_target.before,c.target.actor,c.target.generation,c.target.before,c.coefficient_leaf,c.row,c.multiplier,c.maximum_range,id(c.first_cast)))

def _phase(p):
 from native_career_phase_bridge import Phase,_SEAL as PHASE_SEAL
 if type(p)is not Phase or p.seal is not PHASE_SEAL:raise ValueError('Actual additional source Phase required')
 e=p.controller;i=p.issued;o=p.owner
 from native_shendao_fenghuo_owner import additional_source as fenghuo_source
 dedicated=fenghuo_source(p)
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']not in(1,3,8,13)
    or o.c.active[0].entry_skills is not e or o.c.profile is not e.profile
    or dedicated is None and(not any(x is i for x in e.issued.values())or i.get('done')or i.get('valid')is not True or i['kind']!='default')
    or e.generation!=p.generation or e.serial!=p.serial or e.scope!=p.scope
    or e.state!=p.before_state or profile_fingerprint(e.profile)!=p.profile_sha256
    or dedicated is None and o.clock()>i['expires']or i['root']not in e.profile['skills']):raise ValueError('Additional original Phase/profile/scope/serial changed')
 cast=o.casts.get((i['root'],i['flow']))
 if not cast or cast.get('charged')is not True or cast.get('entry_generation')!=i['generation']:raise ValueError('Additional source must follow actual accepted paid Cast')
 return e,o,cast

def _original_primary(p,primary):
 if type(primary)is not dict or primary.get('caster')!=p.controller.actor or primary.get('target')!=p.facts.get('target'):raise ValueError('Actual original additional primary caster/target required')
 if p.drinking_hits and p.drinking_hits[-1].damage_plan!=primary:raise ValueError('Additional original sealed Drinking primary changed')

def _spec(e,root,request,*,cast=False):
 if request.get('source_root')!=root:return None
 from native_shendao_fusion import eagle_spec
 eagle=eagle_spec(e,root,request)
 if eagle is not None:return eagle
 k=request.get('kind')
 if cast:
  if(e.profile['id'],root,k,request.get('skill'),request.get('original_leaf'),request.get('only_once'))!=(3,13115001,'additional_hit_request',13115001,13115201,True):return None
  return 13115201,1.
 if k=='additional_hit_request'and(e.profile['id'],root,request.get('skill'),request.get('coefficient_leaf'),request.get('multiplier'))==(3,13102101,13102101,13102501,.5):return 13102501,.5
 if k=='area_damage_request':
  if(e.profile['id'],root,request.get('coefficient_leaf'))==(3,13102101,13102501):return 13102501,1.
  if e.profile['id']==1 and root==16107001 and request.get('source')=='same_authorized_fenglei_leaf':return 'actual',1.
  if e.profile['id']==8 and root in(19191001,19290001)and request.get('coefficient_leaf')==19170201 and request.get('exclude_primary_target')is True:return 19170201,1.
 from native_wanxiang_original_attack_knacks import additional_spec
 return additional_spec(e,root,request)

def _coefficient_row(e,root,leaf):
 from native_wanxiang_original_attack_knacks import additional_row
 specific=additional_row(e,root,leaf)
 if specific is not None:return specific
 if leaf==19170201:
  if leaf not in e.profile['skills']or not e.handles(leaf):raise ValueError('Actual learned Yingji numeric source required')
  rows=[r for r in e.profile['resources']['rows']if r['id']==leaf]
  if len(rows)!=1:raise ValueError('Unique original learned Yingji prefix required')
  row=copy.deepcopy(rows[0])
 else:
  from native_career_sequence import _closure
  if leaf not in _closure(e,root)or leaf not in e.rows:raise ValueError('Exact additional original coefficient outside source closure')
  row=e.stage_row(root,leaf)
 if not damaging(row):raise ValueError('Additional original positive numeric coefficient required')
 return copy.deepcopy(row)

def _make(p,request,primary,source_target,target,leaf,multiplier,first_cast=None):
 e,o,cast=_phase(p);row=_coefficient_row(e,p.issued['root'],leaf)
 position=p.facts['position'];distance=math.dist(position[:3],target.physical[:3])
 if position[3]!=target.physical[3]or not math.isfinite(distance)or distance>10000:raise ValueError('Additional actual target is outside bounded layer/range')
 key='additional:'+_hash((id(e),p.scope,p.issued['root'],p.issued['flow'],p.generation,p.issued['ordinal'],_request(request),source_target.actor,source_target.generation,target.actor,target.generation,leaf))
 c=Source(_SEAL,key,p,p.builder,e,o,p.scope,p.issued['root'],p.issued['flow'],p.issued['generation'],p.issued['ordinal'],profile_fingerprint(e.profile),o.store.state,_request(request),copy.deepcopy(primary),source_target,target,leaf,row,multiplier,max(1.,math.ceil(distance)+1),first_cast,'')
 c=replace(c,signature=_signature(c));_rows(e)[key]=c
 for k,v in list(_rows(e).items()):
  if v.phase.generation!=e.generation or v.phase.issued['kind']=='default'and o.clock()>v.phase.issued['expires']:_rows(e).pop(k,None)
 if len(_rows(e))>512:raise ValueError('Bounded exact additional source queue full')
 return c

def _capture_request(p,request,primary,*,first_cast=None):
 e,o,cast=_phase(p);root=p.issued['root'];spec=_spec(e,root,request,cast=first_cast is not None)
 if spec is None:return []
 registry=bind(o,e,p.facts);source=selected(registry,p.facts['target']);leaf,multiplier=spec
 if leaf=='actual':
  leaf=p.actual_leaf
  if type(leaf)is not int:raise ValueError('Same authorized Fenglei actual positive leaf unavailable')
 targets=[source]
 if request['kind']=='area_damage_request':
  radius=request.get('radius_cm')
  if type(radius)not in(int,float)or not math.isfinite(radius)or not 0<radius<=10000:raise ValueError('Additional source request bounded radius required')
  center_id=request.get('center_actor',source.actor)
  # Explicit LOCAL default follows the actual selected target center;this
  # does not claim an unknown native area constructor/shape was recovered.
  center=source if center_id==source.actor else selected(registry,center_id)
  targets=list(within(registry,center.physical,radius))
  if request.get('exclude_primary_target')is True:targets=[t for t in targets if t.actor!=source.actor]
  if not registry.private:
   generations=cast.get('generation_map')
   if type(generations)is not dict:raise ValueError('Original accepted public generation lock required')
   targets=[t for t in targets if generations.get(t.actor)==t.generation]
 return [_make(p,request,primary,source,t,leaf,multiplier,first_cast)for t in targets]

def capture_hit(p,primary,before_count,hit_plan):
 """Immediately after real Builder.add('hit');never an arbitrary action list."""
 if p is None or(p.controller.profile['id'],p.issued['root'])not in SOURCES:return
 from native_career_image_followup import expired_primary
 if expired_primary(p):return
 e,o,cast=_phase(p)
 if hit_plan is None or primary is None:return
 if(type(before_count)is not int or not 0<=before_count<=len(p.builder.actions)
    or p.builder.actions[before_count:]!=hit_plan.actions
    or not p.builder.events or p.builder.events[-1]!=('hit',hit_plan.event_key,hit_plan.duplicate)):
  raise ValueError('Actual current pure hit plan/action segment required')
 _original_primary(p,primary)
 if primary['damage']<=0:return
 for a in hit_plan.actions:
  if a.get('kind')in KINDS:_capture_request(p,a,primary)
 # Public Batch.finish has no singular primary argument. Capture any first
 # Cast extra here against this actual original hit before aggregation.
 if(e.profile['id'],p.issued['root'],p.issued['ordinal'])==(3,13115001,1):_first_cast(p,primary)

def _first_cast(p,primary):
 e,o,cast=_phase(p)
 if(e.profile['id'],p.issued['root'],p.issued['ordinal'])!=(3,13115001,1):return []
 plan=(e.pending or{}).get('plan',{})
 if any(s['skill']==13115201 for s in plan.get('stages',())):return []
 from native_career_cast_bridge import Cast,_SEAL as CAST_SEAL,_payload
 c=plan.get('_career_cast')
 if(type(c)is not Cast or c.seal is not CAST_SEAL or c.owner is not o or c.controller is not e
    or c.scope!=p.scope or c.profile_sha256!=p.profile_sha256 or c.generation+1!=p.generation or c.payload_sha256!=_payload(c)):
  raise ValueError('Additional first-phase original sealed Cast required')
 out=[]
 for a in c.batch.actions:
  if _spec(e,p.issued['root'],a,cast=True):out.extend(_capture_request(p,a,primary,first_cast=c))
 return out

def _live(c):
 if type(c)is not Source or c.seal is not _SEAL or c.signature!=_signature(c):raise ValueError('Sealed additional source capability changed')
 from native_shendao_fusion import validate_eagle
 validate_eagle(c)
 e,o,cast=_phase(c.phase)
 from native_wanxiang_original_attack_knacks import validate_additional
 validate_additional(c)
 if _rows(e).get(c.key)is not c or o.store.state is not c.store or c.row!=_coefficient_row(e,c.root,c.coefficient_leaf):raise ValueError('Additional current original source changed')
 validate_target(c.source_target);validate_target(c.target)
 if c.first_cast is not None:
  from native_career_cast_bridge import _payload
  if c.first_cast.payload_sha256!=_payload(c.first_cast):raise ValueError('Additional first-Cast source changed')
 return True

def route(p,actions,context,primary):
 """Phase.finish just before original ActionOwner.prepare_actions."""
 if p is None or(p.controller.profile['id'],p.issued['root'])not in SOURCES:return list(actions),dict(context)
 from native_career_image_followup import expired_primary
 if expired_primary(p):return list(actions),dict(context)
 e,o,cast=_phase(p);out=[];keys=[];used=set()
 if primary is not None:_original_primary(p,primary)
 extras=_first_cast(p,primary)if primary is not None else[]
 candidates=[v for v in _rows(e).values()if v.builder is p.builder and v.generation==p.issued['generation']and v.root==p.issued['root']and v.flow==p.issued['flow']]
 def emit(c):
  _live(c)
  if c.key in used:return
  used.add(c.key);keys.append(c.key)
  out.append(dict(kind='followup_damage',source_root=c.root,target=c.target.actor,multiplier=c.multiplier,
      maximum_range_cm=c.maximum_range,additional_source_key=c.key,coefficient_policy=POLICY,
      derived_event=True,trigger_recursive=False,extra_resources_charged=False,
      original_numeric_leaf=c.coefficient_leaf,original_callback_restored=False))
 for a in actions:
  if a.get('kind')not in KINDS or _spec(e,p.issued['root'],a)is None:out.append(copy.deepcopy(a));continue
  matches=[c for c in candidates if c.request==_request(a)]
  for c in matches:emit(c)
  if not matches:
   out.append(dict(a,additional_unexecuted=True,reason='No actual source positive hit capability/eligible locked target'))
 for c in [*extras,*[c for c in candidates if c.first_cast is not None]]:emit(c)
 ctx=dict(context);ctx[CTX]=keys;return out,ctx

def coefficient(e,action,context,source):
 """ActionOwner._coefficient first hook;None only when this is not ours."""
 key=action.get(KEY)
 if key is None:return None
 c=_rows(e).get(key)
 if c is None:raise ValueError('Unknown additional original source key')
 _live(c)
 if(key not in context.get(CTX,())or c.controller is not e or c.scope!=tuple(context.get('scope',()))
    or c.root!=source or c.flow!=context.get('flow')or c.generation!=context.get('generation')
    or action.get('kind')!='followup_damage'or action.get('target')!=c.target.actor
    or action.get('multiplier')!=c.multiplier or action.get('maximum_range_cm')!=c.maximum_range
    or action.get('coefficient_policy')!=POLICY or action.get('original_numeric_leaf')!=c.coefficient_leaf
    or action.get('derived_event')is not True or action.get('trigger_recursive')is not False):raise ValueError('Exact source-qualified additional action/context required')
 data=player_from_profile(e.profile,e.actor,position=context['position']).skill_catalog
 # Only numeric fields are projected into the actually learned root. Do not
 # quote the hidden leaf as an issued skill or copy its callbacks/selection.
 base=_raw_node(e.stage_row(c.root,c.root));numeric=_raw_node(c.row)
 base.update(fields=copy.deepcopy(numeric['fields']),has_logic=False,functions={},declared_subskills=[])
 base['selection']=dict(distanceMin=0,distanceMax=c.maximum_range,range=c.maximum_range)
 base['source']=POLICY+';original numeric leaf='+str(c.coefficient_leaf)
 data['nodes'][str(c.root)]=base
 return c.root,None,c.root,False,data

def validate_actions(e,actions,context):
 """ActionOwner pre-quote guard:one source capability cannot be duplicated."""
 seen=set()
 for a in actions:
  key=a.get(KEY)
  if key is None:continue
  if key in seen:raise ValueError('One original additional source cannot be quoted twice in one owner proposal')
  seen.add(key)
 for a in actions:
  if a.get(KEY)is not None:coefficient(e,a,context,a.get('source_root'))
 return True
