"""微明真实172/首段的同条件耗时与输出对照，仅使用临时角色Store。"""
from pathlib import Path
import argparse,gc,hashlib,importlib.machinery,importlib.util,json,math,pickle,statistics,sys,time
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))

def digest(value):return hashlib.sha256(pickle.dumps(value,protocol=5)).hexdigest()

def sources():
    paths={Path(__file__).resolve()}
    for module in list(sys.modules.values()):
        path=getattr(module,'__file__',None)
        if path and Path(path).suffix in('.py','.txt') and Path(path).resolve().is_relative_to(CORE):paths.add(Path(path).resolve())
    return {p.relative_to(CORE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in sorted(paths)}

def sample(number):
    from static.skill_semantics.test_career_driver_parent import DriverParentTests
    import native_career_sequence as sequence
    import native_career_driver_parent as driver
    case=DriverParentTests('test_weiming_only_completes_remaining_original_segments')
    f,r,e=case.ready();calls=[];commits=[];closure=sequence._closure;commit=f.store._commit
    def measured_closure(*args):
        started=time.perf_counter_ns();result=closure(*args)
        calls.append((time.perf_counter_ns()-started)/1e6);return result
    def measured_commit(state):
        started=time.perf_counter_ns();result=commit(state)
        commits.append((time.perf_counter_ns()-started)/1e6);return result
    f.store._commit=measured_commit
    before=dict(profile_sha256=digest(e.profile),rng_sha256=digest(r.rng.getstate()),store_path=str(f.store.path))
    # 回收上一轮已关闭会话；测量期间保留正常GC。
    gc.collect()
    try:
        with patch.object(sequence,'_closure',side_effect=measured_closure):
            started=time.perf_counter_ns();reply=f.route(18103001,123);route=(time.perf_counter_ns()-started)/1e6
            started=time.perf_counter_ns();raw=f.skills.poll_replies();poll=(time.perf_counter_ns()-started)/1e6
            started=time.perf_counter_ns();reply.extend(r.accepted(raw));hit=(time.perf_counter_ns()-started)/1e6
        hits=[v for name,v in f.events if name=='dungeon_player_hit'];window=driver._service(e).window
        if not e.last_result['accepted']or len(hits)!=1 or window.ordinal!=1:raise AssertionError((e.last_result,hits,window))
        outcome=dict(hp=list(r.boss['hp']),dingli=list(r.boss['dingli']),
            powers={str(i):list(v)for i,v in f.effect.powers.items()},cooldowns={str(i):v for i,v in r.cooldowns.items()},
            rng_sha256=digest(r.rng.getstate()),damage=[v['damage']for v in hits],
            packet_sha256=hashlib.sha256(b''.join(reply)).hexdigest(),
            remaining_specs_sha256=digest(window.specs),remaining_leaves=[s.leaf for s in window.specs],window_until=window.until,
            persisted_hp=f.store.state.travel['instance']['hp'][str(r.boss['actor'])],
            persisted_powers={str(i):list(v)for i,v in f.store.state.powers.items()})
        return dict(number=number,route_ms=route,poll_ms=poll,hit_ms=hit,total_ms=route+poll+hit,
            closure_calls=len(calls),closure_ms=sum(calls),closure_samples_ms=calls,commit_ms=commits,before=before,outcome=outcome)
    finally:case.doCleanups()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path);parser.add_argument('--samples',type=int,default=12)
    parser.add_argument('--compare',type=Path)
    parser.add_argument('--original-sources',action='store_true',help='在隔离进程加载保存的改前两个模块')
    args=parser.parse_args()
    if args.output.exists():raise FileExistsError(args.output)
    if args.original_sources:
        for name,filename in [('native_career_sequence','skill_sequence_before_closure_20261116.txt'),('native_career_driver_parent','skill_driver_before_closure_20261116.txt')]:
            path=Path(__file__).with_name(filename)
            loader=importlib.machinery.SourceFileLoader(name,str(path));spec=importlib.util.spec_from_loader(name,loader)
            module=importlib.util.module_from_spec(spec);sys.modules[name]=module;loader.exec_module(module)
    from static.skill_semantics.test_career_driver_parent import DriverParentTests
    DriverParentTests.setUpClass();warmup=[sample(i)for i in range(2)];before=sources()
    samples=[sample(i)for i in range(args.samples)];after=sources()
    fields=('route_ms','poll_ms','hit_ms','total_ms','closure_ms')
    stats={key:dict(p50=statistics.median(row[key]for row in samples),p95=sorted(row[key]for row in samples)[math.ceil(.95*len(samples))-1])for key in fields}
    report=dict(command=[sys.executable,*sys.argv],python=sys.version,
        scope='实际Skills/Entry/DungeonRuntime; typed172与已验证地形fixture;临时持久Store;非客户端按键/动画测量',
        source_before=before,source_after=after,source_stable=before==after,warmup=warmup,samples=samples,statistics_ms=stats,
        measured_outcomes_consistent=all(row['outcome']==samples[0]['outcome']for row in samples))
    if args.compare:
        baseline=json.loads(args.compare.read_text(encoding='utf8'))
        report.update(baseline=str(args.compare),baseline_sha256=hashlib.sha256(args.compare.read_bytes()).hexdigest(),
            baseline_outcomes_equal=all(row['outcome']==baseline['samples'][0]['outcome']for row in samples),
            reduction={key:{q:1-stats[key][q]/baseline['statistics_ms'][key][q]for q in('p50','p95')}for key in fields})
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({key:report[key]for key in('source_stable','statistics_ms','measured_outcomes_consistent','baseline_outcomes_equal','reduction')if key in report},ensure_ascii=False))

if __name__=='__main__':main()
