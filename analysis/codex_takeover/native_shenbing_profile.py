"""Deterministic offline stat composition from original Shenbing expressions.

Literals, indices, coefficients and precision are original client resources.
The missing server's stacking/rounding implementation was not recovered. This
local policy sums flat modifiers, sums relative modifiers, derives secondary
attributes from the primary delta, then truncates once per native destination.
It is an offline reconstruction rule, not a claim of official combat balance.
"""
import copy,json
try:
    from td_native_rs import clone_plain as _rs_clone_plain
except ImportError:
    _rs_clone_plain = None
from dataclasses import asdict
from decimal import Decimal,localcontext
from functools import lru_cache
from pathlib import Path
from native_purchase_store import PurchaseError
from native_shenbing_catalog import default_catalog
from native_attribute_units import wire_precision

ROOT=Path(__file__).resolve().parent/'static'
PRIMES=('APA_LIDAO','APA_GENGU','APA_YUANQI','APA_SHENFA','APA_DONGCHA','APA_RENJIN')

@lru_cache(maxsize=1)
def resources():
    load=lambda name:json.loads((ROOT/name).read_text(encoding='utf-8'))
    effects=load('shenbing/catalog_effects.json')['skills']
    ov_path=ROOT/'shenbing/dabei_shenjian_1223.json'
    if ov_path.is_file():
        effects=dict(effects,**json.loads(ov_path.read_text(encoding='utf-8')).get('skills',{}))
    fight=load('shenbing/fight_property_map.json')['properties']
    derivation=load('shenbing/attribute_derivation_catalog.json')
    enums=load('shenbing/original_fight_enum.json')['enums']
    careers={r['career_id']:r['enum'] for r in load('careers/career_skill_profiles.json')['careers']}
    return default_catalog(),effects,fight,derivation,enums,careers

def _int32(value):
    n=int(value)
    if not -2**31<=n<2**31:raise PurchaseError('ShenBing attribute outside native bounds')
    return n

def compose_profile(base,progress,*,rating_only=False):
    """Always compose from a fresh base profile, never from a previous result."""
    if base.get('_shenbing_composed'):raise PurchaseError('ShenBing profile must use original base')
    profile=_rs_clone_plain(base) if _rs_clone_plain is not None else copy.deepcopy(base)
    if not progress['rows']:return profile
    catalog,effects,fight_map,derivation,enums,careers=resources()
    learned=catalog.granted_skills(progress)
    flat_p=[Decimal(0) for _ in range(8)];rate_p=flat_p.copy()
    flat_f=[Decimal(0) for _ in range(169)];rate_f=flat_f.copy()
    with localcontext() as context:
        context.prec=40
        for sid in learned:
            row=effects.get(str(sid))
            if row is None:raise PurchaseError('ShenBing skill effect resource missing')
            from native_shenbing_runtime_support import stat_only_row
            row=stat_only_row(sid,row)
            if row.get('unsupported'):
                # An empty Add may still promise a conditional heal, execute,
                # damage modifier or a multi-skill route. Learning alone cannot
                # fulfill that promise. Refuse during transaction preparation,
                # before any saved cost/progress changes.
                raise PurchaseError('Unsupported conditional ShenBing effect')
            if row.get('conditions'):raise PurchaseError('Unsupported conditional ShenBing effect')
            for op in row.get('ops',[]):
                if rating_only:
                    if type(op.get('affects_zhanli')) is not bool:raise PurchaseError('Unresolved ShenBing rating eligibility')
                    if not op['affects_zhanli']:continue
                if op.get('unsupported') or op.get('conditions'):raise PurchaseError('Unsupported ShenBing expression')
                value=Decimal(op['exact_value'])
                if not value.is_finite():raise PurchaseError('Invalid ShenBing effect literal')
                if op['family']=='primary':
                    index=op['primary_index'];flat,rate=flat_p,rate_p
                    if type(index) is not int or not 0<=index<8:raise PurchaseError('Invalid ShenBing primary index')
                elif op['family']=='fight':
                    definition=fight_map.get(op['property'])
                    if definition is None:raise PurchaseError('Missing original fight-property mapping')
                    # The expression evaluator's native enum is a separate
                    # domain. 3FD/515 use original definition row ID minus1.
                    index=definition['wire_index'];flat,rate=flat_f,rate_f
                    if op['operator']=='Add':value/=wire_precision(index,definition['precision'])
                else:raise PurchaseError('Unknown ShenBing property family')
                if op['operator']=='Add':flat[index]+=value
                elif op['operator'] in ('Mul','MulRange'):rate[index]+=value
                else:raise PurchaseError('Unsupported ShenBing property operation')
        base_primary=base.get('primary_cache',base['primary'])
        if len(base['primary'])!=6 or len(base_primary) not in (6,8) or list(base_primary[:6])!=list(base['primary']):
            raise PurchaseError('Invalid ShenBing base primary cache')
        original_p=[Decimal(v) for v in base_primary]+[Decimal(0)]*(8-len(base_primary))
        primary=[_int32((v+flat_p[i])*(1+rate_p[i])) for i,v in enumerate(original_p)]
        derived=[Decimal(0) for _ in range(169)]
        career=careers[base['id']]
        for i,prime in enumerate(PRIMES):
            delta=Decimal(primary[i])-original_p[i]
            if not delta:continue
            coefficients=derivation['coefficients_by_career'][career][prime]
            for name,coefficient in coefficients.items():
                coefficient=Decimal(coefficient)
                if not coefficient:continue
                enum='E_RES_'+name.upper()
                definition=derivation['attribute_definitions'].get(enum);entry=enums.get(enum)
                if definition is None or entry is None:raise PurchaseError('Missing original primary conversion mapping')
                index=int(definition['Id'])-1
                if not 0<=index<169:raise PurchaseError('Invalid original conversion index')
                derived[index]+=delta*coefficient/wire_precision(index,definition['m_fPrecision'])
        fight=[_int32((Decimal(v)+derived[i]+flat_f[i])*(1+rate_f[i])) for i,v in enumerate(base['fight'])]
        if fight[0]<1 or fight[1]<1:raise PurchaseError('Invalid ShenBing HP/MP maximum')
    profile['primary']=primary[:6];profile['primary_cache']=primary;profile['fight']=fight
    profile['powers'][0]=fight[0];profile['powers'][1]=fight[1]
    profile['skills']=list(dict.fromkeys([*base['skills'],*learned]))
    from native_skill_entries import entries_for_skills
    try:
        entries=entries_for_skills(profile['skills'],effect_skills=effects,career_resources=base['resources'])
    except ValueError as error:raise PurchaseError('Invalid original ShenBing learning identity: '+str(error)) from error
    order={sid:index for index,sid in enumerate(profile['skills'])}
    entries.sort(key=lambda entry:order[entry.skill_id])
    profile['skills']=[entry.skill_id for entry in entries]
    profile['skill_entries']=[asdict(entry) for entry in entries]
    profile['_shenbing_composed']=True
    profile['_shenbing_skills']=learned
    profile['_shenbing_policy']='offline-flat-relative-derived-truncate-v1'
    return profile
