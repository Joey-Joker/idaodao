"""只读本次离线客户端网络时间基准。"""
from pathlib import Path
import argparse,hashlib,json,struct,time,types
import read_entry_buff_conditions as original
import ctypes as c
from ctypes import wintypes as w

HERE=Path(__file__).resolve().parent

def capture(read,base,proof,exe_hash,request):
    import offline_prototype as owned
    from read_panel_attributes import MODULEENTRY32W
    slot=base+0x67efa28-0x400000
    pointer=struct.unpack('<Q',read(slot,8))[0]
    before=dict(wall_epoch=time.time(),monotonic_seconds=time.monotonic(),perf_counter=time.perf_counter())
    raw=read(pointer+0xf8,16)
    values=struct.unpack('<qq',raw)
    after=dict(wall_epoch=time.time(),monotonic_seconds=time.monotonic(),perf_counter=time.perf_counter())
    if struct.unpack('<Q',read(slot,8))[0]!=pointer:raise ValueError('Original network singleton changed')
    slots={hex(va):struct.unpack('<Q',read(base+va-0x400000,8))[0] for va in(0x4eb0650,0x4eb2538)}
    target=owned.load_record(owned.RUNS/(request['session']+'.json'))['game']
    snapshot=owned.api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=owned.api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    following=owned.api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    snap=snapshot(0x8|0x10,target['pid']);owned.checked(snap);modules=[]
    try:
        item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item))
        while ok:
            modules.append(dict(path=item.szExePath,base=item.modBaseAddr,size=item.modBaseSize))
            if len(modules)>4096:raise ValueError('Module list bounds')
            ok=following(snap,c.byref(item))
    finally:owned.close(snap)
    resolved={}
    import pefile
    for key,address in slots.items():
        matches=[m for m in modules if m['base']<=address<m['base']+m['size']]
        if len(matches)!=1:
            resolved[key]=dict(address=hex(address),unresolved='IAT outside loaded module ranges',code_hex=read(address,32).hex(),matches=matches)
            continue
        module=matches[0];pe=pefile.PE(module['path'],fast_load=True)
        pe.parse_data_directories(directories=[0]);exports=[]
        for export in pe.DIRECTORY_ENTRY_EXPORT.symbols:
            if module['base']+export.address==address:exports.append(dict(name=export.name.decode()if export.name else None,ordinal=export.ordinal))
        resolved[key]=dict(address=hex(address),module=module,exports=exports,rva=hex(address-module['base']))
    head=read(pointer,0x20);vtables={}
    for off in(0,0x10):
        va=struct.unpack_from('<Q',head,off)[0]
        if base<=va<base+0x9000000:
            vtables[hex(off)]=dict(pointer=hex(va),entries=[hex(v)for v in struct.unpack('<20Q',read(va,160))])
    return dict(conditions=dict(capture_complete=True),network_pointer=hex(pointer),
        offset_f8_i64=values[0],offset_100_i64=values[1],raw_hex=raw.hex(),before=before,after=after,
        iat=resolved,modules=modules,network_header_hex=head.hex(),vtables=vtables)

def run(token):
    namespace=dict(original.run.__globals__)
    namespace.update(load_request=lambda:dict(session=token),capture=capture,
        source_hashes=lambda request:{Path(__file__).name:hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
    runner=types.FunctionType(original.run.__code__,namespace,'run_owned_fitting_clock',original.run.__defaults__)
    result=runner(token);result['schema']='owned-fitting-lottery-clock-v1';return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args()
    result=run(args.session)
    out=HERE/'static/fitting_lottery/clock_iat.json'
    with out.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(out)
