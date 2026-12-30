"""Symbolic original conversion coefficients; no guessed combat composition."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def main():
    tables=json.loads((HERE/'attribute_conversion_resources.json').read_text(encoding='utf-8'))
    matrix=next(t for t in tables if t['table']=='UNIT_ATTR_RES_TABLE')
    definitions=next(t for t in tables if t['table']=='UNIT_ATTR_RES_DEFINITION_TABLE')
    by_career={};count=0
    for row in matrix['rows']:
        fields=row['attributes'];career=fields['career'];prime=fields['prime_attr']
        if prime in by_career.setdefault(career,{}):raise ValueError('Duplicate coefficient row')
        # Keep literal decimal strings. Float32 implementation/rounding belongs
        # to an independently proven composition pipeline, not this extractor.
        by_career[career][prime]={k:v for k,v in fields.items() if k.startswith('attr_')};count+=1
    if count!=84 or len(by_career)!=14 or any(len(v)!=6 for v in by_career.values()):raise ValueError('Incomplete original coefficient matrix')
    attrs={r['attributes']['m_eAttrName']:r['attributes'] for r in definitions['rows'] if 'm_eAttrName'in r['attributes']}
    result=dict(schema='original-primary-derivation-evidence',version=1,
        sources=[{k:t[k] for k in ('table','offset','length','sha256','file')} for t in (matrix,definitions)],
        coefficients_by_career=by_career,attribute_definitions=attrs,
        evidence=dict(world_pointer='6EE5058',world_field='448',reflection='1CB250D..1CB2521',lookup='4C27870',
            player_info_call='2BA3E8F',tooltip_call='1EADD83',single_primary_preview='1EB2950',
            hp_preview_ops=['1EB29BE:read coefficient row+8','1EB29E9:cvtdq2ps source primary','1EB29EC:mulss','1EB29F0:cvttss2si truncates']),
        limitations=['Per-primary UI preview proves coefficients and individual preview multiplication, not complete server combat recalculation.',
            'Combined-primary summation, percentage stage order and multi-term rounding are not proved; no compose function is supplied.',
            'UnitAttrTransformTable/Group/Detail implement a different hit/evade-to-attack/HP conversion feature and are excluded.',
            'Missing coefficient fields are retained as absent; no unrelated base primary attributes are fabricated.'])
    (HERE/'attribute_derivation_catalog.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(careers=len(by_career),primary_rows=count,definitions=len(attrs))))
if __name__=='__main__':main()
