"""Detached exact Tianxiang125105 layer owner; no native layer wire invented.

Original DelBuffLayer bytes prove eight root/stage callbacks only. Local
SET2/12s and selectedSET5/LOCAL5s reuse native_skill_buff_layers. Consumption
is once per full Entry generation,not flow or child ordinal. Parent owns the
only Store and installs state/after_serial only after its successful write.
"""
from dataclasses import dataclass,replace,asdict
import copy,hashlib,math
import native_skill_buff_layers as layers
from native_career_state_patch import make,apply
from native_career_mechanic_state import profile_fingerprint

_SEAL=object();NS='_tianxiang_layer_owner';BONUS_SECONDS=30.;ARGS=('EventSource','1','ID','125105','Stack','1');FLAGS=(1,0,1,0,1,0)
def _hash(v):return hashlib.sha256(repr(layers._freeze(v)).encode()).hexdigest()
def _identity(e,context):
 if e.profile.get('id')!=7:raise layers.LayerRejected('Exact Tianxiang owner required')
 scope=context.get('scope');root=context.get('root',context.get('spell'));flow=context.get('flow');serial=context.get('cast_serial',context.get('generation'))
 if type(scope)not in(tuple,list)or len(scope)!=4 or scope[0]!=e.actor:raise layers.LayerRejected('Exact Tianxiang actor/map/scene/instance required')
 if type(root)is not int or root not in e.profile.get('skills',()):raise layers.LayerRejected('Actual learned Tianxiang root required')
 if type(flow)is not int or not 0<=flow<=65535:raise layers.LayerRejected('Actual C2S flow required')
 if type(serial)is not int or not 0<serial<2**63:raise layers.LayerRejected('Global Entry cast serial/generation required;never infer from flow')
 if 'cast_serial'in context and 'generation'in context and context['cast_serial']!=context['generation']:raise layers.LayerRejected('Conflicting Entry global cast serial/generation')
 now=context.get('now',e.clock())
 if type(now)not in(int,float)or not math.isfinite(now):raise layers.LayerRejected('Finite Entry owner clock required')
 return tuple(scope),root,flow,serial,now

def _key(scope,root,flow,serial):return str(serial)+':'+str(root)+':'+str(flow)
def _event(e,context,kind,skill,**values):
 scope,root,flow,serial,now=_identity(e,context)
 return dict(kind=kind,actor=e.actor,root=root,skill=skill,flow=flow,cast_serial=serial,scope=scope,success=True,**values),now

def _active_guard(e,state,now):
 row=state.get('buffs',{}).get(str(e.actor),{}).get(str(layers.BUFF))
 if row is None:return
 if type(row)is not dict or type(row.get('until'))not in(int,float)or not math.isfinite(row['until']):raise layers.LayerRejected('Local125105 lifetime metadata missing')
 if row['until']>now and(row.get('native')is not False or row.get('definition_captured')is not False or row.get('local_layer_policy')!=layers.POLICY):raise layers.LayerRejected('Unknown/native125105 instance cannot borrow local layer authority')

def _bound(state,scope):
 branch=state.get(NS)
 if branch is not None and(type(branch)is not dict or branch.get('schema')!=1 or tuple(branch.get('scope',()))!=scope):raise layers.LayerRejected('Tianxiang cast bonus foreign scope;explicit fresh state/reset required')
 return branch

def _op_values(op):
 if type(op)is not dict:return None
 args=op.get('arguments')
 if type(args)is not list or any(type(a)is not dict for a in args):return None
 return tuple(a.get('value')for a in args),tuple(a.get('flag')for a in args)

def is_original_callback(e,row,operation,context):
 """Recognize only source-captured DelBuffLayer in exact CostExtra callback."""
 if type(operation)is not dict or operation.get('operation_name')!='DelBuffLayer':return False
 values=_op_values(operation)
 if values is None or '125105'not in values[0]:return False
 scope,root,flow,serial,now=_identity(e,context);skill=row.get('id')if type(row)is dict else None
 if (root,skill)not in layers.ATTACK_PAIRS or values!=(ARGS,FLAGS):raise layers.LayerRejected('Unproved125105 callback pair/args/flags')
 actual=e.rows.get(skill)
 if not actual:raise layers.LayerRejected('Actual captured125105 callback row missing')
 def originals(r):return [o for f in r.get('functions',{}).get('CostExtraFunc',{}).get('frames',[])for o in f.get('operations',[])if o.get('operation_name')=='DelBuffLayer'and _op_values(o)==(ARGS,FLAGS)]
 if operation not in originals(row)or operation not in originals(actual):raise layers.LayerRejected('125105 operation not exact captured CostExtra source')
 claimed=context.get('actual_skill_id',context.get('phase',skill))
 if type(claimed)is not int or claimed!=skill:raise layers.LayerRejected('125105 actual original callback skill differs')
 return True

