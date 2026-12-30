"""Read original source contributions and compare current pure composition.

Writes only an independent audit in this folder. No process access, core/save
edits, item grants, or runtime start/stop operations.
"""
from pathlib import Path
import hashlib,json,sys
from decimal import Decimal
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from additional_attributes import definitions,level_primary_source,f32
from career_profiles import load_profiles
from native_growth_profile import derived

HERE=Path(__file__).resolve().parent
FIELDS=('HIT_RATE','EVADE_RATE','CRIT_RATE','RISIST_CRIT_RATE','CRIT_MULTIPLE','RISIST_CRIT_MULTIPLE')
def wire(value,precision):
    return int(f32(f32(float(value))*f32(1/float(precision))))

def main():
    files=['career_profiles.py','native_growth_profile.py','native_shenbing_profile.py','additional_attributes.py',
      'static/attr_level_rows.json','static/attr_definition_original.xml',
      'static/shenbing/attribute_derivation_catalog.json','static/xinfa/additional_attribute_rows.json']
    source_hashes={file:hashlib.sha256((ROOT/file).read_bytes()).hexdigest()for file in files}
    raw_levels=json.loads((ROOT/'static/attr_level_rows.json').read_text(encoding='utf-8'))
    career_rows=json.loads((ROOT/'static/careers/career_skill_profiles.json').read_text(encoding='utf-8'))['careers']
    ds=definitions();audits=[];dropped=[]
    for level in (1,130):
        profiles=load_profiles(level)
        for career in career_rows:
            profile=profiles[career['career_id']]
            raw=next(r for r in raw_levels if r['career']==career['enum'] and int(r['level'])==level)
            source=level_primary_source(career['career_id'],level)
            delta=derived(profile,source['primary']);rates={}
            for suffix in FIELDS:
                definition=ds['E_RES_ATTR_'+suffix];index=int(definition['Id'])-1;precision=definition['m_fPrecision']
                field='attr_'+suffix.lower();original=raw[field];expected=wire(original,precision)
                present=profile['fight'][index];additional=source['fight'][index];primary=delta[index]
                current=int(Decimal(present)+Decimal(additional)+primary)
                corrected=int(Decimal(expected)+Decimal(additional)+primary)
                rates[suffix]=dict(original_level_literal=original,definition_id=int(definition['Id']),
                   wire_index=index,precision=precision,current_base_wire=present,expected_base_wire=expected,
                   additional_direct_wire=additional,derived_primary_wire=str(primary),
                   current_empty_growth_wire=current,with_only_level_rate_fix_wire=corrected,
                   current_display_percent=str(Decimal(current)*Decimal(precision)*100),
                   with_only_level_rate_fix_percent=str(Decimal(corrected)*Decimal(precision)*100))
            for enum,definition in ds.items():
                field=enum.removeprefix('E_RES_').lower();index=int(definition['Id'])-1
                if field not in raw or not 0<=index<169:continue
                expected=wire(raw[field],definition['m_fPrecision']);current=profile['fight'][index]
                if current!=expected:dropped.append(dict(career=career['enum'],level=level,field=field,
                    precision=definition['m_fPrecision'],literal=raw[field],wire_index=index,current=current,expected=expected))
            audits.append(dict(career_id=career['career_id'],career_enum=career['enum'],career_name=career['display_name'],
               level=level,additional_row=source['row_id'],primary=source['primary'],
               unresolved_nonzero=source['unresolved_nonzero'],stats=rates))
    doc=dict(schema='panel-stat-source-audit',version=1,scope='pure empty-growth profile; no equipped items or saved progression loaded',
       source_hashes=source_hashes,rates=audits,level_source_differences=dropped,
       source_model=dict(level='original UnitAttrLevel raw flat',additional='original additional raw flat',
          derived='original career coefficient * each new primary delta / XML precision, once',
          aggregate_rounding='current offline Decimal sum then int, original server whole-stack rounding not proved'),
       findings=[
         'career_profiles precision==1 filter drops all six nonzero base percentage stats in every sampled career/level.',
         'Wire index is XML Definition.Id-1. Original expression enum ordinal is another domain.',
         'Additional normalize converts direct rates via float32(value*float32(1/precision)), truncate. It does not derive primary stats.',
         'Growth apply_sources derives only source primary delta. Shenbing derives only its primary delta relative to enhanced base; later cultivation only its own delta. No repeated conversion of old base primary is present in this code path.',
         'Additional direct-secondary fields are independent raw resource terms. Their co-existence with primary terms is not by itself proof of duplicate application.',
         'Rate aggregation/rounding remains documented offline policy; native UI single-primary preview does not prove whole-server rounding.',
         'Primary cache5 Renjin and rate RISIST_CRIT_RATE are distinct resources. Native panel label mapping must be checked before treating both as one stat.',
         'EVADE_RATE raw definition says dodge; whether the current UI labels it block requires native UI consumer evidence.'
       ])
    out=HERE/'source_audit.json';out.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    print('profiles',len(audits),'source_differences',len(dropped));print(out)
if __name__=='__main__':main()
