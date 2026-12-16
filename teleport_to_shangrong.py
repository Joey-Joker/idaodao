"""One requested same-map relocation beside original Jiuhua vendor Shangrong.

Uses the existing owning server's packet queue, not process attachment or a
save edit. Requires the actual vendor's height from this loaded scene and a
fresh native player sample within the existing 200m NPC visibility radius.
"""
import argparse,json,math,os,time,struct
from pathlib import Path
from open_dungeon_portal import INFO,check_portal_lease
from native_dungeon_packets import build_player_alive
import offline_prototype as owned

HERE=Path(__file__).resolve().parent
ACTOR=281475032260659
MAP=10001
NPC=(226969,273194)
TARGET=(NPC[0]+150,NPC[1]) # Road side; the opposite offset lands on the stall canopy.

def events(path):
    with path.open('rb') as stream:
        stream.seek(max(0,path.stat().st_size-4*1024*1024))
        if stream.tell():stream.readline()
        lines=stream.readlines()
    out=[]
    for line in lines:
        try:out.append(json.loads(line))
        except (ValueError,UnicodeDecodeError):pass
    return out

def snapshot(session,*,near_vendor=True):
    record=owned.load_record(HERE/'offline_sessions'/f'{session}.json')
    if record.get('token')!=session or record.get('state')!='running':raise ValueError('owned session is not running')
    current=json.loads((HERE/'IDENTITY_SHARED_WINDOW_CURRENT.json').read_text(encoding='utf-8'))
    if (current.get('session')!=session or current.get('window_owner')!='identity_qa' or
        current.get('game_pid')!=record['game']['pid'] or current.get('game_created')!=record['game']['created']):
        raise ValueError('shared live-window ownership changed')
    for key in ('owner','game'):
        handle=owned.owned_handle(record[key])
        if not handle:raise ValueError('owned process identity changed')
        owned.close(handle)
    info=json.loads(INFO.read_text(encoding='utf-8'))
    if info.get('pid')!=record['owner']['pid']:raise ValueError('portal owner changed')
    state=check_portal_lease(info['url'],info)
    if (state.get('actor')!=str(ACTOR) or state.get('map_id')!=MAP or
        state.get('active')is not True or state.get('loading')is not False or state.get('instance')is not None):
        raise ValueError('first enter Jiuhua (prefer Yanlai town) with yuan1')
    hook=HERE/'offline_sessions'/f'{session}.hook.jsonl'
    if time.time()-hook.stat().st_mtime>5:raise ValueError('native samples are stale')
    rows=[e.get('payload',{}) for e in events(hook) if e.get('type')=='send']
    rows=[p for p in rows if p.get('scene')==state['scene'] and p.get('actor')==str(ACTOR) and p.get('map_id')==MAP]
    samples=[p for p in rows if p.get('kind')=='npc_player_sample']
    if not samples:raise ValueError('no current native player sample')
    sample=samples[-1]
    if near_vendor and math.dist(sample['position'][:2],NPC)>=20000:raise ValueError('use the Yanlai town point to load the original vendor first')
    ground=None
    for result in rows:
        if result.get('kind')!='npc_height_result':continue
        for p in result.get('points',[]):
            if p.get('key')=='684' and (p.get('x'),p.get('y'))==NPC and p.get('ok')is True:ground=p
    if near_vendor and (ground is None or type(ground.get('physical_z'))not in(int,float) or not math.isfinite(ground['physical_z'])):
        raise ValueError('original vendor terrain height not yet available')
    doc=json.loads((HERE/f'role_inventory_{ACTOR}.mall.json').read_text(encoding='utf-8'))
    if doc.get('actor_id')!=ACTOR:raise ValueError('saved actor mismatch')
    powers=doc['powers'];hp=powers.get('0') if isinstance(powers,dict) else powers[0]
    mp=powers.get('1') if isinstance(powers,dict) else powers[1]
    if hp[0]<=0:raise ValueError('cannot relocate a dead player')
    return state,ground,hp,mp,hook

