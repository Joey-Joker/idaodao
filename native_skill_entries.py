"""Pure native learning identities from audited SkillData metadata.

Identity is independent of effect support. A No-Add row can have a valid group
and rank while still requiring the caller to reject unimplemented paid effects.
No function here guesses group=skillID or rank1 when resource evidence is absent.
"""
import struct
from skill_protocol import SkillEntry


def _uint(value,label):
    if type(value) is not int or not 1<=value<=0xffffffff:raise ValueError('invalid skill '+label)
    return value


def _one(values,label):
    if not values:raise ValueError('missing skill '+label)
    values=[_uint(value,label) for value in values]
    if len(set(values))!=1:raise ValueError('conflicting skill '+label)
    return values[0]


def entry_from_resource(row):
    if type(row) is not dict or row.get('error'):raise ValueError('unreadable skill metadata')
    ids=[row[key] for key in ('id','skill_id') if key in row]
    groups=[row[key] for key in ('group_id','group_at8') if key in row]
    ranks=[row['rank']] if 'rank' in row else []
    if 'byte_at28' in row:ranks.append(row['byte_at28'])
    if 'raw' in row:
        raw=row['raw']
        if type(raw) is not str:raise ValueError('invalid skill raw metadata')
        try:raw=bytes.fromhex(raw)
        except ValueError as error:raise ValueError('invalid skill raw metadata') from error
        if len(raw)<0x2c:raise ValueError('short skill raw metadata')
        ids.append(struct.unpack_from('<I',raw,0)[0]);groups.append(struct.unpack_from('<I',raw,8)[0])
        ranks.append(struct.unpack_from('<I',raw,0x28)[0])
    if 'words' in row:
        words=row['words']
        if type(words) is not list or len(words)<11:raise ValueError('short skill metadata words')
        ids.append(words[0]);groups.append(words[2]);ranks.append(words[10])
    return SkillEntry(_one(groups,'group'),_one(ranks,'rank'),_one(ids,'ID'))


def entries_for_skills(skill_ids,*,effect_skills=None,career_resources=None):
    """Return one highest requested rank per group, sorted by native group ID.

    effect_skills is catalog_effects['skills']; career_resources has original
    rows. Shared IDs must have identical metadata across all supplied sources.
    Equal group+rank with different skill IDs is ambiguous and rejected.
    """
    wanted=set(_uint(sid,'ID') for sid in skill_ids)
    effect_skills={} if effect_skills is None else effect_skills
    if type(effect_skills) is not dict:raise ValueError('invalid effect skill metadata map')
    if career_resources is None:career_rows=[]
    elif type(career_resources) is dict and type(career_resources.get('rows')) is list:career_rows=career_resources['rows']
    else:raise ValueError('invalid career skill metadata rows')
    found={}
    def remember(sid,row):
        entry=entry_from_resource(row)
        if entry.skill_id!=sid:raise ValueError('foreign skill metadata ID')
        if sid in found and found[sid]!=entry:raise ValueError('conflicting skill metadata sources')
        found[sid]=entry
    for sid in wanted:
        for key in (sid,str(sid)):
            if key in effect_skills:remember(sid,effect_skills[key])
    for row in career_rows:
        if type(row) is dict and row.get('id') in wanted:remember(row['id'],row)
    missing=wanted-set(found)
    if missing:raise ValueError('missing skill metadata: '+','.join(map(str,sorted(missing))))
    groups={}
    for entry in found.values():
        previous=groups.get(entry.group_id)
        if previous is None or entry.level>previous.level:groups[entry.group_id]=entry
        elif entry.level==previous.level and entry.skill_id!=previous.skill_id:
            raise ValueError('ambiguous skill ID for native group/rank')
    return [groups[group] for group in sorted(groups)]
