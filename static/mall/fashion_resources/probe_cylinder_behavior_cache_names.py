from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
sys.path.insert(0,str(HERE.parents[1]/'world_mobs'))
from probe_original_sources import path_hash

def main():
    objects=('Data.Table.SkillBehavior','Data.Table.BuffBehavior','Data.Table.SkillBehavior_Retail','Data.Table.BuffBehavior_Retail','Data.Table.SkillBehavior.SkillBehavior_Fashion','Data.Table.SkillBehavior.SkillBehavior_GuaJian','Data.Table.BuffBehavior.BuffBehaviorWaiZhuang')
    results=[]
    for archive in('SFC/TableBin.sfc','Cache/otherbin.sfc'):
        with (ROOT/archive).open('rb')as f:
            magic,version,count=struct.unpack('<III',f.read(12))
            if magic!=0x1a434653 or version!=4 or count>300000:raise ValueError('Fixed cache index bounds')
            raw=f.read(count*12);index=dict(struct.iter_unpack('<QI',raw))
            for obj in objects:
                path='Cache\\'+obj.replace('.','\\')+'.bin';key=path_hash(path);off=index.get(key)
                row=dict(archive=archive,object=obj,path=path,path_hash=hex(key),offset=off)
                if off is not None:
                    f.seek(off);row['prefix_hex']=f.read(64).hex()
                results.append(row)
    out=HERE/'cylinder_behavior_cache_names_20261112.json'
    with out.open('x',encoding='utf8')as f:json.dump(results,f,ensure_ascii=False,indent=2)
    print(json.dumps([x for x in results if x['offset']is not None],ensure_ascii=False,indent=2))

if __name__=='__main__':main()