def consume_original_callback(e,row,operation,state,context):
 """Mutate ONLY caller's detached draft,returnTrue to skip old wholeBuff delete.

 This is a CostExtra ownership hook,not a fee/Store/native allocator writer.
 The callback's real root/skill source is checked before any draft mutation.
 """
 if not is_original_callback(e,row,operation,context):return False
 if type(state)is not dict or state is e.state:raise layers.LayerRejected('Detached Entry layer draft required;never actual controller state')
 event,now=_event(e,context,'tianxiang_attack_cost',row['id']);scope=tuple(event['scope']);_bound(state,scope);_active_guard(e,state,now)
 seen=[tuple(k)for k in state.get('_skill_buff_layers',{}).get('receipts',[])]
 if event['cast_serial']not in(e.generation,e.generation+1)and(event['cast_serial'],event['root'],event['flow'],125105)not in seen:raise layers.LayerRejected('Actual current or next Entry cast generation required')
 quote=layers.plan(e.profile,state,event,now=now);out=layers.materialize(state,quote)
 branch=out.setdefault(NS,dict(schema=1,scope=scope,casts={}))
 key=_key(scope,event['root'],event['flow'],event['cast_serial'])
 if not quote.duplicate:
  branch['casts'][key]=dict(kind='accepted_cast_layer_consumption',scope=scope,actor=e.actor,root=event['root'],flow=event['flow'],generation=event['cast_serial'],
   consumed=quote.damage_bonus_percent==23,factor=1.23 if quote.damage_bonus_percent==23 else 1.,started=now,until=now+BONUS_SECONDS,
   buff_id=layers.BUFF,instance=quote.effects[0].previous_instance if quote.effects else 0,source_skill=row['id'],policy=layers.POLICY)
  while len(branch['casts'])>256:branch['casts'].pop(next(iter(branch['casts'])))
 state.clear();state.update(out);return True

def damage_factor(e,state,context):
 scope,root,flow,serial,now=_identity(e,context);branch=(state or{}).get(NS)
 if not branch or type(branch)is not dict or branch.get('schema')!=1 or tuple(branch.get('scope',()))!=scope:return 1.
 row=branch.get('casts',{}).get(_key(scope,root,flow,serial))
 if not row:return 1.
 if (root,row.get('source_skill'))not in layers.ATTACK_PAIRS:raise layers.LayerRejected('Damage bonus original attack source unavailable')
 exact=dict(kind='accepted_cast_layer_consumption',actor=e.actor,root=root,flow=flow,generation=serial,buff_id=layers.BUFF,policy=layers.POLICY)
 if any(row.get(k)!=v for k,v in exact.items())or tuple(row.get('scope',()))!=scope:raise layers.LayerRejected('Tianxiang damage bonus typed source corrupted')
 if type(row.get('started'))not in(int,float)or type(row.get('until'))not in(int,float)or not row['started']<row['until']<=row['started']+BONUS_SECONDS:raise layers.LayerRejected('Tianxiang damage bonus lifetime corrupted')
 if not row.get('consumed')or row.get('factor')!=1.23 or not row['started']<=now<row['until']:return 1.
 # A completed/replaced Entry cast cannot carry its old bonus into another.
 if serial not in(e.generation,e.generation+1):return 1.
 return 1.23

@dataclass(frozen=True)
class Grants:
 seal:object;controller:object;scope:tuple;before_state:dict;state:dict;controller_before:object;before_scope:object;generation:int;before_serial:int;after_serial:int;profile_sha256:str;context_hash:str;handled_indices:tuple;quotes:tuple;signature:str
 @property
 def packets(self):return ()
 def __deepcopy__(self,memo):return self

