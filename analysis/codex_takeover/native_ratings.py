"""Source-aware offline ratings from verified client coefficient tables.

These are local reconstruction rules, not the missing server's total formula.
The caller must provide a fresh rating-only basis: exclude NotAffectZhanli.
Signed correction attributes retain their associated stats. Only a source
explicitly marked as a complete score replaces its weighted stats per mode.
Actual combat stats are never used implicitly as a substitute for that basis.
"""
import copy,json,re
from decimal import Decimal,localcontext
from functools import lru_cache
from pathlib import Path
import xml.etree.ElementTree as ET
from native_attribute_units import wire_precision
from static.ratings.ratings_protocol import (build_current_ratings,build_show_sync,
    build_show_result,decode_show_query,GONGLI_WIRE_TYPE,PVE_RATING_WIRE_TYPE,
    DISPLAY_GONGLI_WIRE_TYPE,DISPLAY_PVE_RATING_WIRE_TYPE)

ROOT=Path(__file__).resolve().parent/'static'
COEFFICIENTS=ROOT/'ratings/verified_coefficients.json'
POLICY='offline-source-aware-linear-v1'
PRIMARIES={'Lidao':0,'Gengu':1,'Yuanqi':2,'Shenfa':3,'Dongcha':4,'Renjin':5}
ALIASES={'CritMulWeakRate':'CRIT_MULTIPLE_WEAK_RATE','RisistCritMulWeakRate':'RISIST_CRIT_MULTIPLE_WEAK_RATE'}

class RatingError(ValueError):pass

def number(value):
    if type(value) not in (int,str,Decimal):raise RatingError('Rating input must be exact numeric data')
    try:result=Decimal(value)
    except Exception as error:raise RatingError('Invalid rating number') from error
    if not result.is_finite() or abs(result)>Decimal(2**63-1):raise RatingError('Rating number outside bounds')
    return result

@lru_cache(maxsize=1)
def definitions():
    xml=(ROOT/'attr_definition_original.xml').read_bytes().replace(b'[XlsProp]',b'XlsProp')
    rows=[r.attrib for r in ET.fromstring(xml).iter() if r.get('m_eAttrName')]
    return {r['m_eAttrName']:{'wire_index':int(r['Id'])-1,'precision':r['m_fPrecision']} for r in rows}

@lru_cache(maxsize=1)
def coefficients():
    try:doc=json.loads(COEFFICIENTS.read_text(encoding='utf-8'))
    except (OSError,ValueError) as error:raise RatingError('Verified live rating coefficients are not ready') from error
    if doc.get('schema')!='tianya-verified-rating-coefficients' or doc.get('version')!=1:
        raise RatingError('Unsupported verified rating catalog')
    return doc['modes']

def field_source(field):
    if not field.startswith('m_f') or not field.endswith('TransRatio'):raise RatingError('Unknown coefficient field')
    stem=field[3:-10]
    if stem in PRIMARIES:return 'primary',PRIMARIES[stem],Decimal(1)
    if stem=='Gongli':return 'direct','gongli',Decimal(1)
    if stem=='PrimeJianxin':return 'direct','zhanli',Decimal(1)
    suffix=ALIASES.get(stem,re.sub(r'(?<!^)([A-Z])',r'_\1',stem).upper())
    definition=definitions().get('E_RES_ATTR_'+suffix)
    if definition is None:raise RatingError('Unmapped rating property '+stem)
    index=definition['wire_index']
    if not 0<=index<169 or index in (GONGLI_WIRE_TYPE,PVE_RATING_WIRE_TYPE):
        raise RatingError('Recursive or invalid rating property')
    return 'fight',index,wire_precision(index,definition['precision'])

def _part(primary,fight,gongli=0,zhanli=0,score_add=0):
    if not isinstance(primary,(list,tuple)) or len(primary)!=6 or not isinstance(fight,(list,tuple)) or len(fight)!=169:
        raise RatingError('Rating attribute dimensions')
    return dict(primary=[number(v) for v in primary],fight=[number(v) for v in fight],
                gongli=number(gongli),zhanli=number(zhanli),score_add=number(score_add))

def make_basis(primary,fight,*,gongli=0,zhanli=0):
    """Start from fresh eligible base attributes; corrections may be signed."""
    part=_part(primary,fight,gongli,zhanli)
    return dict(policy='source-aware-v2',modes={mode:copy.deepcopy(part) for mode in ('gongli','zhanli')},sources=[])

def _mode_parts(basis):
    if type(basis) is not dict:raise RatingError('A source-aware rating basis is required')
    if basis.get('policy')=='source-aware-v1':
        if not {'primary','fight','gongli','zhanli'}<=set(basis):raise RatingError('Incomplete rating basis')
        return {mode:_part(basis['primary'],basis['fight'],basis['gongli'],basis['zhanli']) for mode in ('gongli','zhanli')}
    if basis.get('policy')!='source-aware-v2' or set(basis.get('modes',{}))!={'gongli','zhanli'}:
        raise RatingError('A source-aware rating basis is required')
    for part in basis['modes'].values():
        if type(part) is not dict or set(part)!={'primary','fight','gongli','zhanli','score_add'}:
            raise RatingError('Incomplete per-mode rating basis')
    return {mode:_part(**basis['modes'][mode]) for mode in ('gongli','zhanli')}

