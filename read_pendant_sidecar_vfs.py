"""Exact layout entries through verified owned GameFileSystem child; RPM only, no IPC."""
from pathlib import Path
import ctypes as c,hashlib,json,ntpath,struct,types
from ctypes import wintypes as w
import pefile
import read_entry_buff_conditions as owned
import offline_prototype as runtime
from read_panel_attributes import MODULEENTRY32W
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];OUT=HERE/'static/mall/fashion_resources'
IDENTITY=OUT/'pendant_sidecar_identity_20261112.json'
TOOL=ROOT/'GameFileSystem_x64.exe';DLL=ROOT/'DLL_X64/vfs_x64.dll'
TOOL_SHA='13a6a294930f1075a0f6d3ab8f718ba169b8edd689e0f6250cad7055c56caebd'
DLL_SHA='a2557232311bd7be0e3e16bd23e2bf6551ae8eccb4fabf6536bb3f3de9fcfb52'
NAMES=('data\\layout\\skill\\sc_sxxj.xml','Cache\\data\\layout\\skill\\sc_sxxj.bin')
def capture(game_rd,game_base,proof,exe_hash,request):
    child=request['child'];game=request['game']
    if child['parent_pid']!=game['pid']or child['created']<game['created']or child['command_line']!=str(TOOL)+' processID='+str(game['pid'])+' useSFC=1 useIIPS=0':raise ValueError('Exact official child command/parent binding required')
    if Path(child['exe']).resolve()!=TOOL.resolve()or runtime.sha(TOOL)!=TOOL_SHA or runtime.sha(DLL)!=DLL_SHA:raise ValueError('Exact sidecar/DLL disk identity required')
    handle=runtime.owned_handle(child)
    if not handle:raise ValueError('Owned GameFileSystem child identity changed')
    runtime.close(handle);handle=runtime.open_process(0x1000|0x10,False,child['pid']);runtime.checked(handle)
    if runtime.identity(handle)!={k:child[k]for k in('exe','created')}:raise ValueError('Child RPM handle identity changed')
    read_api=runtime.api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t));tracked={}
    try:
        def raw_read(p,n):
            b=c.create_string_buffer(n);got=c.c_size_t();runtime.checked(read_api(handle,p,b,n,c.byref(got)))
            if got.value!=n:raise ValueError('Partial sidecar RPM')
            return b.raw
        rd=owned.BoundedRead(raw_read)
        def read(p,n):
            raw=rd(p,n)
            if(p,n)in tracked and tracked[p,n]!=raw:raise ValueError('Exact sidecar index changed')
            tracked[p,n]=raw;return raw
        def q(p):return struct.unpack('<Q',read(p,8))[0]
        snapshot=runtime.api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD);first=runtime.api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W));following=runtime.api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W));snap=snapshot(0x8|0x10,child['pid']);runtime.checked(snap)
        modules={}
        try:
            item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));count=0
            while ok:
                count+=1
                if count>4096:raise ValueError('Sidecar modules bound')
                path=Path(item.szExePath).resolve()
                if path==TOOL.resolve()or path.name.lower()=='vfs_x64.dll':modules[str(path)]=dict(base=item.modBaseAddr,size=item.modBaseSize,sha256=runtime.sha(path))
                ok=following(snap,c.byref(item))
        finally:runtime.close(snap)
        actual_dll=[p for p in modules if Path(p).name.lower()=='vfs_x64.dll']
        if str(TOOL.resolve())not in modules or len(actual_dll)!=1 or modules[actual_dll[0]]['sha256']!=DLL_SHA:raise ValueError('Exact sidecar main/VFS module identity unavailable: '+json.dumps(modules))
        tb=modules[str(TOOL.resolve())]['base'];db=modules[actual_dll[0]]['base'];tp=pefile.PE(str(TOOL));dp=pefile.PE(actual_dll[0]);guards=[]
        for label,base,pe,ranges in(('tool',tb,tp,((0x163c,0x14),(0x1b8f0,0xb9))),('dll',db,dp,((0x1d1b0,0x106),(0x1b720,0xe7),(0x1b810,0x76),(0xdd90,0x144),(0x15260,0x115)))):
            for rva,n in ranges:
                raw=read(base+rva,n)
                if raw!=pe.get_data(rva,n):raise ValueError('Sidecar original code mismatch '+label+hex(rva))
                guards.append(dict(module=label,rva=hex(rva),size=n,raw_hex=raw.hex(),sha256=hashlib.sha256(raw).hexdigest()))
        def stdtext(p):
            raw=read(p,32);n,cap=struct.unpack_from('<QQ',raw,16)
            if n>4096 or cap<n:raise ValueError('Original VFS string bounds')
            return(read(struct.unpack_from('<Q',raw)[0],n)if cap>=16 else raw[:n]).decode('latin1')
        def cstring(p):
            b=b''
            for off in range(0,4096,32):
                part=read(p+off,32);b+=part
                if b'\0'in part:return b.split(b'\0',1)[0].decode('latin1')
            raise ValueError('Original filename bound')
        def folded(s):return s.encode('latin1').lower()
        def less(l,r):
            for x,y in zip(folded(l)+b'\0',folded(r)+b'\0'):
                if x==y:
                    if not x:return False
                    continue
                if not x:return True
                if not y:return False
                if x==92:return True
                if y==92:return False
                return x<y
            raise ValueError('Filename compare bound')
        def entry(container,name):
            sent=q(container+0x100);node=q(sent+8);candidate=sent;chain=[]
            while node!=sent:
                if len(chain)>=128 or any(x['node']==hex(node)for x in chain):raise ValueError('Exact native filename tree bound')
                raw=read(node,0x30)
                if raw[0x29]:break
                key=cstring(struct.unpack_from('<Q',raw,0x18)[0]);chain.append(dict(node=hex(node),key=key,raw_hex=raw.hex()))
                if less(key,name):node=struct.unpack_from('<Q',raw,0x10)[0]
                else:candidate=node;node=struct.unpack_from('<Q',raw)[0]
            hit=None
            if candidate!=sent:
                key=cstring(q(candidate+0x18))
                if not less(name,key):
                    value=q(candidate+0x20);raw=read(value,32);hit=dict(node=hex(candidate),key=key,address=hex(value),raw_hex=raw.hex(),sha256=hashlib.sha256(raw).hexdigest())
            return dict(name=name,sentinel=hex(sent),chain=chain,entry=hit)
        wrapper=q(tb+0xd0ad8)
        if not wrapper:raise ValueError('Original sidecar VFS wrapper not initialized')
        interfaces=[]
        for off in(0x10,0x18):
            iface=q(wrapper+off);vt=q(iface)
            if vt!=db+0x683c8:raise ValueError('Original VFS interface class differs')
            root=stdtext(iface+0x70);sent=q(iface+0x10);todo=[q(sent+8)];seen=set();mounts=[]
            while todo:
                node=todo.pop()
                if node==sent:continue
                if node in seen or len(seen)>=128:raise ValueError('Original mounted tree bound')
                seen.add(node);raw=read(node,0x88)
                if raw[0x81]:continue
                container=struct.unpack_from('<Q',raw,0x78)[0];cvt=q(container);prefix=stdtext(node+0x48);lookups=[]
                if cvt==db+0x66508:
                    for name in NAMES:
                        full=ntpath.normpath(ntpath.join(root,name));pref=folded(prefix);target=folded(full)
                        if target.startswith(pref)and(len(target)==len(pref)or prefix.endswith(('\\','/'))or target[len(pref)]in(47,92)):
                            shift=len(prefix)-(1 if prefix.endswith(('\\','/'))else 0);rel=full[shift:]if len(target)!=len(pref)else'\\'
                            lookups.append(dict(full=full,relative=rel,**entry(container,rel)))
                mounts.append(dict(node=hex(node),prefix=prefix,container=hex(container),vtable=hex(cvt),raw_hex=raw.hex(),container_raw=rd(container,0x258).hex(),lookups=lookups))
                todo.extend((struct.unpack_from('<Q',raw)[0],struct.unpack_from('<Q',raw,0x10)[0]))
            interfaces.append(dict(wrapper_offset=hex(off),interface=hex(iface),root_path=root,mounts=mounts))
        changes=[]
        for(p,n),raw in tuple(tracked.items()):
            cur=rd(p,n)
            if cur!=raw:changes.append(dict(address=hex(p),size=n,before=raw.hex(),after=cur.hex()))
        if runtime.identity(handle)!={k:child[k]for k in('exe','created')}or runtime.sha(TOOL)!=TOOL_SHA or runtime.sha(DLL)!=DLL_SHA:raise ValueError('Final sidecar identity changed')
        return dict(conditions=dict(capture_complete=not changes,stable=not changes,metadata_changes=changes,child=child,modules=modules,guards=guards,wrapper=hex(wrapper),interfaces=interfaces,sidecar_bytes=rd.bytes_read,sidecar_calls=rd.calls,sidecar_seconds=rd.last_read_at-rd.started))
    finally:runtime.close(handle)
