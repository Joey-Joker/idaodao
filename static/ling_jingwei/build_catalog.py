"""Keep exact top-level rows/arrays from audited shipped XML, no invented enums."""
from pathlib import Path
import hashlib,json,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
inventory=json.loads((HERE/'resource_inventory.json').read_text(encoding='utf-8'))
tables={};sources={};effects=set()
for info in inventory:
    raw=(HERE/info['file']).read_bytes();assert hashlib.sha256(raw).hexdigest()==info['sha256']
    text=re.sub(r'\s+\[[^\]]+\]="[^"]*"','',raw.decode('utf-8-sig').replace('[NewObj]','NewObj'))
    root=ET.fromstring(text)
    for table in root:
        if not table.tag.endswith('Table'):continue
        rows=[]
        for row in [*table.findall('./mItems/mItems'),*table.findall('./m_items/m_items')]:
            item=dict(row.attrib)
            item['_arrays']={c.tag:[dict(e.attrib) for e in c] for c in row if c.get('IsStaticArray') is not None}
            rows.append(item)
            for key,value in row.attrib.items():
                if ('effect' in key.lower() or 'attrid' in key.lower()) and re.fullmatch(r'[0-9;]+',value):effects.update(int(v) for v in value.split(';') if int(v))
        if rows:tables[table.tag]=rows;sources[table.tag]=info
doc=dict(schema_version=1,sources=sources,tables=tables)
(HERE/'catalog.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
(HERE/'effect_ids.json').write_text(json.dumps(sorted(effects),indent=2),encoding='utf-8')
print({k:len(v) for k,v in tables.items()});print('effect references',len(effects))
