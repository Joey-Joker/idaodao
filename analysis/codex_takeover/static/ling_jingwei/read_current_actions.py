import json
from pathlib import Path
p=Path('analysis/codex_takeover/offline_sessions/2070469c06b747ec979933ec1e4ec3be.server.jsonl')
for s in p.open(encoding='utf8'):
 r=json.loads(s);mid=r.get('mid',-1)
 if 'cultivation' in r['kind'] or (r['kind']=='request' and (mid==0x3e80 or 0x19fb<=mid<=0x1a0a or 0x206c<=mid<=0x2081)):print(json.dumps(r,ensure_ascii=False))
