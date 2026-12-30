from pathlib import Path
import mmap,re,json
HERE=Path(__file__).resolve().parent
src=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
with src.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
    names=[]
    for m in re.finditer(rb'<NewObj ObjName="([^"]+)"',mm):
        name=m[1].decode('utf-8','replace')
        if any(s in name.lower() for s in ('normalitem','itemtable','equipment','useitem')):
            names.append([m.start(),name])
    for term in ['商城','点券','2220250']:
        at=0;hits=[]
        for _ in range(5):
            at=mm.find(term.encode(),at)
            if at<0:break
            start=mm.rfind(b'<NewObj',0,at)
            hits.append(dict(offset=at,object=mm[start:start+180].decode('utf-8','replace'),context=mm[max(0,at-90):at+160].decode('utf-8','replace')))
            at+=len(term.encode())
        print(term,json.dumps(hits,ensure_ascii=False))
    print(json.dumps(names,ensure_ascii=False))
