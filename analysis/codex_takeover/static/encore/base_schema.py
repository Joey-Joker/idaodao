import sys,json
from pathlib import Path
sys.path.insert(0,'analysis/codex_takeover/static');import current_listen_static as m
for a,b in ((0x3b2ed00,0x1100),(0x3ae4000,0xad0),(0x3ae5340,0x5e0),(0x391dcd0,0x100)):
 m.dis(a,b)
p='analysis/codex_takeover/offline_sessions/85ed305dbef44330bf432d37c96f45cc.server.jsonl'
for line in open(p,encoding='utf8'):
 r=json.loads(line)
 if r.get('kind')=='request' and r.get('mid') in range(4441,4449):print('ACTUAL',r)
