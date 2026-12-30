"""Read retained native XML for rating research; no gameplay/save writes."""
from pathlib import Path
import json,mmap,re,hashlib,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
def main():
    names=[];samples={};tables=[]
    with SOURCE.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
        for tag in (b'stUnitAttrZhanliTransTable',b'stUnitAttrGongliTransTable',b'stUnitAttrJianxinTransTable'):
            at=0
            while (at:=data.find(b'<'+tag+b'>',at))>=0:
                start=data.rfind(b'<NewObj',max(0,at-300),at);end=data.find(b'</NewObj>',at,at+10_000_000)
                if start>=0 and end>=0:
                    raw=data[start:end+9];name=tag.decode();file=f'{name}_{start}.xml';(HERE/file).write_bytes(raw)
                    tables.append(dict(name=name,offset=start,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=file))
                at+=len(tag)
        for match in re.finditer(rb'ObjName="([^"]+)"',data):
            name=match[1].decode('utf-8','replace')
            if re.search('Gongli|GongLi|Zhanli|ZhanLi|Score|PRIME_ATTR_LEVEL',name):
                names.append((match.start(),name))
                start=data.rfind(b'<NewObj',max(0,match.start()-40),match.start())
                end=data.find(b'</NewObj>',match.end(),match.end()+20_000_000)
                if start>=0 and end>=0:
                    raw=data[start:end+9];file=f'{name.replace(".","_")}_{start}.xml'
                    (HERE/file).write_bytes(raw)
                    tables.append(dict(name=name,offset=start,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=file))
        for term in [b'prime_attr_gongli',b'fGongli',b'nGongli',b'nGongLi',b'iGongLi',b'nZhanli',b'nZhanLi',b'GongliScore',b'GongLiScore',b'ZhanliScore']:
            hits=[];at=0
            while len(hits)<6:
                at=data.find(term,at)
                if at<0:break
                start=data.rfind(b'<NewObj',max(0,at-20_000_000),at)
                hits.append(dict(offset=at,header=data[start:start+180].decode('utf-8','replace') if start>=0 else None,context=data[max(0,at-130):at+280].decode('utf-8','replace')))
                at+=len(term)
            samples[term.decode()]=hits
    result=dict(source=str(SOURCE),tables=tables,names=names,field_samples=samples)
    (HERE/'resource_scan.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('TABLES',names)
    print('SAMPLES',json.dumps(samples,ensure_ascii=False)[:16000])
if __name__=='__main__':main()
