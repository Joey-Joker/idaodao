"""Canonical original Xinfa rows; enum names retained, no guessed conversions."""
from pathlib import Path
import hashlib,json,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
def build():
    inventory=json.loads((HERE/'resource_inventory.json').read_text(encoding='utf-8'))
    tables={}
    for source in inventory:
        raw=(HERE/source['file']).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=source['sha256']:raise ValueError('source identity')
        text=re.sub(r'\s+\[[^\]]+\]="[^"]*"','',raw.decode('utf-8-sig').replace('[NewObj]','NewObj'))
        root=ET.fromstring(text);table=list(root)[0];rows=[]
        for parent in table:
            for row in parent:
                if not row.attrib:continue
                fields=dict(row.attrib)
                for child in row:
                    fields[child.tag]=[dict(v.attrib) for v in child]
                rows.append(fields)
        if table.tag in tables:raise ValueError('duplicate canonical table')
        tables[table.tag]={'source':source,'rows':rows}
    result={'schema_version':1,'source':'original decompressed TableBin','tables':tables}
    (HERE/'catalog.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print({k:len(v['rows']) for k,v in tables.items()})
if __name__=='__main__':build()
