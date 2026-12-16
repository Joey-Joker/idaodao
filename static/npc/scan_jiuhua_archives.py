"""Read-only targeted Jiuhua archive scan; retains exact matching frames."""
from pathlib import Path
import sys,json,struct,re,hashlib
from compression import zstd
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames
terms=[b'GameMapClient',b'Npc',b'NPC',b'npc',b'Spawn',b'BornPoint']
result=[]
for name in sys.argv[1:] or ['World_LEVEL_001JH_RemainingFiles.sfc','level_001jh_DeCompressedSfc.sfc']:
 path=ROOT/'SFC'/name;good=bad=0;total=0;hits=[];out=HERE/(path.stem+'_frames');out.mkdir(exist_ok=True)
 with path.open('rb') as f:
  for pos in scan_zstd_frames(path):
   f.seek(pos-4);size=struct.unpack('<I',f.read(4))[0]
   if not 0<size<=8*1024*1024:bad+=1;continue
   try:data=zstd.ZstdDecompressor().decompress(f.read(size),max_length=128*1024*1024)
   except Exception:bad+=1;continue
   good+=1;total+=len(data)
   contexts=[]
   for term in terms:
    at=data.find(term)
    if at>=0:contexts.append({'term':term.decode(),'offset':at,'context':data[max(0,at-80):at+160].decode('utf8','replace')})
   if contexts:
    target=out/(str(pos)+'.bin');target.write_bytes(data)
    hits.append({'frame':pos,'bytes':len(data),'file':str(target.relative_to(HERE)),'contexts':contexts})
 row={'source':str(path.relative_to(ROOT)),'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'frames_good':good,'frames_bad':bad,'decompressed_bytes':total,'hits':hits};result.append(row)
 print(json.dumps({k:v for k,v in row.items() if k!='hits'})+' hits='+str(len(hits)),flush=True)
(HERE/'jiuhua_archive_hits.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
