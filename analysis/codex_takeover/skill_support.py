"""Audited display grant and limited native visual support for offline Shenwei.

Learning a skill exposes the original client description. It does not imply
that authoritative damage, movement, buffs or conditional chains exist.
"""
import struct
from skill_protocol import SkillEntry, response

DISPLAY_SKILLS = (15301001,15303001,15304001,15305001,15306001,
                  15307001,15308001,15309001,15310001,15311001,
                  15313001,15314001,15400001)
SKILL_NOT_LEARNED = 0xff897045
SKILL_RESTRICTED = 0xff897044
SKILL_RESOURCE_MISSING = 0xff897036


def display_entries(resources):
    rows = {r['id']: r for r in resources['rows']}
    entries = []
    for skill in DISPLAY_SKILLS:
        row = rows[skill]
        if row['words'][0] != skill or row['group_at8'] != skill or row['byte_at28'] != 1:
            raise ValueError(f'display skill resource changed: {skill}')
        entries.append(SkillEntry(skill, 1, skill))
    return entries


def restriction_reason(skill_id, resources):
    row = next((r for r in resources['rows'] if r['id'] == skill_id), None)
    if row is None:
        return 'resource_missing'
    if (row['words'][15] >> 16) & 255:
        return 'passive_skill_not_active_cast'
    if not row.get('behaviorID') and skill_id not in (15303001,15306001):
        return 'conditional_branch_not_implemented'
    return None


def build_cast_failure(skill_id, request_flow, error_code=SKILL_RESTRICTED):
    """17d codec3be8830: BE32 spell, BE16 flow, BE32 signed error bits.

    Native1d193c0 consumes this failure and raises the native cast-failure
    event. Error labels are original GBK strings in table53264a0. Restricted
    means 技能被限制; it is an explicit offline support policy.
    """
    if not 0 <= skill_id <= 0xffffffff or not 0 <= request_flow <= 0xffff:
        raise ValueError('cast failure field out of range')
    return response(0x17d, struct.pack('>IHI',skill_id,request_flow,error_code & 0xffffffff))
