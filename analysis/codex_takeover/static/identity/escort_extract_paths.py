"""Read original exact-name path resources from packaged SFC indices only."""
from pathlib import Path
from compression import zstd
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sys.path.insert(0,str(HERE.parent/'world_mobs'));from probe_original_sources import path_hash

def main():
    inventory=HERE.parent/'world_mobs/source_inventory.json'
    wanted={10002,10010,10012,10013}
    maps=[m for m in json.loads(inventory.read_text('utf8'))['wild_maps']if m['map_id']in wanted]
    candidates=[]
    for m in maps:
        for name in('SeqPathFlock.xml','SeqPathPoint.xml','PathFlock.xml'):
            for path in(f'Data\\Server\\{m["root_dir"]}\\{m["config_subdir"]}\\{name}',
                        f'Data\\Server\\{m["root_dir"]}\\{name}'):
                candidates.append((m,name,path,path_hash(path)))
    archives=[ROOT/'Cache/otherbin.sfc']+list((ROOT/'Cache/data/world').glob('*/*.sfc'))+[ROOT/n for n in('data_org_dyn_base.sfc','data_org_dyn.sfc','data_dyn.sfc','data_net.sfc')]
    rows=[];indices=[]
    for archive in archives:
        with archive.open('rb')as f:
            magic,version,count=struct.unpack('<III',f.read(12))
            if(magic,version)!=(0x1a434653,4):raise ValueError('Original SFC version changed')
            raw=f.read(count*12);index=dict(struct.iter_unpack('<QI',raw))
            indices.append(dict(file=str(archive.relative_to(ROOT)),entries=count,sha256=hashlib.sha256(raw).hexdigest()))
            for m,name,path,key in candidates:
                offset=index.get(key)
                if offset is None:continue
                f.seek(offset);length=struct.unpack('<I',f.read(4))[0]
                if not 0<length<=32*1024*1024:raise ValueError('Original path compressed bound')
                b=zstd.ZstdDecompressor().decompress(f.read(length),max_length=128*1024*1024)
                target=HERE/f'escort_map{m["map_id"]}_{name}_{offset+4}.bin';target.write_bytes(b)
                rows.append(dict(map_id=m['map_id'],path=path,path_hash=f'{key:016x}',archive=str(archive.relative_to(ROOT)),
                    archive_offset=offset,frame=offset+4,bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),file=target.name,
                    header=b[:240].decode('utf8','replace')))
    report=dict(schema='original-escort-path-sources-v1',map_inventory_sha256=hashlib.sha256(inventory.read_bytes()).hexdigest(),
        candidates=len(candidates),archives=indices,rows=rows)
    (HERE/'escort_path_sources.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print({'matches':len(rows),'rows':rows})
if __name__=='__main__':main()
