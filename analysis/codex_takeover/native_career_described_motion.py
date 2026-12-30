"""Three source-qualified fixes on the existing grounded caster-motion owner.

No generic behavior0/alternate-reference/multi-curve relaxation. Metadata
retains original resources and marks current-description reconstruction LOCAL.
Terrain4point CAS,Store receipts and the original31 codec remain their owners.
"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json

ASH=11008005;TALANG=19106001;CLEANSE=11141076;LIYUAN=18106001
SOURCE=Path(__file__).resolve().parent/'static/careers/all_motion_candidate_plan.json'
SOURCE_SHA='b30e6b4ca4b1b42ca7305c5faa866d18614893894f5f2fdd32cc333590ca0424'
POLICY='LOCAL exact current-description grounded motion exceptions v1'
DIRECT_MARKER='_current_shendao_direct_counter_bound'

def adapt_direct_counter(e,plan,context):
 """Before Sequence seal,retain native enums and add LOCAL formula reach."""
 root=19191001
 if not(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==8 and plan.get('spell')==root
  and 19103020 in e.profile.get('_knack_deco_groups',())):return plan
 status=plan['state'].get('career_semantics',{}).get('8',{}).get('statuses',{}).get(f'cast:{root}:{plan["flow"]}:{plan["generation"]}')
 if not status or status.get('branch')!='direct_counter':return plan
 stages=plan['stages'];original=e.row(root)['selection']
 if(len(stages)!=1 or stages[0]['skill']!=root or original['method']!=2 or original['modelType']!=0
  or original['distanceMax']!=0 or stages[0]['row']['selection']!=original
  or stages[0]['row'].get('_local_career_damage_source')!={'root':19170201,'skill':19170201,'policy':'offline-description-entry-sequence-v1'}):
  raise ValueError('Exact original zero-reach direct-counter numeric projection required')
 out=copy.deepcopy(plan);row=out['stages'][0]['row'];row['selection']['distanceMax']=500
 row[DIRECT_MARKER]=dict(root=root,coefficient_root=19170201,maximum_range_cm=500,
  policy=POLICY,original_selection=copy.deepcopy(original),original_native_selector_recovered=False)
 return out

@lru_cache(maxsize=1)
def _captured():
 raw=SOURCE.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise ValueError('Original described motion capture changed')
 rows={r['skill']:r for r in json.loads(raw)['rows']if r['skill']in(TALANG,CLEANSE,LIYUAN)}
 if set(rows)!={TALANG,CLEANSE,LIYUAN}:raise ValueError('Exact original motion rows required')
 sd=rows[TALANG];xy=rows[CLEANSE]
 if(sd['behavior']!=19106101 or sd['status']!='excluded'or len(sd['events'])!=1):raise ValueError('Original Talang movement shape changed')
 ev=sd['events'][0]
 expected=dict(group='attacker',usage=1,strikeType=0,caseType=0,type=6,enabled=1,dashType=5,target=1,
  distance=1300,refPosType=1,rotateAngle=0,verticalApproach=0,verticalToTarget=0)
 if any(ev.get(k)!=v for k,v in expected.items()):raise ValueError('Exact original Talang alternate-reference dash required')
 if(xy['behavior']!=CLEANSE or xy['status']!='excluded'or len(xy['events'])!=2):raise ValueError('Original Xueyi planar movement groups changed')
 for ev,length in zip(xy['events'],(-700,-200)):
  expected=dict(group='attacker',usage=1,strikeType=0,caseType=0,type=5,enabled=1,
   length=length,height=0,dynamicCurve=0,lastCurveInDynamic=0,scaleRatio=0)
  if any(ev.get(k)!=v for k,v in expected.items()):raise ValueError('Exact original two nonvertical Xueyi retreats required')
 zw=rows[LIYUAN]
 if zw['behavior']!=181060 or zw['reasons']!=['dash_rotated_direction'] or len(zw['events'])!=1:
  raise ValueError('Exact original Liyuan backstep behavior required')
 ev=zw['events'][0]
 expected=dict(group='attacker',usage=1,strikeType=0,caseType=0,type=6,enabled=1,
  dashType=5,target=1,distance=400,rotateAngle=180,verticalApproach=0,verticalToTarget=0,refPosType=0)
 if any(ev.get(k)!=v for k,v in expected.items()):raise ValueError('Exact original Liyuan flat rotated dash required')
 return copy.deepcopy(rows)

def sources():return copy.deepcopy(_captured())

def liyuan_backstep():
 row=_captured()[LIYUAN]
 event=row['events'][0]
 return row['behavior'],event['distance'],event['rotateAngle']

def first_cast_ordinal(e,plan):
 """Pure layout choice;caller must still validate the actual sealed Cast."""
 if not(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==6 and plan.get('spell')==ASH):return 1
 stages=plan.get('stages',())
 manual=plan.get('original_manual_chain')
 if manual and manual['index']>0:return 1
 if(len(stages)<2 or [s.get('skill')for s in stages[:2]]!=[11008000,11008001]
  or stages[0]['row'].get('behaviorID')!=0 or stages[1]['row'].get('behaviorID')!=11008001
  or e.row(11008000).get('behaviorID')!=0 or e.row(11008001).get('behaviorID')!=11008001):
  raise ValueError('Exact original Ash behavior0 marker then first real behavior required')
 # The marker remains first in the original skill chain;only the one motion
 # capability is routed to the first genuinely authored behavior at ordinal2.
 return 2

def _cast(a):
 from native_career_motion_owner import _authority
 _authority(a)
 if a.kind!='phase':return None
 e=a.controller;plan=(e.pending or{}).get('plan',{});p=plan.get('_career_cast')
 from native_career_cast_bridge import Cast,_SEAL,_payload
 from native_career_mechanic_state import profile_fingerprint
 if(type(p)is not Cast or p.seal is not _SEAL or p.owner is not a.owner or p.controller is not e
  or p.payload_sha256!=_payload(p)or p.scope!=a.scope or p.generation+1!=a.generation
  or p.profile_sha256!=profile_fingerprint(e.profile)or plan.get('spell')!=a.root
  or plan.get('flow')!=a.flow or plan.get('generation')!=a.generation
  or a.ordinal!=first_cast_ordinal(e,plan)):raise ValueError('Exact paid Cast first physical DEFAULT source required')
 return p

def ground_spec(a,action):
 """Only two exact paid original actions may bypass their captured exclusion."""
 from native_yihua_return_owner import ground_spec as yihua_return_ground
 returned=yihua_return_ground(a,action)
 if returned is not None:return returned
 from native_yihua_description_source import ground_spec as yihua_ground
 yihua=yihua_ground(a,action)
 if yihua is not None:return yihua
 from native_tianxiang_current_source import ground_spec as tianxiang_ground
 tianxiang=tianxiang_ground(a,action)
 if tianxiang is not None:return tianxiang
 e=a.controller
 if not(e.profile.get('_description_semantics_enabled')is True and(e.profile['id'],a.root)in((8,TALANG),(11,CLEANSE))):return None
 if a.skill!=a.root or a.ordinal!=1:return None
 p=_cast(a)
 if p is None:return None
 rows=sources();row=rows[a.root]
 if a.behavior!=row['behavior']:raise ValueError('Described original movement behavior changed')
 if a.root==TALANG:
  matches=[v for v in p.batch.actions if v.get('kind')=='delegate_motion'and v.get('skill')==TALANG
   and v.get('centimeters')==1500 and v.get('source')=='current_description_original_motion_owner']
  if(len(matches)!=1 or action!=matches[0]or action.get('source_root')!=TALANG):raise ValueError('Actual current Talang1500cm Cast action required')
  return dict(signed_distance_cm=1500,source_root=TALANG,source_file=str(SOURCE.name),source_sha256=SOURCE_SHA,
   original_behavior=19106101,original_distance_cm=1300,original_ref_position_type=1,
   policy=POLICY+';LOCAL current-description15m forward replaces original1300 alternate-ref1;not original alternate reference physics',
   allow_exact_excluded=True,native_arrival_verified=False)
 matches=[v for v in p.batch.actions if v.get('kind')=='delegate_mechanic'and v.get('feature')=='cleanse.backstep'
  and v.get('source_root')==CLEANSE]
 if(len(matches)!=1 or action!=dict(matches[0],kind='movement',mode='retreat')
  or type(matches[0].get('motion_token'))is not str):raise ValueError('Actual current Xueyi owned cleanse/backstep Cast action required')
 return dict(signed_distance_cm=-900,source_root=CLEANSE,source_file=str(SOURCE.name),source_sha256=SOURCE_SHA,
  original_behavior=CLEANSE,original_signed_lengths=[-700,-200],
  original_timing=[dict(leftTime=v['leftTime'],duration=v['duration'])for v in row['events']],
  timing_recovered=False,
  policy=POLICY+';LOCAL concatenate original planar-700/-200 to one grounded900cm retreat;original1.3s/1.2s and3s/.5s group timing retained as evidence,not replayed',
  allow_exact_excluded=True,native_arrival_verified=False)

def select_direct_counter(owner,e,packet,context,data):
 """Only Qisha's actual selected target;native model0 is never redefined."""
 root=19191001
 if not(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==8
  and data[0].get('root')==root and 19103020 in e.profile.get('_knack_deco_groups',())):return None
 from native_career_area_owner import _phase,TargetSet,_SEAL,_cast_stamp,_payload
 from native_career_cast_bridge import Cast,_SEAL as CAST_SEAL,_payload as cast_payload
 from native_career_mechanic_state import profile_fingerprint
 from native_career_target_registry import selected
 from dataclasses import replace
 import math
 fresh=_phase(owner,e,packet,context)
 if fresh is None or fresh[0]is not data[0]or fresh[1]!=data[1]or fresh[2:]!=data[2:]:raise ValueError('Actual current original direct-counter DEFAULT source required')
 phase,row,registry,cast,origin=data;p=(e.pending or{}).get('plan',{}).get('_career_cast')
 if(type(p)is not Cast or p.seal is not CAST_SEAL or p.owner is not owner or p.controller is not e
  or p.payload_sha256!=cast_payload(p)or p.scope!=registry.scope or p.generation+1!=phase['generation']
  or p.profile_sha256!=profile_fingerprint(e.profile)or phase['skill']!=root or phase['ordinal']!=1
  or row.get('_local_career_damage_source')!={'root':19170201,'skill':19170201,'policy':'offline-description-entry-sequence-v1'}
  or row['words'][24:29]!=e.row(19170201)['words'][24:29]
  or row['selection']!=dict(e.row(root)['selection'],distanceMax=500)
  or row.get(DIRECT_MARKER)!={'root':root,'coefficient_root':19170201,'maximum_range_cm':500,
   'policy':POLICY,'original_selection':e.row(root)['selection'],'original_native_selector_recovered':False}):
  raise ValueError('Exact current learned19170201 coefficient projection/direct-counter Cast required')
 actions=[v for v in p.batch.actions if v.get('kind')=='entry_branch'and v.get('stage')=='eagle_counter'
  and v.get('source_root')==root and v.get('local_coefficient_root')==19170201]
 ns=e.state.get('career_semantics',{}).get('8',{});status=ns.get('statuses',{}).get(f'cast:{root}:{phase["flow"]}:{phase["generation"]}')
 if len(actions)!=1 or not status or status.get('branch')!='direct_counter'or not e.clock()<status['until']:
  raise ValueError('Actual current Qisha direct-counter branch receipt required')
 target=cast['request']['selected_target_id'];targets=[];excluded=[]
 if target:
  t=selected(registry,target)
  if context.get('target')!=target or p.original_context.get('target')!=target:raise ValueError('Original selected direct-counter target changed')
  if t.physical[3]!=origin[3]or math.dist(origin[:3],t.physical[:3])>500:excluded.append((target,'outside_LOCAL_existing_counter500cm'))
  elif not registry.private and cast.get('generation_map',{}).get(target)!=t.generation:excluded.append((target,'not_in_original_accepted_generation_lock'))
  else:targets.append(t)
 receipt='entry:'+cast['entry_prefix']+f':{phase["ordinal"]}:{phase["skill"]}'
 receipts=owner.context['casts']if registry.private else owner.state['receipts']
 if receipt in receipts:raise ValueError('Direct-counter phase already committed')
 geom=dict(policy=POLICY,source_root=root,source_skill=root,shape='LOCAL_current_Qisha_direct_counter_selected_only',
  maximum_range_cm=500,coefficient_leaf=19170201,original_method=2,original_model=0,
  original_selector_recovered=False,damage_authority_granted=False,
  note='LOCAL existing500cm counter bound;only original explicit selected target;no fabricated area or enemy')
 value=TargetSet(_SEAL,owner,e,packet,phase,cast,copy.deepcopy(context),profile_fingerprint(e.profile),
  _cast_stamp(cast),geom,origin,tuple(targets),tuple(excluded),receipt,'')
 return replace(value,payload_sha256=_payload(value))
