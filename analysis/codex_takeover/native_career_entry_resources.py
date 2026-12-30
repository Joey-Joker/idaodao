"""Opt-in principal-root resources for the unified description phase owner.

This gate stays off until the complete runtime/action integration is ready.
Only currently learned, active principal roots enter. Exact existing Basic,
Common, fusion and dedicated driver/XP controllers retain their permissions.
Missing callback captures are explicitly unknown, never fabricated nulls.
"""
from functools import lru_cache
from pathlib import Path
import copy,json,hashlib

HERE=Path(__file__).resolve().parent
PATH=HERE/'static/careers/career_skill_profiles.json'
FUNCTIONS=('CostExtraFunc','NeedsCostExtraFunc','NeedsStatusFunc','SelectPositionFunc',
    'OnLearnFunc','PreCastFunc','LogicFunc','ShowInDynamicFunc')
# These real specialized controllers carry their own accepted-stage authority.
# They will receive description proposals at their existing commit boundary;
# they must not be replaced by a generic child-vector playback.
DEDICATED=frozenset((18102001,13400001,17104001,17111001))
POLICY='offline-description-principal-entry-resources-v1'


@lru_cache(maxsize=1)
def catalog():
    raw=PATH.read_bytes();data=json.loads(raw)
    rows=data.get('careers',())
    if len(rows)!=14 or {c['career_id']for c in rows}!=set(range(14)):
        raise ValueError('Complete original fourteen-career catalog required')
    if sum(len(c['principal_skills'])for c in rows)!=208:raise ValueError('Original208-principal scope changed')
    return {c['career_id']:c for c in rows},hashlib.sha256(raw).hexdigest()


def _row(prefix):
    out=copy.deepcopy(prefix)
    out=copy.deepcopy(out.get('_knack_semantics',{}).get('original_row',out))
    functions=out.setdefault('functions',{})
    for name in FUNCTIONS:
        if name not in functions:functions[name]=dict(null=False,frames=[],offline_omitted_unknown=True)
    for name,pointer in(('LogicFunc','logicFunction'),('PreCastFunc','preCastFunction')):
        if out.get(pointer)=='0x0'and functions[name].get('offline_omitted_unknown'):
            functions[name]=dict(null=True,frames=[])
    return out


def entry_resources(profile,existing_rows,existing_entries):
    if profile.get('_description_semantics_enabled')is not True:return dict(rows={},entries={},dedicated=(),source_sha256=None)
    careers,sha=catalog();career=profile['id'];index={r['id']:r for r in profile['resources']['rows']}
    result={};entries={};dedicated=[]
    principals=list(careers[career]['principal_skills'])
    from native_career_mechanic_dispatch import module
    fusion=profile.get('_fusion',{})
    if fusion.get('effective_serial') and fusion['target'] in module(career).ROOTS:
        from native_fusion import binding
        selected=binding(fusion['effective_serial'],career)
        if selected['target']!=fusion['target']:raise ValueError('Selected fusion entry identity changed')
        principals.append(dict(skill_id=selected['target'],name=selected['name'],fusion=True))
    for principal in principals:
        sid=principal['skill_id']
        if sid not in profile.get('skills',()):continue
        prefix=index.get(sid)
        if prefix is None:raise ValueError('Learned principal original row missing '+str(sid))
        if principal.get('passive_symbol')or (prefix['words'][15]>>16)&255:continue
        if sid in DEDICATED:dedicated.append(sid);continue
        pending=[sid];seen=set()
        while pending:
            child=pending.pop()
            if child in seen:continue
            seen.add(child)
            if len(seen)>4096:raise ValueError('Principal original child closure exceeded')
            original=existing_rows.get(child)or index.get(child)
            if original is None:continue
            row=copy.deepcopy(original)if child in existing_rows else _row(original)
            result[child]=row
            pending.extend(row.get('subSkills',{}).get('values',()))
            branch=profile.get('branches',{}).get(child)
            if type(branch)is int:pending.append(branch)
        if sid not in result:raise ValueError('Principal entry root missing')
        if career==1 and sid==16106001:
            from native_taibai_current_source import feiyan_precast
            result[sid]['functions']['PreCastFunc']=feiyan_precast()
        if career==1 and sid==16101001:
            from native_taibai_current_source import tianfeng_target_gate
            gate=tianfeng_target_gate()
            for child in gate['rows']:
                result[int(child)]['functions']['NeedsStatusFunc']=copy.deepcopy(gate['needs_status'])
        old=existing_entries.get(sid)
        meta=copy.deepcopy(old)if old else dict(career=career,name=principal['name'],mode='description_legacy',xp=False,
            description_legacy=True,original_branch=profile.get('branches',{}).get(sid))
        if not old:
            from native_skill_motion import PATH_DISTANCE
            if sid in PATH_DISTANCE:meta['legacy_motion_root']=sid
        meta.update(description_semantics=True,description_resource_policy=POLICY,
            description_catalog_sha256=sha,original_principal=not principal.get('fusion',False))
        entries[sid]=meta
    return dict(rows=result,entries=entries,dedicated=tuple(dedicated),source_sha256=sha)
