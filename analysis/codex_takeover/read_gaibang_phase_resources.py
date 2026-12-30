"""One-shot owned public-scene RPM of fixed6 behaviors+11 Gaibang skill tails.

Only --session is accepted. Never switches career, attaches Frida, calls a
game getter/function, sends gameplay packets, writes process memory or saves.
The only files written are this request's bounded static/combat result/error.
"""
from pathlib import Path
import argparse,ctypes as c,hashlib,json,re,struct,time
from ctypes import wintypes as w

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
ACTOR=281475032260659;PUBLIC_MAPS=frozenset((10001,10011))
MAX_BYTES=1024*1024;MAX_SECONDS=10.;CHUNK=4096
STORE=HERE/f'role_inventory_{ACTOR}.mall.json'

def validate_session(token):
    if type(token)is not str or re.fullmatch('[0-9a-f]{32}',token)is None:raise ValueError('Canonical exact owned session token required')
    return token

def validate_record(record,token,exe,exe_hash):
    validate_session(token)
    if (type(record)is not dict or record.get('token')!=token or record.get('state')!='running' or
        record.get('root')!=str(ROOT) or record.get('game_sha256')!=exe_hash):raise ValueError('Exact running owned installation/session required')
    for key in ('owner','game'):
        process=record.get(key)
        if (type(process)is not dict or type(process.get('pid'))is not int or not 0<process['pid']<2**32 or
            type(process.get('created'))is not int or process['created']<=0 or
            type(process.get('exe'))is not str or not Path(process['exe']).is_absolute()):raise ValueError('Exact owned process PID/image/creation required')
    if Path(record['game']['exe']).resolve()!=Path(exe).resolve():raise ValueError('Exact game executable required')
    if record['owner']['pid']==record['game']['pid']:raise ValueError('Owner/game process identity collision')
    return record['game']

def validate_scope(info,state,doc,record):
    from travel_state import validate
    uuid=lambda v:type(v)is str and re.fullmatch('[0-9a-f]{32}',v)is not None
    if (type(info)is not dict or type(state)is not dict or info.get('pid')!=record['owner']['pid'] or
        info.get('actor')!=str(ACTOR) or state.get('actor')!=str(ACTOR) or
        any(info.get(k)!=state.get(k) or not uuid(state.get(k)) for k in ('nonce','owner_lease')) or
        not uuid(state.get('scene')) or state.get('active')is not True or state.get('loading')is not False or
        state.get('in_instance')is not False or state.get('instance','missing')is not None or
        state.get('encounter')is not None or type(state.get('map_id'))is not int or state['map_id']not in PUBLIC_MAPS or
        type(state.get('revision'))is not int or state['revision']<0):raise ValueError('Owned active public10001/10011 role/Portal scope required')
    if type(doc)is not dict or doc.get('schema')!='tianya-offline-purchases' or type(doc.get('actor_id'))is not int or doc['actor_id']!=ACTOR:
        raise ValueError('Exact saved role identity required')
    progress=doc.get('travel');validate(progress)
    if (progress.get('pending')is not None or progress.get('instance','missing')is not None or
        type(progress.get('location'))is not dict or progress['location'].get('map_id')!=state['map_id']):raise ValueError('Saved role is not in the same completed public scene')
    return {k:state[k] for k in ('actor','map_id','scene','nonce','owner_lease','revision')}

class BoundedRead:
    """Budget is actual requested RPM bytes, including all identity guards."""
    def __init__(self,raw_read,*,clock=time.monotonic):
        self.raw_read=raw_read;self.clock=clock;self.started=clock();self.deadline=self.started+MAX_SECONDS
        self.bytes_read=0;self.calls=0;self.last_read_at=self.started
    def __call__(self,address,size):
        if (type(address)is not int or not 0x10000<=address<0x800000000000 or
            type(size)is not int or not 0<=size<=MAX_BYTES or address+size>0x800000000000 or
            self.bytes_read+size>MAX_BYTES or self.clock()>self.deadline):raise ValueError('RPM address/1MiB/10second guard')
        result=[]
        for offset in range(0,size,CHUNK):
            self.last_read_at=self.clock()
            if self.last_read_at>self.deadline:raise ValueError('RPM10second deadline')
            length=min(CHUNK,size-offset);self.bytes_read+=length;self.calls+=1
            raw=self.raw_read(address+offset,length)
            if type(raw)is not bytes or len(raw)!=length:raise ValueError('Partial RPM read')
            self.last_read_at=self.clock()
            if self.last_read_at>self.deadline:raise ValueError('RPM10second deadline')
            result.append(raw)
        return b''.join(result)

