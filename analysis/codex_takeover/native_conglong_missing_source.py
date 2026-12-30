"""Approved LOCAL missing Fenglang coefficient and described target circle.

The shipped principal's direct numeric fields are zero. A retained original
prefix proves11126007's numeric row and original physical Deco tip bindings
connect that group to11126001. Copy only those five words;the callback/child
schedule remains uncaptured. Keep Fenglang behavior,fees,gates,and Knack.
"""
import copy,hashlib,json,math
from pathlib import Path
from functools import lru_cache
from native_career_mechanic_state import profile_fingerprint

ROOT=11126001;CHILD=11126007;CAREER=10
MARKER='_local_conglong_missing_source'
POLICY='LOCAL original captured Fenglang11126007 numeric projection and described circle500 v2'
SOURCE=Path(__file__).resolve().parent/'static/feature_resources/runtime_20261029_082307/skills.json'
SOURCE_SHA='a846fa8b1abc1e578dc83afb69212fad519e3ab218ccd640ba586a3fedeb4c2e'
SOURCE_ROW_SHA='21ffacdaf23ed4ddbd93f3a4e446b7d4ee4fbba45a5a7ed7b8115555d6a016f1'
WORDS=(13,8,1055689540,1058264842,0)

def _sha(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()

@lru_cache(maxsize=1)
def source():
 raw=SOURCE.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise ValueError('Original Fenglang numeric capture changed')
 rows=[r for r in json.loads(raw)['rows']if r.get('id')==CHILD]
 if len(rows)!=1 or _sha(rows[0])!=SOURCE_ROW_SHA or tuple(rows[0]['words'][24:29])!=WORDS:raise ValueError('Exact original Fenglang positive numeric row required')
 from native_knack_semantics import resources
 definitions=resources()['catalog']['definitions']
 for gid in(11111009,11111008,11111006):
  row=definitions[str(gid)]
  if row['level_group_ids']!=[str(CHILD)]or row['level_group_tip_ids']!=[str(ROOT)]:raise ValueError('Original Fenglang physical damage-tip binding changed')
 return copy.deepcopy(rows[0])

def project(e,root,row):
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile.get('id')!=CAREER
    or root!=ROOT or row['id']!=ROOT):return row
 if ROOT not in e.profile['skills']or not e.handles(ROOT):raise ValueError('Fenglang original principal must actually be learned')
 original=e.row(ROOT);base=source()
 if original['words'][24:29]!=[13,0,0,0,0]:return row
 if original.get('subSkills',{}).get('values')or original.get('logicFunction')not in(None,'0x0',0):raise ValueError('Fenglang original callback restored;local source needs review')
 meta=dict(policy=POLICY,root=ROOT,source_root=ROOT,source_leaf=CHILD,
  original_sha256=_sha(original),source_row_sha256=_sha(base),source_words=base['words'][24:29],
  profile_sha256=profile_fingerprint(e.profile),original_callback_restored=False,
  donor_decorators_copied=False,hidden_skill_learned=False,radius_cm=500,
  source_file=str(SOURCE.relative_to(Path(__file__).resolve().parent)),source_file_sha256=SOURCE_SHA,
  anchor_reach=original['selection']['distanceMax'],
  selection_source='existing Conglong POLICY_VALUES.area_fallback_radius_cm=500;current description selected-target circle')
 if row.get(MARKER):
  if row[MARKER]!=meta or row['words'][24:29]!=meta['source_words']:raise ValueError('Fenglang local source changed')
  return row
 if any(row['words'][25:29]):return row
 out=copy.deepcopy(row);out['words'][24:29]=list(meta['source_words']);out[MARKER]=meta
 out['selection']['distanceMax']=meta['anchor_reach']+meta['radius_cm']
 return out

def selection(owner,e,packet,context,data):
 phase,row,registry,cast,origin=data
 meta=row.get(MARKER)
 if meta is None:return None
 if phase['root']!=ROOT or project(e,ROOT,row).get(MARKER)!=meta:raise ValueError('Actual Fenglang issued source required')
 from native_career_target_registry import selected,within
 from native_career_area_owner import TargetSet,_SEAL,_cast_stamp,_payload
 from dataclasses import replace
 actor=context.get('target')
 if not actor:raise ValueError('Fenglang selected hostile required')
 center=selected(registry,actor).physical
 maximum=meta['anchor_reach']
 if center[3]!=origin[3]or math.dist(center[:3],origin[:3])>maximum:raise ValueError('Fenglang selected center outside original reach')
 targets=[];excluded=[]
 for target in within(registry,center,meta['radius_cm']):
  if not registry.private and cast['generation_map'].get(target.actor)!=target.generation:
   excluded.append((target.actor,'not_in_accepted_generation_lock'));continue
  targets.append(target)
 targets.sort(key=lambda t:t.actor);excluded.sort()
 receipt='entry:'+cast['entry_prefix']+f':{phase["ordinal"]}:{phase["skill"]}'
 receipts=owner.context['casts']if registry.private else owner.state['receipts']
 if receipt in receipts:raise ValueError('Fenglang actual phase already receipted')
 geometry=dict(shape='LOCAL described selected-target circle',center=center,range=500,
  source_root=ROOT,source_skill=row['id'],policy=POLICY,damage_authority_granted=False)
 p=TargetSet(_SEAL,owner,e,packet,phase,cast,copy.deepcopy(context),profile_fingerprint(e.profile),
  _cast_stamp(cast),geometry,origin,tuple(targets),tuple(excluded),receipt,'')
 return replace(p,payload_sha256=_payload(p))
