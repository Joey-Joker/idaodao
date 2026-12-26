"""Original identity passive Add composition, strict about unsupported triggers.

Consumes normalized original SkillData expressions, never tooltip prose. Flat
primary deltas are sources for native_growth_profile.apply_sources, which then
derives career-dependent combat attributes exactly once. Relative operations,
conditional frames, AddBuff routes and active-skill behavior remain explicit
gaps until their original execution is separately audited.
"""
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from functools import lru_cache
import json,hashlib,os,struct,math,copy
from identity_catalog import IdentityCatalog
from native_skill_entries import entry_from_resource,entries_for_skills
from native_attribute_units import wire_precision


class IdentityEffectError(ValueError):pass

# Exact zero-fee creation-node grants. Registration preserves original ownership
# and opens its independently implemented craft book; it does not synthesize
# an Add stat source or claim the still-missing creative activity works.
CREATION_METADATA_ONLY={910038,2128001}
# Original hunter talent120 grants910035. Common_5994416.lua names this exact
# identity ability as the hunting-mode entry; the active mode is implemented
# independently from flat Add-stat expressions. This registration grants no
# buff, damage or unlearned shooting skill and is not a generic NoAdd exemption.
NATIVE_MODE_METADATA_ONLY={910035}


@lru_cache(maxsize=1)
def resources():
    path=Path(__file__).resolve().parent/'static/identity/skill_effects.json'
    if not path.exists():raise IdentityEffectError('original identity SkillData effect capture missing')
    data=json.loads(path.read_text(encoding='utf-8'))
    if data.get('schema')!='original-identity-skill-effects-v1':raise IdentityEffectError('identity effect catalog schema')
    return data


