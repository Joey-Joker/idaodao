"""One-shot exact owned10298 Boss1..3 RPM, no game call/write/hook/input.

Only an owned session token and Boss ordinal1..3 are accepted. The NPC RID is
derived from the current private instance and corroborated by Portal/Store.
Process image/creation come from that exact owned record and are rechecked.
Render flags are RAW evidence, not a model-ready assertion.
"""
from pathlib import Path
import argparse,ctypes as c,hashlib,json,math,re,struct,time
from ctypes import wintypes as w
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
PLAYER=281475032260659;MAP=10298
# Logical instance10298 is rendered in the original level_001JH physical map.
# Exact429 DesignerStats points all declare MapID10001; the owned e423 RPM
# independently reported global10001/cache10298. These remain separate guards.
PHYSICAL_MAP=10001
MAP_BINDING_SOURCE=dict(path='static/dungeons/all_sources/all_designer_map10298_77377614.xml',
    sha256='93fb3a0360120bb9cda65bca1809285b33edb0b058a2d2549a60463645670e00',
    root_dir='level_001JH',config_subdir='planes_500498',designer_point_count=429,
    physical_map=PHYSICAL_MAP,logical_map=MAP)
STORE=HERE/f'role_inventory_{PLAYER}.mall.json'

def validate_scope(state,doc,row):
    from native_dungeon_runtime import actor_id
    from travel_state import validate
    if (state.get('actor')!=str(PLAYER) or state.get('map_id')!=MAP or state.get('active')is not True or
        state.get('loading')is not False or state.get('in_instance')is not True or
        not re.fullmatch('[0-9a-f]{32}',str(state.get('scene','')))):
        raise ValueError('Exact owned player/map/scene required')
    if doc.get('schema')!='tianya-offline-purchases' or doc.get('actor_id')!=PLAYER:raise ValueError('Store role identity mismatch')
    progress=doc.get('travel');validate(progress);ctx=progress.get('instance')
    if (progress.get('pending')is not None or not ctx or ctx['map_id']!=MAP or ctx['phase']!='active' or
        state.get('instance')!=str(ctx['id']) or ctx['session']!=state.get('nonce')):raise ValueError('Private instance changed')
    boss_id=row.get('boss_id')
    if type(boss_id)is not int or boss_id not in(1,2,3):raise ValueError('Only original Boss ordinal1..3 is authorized')
    expected=actor_id(ctx['id'],boss_id)
    if ctx['dead']!=[actor_id(ctx['id'],i)for i in range(1,boss_id)]:raise ValueError('Saved preceding Boss progress differs')
    boss=state.get('encounter')
    if type(boss)is not dict or boss.get('boss_id')!=boss_id or boss.get('actor')!=str(expected):raise ValueError('Exact current Boss identity required')
    hp=ctx['hp'].get(str(expected))
    if not hp or hp!=boss.get('hp') or not 0<hp[0]<=hp[1] or hp[1]!=row['max_hp']:raise ValueError('Current Boss is not alive with original maximum HP')
    return dict(actor=PLAYER,boss_actor=expected,boss_id=boss_id,map_id=MAP,scene=state['scene'],instance=ctx['id'],
                nonce=state['nonce'],owner_lease=state['owner_lease'],template_id=row['template_id'],hp=list(hp),dead=list(ctx['dead']))

