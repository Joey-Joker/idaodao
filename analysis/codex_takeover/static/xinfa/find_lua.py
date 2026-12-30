"""Read-only bounded native Lua registration lookup."""
import sys,struct,re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
from inspect_native import m
raw=m.EXE_PATH.read_bytes()
terms=sys.argv[1:] or ['Xinfa','XinFa','Acupoint']
for term in terms:
 for match in re.finditer(rb'[ -~]{0,70}'+re.escape(term.encode())+rb'[ -~]{0,100}\x00',raw):
  b=match.group()[:-1];off=match.start()
  try:va=m.IB+m.PE.get_rva_from_offset(off)
  except Exception:continue
  if not 0x5200000<va<0x5900000:continue
  needle=struct.pack('<Q',va);p=0;refs=[]
  while (p:=raw.find(needle,p))>=0:
   try:rva=m.IB+m.PE.get_rva_from_offset(p)
   except Exception:p+=1;continue
   refs.append((hex(rva),hex(struct.unpack_from('<Q',raw,p+8)[0]),hex(struct.unpack_from('<Q',raw,p-8)[0])))
   p+=1
  print(hex(va),b.decode(),refs)

