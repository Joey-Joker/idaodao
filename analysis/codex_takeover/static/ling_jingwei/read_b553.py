import json,collections
from pathlib import Path
path=Path('analysis/codex_takeover/offline_sessions/b553943eefa54e999894a511b729f795.server.jsonl')
rows=[json.loads(line) for line in path.read_text(encoding='utf8').splitlines()]
print('events',len(rows),'requests',sum(r['kind']=='request' for r in rows))
for i,r in enumerate(rows):
 mid=r.get('mid',-1);kind=r['kind']
 if mid in (0x402,0x19fb,0x19fc,0x207e,0x207f,0x8a17,0x8a18) or ('cultivation' in kind) or ('error' in kind):
  print(i,round(r['time'],3),kind,hex(mid),r.get('length'),r.get('hex','')[:220],{k:v for k,v in r.items() if k not in ('kind','time','mid','length','hex','truncated')})
print('last_requests')
for r in [r for r in rows if r['kind']=='request'][-30:]:print(round(r['time'],3),hex(r.get('mid',0)),r.get('length'),r.get('hex','')[56:140])