def read_native(rd,base,scope):
    """Pure bounded dereferencing, caller owns rd budget/process identity."""
    boss_rid=scope['boss_actor']
    if type(boss_rid)is not int or not 0<boss_rid<2**64 or ((boss_rid>>48)&15)!=2:raise ValueError('Derived ordinary NPC RID required')
    at=lambda va:base+va-0x400000
    def u64(p):return struct.unpack('<Q',rd(p,8))[0]
    def u32(p):return struct.unpack('<I',rd(p,4))[0]
    def u8(p):return rd(p,1)[0]
    def f32(p):
        f=struct.unpack('<f',rd(p,4))[0]
        if not math.isfinite(f):raise ValueError('Nonfinite native float')
        return f
    def xyz(p):
        values=list(struct.unpack('<3f',rd(p,12)))
        if any(not math.isfinite(f) or abs(f)>2**31-1 for f in values):raise ValueError('Native XYZ bounds')
        return values
    def lookup(manager,rid,*,bucket_offset=0x98,count_offset=0xA0,key_size=8):
        if not manager:return dict(manager='0x0',object=None,nodes=0)
        table=u64(manager+bucket_offset);count=u32(manager+count_offset)
        if count==0:return dict(manager=hex(manager),table=hex(table),bucket_count=0,object=None,nodes=0,empty=True)
        if not table or not 1<=count<=100000:raise ValueError('Actor/camera hash bounds')
        sentinel=u64(table+count*8);node=u64(table+(rid%count)*8);seen=set();found=None
        while node and node!=sentinel:
            if node in seen:raise ValueError('Actor/camera hash cycle')
            if len(seen)>=128:raise ValueError('Actor/camera hash chain budget')
            seen.add(node);raw=rd(node,24);key=int.from_bytes(raw[:key_size],'little')
            if key==rid:found=struct.unpack_from('<Q',raw,8)[0];break
            node=struct.unpack_from('<Q',raw,16)[0]
        if u64(manager+bucket_offset)!=table or u32(manager+count_offset)!=count:raise ValueError('Hash changed while sampling')
        return dict(manager=hex(manager),table=hex(table),bucket_count=count,nodes=len(seen),object=found)
    def context():
        world=u64(at(0x6EE5058));player=u64(world+0x130) if world else 0
        cache=u64(at(0x67EFA30));native_map=u32(at(0x67EF9E4))
        if not player or u64(player)!=at(0x54AEE18) or u64(player+0x508)!=PLAYER or u8(player+0xE91)!=0:
            raise ValueError('MainPlayer identity/availability guard')
        cache_map=(u32(cache+0x898)^0xA59CF5B6) if cache else None
        if native_map!=PHYSICAL_MAP or cache_map!=MAP:raise ValueError(f'Native map/cache mismatch: global={native_map}, cache={cache_map}, expected_physical={PHYSICAL_MAP}, expected_logical={MAP}')
        return dict(world=world,player=player,cache=cache,native_map=native_map,cache_map=cache_map)
    def roots(view):
        output=[]
        for offset in (0xE28,0x19B8):
            root=u64(view+offset);row=dict(offset=hex(offset),pointer=hex(root),interpretation='unproven_model_root_candidate')
            if root:
                try:
                    row['vtable']=hex(u64(root));begin=u64(root+0xB0);end=u64(root+0xB8)
                    if end<begin or (end-begin)%8 or (end-begin)//8>32:raise ValueError('Model child vector bounds')
                    row['children']=[]
                    for p in range(begin,end,8):
                        child=u64(p);vt=u64(child) if child else 0
                        row['children'].append(dict(pointer=hex(child),vtable=hex(vt),known_type='QSAvatarEffectImpl' if vt==at(0x548CB68) else None))
                except (OSError,RuntimeError,ValueError,struct.error) as error:row['read_error']=str(error)[:256]
            output.append(row)
        return output
    def actor(unit,rid,*,npc=False):
        vt=u64(unit);secondary=u64(unit+0x20);actual=u64(unit+0x508);unavailable=u8(unit+0xE91)
        if actual!=rid or vt!=at(0x54B03C0 if npc else 0x54AEE18):raise ValueError('Actor type/RID guard')
        if npc and secondary!=at(0x54B0B28):raise ValueError('Ordinary NPC secondary vtable guard')
        if u64(secondary+0xB0)!=at(0x1AB6100) or u64(secondary+0xE8)!=at(0x1A8E7D0):raise ValueError('Actor position/RID getter guard')
        result=dict(pointer=hex(unit),vtable=hex(vt),secondary_vtable=hex(secondary),actor=actual,unavailable_e91=unavailable)
        if npc:
            template=u32(unit+0x3798);result['template_id']=template
            if template!=scope['template_id']:raise ValueError('Original NPC template guard')
        if unavailable:raise ValueError('Actor unavailable; no strict physical XYZ claim')
        alternate=u64(unit+0x580);view=alternate or u64(unit+0x578)
        if not view:raise ValueError('Actor physical view absent')
        view_vt=u64(view)
        if u64(view_vt+0x1E8)!=at(0x182D240):raise ValueError('Physical view getter guard')
        physics=u64(view+0x100)
        if not physics:raise ValueError('Physical position object absent')
        result['physical_xyz']=xyz(physics+0x9C)
        detail=dict(pointer=hex(view),selected_offset='0x580' if alternate else '0x578',vtable=hex(view_vt),
                    known_type='QSActorMorphemeImpl' if view_vt==at(0x548B1F8) else None,physics=hex(physics))
        if view_vt==at(0x548B1F8):
            if u64(view_vt+0x4C0)!=at(0x18515B0) or u64(view_vt+0x168)!=at(0x1831120):raise ValueError('Render raw-flag getter guard')
            flags=list(rd(view+0x2C,5));detail.update(raw_flags_2c_30=flags,visibility_aggregate=all(flags),raw_flag_c28=u8(view+0xC28),root_candidates=roots(view))
        result['render_actor']=detail
        if actual!=u64(unit+0x508) or vt!=u64(unit) or unavailable!=u8(unit+0xE91):raise ValueError('Actor changed during sample')
        return result
    def camera():
        manager=u64(at(0x6F73658));settings=u64(at(0x67F0B28));row=dict(manager=hex(manager),settings_global_67f0b28=hex(settings))
        if manager:
            row.update(target_xyz_cache164=xyz(manager+0x164),target_actor170=u64(manager+0x170),active200=u8(manager+0x200))
            target=lookup(manager,scope['target_id'],bucket_offset=0x250,count_offset=0x258,key_size=4)
            row['designer_target']=dict(target_id=scope['target_id'],resolved_actor=target['object'],matches_current_boss=target['object']==boss_rid,hash=target)
        if settings:row['target_z_offset157c']=f32(settings+0x157C)
        return row
    for address,expected in [(0x1AB6100,'488b81e8040000c3cccccccccccccccc'),(0x1A8E7D0,'488bc1488b89600500004885c9750948'),(0x182D240,'488b810001000048059c000000c3cccc')]:
        if rd(at(address),16).hex()!=expected:raise ValueError('Original getter code guard '+hex(address))
    before=context();matches=[];chosen=None
    for offset in (0x78,0x88,0x90,0x98):
        manager=u64(before['world']+offset);match=lookup(manager,boss_rid);match['world_offset']=hex(offset)
        if match['object']:
            if chosen is None:chosen=match['object']
            match['object']=hex(match['object'])
        matches.append(match)
    if chosen is None:raise ValueError('Exact NPC RID absent from original actor hashes')
    player=actor(before['player'],PLAYER);boss=actor(chosen,boss_rid,npc=True);cam=camera()
    after=context()
    if before!=after:raise ValueError('Native role/world/map/cache changed during sample')
    manager=u64(before['world']+int(next(m['world_offset'] for m in matches if m['object']),16))
    if lookup(manager,boss_rid)['object']!=chosen:raise ValueError('NPC hash mapping changed during sample')
    delta=[boss['physical_xyz'][i]-player['physical_xyz'][i] for i in range(3)]
    return dict(native_context={k:hex(v) if k in('world','player','cache') else v for k,v in before.items()},
        actor_hashes=matches,player=player,boss=boss,camera=cam,
        boss_minus_player=delta,distance_horizontal=math.hypot(*delta[:2]),distance_3d=math.sqrt(sum(v*v for v in delta)),
        camera_target_minus_boss=None if 'target_xyz_cache164'not in cam else [cam['target_xyz_cache164'][i]-boss['physical_xyz'][i] for i in range(3)],
        stable_identity=True,map_binding_source=dict(MAP_BINDING_SOURCE),model_ready_asserted=False,
        limits=['C28 is a raw dirty flag,not model readiness.','Root candidates/child vectors are pointer/vtable observations,not a recovered mesh-ready predicate.',
                '274A9E0 may adjust target position before the original157C target-Z addition.'])

