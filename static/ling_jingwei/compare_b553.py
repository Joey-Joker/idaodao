from pathlib import Path
import json,hashlib
root=Path('analysis/codex_takeover/offline_sessions')
def read(prefix):
 path=next(root.glob(prefix+'*.server.jsonl'))
 return [json.loads(s) for s in path.read_text(encoding='utf8').splitlines()]
old=read('5caf');new=read('b553')
for mid in (0x207f,0x19fc,0x8a18):
 a=[bytes.fromhex(r['hex']) for r in old if r['kind']=='response' and r.get('mid')==mid]
 b=[bytes.fromhex(r['hex']) for r in new if r['kind']=='response' and r.get('mid')==mid]
 print(hex(mid),'old',len(a),'new',len(b),'old_last == new_first/last',bool(a and b and a[-1]==b[0]),bool(a and b and a[-1]==b[-1]))
 print('old bytes unique',[(len(p),hashlib.sha256(p).hexdigest()[:12]) for p in dict.fromkeys(a)])
 print('new bytes unique',[(len(p),hashlib.sha256(p).hexdigest()[:12]) for p in dict.fromkeys(b)])
 print('oldtimes',[round(r['time'],3) for r in old if r['kind']=='response' and r.get('mid')==mid][-5:])
