"""Fixed49 Buff IDs/17 group memberships: owned supplied-RPM only.

Only --session. Static resources need no selected role, Portal or Store.
No injection, native calls, resource loading, input, process writes or retry.
"""
from pathlib import Path
import argparse,ctypes as c,hashlib,json,time
from ctypes import wintypes as w
from read_tiger_tail_skill_conditions import validate_session,validate_record,validate_code_guards
from static.combat.entry_buff_condition_reader import load_request,read_entry_buffs,MAX_BYTES,MAX_SECONDS
HERE=Path(__file__).resolve().parent
PROOF=HERE/'static/combat/gaibang_skill_lookup_native.json'

class BoundedRead:
    def __init__(self,raw_read,*,clock=time.monotonic):
        self.raw_read=raw_read;self.clock=clock;self.started=clock();self.deadline=self.started+MAX_SECONDS
        self.bytes_read=0;self.calls=0;self.last_read_at=self.started
    def __call__(self,address,size):
        if (type(address)is not int or not 0x10000<=address<0x800000000000 or type(size)is not int or not 0<=size<=MAX_BYTES or
            address+size>0x800000000000 or self.bytes_read+size>MAX_BYTES or self.clock()>self.deadline):raise ValueError('RPM address/4MiB/10second guard')
        result=[]
        for offset in range(0,size,4096):
            self.last_read_at=self.clock()
            if self.last_read_at>self.deadline:raise ValueError('RPM10second deadline')
            length=min(4096,size-offset);self.bytes_read+=length;self.calls+=1
            raw=self.raw_read(address+offset,length)
            if type(raw)is not bytes or len(raw)!=length:raise ValueError('Partial RPM read')
            self.last_read_at=self.clock()
            if self.last_read_at>self.deadline:raise ValueError('RPM10second deadline')
            result.append(raw)
        return b''.join(result)

def source_hashes(request):
    paths=[Path(__file__),HERE/'static/combat/entry_buff_condition_reader.py',
        HERE/'static/combat/career_enhancement_missing_requests.json',PROOF,HERE/'read_tiger_tail_skill_conditions.py',
        HERE/'static/advanced_skills/read_wudu_regeneration.js',HERE/request['source']['path']]
    return {str(p.relative_to(HERE)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}

def verify_record_unchanged(before,after):
    if after.get('state')!='running'or any(after.get(k)!=before.get(k)for k in('token','owner','game','root','game_sha256')):
        raise ValueError('Owned session/process record changed')

def capture(rd,base,proof,exe_hash,request):
    guards=validate_code_guards(rd,base,proof,exe_hash);data=read_entry_buffs(rd,base)
    if (data.get('stable')is not True or data.get('read_only')is not True or data.get('truncated')is not False or
        data.get('membership_complete')is not True or data.get('requested_ids')!=request['exact_buff_ids']or
        data.get('requested_groups')!=request['buff_group_references']):raise ValueError('Complete immutable fixed Buff membership required')
    validate_code_guards(rd,base,proof,exe_hash)
    return dict(conditions=data,native_lookup_code_guards=guards)

def run(token):
    validate_session(token)
    import offline_prototype as owned
    from read_panel_attributes import MODULEENTRY32W
    request=load_request();proof=json.loads(PROOF.read_bytes());sources=source_hashes(request)
    path=owned.RUNS/(token+'.json');record=owned.load_record(path);game=validate_record(record,token,owned.EXE,owned.EXPECTED_EXE)
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Exact executable SHA256 required')
    def owned_pair():
        for key in('owner','game'):
            h=owned.owned_handle(record[key])
            if not h:raise ValueError('Exact owned PID/image/creation changed')
            owned.close(h)
    owned_pair()
    api=owned.api;read=api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
    snapshot=api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W));following=api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    handle=owned.open_process(0x1000|0x10,False,game['pid']);owned.checked(handle)
    try:
        expected={k:game[k]for k in('exe','created')}
        if owned.identity(handle)!=expected:raise ValueError('Read handle exact game identity required')
        snap=snapshot(0x8|0x10,game['pid'])
        if not snap or snap==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
        try:
            item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));base=None;seen=0
            while ok:
                seen+=1
                if seen>4096:raise ValueError('Main module enumeration bound')
                if Path(item.szExePath).resolve()==owned.EXE.resolve():base=item.modBaseAddr;break
                ok=following(snap,c.byref(item))
            if type(base)is not int or not base:raise ValueError('Exact owned main module absent')
        finally:owned.close(snap)
        def raw_read(address,size):
            buffer=c.create_string_buffer(size);got=c.c_size_t();owned.checked(read(handle,address,buffer,size,c.byref(got)))
            if got.value!=size:raise ValueError('Partial owned static-resource read')
            return buffer.raw
        rd=BoundedRead(raw_read);result=capture(rd,base,proof,owned.EXPECTED_EXE,request)
        final=owned.load_record(path);validate_record(final,token,owned.EXE,owned.EXPECTED_EXE);verify_record_unchanged(record,final);owned_pair()
        if owned.identity(handle)!=expected or owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Final executable/process identity changed')
        if source_hashes(request)!=sources:raise ValueError('Buff capture source changed')
        return dict(schema='owned-fixed-entry-buff-conditions-v1',read_only=True,method='ReadProcessMemory',session=token,
            game=game,owner=record['owner'],module_base=hex(base),exe_sha256=owned.EXPECTED_EXE,sources=sources,
            bytes_read=rd.bytes_read,rpm_calls=rd.calls,rpm_elapsed_seconds=rd.last_read_at-rd.started,
            max_rpm_bytes=MAX_BYTES,max_rpm_seconds=MAX_SECONDS,capture_complete=result['conditions']['capture_complete'],
            mainplayer_required=False,role_store_read=False,portal_read=False,native_calls=False,process_writes=False,resource_loading=False,**result)
    finally:owned.close(handle)

def output_paths(token):
    validate_session(token);out=HERE/'static/combat'/(token+'_entry_buff_conditions.json')
    return out,out.with_suffix('.error.json')

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args(argv)
    out,error=output_paths(args.session)
    if out.exists()or error.exists():raise FileExistsError('This session capture already exists; refusing overwrite')
    try:result=run(args.session)
    except Exception as exc:
        with error.open('x',encoding='utf8')as stream:json.dump(dict(read_only=True,session=args.session,error=repr(exc)[:4096]),stream,ensure_ascii=False,indent=2)
        raise
    with out.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(str(out))

if __name__=='__main__':main()
