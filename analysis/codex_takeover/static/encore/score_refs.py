from pathlib import Path
import sys,re,struct
sys.path.insert(0,'analysis/codex_takeover/static');import current_listen_static as m
T={0x57eacb0:'score_rsp',0x57ead78:'claim_req',0x57ead98:'claim_rsp'}
for r in m.MAP['regions']:
 d=m.DUMP[r['off']:r['off']+r['size']]
 for h in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d](....)',d,re.S):
  va=r['va']+h.start();t=va+7+struct.unpack('<i',h[1])[0]
  if t in T:print('REF',T[t],hex(va));m.dis(va,90)
