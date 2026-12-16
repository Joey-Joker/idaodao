"""LOCAL Shuyu numeric projection from its original own damage-tip group.

Shuyu's native Logic pointer is nonzero but its callback was not captured.
This does not recover that callback. Retain Shuyu root/behavior/selection/CD,
and project only the own positive group's five coefficient words. Three
original physical Decorators bind that group to the Shuyu root tip.
"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json
from native_career_mechanic_state import profile_fingerprint
from native_entry_skills import damaging

ROOT=20007001;DONOR=20007101;CAREER=9
POLICY='LOCAL original captured Shuyu20007101 numeric projection v2'
MARKER='_local_yihua_missing_source';SOURCE='static/feature_resources/runtime_20261029_082307/skills.json'
SOURCE_SHA='a846fa8b1abc1e578dc83afb69212fad519e3ab218ccd640ba586a3fedeb4c2e'
SOURCE_ROW_SHA='7f7a2ad34e36c168c5264f89a816395944d3ad823b06b22ebd5058ad10014db4'
WORDS=(2,5,1049045762,1068037571,0)
HERE=Path(__file__).resolve().parent
def _sha(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def _current(e,sid):return next(r for r in e.profile['resources']['rows']if r['id']==sid)

@lru_cache(maxsize=1)
def _source_json():
 raw=(HERE/SOURCE).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise ValueError('Original Shuyu numeric capture changed')
 rows=[r for r in json.loads(raw)['rows']if r.get('id')==DONOR]
 if len(rows)!=1 or _sha(rows[0])!=SOURCE_ROW_SHA or tuple(rows[0]['words'][24:29])!=WORDS or rows[0]['group_at8']!=DONOR:raise ValueError('Exact original Shuyu positive numeric row required')
 from native_knack_semantics import resources
 definitions=resources()['catalog']['definitions']
 for sid in(20007010,20007020,20007030):
  row=definitions[str(sid)]
  if row['level_group_ids']!=[str(DONOR)]or row['level_group_tip_ids']!=[str(ROOT)]:raise ValueError('Original Shuyu physical damage-tip binding changed')
 return json.dumps(rows[0],sort_keys=True,separators=(',',':'))

def source():return json.loads(_source_json())
def project_plan(e,plan,context):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile.get('id')!=CAREER or plan.get('spell')!=ROOT:return copy.deepcopy(plan)
 if ROOT not in e.profile.get('skills',())or not e.handles(ROOT):raise ValueError('Shuyu original principal must actually be learned')
 original=_current(e,ROOT);raw=e.row(ROOT)
 if original.get('subSkills',{}).get('values')or raw.get('subSkills',{}).get('values'):raise ValueError('Shuyu original closure changed;local missing-source rule must be reviewed')
 if raw.get('words',[])[24:29]!=[2,0,0,0,0]:return copy.deepcopy(plan) # Actual restored source wins.
 if len(plan.get('stages',()))!=1 or plan['stages'][0]['skill']!=ROOT:raise ValueError('Exact original one-stage Shuyu schedule required')
 stage=plan['stages'][0]
 if damaging(stage['row'])and MARKER not in stage['row']:return copy.deepcopy(plan)
 base=source()
 meta=dict(policy=POLICY,root=ROOT,career=CAREER,source_root=ROOT,source_leaf=DONOR,source_row_sha256=_sha(base),source_words24_29=list(WORDS),
  destination_original_words24_29=copy.deepcopy(raw['words'][24:29]),destination_original_sha256=_sha(raw),profile_sha256=profile_fingerprint(e.profile),
  original_logic_pointer=original.get('logicFunction'),original_callback_restored=False,hidden_skill_learned=False,donor_decorators_copied=False,
  source_file=SOURCE,source_file_sha256=SOURCE_SHA,original_tip_decorators=[20007010,20007020,20007030],
  approval='Human approved missing parameters along existing offline rules;original own-group numeric prefix supersedes learned-peer fallback',
  selection_policy='LOCAL exact selected hostile only;original rectangle/cooperator fields retained,fullwidth/direction unavailable;no invented AoE')
 if MARKER in stage['row']:
  if stage['row'][MARKER]!=meta or stage['row']['words'][24:29]!=meta['source_words24_29']:raise ValueError('LOCAL Shuyu projection changed after application')
  return copy.deepcopy(plan)
 out=copy.deepcopy(plan);row=copy.deepcopy(stage['row']);row['words'][24:29]=meta['source_words24_29'];row[MARKER]=meta
 updated=copy.deepcopy(stage);updated.update(row=row,career_local_fallback=True)
 out['stages']=[updated];return out
def selected_only(e,phase,row):
 marker=row.get(MARKER)
 if marker is None:return False
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=CAREER
    or phase.get('root')!=ROOT or phase.get('skill')!=ROOT or row.get('id')!=ROOT
    or marker.get('policy')!=POLICY or marker.get('source_root')!=ROOT or marker.get('source_leaf')!=DONOR
    or row['words'][24:29]!=marker.get('source_words24_29')or marker.get('source_row_sha256')!=_sha(source())
    or marker.get('destination_original_sha256')!=_sha(e.row(ROOT))or marker.get('profile_sha256')!=profile_fingerprint(e.profile)):
  raise ValueError('Exact sealed Shuyu local source/selection policy changed')
 return True
