"""Explicit, bounded owned RPM camera watch. No game calls, writes or input.

Start while the fixed role is public. Wait at most60s for one new10298 scene,
then the requested original Boss1..3. Capture only its original camera, up to
8s/50samples/64KiB. The original one-shot reader remains unchanged.
"""
from pathlib import Path
import argparse,ctypes as c,json,math,re,struct,time
from ctypes import wintypes as w
import read_dungeon_npc_render_state as original
HERE=Path(__file__).resolve().parent
MAX_BYTES=65536;MAX_SAMPLES=50;WAIT_SECONDS=60.;INTERVAL=.16


def make_portal_reader(url,info):
    """Read-only loopback state lease; loading is allowed ONLY while waiting.

    Cache the normal page's CSRF/cookie once. Unlike the interactive launcher,
    this reader must observe inactive/loading state during the expected entry.
    It never submits a command. Each response and canonical info are bounded.
    """
    import http.cookiejar,urllib.request
    from urllib.parse import urlsplit
    from open_dungeon_portal import NoRedirect,_unique,INFO
    cookies=http.cookiejar.CookieJar()
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(cookies),NoRedirect())
    origin='http://'+urlsplit(url).netloc
    with opener.open(url,timeout=1)as response:body=response.read(128001)
    match=re.search(rb'const csrf="([0-9a-f]{64})";',body)
    if len(body)>128000 or not match:raise ValueError('Exact portal page/CSRF required')
    def snapshot():
        raw=INFO.read_bytes()
        if len(raw)>8192 or json.loads(raw,object_pairs_hook=_unique)!=info:raise ValueError('Canonical portal owner changed')
        request=urllib.request.Request(origin+'/api/state',data=b'{}',method='POST',headers={
            'Host':urlsplit(url).netloc,'Origin':origin,'Content-Type':'application/json','X-CSRF-Token':match[1].decode('ascii')})
        with opener.open(request,timeout=1)as response:raw=response.read(512001)
        if len(raw)>512000:raise ValueError('Portal state response bound')
        state=json.loads(raw,object_pairs_hook=_unique)
        if any(state.get(k)!=info[k]for k in('owner_lease','nonce','actor')):raise ValueError('Portal role/lease changed')
        return info,state
    return snapshot


def read_camera(rd,base,boss_xyz):
    """Pure, guarded GeSceneModule+10 pointer read; never executes virtual38.

    Proven source:6A8D14 vt5491310,6A8D40 global67EF698;
    vt+38=6B9B00 is mov rax,[rcx+10];ret.6A8D9E creates15047A0 camera,
    whose final primary vtable5457890 is assigned15047FF..1504806.
    """
    at=lambda va:base+va-0x400000
    q=lambda p:struct.unpack('<Q',rd(p,8))[0]
    def f(p,n=1):
        values=list(struct.unpack('<'+'f'*n,rd(p,4*n)))
        if any(not math.isfinite(x) or abs(x)>2**31-1 for x in values):raise ValueError('Camera float bounds')
        return values[0] if n==1 else values
    if rd(at(0x6B9B00),16).hex()!='488b4110c3cccccccccccccccccccccc':raise ValueError('Original camera getter signature')
    module=q(at(0x67EF698))
    if not module or q(module)!=at(0x5491310) or q(at(0x5491310)+0x38)!=at(0x6B9B00):raise ValueError('Original scene-module guard')
    camera=q(module+0x10)
    if not camera or q(camera)!=at(0x5457890):raise ValueError('Original camera object guard')
    settings=q(at(0x67F0B28));manager=q(at(0x6F73658))
    if not settings or not manager:raise ValueError('Camera settings/manager absent')
    active=rd(manager+0x200,1)[0]
    result=dict(module=hex(module),camera=hex(camera),manager=hex(manager),settings=hex(settings),active200=active,
        near_enabled1578=rd(settings+0x1578,1)[0],default_distance15a0=f(settings+0x15A0),
        near490=f(camera+0x490),distance584=f(camera+0x584),pitch_additive48c=f(camera+0x48C),
        yaw74=f(camera+0x74),pitch554=f(camera+0x554),pivot_height574=f(camera+0x574),
        eye_xyz4b8=f(camera+0x4B8,3),adjusted_pivot_xyz4d0=f(camera+0x4D0,3),
        auxiliary_offsets480=f(camera+0x480,3),lookat_offsets1384=f(camera+0x1384,3),
        raw_custom_lookat4a0=rd(camera+0x4A0,1)[0],target_xyz164=f(manager+0x164,3),target_actor170=q(manager+0x170))
    # Detached arithmetic only. Not an asserted original renderer view basis;
    # +48C/custom lookat/collision may alter the effective camera view.
    yaw=result['yaw74'];pitch=result['pitch554']+result['pitch_additive48c']
    forward=[-math.cos(pitch)*math.sin(yaw),-math.cos(pitch)*math.cos(yaw),-math.sin(pitch)]
    delta=[boss_xyz[i]-result['eye_xyz4b8'][i]for i in range(3)]
    dot=sum(delta[i]*forward[i]for i in range(3))
    result['detached_view_hypothesis']=dict(forward=forward,boss_minus_eye=delta,dot=dot,
        boss_behind_if_negative=dot<0,interpretation='Hypothesis only: trigonometric view convention, not sampled renderer matrix.')
    if (q(at(0x67EF698))!=module or q(module+0x10)!=camera or q(at(0x67F0B28))!=settings or q(at(0x6F73658))!=manager):
        raise ValueError('Camera pointer changed during sample')
    return result


