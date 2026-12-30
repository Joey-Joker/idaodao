"""One-shot owned-process RPM only. No attach/injection, hooks or native calls.

Explicit standalone command; does not autorun on import. Parent owns running
the probe while the exact offline client resources are loaded.
"""
from pathlib import Path
import ctypes as c
from ctypes import wintypes as w
import argparse,datetime,hashlib,json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from read_panel_attributes import MODULEENTRY32W
import offline_prototype as owned
from dungeon_skill_reader import read_dungeon_skills
from build_dungeon_skill_catalog import requested_bosses


def main():
    parser=argparse.ArgumentParser()
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument('--skill-cd-bindings',action='store_true')
    modes.add_argument('--all-dungeons',action='store_true')
    parser.add_argument('--max-ms',type=int,default=2000)
    parser.add_argument('--request',type=Path)
    args=parser.parse_args()
    if not 100<=args.max_ms<=20000:parser.error('--max-ms must be 100..20000')
    if args.request and not args.all_dungeons:parser.error('--request requires --all-dungeons')
    matches=[]
    for path in owned.RUNS.glob('*.json'):
        if len(path.stem)!=32 or any(v not in '0123456789abcdef' for v in path.stem):continue
        record=owned.load_record(path)
        if record.get('state')!='running' or not record.get('game'):continue
        handle=owned.owned_handle(record['game'])
        if handle:owned.close(handle);matches.append((path,record))
    if len(matches)!=1:raise RuntimeError('Expected one live owned offline client')
    path,record=matches[0];target=record['game']
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise RuntimeError('Client hash changed')
    snapfn=owned.api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=owned.api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    nextfn=owned.api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    read=owned.api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
    handle=owned.open_process(0x1000|0x10,False,target['pid']);owned.checked(handle)
    try:
        if owned.identity(handle)!={k:target[k] for k in ('exe','created')}:raise RuntimeError('Process identity changed')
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
            if type(size) is not int or not 0<=size<=8000000:raise ValueError('RPM read bound')
            buf=c.create_string_buffer(size);got=c.c_size_t()
            owned.checked(read(handle,address,buf,size,c.byref(got)))
            if got.value!=size:raise RuntimeError('Partial process read')
            return buf.raw
        bosses,requested=requested_bosses()
        cd_mode=args.skill_cd_bindings;request_meta=None
        if cd_mode:
            from skill_cd_binding_reader import read_skill_cd_bindings
            profiles=json.loads((owned.HERE/'static/careers/career_runtime_profiles.json').read_text(encoding='utf8'))['profiles']
            requested=sorted({sid for profile in profiles.values()
                for sid in [*profile.get('skills',[]),*profile.get('main_slots',[]),
                            *map(int,profile.get('branches',{}).keys()),*profile.get('branches',{}).values(),
                            *(row['id'] for row in profile.get('resources',{}).get('rows',[]))]})
            snapshot=read_skill_cd_bindings(rd,base,requested)
        elif args.all_dungeons:
            request_path=(args.request or HERE/'all_skill_requests.json').resolve();request_raw=request_path.read_bytes();request=json.loads(request_raw)
            if request.get('schema')!='all-original-dungeon-skill-requests' or request.get('version')!=1 or request.get('read_only') is not True:raise ValueError('unsupported all-dungeon skill requests')
            inventory=HERE.parent/request['source']['path']
            if hashlib.sha256(inventory.read_bytes()).hexdigest()!=request['source']['sha256']:raise ValueError('all-dungeon inventory source changed')
            requested=request['skill_ids']
            request_meta=dict(path=request_path.name,sha256=hashlib.sha256(request_raw).hexdigest(),max_ms=args.max_ms)
            snapshot=read_dungeon_skills(rd,base,requested,max_requested=4096,retain_raw=True,max_seconds=args.max_ms/1000)
        else:
            snapshot=read_dungeon_skills(rd,base,requested)
        out={'read_only':True,'method':'ReadProcessMemory','session':path.stem,
             'game':target,'module_base':hex(base),'rows':snapshot.pop('rows'),
             'snapshot_meta':snapshot,'boss_count':None if args.all_dungeons else len(bosses),
             'requests':request_meta,'reader_sha256':hashlib.sha256((HERE/'dungeon_skill_reader.py').read_bytes()).hexdigest()}
    finally:owned.close(handle)
    prefix='skill_cd_bindings_runtime_' if cd_mode else 'all_dungeon_skills_runtime_' if args.all_dungeons else 'dungeon_npc_skills_runtime_'
    dest=HERE/(prefix+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'.json')
    dest.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    dest.with_suffix('.sha256.json').write_text(json.dumps(dict(path=dest.name,length=dest.stat().st_size,sha256=hashlib.sha256(dest.read_bytes()).hexdigest()),indent=2),encoding='utf8')
    print(json.dumps({'path':str(dest),'rows':len(out['rows']),'missing':snapshot['missing'],
        'truncated':snapshot['truncated'],'session':path.stem},ensure_ascii=False))


if __name__=='__main__':main()