@lru_cache(maxsize=1)
def _metadata():
    source=resources()['source'];path=Path(source['path'])
    if not path.is_file():path=Path(__file__).resolve().parent/'static'/'identity'/path.name
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=source['sha256']:raise IdentityEffectError('original identity capture SHA changed')
    data=json.loads(raw)
    if data.get('read_only') is not True or data.get('method')!='ReadProcessMemory':raise IdentityEffectError('original owned identity metadata required')
    out={}
    for row in data['snapshot']['rows']:
        sid=row['id'];blob=bytes.fromhex(row['raw'])
        if len(blob)!=0x1a4 or hashlib.sha256(blob).hexdigest()!=row['raw_sha256']:raise IdentityEffectError('original identity raw metadata SHA changed')
        u32=lambda off:struct.unpack_from('<I',blob,off)[0]
        i32=lambda off:struct.unpack_from('<i',blob,off)[0]
        def f32(off):
            value=struct.unpack_from('<f',blob,off)[0]
            if not math.isfinite(value):raise IdentityEffectError('nonfinite original identity metadata')
            return value
        if u32(0)!=sid or u32(8)!=row['group_at8'] or u32(0x28)!=row['rank']:raise IdentityEffectError('identity metadata domain disagreement')
        vectors={}
        for name,offset in (('subSkills',0x80),('gcdGroups',0x138),('gcdLengths',0x150),('gcdFactors',0x168)):
            begin,end,cap=struct.unpack_from('<QQQ',blob,offset);length=end-begin
            if length<0 or length>4096 or length%4 or end>cap:raise IdentityEffectError('original identity metadata vector bounds')
            vector={'begin':hex(begin),'end':hex(end),'count':length//4}
            if not length:vector['values']=[]
            else:vector['error']='vector payload was not part of the packed0x1a4 snapshot'
            vectors[name]=vector
        out[sid]={'id':sid,'words':list(struct.unpack('<105I',blob)), 'raw':row['raw'],
            'group_at8':u32(8),'byte_at28':blob[0x28],'rank':u32(0x28),
            'behaviorID':u32(0x1a0),'costMP':i32(0xf4),'cdCheckType':i32(0x128),
            'cdLength':f32(0x12c),'noCDCount':i32(0x130),
            'logicFunction':row['function_pointers']['Logic'],'preCastFunction':row['function_pointers']['PreCast'],
            'selection':{'cooperatorType':i32(0xb0),'refPoint':i32(0xb4),'method':i32(0xb8),
                'connectivity':i32(0xbc),'modelType':i32(0xc0),'range':f32(0xd0),'identity':i32(0xec),
                'distanceMin':i32(0x108),'distanceMax':i32(0x10c)},**vectors,
            'source_sha256':source['sha256'],'raw_sha256':row['raw_sha256'],
            'resource_read_scope':'Packed0x1a4 original metadata; nonempty heap-vector payloads explicitly unresolved'}
    return out


def metadata_rows(skill_ids):
    """Named packed-prefix fields from the SHA-verified original RPM snapshot.

    Nonempty pointer-vector payloads cannot be decoded from packed bytes alone;
    they are explicitly marked, never silently replaced with empty arrays.
    """
    wanted=list(dict.fromkeys(skill_ids));rows=_metadata()
    if any(type(sid) is not int or sid not in rows for sid in wanted):raise IdentityEffectError('identity skill metadata missing/foreign ID')
    return [copy.deepcopy(rows[sid]) for sid in wanted]


def deco_ids(core,catalog=None,*,deco_catalog=None):
    requested=core_effects(core,catalog);ids=sorted({e['param1'] for e in requested['effects'] if e['type']=='ITE_ADD_SPELL_DECO'})
    if not ids:return []
    if deco_catalog is None:
        deco_catalog=json.loads((Path(__file__).resolve().parent/'static/identity/deco_resources.json').read_text(encoding='utf8'))
    if deco_catalog.get('schema')!='original-identity-skill-deco-prefix-v1':raise IdentityEffectError('identity SkillDeco resource schema')
    for did in ids:
        row=deco_catalog['definitions'].get(str(did))
        if row is None or row['id']!=did:raise IdentityEffectError('original identity SkillDeco ID missing')
    return ids


def core_effects(core,catalog=None):
    """Highest recorded node levels and original ITE literals, with origins."""
    catalog=catalog or IdentityCatalog();effects=[];skills=[]
    for record in core.get('identities',[]):
        if record['identity_state']!=2:continue
        for node in record['talents']:
            origin={'identity_id':record['identity_id'],**node}
            row=catalog.talent(record['identity_id'],node['talent_id'],node['talent_level'])
            for effect in catalog.effects(row):
                effect=dict(effect,origin=origin);effects.append(effect)
                if effect['type']=='ITE_LEARN_SKILL':skills.append(effect['param1'])
    return {'effects':effects,'skill_literals':list(dict.fromkeys(skills))}


def _blank(sid):
    return {'source_key':'identity_skill:'+str(sid),'source_kind':'identity_passive_add',
            'row_id':sid,'primary':['0']*6,'fight':['0']*169,
            'explicit_rating':'0','explicit_pve_rating':'0','unresolved_nonzero':[]}


def _source(sid,row,*,rating_only=False):
    if row.get('unsupported') or row.get('conditions'):raise IdentityEffectError('unsupported identity skill '+str(sid)+': '+str(row.get('unsupported') or row['conditions']))
    out=_blank(sid)
    if not row.get('ops'):raise IdentityEffectError('identity skill has no audited passive modifier: '+str(sid))
    for op in row['ops']:
        if op.get('unsupported') or op.get('conditions'):raise IdentityEffectError('conditional/unread identity modifier')
        if type(op.get('affects_zhanli')) is not bool:raise IdentityEffectError('identity modifier score eligibility missing')
        if rating_only and not op['affects_zhanli']:continue
        if op.get('operator')!='Add':raise IdentityEffectError('identity relative modifier stacking not audited')
        value=Decimal(op['exact_value'])
        if not value.is_finite():raise IdentityEffectError('identity modifier must be finite')
        if op['family']=='primary':
            index=op['primary_index']
            if type(index) is not int or not 0<=index<8:raise IdentityEffectError('identity primary index')
            field='primary' if index<6 else ('explicit_rating' if index==6 else 'explicit_pve_rating')
            if index<6:out[field][index]=str(Decimal(out[field][index])+value)
            else:out[field]=str(Decimal(out[field])+value)
        elif op['family']=='fight':
            index=op.get('wire_index')
            if type(index) is not int or not 0<=index<169 or op.get('definition_row_id')!=index+1:raise IdentityEffectError('identity fight wire domain')
            value/=wire_precision(index,op['precision'])
            out['fight'][index]=str(Decimal(out['fight'][index])+value)
        else:raise IdentityEffectError('identity modifier family not audited')
    return out


def compose_sources(core,*,catalog=None,effect_catalog=None,strict=True):
    """Resolve only exact original IDs; return real and rating-only sources.

    Caller appends ``sources`` to actual growth and ``rating_sources`` to the
    separately composed rating basis. Do not derive primary conversions here
    and then apply_sources again. Unresolved skills forbid paid success when
    strict=True. strict=False is only an inspection/diagnostic interface.
    """
    requested=core_effects(core,catalog);data=resources() if effect_catalog is None else effect_catalog
    skills=data['skills'];found={};unresolved=[]
    for literal in requested['skill_literals']:
        row=skills.get(str(literal))
        if row is None:
            unresolved.append({'literal':literal,'reason':'no exact original SkillData ID; group matches do not establish a rank','group_rows':data.get('literal_to_rows',{}).get(str(literal),[])})
            continue
        try:
            entry=entry_from_resource(row)
            if entry.skill_id!=literal:raise IdentityEffectError('foreign identity skill ID')
            found[str(literal)]=row
        except ValueError as error:unresolved.append({'literal':literal,'reason':str(error)})
    entries=entries_for_skills([int(k) for k in found],effect_skills=found)
    actual=[];rating=[];supported=[];active=[];active_pending=[]
    # Native group/rank deduplication prevents lower and higher learned
    # literals of the same passive from stacking their primary bonuses twice.
    for entry in entries:
        sid=entry.skill_id;row=found[str(sid)]
        from identity_performance import SPECIAL_SKILL_ENTRIES
        special=SPECIAL_SKILL_ENTRIES.get(sid)
        if special or sid in CREATION_METADATA_ONLY|NATIVE_MODE_METADATA_ONLY:
            active.append(entry)
            active_pending.append({'skill_id':sid,'group_id':entry.group_id,'rank':entry.level,
                'status':'native_special_activity_entry' if special else ('owned_hunting_mode_metadata' if sid in NATIVE_MODE_METADATA_ONLY else 'owned_creation_metadata_activity_pending'),
                'functions':{},'native_entry':special})
            continue
        if row.get('classification')=='active_pending' and row.get('active_functions'):
            active.append(entry)
            active_pending.append({'skill_id':sid,'group_id':entry.group_id,'rank':entry.level,
                'status':'learned_original_active_requires_activity_handler',
                'functions':row['active_functions']})
            continue
        try:
            actual.append(_source(sid,row));rating.append(_source(sid,row,rating_only=True));supported.append(entry)
        except ValueError as error:
            if effect_catalog is None and os.environ.get('TD_FAST_MOVEMENT')=='1':
                active.append(entry)
                active_pending.append({'skill_id':sid,'group_id':entry.group_id,'rank':entry.level,
                    'status':'learned_original_identity_skill_live_fallback',
                    'functions':row.get('active_functions',{})})
            else:
                unresolved.append({'literal':sid,'reason':str(error)})
    if strict and unresolved:raise IdentityEffectError('identity paid effects unresolved: '+json.dumps(unresolved,ensure_ascii=False))
    all_entries=sorted([*supported,*active],key=lambda e:e.group_id)
    return {'policy':'offline-original-identity-flat-add-primary-once-v1','sources':actual,
            'rating_sources':rating,'skills':[e.skill_id for e in all_entries],
            'skill_entries':[asdict(e) for e in all_entries],
            'passive_skill_entries':[asdict(e) for e in supported],
            'active_skill_entries':[asdict(e) for e in active],
            'active_pending':active_pending,'unresolved':unresolved,
            'deco_ids':deco_ids(core,catalog),
            'original_effects':requested['effects']}
