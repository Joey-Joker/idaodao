import json,collections
from pathlib import Path
p=Path('analysis/codex_takeover/offline_sessions/34c50427162a43fca6a5a5fe98b63f4e.server.jsonl')
rows=[json.loads(s) for s in p.read_text(encoding='utf8').splitlines() if s]
out=[]
for r in rows:
 mid=r.get('mid',-1)
 if r['kind']=='request' and (mid in (0x3e80,) or 0x19fb<=mid<=0x1a0a or 0x206c<=mid<=0x2081 or 0x8a17<=mid<=0x8a20):out.append(r)
 elif 'cultivation' in r['kind']:out.append(r)
print('MATCHES',len(out))
for r in out[-40:]:print(json.dumps(r,ensure_ascii=False))
Path('analysis/codex_takeover/static/ling_jingwei/session_34c504_actions.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
