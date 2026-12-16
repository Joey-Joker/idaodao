"""Bounded original merchant localized rules; no target interaction."""
from pathlib import Path
import mmap,re,json,hashlib
HERE=Path(__file__).resolve().parent
source=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
with source.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
    anchor=mm.find(b'UI_SHANGGU_TIME_LIMIT_TIPS')
    raw=mm[anchor-12000:anchor+24000]
    rows=[]
    for m in re.finditer(rb'<mItems key="(UI_SHANGGU_[^"]+)" Value="([^"]*)"/>',raw):
        rows.append(dict(key=m[1].decode(),value=m[2].decode('utf8'),offset=anchor-12000+m.start()))
doc=dict(source=str(source),slice_sha256=hashlib.sha256(raw).hexdigest(),rows=rows)
(HERE/'merchant_localization.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
for row in rows:print(row['key'],row['value'])
