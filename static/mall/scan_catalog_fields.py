"""Bounded evidence for commodity-like XML attributes, including anonymous tables."""
from pathlib import Path
import mmap,re,json,collections
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
with SOURCE.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
    out=[];counts=collections.Counter()
    for m in re.finditer(rb'\b([A-Za-z_][A-Za-z_0-9]*(?:Cmdt|Commodity|Goods|Product|Yuanbao|Price)[A-Za-z_0-9]*)="',mm):
        key=m[1].decode();counts[key]+=1
        if counts[key]>2:continue
        start=mm.rfind(b'<NewObj',0,m.start())
        out.append(dict(key=key,offset=m.start(),header=mm[start:start+160].decode('utf-8','replace'),
                        context=mm[max(0,m.start()-100):m.start()+200].decode('utf-8','replace')))
    (HERE/'catalog_field_hits.json').write_text(json.dumps({'counts':counts,'samples':out},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(counts,ensure_ascii=False))
