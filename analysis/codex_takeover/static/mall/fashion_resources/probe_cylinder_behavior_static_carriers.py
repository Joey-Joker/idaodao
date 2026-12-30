from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
sys.path.insert(0,str(HERE.parents[1]/'world_mobs'))
from probe_original_sources import path_hash

def main():
    paths=('Data/Table/SkillBehavior.xml','Data/Table/BuffBehavior.xml','MovieDirector/Table/BuffBehavior.xml','Data/ClientTable/BuffBehaviorIdConfigTable.xml')
    out=[]
    for name in('SFC/TableBin.sfc','Cache/otherbin.sfc'):
        p=ROOT/name
        with p.open('rb')as f:
            header=f.read(12);magic,version,count=struct.unpack('<III',header)
            if magic!=0x1a434653 or version!=4 or count>300000:raise ValueError('Exact bounded SFC4 index required')
            raw=f.read(count*12);index=dict(struct.iter_unpack('<QI',raw))
            found=[]
            for original in paths:
                original=original.replace('/','\\');key=path_hash(original)
                offset=index.get(key);item=dict(path=original,path_hash=hex(key),offset=offset)
                if offset is not None:
                    f.seek(offset);item['prefix_64_hex']=f.read(64).hex()
                found.append(item)
            out.append(dict(archive=name,size=p.stat().st_size,header_hex=header.hex(),index_bytes=len(raw),index_sha256=hashlib.sha256(raw).hexdigest(),lookups=found))
    target=HERE/'cylinder_behavior_static_carrier_probe_20261112.json'
    with target.open('x',encoding='utf8')as f:json.dump(out,f,ensure_ascii=False,indent=2)
    print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
