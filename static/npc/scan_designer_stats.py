"""Target DesignerStats XML frames in existing resource/cache archives."""
from pathlib import Path
from compression import zstd
import sys,struct,json
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames
rows=[]
for relative in sys.argv[1:] or ['Cache/otherbin.sfc','data_dyn.sfc','data_net.sfc']:
 path=ROOT/relative;good=bad=0;hits=[]
 if not path.exists():continue
 with path.open('rb') as f:
  for pos in scan_zstd_frames(path):
   f.seek(pos-4);size=struct.unpack('<I',f.read(4))[0]
   if not 0<size<=8*1024*1024:bad+=1;continue
   try:data=zstd.ZstdDecompressor().decompress(f.read(size),max_length=128*1024*1024)
   except Exception:bad+=1;continue
   good+=1
   if b'NPCID' in data and b'InstanceID' in data:
    out=HERE/(path.stem+'_designer_'+str(pos)+'.bin');out.write_bytes(data)
    hits.append({'frame':pos,'bytes':len(data),'file':out.name,'head':data[:150].decode('utf8','replace')})
 row={'source':relative,'good':good,'bad':bad,'hits':hits};rows.append(row)
 print(json.dumps({'source':relative,'good':good,'bad':bad,'hits':len(hits)}),flush=True)
(HERE/'designer_archive_hits.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