def native_context(rd,base,expected_map):
    if expected_map not in PUBLIC_MAPS or type(expected_map)is not int:raise ValueError('Fixed public map required')
    at=lambda va:base+va-0x400000
    u64=lambda p:struct.unpack('<Q',rd(p,8))[0]
    u32=lambda p:struct.unpack('<I',rd(p,4))[0]
    world=u64(at(0x6EE5058));player=u64(world+0x130)if world else 0
    cache=u64(at(0x67EFA30));physical_map=u32(at(0x67EF9E4))
    if (not player or u64(player)!=at(0x54AEE18) or u64(player+0x508)!=ACTOR or rd(player+0xE91,1)!=b'\0'):
        raise ValueError('Owned available MainPlayer identity guard')
    cache_raw=u32(cache+0x898) if cache else None
    decoded=cache_raw^0xA59CF5B6 if cache_raw is not None else None
    # Owned e0 public10001 observation: the native map is10001 while this
    # attribute-cache slot decodes to uint32(-1). It is unavailable metadata,
    # not another mapID. This is permitted only under the caller's strict
    # public Portal/Store/no-instance scope; a valid wrong map still fails.
    sentinel=decoded==0xFFFFFFFF
    if physical_map!=expected_map or decoded not in (expected_map,0xFFFFFFFF):
        raise ValueError(f'Public native map/cache mismatch: physical={physical_map}, cache_decoded={decoded}, expected={expected_map}')
    return dict(world=hex(world),player=hex(player),cache=hex(cache),actor=ACTOR,physical_map=physical_map,
        logical_map=None if sentinel else decoded,cache_raw=cache_raw,cache_decoded=decoded,
        cache_map_status='unavailable_sentinel' if sentinel else 'matched_public_map',
        map_authority='native_global_67ef9e4_and_owned_public_portal_store')

def validate_code_guards(rd,base,proof,exe_hash):
    if (type(proof)is not dict or proof.get('schema')!='original-gaibang-skill-lookup-native-proof' or
        proof.get('read_only')is not True or proof.get('original_exe_sha256')!=exe_hash or
        type(proof.get('guards'))is not list or len(proof['guards'])!=17):raise ValueError('Exact native lookup proof metadata required')
    checked=[]
    for row in proof['guards']:
        if type(row)is not dict or type(row.get('va'))is not str or re.fullmatch('0x[0-9a-f]+',row['va'])is None:
            raise ValueError('Native lookup guard address metadata')
        va=int(row['va'],16);size=row.get('size');raw=row.get('expected_hex')
        if (not 0x400000<=va<0x8000000 or type(size)is not int or not 0<size<=32 or
            type(raw)is not str or re.fullmatch('[0-9a-f]+',raw)is None or len(raw)!=size*2):raise ValueError('Bounded native lookup code guard metadata')
        if rd(base+va-0x400000,size)!=bytes.fromhex(raw):raise ValueError('Original lookup code guard mismatch '+row['va'])
        checked.append(dict(va=row['va'],size=size))
    if sum(row['size']for row in checked)!=108:raise ValueError('Exact native lookup guard108byte scope required')
    return checked

def validate_behavior_guards(rd,base,proof,shared_proof_sha,exe_hash):
    if (type(proof)is not dict or proof.get('schema')!='original-gaibang-behavior-lookup-native-proof' or
        proof.get('read_only')is not True or proof.get('original_exe_sha256')!=exe_hash or
        proof.get('shared_proof_sha256')!=shared_proof_sha or
        type(proof.get('guards'))is not list or len(proof['guards'])!=3):raise ValueError('Exact cached behavior lookup proof required')
    checked=[]
    expected=((0x49f14f0,6),(0x49f1503,5),(0x49f1539,9))
    for row,(va,size)in zip(proof['guards'],expected):
        if type(row)is not dict or row.get('va')!=hex(va) or row.get('size')!=size or type(row.get('expected_hex'))is not str or re.fullmatch('[0-9a-f]{'+str(size*2)+'}',row['expected_hex'])is None:raise ValueError('Exact behavior lookup guard scope')
        if rd(base+va-0x400000,size)!=bytes.fromhex(row['expected_hex']):raise ValueError('Behavior lookup code guard mismatch')
        checked.append(dict(va=hex(va),size=size))
    return checked

