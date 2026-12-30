import sys,re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
from inspect_native import m
for h in re.finditer(rb'[ -~]{5,}',m.EXE_PATH.read_bytes()):
 text=h[0].decode()
 if ('CONT' in text or 'Cont' in text) and any(v in text for v in ('QSCONT','E_CONT','CONTAINER_','ItemContainer','Lingshi','LingShi','LIS_EQUIP')):
  print(hex(m.IB+m.PE.get_rva_from_offset(h.start())),text)
