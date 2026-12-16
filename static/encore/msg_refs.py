from pathlib import Path
import sys,re,struct
sys.path.insert(0,'analysis/codex_takeover/static');import current_listen_static as m
T={0x57ed1e8:'base_req',0x57ed210:'base_rsp',0x57ed2d8:'list_req',0x57ed308:'list_rsp',0x57ed368:'explore_req',0x57ed390:'explore_rsp',0x57ed3b8:'wish_req',0x57ed3e0:'wish_rsp',0x54f9288:'activity_table',0x51fa9d0:'activity_cfg',0x51fa4b8:'main_cfg',0x51fa7c8:'wish_cfg'}
T={0x57ff6d0:'BASE_REQ',0x5800578:'LIST_RSP',0x58005b0:'LIST_REQ',0x58005e8:'WISH_RSP',0x5800618:'WISH_REQ',0x5800648:'DRAW_RSP',0x5800678:'DRAW_REQ',0x58006a8:'BASE_RSP',0x5644ab8:'PANEL'}
for r in m.MAP['regions']:
 d=m.DUMP[r['off']:r['off']+r['size']]
 for h in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d](....)',d,re.S):
  va=r['va']+h.start();t=va+7+struct.unpack('<i',h[1])[0]
  if t in T:print('REF',T[t],hex(va));m.dis(va-25,100)