def validate_layout_guards(rd,base,proof,exe_hash):
    if (type(proof)is not dict or proof.get('schema')!='original-gaibang-phase-layout-native-proof' or
        proof.get('read_only')is not True or proof.get('original_exe_sha256')!=exe_hash or
        type(proof.get('guards'))is not list or len(proof['guards'])!=4):raise ValueError('Exact phase tail layout proof required')
    checked=[]
    for row,(va,size)in zip(proof['guards'],((0x49eb729,6),(0x49eb750,6),(0x49eba1f,7),(0x49eba73,6))):
        if type(row)is not dict or row.get('va')!=hex(va) or row.get('size')!=size or type(row.get('expected_hex'))is not str or re.fullmatch('[0-9a-f]{'+str(size*2)+'}',row['expected_hex'])is None:raise ValueError('Exact phase tail guard scope')
        if rd(base+va-0x400000,size)!=bytes.fromhex(row['expected_hex']):raise ValueError('Phase tail layout code guard mismatch')
        checked.append(dict(va=hex(va),size=size))
    return checked

def verify_unchanged(before,after,info_before,info_after,record_before,record_after):
    if before!=after or info_before!=info_after:raise ValueError('Portal/Store public identity changed during sampling')
    if record_after.get('state')!='running' or any(record_after.get(k)!=record_before.get(k) for k in ('token','owner','game','root','game_sha256')):
        raise ValueError('Owned session/process record changed during sampling')

def portal_snapshot():
    from open_dungeon_portal import read_owned_portal,check_portal_lease
    url,info=read_owned_portal();return info,check_portal_lease(url,info)

def store_snapshot():
    from native_inventory_store import no_duplicate_keys
    if STORE.resolve().parent!=HERE.resolve():raise ValueError('Exact role Store path guard')
    with STORE.open('rb') as source:raw=source.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:raise ValueError('Bounded role Store size')
    return json.loads(raw,object_pairs_hook=no_duplicate_keys),hashlib.sha256(raw).hexdigest()

