from pathlib import Path
import sys,json,contextlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'jingmai'))
from select_codec import select
import current_listen_static as m
HERE=Path(__file__).resolve().parent
rows=[]
with (HERE/'transport_native.txt').open('w',encoding='utf-8') as out,contextlib.redirect_stdout(out):
 m.dis(0x3c4f600,0x910)
 for mid in range(0x4e21,0x4e31):
  try:
   call,leaf=select(mid,start=0x3c4f730)
   row=dict(mid=hex(mid),call=hex(call),decoder=hex(leaf))
   print('OPCODE',row);m.dis(leaf,0x500)
  except ValueError as e:row=dict(mid=hex(mid),inline_or_unresolved=str(e));print(row)
  rows.append(row)
(HERE/'transport_routes.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
print(json.dumps(rows,indent=2))
