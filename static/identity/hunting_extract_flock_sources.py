"""Exact-name SFC lookup only; possible names are not claimed as loader proof."""
from pathlib import Path
from compression import zstd
import json,struct,hashlib,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sys.path.insert(0,str(HERE.parent/'world_mobs'))
from probe_original_sources import path_hash
def main():
    inventory=json.loads((HERE.parent/'world_mobs/source_inventory.json').read_text('utf8'))
    rows=[]
    with (ROOT/'Cache/otherbin.sfc').open('rb')as f:
        magic,version,count=struct.unpack('<III',f.read(12));assert(magic,version)==(0x1a434653,4)
        index=dict(struct.iter_unpack('<QI',f.read(count*12)))
        for m in inventory['wild_maps']:
            for name in ('FlockConfig.xml','Flock.xml','MonsterFlock.xml','FlockCfg.xml','GroupRespawn.xml','NpcFlock.xml','RespawnFlock.xml','GroupConfig.xml','AnimalPointConfig.xml','AnimalFlock.xml'):
                path=f'Data\\Server\\{m["root_dir"]}\\{m["config_subdir"]}\\{name}'
                off=index.get(path_hash(path))
                if off is None:continue
                f.seek(off);size=struct.unpack('<I',f.read(4))[0]
                if not 0<size<32*1024*1024:raise ValueError('hunting package size bounds')
                raw=zstd.ZstdDecompressor().decompress(f.read(size),max_length=128*1024*1024)
                out=HERE/f'hunting_map{m["map_id"]}_{name}_{off+4}.bin';out.write_bytes(raw)
                rows.append(dict(map_id=m['map_id'],original_path=path,source_file=out.name,sha256=hashlib.sha256(raw).hexdigest(),frame=off+4,bytes=len(raw),head=raw[:80].decode('utf8','replace')))
    (HERE/'hunting_flock_sources.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(rows,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
