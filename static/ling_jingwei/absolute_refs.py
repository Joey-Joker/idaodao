import sys,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
from inspect_native import m
raw=m.EXE_PATH.read_bytes();target=int(sys.argv[1],0);pattern=struct.pack('<Q',target)
i=0
while (i:=raw.find(pattern,i))>=0:
 print(hex(m.IB+m.PE.get_rva_from_offset(i)));i+=1
