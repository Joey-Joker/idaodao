"""Join audited career resources and exact integer attributes for levels1..200."""
from functools import lru_cache
from pathlib import Path
import json,re,decimal,pickle
import xml.etree.ElementTree as ET
from native_attribute_units import wire_precision

HERE=Path(__file__).resolve().parent

@lru_cache(maxsize=1)
def _material(here):
    root=here/'static/careers'
    skills=json.loads((root/'career_runtime_profiles.json').read_text(encoding='utf-8'))['profiles']
    catalog=json.loads((root/'career_skill_profiles.json').read_text(encoding='utf-8'))['careers']
    equipment=json.loads((root/'equipment_profiles.json').read_text(encoding='utf-8'))['profiles']
    levels={}
    for row in json.loads((here/'static/attr_level_rows.json').read_text(encoding='utf-8')):
        levels.setdefault(int(row['level']),{})[row['career']]=row
    xml=(here/'static/attr_definition_original.xml').read_text(encoding='utf-8-sig')
    definitions=[e.attrib for e in ET.fromstring(re.sub(r'\s+\[XlsProp\]="[^"]*"','',xml)).iter() if e.get('m_eAttrName')]
    # Store serialized source rows so each loaded profile owns its nested data.
    careers={}
    for row in catalog:
        key=str(row['career_id'])
        if key in skills:
            careers[int(key)]=(row['enum'],row['display_name'],
                                pickle.dumps((skills[key],equipment[key]['equipment']),protocol=5))
    return careers,{level:pickle.dumps(rows,protocol=5) for level,rows in levels.items()},definitions


def available_careers():
    return frozenset(_material(HERE)[0])


def load_profiles(level=1,*,career_id=None):
    if type(level) is not int or not 1<=level<=200:raise ValueError('unsupported original level')
    root=HERE/'static/careers'
    careers,levels,definitions=_material(HERE)
    selected=pickle.loads(levels[level])
    requested=careers.items() if career_id is None else ((career_id,careers[career_id]),)
    profiles={}
    for career,(enum,name,material) in requested:
        attrs=selected[enum];fight=[0]*169
        for d in definitions:
            field=d['m_eAttrName'].removeprefix('E_RES_').lower()
            if field not in attrs:continue
            value=decimal.Decimal(attrs[field]);index=int(d['Id'])-1
            if 0<=index<169:
                if not value.is_finite():raise ValueError('Nonfinite original level attribute')
                # Preserve fractional level bases; XML literals are exact
                # decimals. Truncate only after conversion to native units.
                converted=int(value/wire_precision(index,d['m_fPrecision']))
                if not -2**31<=converted<2**31:raise ValueError('Level attribute exceeds native bounds')
                fight[index]=converted
        powers=[0]*15;powers[0]=fight[0];powers[1]=fight[1];powers[3]=fight[62]
        # Proven native custom-resource consumers only. Index13 is unregistered;
        # index14 is not custom5 and is deliberately excluded.
        for i in range(4):powers[9+i]=int(decimal.Decimal(attrs.get(f'attr_custom_{i}_max','0')))
        profile,equipment=pickle.loads(material)
        profile['branches']={int(k):v for k,v in profile['branches'].items()}
        profile.update(id=career,level=level,name=name,fight=fight,primary=[0]*6,powers=powers,equipment=equipment)
        if career==0:
            shadow=json.loads((root/'zhenwu_shadow_cast_resources.json').read_text(encoding='utf-8'))
            profile['script_casts']=[r['id'] for r in shadow['rows']]
            resources=dict(profile['resources']);known={r['id'] for r in resources['rows']}
            resources['rows']=[*resources['rows'],*(r for r in shadow['rows'] if r['id'] not in known)]
            from native_zhenwu_visual_resources import skill_rows
            visual=skill_rows()
            resources['rows'].extend(r for sid,r in visual.items()if sid not in {r['id']for r in resources['rows']})
            profile['resources']=resources
        if career==5:
            from native_wudu_advanced import enhance_profile
            profile=enhance_profile(profile)
        if not profile['skills'] or len(profile['main_slots'])>30:raise ValueError('invalid career skill profile')
        profiles[career]=profile
    return profiles
