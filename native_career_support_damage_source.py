"""Two source-specific numeric-only repairs;no invented native callbacks.

Zhuoxingchen has an original positive physical-tip group19180003 in the old
global prefix capture. Zhuifeng lacks such a positive row;its explicit LOCAL
fallback uses only unprojected currently learned Lixian13103001 five words.
Original requested roots,behavior,motion,selection,cost and Knack stay owned.
"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json
from native_career_mechanic_state import profile_fingerprint
from native_entry_skills import damaging

HERE=Path(__file__).resolve().parent
CONFIG={19290001:dict(career=8,leaf=19180003,kind='captured_original_tip'),
        13117001:dict(career=3,leaf=13103001,kind='LOCAL_learned_unprojected')}
MARKER='_local_support_damage_source'
PREFIX='static/feature_resources/runtime_20261029_082307/skills.json'
PREFIX_SHA='a846fa8b1abc1e578dc83afb69212fad519e3ab218ccd640ba586a3fedeb4c2e'
EAGLE_SHA='f576c635e03797bbed363d322a3998896433e66a3d67cba26ecda3ad799af461'

def _sha(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def _current(e,sid):
 rows=[r for r in e.profile['resources']['rows']if r['id']==sid]
 if len(rows)!=1:raise ValueError('Unique current original support numeric row required')
 return rows[0]
@lru_cache(maxsize=1)
def _eagle_json():
 raw=(HERE/PREFIX).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=PREFIX_SHA:raise ValueError('Original eagle prefix capture changed')
 rows=[r for r in json.loads(raw)['rows']if r['id']==19180003]
 if len(rows)!=1 or _sha(rows[0])!=EAGLE_SHA or rows[0]['words'][24:29]!=[2,30,1053609165,1066192077,0]:raise ValueError('Exact original positive eagle group required')
 from native_knack_semantics import resources
 for sid in(19112200,19112300):
  r=resources()['catalog']['definitions'][str(sid)]
  if r['level_group_ids']!=['19180003']or r['level_group_tip_ids']!=['19290001']:raise ValueError('Original eagle physical tip binding changed')
 return json.dumps(rows[0],sort_keys=True,separators=(',',':'))
def eagle_source():return json.loads(_eagle_json())

def project(e,root,row):
 cfg=CONFIG.get(root)
 if(cfg is None or e.profile.get('_description_semantics_enabled')is not True
    or e.profile.get('id')!=cfg['career']or row.get('id')!=root):return row
 if root not in e.profile['skills']or not e.handles(root):raise ValueError('Actual learned requested support-damage root required')
 original=e.row(root);raw=_current(e,root)
 if raw.get('subSkills',{}).get('values')or original.get('subSkills',{}).get('values')or raw.get('logicFunction')not in(None,'0x0',0)or original.get('logicFunction')not in(None,'0x0',0):return row
 if any(original['words'][24:29]):return row
 if cfg['kind']=='captured_original_tip':
  base=eagle_source();source=PREFIX;source_sha=PREFIX_SHA
  policy='LOCAL original captured eagle19180003 numeric-only root projection;original callback not recovered'
 else:
  if cfg['leaf']not in e.profile['skills']or not e.handles(cfg['leaf']):raise ValueError('Actual learned Lixian numeric-only fallback required')
  base=_current(e,cfg['leaf']);source='static/careers/career_runtime_profiles.json';source_sha=hashlib.sha256((HERE/source).read_bytes()).hexdigest()
  policy='LOCAL approved Zhuifeng learned-unprojected Lixian13103001 numeric-only fallback'
 if not damaging(base):raise ValueError('Positive exact support-damage numeric source required')
 meta=dict(root=root,career=cfg['career'],source_root=root if cfg['kind']=='captured_original_tip'else cfg['leaf'],source_leaf=cfg['leaf'],
  policy=policy,source_kind=cfg['kind'],source_row_sha256=_sha(base),source_words24_29=copy.deepcopy(base['words'][24:29]),
  original_sha256=_sha(original),profile_sha256=profile_fingerprint(e.profile),source_file=source,source_file_sha256=source_sha,
  original_callback_restored=False,hidden_skill_learned=False,donor_decorators_copied=False,
  selection_policy='Selected hostile only;original admitted root reach,motion and selection preserved;unknown rectangle width not invented')
 if MARKER in row:
  if row[MARKER]!=meta or row['words'][24:29]!=meta['source_words24_29']:raise ValueError('Support original source changed after projection')
  return row
 if damaging(row):return row
 out=copy.deepcopy(row);out['words'][24:29]=meta['source_words24_29'];out[MARKER]=meta;return out

def selected_only(e,phase,row):
 meta=row.get(MARKER)
 if meta is None:return False
 if phase.get('root')not in CONFIG or phase.get('skill')!=phase['root']or row['id']!=phase['root']or project(e,phase['root'],row).get(MARKER)!=meta:raise ValueError('Actual support-damage original source phase required')
 return True
