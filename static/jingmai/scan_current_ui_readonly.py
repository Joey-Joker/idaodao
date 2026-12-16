"""Read current UI.sfc only; retain meridian-related original GFx chunks."""
from pathlib import Path
import sys,struct,json,hashlib
from compression import zstd
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames
path=ROOT/'SFC/UI.sfc';out=Path(__file__).with_name('ui_readonly');out.mkdir(exist_ok=True)
terms=[b'jingmai',b'acupoint',b'GetAcu',b'AcupointCfg'];rows=[];good=bad=0
with path.open('rb') as f:
 for i,pos in enumerate(scan_zstd_frames(path)):
  f.seek(pos-4);size=struct.unpack('<I',f.read(4))[0]
  if not 0<size<=8*1024*1024:bad+=1;continue
  try:chunk=zstd.ZstdDecompressor().decompress(f.read(size),max_length=128*1024*1024)
  except Exception:bad+=1;continue
  good+=1;hits=[t.decode() for t in terms if t.lower() in chunk.lower()]
  if hits:
   name=f'frame_{i:05d}_{pos:x}.bin';(out/name).write_bytes(chunk)
   rows.append(dict(frame=i,position=pos,length=len(chunk),sha256=hashlib.sha256(chunk).hexdigest(),file=name,hits=hits))
document=dict(source=str(path),good=good,bad=bad,chunks=rows)
(out/'inventory.json').write_text(json.dumps(document,ensure_ascii=False,indent=2),encoding='utf-8')
print(dict(good=good,bad=bad,chunks=len(rows)));print([(r['file'],r['length']) for r in rows])
