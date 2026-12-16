"""One-shot original identity resources, ReadProcessMemory only.

No injection, hooks, native target calls, writes, UI actions or start/stop.
The exact owned session, creation time, executable hash and selected RID are
checked before and after reading. Parent reviews/runs this script separately.
"""
import argparse,ctypes as c,datetime,hashlib,json,struct
from ctypes import wintypes as w
from pathlib import Path


def main():
    import offline_prototype as owned
    from read_panel_attributes import MODULEENTRY32W
    from static.identity.skill_effect_reader import read_identity_skills
    parser=argparse.ArgumentParser()
    parser.add_argument('--session')
    parser.add_argument('--all-expressions',action='store_true')
    args=parser.parse_args()
    if args.session and (len(args.session)!=32 or any(x not in '0123456789abcdef' for x in args.session)):raise RuntimeError('session identifier')
    matches=[]
    for path in owned.RUNS.glob('*.json'):
        if len(path.stem)!=32 or any(x not in '0123456789abcdef' for x in path.stem):continue
        if args.session and path.stem!=args.session:continue
        record=owned.load_record(path)
        if record.get('state')!='running' or not record.get('game'):continue
        check=owned.owned_handle(record['game'])
        if check:owned.close(check);matches.append((path,record))
    if len(matches)!=1:raise RuntimeError('Expected exactly one live owned offline game')
    path,record=matches[0];target=record['game']
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise RuntimeError('Client build changed')
    request=owned.HERE/'static/identity/passive_skill_request.json';raw=request.read_bytes()
    wanted=json.loads(raw)['skill_ids']
    api=owned.api
    snapshot=api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    following=api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    read=api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
    handle=owned.open_process(0x1000|0x10,False,target['pid']);owned.checked(handle)
    expected={k:target[k] for k in ('exe','created')}
    def same_process():
        if owned.identity(handle)!=expected:raise RuntimeError('Owned process identity changed')
    def rd(address,size):
        buffer=c.create_string_buffer(size);count=c.c_size_t()
        owned.checked(read(handle,address,buffer,size,c.byref(count)))
        if count.value!=size:raise RuntimeError('Partial process read')
        return buffer.raw
    try:
        same_process();snap=snapshot(0x8|0x10,target['pid'])
        if snap==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
        try:
            module=MODULEENTRY32W();module.dwSize=c.sizeof(module);ok=first(snap,c.byref(module));base=None
            while ok:
                if Path(module.szExePath).resolve()==owned.EXE.resolve():base=module.modBaseAddr;break
                ok=following(snap,c.byref(module))
            if base is None:raise RuntimeError('Owned main module not found')
        finally:owned.close(snap)
        at=lambda va:base+va-0x400000
        cache=struct.unpack('<Q',rd(at(0x67efa30),8))[0]
        if not cache:raise RuntimeError('Owned self cache unavailable')
        def actor():
            hi,lo=struct.unpack('<II',rd(cache+0x10,8))
            return ((hi^0xa59cf5b6)<<32)|(lo^0xa59cf5b6)
        selected=[]
        with path.with_suffix('.server.jsonl').open(encoding='utf-8') as logs:
            for line in logs:
                if not line.endswith('\n'):continue
                event=json.loads(line)
                if event.get('kind')=='local_role_selected':selected.append(event)
        owner=actor()
        if not selected or selected[-1]['actor']!=owner:raise RuntimeError('Self RID differs from selected owned role')
        data=read_identity_skills(rd,base,wanted,full_ids=wanted if args.all_expressions else (927101,))
        same_process()
        if actor()!=owner or struct.unpack('<Q',rd(at(0x67efa30),8))[0]!=cache:raise RuntimeError('Owned role changed during snapshot')
        out={'read_only':True,'method':'ReadProcessMemory','session':path.stem,'game':target,
             'module_base':hex(base),'exe_sha256':owned.EXPECTED_EXE,'actor':owner,
             'request_sha256':hashlib.sha256(raw).hexdigest(),'snapshot':data}
    finally:owned.close(handle)
    dest=owned.HERE/'static/identity'/('skill_resources_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'.json')
    dest.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'path':str(dest),'session':path.stem,'rows':len(data['rows']),
          'missing':data['missing'],'expression_errors':data['expression_errors']},ensure_ascii=False))


if __name__=='__main__':main()
