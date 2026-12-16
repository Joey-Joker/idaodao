from pathlib import Path
import sys,contextlib
H=Path(__file__).resolve().parent;sys.path.insert(0,str(H.parent));import current_listen_static as s
s.PE.parse_data_directories(directories=[3]);rows=[]
for e in s.PE.DIRECTORY_ENTRY_EXCEPTION:
 a=e.struct.BeginAddress+s.IB;b=e.struct.EndAddress+s.IB
 if 0x3995d00<=a<=0x399ad00 or 0x1d205d0<=a<=0x1d20ef0 or a<=0x3502cfb<b:rows.append((a,b))
with (H/'treasure_codecs_native.txt').open('w',encoding='utf8')as o,contextlib.redirect_stdout(o):
 for a,b in rows:s.dis(a,b-a)
print('functions',len(rows))
