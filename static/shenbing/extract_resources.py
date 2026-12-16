"""Read original Shenbing table XML from the already decompressed TableBin."""
from pathlib import Path
import hashlib,json,mmap,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
def run():
    inventory=[];tables=[];seen=set()
    with SOURCE.open('rb') as handle,mmap.mmap(handle.fileno(),0,access=mmap.ACCESS_READ) as data:
        candidates=[]
        for hit in re.finditer(rb'<(?:\[NewObj\]|NewObj)\s+ObjName="([^"\r\n]+)"',data):
            name=hit[1].decode('utf-8','replace')
            if any(w in name.lower() for w in ('shenbing','shenbingjiazi','zhiliao')):candidates.append((hit.start(),hit.end(),name))
        # Several real split tables have ObjName="None" and only GameObj
        # mFullName identifies the table. Match their exact top-level class.
        for hit in re.finditer(rb'<(ShenbingPttTable|ShenbingLevelPttTable|ZhiliaoPttTable|ZhiliaoLevelPttTable|ShenbingExtraDescTable|ZhiliaoExtraDescTable)>',data):
            start=max(data.rfind(b'<NewObj',max(0,hit.start()-4096),hit.start()),data.rfind(b'<[NewObj]',max(0,hit.start()-4096),hit.start()))
            if start>=0:candidates.append((start,hit.end(),hit[1].decode()))
        for start,content,name in sorted(candidates):
            if start in seen:continue
            seen.add(start)
            close=b'</[NewObj]>' if data[start:start+2]==b'<[' else b'</NewObj>'
            end=data.find(close,content,min(len(data),start+20_000_000))
            if end<0:raise ValueError('unterminated table '+name)
            raw=bytes(data[start:end+len(close)])
            match=re.search(rb'<GameObj[^>]*mFullName="([^"]+)"',raw)
            if match and match[1] not in (b'None',b''):name=match[1].decode('utf-8','replace')
            filename=re.sub(r'[^A-Za-z0-9_.-]','_',name)+'_'+str(start)+'.xml'
            (HERE/filename).write_bytes(raw)
            source=dict(name=name,offset=start,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=filename)
            inventory.append(source)
            text=raw.decode('utf-8-sig').replace('[NewObj]','NewObj')
            text=re.sub(r'\s+\[[^\]]+\]="[^"]*"','',text)
            try:
                root=ET.fromstring(text)
                rows=[dict(tag=e.tag,attributes=dict(e.attrib),children=[dict(tag=c.tag,attributes=dict(c.attrib)) for c in e]) for e in root.iter() if e is not root and e.attrib and not ('IsStaticArray' in e.attrib or 'RefObj' in e.attrib)]
                tables.append(dict(source=source,rows=rows))
            except Exception as error:source['parse_error']=str(error)
    (HERE/'resource_inventory.json').write_text(json.dumps(inventory,ensure_ascii=False,indent=2),encoding='utf-8')
    (HERE/'resource_tables.json').write_text(json.dumps(tables,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps([dict(name=t['source']['name'],offset=t['source']['offset'],rows=len(t['rows'])) for t in tables],ensure_ascii=False))
if __name__=='__main__':run()