def add_source(basis,*,name,primary=None,fight=None,gongli=0,zhanli=0,affects_zhanli=True,
               complete_gongli=None,complete_zhanli=None):
    """Add one identified source without mutating the old basis.

    gongli/zhanli are signed corrections (e.g.AdditionalAttr -4964), NOT a
    signal to discard that source's +990 primary stats. complete_* are already
    calculated full source scores: only that metric skips the weighted stats.
    Thus cached Lingshi Gongli can be used once while PVE still scores its attrs.
    """
    if type(name) is not str or not name or len(name)>128:raise RatingError('Invalid rating source identity')
    if type(affects_zhanli) is not bool:raise RatingError('Unknown source scoring eligibility')
    modes=_mode_parts(basis);sources=copy.deepcopy(basis.get('sources',[]))
    if type(sources) is not list or any(type(row) is not dict or type(row.get('name')) is not str for row in sources):
        raise RatingError('Invalid rating source ledger')
    if len(sources)>=2048 or any(row['name']==name for row in sources):raise RatingError('Duplicate or excessive rating sources')
    source=_part([0]*6 if primary is None else primary,[0]*169 if fight is None else fight,gongli,zhanli)
    complete={'gongli':complete_gongli,'zhanli':complete_zhanli}
    for key,value in complete.items():
        if value is not None and number(value)<0:raise RatingError('Complete source score cannot be negative')
    if affects_zhanli:
        for mode,target in modes.items():
            if complete[mode] is not None:
                target['score_add']+=number(complete[mode]);continue
            target['primary']=[a+b for a,b in zip(target['primary'],source['primary'])]
            target['fight']=[a+b for a,b in zip(target['fight'],source['fight'])]
            target['gongli']+=source['gongli'];target['zhanli']+=source['zhanli']
    sources.append(dict(name=name,affects_zhanli=affects_zhanli,
                        complete_gongli=complete_gongli is not None,complete_zhanli=complete_zhanli is not None))
    return dict(policy='source-aware-v2',modes=modes,sources=sources)

def eligible_effects(skill_ids,effects):
    """Keep original eligible operations, not unfiltered final combat values."""
    result=[]
    for sid in sorted(set(skill_ids)):
        row=effects.get(str(sid))
        if row is None or row.get('unsupported') or row.get('conditions'):
            raise RatingError('Missing or conditional rating effect')
        ops=[];excluded=0
        for op in row['ops']:
            if op.get('unsupported') or op.get('conditions') or type(op.get('affects_zhanli')) is not bool:
                raise RatingError('Unresolved rating effect eligibility')
            if not op['affects_zhanli']:excluded+=1;continue
            ops.append(copy.deepcopy(op))
        result.append(dict(skill_id=sid,ops=ops,excluded_ops=excluded))
    return result

def shenbing_rating_effects(progress):
    from native_shenbing_profile import resources
    catalog,effects,*_=resources()
    return eligible_effects(catalog.granted_skills(progress),effects)

def ratings(profile,*,tables=None):
    """Return {gongli,zhanli}; never mutate profile or a persistent state.

    _rating_basis is produced by make_basis/add_source, or the legacy v1 shape.
    Corrections and complete source scores are deliberately different inputs.
    """
    parts=_mode_parts(profile.get('_rating_basis'))
    career=profile.get('id')
    if type(career) is not int or not 0<=career<14:raise RatingError('Rating career')
    tables=coefficients() if tables is None else tables
    result={}
    with localcontext() as context:
        context.prec=40
        for mode in ('gongli','zhanli'):
            basis=parts[mode];primary=basis['primary'];fight=basis['fight']
            direct={key:basis[key] for key in ('gongli','zhanli')}
            row=tables.get(mode,{}).get(str(career))
            if type(row) is not dict or not row:raise RatingError('Missing career rating coefficients')
            total=basis['score_add']
            for field,value in row.items():
                weight=number(value)
                if weight<0:raise RatingError('Negative rating coefficient')
                kind,key,precision=field_source(field)
                stat=direct[key] if kind=='direct' else primary[key] if kind=='primary' else fight[key]*precision
                total+=stat*weight
            value=max(0,int(total))
            if value>=2**31:raise RatingError('Rating total exceeds native signed integer')
            result[mode]=value
    return result

def apply_ratings(profile,values):
    if set(values)!= {'gongli','zhanli'} or any(type(v) is not int or not 0<=v<2**31 for v in values.values()):
        raise RatingError('Rating result bounds')
    result=copy.deepcopy(profile)
    if len(result['fight'])!=169:raise RatingError('Fight cache dimensions')
    result['fight'][GONGLI_WIRE_TYPE]=values['gongli'];result['fight'][PVE_RATING_WIRE_TYPE]=values['zhanli']
    # Original self PlayerPanel uses these display attributes, independently
    # of the older 91/99 getter and the optional shown-value override.
    result['fight'][DISPLAY_GONGLI_WIRE_TYPE]=values['gongli']
    result['fight'][DISPLAY_PVE_RATING_WIRE_TYPE]=values['zhanli']
    result['_ratings']=dict(values);result['_ratings_policy']=POLICY
    return result

def sync(profile,*,serial=0,shown_type=GONGLI_WIRE_TYPE):
    values=profile['_ratings'];shown=values['gongli' if shown_type==GONGLI_WIRE_TYPE else 'zhanli']
    return [build_current_ratings(values['gongli'],values['zhanli'],serial=serial),build_show_sync(shown,shown_type)]

def show_query(inner,actor,profile,*,shown_type=GONGLI_WIRE_TYPE):
    # Preselection requests belong to the character room, not this actor.
    if len(inner)>=24 and int.from_bytes(inner[16:24],'big')==10:return []
    request=decode_show_query(inner,actor)
    if request['target']==0:return []
    if request['target']!=actor:return [build_show_result(request['target'],0,shown_type,error=-1)]
    values=profile['_ratings'];value=values['gongli' if shown_type==GONGLI_WIRE_TYPE else 'zhanli']
    return [build_show_result(actor,value,shown_type)]
