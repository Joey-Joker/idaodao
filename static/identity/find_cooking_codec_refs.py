import sys,re,struct,contextlib
from pathlib import Path
H=Path('analysis/codex_takeover/static/identity');sys.path.insert(0,str(H.parent));import current_listen_static as s
raw=s.EXE_PATH.read_bytes();targets={}
for t in [b'[stCook_req]',b'[stCook_rsp]',b'[stCooking_pkg]',b'nCookBook',b'CookBookInfo',b'[nRecipe_id]',b'[nRecipeId]']:
 o=raw.find(t)
 if o>=0:targets[s.IB+s.PE.get_rva_from_offset(o)]=t.decode()
with (H/'cooking_codec_refs_native.txt').open('w',encoding='utf8') as out,contextlib.redirect_stdout(out):
 print(targets)
 pattern=re.compile(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
 for r in s.MAP['regions']:
  b=s.DUMP[r['off']:r['off']+r['size']]
  for m in pattern.finditer(b):
   va=r['va']+m.start();q=va+7+struct.unpack_from('<i',b,m.start()+3)[0]
   if q in targets:print('XREF',targets[q],hex(va));s.dis(va-20,80)
print(H/'cooking_codec_refs_native.txt')
