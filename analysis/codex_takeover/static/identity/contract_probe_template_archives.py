"""Exact original compiler paths, static SFC indices only; no process access."""
from pathlib import Path
from compression import zstd
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sys.path.insert(0,str(HERE.parent/'world_mobs'));from probe_original_sources import path_hash
NAMES=['NPCTmplName.xml','NpcAttrTmplTable.xml']+['NpcAttrTmplTable'+v+'.xml'for v in('_5','_6','_7','_WANTED','_NORMAL','_COMMON','_NPC','_1','_0')]
def main():
    paths=[f'Data\\Table\\NpcAttrTmplTable\\{name}'for name in NAMES]
    candidates={path_hash(p):p for p in paths};rows=[];indices=[]
    archives=[ROOT/'Cache/otherbin.sfc',ROOT/'SFC/TableBin.sfc']+list((ROOT/'Cache/data/world').glob('*/*.sfc'))+[ROOT/n for n in('data_org_dyn_base.sfc','data_org_dyn.sfc','data_dyn.sfc','data_net.sfc')]
    for archive in archives:
        with archive.open('rb')as f:
            magic,version,count=struct.unpack('<III',f.read(12))
            if(magic,version)!=(0x1a434653,4):
                indices.append(dict(file=str(archive.relative_to(ROOT)),unsupported_version=version));continue
            raw=f.read(count*12);index=dict(struct.iter_unpack('<QI',raw))
            indices.append(dict(file=str(archive.relative_to(ROOT)),entries=count,index_sha256=hashlib.sha256(raw).hexdigest()))
            for key,path in candidates.items():
                off=index.get(key)
                if off is None:continue
                f.seek(off);length=struct.unpack('<I',f.read(4))[0]
                if not 0<length<=32*1024*1024:raise ValueError('NPC template compressed bounds')
                b=zstd.ZstdDecompressor().decompress(f.read(length),max_length=128*1024*1024)
                target=HERE/f'contract_template_{off+4}.bin';target.write_bytes(b)
                rows.append(dict(path=path,path_hash=f'{key:016x}',archive=str(archive.relative_to(ROOT)),frame=off+4,
                    bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),file=target.name))
    report=dict(schema='original-contract-template-path-probe-v1',scope='Known compiler exact folder/name plus explicitly listed filename candidates; not proof every possible suffix absent.',
        paths=paths,archives=indices,rows=rows)
    (HERE/'contract_template_archive_probe.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print({'matches':len(rows),'rows':rows})
if __name__=='__main__':main()
