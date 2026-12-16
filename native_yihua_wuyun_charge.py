"""LOCAL,source-qualified Wuyun third/fourth actual-input interval proxy.

Original literals remain evidence,including tier7's0.4. The explicitly
authorized LOCAL damage rule is1+max(original literals through current tier).
It is not original server Mul,native held input,or native Buff20003032.
Only the fourth genuine input may use it;no writer,cost,learn or extra hit.
"""
from dataclasses import dataclass,replace
from functools import lru_cache
import copy,math
from native_career_sequence import _sha,_row_stamp
from native_career_mechanic_state import profile_fingerprint
from native_career_target_registry import bind,selected

ROOT=20001001;THIRD=20001401;FOURTH=20001501;BUFF=20003032
STAGES=(20001101,20001301,20001401,20001501,20001601)
LITERALS=('0.2','0.25','0.3','0.35','0.4','0.45','0.4','0.5','0.6','0.8','1')
MARKER='_local_yihua_wuyun_charge';ATTR='_career_yihua_wuyun_charge';_SEAL=object()
POLICY='LOCAL Wuyun real3accepted->4input elapsed/3000ms11tiers;1+prefixmax original literals;not nativeMul/held/stackwire'

def enabled(e):return e.profile.get('id')==9 and e.profile.get('_description_semantics_enabled')is True
def _number(v):
 if type(v)not in(int,float)or not math.isfinite(v)or not 0<=v<2**53:raise ValueError('Actual finite Wuyun input clock required')
 return v
@lru_cache(maxsize=1)
def source():
 from native_entry_skills import resources,COMBO_WINDOW
 from native_career_enhancements import resources as enhancement
 from native_shared_buff_resources import material
 rows=resources()['rows'];root=rows[ROOT];fourth=rows[FOURTH]
 if(tuple(root['subSkills']['values'])!=STAGES or root['cdLength']!=20000 or root['costMP']!=0 or COMBO_WINDOW!=3.):raise ValueError('Original five-input root/known LOCAL3sec cursor changed')
 full=enhancement()['definitions']
 for index,sid in enumerate(STAGES,1):
  group=full[str(sid)]['group']
  if(group['id']!=ROOT or group['type']!=7 or group['sequence_number']!=index):raise ValueError('Original Wuyun MULTI SN1..5 changed')
 frames=fourth['functions']['PreCastFunc']['frames']
 if len(frames)!=11:raise ValueError('Exact original11 charge conditions required')
 for index,(frame,literal)in enumerate(zip(frames,LITERALS),1):
  operations=frame['operations']
  if(len(operations)!=1 or operations[0]['operation_name']!='ModifyEventSkill'
   or[a['value']for a in operations[0]['arguments']]!=['TotalDamage','Mul',literal,'None','0']
   or[a['flag']for a in operations[0]['arguments']]!=[1,1,0,0,0]):raise ValueError('Original Wuyun charge literal/flags changed')
  wanted=[('IsHaveBuff',['EventSource','ID',str(BUFF),'Stack',str(index),'Source','All','>=','0','True'])]
  if index<11:wanted.extend([('IsHaveBuff',['EventSource','ID',str(BUFF),'Stack',str(index+1),'Source','All','>=','0','True']),('Not',[]),('And',[])])
  if[(c['operation_name'],[a['value']for a in c['arguments']])for c in frame['conditions']]!=wanted:raise ValueError('Original Wuyun charge branch bounds changed')
 buff=material(BUFF)['definition']
 if not buff or buff['maxStack']!=11 or buff['raw_sha256']!='ca17a4e0afcf915851ac3c78e566e24e1ce2955070abda32db72c663beb5b3e7':raise ValueError('Exact original charge11 Buff definition required')
 return _sha((root,fourth['functions']['PreCastFunc'],buff['raw_sha256'],LITERALS,POLICY))

def tier_quote(elapsed_ms):
 elapsed_ms=_number(elapsed_ms);tier=min(11,1+math.floor(min(elapsed_ms,3000.)*11/3000.))
 raw=float(LITERALS[tier-1]);effective=max(map(float,LITERALS[:tier]))
 return dict(elapsed_ms=elapsed_ms,tier=tier,original_literal=LITERALS[tier-1],raw_value=raw,effective_value=effective,damage_factor=1+effective,policy=POLICY)

