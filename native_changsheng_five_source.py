"""Finite actual-C2S manual combo leases for exact CS5/SD4 source roots.

Tooltip says continuous inputs. The old generic modechain replay is not
proof of one-key official scheduling. Preserve one native stage per genuine
input;allow only its remaining declared inputs inside existing LOCAL3sec
combo window,after previous actual DEFAULT Store and original hold/GCD.
No child C2S permission,automatic extra attack,free root CD reset or fee.
"""
from dataclasses import dataclass,replace
import copy
from native_career_mechanic_state import profile_fingerprint
from native_career_sequence import _sha,_row_stamp

SPECS={(12,11150101):(11150102,11150103,11150104,11150105,11150106),
       (8,19101001):(19101101,19101201,19101301,19101401)}
ATTR='_career_original_manual_chains';POLICY='LOCAL existing3sec cursor/actualC2S CS5 SD4;first original20sCD/MP0,each inputone originalstage,neverautomatic replay'
_SEAL=object()
@dataclass(frozen=True)
class Source:
 seal:object;owner:object;entry:object;cast:object;sequence:object;root:int;flow:int;generation:int;index:int
 scope:tuple;profile:str;session:object;token:object;until:float;eligible_at:float;stage:int;stamp:str;signature:str
 def __deepcopy__(self,memo):return self

def _rows(e):
 if not hasattr(e,ATTR):setattr(e,ATTR,{})
 return getattr(e,ATTR)
def _signature(c):return _sha((id(c.owner),id(c.entry),id(c.cast),c.cast.payload_sha256,id(c.sequence),c.sequence.payload_sha256,c.root,c.flow,c.generation,c.index,c.scope,c.profile,c.session,id(c.token),c.until,c.eligible_at,c.stage,c.stamp,POLICY))
def _spec(e,root):
 if e.profile.get('_description_semantics_enabled')is not True:return None
 own=SPECS.get((e.profile.get('id'),root))
 if own:return own
 from native_career_manual_groups import spec
 group=spec(e,root)
 return tuple(sid for g in group['groups']for sid in g)if group else None

def _phase_done(c):
 e=c.entry;o=c.owner;cast=o.casts.get((c.root,c.flow))
 if not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=c.generation:return False
 for phase in e.issued.values():
  if(phase.get('kind')=='default'and phase.get('root')==c.root and phase.get('flow')==c.flow and phase.get('generation')==c.generation and phase.get('skill')==c.stage and phase.get('done')is True):
   receipt='entry:'+cast['entry_prefix']+f':{phase["ordinal"]}:{phase["skill"]}'
   if c.scope[3]:return receipt in o.store.state.travel['instance']['casts']
   return receipt in o.state['receipts']
 return False

def lease(e,root,scope,now,*,own=None,for_ui=False):
 from native_career_manual_groups import spec,lease as grouped_lease
 if spec(e,root):return grouped_lease(e,root,scope,now,own=own,for_ui=for_ui)
 stages=_spec(e,root);c=_rows(e).get(root)
 if not stages:return None
 resumed=resume_lease(e,root,scope,now,own=own)
 if resumed is not None:return resumed
 if c is None:return None
 try:
  from native_career_cast_bridge import _payload
  from native_career_sequence import _payload as sequence_payload
  if(c.seal is not _SEAL or c.signature!=_signature(c)or c.entry is not e or root not in e.profile.get('skills',())or c.index>=len(stages)-1
   or id(c)in getattr(e,'_career_manual_transferred',{})or c.profile!=profile_fingerprint(e.profile)or c.scope!=tuple(scope)or e.scope!=c.scope or e.generation!=c.generation
   or c.owner.c.active[0].entry_skills is not e or c.owner.c.profile is not e.profile or c.session!=getattr(c.owner.c,'session_nonce',None)
   or not c.owner.active()or not c.owner.c.scene_ready or c.owner.c.npcs.scene!=c.scope[2]or c.owner.store.state.powers[0][0]<=0
   or not c.eligible_at<=now<c.until or c.token not in getattr(e,'_career_action_installed',{})or c.sequence.token not in getattr(e,'_career_sequence_receipts',{})
   or _payload(c.cast)!=c.cast.payload_sha256 or sequence_payload(c.sequence)!=c.sequence.payload_sha256 or _row_stamp(e,root,c.stage)!=c.stamp or not _phase_done(c)):return None
  if own is not None:
   prefix=f'cast:{root}:'
   for tag in own.get('statuses',{}):
    if tag.startswith(prefix):
     try:gen=int(tag.rsplit(':',1)[1])
     except ValueError:return None
     if gen>c.generation:return None
  pending=e.pending
  if pending and now<pending.get('next_at',now):return None
  cursor=e.state.get('combos',{}).get(str(root))
  if not cursor or cursor['index']!=c.index+1 or cursor['until']!=c.until:return None
  return 'actual_manual_chain',dict(until=c.until,next_index=c.index+1,source_flow=c.flow,source_generation=c.generation,policy=POLICY)
 except(ValueError,KeyError,TypeError,AttributeError,IndexError):return None