def stable_scope(a,b):
    keys=('actor','boss_actor','boss_id','map_id','scene','instance','nonce','owner_lease','template_id','dead','target_id')
    if any(a.get(k)!=b.get(k) for k in keys):raise ValueError('Locked actor/instance/scene/Boss changed')


def wait_scope(state,doc,row,lock=None):
    """Pure public/loading->one private scope gate. No unknown context allowed."""
    from travel_state import validate as validate_travel
    if state.get('actor')!=str(original.PLAYER) or doc.get('schema')!='tianya-offline-purchases' or doc.get('actor_id')!=original.PLAYER:
        raise ValueError('Exact role required while waiting')
    travel=doc.get('travel');validate_travel(travel,source_version=doc['version']);ctx=travel.get('instance')
    if state.get('in_instance') and state.get('active') and state.get('loading')is False:
        if state.get('map_id')!=original.MAP or not ctx or ctx.get('phase')!='active' or ctx.get('map_id')!=original.MAP or ctx.get('session')!=state.get('nonce') or state.get('instance')!=str(ctx['id']) or not re.fullmatch('[0-9a-f]{32}',str(state.get('scene',''))):
            raise ValueError('Unexpected new private context')
        candidate=(ctx['id'],state['scene'],state['nonce'],state.get('owner_lease'))
        if lock is None:lock=candidate
        if candidate!=lock:raise ValueError('New preview instance/scene changed after lock')
        if (state.get('encounter')or{}).get('boss_id')==row['boss_id']:
            return lock,original.validate_scope(state,doc,row)
    elif lock is not None:raise ValueError('Locked preview context exited/loading')
    return lock,None


def native_probe(rd,base,native,scope):
    """Reuse the first exact original reader's pointers; recheck identities.

    Physics getter/body source remains read_native's original guarded path.
    No render-ready claim is made or required.
    """
    at=lambda va:base+va-0x400000
    q=lambda p:struct.unpack('<Q',rd(p,8))[0]
    i=lambda p:struct.unpack('<I',rd(p,4))[0]
    world=int(native['native_context']['world'],16);player=int(native['player']['pointer'],16)
    boss=int(native['boss']['pointer'],16);view=int(native['boss']['render_actor']['pointer'],16)
    physics=int(native['boss']['render_actor']['physics'],16)
    if q(at(0x6EE5058))!=world or q(world+0x130)!=player or q(player)!=at(0x54AEE18) or q(player+0x508)!=original.PLAYER or rd(player+0xE91,1)!=b'\0':
        raise ValueError('MainPlayer pointer/identity changed')
    cache=q(at(0x67EFA30))
    if i(at(0x67EF9E4))!=original.PHYSICAL_MAP or not cache or i(cache+0x898)^0xA59CF5B6!=original.MAP:raise ValueError('Native logical/physical map changed')
    manager=q(at(0x6F73658))
    if manager!=int(native['camera']['manager'],16):raise ValueError('Camera manager changed')
    if rd(manager+0x200,1)==b'\0':
        return dict(camera=dict(active200=0),model_ready_asserted=False)
    if q(boss)!=at(0x54B03C0) or q(boss+0x508)!=scope['boss_actor'] or i(boss+0x3798)!=scope['template_id'] or rd(boss+0xE91,1)!=b'\0':
        raise ValueError('Original NPC identity changed')
    current=q(boss+0x580) or q(boss+0x578)
    if current!=view or q(view+0x100)!=physics:raise ValueError('NPC physical view changed')
    xyz=list(struct.unpack('<3f',rd(physics+0x9C,12)))
    if any(not math.isfinite(x) or abs(x)>2**31-1 for x in xyz):raise ValueError('NPC XYZ bounds')
    camera=read_camera(rd,base,xyz)
    if camera['active200'] and camera['target_actor170']!=scope['boss_actor']:raise ValueError('Active camera target differs from exact Boss')
    return dict(boss_xyz=xyz,camera=camera,model_ready_asserted=False)