@dataclass(frozen=True)
class Charge:
 seal:object;key:str;entry:object;owner:object;previous:object;previous_signature:str;scope:tuple;profile:str;nonce:object
 flow:int;generation:int;target:int;target_generation:int;target_lifetime:tuple;accepted_at:float;third_at:float;elapsed_ms:float;tier:int;literal:str;factor:float;row_stamp:str;source_sha:str;signature:str
 def __deepcopy__(self,memo):return self
@dataclass(frozen=True)
class Activation:
 seal:object;charge:Charge;fourth:object;signature:str
 def __deepcopy__(self,memo):return self
def _signature(c):
 return _sha((c.key,id(c.entry),id(c.owner),id(c.previous),c.previous_signature,c.scope,c.profile,c.nonce,c.flow,c.generation,c.target,c.target_generation,
  c.target_lifetime,c.accepted_at,c.third_at,c.elapsed_ms,c.tier,c.literal,c.factor,c.row_stamp,c.source_sha,POLICY))
def _activation(c):return _sha((c.charge.signature,id(c.fourth),c.fourth.signature))
def _service(e):
 s=getattr(e,ATTR,None)
 if s is None:s=dict(pending={},active={});setattr(e,ATTR,s)
 return s
def _marker(c):return dict(key=c.key,root=ROOT,skill=FOURTH,flow=c.flow,generation=c.generation,elapsed_ms=c.elapsed_ms,tier=c.tier,original_literal=c.literal,damage_factor=c.factor,policy=POLICY,native_buff_emitted=False)
def _lifetime(t):return(t.actor,t.generation,t.before.get('point_id'),t.before.get('template_id'),t.before.get('row',{}).get('boss_id'))

def project_plan(e,plan,context,previous_source=None):
 if not enabled(e)or plan.get('spell')!=ROOT:return plan
 mark=plan.get('original_manual_chain',{})
 if mark.get('index')!=3:return plan
 import native_changsheng_five_source as manual
 actual=manual.source_for_next_input(e,ROOT,context,previous_index=2)
 previous=actual if previous_source is None else previous_source
 if(actual is None or previous is not actual or type(previous)is not manual.Source or previous.seal is not manual._SEAL
  or previous.signature!=manual._signature(previous)or previous.stage!=THIRD
  or type(previous.session)is not str or not previous.session
  or previous.session!=getattr(previous.owner.c,'session_nonce',None)):raise ValueError('Actual third paid/settled manual Source and next-input admission required')
 if(len(plan.get('stages',()))!=1 or plan['stages'][0]['skill']!=FOURTH or plan['stages'][0]['row']['id']!=FOURTH
  or plan.get('generation')!=e.generation+1 or tuple(plan.get('scope',()))!=previous.scope):raise ValueError('Exact fourth real input plan required')
 owner=previous.owner;target=selected(bind(owner,e,context),context.get('target'));now=_number(e.clock())
 third=_number(previous.cast.mechanic_context['now']);elapsed=(now-third)*1000
 if elapsed<0:raise ValueError('Actual third/fourth monotonic clock moved backwards')
 key='wuyun-charge:'+_sha((id(e),previous.signature,plan['flow'],plan['generation'],previous.scope,previous.session))
 service=_service(e);c=service['pending'].get(key)
 if c is None:
  q=tier_quote(elapsed);c=Charge(_SEAL,key,e,owner,previous,previous.signature,previous.scope,profile_fingerprint(e.profile),previous.session,
   plan['flow'],plan['generation'],target.actor,target.generation,_lifetime(target),now,third,elapsed,q['tier'],q['original_literal'],q['damage_factor'],_row_stamp(e,ROOT,FOURTH),source(),'')
  c=replace(c,signature=_signature(c));service['pending'][key]=c
  while len(service['pending'])>64:
   old=next(iter(service['pending']));service['pending'].pop(old);service['active'].pop(old,None)
 if(c.signature!=_signature(c)or c.previous is not previous or(c.target,c.target_generation,c.target_lifetime)!=(target.actor,target.generation,_lifetime(target))):raise ValueError('One fourth request cannot change its frozen charge source/target')
 out=copy.deepcopy(plan);out['stages'][0]['row'][MARKER]=_marker(c);return out

