"""Two exact archive keys in the uniquely owned mounted default package, RPM only."""
from pathlib import Path
import argparse,ctypes as c,hashlib,json,struct,types
from ctypes import wintypes as w
import pefile
import read_entry_buff_conditions as owned
import offline_prototype as runtime
from read_panel_attributes import MODULEENTRY32W
HERE=Path(__file__).resolve().parent
OUT=HERE/'static/mall/fashion_resources'
PROOF=OUT/'pendant_archive_path_native_20261112.json'

def capture(rd,base,proof,exe_hash,request):
    evidence=json.loads(PROOF.read_bytes());tracked={}
    def read(p,n):
        raw=rd(p,n)
        if(p,n)in tracked and tracked[p,n]!=raw:raise ValueError('Mounted archive metadata changed')
        tracked[p,n]=raw;return raw
    def q(p):return struct.unpack('<Q',read(p,8))[0]
    def addr(va):return base+va-0x400000
    def text(p):
        b=read(p,16)
        if b[15]&128:
            n=struct.unpack_from('<I',b,8)[0]
            if n>4096:raise ValueError('Mount string bound')
            return read(struct.unpack_from('<Q',b)[0],n).decode('utf8')
        return b[:15-b[15]].decode('utf8')
    for g in evidence['guards']:
        if'source'in g:continue
        if hashlib.sha256(read(addr(int(g['va'],16)),g['size'])).hexdigest()!=g['sha256']:
            raise ValueError('Archive native guard changed '+g['va'])
    manager=q(addr(0x67ec5e0));default=text(addr(0x6808e60));root=q(manager+0x40)
    nodes=[root];seen=set();mounts=[];pack=None
    while nodes:
        p=nodes.pop()
        if not p:continue
        if p in seen or len(seen)>=128:raise ValueError('Mounted package tree bound')
        seen.add(p);raw=read(p,0x38);name=text(p+0x20);package=struct.unpack_from('<Q',raw,0x30)[0]
        mounts.append(dict(node=hex(p),name=name,package=hex(package),raw_hex=raw.hex()))
        if name==default:pack=package
        nodes.extend(struct.unpack_from('<QQ',raw))
    if pack is None:raise ValueError('Default mount absent')
    header=read(pack+0x648,0x38);sentinel=q(pack+0x650);buckets=q(pack+0x660);mask=q(pack+0x678)
    if mask>0x3ffffff or mask&(mask+1):raise ValueError('Original bucket mask bound')
    results=[]
    for name,keytext in evidence['keys'].items():
        key=int(keytext,16);v=((key&0xffffffff)^0xdeadbeef)&0x7fffffff
        quotient,remainder=divmod(v,127773);mix=16807*remainder-2836*quotient
        if mix<0:mix+=0x7fffffff
        bucket=mix&mask;pair=read(buckets+16*bucket,16);first,last=struct.unpack('<QQ',pair)
        stop=sentinel if first==sentinel else q(last)
        node=first;chain=[];hit=None
        while node!=stop:
            if len(chain)>=4096 or any(r['node']==hex(node)for r in chain):raise ValueError('Mounted bucket chain bound')
            raw=read(node,32);nxt,prev,current,entry=struct.unpack('<QQQQ',raw)
            chain.append(dict(node=hex(node),key=hex(current),entry=hex(entry),raw_hex=raw.hex()))
            if current==key:
                b=read(entry,0x80);hit=dict(address=hex(entry),raw_hex=b.hex(),sha256=hashlib.sha256(b).hexdigest());break
            if current>key:break
            node=nxt
        results.append(dict(name=name,key=keytext,bucket=bucket,pair=pair.hex(),chain=chain,entry=hit))
    modules=[];targets={hex(va):q(addr(va))for va in(0x4eb2500,0x4eb25d0)}
    snapshot=runtime.api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=runtime.api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    following=runtime.api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    snap=snapshot(0x8|0x10,request['game_pid']);runtime.checked(snap)
    try:
        item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));count=0
        while ok:
            count+=1
            if count>4096:raise ValueError('IAT module enumeration bound')
            selected={slot:target for slot,target in targets.items()if item.modBaseAddr<=target<item.modBaseAddr+item.modBaseSize}
            if selected:
                path=Path(item.szExePath);pe=pefile.PE(str(path),fast_load=True);pe.parse_data_directories(directories=[0])
                exports=[]
                if hasattr(pe,'DIRECTORY_ENTRY_EXPORT'):
                    exports=[dict(name=x.name.decode()if x.name else None,ordinal=x.ordinal,rva=hex(x.address))for x in pe.DIRECTORY_ENTRY_EXPORT.symbols if item.modBaseAddr+x.address in selected.values()]
                modules.append(dict(path=str(path),base=hex(item.modBaseAddr),size=item.modBaseSize,targets={k:hex(v)for k,v in selected.items()},exports=exports,sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
            ok=following(snap,c.byref(item))
    finally:runtime.close(snap)
    for(p,n),raw in tuple(tracked.items()):
        if rd(p,n)!=raw:raise ValueError('Mounted metadata changed at final validation')
    return dict(conditions=dict(capture_complete=True,stable=True,default_mount=default,manager=hex(manager),mounts=mounts,package=hex(pack),package_header=header.hex(),mask=mask,results=results,iat_modules=modules))

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--session',required=True);args=ap.parse_args();owned.validate_session(args.session)
    records=[]
    for path in runtime.RUNS.glob('*.json'):
        record=json.loads(path.read_bytes())
        if record.get('state')=='running':
            try:owned.validate_record(record,record['token'],runtime.EXE,runtime.EXPECTED_EXE)
            except ValueError:continue
            h=runtime.owned_handle(record['game'])
            if h:records.append(record);runtime.close(h)
    if len(records)!=1 or records[0]['token']!=args.session:raise ValueError('Exactly one actual owned running session required')
    sources=[Path(__file__),PROOF,HERE/'read_entry_buff_conditions.py',HERE/'read_tiger_tail_skill_conditions.py',HERE/'offline_prototype.py']
    runner=types.FunctionType(owned.run.__code__,dict(owned.run.__globals__,load_request=lambda:dict(game_pid=records[0]['game']['pid']),source_hashes=lambda req:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in sources},capture=capture))
    result=runner(args.session);path=OUT/(args.session+'_pendant_archive_index.json')
    with path.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(path=str(path),bytes=result['bytes_read'],conditions=result['conditions'])))

if __name__=='__main__':main()
