"""Bounded original Hangzhou/EW render carriers, no game process access."""
from pathlib import Path
from compression import zstd
import sys,struct,re,json,hashlib,mmap
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames

def main():
    packages=('Cache/data/world/level_010hz/level_010hz.sfc','Cache/data/world/level_010hz/sublevel_Sub_EW.sfc',
        'SFC/World_LEVEL_010HZ_RemainingFiles.sfc')
    needles=(b'202618',b'202587',b'521731',b'planes_202618',b'MapConfigTable',b'm_vecMapConfig',b'm_strRootDir',b'MapInfo',b'GameMapClient',b'GameMap')
    rows=[]
    for name in packages:
        path=ROOT/name;frames=scan_zstd_frames(path);record=dict(path=name,size=path.stat().st_size,frames=len(frames),decoded=0,bad=0,
            decoded_bytes=0,matches=[],xml_heads=[]);seen=set()
        with path.open('rb')as f:
            for at in frames:
                f.seek(at-4);length=struct.unpack('<I',f.read(4))[0]
                if not 0<length<=16*1024*1024:record['bad']+=1;continue
                try:raw=zstd.ZstdDecompressor().decompress(f.read(length),max_length=128*1024*1024)
                except Exception:record['bad']+=1;continue
                record['decoded']+=1;record['decoded_bytes']+=len(raw)
                for needle in needles:
                    pos=raw.find(needle)
                    if pos>=0:
                        target=HERE/f'city_render_{path.stem}_{at}.bin'
                        if not target.exists():target.write_bytes(raw)
                        record['matches'].append(dict(term=needle.decode(),frame=at,file=target.name,sha256=hashlib.sha256(raw).hexdigest(),
                            bytes=len(raw),position=pos,context=raw[max(0,pos-100):pos+250].decode('utf8','replace')))
                if raw.startswith(b'<')and len(record['xml_heads'])<32:
                    head=raw[:160].decode('utf8','replace')
                    if head not in seen:record['xml_heads'].append(dict(frame=at,head=head));seen.add(head)
        rows.append(record);print(name,{k:v for k,v in record.items()if k not in('matches','xml_heads')},'matches',len(record['matches']),flush=True)
    p=ROOT/'SFC/level_010hz_DeCompressedSfc.sfc'
    with p.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
        contexts=[]
        for needle in needles:
            pos=mm.find(needle)
            if pos>=0:contexts.append(dict(term=needle.decode(),offset=pos,context=mm[max(0,pos-100):pos+200].decode('utf8','replace')))
    doc=dict(archives=rows,type2=dict(path=str(p.relative_to(ROOT)),bytes=p.stat().st_size,first_term_hits=contexts),
        limitations=['Source carrier presence is not an original MapConfig ID-to-root/render-resource binding.','Binary compiled resources may not contain textual IDs; textual absence is not proof of missing map.'])
    (HERE/'city_render_assets_audit.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
if __name__=='__main__':main()
