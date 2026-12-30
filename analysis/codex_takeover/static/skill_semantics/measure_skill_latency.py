"""实际道生 172/首段/临时 Store 耗时；不启动客户端，不读写真实角色存档。"""
from pathlib import Path
import argparse,gc,hashlib,importlib.util,json,pickle,statistics,sys,time

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))

SOURCES=('native_dungeon_damage.py','native_career_phase_sources.py',
    'native_entry_skills.py','native_entry_runtime.py','native_career_primary_batch.py',
    'native_career_driver_parent.py','static/skill_semantics/measure_skill_latency.py')


def digest(value):return hashlib.sha256(pickle.dumps(value,protocol=5)).hexdigest()


def stamps():return {name:hashlib.sha256((CORE/name).read_bytes()).hexdigest()for name in SOURCES}


def sample(number):
    from static.skill_semantics.test_career_driver_parent import DriverParentTests
    case=DriverParentTests('test_daosheng_real_positive_parent_gives_one_append_hit_knockup_and_yang')
    f,r,e=case.ready();commits=[];commit=f.store._commit
    def measured_commit(state):
        started=time.perf_counter_ns()
        result=commit(state)
        commits.append((time.perf_counter_ns()-started)/1e6)
        return result
    f.store._commit=measured_commit
    before=dict(profile_sha256=digest(e.profile),rng_sha256=digest(r.rng.getstate()),
        store_sha256=hashlib.sha256(f.store.path.read_bytes()).hexdigest(),store_path=str(f.store.path))
    # 每轮均回收此前已关闭测试会话；测量期间保留 Python 正常 GC。
    gc.collect()
    try:
        started=time.perf_counter_ns();reply=f.route(18105001,123);route=(time.perf_counter_ns()-started)/1e6
        started=time.perf_counter_ns();raw=f.skills.poll_replies();poll=(time.perf_counter_ns()-started)/1e6
        started=time.perf_counter_ns();reply.extend(r.accepted(raw));hit=(time.perf_counter_ns()-started)/1e6
        hits=[v for name,v in f.events if name=='dungeon_player_hit']
        if not e.last_result['accepted']or len(hits)!=1:raise AssertionError((e.last_result,hits))
        outcome=dict(hp=list(r.boss['hp']),dingli=list(r.boss['dingli']),
            powers={str(i):list(v)for i,v in f.effect.powers.items()},
            cooldowns={str(i):v for i,v in r.cooldowns.items()},rng_sha256=digest(r.rng.getstate()),
            damage=[v['damage']for v in hits],packet_sha256=hashlib.sha256(b''.join(reply)).hexdigest(),
            persisted_hp_matches=f.store.state.travel['instance']['hp'][str(r.boss['actor'])]==list(r.boss['hp']))
        return dict(number=number,route_ms=route,poll_ms=poll,hit_ms=hit,total_ms=route+poll+hit,
            commit_ms=commits,before=before,outcome=outcome,
            after_store_sha256=hashlib.sha256(f.store.path.read_bytes()).hexdigest())
    finally:case.doCleanups()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--samples',type=int,default=8)
    parser.add_argument('--compare',type=Path)
    parser.add_argument('--catalog-source',type=Path,help='隔离进程加载已保存的改前伤害模块，仅用于同条件对照')
    args=parser.parse_args()
    if args.output.exists():raise FileExistsError(args.output)
    if args.catalog_source:
        spec=importlib.util.spec_from_file_location('native_dungeon_damage',args.catalog_source)
        module=importlib.util.module_from_spec(spec)
        sys.modules[spec.name]=module;spec.loader.exec_module(module)
    from static.skill_semantics.test_career_driver_parent import DriverParentTests
    before=stamps();DriverParentTests.setUpClass()
    warmup=[sample(i)for i in range(2)]
    samples=[sample(i)for i in range(args.samples)]
    after=stamps()
    report=dict(command=[sys.executable,*sys.argv],python=sys.version,
        scope='actual Skills/Entry/DungeonRuntime; synthetic typed172 and terrain; temporary durable Store; no client',
        profile=DriverParentTests.profile,source_before=before,source_after=after,source_stable=before==after,
        warmup=warmup,samples=samples,
        median_ms={field:statistics.median(row[field]for row in samples)for field in('route_ms','poll_ms','hit_ms','total_ms')},
        measured_outcomes_consistent=all(row['outcome']==samples[0]['outcome']for row in samples))
    if args.catalog_source:report['catalog_source']=dict(path=str(args.catalog_source),sha256=hashlib.sha256(args.catalog_source.read_bytes()).hexdigest())
    if args.compare:
        baseline=json.loads(args.compare.read_text(encoding='utf8'))
        report.update(baseline=str(args.compare),baseline_sha256=hashlib.sha256(args.compare.read_bytes()).hexdigest(),
            baseline_outcomes_equal=all(row['outcome']==baseline['samples'][0]['outcome']for row in samples),
            median_reduction={field:1-report['median_ms'][field]/baseline['median_ms'][field]for field in report['median_ms']})
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({key:report[key]for key in('source_stable','median_ms','measured_outcomes_consistent','baseline_outcomes_equal','median_reduction')if key in report},ensure_ascii=False))


if __name__=='__main__':main()
