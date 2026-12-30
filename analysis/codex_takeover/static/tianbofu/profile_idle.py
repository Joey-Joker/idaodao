"""使用临时真实角色存档，测量完整Coordinator的空闲轮询。"""
import cProfile,json,pickle,pstats,select,shutil,socket,sys,time
from pathlib import Path

CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static')]
import test_all_dungeon_session_integration as fixture

base=fixture.AllDungeonSessionIntegrationTests()
try:
    base.setUp();c=base.c
    if '--connected' in sys.argv:
        from unittest.mock import patch
        from career_session import create_career_handlers
        from native_raid_team import Registry
        from fashion_youyu_cast import Casts
        from fashion_youyu_peers import Peers
        from native_player_combat_service import Service
        from native_dungeon_portal import Portal
        from native_local_server import ReplaySession,LocalServer
        from native_facing_fact import POLICY as FACING
        c.close()
        shutil.copyfile(CORE/'offline_world_mob_rules.json',base.f.root/'offline_world_mob_rules.json')
        registry=Registry();casts=Casts(Peers(registry));service=Service(casts)
        with patch('native_dungeon_portal.Portal',side_effect=lambda *a,**kw:Portal(*a,**dict(kw,start_http=False))):
            c=base.c=create_career_handlers(fixture.f.CANDIDATE,lambda *a,**kw:base.events.append((a,kw)),
                terrain=base.terrain,team_registry=registry,youyu_casts=casts,player_combat=service)[0]
        base.addCleanup(c.close)
        server,client=socket.socketpair();client.settimeout(3)
        base.addCleanup(server.close);base.addCleanup(client.close)
        replay=ReplaySession(fixture.f.CANDIDATE,[c],connection=server)
        base.f.login(c)
        def send(packets):
            for packet in packets:
                LocalServer._send_response(None,server,packet,replay)
                if not select.select([client],[],[],.001)[0]:continue
                pending=4+len(packet)
                while pending:pending-=len(client.recv(pending))
    role=next(r for r in json.loads((CORE/'offline_roles.json').read_text('utf8'))['roles']
              if r['actor_id']==281475032260660)
    name='role_inventory_'+str(role['actor_id'])+'.mall.json'
    shutil.copyfile(CORE/name,base.f.root/name)
    c.activate(role,base.f.uid);base.role=c.role
    packets=base.loaded(c.travel.location['map_id'])
    if '--connected' in sys.argv:send(packets)
    print('scene',c.travel.location,flush=True)
    print('profile_bytes',len(pickle.dumps(c.profile,5)),sorted(((k,len(pickle.dumps(v,5)))for k,v in c.profile.items()),key=lambda v:-v[1])[:5],flush=True)
    prof=cProfile.Profile();samples=[]
    for i in range(40):
        if '--connected' in sys.argv:
            loc=c.travel.location
            base.terrain.receive(dict(kind='npc_player_sample',scene=c.npcs.scene,actor=str(role['actor_id']),map_id=loc['map_id'],
                position=[loc['x'],loc['y'],500,0],physical_position=[loc['x'],loc['y'],1000],z_factor=2,placement_sequence=i+1,
                native_facing=dict(policy=FACING,known=True,getter=0x1a91640,component_getter=0x182d6f0,
                    direction_mode=0,vector=[0.,1.],physical_vector=[1.,0.],unit=[0.,1.])))
        else:base.sample(c.travel.location['x'],c.travel.location['y'],c.travel.location['map_id'])
        start=time.perf_counter()
        if '--plain' not in sys.argv:prof.enable()
        packets=c.poll_replies()
        prof.disable()
        if '--connected' in sys.argv:send(packets)
        samples.append((time.perf_counter()-start)*1000)
        print(json.dumps(dict(poll=i,elapsed_ms=round(samples[-1],2),packets=len(packets))),flush=True)
        time.sleep(.02)
    print('mean_ms',sum(samples)/len(samples),flush=True)
    if '--plain' not in sys.argv:
        prof.dump_stats(str(Path(__file__).with_suffix('.pstats')))
        pstats.Stats(prof).strip_dirs().sort_stats('cumulative').print_stats(45)
finally:base.doCleanups()
