"""Exact native1DA2CB0 BaseArea .qsarea path; static SFC extraction only."""
from pathlib import Path
from compression import zstd
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sys.path.insert(0,str(HERE.parent/'world_mobs'))
from probe_original_sources import path_hash

def main():
    inventory=HERE.parent/'world_mobs/source_inventory.json'
    maps=json.loads(inventory.read_text(encoding='utf-8'))['wild_maps']
    candidates={}
    for row in maps:
        if row['map_id']!=10011:continue
        path=f'Data\\world\\{row["root_dir"]}\\AreaIndex\\BaseArea/AreaIndexFile_Base.qsarea'
        for candidate in (path,path.replace('/','\\'),path.replace('\\','/')):
            candidates[path_hash(candidate)]=(row,candidate)
    if len(candidates)!=3:raise ValueError('One exact current Jiangnan root and separator variants expected')
    archives=[ROOT/'Cache/otherbin.sfc',ROOT/'SFC/TableBin.sfc']+list((ROOT/'Cache/data/world').glob('*/*.sfc'))+list((ROOT/'SFC').glob('World_LEVEL_011JN_*.sfc'))+[ROOT/name for name in ('data_org_dyn_base.sfc','data_org_dyn.sfc','data_dyn.sfc','data_net.sfc')]
    rows=[];indices=[]
    for archive in archives:
        with archive.open('rb')as f:
            magic,version,count=struct.unpack('<III',f.read(12))
            if (magic,version)!=(0x1A434653,4):continue
            if not 0<=count<=10000000:raise ValueError('SFC entry bounds')
            raw=f.read(count*12)
            if len(raw)!=count*12:raise ValueError('SFC index short')
            index=dict(struct.iter_unpack('<QI',raw))
            indices.append(dict(archive=str(archive.relative_to(ROOT)),count=count,index_sha256=hashlib.sha256(raw).hexdigest()))
            for key,(maprow,path)in candidates.items():
                offset=index.get(key)
                if offset is None:continue
                f.seek(offset);length=struct.unpack('<I',f.read(4))[0]
                if not 0<length<=16*1024*1024:raise ValueError('Area index compressed bounds')
                data=zstd.ZstdDecompressor().decompress(f.read(length),max_length=64*1024*1024)
                target=HERE/f'performance_area_map10011_{offset+4}.bin';target.write_bytes(data)
                rows.append(dict(map_id=10011,map_name=maprow['name'],root_dir=maprow['root_dir'],path=path,
                    path_hash=f'{key:016x}',archive=str(archive.relative_to(ROOT)),frame=offset+4,
                    bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),file=target.name,
                    distinct_region_ids=sorted(set(data))))
    report=dict(schema='original-atlas-basearea-path-source-v1',paths=[p for r,p in candidates.values()],archives=indices,rows=rows)
    (HERE/'performance_area_sources.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(matches=len(rows),rows=rows),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