def main():
    records=[]
    for path in runtime.RUNS.glob('*.json'):
        rec=json.loads(path.read_bytes())
        if rec.get('state')!='running':continue
        try:owned.validate_record(rec,rec['token'],runtime.EXE,runtime.EXPECTED_EXE)
        except ValueError:continue
        h=runtime.owned_handle(rec['game'])
        if h:records.append(rec);runtime.close(h)
    if len(records)!=1:raise ValueError('Exactly one real owned running session required')
    candidates=json.loads(IDENTITY.read_text(encoding='utf-8-sig'));children=[x for x in candidates if x['parent_pid']==records[0]['game']['pid']]
    if len(children)!=1:raise ValueError('Exactly one bound official sidecar required')
    sources=[Path(__file__),IDENTITY,HERE/'read_entry_buff_conditions.py',HERE/'read_tiger_tail_skill_conditions.py',HERE/'offline_prototype.py']
    runner=types.FunctionType(owned.run.__code__,dict(owned.run.__globals__,load_request=lambda:dict(child=children[0],game=records[0]['game']),source_hashes=lambda req:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in sources},capture=capture))
    result=runner(records[0]['token']);path=OUT/(records[0]['token']+'_pendant_sidecar_vfs.json')
    with path.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(path=str(path),capture_complete=result['capture_complete'],sidecar_bytes=result['conditions']['sidecar_bytes'],hits=[lookup['entry']for iface in result['conditions']['interfaces']for mount in iface['mounts']for lookup in mount['lookups']if lookup['entry']])))
if __name__=='__main__':main()
