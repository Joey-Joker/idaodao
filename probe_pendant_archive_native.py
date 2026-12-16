"""Saved native path proof and bounded metadata-key search, no target execution."""
from pathlib import Path
import hashlib,json,struct,sys,time
import pefile
sys.path.insert(0,str(Path(__file__).parent/'static'))
import current_listen_static as s

ROOT=Path(__file__).resolve().parents[2]
OUT=Path(__file__).parent/'static/mall/fashion_resources'
NAMES=('data\\layout\\skill\\sc_sxxj.xml','Cache\\data\\layout\\skill\\sc_sxxj.bin')
def key(name):
    result=0x1712e27f4d2960db
    for value in name.replace('/','\\').upper().encode('ascii'):
        result=(result*0x43+value)&0xffffffffffffffff
    return result

def main():
    ranges=[(0x1a9c865,0x65),(0x1a04db0,0x172),(0x6ffbf0,0x164),(0x716340,0xd0),
        (0x716570,0x80),(0x716c60,0xa0),(0x715640,0x1cc),(0x715860,0x14),
        (0x715ac0,0x710),(0x742550,0x150),(0x6f6dd0,0xb0),(0x6f4ed0,0x90),
        (0x6f50a0,0xf0),(0x6cd590,0xe0),(0x6cc182,0xd5),(0x6cc370,0x9d),(0x37da770,0x1df)]
    guards=[];lines=[]
    for va,size in ranges:
        raw=s.rd(va,size);guards.append(dict(va=hex(va),size=size,sha256=hashlib.sha256(raw).hexdigest(),raw_hex=raw.hex()))
        lines.append('\nRANGE '+hex(va))
        lines.extend(f'{i.address:x} {i.bytes.hex():24} {i.mnemonic} {i.op_str}' for i in s.MD.disasm(raw,va))
    tool=ROOT/'GameFileSystem_x64.exe';pe=pefile.PE(str(tool));va=0x140021ef0;raw=pe.get_data(va-pe.OPTIONAL_HEADER.ImageBase,0x14d)
    imports=[dict(iat=hex(i.address),dll=d.dll.decode(),name=i.name.decode()if i.name else None)for d in pe.DIRECTORY_ENTRY_IMPORT for i in d.imports if i.address in(0x140089638,0x140089658)]
    lines.append('\nTOOL FILE LOOKUP '+hex(va));lines.extend(f'{i.address:x} {i.bytes.hex():24} {i.mnemonic} {i.op_str}' for i in s.MD.disasm(raw,va))
    guards.append(dict(source='GameFileSystem_x64.exe',va=hex(va),size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),raw_hex=raw.hex()))
    targets={name:key(name)for name in NAMES};patterns={name:struct.pack('<Q',value)for name,value in targets.items()}
    started=time.monotonic();windows=[];hits=[];sfc_count=0;unavailable=[]
    def check(p,off,b,kind):
        windows.append(dict(path=str(p.relative_to(ROOT)),offset=off,length=len(b),kind=kind,sha256=hashlib.sha256(b).hexdigest()))
        for name,pattern in patterns.items():
            at=b.find(pattern)
            while at>=0:
                hits.append(dict(path=str(p.relative_to(ROOT)),offset=off+at,name=name,key=hex(targets[name]),kind=kind,context_hex=b[max(0,at-32):at+64].hex()))
                at=b.find(pattern,at+1)
    for p in sorted((ROOT/'SFC').glob('*.sfc')):
        with p.open('rb')as f:
            h=f.read(24)
            if len(h)!=24 or h[:8]!=b'SFC\x1a\x04\0\0\0':continue
            count=struct.unpack_from('<I',h,8)[0]
            if count>1000000:raise ValueError('SFC metadata count bound')
            n=count*12
            if n>p.stat().st_size-24:continue
            check(p,24,f.read(n),'SFC type4 3-u32 index; not proved 64-bit filename-key records');sfc_count+=1
    for i in range(32):
        p=ROOT/f'data_bas_{i}.vfs';size=p.stat().st_size
        with p.open('rb')as f:
            h=f.read(64)
            if h[:4]!=b'vfs ':raise ValueError('Original root VFS magic changed')
            offsets=sorted(set(struct.unpack_from('<QQ',h,0x18)))
            for off in offsets:
                if not 0<off<size:
                    unavailable.append(dict(path=p.name,header_pointed_offset=off,file_size=size));continue
                f.seek(off);check(p,off,f.read(min(2*1024*1024,size-off)),'VFS header +18/+20 pointed bounded window; metadata role unproved')
    record=dict(schema='pendant-archive-path-native-v1',native_calls=False,process_writes=False,
        sources={str(s.EXE_PATH.relative_to(ROOT)):hashlib.sha256(s.EXE_PATH.read_bytes()).hexdigest(),str(s.DUMP_PATH.relative_to(ROOT)):hashlib.sha256(s.DUMP).hexdigest(),str(tool.relative_to(ROOT)):hashlib.sha256(tool.read_bytes()).hexdigest(),str(Path(__file__).relative_to(ROOT)):hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},
        logical_name='data.layout.skill.sc_sxxj',normal=NAMES[0],cached=NAMES[1],
        mount_rule='6CBAD0 no-colon branch6CC182 selects default mount6808E60;6CC204 copies complete input unchanged to inner filename',
        key_algorithm='slash to backslash; per-byte IAT conversion; seed1712e27f4d2960db; h=h*43hex+signedByte modulo2^64',
        uppercase_evidence='Original IAT4EB2500 unresolved; supplied same-tool lookup140021FA3 imports toupper at140089638 and uses identical seed/multiplier',
        keys={n:hex(k)for n,k in targets.items()},tool_imports=imports,guards=guards,
        metadata_probe=dict(sfc_files=sfc_count,vfs_files=32,windows=windows,unavailable=unavailable,hits=hits,seconds=time.monotonic()-started),
        unknown=['Current format/cache selection and default mount name not statically observed','No layout content recovered by a negative bounded key search','SFC index has 3-u32 records, no evidence it is filename-key index','Original protected uppercase IAT not yet resolved'])
    for suffix,content in(('.json',json.dumps(record,ensure_ascii=False,indent=2)),('.asm.txt','\n'.join(lines))):
        with(OUT/('pendant_archive_path_native_20261112'+suffix)).open('x',encoding='utf8')as f:f.write(content)
    print(json.dumps(dict(keys=record['keys'],sfc_files=sfc_count,window_bytes=sum(w['length']for w in windows),hits=hits,seconds=record['metadata_probe']['seconds'])))

if __name__=='__main__':main()
