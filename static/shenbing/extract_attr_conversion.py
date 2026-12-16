"""Recover exact original attribute conversion tables, including None objects."""
from pathlib import Path
import hashlib,json,mmap,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent;SOURCE=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
NAMES=('UnitAttrTransformTable','UnitAttrTransformGroupTable','UnitAttrTransformDetailTable','UnitAttrGrowthTable','UNIT_ATTR_RES_TABLE','UNIT_ATTR_RES_DEFINITION_TABLE','UNIT_PRIME_ATTR_RES_DEFINITION_TABLE')
def main():
    result=[];seen=set()
    with SOURCE.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
        for name in NAMES:
            offset=0
            while (offset:=data.find(('<'+name+'>').encode(),offset))>=0:
                start=max(data.rfind(b'<NewObj',max(0,offset-4096),offset),data.rfind(b'<[NewObj]',max(0,offset-4096),offset))
                offset+=len(name)+2
                if start<0 or start in seen:continue
                seen.add(start);close=b'</[NewObj]>' if data[start:start+2]==b'<[' else b'</NewObj>'
                end=data.find(close,offset,min(len(data),start+20_000_000))
                if end<0:raise ValueError('XML bounds')
                raw=bytes(data[start:end+len(close)]);filename=f'attribute_{name}_{start}.xml';(HERE/filename).write_bytes(raw)
                text=raw.decode('utf-8-sig').replace('[NewObj]','NewObj');text=re.sub(r'\s+\[[^\]]+\]="[^"]*"','',text)
                root=ET.fromstring(text);rows=[dict(tag=e.tag,attributes=dict(e.attrib),children=[dict(tag=c.tag,attributes=dict(c.attrib))for c in e])for e in root.find(name).iter()if e.attrib and 'IsStaticArray'not in e.attrib]
                result.append(dict(table=name,offset=start,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=filename,rows=rows))
    (HERE/'attribute_conversion_resources.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps([dict(table=t['table'],rows=len(t['rows']),offset=t['offset'])for t in result],ensure_ascii=False))
if __name__=='__main__':main()
