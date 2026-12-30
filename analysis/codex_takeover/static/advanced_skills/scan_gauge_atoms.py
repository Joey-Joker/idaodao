"""Bounded literal locations in original decompressed resource corpus.

Adjacent bytes are diagnostic evidence, not a field schema or numeric rule.
"""
from pathlib import Path
import json,mmap
ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT.parent/'server_build/out/tablebin_decomp.bin'
rows=[]
with SOURCE.open('rb') as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as mm:
    for token in (b'Custom0',b'ShenQi',b'17131101',b'171405'):
        pos=0;hits=[]
        while True:
            at=mm.find(token,pos)
            if at<0:break
            hits.append(at);pos=at+len(token)
            if len(hits)>100000:raise ValueError('atom occurrence budget')
        samples=[]
        for at in hits[:24]:
            start=max(0,at-180);raw=mm[start:at+220]
            samples.append(dict(offset=at,window_start=start,hex=raw.hex(),
                diagnostic_text=raw.decode('utf8','backslashreplace')))
        rows.append(dict(token=token.decode(),count=len(hits),offsets=hits,samples=samples))
Path(__file__).with_name('gauge_atom_locations.json').write_text(json.dumps(dict(source=str(SOURCE),rows=rows),ensure_ascii=False,indent=2),encoding='utf8')
print([(r['token'],r['count'])for r in rows])
for row in rows:
    if row['token']=='Custom0':
        for sample in row['samples'][:5]:print(sample['offset'],repr(sample['diagnostic_text']))
