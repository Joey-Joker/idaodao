"""Canonical original XML rows, retaining absent fields instead of guessing defaults."""
from pathlib import Path
import json,re,xml.etree.ElementTree as ET
from build_catalog import TABLES,KEYS
HERE=Path(__file__).resolve().parent
def scalar(text):
    if re.fullmatch(r'-?[0-9]+',text):return int(text)
    if text in ('TRUE','FALSE'):return text=='TRUE'
    return text
def main():
    inventory=json.loads((HERE/'resource_inventory.json').read_text(encoding='utf-8'))
    tables={};sources={}
    for table in TABLES:
        choices=[s for s in inventory if s['name']=='Data.Table.Shenbing.'+table+'0']
        if len(choices)!=1:raise ValueError('Ambiguous original XML '+table)
        source=choices[0];text=(HERE/source['file']).read_text(encoding='utf-8-sig').replace('[NewObj]','NewObj')
        text=re.sub(r'\s+\[[^\]]+\]="[^"]*"','',text)
        node=ET.fromstring(text).find(table);key=KEYS[table];rows={}
        for row in node.iter():
            if key not in row.attrib:continue
            obj={k:scalar(v) for k,v in row.attrib.items()}
            for array in row:
                if 'IsStaticArray' not in array.attrib:continue
                obj[array.tag]=[scalar(e.attrib['v']) for e in array if 'v'in e.attrib]
            value=str(obj[key])
            if value in rows:raise ValueError('Duplicate XML row ID '+table+':'+value)
            rows[value]=obj
        tables[table]=rows;sources[table]=source
    costs={};errors=[]
    for table in ('ShenbingLevelPttTable','ZhiliaoLevelPttTable'):
        costs[table]={}
        for key,row in tables[table].items():
            ids=row.get('dwCostItemIdArray',[]);counts=row.get('m_nCostItemNumArray',[])
            if len(ids)!=len(counts):errors.append(dict(table=table,row_id=int(key),reason='Cost-array length mismatch'))
            costs[table][key]=dict(money={'2':row.get('m_nMoney2Cost'),'14':row.get('m_nMoney14Cost')},
                source_omits_money_fields=[k for k in ('m_nMoney2Cost','m_nMoney14Cost') if k not in row],
                items=[dict(template_id=i,quantity=n) for i,n in zip(ids,counts)],source=dict(table=table,row_id=int(key)))
    linked={}
    for key,row in tables['ShenbingPttTable'].items():
        linked[key]=dict(original=row,level_row_ids=sorted([r['m_nShenbingLevelId'] for r in tables['ShenbingLevelPttTable'].values() if r['m_nShenbingId']==int(key)],
            key=lambda i:tables['ShenbingLevelPttTable'][str(i)]['m_nShenbingLevel']),zhiliao_ids=row.get('m_nZhiliaoIdArray',[]),extra_description=tables['ShenbingExtraDescTable'].get(key))
    result=dict(schema='original-shenbing-xml-resources',version=1,sources=sources,tables=tables,shenbing=linked,cost_rows=costs,errors=errors,
        limitations=['XML source fields and arrays retained verbatim as typed scalars; absent money fields are null, not invented zero.',
                     'Native current Retail tables must confirm loaded values/defaults before transactional cost policy uses this source.',
                     'strPropertyDesc is original display text, not a fabricated attribute formula.'])
    (HERE/'catalog_xml.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(counts={t:len(r) for t,r in tables.items()},errors=errors),ensure_ascii=False))
if __name__=='__main__':main()
