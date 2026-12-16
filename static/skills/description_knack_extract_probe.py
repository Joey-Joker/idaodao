"""Temporary bounded inventory of current Knack objects, no target interaction."""
from pathlib import Path
import mmap,re,json,hashlib
ROOT=Path(__file__).resolve().parents[4]
OUT=ROOT/'analysis/codex_takeover/static/knack';OUT.mkdir(exist_ok=True)
source=ROOT/'analysis/server_build/out/tablebin_decomp.bin'
rows=[]
with source.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
    for m in re.finditer(rb'<NewObj ObjName="Data\.Table\.Knack\.([^\"]+)"',mm):
        start=m.start();depth=0;raw=None;window=mm[start:start+32_000_000]
        for tag in re.finditer(rb'<NewObj\b|</NewObj>',window):
            depth+=-1 if tag[0].startswith(b'</') else 1
            if not depth:raw=window[:tag.end()];break
        if raw is None:raise ValueError('Unbounded Knack object')
        name=m[1].decode();dest=OUT/(name+'.xml');dest.write_bytes(raw)
        rows.append(dict(name=name,source=str(source.relative_to(ROOT)),offset=start,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=dest.name))
(OUT/'source_inventory.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
print(json.dumps(rows,indent=2))
