from pathlib import Path
from compression import zstd
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
sys.path.insert(0,str(HERE.parents[1]/'world_mobs'))
from probe_original_sources import path_hash

def main():
    archive=ROOT/'SFC/TableBin.sfc'
    with archive.open('rb')as f:
        head=f.read(12);magic,version,count=struct.unpack('<III',head)
        if(magic,version,count)!=(0x1a434653,4,11011):raise ValueError('Original TableBin index changed')
        raw=f.read(count*12);index=dict(struct.iter_unpack('<QI',raw))
        if hashlib.sha256(raw).hexdigest()!='73ca232accb38b7e6e9f6315e62572e3480043d60d13cbb48a3ac40c1b646c21':raise ValueError('Original index SHA changed')
        path='Data\\Table\\NPCAvatarCompose\\NPCAvatarComposeConfig.xml';offset=index.get(path_hash(path))
        if offset is None:raise ValueError('Exact original NPC avatar root absent')
        f.seek(offset);size=struct.unpack('<I',f.read(4))[0]
        if not 0<size<8*1024*1024:raise ValueError('Fixed avatar root bound')
        frame=f.read(size);data=zstd.ZstdDecompressor().decompress(frame,max_length=32*1024*1024)
        out=HERE/'peach_NPCAvatarComposeConfig.original.xml'
        with out.open('xb')as writer:writer.write(data)
        doc=dict(path=path,path_hash=hex(path_hash(path)),offset=offset,frame=offset+4,compressed_bytes=size,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),file=out.name)
    manifest=HERE/'peach_avatar_source_probe_20261112.json'
    with manifest.open('x',encoding='utf8')as writer:json.dump(doc,writer,ensure_ascii=False,indent=2)
    print(json.dumps(doc,ensure_ascii=False));print(data[:10000].decode('utf8'))

if __name__=='__main__':main()
