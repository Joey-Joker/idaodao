"""Bounded exact archive paths and original table-stream MapConfig search."""
from pathlib import Path
from compression import zstd
import hashlib,json,mmap,re,struct
from probe_original_sources import path_hash,HERE,ROOT

def main():
    findings=[]
    names=('Data\\Table\\MapConfig.xml','Data\\Table\\MapConfigTable.xml','Data\\Table\\MapConfigTable_0.xml')
    for p in [ROOT/'Cache/otherbin.sfc',*(ROOT/n for n in ('data_org_dyn.sfc','data_org_dyn_base.sfc','data_dyn.sfc'))]:
        with p.open('rb') as f:
            head=f.read(12)
            if len(head)!=12:continue
            magic,version,count=struct.unpack('<III',head)
            if magic!=0x1a434653 or version!=4:
                findings.append({'source':str(p),'unsupported_header':head.hex()});continue
            raw=f.read(count*12);index=dict(struct.iter_unpack('<QI',raw))
            for name in names:
                key=path_hash(name);offset=index.get(key);row={'source':str(p),'original_path':name,'path_hash':f'{key:016x}','status':'absent' if offset is None else 'present'}
                if offset is not None:
                    f.seek(offset);length=struct.unpack('<I',f.read(4))[0]
                    if not 0<length<=16*1024*1024:raise ValueError('size')
                    data=zstd.ZstdDecompressor().decompress(f.read(length),max_length=128*1024*1024)
                    out=HERE/f'original_MapConfig_{p.stem}_{offset+4}.bin';out.write_bytes(data)
                    row.update(file=out.name,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),head=data[:100].decode('utf-8','replace'))
                findings.append(row)
    source=ROOT/'analysis/server_build/out/tablebin_decomp.bin'
    with source.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
        for term in (b'<MapConfig>',b'ObjName="Data.Table.MapConfig"',b'm_strRootDir="level_001JH"'):
            pos=0;matches=[]
            while (hit:=mm.find(term,pos))>=0:
                matches.append(hit);pos=hit+len(term)
                if len(matches)>=32:break
            findings.append({'source':str(source),'term':term.decode(),'offsets':matches,'bound':32})
    (HERE/'mapconfig_source_probe.json').write_text(json.dumps(findings,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(findings,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