def _context_hash(e,context):
 scope,root,flow,serial,now=_identity(e,context)
 return _hash(dict(scope=scope,root=root,flow=flow,cast_serial=serial,now=now,accepted=context.get('accepted'),native_healing_stance=context.get('native_healing_stance')))
def _signature(p):return _hash(dict(scope=p.scope,before=p.before_state,state=p.state,controller=p.controller_before,before_scope=p.before_scope,generation=p.generation,serial=(p.before_serial,p.after_serial),profile=p.profile_sha256,context=p.context_hash,handled=p.handled_indices,quotes=[asdict(q)for q in p.quotes]))
def prepare_grants(e,actions,state,context,allocator_start=None):
 """Prepare grant delegates only;attack consumption remains original callback.

 Positive heal amount is the original healing owner's same-transaction quote.
 Parent must validate/apply that quote;this helper never heals or spends20.
 """
 scope,root,flow,serial,now=_identity(e,context)
 if serial not in(e.generation,e.generation+1):raise layers.LayerRejected('Actual accepted Entry grant cast generation required')
 if context.get('accepted')is not True:raise layers.LayerRejected('Owned accepted Tianxiang cast proposal required')
 if type(state)is not dict:raise layers.LayerRejected('Detached Tianxiang Entry state required')
 _bound(state,scope);_active_guard(e,state,now)
 start=e.serial if allocator_start is None else allocator_start
 if type(start)is not int or not e.serial<=start<=min(0xffffffff,e.serial+8192):raise layers.LayerRejected('Validated original native allocator continuation required')
 out=copy.deepcopy(state);after=start;handled=[];quotes=[]
 for index,a in enumerate(actions):
  if type(a)is not dict:raise layers.LayerRejected('Typed Tianxiang action required')
  if a.get('kind')!='delegate'or a.get('owner')!='native_skill_buff_layers':continue
  op=a.get('operation')
  if op=='tianxiang_attack_cost':continue # never fake the source callback or consume twice
  if op not in('tianxiang_heal_success','tianxiang_umbrella_wuqu'):raise layers.LayerRejected('Unknown125105 grant operation')
  if a.get('buff')!=125105 or a.get('source_root')!=root or a.get('healing_stance')is not False:raise layers.LayerRejected('Actual125105 grant source/stance required')
  values=dict(healing_stance=False)
  if context.get('native_healing_stance')is True:raise layers.LayerRejected('Actual healing stance contradicts125105 reward')
  if op=='tianxiang_heal_success':values['healed_amount']=a.get('quoted_healed_amount')
  event,_=_event(e,context,op,root,**values)
  key=(serial,root,flow,125105);seen=[tuple(r)for r in out.get('_skill_buff_layers',{}).get('receipts',[])]
  new=after if key in seen else after+1
  if not 0<new<=min(0xffffffff,e.serial+8192):raise layers.LayerRejected('Native allocator overflow/continuation bound/no zero buff instance')
  q=layers.plan(e.profile,out,event,now=now,new_instance=new);out=layers.materialize(out,q)
  if not q.duplicate:after=new
  row=out.get('buffs',{}).get(str(e.actor),{}).get('125105')
  if row:row.update(native=False,definition_captured=False)
  quotes.append(q);handled.append(index)
 p=Grants(_SEAL,e,scope,copy.deepcopy(state),out,copy.deepcopy(e.state),e.scope,e.generation,e.serial,after,profile_fingerprint(e.profile),_context_hash(e,context),tuple(handled),tuple(quotes),'')
 return replace(p,signature=_signature(p))

def validate(p,e,state,context):
 if type(p)is not Grants or p.seal is not _SEAL or p.controller is not e or p.signature!=_signature(p):raise layers.LayerRejected('Sealed Tianxiang grant proposal required')
 if e.state!=p.controller_before or e.scope!=p.before_scope or e.generation!=p.generation or e.serial!=p.before_serial or profile_fingerprint(e.profile)!=p.profile_sha256:raise layers.LayerRejected('Original Tianxiang owner/allocator source changed')
 if state!=p.before_state or _context_hash(e,context)!=p.context_hash:raise layers.LayerRejected('Tianxiang detached source/context changed')
 return True

def materialize(state,p):
 if type(p)is not Grants or p.seal is not _SEAL or p.signature!=_signature(p):raise layers.LayerRejected('Sealed Tianxiang grant materialization required')
 return apply(state,make(p.before_state,p.state))
