"""Read-only exact Knack symbols from shipped Common/config frames."""
from pathlib import Path
from compression import zstd
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames
hits=[];stats=[]
for rel in ('SFC/Common.sfc','data_org_dyn.sfc'):
    path=ROOT/rel;st=dict(path=rel,good=0,bad=0);stats.append(st)
    with path.open('rb') as f:
        for p in scan_zstd_frames(path):
            f.seek(p-4);n=struct.unpack('<I',f.read(4))[0]
            if not 0<n<=8*1024*1024:st['bad']+=1;continue
            try:data=zstd.ZstdDecompressor().decompress(f.read(n),max_length=128*1024*1024)
            except Exception:st['bad']+=1;continue
            st['good']+=1
            if b'knack' not in data.lower():continue
            name=f'support_{path.stem}_{p}.bin';(HERE/name).write_bytes(data)
            hits.append(dict(archive=rel,frame=p,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),file=name,head=data[:180].decode('utf-8','replace')))
(HERE/'support_sources.json').write_text(json.dumps(dict(stats=stats,hits=hits),ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(stats=stats,hits=hits),ensure_ascii=False,indent=2))
