"""Read-only bounded scan of weapon archive shards; retain name-hit evidence."""
from pathlib import Path
import sys, struct, json
from compression import zstd
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames
names=[b'B_SW_Qiang_2H_0001',b'B_SW_Gong_0001']
results=[]
for path in sorted((ROOT/'SFC').glob('Avatars_Weapon_AI_*.sfc')):
    hits=[]; good=bad=0; total=0
    with path.open('rb') as f:
        for pos in scan_zstd_frames(path):
            f.seek(pos-4); size=struct.unpack('<I',f.read(4))[0]
            if not 0<size<=8*1024*1024: bad+=1; continue
            try: chunk=zstd.ZstdDecompressor().decompress(f.read(size),max_length=128*1024*1024)
            except Exception: bad+=1;continue
            good+=1;total+=len(chunk)
            for name in names:
                at=chunk.lower().find(name.lower())
                if at>=0:
                    hits.append({'name':name.decode(),'frame':pos,'offset':at,'bytes':len(chunk),'context':chunk[max(0,at-80):at+300].decode('utf-8','replace')})
    row={'archive':path.name,'good':good,'bad':bad,'decompressedBytes':total,'hits':hits}
    results.append(row)
    print(json.dumps({k:v for k,v in row.items() if k!='hits'})+' hits='+str(len(hits)),flush=True)
Path(__file__).with_name('weapon_sfc_hits.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
