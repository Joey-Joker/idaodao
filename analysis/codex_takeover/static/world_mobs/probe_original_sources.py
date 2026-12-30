"""Read original SFC index and exact MapConfig paths, without target execution."""
from pathlib import Path
from compression import zstd
import argparse,hashlib,json,re,struct
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]

def path_hash(path):
    value=0x1712e27f4d2960db
    for byte in path.upper().encode('ascii'):
        value=(value*0x43+(byte if byte<128 else byte-256))&((1<<64)-1)
    return value

def read_mapconfig(path):
    data=Path(path).read_bytes()
    try:doc=json.loads(data)
    except json.JSONDecodeError:
        events=[json.loads(line).get('payload',{}) for line in data.splitlines() if line.strip()]
        header=next((p for p in events if p.get('kind')=='world_mob_mapconfig_header'),None)
        done=next((p for p in events if p.get('kind')=='world_mob_mapconfig_done'),None)
        rows=[r for p in events if p.get('kind')=='world_mob_mapconfig_batch' for r in p['rows']]
        if not header or not done or len(rows)!=header['count'] or len(rows)!=done['count']:raise ValueError('Incomplete all-MapConfig capture')
        doc={'map_config':{'count':len(rows),'rows':rows},'read_only':True}
    if not doc.get('read_only'):raise ValueError('Read-only MapConfig provenance required')
    rows=doc['map_config']['rows'];seen=set()
    for r in rows:
        raw=bytes.fromhex(r['raw_hex'])
        if len(raw)!=0x1a0 or struct.unpack_from('<I',raw)[0]!=r['map_id'] or r['map_id'] in seen:raise ValueError('MapConfig raw/identity mismatch')
        seen.add(r['map_id']);r['map_type']=struct.unpack_from('<I',raw,0x68)[0];r['is_open']=bool(raw[0x64]);r['play_type']=struct.unpack_from('<I',raw,0x58)[0]
    return rows

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--mapconfig',type=Path,default=HERE.parent/'dungeons/map_config_runtime_20261031_090206.json');args=parser.parse_args()
    config_path=args.mapconfig
    maps=read_mapconfig(config_path)
    package=ROOT/'Cache/otherbin.sfc'
    with package.open('rb') as f:
        magic,version,count=struct.unpack('<III',f.read(12));assert(magic,version)==(0x1a434653,4)
        index_raw=f.read(count*12);index=dict(struct.iter_unpack('<QI',index_raw))
        matches=[]
        for row in maps:
            if row['map_type']!=1 or not row['is_open']:continue
            for name in ('DesignerStats.xml','MonsterPointConfig.xml','NPC.xml','Npc.xml','Respawn.xml','Monster.xml'):
                if name=='Npc.xml':continue # case-insensitive archive lookup
                path=f'Data\\Server\\{row["root_dir"]}\\{row["config_subdir"]}\\{name}'
                key=path_hash(path);offset=index.get(key)
                if offset is None:continue
                f.seek(offset);size=struct.unpack('<I',f.read(4))[0]
                if not 0<size<=16*1024*1024:raise ValueError('compressed bounds')
                data=zstd.ZstdDecompressor().decompress(f.read(size),max_length=128*1024*1024)
                output=HERE/f'map{row["map_id"]}_{name.replace(".xml","")}_{offset+4}.bin'
                output.write_bytes(data)
                matches.append(dict(map_id=row['map_id'],map_name=row['name'],root_dir=row['root_dir'],config_subdir=row['config_subdir'],map_type=row['map_type'],is_open=row['is_open'],play_type=row['play_type'],name=name,
                    original_path=path,path_hash=f'{key:016x}',archive='Cache/otherbin.sfc',offset=offset,frame=offset+4,
                    compressed_bytes=size,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),file=output.name,
                    head=data[:140].decode('utf-8','replace')))
    result=dict(schema='original-wilderness-map-resource-path-probe',version=1,mapconfig_source=str(config_path),mapconfig_sha256=hashlib.sha256(config_path.read_bytes()).hexdigest(),
        archive_index_sha256=hashlib.sha256(index_raw).hexdigest(),rows=matches,
        mapconfig_rows=len(maps),wild_maps=[{'map_id':r['map_id'],'name':r['name'],'root_dir':r['root_dir'],'config_subdir':r['config_subdir']} for r in maps if r['map_type']==1 and r['is_open']],
        limitations=['Exact package hash matches establish retained resource paths; automatic spawn eligibility must be read from each placement.',
            'File naming candidates are not loader proof. Current MapConfig provides the root/subdir pairing.'])
    (HERE/'source_inventory.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'matches':len(matches),'by_name':{name:sum(r['name']==name for r in matches) for name in sorted({r['name'] for r in matches})},
          'map10001':[r for r in matches if r['map_id']==10001]},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
