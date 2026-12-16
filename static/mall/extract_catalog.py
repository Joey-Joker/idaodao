"""Read-only shop-related XML extraction from existing decoded table archive."""
from pathlib import Path
import mmap,re,json
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
if __name__=='__main__':
    index=[]
    with SOURCE.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
        for m in re.finditer(rb'<(?:\[)?NewObj(?:\])?\s+ObjName="([^"\r\n]+)"',mm):
            name=m[1].decode('utf-8','replace')
            if not any(s in name.lower() for s in ('mall','shop','commodity','goods','yuanbao','store','cash','purchase')):continue
            start=m.start();close=b'</[NewObj]>' if mm[start:start+9]==b'<[NewObj]' else b'</NewObj>'
            end=mm.find(close,m.end())
            if end<0 or end-start>30000000:continue
            raw=mm[start:end+len(close)]
            dest=HERE/(name.replace('.','_')+'.xml')
            dest.write_bytes(raw)
            index.append(dict(name=name,offset=start,size=len(raw),file=dest.name))
    (HERE/'table_index.json').write_text(json.dumps(index,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(index,ensure_ascii=False,indent=2))