def scene_position(template):
    """Change only XYZ in this actor's actual same-public-map scene packet."""
    from build_create_role_probe import Reader
    from build_scene_probe import decode_scene
    old=decode_scene(template)
    if old['actor']!=ACTOR or old['map_id']!=MAP or old['instance']!=0:
        raise ValueError('only the actual yuan1 public Jiuhua scene is allowed')
    r=Reader(template);r.take(20);r.number('I');r.number('Q');r.string();r.model();r.number('i')
    r.take(6*4+15*4+4+8+4);r.take(8);count=r.number('i');r.take(count*4)
    xy=r.pos;r.take(16+21);r.string();r.take(13*8+4);r.number('i')
    if r.number('i')!=0:raise ValueError('unsupported scene name history')
    r.string();r.number('i');z=r.pos
    result=bytearray(template)
    # Original public-map transfer uses Z0 and lets the scene loader determine
    # terrain height. Never use an unrelated old-map height for a far jump.
    struct.pack_into('>ii',result,xy,*TARGET);struct.pack_into('>i',result,z,0)
    new=decode_scene(bytes(result))
    if {k:v for k,v in old.items()if k not in('x','y','z')}!={k:v for k,v in new.items()if k not in('x','y','z')}:
        raise ValueError('scene relocation changed unrelated fields')
    changed={i for i,(a,b)in enumerate(zip(template,result))if a!=b}
    if not changed<=set(range(xy,xy+8))|set(range(z,z+4)):raise ValueError('unexpected scene mutation')
    return bytes(result)

def reload_scene(session,*,submit=False):
    state,_,_,_,hook=snapshot(session,near_vendor=False)
    log=HERE/'offline_sessions'/f'{session}.server.jsonl'
    packets=[bytes.fromhex(e['hex'])for e in events(log)if e.get('kind')in('response','scheduled_response')and e.get('mid')==0x3fd and not e.get('truncated')]
    if not packets:raise ValueError('actual session scene packet unavailable')
    packet=scene_position(packets[-1])
    if not submit:return dict(session=session,validated=True,bytes=len(packet),map_id=MAP,target=[*TARGET,0])
    if snapshot(session,near_vendor=False)[0]['scene']!=state['scene']:raise ValueError('scene changed before submission')
    control=HERE/'offline_sessions'/f'{session}.server.control.jsonl'
    with control.open('ab')as stream:
        stream.write(json.dumps(dict(action='send_native',inner_hex=packet.hex()),separators=(',',':')).encode()+b'\n')
        stream.flush();os.fsync(stream.fileno())
    return dict(session=session,submitted=True,map_id=MAP,target=[*TARGET,0],verification='wait for native ground samples')

def relocate(session):
    state,ground,hp,mp,hook=snapshot(session)
    target=(*TARGET,round(ground['physical_z']),0)
    packet=build_player_alive(ACTOR,hp=hp[0],mp=mp[0],position=target)
    # Revalidate live actor/scene just before submitting the single packet.
    if snapshot(session)[0]['scene']!=state['scene']:raise ValueError('scene changed before submission')
    control=HERE/'offline_sessions'/f'{session}.server.control.jsonl'
    with control.open('ab') as stream:
        stream.write(json.dumps(dict(action='send_native',inner_hex=packet.hex()),separators=(',',':')).encode()+b'\n')
        stream.flush();os.fsync(stream.fileno())
    deadline=time.monotonic()+12
    while time.monotonic()<deadline:
        payloads=[e.get('payload',{}) for e in events(hook) if e.get('type')=='send']
        samples=[p for p in payloads if p.get('kind')=='npc_player_sample' and p.get('scene')==state['scene'] and p.get('actor')==str(ACTOR)]
        if samples:
            sample=samples[-1]
            if math.dist(sample['physical_position'],target[:3])<250:
                return dict(session=session,actor=str(ACTOR),map_id=MAP,npc='商蓉',target=list(target),native_sample=sample,verified=True)
        time.sleep(.25)
    raise RuntimeError('packet submitted; native landing not confirmed, do not automatically repeat')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True)
    parser.add_argument('--reload-scene',action='store_true');parser.add_argument('--submit',action='store_true');args=parser.parse_args()
    print(json.dumps(reload_scene(args.session,submit=args.submit)if args.reload_scene else relocate(args.session),ensure_ascii=False))
