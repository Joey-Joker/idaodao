"""Summarize the selected owned session's recent skill requests only."""
from pathlib import Path
import collections,json,sys
root=Path(__file__).resolve().parents[1]
path=root/'offline_sessions'/((sys.argv[1] if len(sys.argv)>1 else '6b04432cb16b402785b2f8dc4d68b1aa')+'.server.jsonl')
rows=[];counts=collections.Counter()
with path.open(encoding='utf-8')as stream:
    for line in stream:
        if not line.endswith('\n'):continue
        row=json.loads(line);kind=row.get('kind','')
        if kind.startswith(('skill_cast','unsupported_spell','local_role','career_initialized')):
            if kind=='career_initialized':row={k:v for k,v in row.items() if k in ('time','kind','career','actor')}
            rows.append(row)
        if kind=='request':counts[row['mid']]+=1
print(json.dumps(rows[-60:],ensure_ascii=False,indent=2));print('REQUESTS',[(hex(k),v)for k,v in counts.most_common(30)])
