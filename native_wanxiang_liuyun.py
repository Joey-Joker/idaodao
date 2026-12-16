"""Original Liuyun numeric source, four real first-form DEFAULTs/two inputs.

11160603 is positively captured and physically tip-bound to11160601. Only
its five numeric words are projected onto the already-authorized visual02.
No03 learn/issue permission or recovered server callback is asserted.
"""
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json

ROOT=11160601;VISUAL=11160602;NUMERIC=11160603;SECOND=11160604
MARKER='_original_liuyun_numeric_source'
POLICY='LOCAL original physical-tip-bound Liuyun03 numeric projection;four real quarter-second phases v1'
FILE='static/feature_resources/runtime_20261029_082307/skills.json'
FILE_SHA='a846fa8b1abc1e578dc83afb69212fad519e3ab218ccd640ba586a3fedeb4c2e'
@lru_cache(maxsize=1)
def source():
 raw=(Path(__file__).resolve().parent/FILE).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=FILE_SHA:raise ValueError('Original Liuyun prefix capture changed')
 rows=[r for r in json.loads(raw)['rows']if r['id']==NUMERIC]
 if len(rows)!=1 or rows[0]['words'][24:29]!=[14,95,1058642330,1077936128,0]:raise ValueError('Original positive Liuyun03 numeric source required')
 from native_knack_semantics import resources
 d=resources()['catalog']['definitions']['11411100']
 if d['level_group_ids']!=['11160604','11160603','11160607']or d['level_group_tip_ids']!=['11160601']:raise ValueError('Original Liuyun physical source binding changed')
 return json.dumps(rows[0],sort_keys=True,separators=(',',':'))

def enabled(e,root):return e.profile.get('_description_semantics_enabled')is True and e.profile['id']==13 and root==ROOT and ROOT in e.profile['skills']
def project(e,root,row):
 if not enabled(e,root)or row['id']!=VISUAL:return row
 original=e.row(VISUAL)
 if any(original['words'][24:29])or original.get('logicFunction')not in(None,'0x0',0):return row
 original_selection=original['selection'];meta=dict(policy=POLICY,root=ROOT,source_leaf=NUMERIC,
  source_file=FILE,source_file_sha256=FILE_SHA,source_definition=json.loads(source())['definition'],
  source_words24_29=json.loads(source())['words'][24:29],original_selection=copy.deepcopy(original_selection),
  radius_policy='LOCAL existing career circle500cm;original visual selector omits radius',radius_cm=500,
  original_callback_restored=False,hidden_skill_learned=False)
 if MARKER in row:
  if row[MARKER]!=meta or row['words'][24:29]!=meta['source_words24_29']or row['selection'].get('distanceMax')!=500:raise ValueError('Original Liuyun source projection changed')
  return row
 if any(row['words'][24:29]):return row
 out=copy.deepcopy(row);out['words'][24:29]=meta['source_words24_29'];out['selection']['distanceMax']=500;out[MARKER]=meta;return out

def adapt(e,plan,context):
 if not enabled(e,plan['spell']):return plan
 stages=plan['stages'];ids=[s['skill']for s in stages]
 if ids==[SECOND]:return plan # Only actual second-input entry_branch.
 if ids!=[VISUAL,SECOND]:raise ValueError('Original Liuyun two-form source vector required')
 out=copy.deepcopy(plan);base=out['stages'][0]
 if base['row'].get(MARKER)is None:raise ValueError('Original Liuyun numeric source required for schedule')
 out['stages']=[]
 for n in range(1,5):
  s=copy.deepcopy(base);s.update(hold=.5 if n==1 else .25,delay=250 if n==1 else 0,
   open_routine=0x21 if n==1 else 0x101,default_routine=0x101,semantic_ordinal=n,career_minimum_gap=0)
  out['stages'].append(s)
 return out

def tick_claim(e,action,facts):
 if not enabled(e,ROOT)or action.get('kind')!='periodic_area_damage'or action.get('source_root')!=ROOT or action.get('coefficient_from_root')!=VISUAL:return False
 plan=(e.pending or{}).get('plan',{});source=plan.get('_career_sequence')
 from native_career_sequence import Sequence,_SEAL,_payload
 if(type(source)is not Sequence or source.seal is not _SEAL or source.controller is not e
    or source.payload_sha256!=_payload(source)or plan['spell']!=ROOT or plan['generation']!=e.generation
    or tuple(plan['scope'])!=tuple(facts['scope'])or len(plan['stages'])!=4
    or any(s['skill']!=VISUAL or s['row'].get(MARKER)is None for s in plan['stages'])):return False
 owner=getattr(e,'_career_cast_owner',None);paid=owner.casts.get((ROOT,plan['flow']))if owner is not None else None
 return bool(paid and paid.get('charged')and paid.get('entry_controller')==id(e)and paid.get('entry_generation')==e.generation)

def select_targets(owner,e,packet,context,data):
 phase,row,registry,cast,origin=data
 if not enabled(e,phase['root'])or row['id']!=VISUAL:return None
 if project(e,ROOT,row).get(MARKER)!=row.get(MARKER)or MARKER not in row:raise ValueError('Original issued Liuyun source marker required')
 from native_career_target_registry import within
 targets=[];excluded=[]
 for t in within(registry,origin,500):
  if not registry.private and cast['generation_map'].get(t.actor)!=t.generation:excluded.append((t.actor,'not_in_accepted_generation_lock'))
  else:targets.append(t)
 from native_career_description_selection import _result
 return _result(owner,e,packet,context,data,targets,origin,
  dict(shape='LOCAL_Liuyun_original_quarter_second_circle',radius=500,source_leaf=NUMERIC),excluded,policy=POLICY)
