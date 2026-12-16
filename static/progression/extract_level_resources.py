"""Read retained original career progression; no live game or save access."""
from pathlib import Path
import hashlib,json,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent;STATIC=HERE.parent
attrs_path=STATIC/'attr_level_rows.json';prime_path=STATIC/'attr_prime_original.xml'
careers_path=STATIC/'careers/career_skill_profiles.json';definition_path=STATIC/'attr_definition_original.xml'
rows=json.loads(attrs_path.read_text(encoding='utf-8'))
attrs_original=STATIC/'attr_level_original.xml'
original_rows={(e.get('career'),e.get('level')):e.attrib for e in ET.fromstring(attrs_original.read_bytes().replace(b'[XlsProp]',b'XlsProp')).iter('m_vecUnitAttrLevel') if e.get('level')}
for row in rows:
    original=original_rows[(row['career'],row['level'])]
    for field,value in row.items():
        if field=='tag' or field.startswith('NewLine'):continue
        if original.get(field)!=value:raise ValueError('retained JSON differs from original XML '+field)
prime=[dict(e.attrib) for e in ET.fromstring(prime_path.read_bytes().replace(b'[XlsProp]',b'XlsProp')).iter('m_vecUnitPrimeAttrLevel') if e.get('level')]
careers=json.loads(careers_path.read_text(encoding='utf-8'))['careers']
out={};manifest={}
for career in careers:
    enum=career['enum'];key=str(career['career_id'])
    own={int(r['level']):r for r in rows if r.get('career')==enum}
    prim={int(r['level']):r for r in prime if r.get('career')==enum}
    if set(own)!=set(range(1,201)) or set(prim)!=set(own):raise ValueError('incomplete progression '+enum)
    manifest[key]={'enum':enum,'name':career['display_name'],'levels':sorted(own),
                   'dingli_values':sorted({int(r['attr_dingli_max']) for r in own.values()})}
    a=own[110]
    out[key]={'enum':enum,'name':career['display_name'],'level':110,
              'attributes':{k:v for k,v in a.items() if not k.startswith('NewLine')},
              'prime_attributes':prim[110]}
sources=[{'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in (attrs_path,prime_path,careers_path,definition_path,attrs_original)]
(HERE/'level110_profiles.json').write_text(json.dumps({'schema':'tianya-original-level110','version':1,'sources':sources,'careers':out},ensure_ascii=False,indent=2),encoding='utf-8')
(HERE/'level_resource_manifest.json').write_text(json.dumps({'source_attributes':sources[0],'source_prime':sources[1],'careers':manifest},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'careers':len(out),'rows':len(rows),'prime_rows':len(prime),'levels':'1..200',
    'level110':[{k:r[k] for k in ('name','level')}|{k:r['attributes'][k] for k in ('attr_max_hp','attr_max_mp','attr_dingli_max','attr_dingli_restore','levelupexp')} for r in out.values()]},ensure_ascii=False,indent=2))
