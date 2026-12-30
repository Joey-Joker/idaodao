"""Source-bound Tianxiang treatment driver with explicit offline scheduling.

The original Buff SkillOut callbacks identify each child. Saved32-word rows
prove healing coefficients only;their selection,behavior and eight callbacks
were not captured. Use the original entry selection and an explicitly reused
same-career healing clip. No child is learned or accepted directly from C2S.
"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json
HERE=Path(__file__).resolve().parent
IDS=(12106101,12106301,12106401)
POLICY='offline-original-tianxiang-buff-driver-three-step-v1'
FUNCTIONS=('CostExtraFunc','NeedsCostExtraFunc','NeedsStatusFunc','SelectPositionFunc','OnLearnFunc','PreCastFunc','LogicFunc','ShowInDynamicFunc')

@lru_cache(maxsize=1)
def material():
    path=HERE/'static/feature_resources/runtime_20261029_082307/skills.json'
    raw=path.read_bytes();saved=json.loads(raw);index={r['id']:r for r in saved['rows']}
    rows={s:copy.deepcopy(index[s])for s in IDS}
    if any(len(r['words'])!=32 or r['words'][0]!=s for s,r in rows.items()):raise ValueError('Original treatment prefix mismatch')
    from native_shared_buff_resources import definition
    for buff,child in((121060,12106101),(121062,12106301),(121063,12106401)):
        original=definition(buff)
        calls=[op for frame in(original or{}).get('functions',{}).get('SkillOutFunc',{}).get('frames',[])
            for op in frame['operations']if op['operation_name']=='CastSkill'
            and [a['value']for a in op['arguments']][2]==str(child)]
        if len(calls)!=1:raise ValueError('Exact original treatment Buff cast edge missing')
    return dict(rows=rows,source=str(path.relative_to(HERE)),sha256=hashlib.sha256(raw).hexdigest(),policy=POLICY)

def rows(profile,entry):
    if profile['id']!=7:return {}
    out={};source=material()
    for sid,prefix in source['rows'].items():
        r=copy.deepcopy(entry);r.update(copy.deepcopy(prefix));r.update(id=sid,costMP=0,cdLength=0,behaviorID=0,
            subSkills=dict(values=[]),functions={n:dict(null=False,frames=[],offline_omitted_unknown=True)for n in FUNCTIONS},
            source_prefix=source['source'],source_sha256=source['sha256'],offline_behavior_override=121022,
            offline_inherited_entry_selection=True,offline_child_cost_unknown=True)
        out[sid]=r
    return out
