from pathlib import Path
import json,struct,sys
from compression import zstd
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames
archive=ROOT/'SFC/UI.sfc';rows=[]
with archive.open('rb') as stream:
 for i,pos in enumerate(scan_zstd_frames(archive)):
  stream.seek(pos-4);size=struct.unpack('<I',stream.read(4))[0]
  if not 0<size<=8*1024*1024:continue
  try:chunk=zstd.ZstdDecompressor().decompress(stream.read(size),max_length=128*1024*1024)
  except Exception:continue
  if b'ShopGroupPanel.as' not in chunk:continue
  target=HERE/f'market_ui_frame_{i}_{pos:x}.bin';target.write_bytes(chunk)
  rows.append({'frame':i,'offset':pos,'bytes':len(chunk),'file':target.name})
  print(rows[-1],flush=True)
(HERE/'market_ui_index.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
