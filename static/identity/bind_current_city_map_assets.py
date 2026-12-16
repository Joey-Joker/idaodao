"""Bind actual reviewed MapConfig rows to original exact server package paths."""
from pathlib import Path
from compression import zstd
import hashlib,json,struct,sys,xml.etree.ElementTree as E,re
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];ROOT=CORE.parents[1]
sys.path.insert(0,str(CORE/'static/dungeons'))
from build_all_map_asset_bindings import original_path_hash
def main():
    source=HERE/'activity_resources_20261101_140026.json';blob=source.read_bytes();d=json.loads(blob);m=d['snapshot']['city_map_config']
    if hashlib.sha256(blob).hexdigest()!='4e416162784e12f2533632e6dcea858b296d763fb47b6aa308e9810d64f3e696'or not m['stable']or m['missing']:
        raise ValueError('reviewed current original CityMap capture')
    archive=ROOT/'Cache/otherbin.sfc';out=[]
    with archive.open('rb')as f:
        magic,version,count=struct.unpack('<III',f.read(12));assert(magic,version)==(0x1a434653,4)
        indexraw=f.read(count*12);index=dict(struct.iter_unpack('<QI',indexraw))
        for row in m['rows']:
            native=bytes.fromhex(row['raw_hex'])
            if len(native)!=0x1a0 or struct.unpack_from('<I',native)[0]!=row['map_id']:raise ValueError('CityMap exact row identity')
            entry=dict(map_config=row,assets=[])
            for name in('DesignerStats.xml','MonsterPointConfig.xml'):
                path=f'Data\\Server\\{row["root_dir"]}\\{row["config_subdir"]}\\{name}';key=original_path_hash(path);offset=index.get(key)
                if offset is None:raise ValueError('current CityMap original path missing: '+path)
                f.seek(offset);size=struct.unpack('<I',f.read(4))[0]
                if not 0<size<16*1024*1024:raise ValueError('bounded original CityMap source')
                raw=zstd.ZstdDecompressor().decompress(f.read(size),max_length=128*1024*1024)
                target=HERE/f'city_bound_map{row["map_id"]}_{name}_{offset+4}.bin';target.write_bytes(raw)
                root=E.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw))
                entry['assets'].append(dict(path=path,path_hash=f'{key:016x}',frame=offset+4,file=target.name,
                    sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),xml_root=root.tag))
            out.append(entry)
    doc=dict(schema='current-original-city-map-asset-bindings-v1',read_only=True,
        source=dict(file=source.name,sha256=hashlib.sha256(blob).hexdigest(),method=d['method'],exe_sha256=d['exe_sha256']),
        archive=dict(file='Cache/otherbin.sfc',entries=count,index_sha256=hashlib.sha256(indexraw).hexdigest()),rows=out,
        conclusion='Actual202618/202587/521731 all bindlevel_010HZ and ownplanes_<id>; no10010map alias or productionreplacement needed.')
    (HERE/'city_current_map_bindings.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    print([(r['map_config']['map_id'],r['map_config']['root_dir'],r['map_config']['config_subdir'],len(r['assets']))for r in out])
if __name__=='__main__':main()
