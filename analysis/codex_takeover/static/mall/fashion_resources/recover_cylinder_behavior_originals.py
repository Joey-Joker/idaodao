from pathlib import Path
from compression import zstd
import hashlib,json,re,struct,sys,xml.etree.ElementTree as E
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
sys.path.insert(0,str(HERE.parents[1]/'world_mobs'))
from probe_original_sources import path_hash

def main():
    archive=ROOT/'SFC/TableBin.sfc';records=[]
    with archive.open('rb')as f:
        header=f.read(12);magic,version,count=struct.unpack('<III',header)
        if(magic,version,count)!=(0x1a434653,4,11011):raise ValueError('Fixed original TableBin SFC index changed')
        raw_index=f.read(count*12);index_sha=hashlib.sha256(raw_index).hexdigest()
        if index_sha!='73ca232accb38b7e6e9f6315e62572e3480043d60d13cbb48a3ac40c1b646c21':raise ValueError('Original TableBin index SHA changed')
        index=dict(struct.iter_unpack('<QI',raw_index))
        def fetch(obj,cache=False):
            path=('Cache\\'if cache else'')+obj.replace('.','\\')+('.bin'if cache else'.xml');key=path_hash(path);offset=index.get(key)
            if offset is None:raise ValueError('Original declared object not found: '+path)
            f.seek(offset);compressed_bytes=struct.unpack('<I',f.read(4))[0]
            if not 0<compressed_bytes<=8*1024*1024:raise ValueError('Fixed declared resource compressed bound')
            frame=f.read(compressed_bytes)
            if len(frame)!=compressed_bytes:raise ValueError('Partial original resource frame')
            raw=zstd.ZstdDecompressor().decompress(frame,max_length=64*1024*1024)
            name='cylinder_'+obj.replace('.','_')+('.original.bin'if cache else'.original.xml');out=HERE/name
            if out.exists():
                if out.read_bytes()!=raw:raise ValueError('Retained original bytes changed')
            else:
                with out.open('xb')as writer:writer.write(raw)
            record=dict(object=obj,path=path,path_hash=hex(key),offset=offset,frame_offset=offset+4,compressed_bytes=compressed_bytes,compressed_sha256=hashlib.sha256(frame).hexdigest(),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=name)
            records.append(record)
            return raw,record
        skill_root,_=fetch('Data.Table.SkillBehavior')
        buff_root,_=fetch('Data.Table.BuffBehavior')
        declared_skill=set(re.findall(rb'RefObj="([^"]+)"',skill_root));declared_buff=set(re.findall(rb'RefObj="([^"]+)"',buff_root))
        chosen=('Data.Table.SkillBehavior.SkillBehavior_Fashion','Data.Table.SkillBehavior.SkillBehavior_GuaJian','Data.Table.BuffBehavior.BuffBehaviorWaiZhuang')
        for obj in chosen:
            if obj.encode()not in(declared_skill|declared_buff):raise ValueError('Explicit original split table reference required')
            raw,record=fetch(obj,cache=True)
            record['header_hex']=raw[:80].hex()
            ids=(20200709,20200714,20200717,20200718,20162021,20182871,20200861,20200915)if'SkillBehavior'in obj else(400624,)
            hits=[]
            for bid in ids:
                marker=struct.pack('<I',bid);start=0
                while(start:=raw.find(marker,start))>=0:
                    hits.append(dict(id=bid,offset=start,context_start=max(0,start-24),context_hex=raw[max(0,start-24):start+72].hex()))
                    start+=4
            record['fixed_id_byte_occurrences']=hits
            record['boundary']='Exact original cached serialized table bytes. ID byte occurrences are candidate locations, not parsed row boundaries or classified event inventories.'
    out=HERE/'cylinder_behavior_original_carriers_20261112.json'
    with out.open('x',encoding='utf8')as writer:json.dump(dict(schema='exact-original-cylinder-behavior-carriers-v1',archive=str(archive),archive_bytes=archive.stat().st_size,index_bytes=len(raw_index),index_sha256=index_sha,records=records,method='Exact original EXE object names and original QSSplitTableBase RefObj to original SFC path-hash index; bounded passive zstd only. No TableBin full scan, RPM or runtime resource load.'),writer,ensure_ascii=False,indent=2)
    print(json.dumps(records,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
