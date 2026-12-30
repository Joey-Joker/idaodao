"""Explicit LOCAL numeric-only Wanxiang two missing-root damage repair.

The retained prefixes do not recover either root's original callback/leaf.
Use only the unprojected currently learned11160201 five numeric words;keep
the requested root's behavior,schedule,cost,Knack,selection and motion gate.
This is selected-only until original path width is recovered,not full AoE.
"""
from pathlib import Path
import copy,hashlib,json
from native_career_mechanic_state import profile_fingerprint
from native_entry_skills import damaging

ROOTS=(11160301,11163501);DONOR=11160201;CAREER=13
MARKER='_local_wanxiang_missing_source'
POLICY='LOCAL approved Wanxiang learned-unprojected11160201 numeric-only selected target v1'
SOURCE='static/careers/career_runtime_profiles.json';HERE=Path(__file__).resolve().parent

def _sha(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def _current(e,sid):
 rows=[r for r in e.profile['resources']['rows']if r.get('id')==sid]
 if len(rows)!=1:raise ValueError('Unique unprojected current Wanxiang original source required')
 return rows[0]

def project(e,root,row):
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile.get('id')!=CAREER
    or root not in ROOTS or row.get('id')!=root):return row
 if root not in e.profile.get('skills',())or DONOR not in e.profile['skills']or not e.handles(root)or not e.handles(DONOR):raise ValueError('Actual learned Wanxiang requested and donor roots required')
 original=e.row(root);raw=_current(e,root);base=_current(e,DONOR)
 # Any recovered real source wins;never combine this fallback with it.
 if raw.get('subSkills',{}).get('values')or original.get('subSkills',{}).get('values'):return row
 if raw.get('logicFunction')not in(None,'0x0',0)or original.get('logicFunction')not in(None,'0x0',0):return row
 if any(original['words'][24:29]):return row
 if not damaging(base)or base.get('subSkills',{}).get('values')or base.get('logicFunction')not in(None,'0x0',0):raise ValueError('Original unprojected donor must retain one direct positive source')
 meta=dict(policy=POLICY,root=root,career=CAREER,source_root=DONOR,source_leaf=DONOR,
  source_words24_29=copy.deepcopy(base['words'][24:29]),source_row_sha256=_sha(base),
  destination_original_sha256=_sha(original),destination_original_words24_29=original['words'][24:29],
  profile_sha256=profile_fingerprint(e.profile),original_callback_restored=False,hidden_skill_learned=False,
  donor_decorators_copied=False,source_file=SOURCE,source_file_sha256=hashlib.sha256((HERE/SOURCE).read_bytes()).hexdigest(),
  approval='Human approved missing parameters along existing offline rules;parent explicitly approved learned unprojected11160201 five words',
  selection_policy='LOCAL selected hostile only;root original reach/motion gate retained;unknown path width is not invented and full-path AoE is not restored')
 if MARKER in row:
  if row[MARKER]!=meta or row['words'][24:29]!=meta['source_words24_29']:raise ValueError('Wanxiang numeric source changed after projection')
  return row
 if damaging(row):return row
 out=copy.deepcopy(row);out['words'][24:29]=meta['source_words24_29'];out[MARKER]=meta;return out

def selected_only(e,phase,row):
 meta=row.get(MARKER)
 if meta is None:return False
 root=phase.get('root')
 if root not in ROOTS or phase.get('skill')!=root or row.get('id')!=root or project(e,root,row).get(MARKER)!=meta:raise ValueError('Actual Wanxiang numeric-only issued root required')
 return True

def described_ground_path(authority,action):
 """Exact paid15m dash may use the reviewed flat ground-path reconstruction.

 The original authored multi/vertical curve stays unresolved. This capability
 replaces at most the one owned event31;it never stacks another displacement.
 """
 from native_career_motion_owner import Authority,_SEAL as MOTION_SEAL
 from native_career_cast_bridge import Cast,_SEAL as CAST_SEAL,_payload
 a=authority;e=a.controller
 if(type(a)is not Authority or a.seal is not MOTION_SEAL or a.kind!='phase'
    or a.root!=11163501 or a.skill!=a.root or a.ordinal!=1
    or e.profile['id']!=CAREER or e.profile.get('_description_semantics_enabled')is not True
    or e.authorize(a.packet)is not a.phase):return False
 if(action.get('kind'),action.get('mode'),action.get('distance_cm'),action.get('source_root'))!=('movement','rush_forward',1500,11163501):return False
 c=(a.cast_plan or{}).get('_career_cast')
 if(type(c)is not Cast or c.seal is not CAST_SEAL or c.owner is not a.owner or c.controller is not e
    or c.payload_sha256!=_payload(c)or c.scope!=a.scope or c.generation+1!=a.generation
    or c.profile_sha256!=profile_fingerprint(e.profile)):return False
 if not any(v==action for v in c.batch.actions):return False
 description=json.loads((HERE/'static/skills/description_lua_audit.json').read_bytes())
 rows=[r for r in description['rows']if r.get('id')==a.root]
 if len(rows)!=1 or '向前突进15米距离'not in rows[0]['detailed']:raise ValueError('Original described Wanxiang15m path changed')
 return True
