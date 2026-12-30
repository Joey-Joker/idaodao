import sys,re,struct,contextlib
from pathlib import Path
H=Path('analysis/codex_takeover/static/identity');sys.path.insert(0,str(H.parent));import current_listen_static as s
raw=s.EXE_PATH.read_bytes();ts={}
for t in [b'XYERR_CRAFT_COOKING_MAT_USE_LEVEL',b'XYERR_CRAFT_COOKING_MAT_NOT_LEARN',b'XYERR_COOKING_USE_SAME_COOK_MATERIAL_ITEM_TWICE',b'iUnlockLevel',b'iUnlockProf',b'iCriticalProductId',b'rewardPracticePercentage']:
 pos=0
 while (pos:=raw.find(t+b'\0',pos))>=0:ts[s.IB+s.PE.get_rva_from_offset(pos)]=t.decode();pos+=len(t)
pat=re.compile(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
with (H/'cooking_gate_refs_native.txt').open('w',encoding='utf8') as out,contextlib.redirect_stdout(out):
 for r in s.MAP['regions']:
  b=s.DUMP[r['off']:r['off']+r['size']]
  for m in pat.finditer(b):
   va=r['va']+m.start();q=va+7+struct.unpack_from('<i',b,m.start()+3)[0]
   if q in ts:print('XREF',ts[q],hex(va));s.dis(va-20,65)
print(H/'cooking_gate_refs_native.txt')
