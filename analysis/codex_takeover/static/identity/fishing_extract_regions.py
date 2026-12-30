"""Read exact original MapConfig/SFC RegularArea paths, no random placements."""
from pathlib import Path
from compression import zstd
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'world_mobs'))
from probe_original_sources import path_hash
ROOT=HERE.parents[3]
def main():
    inventory=HERE.parent/'world_mobs/source_inventory.json'
    maps=json.loads(inventory.read_text(encoding='utf-8'))['wild_maps']
    out=HERE/'fishing_regions';out.mkdir(exist_ok=True)
    rows=[];archive=ROOT/'Cache/otherbin.sfc'
    candidates=[]
    for m in maps:
        for name in ('RegularArea.xml','HDRegularArea.xml','AreaItem.xml','AreaCfg.xml'):
            root,sub=m['root_dir'],m['config_subdir']
            for path in (f'Data\\Server\\{root}\\{sub}\\{name}',f'Data\\Server\\{root}\\{name}',
                         f'Data\\World\\{root}\\{name}',f'Data\\World\\{root}\\{sub}\\{name}'):
                candidates.append((m,name,path,path_hash(path)))
    archives=[archive]+list((ROOT/'Cache/data/world').glob('*/*.sfc'))+[ROOT/n for n in ('data_org_dyn_base.sfc','data_org_dyn.sfc','data_dyn.sfc','data_net.sfc')]
    indices=[]
    for archive in archives:
      with archive.open('rb') as f:
        magic,version,count=struct.unpack('<III',f.read(12));assert(magic,version)==(0x1a434653,4)
        raw_index=f.read(count*12);index=dict(struct.iter_unpack('<QI',raw_index))
        indices.append(dict(file=str(archive.relative_to(ROOT)),entries=count,index_sha256=hashlib.sha256(raw_index).hexdigest()))
        for m,name,path,key in candidates:
                offset=index.get(key)
                if offset is None:continue
                f.seek(offset);length=struct.unpack('<I',f.read(4))[0]
                if not 0<length<=16*1024*1024:raise ValueError('compressed bounds')
                data=zstd.ZstdDecompressor().decompress(f.read(length),max_length=64*1024*1024)
                target=out/f'map{m["map_id"]}_{name}_{offset+4}.bin';target.write_bytes(data)
                rows.append({'map_id':m['map_id'],'map_name':m['name'],'path':path,'path_hash':f'{key:016x}','archive':str(archive.relative_to(ROOT)),
                             'archive_offset':offset,'frame':offset+4,'compressed_bytes':length,'bytes':len(data),
                             'sha256':hashlib.sha256(data).hexdigest(),'file':str(target.relative_to(HERE)),
                             'head':data[:250].decode('utf-8','replace')})
    report={'mapconfig_inventory':str(inventory),'mapconfig_inventory_sha256':hashlib.sha256(inventory.read_bytes()).hexdigest(),
            'archives':indices,'candidates':len(candidates),'maps_considered':len(maps),'rows':rows}
    (HERE/'fishing_region_sources.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'matches':len(rows),'sample':rows[:3]},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
