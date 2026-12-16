from pathlib import Path
import re,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
from inspect_native import m
raw=m.EXE_PATH.read_bytes();rows=[]
for hit in re.finditer(rb'[ -~]{5,}',raw):
 text=hit[0].decode('ascii')
 if any(v in text for v in ('Chess','CHESS','chess')):
  try:va=m.IB+m.PE.get_rva_from_offset(hit.start())
  except Exception:continue
  rows.append([hex(va),text])
Path('analysis/codex_takeover/static/ling_jingwei/chess_strings.json').write_text(json.dumps(rows,indent=2),encoding='utf8')
print('\n'.join(str(r) for r in rows if any(v in r[1] for v in ('Actor','Use','Piece','Collect','Add'))))
