"""Owned-process RPM only: exact born behavior timelines and optional Buff data."""
from pathlib import Path
import ctypes as c
from ctypes import wintypes as w
import argparse,datetime,hashlib,json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'static/dungeons/intro'))
from birth_visual_reader import read_birth_behaviors,read_birth_buffs
from read_panel_attributes import MODULEENTRY32W
import offline_prototype as owned

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--buffs',action='store_true');args=parser.parse_args()
    source=HERE/'static/combat/all_dungeon_skills_runtime_20261101_024404.json'
    raw=source.read_bytes();skills=json.loads(raw)
    ids=sorted({row['behaviorID'] for row in skills['rows'] if row['behaviorID']>0})
    matches=[]
    for path in owned.session_paths():
        record=owned.load_record(path)
        if record.get('state')!='running' or not record.get('game'):continue
        handle=owned.owned_handle(record['game'])
        if handle:owned.close(handle);matches.append((path,record))
    if len(matches)!=1:raise RuntimeError('Expected one live owned client')
    path,record=matches[0];target=record['game']
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise RuntimeError('Client hash changed')
    snapfn=owned.api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=owned.api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    nextfn=owned.api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    read=owned.api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
    handle=owned.open_process(0x1000|0x10,False,target['pid']);owned.checked(handle)
    try:
        expected={k:target[k] for k in ('exe','created')}
        if owned.identity(handle)!=expected:raise RuntimeError('Process identity changed')
        snap=snapfn(0x8|0x10,target['pid'])
        if snap==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
        try:
            item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));base=None
            while ok:
                if Path(item.szExePath).resolve()==owned.EXE.resolve():base=item.modBaseAddr;break
                ok=nextfn(snap,c.byref(item))
            if base is None:raise RuntimeError('Owned module not found')
        finally:owned.close(snap)
        def rd(address,size):
            if type(size)is not int or not 0<=size<=8000000:raise ValueError('RPM read bound')
            buf=c.create_string_buffer(size);got=c.c_size_t()
            owned.checked(read(handle,address,buf,size,c.byref(got)))
            if got.value!=size:raise RuntimeError('Partial process read')
            return buf.raw
        result=dict(read_only=True,method='ReadProcessMemory',session=path.stem,game=target,module_base=hex(base),
            request_source=dict(path=str(source.relative_to(HERE)),sha256=hashlib.sha256(raw).hexdigest()),
            reader_sha256=hashlib.sha256((HERE/'static/dungeons/intro/birth_visual_reader.py').read_bytes()).hexdigest(),
            behaviors=read_birth_behaviors(rd,base,ids,max_seconds=10))
        if args.buffs:
            request=HERE/'static/dungeons/intro/birth_resource_read_request.json';buffs=json.loads(request.read_bytes())
            result['buffs']=read_birth_buffs(rd,base,buffs['buff_ids'],max_seconds=10)
            result['buff_request_sha256']=hashlib.sha256(request.read_bytes()).hexdigest()
        if owned.identity(handle)!=expected:raise RuntimeError('Owned client changed during capture')
    finally:owned.close(handle)
    dest=HERE/'static/dungeons/intro'/('birth_visuals_runtime_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'.json')
    dest.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(path=str(dest),session=path.stem,behaviors=len(result['behaviors']['rows']),missing=result['behaviors']['missing'],
        buffs=len(result.get('buffs',{}).get('rows',[])),missing_buffs=result.get('buffs',{}).get('missing',[])),ensure_ascii=False))

if __name__=='__main__':main()
