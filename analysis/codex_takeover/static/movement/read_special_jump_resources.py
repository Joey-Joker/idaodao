"""Owned static-definition RPM only. CLI accepts --session, no arbitrary IDs.

Three fixed batches, each <=1MiB/10s, never reads MainPlayer/Portal/Store,
loads resources, sends input, attaches Frida, calls native code or writes game.
Import and tests never open a process. Root coordinates any actual execution.
"""
from pathlib import Path
import argparse,ctypes as c,hashlib,json,sys
from ctypes import wintypes as w
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from read_tiger_tail_skill_conditions import validate_session,validate_record,validate_code_guards,BoundedRead,MAX_BYTES,MAX_SECONDS
from read_learning_skill_resources import verify_record_unchanged
from static.movement.special_jump_resource_reader import read_special_jump_resources,load_request,BATCHES,REQUEST,REQUEST_SHA
PROOF=CORE/'static/combat/gaibang_skill_lookup_native.json'
BUFF_PROOF=CORE/'static/combat/native_buff_category_proof.json'


def source_hashes(request):
    paths=[Path(__file__),REQUEST,PROOF,BUFF_PROOF,CORE/'static/movement/special_jump_resource_reader.py',
        CORE/'read_tiger_tail_skill_conditions.py',CORE/'read_learning_skill_resources.py',
        CORE/'static/learning/resource_reader.py',CORE/'static/combat/tiger_tail_condition_reader.py',
        CORE/'static/combat/entry_buff_condition_reader.py']
    paths.extend(CORE/r['path']for r in request['sources'])
    return {str(p.relative_to(CORE)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}


def capture(rd,base,proof,exe_hash,batch):
    if type(batch)is not str or batch not in BATCHES:raise ValueError('Fixed capture batch required')
    guards=validate_code_guards(rd,base,proof,exe_hash)
    native=json.loads(BUFF_PROOF.read_bytes());g=native['guards'][0]
    if g.get('va')!='0x48c2c00'or g.get('size')!=126:raise ValueError('Original exact Buff lookup proof shape')
    expected=bytes.fromhex(g['bytes'])
    if len(expected)!=126 or hashlib.sha256(expected).hexdigest()!=g['sha256']:raise ValueError('Original Buff proof integrity')
    def check_buff():
        if rd(base+0x48C2C00-0x400000,126)!=expected:raise ValueError('Original Buff lookup code guard changed')
    check_buff();data=read_special_jump_resources(rd,base,batch);check_buff();validate_code_guards(rd,base,proof,exe_hash)
    return dict(conditions=data,native_lookup_code_guards=guards,buff_lookup_code_guard=dict(va=g['va'],size=126))


def run_part(token,batch):
    validate_session(token)
    if type(batch)is not str or batch not in BATCHES:raise ValueError('Fixed special-jump batch required')
    import offline_prototype as owned
    from read_panel_attributes import MODULEENTRY32W
    request=load_request();sources=source_hashes(request);proof_raw=PROOF.read_bytes()
    if len(proof_raw)>32768:raise ValueError('Native lookup proof size bound')
    proof=json.loads(proof_raw);record_path=owned.RUNS/(token+'.json');record=owned.load_record(record_path)
    game=validate_record(record,token,owned.EXE,owned.EXPECTED_EXE)
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Exact executable SHA256 guard')
    def owned_pair():
        for key in('owner','game'):
            h=owned.owned_handle(record[key])
            if not h:raise ValueError('Owned PID/image/creation changed')
            owned.close(h)
    owned_pair();api=owned.api
    read=api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
    snapshot=api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W));following=api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    handle=owned.open_process(0x1000|0x10,False,game['pid']);owned.checked(handle)
    try:
        identity={k:game[k]for k in('exe','created')}
        if owned.identity(handle)!=identity:raise ValueError('Read handle exact process identity mismatch')
        snap=snapshot(0x8|0x10,game['pid'])
        if not snap or snap==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
        try:
            item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));base=None;count=0
            while ok:
                count+=1
                if count>4096:raise ValueError('Main module enumeration bound')
                if Path(item.szExePath).resolve()==owned.EXE.resolve():base=item.modBaseAddr;break
                ok=following(snap,c.byref(item))
            if type(base)is not int or not base:raise ValueError('Exact owned main module absent')
        finally:owned.close(snap)
        def raw_read(address,size):
            buf=c.create_string_buffer(size);got=c.c_size_t();owned.checked(read(handle,address,buf,size,c.byref(got)))
            if got.value!=size:raise ValueError('Partial owned static-resource read')
            return buf.raw
        rd=BoundedRead(raw_read);result=capture(rd,base,proof,owned.EXPECTED_EXE,batch)
        final=owned.load_record(record_path);validate_record(final,token,owned.EXE,owned.EXPECTED_EXE);verify_record_unchanged(record,final);owned_pair()
        if owned.identity(handle)!=identity or owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Final executable/process identity changed')
        if source_hashes(request)!=sources:raise ValueError('Reader or preserved source changed during capture')
        return dict(schema='owned-fixed-special-jump-resource-batch-v1',read_only=True,session=token,batch=batch,
            game=game,owner=record['owner'],module_base=hex(base),exe_sha256=owned.EXPECTED_EXE,sources=sources,
            bytes_read=rd.bytes_read,rpm_calls=rd.calls,rpm_elapsed_seconds=rd.last_read_at-rd.started,
            max_rpm_bytes=MAX_BYTES,max_rpm_seconds=MAX_SECONDS,capture_complete=result['conditions']['fixed_capture_complete'],
            mainplayer_required=False,role_store_read=False,portal_read=False,native_calls=False,process_writes=False,
            resource_loading=False,condition_evaluation=False,**result)
    finally:owned.close(handle)


def output_paths(token,batch):
    validate_session(token)
    if type(batch)is not str or batch not in BATCHES:raise ValueError('Fixed output batch')
    p=CORE/'static/movement'/(token+'_special_jump_'+batch+'.json');return p,p.with_suffix('.error.json')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args(argv)
    paths=[(b,*output_paths(args.session,b))for b in BATCHES]
    if any(p.exists()or e.exists()for _,p,e in paths):raise FileExistsError('Prior session result/error exists; no overwrite or partial retry')
    identity=None;context=None
    for batch,path,error in paths:
        try:
            result=run_part(args.session,batch)
            current={k:result[k]for k in('game','owner','module_base','exe_sha256','sources')}
            if identity is not None and(current!=identity or result['conditions']['context_before']!=context):
                raise ValueError('Owned process/resource context changed across fixed batches')
            identity=current;context=result['conditions']['context_after']
        except Exception as exc:
            with error.open('x',encoding='utf8')as f:json.dump(dict(read_only=True,session=args.session,batch=batch,error=repr(exc)[:4096]),f,ensure_ascii=False,indent=2)
            raise
        with path.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
        print(str(path))


if __name__=='__main__':main()
