from pathlib import Path
import json,re,struct,xml.etree.ElementTree as ET
P=Path(__file__).resolve().parents[1]
rows=json.loads((P/'xinfa/additional_attribute_rows.json').read_text(encoding='utf-8'))
row=next(r for r in rows if r['id']==3210);b=bytes.fromhex(row['raw'])
print('rates',[(hex(o),struct.unpack_from('<f',b,o)[0]) for o in [0xb8,0xbc,0xc0,0xc4,0xc8,0xcc,0x10c]])
text=re.sub(r'\s+\[XlsProp\]="[^"]*"','',(P/'attr_definition_original.xml').read_text(encoding='utf-8-sig'))
definitions=[e.attrib for e in ET.fromstring(text).iter() if e.get('m_eAttrName')]
print([(d['Id'],d['m_eAttrName'],d.get('m_fPrecision'),d.get('m_Desc')) for d in definitions if any(k in d['m_eAttrName'] for k in ['HIT','DODGE','CRIT','REDUCE','DERATE','DMG','DAMAGE','SPEED','GONGLI','PODING','SHOUDING','SUNSHINE','WEAK'])])