def run(token):
    validate_session(token)
    import offline_prototype as owned
    from read_panel_attributes import MODULEENTRY32W
    from static.combat.gaibang_phase_resource_reader import read_gaibang_phases,SKILL_IDS,BEHAVIOR_IDS
    source_path=HERE/'static/combat/gaibang_phase_resource_reader.py';source_sha=hashlib.sha256(source_path.read_bytes()).hexdigest()
    dependency_path=HERE/'static/combat/gaibang_skill_condition_reader.py';dependency_sha=hashlib.sha256(dependency_path.read_bytes()).hexdigest()
    proof_path=HERE/'static/combat/gaibang_skill_lookup_native.json';proof_raw=proof_path.read_bytes()
    if len(proof_raw)>32768:raise ValueError('Native lookup proof metadata bound')
    proof=json.loads(proof_raw);proof_sha=hashlib.sha256(proof_raw).hexdigest()
    behavior_proof_path=HERE/'static/combat/gaibang_behavior_lookup_native.json';behavior_proof_raw=behavior_proof_path.read_bytes()
    if len(behavior_proof_raw)>32768:raise ValueError('Behavior lookup proof metadata bound')
    behavior_proof=json.loads(behavior_proof_raw);behavior_proof_sha=hashlib.sha256(behavior_proof_raw).hexdigest()
    layout_proof_path=HERE/'static/combat/gaibang_phase_layout_native.json';layout_raw=layout_proof_path.read_bytes()
    if len(layout_raw)>32768:raise ValueError('Phase layout proof metadata bound')
    layout_proof=json.loads(layout_raw);layout_sha=hashlib.sha256(layout_raw).hexdigest()
    path=owned.RUNS/(token+'.json');record=owned.load_record(path)
    game=validate_record(record,token,owned.EXE,owned.EXPECTED_EXE)
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Exact executable SHA256 guard')
    def owned_pair():
        for key in ('owner','game'):
            handle=owned.owned_handle(record[key])
            if not handle:raise ValueError('Owned owner/game image/creation changed')
            owned.close(handle)
    owned_pair()
    info,state=portal_snapshot();doc,store_sha=store_snapshot();before=validate_scope(info,state,doc,record)
    api=owned.api;read=api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
    snapshot=api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W));following=api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    handle=owned.open_process(0x1000|0x10,False,game['pid']);owned.checked(handle)
    try:
        identity={k:game[k]for k in ('exe','created')}
        if owned.identity(handle)!=identity:raise ValueError('Read handle game image/creation mismatch')
        snap=snapshot(0x8|0x10,game['pid'])
        if snap==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
        try:
            item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));base=None;count=0
            while ok:
                count+=1
                if count>4096:raise ValueError('Main module enumeration bound')
                if Path(item.szExePath).resolve()==owned.EXE.resolve():base=item.modBaseAddr;break
                ok=following(snap,c.byref(item))
            if type(base)is not int or not base:raise ValueError('Exact owned main module absent')
        finally:owned.close(snap)
        def raw_read(address,length):
            buffer=c.create_string_buffer(length);got=c.c_size_t()
            owned.checked(read(handle,address,buffer,length,c.byref(got)))
            if got.value!=length:raise ValueError('Partial owned process read')
            return buffer.raw
        rd=BoundedRead(raw_read)
        code_guards=validate_code_guards(rd,base,proof,owned.EXPECTED_EXE)
        behavior_code_guards=validate_behavior_guards(rd,base,behavior_proof,proof_sha,owned.EXPECTED_EXE)
        layout_code_guards=validate_layout_guards(rd,base,layout_proof,owned.EXPECTED_EXE)
        native_before=native_context(rd,base,before['map_id'])
        remaining=max(.1,rd.deadline-time.monotonic())
        data=read_gaibang_phases(rd,base,max_seconds=min(MAX_SECONDS,remaining))
        if (data.get('requested_skills')!=list(SKILL_IDS) or data.get('requested_behaviors')!=list(BEHAVIOR_IDS) or
            data.get('read_only')is not True or data.get('stable')is not True or data.get('truncated')is not False):
            raise ValueError('Exact fixed6behavior+11tail stable read-only snapshot required')
        info_after,state_after=portal_snapshot();doc_after,store_sha_after=store_snapshot()
        after=validate_scope(info_after,state_after,doc_after,record);record_after=owned.load_record(path)
        validate_record(record_after,token,owned.EXE,owned.EXPECTED_EXE);verify_unchanged(before,after,info,info_after,record,record_after)
        native_after=native_context(rd,base,before['map_id'])
        if native_before!=native_after:raise ValueError('Native role/world/map/cache changed during sampling')
        owned_pair()
        if owned.identity(handle)!=identity or owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Final executable/process identity changed')
        if hashlib.sha256(source_path.read_bytes()).hexdigest()!=source_sha:raise ValueError('Condition reader source changed during sampling')
        if hashlib.sha256(dependency_path.read_bytes()).hexdigest()!=dependency_sha:raise ValueError('Condition reader dependency changed during sampling')
        if hashlib.sha256(proof_path.read_bytes()).hexdigest()!=proof_sha:raise ValueError('Native lookup proof changed during sampling')
        if hashlib.sha256(behavior_proof_path.read_bytes()).hexdigest()!=behavior_proof_sha:raise ValueError('Behavior lookup proof changed during sampling')
        if hashlib.sha256(layout_proof_path.read_bytes()).hexdigest()!=layout_sha:raise ValueError('Phase layout proof changed during sampling')
        if store_sha!=store_sha_after:raise ValueError('Role Store changed during read-only phase sampling')
        return dict(schema='owned-gaibang13400001-phase-resources-v1',read_only=True,method='ReadProcessMemory',session=token,
            game=game,owner=record['owner'],exe_sha256=owned.EXPECTED_EXE,module_base=hex(base),
            portal_store_before=before,portal_store_after=after,store_sha256_before=store_sha,store_sha256_after=store_sha_after,
            native_before=native_before,native_after=native_after,stable=True,bytes_read=rd.bytes_read,rpm_calls=rd.calls,
            rpm_elapsed_seconds=rd.last_read_at-rd.started,
            max_rpm_bytes=MAX_BYTES,max_rpm_seconds=MAX_SECONDS,reader_sha256=source_sha,
            condition_reader_sha256=dependency_sha,native_lookup_proof_sha256=proof_sha,native_lookup_code_guards=code_guards,
            behavior_lookup_proof_sha256=behavior_proof_sha,behavior_lookup_code_guards=behavior_code_guards,
            layout_proof_sha256=layout_sha,layout_code_guards=layout_code_guards,
            capture_complete=not data.get('missing_behaviors') and not data['conditions'].get('missing') and not data['conditions'].get('expression_errors'),phase_resources=data,
            native_calls=False,process_writes=False,career_switched=False,condition_evaluation=False)
    finally:owned.close(handle)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args(argv)
    validate_session(args.session);out=HERE/'static/combat'/(args.session+'_gaibang_phases.json')
    try:result=run(args.session)
    except Exception as error:
        out.with_suffix('.error.json').write_text(json.dumps(dict(read_only=True,session=args.session,error=repr(error)[:4096]),ensure_ascii=False,indent=2),encoding='utf8');raise
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(str(out))

if __name__=='__main__':main()
