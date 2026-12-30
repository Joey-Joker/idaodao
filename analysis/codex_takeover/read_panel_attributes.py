"""One-shot ReadProcessMemory only for the exact owned offline client.

No injection, hooks, native client calls, writes, UI actions or start/stop.
"""
import ctypes as c
from ctypes import wintypes as w
import datetime,json,struct,sys
from pathlib import Path
import offline_prototype as owned

class MODULEENTRY32W(c.Structure):
    _fields_=[('dwSize',w.DWORD),('th32ModuleID',w.DWORD),('th32ProcessID',w.DWORD),
      ('GlblcntUsage',w.DWORD),('ProccntUsage',w.DWORD),('modBaseAddr',c.c_void_p),
      ('modBaseSize',w.DWORD),('hModule',w.HMODULE),('szModule',w.WCHAR*256),('szExePath',w.WCHAR*260)]

def main():
    matches=[]
    for path in owned.RUNS.glob('*.json'):
        # Scene/instance sidecars share this folder but are not owned-session
        # identity records. Strict identity validation still runs below.
        if len(path.stem)!=32 or any(x not in '0123456789abcdef' for x in path.stem):continue
        record=owned.load_record(path)
        if record.get('state')!='running' or not record.get('game'):continue
        handle=owned.owned_handle(record['game'])
        if handle:owned.close(handle);matches.append((path,record))
    if len(matches)!=1:raise RuntimeError('Expected exactly one live owned offline game')
    path,record=matches[0]
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise RuntimeError('Client build changed')
    target=record['game']
    snapshot=owned.api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=owned.api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    next_module=owned.api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    read=owned.api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
    handle=owned.open_process(0x1000|0x10,False,target['pid'])
    owned.checked(handle)
    try:
        if owned.identity(handle)!={k:target[k] for k in ('exe','created')}:raise RuntimeError('Process identity changed')
        snap=snapshot(0x8|0x10,target['pid'])
        if snap==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
        try:
            item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));base=None
            while ok:
                if Path(item.szExePath).resolve()==owned.EXE.resolve():base=item.modBaseAddr;break
                ok=next_module(snap,c.byref(item))
            if base is None:raise RuntimeError('Owned main module not found')
        finally:owned.close(snap)
        def rd(address,size):
            buffer=c.create_string_buffer(size);count=c.c_size_t()
            owned.checked(read(handle,address,buffer,size,c.byref(count)))
            if count.value!=size:raise RuntimeError('Partial process read')
            return buffer.raw
        def at(va):return base+va-0x400000
        if '--map-config' in sys.argv:
            from static.dungeons.map_config_reader import read_map_config
            out=dict(read_only=True,method='ReadProcessMemory',session=path.stem,game=target,
                module_base=hex(base),map_config=read_map_config(rd,base))
            dest=owned.HERE/'static/dungeons'/('map_config_runtime_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'.json')
            dest.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
            print(str(dest));return
        constants={name:dict(va=hex(va),hex=(raw:=rd(at(va),4)).hex(),value=struct.unpack('<f',raw)[0])
          for name,va in [('display_divisor',0x582fa88),('tooltip_multiplier',0x582e504),('epsilon',0x582e364),
                         ('resist_fraction_divisor',0x582fd98),('resist_percent_multiplier',0x582fc24)]}
        pointer=struct.unpack('<Q',rd(at(0x67efa30),8))[0]
        if not pointer:raise RuntimeError('Open the self character panel before reading its cache')
        hi,lo=struct.unpack('<II',rd(pointer+0x10,8));actor=((hi^0xa59cf5b6)<<32)|(lo^0xa59cf5b6)
        selected=[]
        for line in path.with_suffix('.server.jsonl').read_text(encoding='utf-8').splitlines(keepends=True):
            if line.endswith('\n'):
                row=json.loads(line)
                if row.get('kind')=='local_role_selected':selected.append(row)
        if not selected or selected[-1]['actor']!=actor:raise RuntimeError('Self cache RID differs from selected owned role')
        def records(address,count):
            raw=rd(address,count*13)
            return [dict(type=t,basic=b,merged=m,transformable=x) for t,b,m,x in struct.iter_unpack('<Biii',raw)]
        out=dict(read_only=True,method='ReadProcessMemory',session=path.stem,game=target,
          module_base=hex(base),actor=actor,constants=constants,
          primary=records(pointer+0x8e0,8),fight=records(pointer+0x948,169))
        if '--top-rating' in sys.argv:
            from static.combat.top_rating_reader import read_top_rating
            out['top_rating']=read_top_rating(rd,base,pointer)
    finally:owned.close(handle)
    dest=owned.HERE/'static/panel_attributes'/('runtime_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'.json')
    dest.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(path=str(dest),session=out['session'],actor=actor,constants=constants,
      targets={str(i):out['fight'][i] for i in range(37,43)},
      **({'top_rating':out['top_rating']} if 'top_rating' in out else {})),ensure_ascii=False))

if __name__=='__main__':
    try:main()
    except Exception as error:
        if '--map-config' in sys.argv:
            (owned.HERE/'static/dungeons/map_config_error.json').write_text(json.dumps(dict(error=repr(error)),ensure_ascii=False),encoding='utf-8')
        raise
