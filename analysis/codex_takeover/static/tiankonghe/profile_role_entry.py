"""在临时存档中测量真实选角初始化，不启动客户端。"""
from pathlib import Path
import cProfile,hashlib,json,pstats,shutil,struct,sys,tempfile,time
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
import native_gameplay as gameplay
from build_create_role_probe import cs,records_from_file
from native_role_protocol import decode_login_response
from career_session import create_career_handlers
from npc_terrain import TerrainBridge

def main():
    output=Path(sys.argv[1])
    actor=int(sys.argv[2])if len(sys.argv)>2 else None
    source_hashes={}
    events=[]
    def emit(kind,**fields):
        events.append(dict(kind=kind,at=time.perf_counter(),**fields))
    records=records_from_file(CORE/'player_speed_candidate.dat')
    login=next(p for mid,d,p in records if mid==0x2e4 and d==1)
    with tempfile.TemporaryDirectory(prefix='tiankonghe-entry-')as temporary:
        root=Path(temporary)
        for filename in ('skills_candidate.187.bin','skills_bar_candidate.343.bin',
                         'static/feature_resources/runtime_20261029_103807/skills.json'):
            target=root/filename;target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(CORE/filename,target)
        if actor is not None:
            for filename in ('offline_roles.json','offline_dungeon_rules.json','offline_identity_rules.json',
                             'offline_world_mob_rules.json',f'role_inventory_{actor}.json',
                             f'role_inventory_{actor}.mall.json',f'role_skillbar_{actor}.json',
                             f'role_skill_slots_{actor}.json',f'role_client_settings_{actor}.bin'):
                source=CORE/filename;raw=source.read_bytes()
                source_hashes[filename]=hashlib.sha256(raw).hexdigest()
                (root/filename).write_bytes(raw)
        with patch.object(gameplay,'HERE',root):
            coordinator=create_career_handlers(CORE/'player_speed_candidate.dat',emit,terrain=TerrainBridge())[0]
            decode_login_response(coordinator.handle_request(0x2e4,login)[0])
            role=coordinator.roles.roles[0]if actor is None else next(r for r in coordinator.roles.roles if r['actor_id']==actor)
            body=struct.pack('>IQ',coordinator.roles.uid,role['actor_id'])+cs(b'')+bytes(8)
            request=struct.pack('>II',28+len(body),0x320)+bytes(16)+struct.pack('>I',0x320)+body
            profiler=cProfile.Profile();start=time.perf_counter();profiler.enable()
            packets=coordinator.handle_request(0x320,request)
            profiler.disable();elapsed=time.perf_counter()-start
            coordinator.close()
    assert all(hashlib.sha256((CORE/name).read_bytes()).hexdigest()==digest for name,digest in source_hashes.items())
    profiler.dump_stats(str(output.with_suffix('.prof')))
    stats=pstats.Stats(profiler)
    rows=[dict(file=k[0],line=k[1],function=k[2],calls=v[1],self_seconds=v[2],cumulative_seconds=v[3])
          for k,v in stats.stats.items()]
    rows.sort(key=lambda r:r['cumulative_seconds'],reverse=True)
    result=dict(elapsed_seconds=elapsed,career=role['career'],level=role['level'],
                packet_ids=[hex(int.from_bytes(p[4:8],'big'))for p in packets],
                events=[dict(kind=e['kind'],seconds=e['at']-start)for e in events if e['at']>=start],
                top=rows[:60],temporary_store=True,client_started=False,source_hashes=source_hashes)
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(elapsed_seconds=elapsed,top=rows[:18]),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
