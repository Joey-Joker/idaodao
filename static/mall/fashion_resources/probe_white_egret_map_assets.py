from pathlib import Path
from compression import zstd
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
sys.path.insert(0,str(HERE.parents[1]/'world_mobs'))
from probe_original_sources import read_mapconfig,path_hash

def main():
    source=ROOT/'analysis/codex_takeover/static/feature_resources/runtime_20261101_031908/items.jsonl'
    if hashlib.sha256(source.read_bytes()).hexdigest()!='109d39dfb5c1d4000c00575e09551872059c8ac52849c6e0495275f3c58c3187':raise ValueError('Original MapConfig source changed')
    rows=[r for r in read_mapconfig(source)if r['map_id']in(10036,240170)]
    if len(rows)!=2:raise ValueError('Both exact original map references required')
    archive=ROOT/'Cache/otherbin.sfc';found=[]
    with archive.open('rb')as f:
        magic,version,count=struct.unpack('<III',f.read(12))
        if(magic,version,count)!=(0x1a434653,4,244186):raise ValueError('Original cache index changed')
        index_raw=f.read(count*12)
        if hashlib.sha256(index_raw).hexdigest()!='2db0930785527d863638f8b59db47de7561002cb669eac2c55b95a5854e74ca4':raise ValueError('Original cache index SHA changed')
        index=dict(struct.iter_unpack('<QI',index_raw))
        for row in rows:
            for name in('DesignerStats.xml','MonsterPointConfig.xml'):
                original='Data\\Server\\'+row['root_dir']+'\\'+row['config_subdir']+'\\'+name
                key=path_hash(original);off=index.get(key);item=dict(map_id=row['map_id'],original_path=original,path_hash=hex(key),offset=off)
                if off is not None:
                    f.seek(off);size=struct.unpack('<I',f.read(4))[0]
                    if not 0<size<=8*1024*1024:raise ValueError('Fixed original scene compressed size bound')
                    raw=zstd.ZstdDecompressor().decompress(f.read(size),max_length=32*1024*1024)
                    target=HERE/('white_egret_map'+str(row['map_id'])+'_'+name)
                    with target.open('xb')as out:out.write(raw)
                    item.update(compressed_bytes=size,frame=off+4,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=target.name,head=raw[:160].decode('utf8','replace'))
                found.append(item)
    level=[]
    for name in('level_204fc_DeCompressedSfc.sfc','World_LEVEL_204FC_RemainingFiles.sfc'):
        p=ROOT/'SFC'/name;raw=p.read_bytes();item=dict(file=str(p.relative_to(ROOT)),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),header_hex=raw[:24].hex(),frames=[])
        used=0;off=0
        while(off:=raw.find(bytes.fromhex('28b52ffd'),off))>=0:
            at=off;off+=4
            if at<4:raise ValueError('Original scene frame prefix missing')
            size=struct.unpack_from('<I',raw,at-4)[0]
            if not 0<size<=8*1024*1024 or at+size>len(raw):raise ValueError('Original scene frame bound')
            data=zstd.ZstdDecompressor().decompress(raw[at:at+size],max_length=32*1024*1024);used+=len(data)
            if used>96*1024*1024:raise ValueError('Fixed original scene decoded budget')
            frame=dict(offset=at,compressed_bytes=size,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),head=data[:160].decode('utf8','replace'))
            if data.lstrip().startswith(b'<'):
                target=HERE/('white_egret_level204FC_frame'+str(at)+'.original.xml')
                with target.open('xb')as f:f.write(data)
                frame['file']=target.name
            item['frames'].append(frame)
        level.append(item)
    out=HERE/'white_egret_map_asset_probe_20261112.json'
    result=dict(schema='original-white-egret-fixed-map-assets-v1',source=dict(path=str(source.relative_to(ROOT)),sha256=hashlib.sha256(source.read_bytes()).hexdigest()),maps=rows,
        archive_index_sha256=hashlib.sha256(index_raw).hexdigest(),exact_server_assets=found,level_archives=level,
        boundary='Fixed original map/level bytes only;no native calls,RPM,client resource loading or server spawn/return policy inferred.')
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(path=str(out),assets=found,level=[dict(file=r['file'],frames=len(r['frames']),heads=[f['head'][:75]for f in r['frames']])for r in level]),ensure_ascii=False))

if __name__=='__main__':main()
