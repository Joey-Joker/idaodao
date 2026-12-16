"""Original KNACK groups expand to every physical SkillDeco row for1B8."""
import json
from pathlib import Path
from functools import lru_cache

@lru_cache(maxsize=1)
def resources():
    d=json.loads((Path(__file__).resolve().parent/'static/knack/deco_groups.json').read_text(encoding='utf8'))
    if d.get('schema')!='original-knack-deco-group-expansion' or d.get('version')!=1:raise ValueError('Invalid Knack decorator resources')
    if len(d['groups'])!=252 or len(d['definitions'])!=369:raise ValueError('Incomplete Knack decorator resources')
    for group,ids in d['groups'].items():
        if not ids or len(ids)!=len(set(ids)):raise ValueError('Invalid Knack decorator group')
        for i in ids:
            row=d['definitions'].get(str(i))
            if not row or row['group_id']!=int(group):raise ValueError('Knack decorator group mismatch')
    return d

def expand_groups(groups):
    if not groups:return []
    data=resources();out=set()
    for group in groups:
        if type(group) is not int or str(group) not in data['groups']:raise ValueError('Unknown Knack decorator group')
        out.update(data['groups'][str(group)])
    return sorted(out)

def base_motion_overridden(profile,spell):
    """A changed behavior invalidates the earlier base630 movement audit.

    This does not assert the replacement behavior has a zero motion curve.
    The client keeps its native decorated behavior; only the stale added path
    is suppressed until that replacement's movement is independently audited.
    """
    if spell!=17105001 or not profile:return False
    for group in profile.get('_knack_deco_groups',()):
        row=resources()['server_meta'].get(str(group),{})
        if str(spell) in row.get('target_skill_groups',()) and row.get('behavior_override',{}).get('do_not_reuse_base_630_path'):
            return True
    return False
