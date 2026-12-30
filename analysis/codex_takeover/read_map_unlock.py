"""读取当前本地离线客户端的传送表、地图目录和探索状态。"""
import ctypes as c
from ctypes import wintypes as w
import json,struct,sys
from pathlib import Path
import offline_prototype as owned
from read_panel_attributes import MODULEENTRY32W


def main():
    token=sys.argv[1]
    if len(token)!=32 or any(x not in '0123456789abcdef' for x in token):raise ValueError('Invalid session')
    path=owned.RUNS/(token+'.json');record=owned.load_record(path);target=record['game']
    if record['state']!='running' or owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Owned client identity mismatch')
    read=owned.api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
    snapshot=owned.api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=owned.api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    following=owned.api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    handle=owned.open_process(0x1000|0x10,False,target['pid']);owned.checked(handle)
    try:
        if owned.identity(handle)!={k:target[k] for k in ('exe','created')}:raise ValueError('Owned process changed')
        snap=snapshot(0x8|0x10,target['pid'])
        if snap==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
        try:
            item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));base=None
            while ok:
                if Path(item.szExePath).resolve()==owned.EXE.resolve():base=item.modBaseAddr;break
                ok=following(snap,c.byref(item))
            if base is None:raise ValueError('Owned module missing')
        finally:owned.close(snap)
        def rd(address,size):
            if not 0x10000<=address<0x800000000000 or not 0<=size<=4*1024*1024:raise ValueError('Resource read bounds')
            buffer=c.create_string_buffer(size);got=c.c_size_t()
            owned.checked(read(handle,address,buffer,size,c.byref(got)))
            if got.value!=size:raise ValueError('Partial resource read')
            return buffer.raw
        def q(address):return struct.unpack('<Q',rd(address,8))[0]
        def at(va):return base+va-0x400000
        world=q(at(0x6ee5058));transfers=[];points=[]
        for offset,stride,output in ((0x5c8,0x40,transfers),(0x5d0,0xb0,points)):
            table=q(world+offset);start,end=struct.unpack('<QQ',rd(table+0x20,16))
            if not start or end<start or (end-start)%stride or (end-start)//stride>10000:raise ValueError('Original travel table bounds')
            data=rd(start,end-start)
            for index in range(0,len(data),stride):output.append(list(struct.unpack('<'+'i'*(stride//4),data[index:index+stride])))
        table=q(at(0x78d2c70));start,end=struct.unpack('<QQ',rd(table+0x20,16))
        if not start or end<start or (end-start)%0x1a0 or (end-start)//0x1a0>10000:raise ValueError('Original map table bounds')
        data=rd(start,end-start);maps=[struct.unpack_from('<i',data,i)[0] for i in range(0,len(data),0x1a0)]
        result=dict(session=token,game=target,exe_sha256=owned.EXPECTED_EXE,read_only=True,
                    transfers=transfers,points=points,map_ids=maps,
                    sailing_initial=list(struct.unpack('<iffB',rd(q(at(0x67f0ab8))+0x740,13))))
        if '--state' in sys.argv:
            from static.travel.map_unlock_state_reader import read_unlock_state
            result['state']=read_unlock_state(rd,base)
        if owned.identity(handle)!={k:target[k] for k in ('exe','created')}:raise ValueError('Owned process changed')
    finally:owned.close(handle)
    dest=owned.HERE/'static/travel'/('map_unlock_runtime_after.json' if '--state' in sys.argv else 'map_unlock_runtime.json')
    dest.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(path=str(dest),transfers=len(transfers),points=len(points),maps=len(maps)),ensure_ascii=False))


if __name__=='__main__':
    try:main()
    except Exception as error:
        (owned.HERE/'static/travel/map_unlock_read_error.json').write_text(json.dumps(dict(error=repr(error))),encoding='utf8')
        raise
