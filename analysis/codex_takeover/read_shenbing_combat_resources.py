"""One-shot owned STATIC God skill/deco/CD resources, bounded read-only RPM.

Only --session. No arbitrary IDs/addresses; no input, injection, native calls,
process writes, resource loading, role selection or saved-game mutation.
"""
from pathlib import Path
import argparse,ctypes as c,hashlib,json,time
from ctypes import wintypes as w
from read_tiger_tail_skill_conditions import validate_session,validate_record,validate_code_guards
from read_panel_attributes import MODULEENTRY32W
from static.shenbing.active_resource_reader import read_active_resources,load_request
from static.shenbing.advanced_effect_reader import read_advanced_decos
from static.combat.skill_cd_binding_reader import read_skill_cd_bindings
import offline_prototype as owned

HERE=Path(__file__).resolve().parent
MAX_BYTES=12*1024*1024
MAX_SECONDS=35
PROOF=HERE/'static/combat/gaibang_skill_lookup_native.json'
SOURCES=(Path(__file__),HERE/'static/shenbing/active_resource_reader.py',
    HERE/'static/shenbing/active_resource_request.json',HERE/'static/shenbing/advanced_effect_reader.py',
    HERE/'static/shenbing/catalog.json',HERE/'static/shenbing/catalog_deco.json',
    HERE/'static/combat/skill_cd_binding_reader.py',PROOF,HERE/'read_tiger_tail_skill_conditions.py')
CD_IDS=(202663011,202663111,202663211,202663311,202664011,2101001)

def hashes():return {str(p.relative_to(HERE)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in SOURCES}

def run(token):
    validate_session(token);load_request();stamps=hashes()
    path=owned.RUNS/(token+'.json');record=owned.load_record(path)
    game=validate_record(record,token,owned.EXE,owned.EXPECTED_EXE)
    def identities():
        if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Exact client digest required')
        for key in ('owner','game'):
            h=owned.owned_handle(record[key])
            if not h:raise ValueError('Owned image/PID/creation changed')
            owned.close(h)
    identities()
    api=owned.api
    rpm=api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
    snapshot=api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    following=api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    handle=owned.open_process(0x1000|0x10,False,game['pid']);owned.checked(handle)
    try:
        if owned.identity(handle)!={k:game[k] for k in ('exe','created')}:raise ValueError('Owned read handle identity changed')
        snap=snapshot(0x8|0x10,game['pid'])
        if not snap or snap==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
        try:
            item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));base=None
            for _ in range(4096):
                if not ok:break
                if Path(item.szExePath).resolve()==owned.EXE.resolve():base=item.modBaseAddr;break
                ok=following(snap,c.byref(item))
            if not base:raise ValueError('Exact owned main module absent')
        finally:owned.close(snap)
        started=time.monotonic();meter=dict(bytes=0,calls=0)
        def rd(address,size):
            if(type(address)is not int or not 0x10000<=address<0x800000000000 or type(size)is not int
                or not 0<=size<=65536 or address+size>=0x800000000000
                or meter['bytes']+size>MAX_BYTES or time.monotonic()-started>MAX_SECONDS):raise ValueError('Static RPM address/12MiB/35sec bound')
            parts=[]
            for offset in range(0,size,4096):
                if time.monotonic()-started>MAX_SECONDS:raise ValueError('Static RPM deadline')
                n=min(4096,size-offset);buf=c.create_string_buffer(n);got=c.c_size_t()
                owned.checked(rpm(handle,address+offset,buf,n,c.byref(got)))
                if got.value!=n:raise ValueError('Partial static RPM')
                meter['bytes']+=n;meter['calls']+=1;parts.append(buf.raw)
            return b''.join(parts)
        proof=json.loads(PROOF.read_bytes());guards=validate_code_guards(rd,base,proof,owned.EXPECTED_EXE)
        active=read_active_resources(rd,base,max_seconds=15)
        advanced=read_advanced_decos(rd,base,max_seconds=10)
        cd=read_skill_cd_bindings(rd,base,CD_IDS)
        validate_code_guards(rd,base,proof,owned.EXPECTED_EXE)
        final=owned.load_record(path);validate_record(final,token,owned.EXE,owned.EXPECTED_EXE)
        if any(record.get(k)!=final.get(k) for k in ('token','owner','game','root','game_sha256')):raise ValueError('Owned session changed')
        identities()
        if hashes()!=stamps:raise ValueError('Source changed during read')
        return dict(schema='owned-shenbing-combat-resources-v1',session=token,game=game,owner=record['owner'],
            module_base=hex(base),exe_sha256=owned.EXPECTED_EXE,sources=stamps,read_only=True,
            native_calls=False,process_writes=False,resource_loading=False,role_store_read=False,
            max_rpm_bytes=MAX_BYTES,max_rpm_seconds=MAX_SECONDS,bytes_read=meter['bytes'],rpm_calls=meter['calls'],
            rpm_elapsed_seconds=time.monotonic()-started,native_code_guards=guards,active=active,advanced=advanced,cooldowns=cd)
    finally:owned.close(handle)

def main():
    p=argparse.ArgumentParser();p.add_argument('--session',required=True)
    p.add_argument('--retry-access-denied',action='store_true');a=p.parse_args();validate_session(a.session)
    out=HERE/'static/shenbing'/(a.session+'_combat_resources.json');error=out.with_suffix('.error.json')
    if a.retry_access_denied:
        prior=json.loads(error.read_bytes())
        access_error=prior.get('error','')
        denied=(access_error.startswith('PermissionError(') and access_error.endswith(', None, 5)'))
        if out.exists() or prior.get('session')!=a.session or prior.get('read_only')is not True or not denied:
            raise ValueError('Retry only the preserved access-denied capture with elevated read permission')
        out=out.with_name(out.stem+'_elevated.json');error=out.with_suffix('.error.json')
    if out.exists() or error.exists():raise FileExistsError('Capture already exists; no overwrite')
    try:result=run(a.session)
    except Exception as exc:
        with error.open('x',encoding='utf-8') as f:json.dump(dict(read_only=True,session=a.session,error=repr(exc)),f)
        raise
    with out.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(out)

if __name__=='__main__':main()