def recast_actions(e,root,context):
 found=lease(e,root,tuple(context['scope']),e.clock())
 if not found:return[]
 return[dict(kind='owned_recast',skill=root,ignore_own_cooldown=True,preserve_initial_cooldown=True,charge_again=False,
  source_root=root,actual_manual_chain=True,stage_index=found[1]['next_index'],policy=POLICY)]

def adapt(e,plan,context):
 from native_career_manual_groups import spec,adapt as grouped_adapt
 if spec(e,plan['spell']):return grouped_adapt(e,plan,context)
 root=plan.get('spell');stages=_spec(e,root)
 if not stages:return plan
 row=e.row(root)
 if(root not in e.profile.get('skills',())or not e.handles(root)or e.data['entries'][root].get('mode')!='chain'
  or row.get('cdLength')!=20000 or row.get('costMP')!=0 or tuple(row.get('subSkills',{}).get('values',()))!=stages):raise ValueError('Exact original CS5/SD4 manual-root20sec/zeroMP source changed')
 selected=plan.get('stages',())
 if len(selected)!=1 or selected[0]['skill']not in stages:raise ValueError('One actual input must issue exactly one original manual-chain stage')
 index=stages.index(selected[0]['skill']);found=lease(e,root,tuple(context['scope']),e.clock())
 if index and(not found or found[1]['next_index']!=index):raise ValueError('Previous actual chain stage/Store/hold/window required')
 if not index and found:raise ValueError('Actual manual-chain remaining stage cannot restart first input')
 out=copy.deepcopy(plan);out['original_manual_chain']=dict(index=index,root=root,count=len(stages),repeat=bool(index),policy=POLICY)
 if(root==19101001 and index==3 and not any(out['stages'][0]['row']['words'][24:29])):
  # Existing approved pure rule is authoritative;not a new donor policy.
  from native_shendao_mechanics import LOCAL_RULES
  donor=LOCAL_RULES['missing_zhan_fourth_leaf']
  if donor!=19101301 or donor not in stages:raise ValueError('Exact approved fourth slash source changed')
  src=e.row(donor)
  if not any(src['words'][24:29]):raise ValueError('Existing same-root original third numeric missing')
  row=out['stages'][0]['row'];row['words'][24:29]=src['words'][24:29]
  row['_local_career_damage_source']=dict(root=root,skill=donor,
   policy='LOCAL existing missing_zhan_fourth_leaf19101301 numeric only;original19101401 behavior/selection/callback/GCD retained')

 return out