def collect(probe,validate,*,seconds=8.,clock=time.monotonic,sleep=time.sleep,wait_deadline=None):
    """Pure scheduling with injected readers/clock; caller enforces read budget."""
    if not 2<=seconds<=8:raise ValueError('Watch duration must be2..8seconds')
    deadline=wait_deadline if wait_deadline is not None else clock()+WAIT_SECONDS
    samples=[];started=None;last_active=None
    while clock()<deadline and len(samples)<MAX_SAMPLES:
        validate();sample=probe();now=clock()
        active=sample['camera']['active200']!=0
        if active or started is not None:
            if started is None:started=now;deadline=started+seconds
            sample=dict(sample,elapsed=now-started,monotonic=now);samples.append(sample)
            if active:last_active=len(samples)-1
            elif last_active is not None:break
        sleep(min(INTERVAL,max(0,deadline-clock())))
    if started is None:raise TimeoutError('No exact original Boss camera active before60s deadline')
    active_indices=[i for i,s in enumerate(samples)if s['camera']['active200']]
    peak=max(active_indices,key=lambda i:samples[i]['camera']['near490'])
    return dict(samples=samples,first_active=active_indices[0],peak_near=peak,last_active=last_active,
                completed_by_camera_off=bool(samples and not samples[-1]['camera']['active200']),
                duration_limit_seconds=seconds,sample_limit=MAX_SAMPLES)


