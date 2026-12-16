from pathlib import Path
import re,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
from inspect_native import m
for h in re.finditer(rb'[ -~]{4,}',m.rd(0x563f800,0x2200)):
 print(hex(0x563f800+h.start()),h[0].decode())
