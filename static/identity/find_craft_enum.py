from pathlib import Path
import sys,re,struct,contextlib,json
H=Path('analysis/codex_takeover/static/identity');sys.path.insert(0,str(H.parent));import current_listen_static as s
raw=s.EXE_PATH.read_bytes();targets={}
for term in [b'CRAFT_NPC',b'CRAFT_ATLAS',b'CRAFT_MAIN_WEAPON',b'CRAFT_COOKING',b'CRAFT_HORSE_EQUIP',b'CRAFT_DONGJIAN']:
 p=0
 while (p:=raw.find(term+b'\0',p))>=0:targets[s.IB+s.PE.get_rva_from_offset(p)]=term.decode();p+=len(term)
pat=re.compile(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
with (H/'craft_enum_refs_native.txt').open('w',encoding='utf8') as o,contextlib.redirect_stdout(o):
 for r in s.MAP['regions']:
  b=s.DUMP[r['off']:r['off']+r['size']]
  for m in pat.finditer(b):
   va=r['va']+m.start();q=va+7+struct.unpack_from('<i',b,m.start()+3)[0]
   if q in targets:print('XREF',targets[q],hex(va));s.dis(va-15,60)
print(H/'craft_enum_refs_native.txt')