def run(token,boss_id,seconds=8.):
    import offline_prototype as owned
    from read_panel_attributes import MODULEENTRY32W
    from native_all_dungeon_content import content
    from native_dungeon_presentations import plan
    if not re.fullmatch('[0-9a-f]{32}',token) or boss_id not in(1,2,3) or not 2<=seconds<=8:raise ValueError('Explicit exact session/Boss and2..8seconds required')
    record_path=owned.RUNS/(token+'.json');record=owned.load_record(record_path);game=record.get('game')or{}
    if record.get('state')!='running' or type(game.get('pid'))is not int or not 0<game['pid']<2**32 or type(game.get('created'))is not int or game['created']<=0:raise ValueError('Running owned PID/creation required')
    if Path(game.get('exe','')).resolve()!=owned.EXE.resolve() or owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Exact exe/hash required')
    def identity():
        final=owned.load_record(record_path)
        if final.get('state')!='running' or any(final.get(k)!=record.get(k)for k in('token','owner','game','root')):raise ValueError('Owned record changed')
        for field in('owner','game'):
            h=owned.owned_handle(record[field])
            if not h:raise ValueError('Exact owned PID/creation/exe guard')
            owned.close(h)
    from open_dungeon_portal import read_owned_portal
    identity();url,initial_info=read_owned_portal();portal_snapshot=make_portal_reader(url,initial_info);_,initial_state=portal_snapshot()
    if initial_info['pid']!=record['owner']['pid'] or initial_state.get('actor')!=str(original.PLAYER) or initial_state.get('in_instance'):
        raise ValueError('Start from exact role public scene before new preview entry')
    row=next(b for b in content(original.MAP)['bosses']if b['boss_id']==boss_id)
    deadline=time.monotonic()+WAIT_SECONDS;lock=None;scope=None;sha_before=None
    while time.monotonic()<deadline:
        identity();info,state=portal_snapshot();doc,sha=original.store_snapshot()
        if info!=initial_info:raise ValueError('Portal owner changed while waiting')
        lock,scope=wait_scope(state,doc,row,lock)
        if scope is not None:
            scope['target_id']=plan(original.MAP,boss_id)['target_id'];sha_before=sha;break
        time.sleep(.16)
    if scope is None:raise TimeoutError('Exact new private Boss scope not ready within60seconds')
    api=owned.api;read=api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
    snapshot=api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD);first=api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W));following=api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    handle=owned.open_process(0x1000|0x10,False,game['pid']);owned.checked(handle)
    try:
        if owned.identity(handle)!={k:game[k]for k in('exe','created')}:raise ValueError('Owned game changed')
        snap=snapshot(0x8|0x10,game['pid']);owned.checked(bool(snap)and snap!=c.c_void_p(-1).value)
        try:
            item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));base=None;seen=0
            while ok and seen<1024:
                seen+=1
                if Path(item.szExePath).resolve()==owned.EXE.resolve():base=item.modBaseAddr;break
                ok=following(snap,c.byref(item))
            if base is None:raise ValueError('Owned main module missing')
        finally:owned.close(snap)
        total=0
        def rd(address,size):
            nonlocal total
            if type(address)is not int or not 0x10000<=address<0x800000000000 or type(size)is not int or not 0<size<=4096 or total+size>MAX_BYTES or time.monotonic()>deadline+8:
                raise RuntimeError('Bounded camera RPM budget/deadline')
            total+=size;buffer=c.create_string_buffer(size);got=c.c_size_t();owned.checked(read(handle,address,buffer,size,c.byref(got)))
            if got.value!=size:raise RuntimeError('Partial camera RPM read')
            return buffer.raw
        def validate():
            identity();info,state=portal_snapshot();doc,_=original.store_snapshot()
            if info!=initial_info:raise ValueError('Portal ownership changed')
            current=original.validate_scope(state,doc,row);current['target_id']=scope['target_id'];stable_scope(scope,current)
            if owned.identity(handle)!={k:game[k]for k in('exe','created')}:raise ValueError('Exact process changed')
        native=None
        while time.monotonic()<deadline:
            validate()
            try:native=original.read_native(rd,base,scope);break
            except ValueError as error:
                if str(error)not in('Exact NPC RID absent from original actor hashes','Actor physical view absent','Physical position object absent','Actor unavailable; no strict physical XYZ claim'):raise
                time.sleep(.08)
        if native is None:raise TimeoutError('Exact native NPC not available within60seconds')
        captured=collect(lambda:native_probe(rd,base,native,scope),validate,seconds=seconds,wait_deadline=deadline)
        validate();_,sha_after=original.store_snapshot()
        if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Executable hash changed')
        return dict(read_only=True,method='ReadProcessMemory',session=token,game=game,module_base=hex(base),exe_sha256=owned.EXPECTED_EXE,
            scope=scope,bytes_read=total,byte_limit=MAX_BYTES,initial_native=native,store_sha256_before=sha_before,store_sha256_after=sha_after,
            stable=True,model_ready_asserted=False,normal_combat_validation=False,**captured)
    finally:owned.close(handle)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True)
    group=parser.add_mutually_exclusive_group(required=True);group.add_argument('--boss',type=int,choices=(1,2,3))
    for n in(1,2,3):group.add_argument('--boss'+str(n),dest='boss',action='store_const',const=n)
    parser.add_argument('--watch-camera',required=True,action='store_true');parser.add_argument('--seconds',type=float,default=8.)
    args=parser.parse_args()
    if not re.fullmatch('[0-9a-f]{32}',args.session) or not 2<=args.seconds<=8:raise ValueError('Canonical session and2..8seconds required')
    out=HERE/'static/dungeons'/(args.session+f'_npc_camera_boss{args.boss}_watch.json')
    try:result=run(args.session,args.boss,args.seconds)
    except Exception as error:
        out.with_suffix('.error.json').write_text(json.dumps(dict(read_only=True,error=repr(error)[:4096]),ensure_ascii=False,indent=2),encoding='utf8');raise
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(str(out))


if __name__=='__main__':main()
