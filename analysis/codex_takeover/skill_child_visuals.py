"""Explicit offline base-branch visuals for Shenwei entrance skills.

These mappings do not implement the official conditional skill logic, damage,
combo modifiers or executions. The client resource snapshot must prove that
both entrance and selected branch exist and the branch has a behavior.
"""
from skill_protocol import build_cast_visual_probe
from skill_cast_routines import START, DEFAULT

BASE_BRANCHES = {
    15303001: 15303101,  # Duanlong: original perk rows bind this branch to entry.
    15306001: 15306101,  # Fulong: original perk rows group 15306101/15306201.
}

def build_base_branch_visuals(skill_id, actor_id, request_flow, resources, branches=None, caster_direction=None):
    """Return entrance acknowledgement plus an actual resource-defined branch.

    Call only for a validated real 172. Branch choice is an explicit offline
    default, not a claim to reconstruct conditional official server scripts.
    """
    rows = {r['id']: r for r in resources['rows']}
    entry = rows[skill_id]
    packets = [build_cast_visual_probe(skill_id, actor_id, request_flow,
                                      routine=START | DEFAULT,caster_direction=caster_direction)]
    child_id = (BASE_BRANCHES if branches is None else branches).get(skill_id)
    if child_id is None:
        return packets
    child = rows[child_id]
    if entry.get('behaviorID') != 0 or not child.get('behaviorID'):
        raise ValueError('entrance/branch behavior definitions differ from audit')
    subskills = entry.get('subSkills', {}).get('values', [])
    if subskills and child_id not in subskills:
        raise ValueError('selected branch absent from declared subskills')
    if child['words'][0] != child_id or child['byte_at28'] != 1:
        raise ValueError('unexpected branch resource')
    packets.append(build_cast_visual_probe(child_id, actor_id, request_flow,
                                          routine=START | DEFAULT,caster_direction=caster_direction))
    return packets
