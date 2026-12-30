"""Bounded one-shot ReadProcessMemory of the owned game's receive filters.

No hooks, injection, native game calls, writes, input, packets or start/stop.
"""
from pathlib import Path
import argparse,ctypes as c,datetime,json,re,struct,time
from ctypes import wintypes as w

HERE=Path(__file__).resolve().parent

def run(token,*,actor=281475032260659,map_id=10011):
    import offline_prototype as owned
    from read_panel_attributes import MODULEENTRY32W
    from static.travel.socket_receive_state import read_socket_state
    from static.travel.socket_receive_queue_state import read_socket_queue_state
    path=owned.RUNS/(token+'.json');record=owned.load_record(path);target=record.get('game')
    if record.get('state')!='running' or not target:raise RuntimeError('Exact owned game is not running')
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise RuntimeError('Client build changed')
    for who in ('owner','game'):
        h=owned.owned_handle(record[who])
        if not h:raise RuntimeError('Owned process identity changed')
        owned.close(h)
    api=owned.api;read=api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
    snapshot=api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    following=api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    handle=owned.open_process(0x1000|0x10,False,target['pid']);owned.checked(handle)
    try:
        if owned.identity(handle)!={k:target[k]for k in('exe','created')}:raise RuntimeError('Process identity changed')
        snap=snapshot(0x8|0x10,target['pid'])
        if snap==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
        try:
            item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));base=None
            while ok:
                if Path(item.szExePath).resolve()==owned.EXE.resolve():base=item.modBaseAddr;break
                ok=following(snap,c.byref(item))
            if base is None:raise RuntimeError('Owned main image not found')
        finally:owned.close(snap)
        total=0
        def rd(address,size):
            nonlocal total
            if type(size)is not int or not 0<size<=4096 or total+size>65536:raise RuntimeError('Read budget exceeded')
            total+=size;buf=c.create_string_buffer(size);got=c.c_size_t()
            owned.checked(read(handle,address,buf,size,c.byref(got)))
            if got.value!=size:raise RuntimeError('Partial process read')
            return buf.raw
        def at(va):return base+va-0x400000
        def context():
            world=struct.unpack('<Q',rd(at(0x6ee5058),8))[0]
            player=struct.unpack('<Q',rd(world+0x130,8))[0]if world else 0
            if not player or struct.unpack('<Q',rd(player,8))[0]!=at(0x54aee18):raise RuntimeError('Owned MainPlayer guard')
            current_actor=struct.unpack('<Q',rd(player+0x508,8))[0];mid=struct.unpack('<I',rd(at(0x67ef9e4),4))[0]
            if current_actor!=actor or mid!=map_id:raise RuntimeError('Expected owned actor/map changed')
            return dict(world=hex(world),player=hex(player),actor=current_actor,map_id=mid)
        markers=[]
        with path.with_suffix('.hook.jsonl').open('r',encoding='utf8') as stream:
            for line in stream:
                row=json.loads(line);p=row.get('payload',{})
                if p.get('kind')=='raw_capacity_connection_constructed':markers.append(p)
        if len(markers)!=1 or not re.fullmatch('0x[0-9a-f]+',markers[0].get('object','')):raise RuntimeError('Exact owned RawSocket constructor marker required')
        raw_pointer=int(markers[0]['object'],16)
        before=context();state=read_socket_state(rd,base)
        queues=[]
        for index in range(2):
            if index:time.sleep(.25)
            queues.append(dict(epoch=time.time(),state=read_socket_queue_state(rd,base,expected_raw=raw_pointer)))
        after=context()
        if before!=after:raise RuntimeError('Native role/map changed during sample')
        final=owned.load_record(path)
        if final.get('state')!='running' or any(final.get(k)!=record.get(k)for k in('token','owner','game')):raise RuntimeError('Session changed during sample')
        if owned.identity(handle)!={k:target[k]for k in('exe','created')}:raise RuntimeError('Process changed during sample')
        return dict(read_only=True,method='ReadProcessMemory',session=token,game=target,module_base=hex(base),
                    exe_sha256=owned.EXPECTED_EXE,context=before,stable=True,bytes_read=total,state=state,queues=queues)
    finally:owned.close(handle)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True)
    parser.add_argument('--actor',type=int,default=281475032260659);parser.add_argument('--map-id',type=int,default=10011)
    args=parser.parse_args()
    if not re.fullmatch('[0-9a-f]{32}',args.session):raise ValueError('Canonical owned session required')
    out=HERE/'static/travel'/(args.session+'_socket_receive_runtime.json')
    try:result=run(args.session,actor=args.actor,map_id=args.map_id)
    except Exception as error:
        out.with_suffix('.error.json').write_text(json.dumps(dict(read_only=True,error=repr(error)),ensure_ascii=False,indent=2),encoding='utf8')
        raise
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(str(out))

if __name__=='__main__':main()
