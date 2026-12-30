"""Original Common/UI property-panel references, read-only archive extraction."""
from pathlib import Path
import hashlib,json,struct,sys
from compression import zstd
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames
TERMS=[b'GetHeroProperty',b'HeroProperty',b'Gongli',b'Zhanli']

def main():
    rows=[];counts=[]
    for rel in ('SFC/Common.sfc','SFC/UI.sfc'):
        path=ROOT/rel;good=bad=0
        with path.open('rb') as f:
            for i,pos in enumerate(scan_zstd_frames(path)):
                f.seek(pos-4);size=struct.unpack('<I',f.read(4))[0]
                if not 0<size<=8*1024*1024:bad+=1;continue
                try:data=zstd.ZstdDecompressor().decompress(f.read(size),max_length=128*1024*1024)
                except Exception:bad+=1;continue
                good+=1;low=data.lower();hits=[x.decode() for x in TERMS if x.lower() in low]
                if not hits:continue
                filename=f'top_panel_{path.stem}_{pos}.bin';(HERE/filename).write_bytes(data)
                rows.append({'archive':rel,'frame':i,'frame_position':pos,'bytes':len(data),'file':filename,'sha256':hashlib.sha256(data).hexdigest(),'hits':hits,'head':repr(data[:100])})
        counts.append({'archive':rel,'good':good,'bad':bad})
        print(rel,good,bad,'hits',len(rows),flush=True)
    doc={'terms':[x.decode() for x in TERMS],'counts':counts,'rows':rows}
    (HERE/'top_panel_source_scan.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    print('total matching frames',len(rows))
if __name__=='__main__':main()
