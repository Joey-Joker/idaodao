import sys,contextlib
from pathlib import Path
H=Path(__file__).resolve().parent;sys.path.insert(0,str(H.parent));import current_listen_static as s
s.PE.parse_data_directories(directories=[3]);fs=[]
for e in s.PE.DIRECTORY_ENTRY_EXCEPTION:
 a=e.struct.BeginAddress+s.IB;b=e.struct.EndAddress+s.IB
 if 0x39953a0<=a<0x3995d10 or 0x3939430<=a<0x39395c0 or 0x39654a0<=a<0x39656c0:fs.append((a,b))
with (H/'treasure_nested_native.txt').open('w',encoding='utf8')as o,contextlib.redirect_stdout(o):
 for a,b in fs:s.dis(a,b-a)
print('functions',len(fs))