def record_cast(prepared,proposal):
 if prepared is None:return
 e=prepared.cast.controller
 if not enabled(e)or proposal.get('spell')!=ROOT:return
 stages=proposal.get('stages',());marker=stages[0]['row'].get(MARKER)if len(stages)==1 else None
 if marker is None:return
 import native_changsheng_five_source as manual
 from native_career_cast_bridge import Commit,_SEAL as CAST_SEAL
 c=_service(e)['pending'].get(marker.get('key'));current=manual._rows(e).get(ROOT)
 if(type(prepared)is not Commit or prepared.seal is not CAST_SEAL or c is None or marker!=_marker(c)
  or c.signature!=_signature(c)or current is None or current.index!=3 or current.stage!=FOURTH
  or current.cast is not prepared.cast or current.sequence.plan['stages'][0]['row'].get(MARKER)!=marker
  or current.signature!=manual._signature(current)or current.token not in getattr(e,'_career_action_installed',{})
  or current.sequence.token not in getattr(e,'_career_sequence_receipts',{})or current.owner.store.state is not prepared.store
  or current.flow!=c.flow or current.generation!=c.generation or current.scope!=c.scope or current.profile!=c.profile or current.session!=c.nonce):
  raise ValueError('Original same-Store installed fourth manual Source required to activate charge')
 a=Activation(_SEAL,c,current,'');a=replace(a,signature=_activation(a));service=_service(e)
 old=service['active'].get(c.key)
 if old is not None:
  if old.fourth is not current:raise ValueError('Charge cannot bind two fourth accepted owners')
  return
 service['active'][c.key]=a

def phase_context(e,phase,row,context):
 marker=row.get(MARKER)
 if marker is None:return context
 if phase.get('kind')!='default':return context
 import native_changsheng_five_source as manual
 from native_career_sequence import PhaseSource,_SEAL as SEQ_SEAL,resolve_phase_row
 active=_service(e)['active'].get(marker.get('key'))
 if type(active)is not Activation or active.seal is not _SEAL or active.signature!=_activation(active):raise ValueError('Actual fourth Store-installed frozen charge required')
 c=active.charge;current=manual._rows(e).get(ROOT);source_phase=phase.get('career_sequence')
 if(c.seal is not _SEAL or c.signature!=_signature(c)or c.entry is not e or current is not active.fourth or marker!=_marker(c)
  or c.profile!=profile_fingerprint(e.profile)or c.nonce!=getattr(c.owner.c,'session_nonce',None)or c.scope!=e.scope
  or c.generation!=e.generation or c.source_sha!=source()or c.row_stamp!=_row_stamp(e,ROOT,FOURTH)
  or type(source_phase)is not PhaseSource or source_phase.seal is not SEQ_SEAL or source_phase.sequence is not current.sequence
  or(phase['root'],phase['skill'],phase['flow'],phase['generation'])!=(ROOT,FOURTH,c.flow,c.generation)
  or row['id']!=FOURTH or not any(p is phase for p in e.issued.values())or phase.get('done')is True
  or phase.get('valid')is not True or e.clock()>_number(phase.get('expires'))
  or current.signature!=manual._signature(current)or current.token not in getattr(e,'_career_action_installed',{})
  or current.sequence.token not in getattr(e,'_career_sequence_receipts',{})):
  raise ValueError('Current exact fourth original DEFAULT charge source changed')
 from native_career_manual_groups import _live as current_manual_source
 current_manual_source(e,current) # No old third cursor/expiry re-evaluation.
 if resolve_phase_row(e,phase,context)!=row:raise ValueError('Actual original charged fourth row differs')
 target=selected(bind(c.owner,e,context),context.get('target'))
 if(target.actor,target.generation,_lifetime(target))!=(c.target,c.target_generation,c.target_lifetime):raise ValueError('Fourth actual accepted target lifetime changed')
 old=context.get('sequence_damage_multiplier',1.)
 if type(old)not in(int,float)or not math.isfinite(old)or not 0<=old<=1000:raise ValueError('Existing source damage multiplier invalid')
 prior=context.get('wuyun_charge')
 if prior is not None:
  base=context.get('wuyun_charge_base_multiplier')
  if(prior!=_marker(c)or type(base)not in(int,float)or not math.isfinite(base)or not 0<=base<=1000
   or old!=base*c.factor):raise ValueError('Previously bound fourth charge context changed')
  return copy.deepcopy(context)
 if old*c.factor>1000:raise ValueError('Combined source damage multiplier invalid')
 out=copy.deepcopy(context);out['sequence_damage_multiplier']=old*c.factor
 out['wuyun_charge']=_marker(c);out['wuyun_charge_base_multiplier']=old;out.setdefault('fact_origins',{})['wuyun_charge']=POLICY
 return out
