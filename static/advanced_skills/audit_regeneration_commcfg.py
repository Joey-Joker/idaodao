"""Retain exact clear CommCfg objects; no game or runtime mutation."""
from pathlib import Path
import hashlib,json,mmap,re,sys,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'static/feature_resources'))
from extract_tables import extract_at
SOURCE=ROOT.parent/'server_build/out/tablebin_decomp.bin'
rows=[]
with SOURCE.open('rb') as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as mm:
    pos=0
    while len(rows)<8:
        hit=mm.find(b'<CommCfgTable>',pos)
        if hit<0:break
        pos=hit+14;offset,raw=extract_at(mm,hit)
        filename=f'CommCfgTable_{offset}.xml'
        Path(__file__).with_name(filename).write_bytes(raw)
        fixed=re.sub(rb'\[([A-Za-z0-9_]+)\]',rb'\1',raw)
        doc=ET.fromstring(fixed)
        attrs=[dict(node.attrib) for node in doc.iter() if node.attrib]
        matches=[]
        for a in attrs:
            for key,value in a.items():
                if re.search(r'wudu|poison|feique|shenqi|custom.?0|soul|蝙蝠|蜃|噬魂|回气',key+' '+value,re.I):
                    matches.append(dict(field=key,value=value))
        rows.append(dict(source=str(SOURCE),offset=offset,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=filename,attribute_count=sum(len(a) for a in attrs),matches=matches))
record=dict(scope='Clear original CommCfg tables only; rejected20percent policy is not enabled',tables=rows)
Path(__file__).with_name('regeneration_commcfg_audit.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(record,ensure_ascii=False,indent=2))
