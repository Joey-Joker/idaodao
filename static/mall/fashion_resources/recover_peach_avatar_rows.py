from pathlib import Path
from compression import zstd
import hashlib,json,re,struct,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
sys.path.insert(0,str(HERE.parents[1]/'world_mobs'))
from probe_original_sources import path_hash

def main():
    source=HERE/'peach_NPCAvatarComposeConfig.original.xml';refs=re.findall(rb'RefObj="([^"]+)"',source.read_bytes());wanted={170000553,170000554,170000555};found=[];lookups=[];total=0
    with (ROOT/'SFC/TableBin.sfc').open('rb')as f:
        magic,version,count=struct.unpack('<III',f.read(12));raw_index=f.read(count*12)
        if(magic,version,count)!=(0x1a434653,4,11011)or hashlib.sha256(raw_index).hexdigest()!='73ca232accb38b7e6e9f6315e62572e3480043d60d13cbb48a3ac40c1b646c21':raise ValueError('Original avatar source index changed')
        index=dict(struct.iter_unpack('<QI',raw_index))
        for ref in refs:
            path=ref.decode().replace('.','\\')+'.xml';offset=index.get(path_hash(path));record=dict(path=path,path_hash=hex(path_hash(path)),offset=offset)
            lookups.append(record)
            if offset is None:continue
            f.seek(offset);n=struct.unpack('<I',f.read(4))[0]
            if not 0<n<=8*1024*1024:raise ValueError('Declared avatar table compressed bound')
            frame=f.read(n);raw=zstd.ZstdDecompressor().decompress(frame,max_length=16*1024*1024);total+=len(raw)
            if total>32*1024*1024:raise ValueError('Declared avatar-table total budget')
            record.update(frame_offset=offset+4,compressed_bytes=n,compressed_sha256=hashlib.sha256(frame).hexdigest(),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
            for bid in wanted:
                marker=('mNpcId="'+str(bid)+'"').encode();start=raw.find(marker)
                if start<0:continue
                if raw.find(marker,start+len(marker))>=0:raise ValueError('Unique original referenced avatar required')
                start=raw.rfind(b'<mNPCAvatarConfigs',0,start+1);end=raw.find(b'</mNPCAvatarConfigs>',start)
                if start<0 or end<0:raise ValueError('Complete original referenced avatar XML row required')
                end+=len(b'</mNPCAvatarConfigs>');row=raw[start:end]
                target=HERE/f'peach_avatar{bid}.original.xml'
                with target.open('xb')as out:out.write(row)
                found.append(dict(id=bid,source=record,row_offset=start,row_bytes=len(row),row_sha256=hashlib.sha256(row).hexdigest(),file=target.name))
    if{r['id']for r in found}!=wanted:raise ValueError('Fixed three peach avatars not fully recovered')
    out=HERE/'peach_avatar_rows_20261112.json'
    with out.open('x',encoding='utf8')as f:json.dump(dict(source=source.name,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),total_decompressed_bytes=total,lookups=lookups,rows=found),f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(file=str(out),found=found,total_decompressed_bytes=total),ensure_ascii=False))

if __name__=='__main__':main()
