"""Read-only selected UI.sfc scan; retain only mall/button-related resource chunks."""
from pathlib import Path
import sys,json,struct,re
from compression import zstd
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames
path=ROOT/'SFC/UI.sfc';out=Path(__file__).with_name('ui_resources');out.mkdir(exist_ok=True)
terms=[b'OpenShoppingMall',b'QuickOpenMall',b'QUICK_OPEN_MALL',b'ShopPanel',b'UIGameFunBtn',b'GameFunBtnPanel',b'ShowStore',b'ListenServer']
rows=[];good=bad=total=0
with path.open('rb') as f:
 for i,pos in enumerate(scan_zstd_frames(path)):
  f.seek(pos-4);size=struct.unpack('<I',f.read(4))[0]
  if not 0<size<=8*1024*1024:bad+=1;continue
  try:chunk=zstd.ZstdDecompressor().decompress(f.read(size),max_length=128*1024*1024)
  except Exception:bad+=1;continue
  good+=1;total+=len(chunk)
  hits=[]
  for term in terms:
   for h in re.finditer(re.escape(term),chunk,re.I):hits.append({'term':term.decode(),'offset':h.start(),'context':chunk[max(0,h.start()-100):h.end()+180].decode('utf8','replace')})
  if hits:
   name=f'frame_{i:05d}_{pos:x}.bin';(out/name).write_bytes(chunk)
   rows.append({'frame':i,'position':pos,'bytes':len(chunk),'out':name,'hits':hits})
  if good%1000==0:print(json.dumps({'good':good,'bad':bad,'bytes':total,'hit_chunks':len(rows)}),flush=True)
doc={'archive':str(path),'good':good,'bad':bad,'bytes':total,'chunks':rows}
(out/'scan.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({k:v for k,v in doc.items() if k!='chunks'}),'hit_chunks',len(rows))
