"""Pure loaded-row/XML cross-check, retain ambiguity rather than guess offsets."""
from pathlib import Path
import collections,hashlib,json,struct,decimal
ROOT=Path(__file__).resolve().parent
raw=json.loads((ROOT/'runtime_raw.json').read_text(encoding='utf-8'))
rows={r['id']:bytes.fromhex(r['raw']) for r in raw['rows']}
tables=json.loads((ROOT/'resource_tables.json').read_text(encoding='utf-8'))
table=next(t for t in tables if t['source']['name'].endswith('AcupointNormalTable'))
xml={int(r['attributes']['m_nAcupointID']):r['attributes'] for r in table['rows'] if 'm_nAcupointID' in r['attributes']}
assert set(rows)==set(xml) and len(rows)==raw['header']['count']==12543
fields=sorted({k for r in xml.values() for k in r if k.startswith(('m_n','m_f','fCD')) and not k.endswith('Name')})
def word(field,value):
    number=decimal.Decimal(value)
    if field.startswith(('m_f','fCD')):return struct.pack('<f',float(number))
    if number!=number.to_integral_value():raise ValueError('Noninteger '+field)
    return struct.pack('<I',int(number)&0xffffffff)
report={};offsets={}
sample=list(xml)[::47]+list(xml)[:150]+list(xml)[-150:]
for field in fields:
    try:
        values={word(field,r.get(field,'0')) for r in xml.values()}
    except decimal.InvalidOperation:continue
    candidates=list(range(0,raw['header']['stride']-3,4))
    for rid in sample:
        expected=word(field,xml[rid].get(field,'0'));candidates=[o for o in candidates if rows[rid][o:o+4]==expected]
        if not candidates:break
    for rid in xml:
        expected=word(field,xml[rid].get(field,'0'));candidates=[o for o in candidates if rows[rid][o:o+4]==expected]
        if not candidates:break
    report[field]={'distinct_values':len(values),'matching_offsets':candidates,'all_rows_match':bool(candidates)}
    if len(candidates)==1:offsets[field]=candidates[0]
result={'source':'static/cultivation/runtime_20261030_224210/events.jsonl','row_count':12543,'stride':raw['header']['stride'],
        'xml_source':table['source'],'offsets':offsets,'fields':report,'missing_ids':[],'extra_ids':[]}
string_matches=[]
for rid,data in rows.items():
    field=data[216:232];tag=field[15]
    if tag&128:raise ValueError('XiuWeiMax unexpectedly uses external string storage')
    value=field[:15-tag].decode('ascii') or '0'
    if decimal.Decimal(value)!=decimal.Decimal(xml[rid].get('m_nXiuWeiMax','0')):string_matches.append(rid)
result['string_fields']={'m_nXiuWeiMax':{'offset':216,'type':'inline SSO numeric literal','mismatch_ids':string_matches}}
assert not string_matches
report['m_nXiuWeiMax']={'distinct_values':len({xml[r].get('m_nXiuWeiMax','0') for r in xml}),
                      'matching_offsets':[216],'all_rows_match':True,'type':'inline SSO numeric literal; see string_fields'}
(ROOT/'runtime_crosscheck.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'rows':len(rows),'offsets':offsets,'unmatched':[f for f,r in report.items() if not r['all_rows_match']],
                  'constant_ambiguous':[f for f,r in report.items() if len(r['matching_offsets'])>1]},ensure_ascii=False,indent=2))
