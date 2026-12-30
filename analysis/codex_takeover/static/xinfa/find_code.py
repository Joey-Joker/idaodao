"""Find bounded immediate byte sequences in historical text; disassemble context."""
import sys,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
from inspect_native import m
needle=bytes.fromhex(sys.argv[1])
for region in m.MAP['regions']:
 code=m.DUMP[region['off']:region['off']+region['size']];start=0
 while (start:=code.find(needle,start))>=0:
  va=region['va']+start
  print('MATCH',hex(va));m.dis(va-int(sys.argv[2],0) if len(sys.argv)>2 else va,0xb0)
  start+=1
