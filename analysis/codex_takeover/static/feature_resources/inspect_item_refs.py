"""Bounded exact-reference inspection of an already decompressed local stream."""
from pathlib import Path
import mmap
import json

OUT = Path(__file__).resolve().parent
SOURCE = OUT.parents[3] / 'analysis/server_build/out/tablebin_decomp.bin'
results = []
with SOURCE.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
    for term in ['jinchuangyao', '金疮药', '33350001', '33350002']:
        needle, pos = term.encode(), 0
        matches = []
        while len(matches) < 16:
            hit = mm.find(needle, pos)
            if hit < 0:
                break
            matches.append(dict(offset=hit, context=mm[max(0,hit-180):hit+300].decode('utf8','replace')))
            pos = hit+len(needle)
        results.append(dict(term=term, capped=len(matches)==16, matches=matches))
    p = 177748096
    start = mm.rfind(b'<NewObj', p-20000, p)
    print('Skill description container:', start, mm[start:start+280].decode('utf8','replace'))
(OUT/'item_reference_contexts.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf8')
for r in results:
    print(r['term'],len(r['matches']),r['capped'])
    for row in r['matches'][:5]:
        print(row['offset'], row['context'])