def portal_snapshot():
    from open_dungeon_portal import read_owned_portal,check_portal_lease
    url,info=read_owned_portal();return info,check_portal_lease(url,info)

def store_snapshot():
    from native_inventory_store import no_duplicate_keys
    if STORE.resolve().parent!=HERE.resolve():raise ValueError('Store path outside exact local role directory')
    with STORE.open('rb') as stream:raw=stream.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:raise ValueError('Store read bound')
    return json.loads(raw,object_pairs_hook=no_duplicate_keys),hashlib.sha256(raw).hexdigest()

def run(token,boss_id=3):
    import offline_prototype as owned
    from read_panel_attributes import MODULEENTRY32W
    from native_all_dungeon_content import content
    from native_dungeon_presentations import plan
    if type(boss_id)is not int or boss_id not in(1,2,3):raise ValueError('Boss ordinal1..3 required')
    record_path=owned.RUNS/(token+'.json');record=owned.load_record(record_path);game=record.get('game')or{}
    if record.get('state')!='running' or type(game.get('pid'))is not int or not 0<game['pid']<2**32 or type(game.get('created'))is not int or game['created']<=0:
        raise ValueError('Exact running owned PID/creation record required')
    if Path(game.get('exe','')).resolve()!=owned.EXE.resolve() or owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Exact executable/hash guard')
    for field in ('owner','game'):
        h=owned.owned_handle(record[field])
        if not h:raise ValueError('Owned process identity guard')
        owned.close(h)
    info,state=portal_snapshot()
    if info['pid']!=record['owner']['pid']:raise ValueError('Portal owner PID differs from strict session')
    row=next(b for b in content(MAP)['bosses'] if b['boss_id']==boss_id)
    doc,sha_before=store_snapshot();before=validate_scope(state,doc,row);before['target_id']=plan(MAP,boss_id)['target_id']
    api=owned.api;read=api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
    snapshot=api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W));following=api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    handle=owned.open_process(0x1000|0x10,False,game['pid']);owned.checked(handle)
    try:
        if owned.identity(handle)!={k:game[k]for k in('exe','created')}:raise ValueError('Game identity changed')
        snap=snapshot(0x8|0x10,game['pid'])
        if snap==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
        try:
            item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));base=None
            while ok:
                if Path(item.szExePath).resolve()==owned.EXE.resolve():base=item.modBaseAddr;break
                ok=following(snap,c.byref(item))
            if base is None:raise ValueError('Owned main module missing')
        finally:owned.close(snap)
        total=0;deadline=time.monotonic()+3
        def rd(address,size):
            nonlocal total
            if type(address)is not int or not 0x10000<=address<0x800000000000 or type(size)is not int or not 0<size<=4096 or total+size>65536 or time.monotonic()>deadline:
                raise RuntimeError('Bounded RPM read guard')
            total+=size;buffer=c.create_string_buffer(size);got=c.c_size_t()
            owned.checked(read(handle,address,buffer,size,c.byref(got)))
            if got.value!=size:raise RuntimeError('Partial RPM read')
            return buffer.raw
        native=read_native(rd,base,before)
        info_after,state_after=portal_snapshot();doc_after,sha_after=store_snapshot();after=validate_scope(state_after,doc_after,row);after['target_id']=before['target_id']
        if info_after!=info or before!=after:raise ValueError('Portal or saved instance identity changed during sample')
        final=owned.load_record(record_path)
        if final.get('state')!='running' or any(final.get(k)!=record.get(k)for k in('token','owner','game','root')) or owned.identity(handle)!={k:game[k]for k in('exe','created')}:
            raise ValueError('Owned session/process changed during sample')
        return dict(read_only=True,method='ReadProcessMemory',session=token,game=game,module_base=hex(base),exe_sha256=owned.EXPECTED_EXE,
            portal_store_before=before,portal_store_after=after,store_sha256_before=sha_before,store_sha256_after=sha_after,
            bytes_read=total,native=native,stable=True,normal_combat_validation=False,model_render_verified=False)
    finally:owned.close(handle)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);parser.add_argument('--boss',type=int,choices=(1,2,3),default=3);args=parser.parse_args()
    if not re.fullmatch('[0-9a-f]{32}',args.session):raise ValueError('Canonical exact owned session token required')
    out=HERE/'static/dungeons'/(args.session+f'_npc_render_boss{args.boss}_runtime.json')
    try:result=run(args.session,args.boss)
    except Exception as error:
        out.with_suffix('.error.json').write_text(json.dumps(dict(read_only=True,error=repr(error)[:4096]),ensure_ascii=False,indent=2),encoding='utf8');raise
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(str(out))

if __name__=='__main__':main()