def record_cast(prepared,proposal):
 if prepared is None:return
 e=prepared.cast.controller;root=proposal.get('spell');stages=_spec(e,root)
 from native_career_manual_groups import spec,record_cast as grouped_record
 if spec(e,root):return grouped_record(prepared,proposal)
 if not stages:return
 from native_career_cast_bridge import Commit,_SEAL as CAST_SEAL
 from native_career_sequence import _get,Sequence,_SEAL as SEQ_SEAL
 if type(prepared)is not Commit or prepared.seal is not CAST_SEAL:raise ValueError('Actual manual chain Cast required')
 marker=proposal.get('original_manual_chain');s=_get(proposal)
 if(not marker or type(s)is not Sequence or s.seal is not SEQ_SEAL or s.token not in getattr(e,'_career_sequence_receipts',{})
  or prepared.action.token not in getattr(e,'_career_action_installed',{})or prepared.cast.owner.store.state is not prepared.store):return
 index=marker['index'];st=proposal['stages'][0];cursor=proposal['state'].get('combos',{}).get(str(root))
 if not cursor or cursor['index']!=(index+1)%len(stages):return
 at=prepared.cast.mechanic_context['now'];hold=st.get('hold',.8)
 c=Source(_SEAL,prepared.cast.owner,e,prepared.cast,s,root,proposal['flow'],proposal['generation'],index,tuple(proposal['scope']),profile_fingerprint(e.profile),getattr(prepared.cast.owner.c,'session_nonce',None),prepared.action.token,cursor['until'],at+hold,st['skill'],_row_stamp(e,root,st['skill']),'')
 _rows(e)[root]=replace(c,signature=_signature(c))
 getattr(e,'_career_manual_resumed',{}).pop(root,None)
 cursor=getattr(e,'_career_tick_cursor',None)
 if cursor and tuple(cursor['scope'])==c.scope and cursor['profile']==c.profile and cursor['next_at']>c.eligible_at:e._career_tick_cursor=dict(cursor,next_at=c.eligible_at)

def view_roots(e):
 roots=[]
 for root,c in _rows(e).items():
  if(_spec(e,root)and root in e.profile.get('skills',())and c.entry is e and c.seal is _SEAL
   and c.signature==_signature(c)and c.profile==profile_fingerprint(e.profile)and c.scope==e.scope):roots.append(root)
 return tuple(roots)

def next_due(e,now):
 due=[]
 for c in getattr(e,'_career_manual_resumed',{}).values():
  if c.generation==e.generation and now<c.until:
   due.extend([c.eligible if now<c.eligible else min(now+.25,c.until),c.until])
 for root in view_roots(e):
  c=_rows(e)[root]
  from native_career_manual_groups import spec
  groups=spec(e,root);count=len(groups['groups'])if groups else len(_spec(e,root))
  if c.generation!=e.generation or c.index>=count-1 or now>=c.until:continue
  if now<c.eligible_at:due.append(c.eligible_at)
  elif root not in getattr(e,'_career_recast_views',{}):due.append(min(now+.25,c.until))
  due.append(c.until)
 return min(due)if due else None


def phase_facts(owner,e,phase,row,facts):
 from native_career_manual_groups import spec,phase_facts as grouped_facts
 if spec(e,phase['root']):return grouped_facts(owner,e,phase,row,facts)
 stages=_spec(e,phase['root']);c=_rows(e).get(phase['root'])
 if not stages or c is None:return facts
 from native_career_cast_bridge import _payload
 from native_career_sequence import _payload as sequence_payload
 if(c.seal is not _SEAL or c.signature!=_signature(c)or c.owner is not owner or c.entry is not e
  or c.profile!=profile_fingerprint(e.profile)or c.scope!=tuple(facts['scope'])or c.generation!=e.generation
  or (phase['flow'],phase['generation'],row['id'])!=(c.flow,c.generation,c.stage)
  or not any(p is phase for p in e.issued.values())or c.token not in getattr(e,'_career_action_installed',{})
  or c.sequence.token not in getattr(e,'_career_sequence_receipts',{})or _payload(c.cast)!=c.cast.payload_sha256
  or sequence_payload(c.sequence)!=c.sequence.payload_sha256):raise ValueError('Actual current manual input source required')
 out=copy.deepcopy(facts);out['input_segment']=c.index+1;out['input_phase']=1
 out.setdefault('fact_origins',{})['input_segment']='sealed paid actual manual C2S ordinal;one declared native stage per input'
 if(c.root,c.index,c.stage)==(19101001,3,19101401):
  marker=row.get('_local_career_damage_source')
  if not marker or(marker['root'],marker['skill'])!=(19101001,19101301):raise ValueError('Existing approved fourth numeric projection required')
  out.setdefault('effect_owners',{})['missing_damage']='existing'
  out['fact_origins']['effect_owners.missing_damage']=marker['policy']
 return out


@dataclass(frozen=True)
class Resumed:
 seal:object;source:object;service:object;chain:object;action:object;generation:int;index:int;until:float;eligible:float;signature:str
 def __deepcopy__(self,memo):return self

