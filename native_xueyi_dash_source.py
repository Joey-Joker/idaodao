"""Exact captured positive111410351 coefficients for existing dash34 stage.

Prefix capture proves351 exists (not a guessed typo). Original34->35->351
callback/behavior closure is uncaptured. LOCAL projection copies only the
five genuine numeric words into the existing paid34 stage;root/selection/
motion/behavior/CD/learned permissions stay with original owners.
"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json
from native_career_mechanic_state import profile_fingerprint

ROOT=11141034;CHILD=111410351;MARKER='_local_xueyi_dash_source'
SOURCE=Path(__file__).resolve().parent/'static/feature_resources/runtime_20261029_082307/skills.json'
SOURCE_SHA='a846fa8b1abc1e578dc83afb69212fad519e3ab218ccd640ba586a3fedeb4c2e'
WORDS=(14,12,1053179668,1056427737,0)
POLICY='LOCAL captured original351 five numeric words on existing learned34 schedule;original callback/child behavior closure unresolved'
def _hash(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
@lru_cache(maxsize=1)
def source():
 raw=SOURCE.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise ValueError('Original Xueyi dash prefix capture changed')
 rows=[r for r in json.loads(raw)['rows']if r.get('id')==CHILD]
 if(len(rows)!=1 or rows[0]['words'][:4]!=[CHILD,0,CHILD,0]or len(rows[0]['words'])!=32
  or tuple(rows[0]['words'][24:29])!=WORDS):raise ValueError('Exact original111410351 numeric prefix required')
 return copy.deepcopy(rows[0])

def enabled(e,root):return bool(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==11 and root==ROOT and ROOT in e.profile.get('skills',()))
def project_plan(e,plan,context):
 if not enabled(e,plan.get('spell')):return copy.deepcopy(plan)
 captured=source();base=e.row(ROOT)
 if base['words'][24:29]!=[14,0,0,0,0]:return copy.deepcopy(plan)
 if(len(plan.get('stages',()))!=1 or plan['stages'][0]['skill']!=ROOT):raise ValueError('Original one existing dash stage required;no implicit child added')
 stage=plan['stages'][0];row=stage['row']
 if any(row['words'][25:29])and MARKER not in row:return copy.deepcopy(plan)
 meta=dict(policy=POLICY,root=ROOT,coefficient_source_leaf=CHILD,coefficient_source_definition=captured['definition'],
  source_file=str(SOURCE.relative_to(Path(__file__).resolve().parent)),source_file_sha256=SOURCE_SHA,
  source_words24_29=list(WORDS),original_root_words24_29=list(base['words'][24:29]),original_root_sha256=_hash(base),
  profile_sha256=profile_fingerprint(e.profile),original_callback_restored=False,hidden_skill_learned=False,
  original_child_permission_added=False,original_damage_parameter_interpreted=False)
 if MARKER in row:
  if row[MARKER]!=meta or tuple(row['words'][24:29])!=WORDS:raise ValueError('Exact original dash source projection changed')
  return copy.deepcopy(plan)
 out=copy.deepcopy(plan);out['stages'][0]['row']['words'][24:29]=list(WORDS)
 out['stages'][0]['row'][MARKER]=meta;return out

def facts(e,row,context):
 meta=row.get(MARKER)
 if meta is None:return context
 out=copy.deepcopy(context)
 if(not enabled(e,context.get('root'))or row['id']!=ROOT or meta.get('policy')!=POLICY
  or meta.get('source_file_sha256')!=SOURCE_SHA or meta.get('profile_sha256')!=profile_fingerprint(e.profile)
  or meta.get('original_root_sha256')!=_hash(e.row(ROOT))or tuple(row['words'][24:29])!=WORDS):raise ValueError('Actual source-qualified dash coefficient facts required')
 source()
 out.update(xueyi_dash_coefficient_id=CHILD,xueyi_dash_coefficient_verified=True,
  xueyi_dash_coefficient_policy=POLICY)
 return out
