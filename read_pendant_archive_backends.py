"""Exact archive names in original intern/cache indexes and file backend globals; owned RPM only."""
from pathlib import Path
import argparse,ctypes as c,hashlib,json,ntpath,struct,sys,types
from ctypes import wintypes as w
import pefile
import read_entry_buff_conditions as owned
import offline_prototype as runtime
from read_panel_attributes import MODULEENTRY32W
HERE=Path(__file__).resolve().parent;OUT=HERE/'static/mall/fashion_resources'
NAMES=('data.layout.skill.sc_sxxj','data\\layout\\skill\\sc_sxxj.xml','Cache\\data\\layout\\skill\\sc_sxxj.bin')
RANGES=((0x7005e0,0x90),(0x714bf0,0xa7),(0x714ca0,0xa2),(0x719570,0xd8),(0x6f5a20,0x53),(0x6f5ae0,0xa5),(0x6f5e80,0x6b),(0x72ae50,0xa7),(0x72a820,0x49))
def capture(rd,base,proof,exe_hash,request):
    sys.path.insert(0,str(HERE/'static'));import current_listen_static as static
    guards=[];tracked={}
    def read(p,n):
        raw=rd(p,n)
        if(p,n)in tracked and tracked[p,n]!=raw:raise ValueError('Archive backend metadata changed')
        tracked[p,n]=raw;return raw
    def q(p):return struct.unpack('<Q',read(p,8))[0]
    def u(p):return struct.unpack('<I',read(p,4))[0]
    def a(va):return base+va-0x400000
    for va,n in RANGES:
        expected=static.rd(va,n);raw=read(a(va),n)
        if raw!=expected:raise ValueError('Original backend code mismatch '+hex(va))
        guards.append(dict(va=hex(va),size=n,raw_hex=raw.hex(),sha256=hashlib.sha256(raw).hexdigest()))
    globals={hex(va):rd(a(va),n).hex()for va,n in((0x67ed228,8),(0x67ed230,8),(0x67ec5f0,8),(0x67ed204,4),(0x67ec124,1),(0x67ed183,1),(0x67ed18e,1),(0x67ed196,1),(0x67ed200,4),(0x67ed1da,1),(0x67ed208,8),(0x6809140,16),(0x6809180,16))}
    conversion=read(a(0x67ed2a0),256);interns=[]
    for name in NAMES:
        h=0x1234abcd
        for value in name.encode():h=(h*61+conversion[value])&0xffffffff
        bucket=h%0x7ffff;node=q(a(0x71ea900)+0x40+8*bucket);chain=[];found=None
        while node:
            if len(chain)>=256 or any(x['node']==hex(node)for x in chain):raise ValueError('Exact name intern bucket bound')
            raw=read(node,12);nxt,hsh=struct.unpack('<QI',raw);row=dict(node=hex(node),hash=hex(hsh),raw_hex=raw.hex())
            if hsh==h:
                value=read(node+12,len(name)+1);row['string_raw']=value.hex()
                if value.lower()==name.lower().encode()+b'\0':found=node+12;chain.append(row);break
            chain.append(row);node=nxt
        interns.append(dict(name=name,hash=hex(h),bucket=bucket,chain=chain,handle=hex(found)if found else None))
    def table(owner,boff,coff,key):
        count=u(owner+coff);buckets=q(owner+boff)
        if not 0<count<=2000000:raise ValueError('Original cache bucket count bound')
        sentinel=q(buckets+8*count);node=q(buckets+8*(key%count));chain=[];hit=None
        while node and node!=sentinel:
            if len(chain)>=256 or any(x['node']==hex(node)for x in chain):raise ValueError('Exact cache bucket bound')
            raw=read(node,24);k,value,nxt=struct.unpack('<QQQ',raw);chain.append(dict(node=hex(node),key=hex(k),value=hex(value),raw_hex=raw.hex()))
            if k==key:
                hit=dict(address=hex(value),raw_hex=read(value,0xa0).hex());break
            node=nxt
        return dict(count=count,buckets=hex(buckets),sentinel=hex(sentinel),chain=chain,hit=hit)
    registry=q(a(0x67ed228));registry_results=[]
    if registry:
        for row in interns[1:]:
            if row['handle']:
                registry_results.append(dict(name=row['name'],tables=[table(registry,off,count,int(row['handle'],16))for off,count in((0xe8,0xf0),(0x110,0x118))]))
    contexts=[]
    candidates=[a(0x6809140),a(0x6809180)];override=q(a(0x67ed208))
    if override and override not in candidates:candidates.append(override)
    for ctx in candidates:
        impl=q(ctx+8);entry=dict(context=hex(ctx),impl=hex(impl),raw_hex=read(ctx,16).hex())
        if impl:
            entry['impl_header']=rd(impl,0x60).hex();entry['items']=struct.unpack('<I',rd(impl+0x5c,4))[0]
            if entry['items'] and interns[0]['handle']:entry['target']=table(impl,0x50,0x58,int(interns[0]['handle'],16))
        contexts.append(entry)
    gfs=q(a(0x67ec5f0));iface=q(gfs+0x10)if gfs else None;backend=dict(wrapper=hex(gfs),interface=hex(iface)if iface else None)
    targets={hex(va):q(a(va))for va in(0x4eb2160,0x4eb23f0)}
    if iface:
        vt=q(iface);backend.update(raw_hex=rd(iface,0x100).hex(),vtable=hex(vt),vtable_raw=read(vt,0x180).hex())
        for off in(0x68,0x88):targets['gfs_vtable+'+hex(off)]=q(vt+off)
        def standard_text(p):
            raw=read(p,32);length,capacity=struct.unpack_from('<QQ',raw,16)
            if length>4096 or capacity<length:raise ValueError('VFS std-string bounds')
            return(read(struct.unpack_from('<Q',raw)[0],length)if capacity>=16 else raw[:length]).decode('latin1')
        backend['root_path']=standard_text(iface+0x70)
        vfs_path=HERE.parents[1]/'XVersion/vfs_x64.dll';vfs_pe=pefile.PE(str(vfs_path));vfs_base=vt-0x683c8
        if q(vt+0x68)!=vfs_base+0x1ef90:raise ValueError('Original VFS interface vtable differs')
        backend['dll_sha256']=hashlib.sha256(vfs_path.read_bytes()).hexdigest();backend['dll_base']=hex(vfs_base)
        dll_guards=[]
        for rva,n in((0x1d1b0,0x106),(0x1b720,0xe7),(0x1b810,0x76),(0xdd90,0x144),(0x15260,0x115)):
            raw=read(vfs_base+rva,n)
            if raw!=vfs_pe.get_data(rva,n):raise ValueError('Original VFS code mismatch '+hex(rva))
            dll_guards.append(dict(rva=hex(rva),size=n,sha256=hashlib.sha256(raw).hexdigest(),raw_hex=raw.hex()))
        backend['dll_guards']=dll_guards
        def cstring(p):
            out=b''
            for off in range(0,4096,32):
                part=read(p+off,32);out+=part
                if b'\0'in part:return out.split(b'\0',1)[0].decode('latin1')
            raise ValueError('VFS filename string bound')
        def native_less(left,right):
            for l,r in zip(left.lower().encode('latin1')+b'\0',right.lower().encode('latin1')+b'\0'):
                if l==r:
                    if not l:return False
                    continue
                if not l:return True
                if not r:return False
                if l==92:return True
                if r==92:return False
                return l<r
            raise ValueError('Native filename compare unterminated')
        def original_entry(container,name):
            sentinel=q(container+0x100);node=q(sentinel+8);chain=[];candidate=sentinel
            while node!=sentinel:
                if len(chain)>=128 or any(x['node']==hex(node)for x in chain):raise ValueError('Exact VFS filename tree bound')
                raw=read(node,0x30)
                if raw[0x29]:break
                stored=cstring(struct.unpack_from('<Q',raw,0x18)[0]);chain.append(dict(node=hex(node),name=stored,raw_hex=raw.hex()))
                if native_less(stored,name):node=struct.unpack_from('<Q',raw,0x10)[0]
                else:candidate=node;node=struct.unpack_from('<Q',raw)[0]
            hit=None
            if candidate!=sentinel:
                stored=cstring(q(candidate+0x18))
                if not native_less(name,stored):
                    meta=q(candidate+0x20);raw=read(meta,16);hit=dict(address=hex(meta),raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest())
            return dict(name=name,sentinel=hex(sentinel),chain=chain,entry=hit)
        sentinel=q(iface+0x10);root=q(sentinel+8);todo=[root];seen=set();mounts=[]
        while todo:
            node=todo.pop()
            if node==sentinel:continue
            if node in seen or len(seen)>=128:raise ValueError('Original VFS mounted-container tree bound')
            seen.add(node);raw=read(node,0x88)
            if raw[0x81]:continue
            container=struct.unpack_from('<Q',raw,0x78)[0];cvt=q(container)
            prefix=standard_text(node+0x48);item=dict(node=hex(node),prefix=prefix,container=hex(container),vtable=hex(cvt),raw_hex=raw.hex(),container_raw=rd(container,0x100).hex(),vtable_raw=read(cvt,0xa0).hex());lookups=[]
            if cvt==vfs_base+0x66508:
                for name in NAMES[1:]:
                    full=ntpath.normpath(ntpath.join(backend['root_path'],name));pref=prefix.lower();target=full.lower()
                    if target.startswith(pref)and(len(target)==len(pref)or prefix.endswith(('\\','/'))or target[len(pref)]in'\\/'):
                        offset=len(prefix)-(1 if prefix.endswith(('\\','/'))else 0);relative=full[offset:]if len(target)!=len(pref)else'\\'
                        lookups.append(dict(full=full,relative=relative,**original_entry(container,relative)))
            item['lookups']=lookups;mounts.append(item)
            todo.extend((struct.unpack_from('<Q',raw)[0],struct.unpack_from('<Q',raw,0x10)[0]))
        backend['mounts']=mounts
    modules=[];snapshot=runtime.api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD);first=runtime.api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W));following=runtime.api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    snap=snapshot(0x8|0x10,request['game_pid']);runtime.checked(snap)
    try:
        item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));count=0
        while ok:
            count+=1
            if count>4096:raise ValueError('Backend module enumeration bound')
            selected={k:v for k,v in targets.items()if item.modBaseAddr<=v<item.modBaseAddr+item.modBaseSize}
            if selected:
                path=Path(item.szExePath);pe=pefile.PE(str(path),fast_load=True);pe.parse_data_directories(directories=[0]);exports=[]
                if hasattr(pe,'DIRECTORY_ENTRY_EXPORT'):exports=[dict(name=x.name.decode()if x.name else None,ordinal=x.ordinal,rva=hex(x.address))for x in pe.DIRECTORY_ENTRY_EXPORT.symbols if item.modBaseAddr+x.address in selected.values()]
                modules.append(dict(path=str(path),base=hex(item.modBaseAddr),targets={k:hex(v)for k,v in selected.items()},exports=exports,sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
            ok=following(snap,c.byref(item))
    finally:runtime.close(snap)
    changes=[]
    for(p,n),raw in tuple(tracked.items()):
        current=rd(p,n)
        if current!=raw:changes.append(dict(address=hex(p),size=n,before=raw.hex(),after=current.hex()))
    return dict(conditions=dict(capture_complete=not changes,stable=not changes,metadata_changes=changes,globals=globals,conversion_hex=conversion.hex(),interns=interns,registry=hex(registry),registry_results=registry_results,contexts=contexts,backend=backend,modules=modules,guards=guards))

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--session');args=ap.parse_args();records=[]
    for path in runtime.RUNS.glob('*.json'):
        rec=json.loads(path.read_bytes())
        if rec.get('state')!='running':continue
        try:owned.validate_record(rec,rec['token'],runtime.EXE,runtime.EXPECTED_EXE)
        except ValueError:continue
        h=runtime.owned_handle(rec['game'])
        if h:records.append(rec);runtime.close(h)
    if len(records)!=1:raise ValueError('Exactly one real owned running session required')
    token=records[0]['token']
    if args.session and args.session!=token:raise ValueError('Requested owned session is not current')
    sources=[Path(__file__),HERE/'read_entry_buff_conditions.py',HERE/'read_tiger_tail_skill_conditions.py',HERE/'offline_prototype.py',HERE/'static/current_listen_static.py',HERE/'static/mall/fashion_resources/pendant_archive_path_native_final_20261112.json']
    runner=types.FunctionType(owned.run.__code__,dict(owned.run.__globals__,load_request=lambda:dict(game_pid=records[0]['game']['pid']),source_hashes=lambda req:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in sources},capture=capture))
    result=runner(token);path=OUT/(token+'_pendant_archive_backends.json')
    with path.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(path=str(path),bytes=result['bytes_read'],conditions=result['conditions'])))

if __name__=='__main__':main()