def _resume_sig(c):return _sha((id(c.source),id(c.service),c.chain,id(c.action),c.generation,c.index,c.until,c.eligible,POLICY))

def transferable(e,scope,now):
 c=_rows(e).get(11150101)
 if not _spec(e,11150101)or c is None:return None
 try:
  from native_career_cast_bridge import _payload
  from native_career_sequence import _payload as spayload
  if(c.seal is not _SEAL or c.signature!=_signature(c)or c.entry is not e or c.generation!=e.generation
   or id(c)in getattr(e,'_career_manual_transferred',{})or c.index>=4 or now>=c.until or c.scope!=tuple(scope)
   or c.profile!=profile_fingerprint(e.profile)or c.session!=getattr(c.owner.c,'session_nonce',None)
   or c.token not in getattr(e,'_career_action_installed',{})or c.sequence.token not in getattr(e,'_career_sequence_receipts',{})
   or _payload(c.cast)!=c.cast.payload_sha256 or spayload(c.sequence)!=c.sequence.payload_sha256 or not _phase_done(c)):return None
  return c
 except(ValueError,KeyError,AttributeError,IndexError):return None

def transfer_installed(c,action):
 e=c.entry
 if(c.seal is not _SEAL or c.signature!=_signature(c)or action.token not in getattr(e,'_career_action_installed',{})
  or action.owner is not c.owner or action.controller is not e or c.owner.store.state is action.before_store):raise ValueError('Actual sameStore manual budget transfer receipt required')
 rows=getattr(e,'_career_manual_transferred',{})
 if id(c)in rows:raise ValueError('Original manual remaining stages already transferred')
 rows[id(c)]=action.token;e._career_manual_transferred=rows
 while len(rows)>128:rows.pop(next(iter(rows)))

def resume_installed(service,chain,source,action,index):
 e=source.entry
 if(action.token not in getattr(e,'_career_action_installed',{})or source.seal is not _SEAL
  or id(source)not in getattr(e,'_career_manual_transferred',{})or not 1<=index<=4):raise ValueError('Actual transferred budget/retake phase Store required')
 now=e.clock();c=Resumed(_SEAL,source,service,chain,action.token,e.generation,index,now+3,now+.8,'');c=replace(c,signature=_resume_sig(c))
 rows=getattr(e,'_career_manual_resumed',{});rows[11150101]=c;e._career_manual_resumed=rows
 e.state.setdefault('combos',{})['11150101']=dict(index=index,until=c.until)
 cursor=getattr(e,'_career_tick_cursor',None)
 if cursor and cursor['next_at']>c.eligible:e._career_tick_cursor=dict(cursor,next_at=c.eligible)

def resume_lease(e,root,scope,now,*,own=None):
 c=getattr(e,'_career_manual_resumed',{}).get(root)
 if c is None:return None
 try:
  s=c.source;c.service.live()
  if(c.seal is not _SEAL or c.signature!=_resume_sig(c)or c.generation!=e.generation or s.scope!=tuple(scope)
   or s.profile!=profile_fingerprint(e.profile)or s.session!=getattr(s.owner.c,'session_nonce',None)
   or c.action not in getattr(e,'_career_action_installed',{})or not c.eligible<=now<c.until
   or e.state.get('combos',{}).get(str(root))!=dict(index=c.index,until=c.until)):return None
  if e.pending and now<e.pending.get('next_at',now):return None
  if own is not None:
   prefix=f'cast:{root}:'
   if any(tag.startswith(prefix)and int(tag.rsplit(':',1)[1])>c.generation for tag in own.get('statuses',{})):return None
  return 'actual_manual_chain_retake',dict(until=c.until,next_index=c.index,source_generation=c.generation,source_flow=s.flow,policy=POLICY)
 except(ValueError,KeyError,TypeError,AttributeError,IndexError):return None


def cast_facts(e,context):
 from native_career_manual_groups import cast_facts as grouped_cast_facts
 return grouped_cast_facts(e,context)

def completion(e,phase,state,context,primary):
 from native_career_manual_groups import completion as grouped_completion
 return grouped_completion(e,phase,state,context,primary)

def source_for_next_input(e,root,context,previous_index=2):
 from native_career_manual_groups import source_for_next_input as grouped_source
 return grouped_source(e,root,context,previous_index)
