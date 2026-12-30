"""Exact captured foreign control-Buff consumers,not a Buff producer.

GB uses its own original Other(Category1 or4) predicate. SD's current all-
negative request may clear only three individually source-proved status
definitions. Unknown categories,foreign positive protection,self charge and
uncaptured records remain untouched. Isolated record tests are not evidence
that the current NPC owner already produces these Buffs on a player.
"""
import copy,math
from native_shared_buff_resources import definition
from native_career_mechanic_state import profile_fingerprint

KNOWN={1004:('StatusBind',1),1071:('StatusAirHold',4),11014:('StatusSoar',1)}
RAW_SHA={1004:'bdf35591244875f81fcef7222224293536fa0058bd00d7c05409e408ca573d5b',
 1071:'b3a525ab27a0f727c49b01be09b148819b5b97832e79eb70f1bb0a7589f727d2',
 11014:'651a4b60868e2c14e91618078b7c65f5372265ebb40ef2ac92071887923cb8dc'}
POLICY='captured foreign Bind/AirHold/Soar source-serial-scope-only cleanser;not generic debuff flag interpretation'
def _args(op):return[a['value']for a in op.get('arguments',())]
def _selected(e,g):
 if g not in e.profile.get('_knack_deco_groups',()):return False
 from native_knack_effects import expand_groups
 if not set(expand_groups([g]))<=set(e.profile.get('deco_ids',())):raise ValueError('Actual committed self-condition form required')
 return True
def _record(e,row,scope,now):
 if type(row)is not dict:return None,'Unknown owned Buff record shape'
 until=row.get('until')
 if type(until)not in(int,float)or math.isnan(until):return None,'Unknown Buff lifetime'
 if now>=until:return False,None
 source=row.get('source');serial=row.get('serial')
 if(type(source)is not int or not 0<source<2**64 or((source>>48)&15)not in(1,2)
  or type(serial)is not int or not 0<serial<=0xffffffff):return None,'Exact original Buff source/serial missing'
 layers=row.get('layers')
 if type(layers)is not int or not 0<=layers<2**31:return None,'Exact original Buff layer count missing'
 if layers==0:return False,None
 if source==e.actor:return False,None
 if row.get('native')is not True or row.get('definition_captured')is not True:return None,'Uncaptured original native Buff definition'
 buff=row.get('id')
 if type(buff)is not int or not 0<buff<2**31:return None,'Original Buff ID missing'
 d=definition(buff)
 if(d is None or row.get('group')!=d['group']or row.get('categories')!=d['categories']):return None,'Original fixed Buff definition identity/categories differ'
 if row.get('career_effect_scope')is not None and tuple(row['career_effect_scope'])!=scope:return None,'Original Buff effect scope differs'
 cats=set(d.get('all_categories',d['categories']))
 if row.get('extra_categories_captured')is True:
  if d.get('extra_categories_captured')is not True or set(row.get('effective_categories',()))!=cats:return None,'Original extra-category source differs'
 elif d.get('extra_categories_captured')is True and set(row.get('effective_categories',()))!=cats:return None,'Original record lacks bound extra-category membership'
 return dict(row=row,definition=d,categories=cats,extra_known=d.get('extra_categories_captured')is True),None
def _rows(e,state,context):
 scope=tuple(context.get('scope',()))
 if len(scope)!=4 or scope[0]!=e.actor:return(),('Active original Entry scope required',)
 if scope!=e.scope:
  if not(state or{}).get('buffs'):return(),()
  return(),('Active original Entry scope required',)
 now=context.get('now',e.clock())
 if type(now)not in(int,float)or not math.isfinite(now):raise ValueError('Finite current Buff clock required')
 actual=(state or{}).get('buffs',{}).get(str(e.actor),{})
 if type(actual)is not dict:raise ValueError('Original own Buff dictionary required')
 out=[];unknown=[]
 for key,row in actual.items():
  if type(row)is not dict or str(key)!=str(row.get('id')):
   unknown.append((key,'Original Buff dictionary key/ID differs'));continue
  result,why=_record(e,row,scope,now)
  if result:out.append((key,result))
  elif result is None:unknown.append((key,why))
 return out,tuple(unknown)

def controlled_predicate(e,state,context):
 """Original GB Other Category1/4 membership,not raw DP0 or blanket debuff."""
 rows,unknown=_rows(e,state,context);matches=[];missing=list(unknown)
 for key,r in rows:
  cats=r['categories'];row=r['row']
  if cats&{1,4}:matches.append(dict(record=key,buff=row['id'],serial=row['serial'],source=row['source'],categories=sorted(cats),definition_sha256=r['definition']['raw_sha256']))
  elif not r['extra_known']:missing.append((key,'Original uncaptured CategoryArray may contain1/4'))
 return dict(value=True if matches else None if missing else False,matches=matches,unknown=missing,
  source='original physical13103030 PreCast Other(Category1 or4);same active Entry ledger,not NPC producer recovery')

def facts(e,context,*,state=None):
 if not(e.profile.get('_description_semantics_enabled')is True and e.profile.get('id')==3):return context
 root=context.get('root');fusion=e.profile.get('_fusion',{})
 longtail=root==13130003 and fusion.get('target')==root and fusion.get('effective_serial')
 if not(longtail or root==13103001 and _selected(e,13103030)):return context
 out=copy.deepcopy(context);r=controlled_predicate(e,e.state if state is None else state,context)
 if out.get('controlled')is not True:
  out['controlled']=r['value'];out['source_controlled']=r['value']
 out.setdefault('fact_origins',{})['controlled_buff_predicate']=r
 if longtail:out['fact_origins']['shenlong_controlled']='LOCAL current fusion controlled clause uses retained same-career Other Category1/4 consumer;no new incoming producer'
 return out

def clear_known(e,action,state,context,packets):
 if not(e.profile.get('_description_semantics_enabled')is True and e.profile.get('id')==8
  and action.get('source_root')==19290001 and action.get('all_removable_negative')is True
  and action.get('target')==e.actor and context.get('root')==19290001
  and context.get('phase')==19290001 and context.get('generation')==e.generation+1
  and context.get('event_id')==f'cast:19290001:{context.get("flow")}:{context.get("generation")}'
  and _selected(e,19112100)):return None
 rows,unknown=_rows(e,state,context);removed=[];untouched=[]
 for key,r in rows:
  row=r['row'];buff=row['id'];spec=KNOWN.get(buff)
  if spec is None:untouched.append(dict(buff=buff,reason='No exact negative ModifyStatus source contract'));continue
  status,cat=spec;d=r['definition']
  ops=[op for f in d.get('functions',{}).get('PersistFunc',{}).get('frames',())if not f.get('conditions')for op in f.get('operations',())]
  if(d.get('raw_sha256')!=RAW_SHA[buff]or cat not in r['categories']
   or not any(op.get('operation_name')=='ModifyStatus'and _args(op)==[status,'1']and[a['flag']for a in op['arguments']]==[1,0]for op in ops)):
   untouched.append(dict(buff=buff,reason='Exact original status and category pair not captured'));continue
  from native_buff_protocol import build_buff_remove
  packets.append(build_buff_remove(e.actor,buff,row['serial']))
  del state['buffs'][str(e.actor)][key]
  removed.append(dict(buff=buff,serial=row['serial'],source=row['source'],scope=list(context['scope']),status=status,
   category=cat,definition_sha256=d['raw_sha256'],source_policy=POLICY))
 return dict(removed=removed,unresolved=list(unknown),untouched=untouched,policy=POLICY,
  complete_native_negative_cleanse=False,profile=profile_fingerprint(e.profile),native_producer_recovered=False)
