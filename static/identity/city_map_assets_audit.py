"""Read-only original MapConfig source + exact packed asset path audit."""
from pathlib import Path
import hashlib,json,mmap,re,struct,sys,xml.etree.ElementTree as E
from compression import zstd
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];ROOT=CORE.parents[1]
sys.path.insert(0,str(CORE/'static/dungeons'))
from build_all_map_asset_bindings import original_path_hash

def main():
    source=CORE.parent/'server_build/out/tablebin_decomp.bin';rows=[];objects=[]
    with source.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
        at=0
        while(at:=mm.find(b'ObjName="Data.Table.MapConfig"',at))>=0:
            objects.append(dict(offset=at,head=mm[max(0,at-8):at+200].decode('utf8','replace')));at+=1
        for mid in(202618,202587,521731,10010):
            term=f'm_dwMapId="{mid}"'.encode();at=0
            while(at:=mm.find(term,at))>=0:
                start=mm.rfind(b'<',max(0,at-1000),at);end=mm.find(b'>',at,at+8192)
                if start<0 or end<0:raise ValueError('bounded original MapConfig opening record')
                raw=mm[start:end+1];fixed=re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw)
                a=dict(E.fromstring(fixed if fixed.endswith(b'/>')else fixed[:-1]+b'/>').attrib)
                obj=mm.rfind(b'<NewObj ObjName=',max(0,start-8*1024*1024),start)
                rows.append(dict(map_id=mid,source_offset=start,sha256=hashlib.sha256(raw).hexdigest(),raw=raw.decode('utf8'),
                    attributes=a,object_head=mm[obj:mm.find(b'>',obj)+1].decode('utf8','replace')if obj>=0 else''));at=end+1
    paths=['Data\\Table\\MapConfig.xml','Data/Table/MapConfig.xml','Data.Table.MapConfig']
    roots=[p.name for p in(ROOT/'Cache/data/world').iterdir()if p.is_dir()and p.name.lower().startswith('level_')]
    for root in roots:
        for name in('DesignerStats.xml','MonsterPointConfig.xml','MapInfo.xml','GameMap.xml','GameMapClient.xml'):
            for prefix in('Data\\Server','Data\\World'):
                paths.append(f'{prefix}\\{root}\\planes_202618\\{name}')
    keys={original_path_hash(p):p for p in paths};hits=[];archives=[]
    packages=[ROOT/'Cache/otherbin.sfc',ROOT/'SFC/TableBin.sfc']+[ROOT/n for n in('data_org_dyn_base.sfc','data_org_dyn.sfc','data_dyn.sfc','data_net.sfc')]
    packages+=list((ROOT/'Cache/data/world').glob('*/*.sfc'))
    for archive in packages:
        if not archive.exists():continue
        with archive.open('rb')as f:
            header=f.read(12)
            if len(header)!=12:continue
            magic,version,count=struct.unpack('<III',header)
            if(magic,version)!=(0x1a434653,4)or count>10000000:continue
            indexraw=f.read(count*12);index=dict(struct.iter_unpack('<QI',indexraw))
            archives.append(dict(path=str(archive.relative_to(ROOT)),entries=count,index_sha256=hashlib.sha256(indexraw).hexdigest()))
            for h,path in keys.items():
                offset=index.get(h)
                if offset is None:continue
                f.seek(offset);length=struct.unpack('<I',f.read(4))[0]
                if not 0<length<=32*1024*1024:raise ValueError('bounded original city asset length')
                raw=zstd.ZstdDecompressor().decompress(f.read(length),max_length=128*1024*1024)
                target=HERE/f'city_asset_{archive.stem}_{offset+4}.bin';target.write_bytes(raw)
                hit=dict(path=path,path_hash=f'{h:016x}',archive=str(archive.relative_to(ROOT)),frame=offset+4,
                    file=target.name,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),head=raw[:200].decode('utf8','replace'))
                if b'm_vecMapConfig'in raw or b'm_dwMapId="202618"'in raw:
                    xml=E.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw))
                    hit['target_rows']=[dict(r.attrib)for r in xml.iter()if r.get('m_dwMapId')in('202618','10010','202587','521731')]
                hits.append(hit)
    d=dict(source=str(source.relative_to(ROOT)),objects=objects,rows=rows,exact_path_hits=hits,archives=archives,
        note='planes_202618 paths are candidates until actual original MapConfig confirms root/sub; exact hash existence alone is not a loader mapping')
    (HERE/'city_map_assets_audit.json').write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')
    print('objects',objects)
    print('rows',[(r['map_id'],r['source_offset'],r['attributes'])for r in rows])
    print('exact_path_hits',hits)
if __name__=='__main__':main()
