"""Typed public skill routes with a fixed real identity snapshot, temporary Store only."""
from pathlib import Path
import argparse,copy,cProfile,hashlib,io,json,pstats,statistics,sys,time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'static/combat'),str(ROOT/'static/mall')]
from static.combat.test_entry_world import WorldEntryTests
from static.world_mobs.test_world_mob_runtime import request

def run(snapshot,output):
    raw=Path(snapshot).read_bytes();saved=json.loads(raw)
    real_paths=list(ROOT.glob('role_inventory_*.mall.json'))
    originals={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in real_paths}
    WorldEntryTests.setUpClass();measurements=[];profiles=[]
    for skill in (17100001,):
        for index in range(6):
            case=WorldEntryTests();case.setUp()
            try:
                case.c.npcs.scene='4'*32;case.f.spawn()
                seeded=copy.deepcopy(case.f.store.state);seeded.identity=copy.deepcopy(saved['identity'])
                case.f.store._commit(seeded)
                case.c.profile['_description_semantics_enabled']=True
                case.skills.entry_skills.update_profile(case.c.profile)
                target=case.f.target();packet=request(skill,10+index,target)
                profiler=cProfile.Profile()if index==5 else None
                if profiler:profiler.enable()
                start=time.perf_counter();pre=case.w.preflight(0x172,packet)
                assert pre is None,'Public benchmark preflight rejected'
                out=case.w.accepted(case.skills.handle_request(0x172,packet)or[])
                acknowledged=time.perf_counter()
                assert case.skills.entry_skills.last_result['accepted'],case.skills.entry_skills.last_result
                case.f.clock.now+=.02
                out+=case.w.accepted(case.skills.poll_replies())
                for _ in range(8):
                    if any(k=='career_world_entry_phase_committed'and v['root']==skill for k,v in case.events):break
                    for key,scene,points in case.f.terrain.calls:
                        case.f.terrain.results[key]=dict(scene=scene,points=[dict(**p,ok=True,wire_z=500,physical_z=1000,z_factor=2)for p in points])
                    case.f.clock.now+=.02;out+=case.w.poll_replies()
                end=time.perf_counter()
                if profiler:profiler.disable()
                assert any(k=='career_world_entry_phase_committed'and v['root']==skill and v['reason']is None for k,v in case.events),case.events[-4:]
                if 0<index<5:measurements.append(dict(skill=skill,request_ms=(acknowledged-start)*1000,first_phase_cpu_ms=(end-acknowledged)*1000,total_cpu_ms=(end-start)*1000))
                if profiler:
                    stream=io.StringIO();pstats.Stats(profiler,stream=stream).strip_dirs().sort_stats('cumulative').print_stats(28)
                    profiles.append(dict(skill=skill,text=stream.getvalue()))
            finally:case.doCleanups()
    assert originals=={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in real_paths},'Real save changed during isolated benchmark'
    result=dict(schema='temporary-public-skill-response-real-identity-v1',snapshot=str(Path(snapshot).resolve()),snapshot_sha256=hashlib.sha256(raw).hexdigest(),
        scope='Original130-level public Skills/World runtime fixture,description enabled,fixed actual150-role identity only;no current game/native input',
        identity_recipes=sum(len(v['recipes'])for v in saved['identity']['craft']['skills'].values()),real_roles_unchanged=originals,measurements=measurements,profiles=profiles,
        medians={str(s):{k:statistics.median(r[k]for r in measurements if r['skill']==s)for k in ('request_ms','first_phase_cpu_ms','total_cpu_ms')}for s in (17100001,)})
    Path(output).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(result['medians']))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('snapshot');parser.add_argument('output');args=parser.parse_args();run(args.snapshot,args.output)
