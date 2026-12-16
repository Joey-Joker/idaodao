"""热身后的真实道生输入/轮询/命中CPU采样；仅使用临时Store。"""
from pathlib import Path
import argparse,cProfile,gc,hashlib,json,pstats,statistics,sys,time

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.skill_semantics import measure_skill_latency as latency
from static.skill_semantics.test_career_driver_parent import DriverParentTests


def sources():
    paths={Path(__file__).resolve(),Path(latency.__file__).resolve()}
    for module in tuple(sys.modules.values()):
        file=getattr(module,'__file__',None)
        if file:
            path=Path(file).resolve()
            if path.suffix=='.py'and path.is_relative_to(CORE):paths.add(path)
    return {str(path.relative_to(CORE)).replace('\\','/'):hashlib.sha256(path.read_bytes()).hexdigest()for path in sorted(paths)}


def function_name(key):
    path,line,name=key
    if path.startswith(str(CORE)):path=str(Path(path).relative_to(CORE)).replace('\\','/')
    return f'{path}:{line}:{name}'


def stats_data(profiler):
    stats=pstats.Stats(profiler);rows=[]
    for key,(primitive,calls,own,total,callers)in stats.stats.items():
        rows.append(dict(function=function_name(key),primitive_calls=primitive,calls=calls,self_ms=own*1000,cumulative_ms=total*1000))
    interesting=('profile_fingerprint','deepcopy','_deepcopy_dict','_deepcopy_list','_commit','_save','dumps','loads','iterencode','encode','_fingerprint','_blob')
    details=[]
    for key,(primitive,calls,own,total,callers)in stats.stats.items():
        if key[2]not in interesting:continue
        rows_callers=[]
        for caller,counts in callers.items():
            cc,nc,tt,ct=counts
            rows_callers.append(dict(function=function_name(caller),primitive_calls=cc,calls=nc,self_ms=tt*1000,cumulative_ms=ct*1000))
        details.append(dict(function=function_name(key),calls=calls,self_ms=own*1000,cumulative_ms=total*1000,
            callers=sorted(rows_callers,key=lambda row:row['cumulative_ms'],reverse=True)[:20]))
    return dict(total_calls=stats.total_calls,primitive_calls=stats.prim_calls,total_ms=stats.total_tt*1000,
        cumulative=sorted(rows,key=lambda row:row['cumulative_ms'],reverse=True)[:40],
        self_time=sorted(rows,key=lambda row:row['self_ms'],reverse=True)[:35],details=details)


def profile_sample(number,folder):
    case=DriverParentTests('test_daosheng_real_positive_parent_gives_one_append_hit_knockup_and_yang')
    f,r,e=case.ready();gc.collect();phases={};reply=[];raw=[]
    try:
        for name in ('route','poll','hit'):
            profiler=cProfile.Profile();start=time.perf_counter_ns();profiler.enable()
            try:
                if name=='route':reply=f.route(18105001,123)
                elif name=='poll':raw=f.skills.poll_replies()
                else:reply.extend(r.accepted(raw))
            finally:profiler.disable()
            elapsed=(time.perf_counter_ns()-start)/1e6
            path=folder/f'sample_{number}_{name}.pstats';profiler.dump_stats(path)
            phases[name]=dict(wall_ms=elapsed,pstats=str(path),**stats_data(profiler))
        hits=[v for name,v in f.events if name=='dungeon_player_hit']
        if not e.last_result['accepted']or len(hits)!=1:raise AssertionError((e.last_result,hits))
        return dict(number=number,temporary_store=str(f.store.path),phases=phases,
            outcome=dict(damage=[v['damage']for v in hits],hp=list(r.boss['hp']),
                rng_sha256=latency.digest(r.rng.getstate()),packet_sha256=hashlib.sha256(b''.join(reply)).hexdigest(),
                persisted_hp_matches=f.store.state.travel['instance']['hp'][str(r.boss['actor'])]==list(r.boss['hp'])))
    finally:case.doCleanups()


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output-dir',required=True,type=Path)
    args=parser.parse_args();args.output_dir.mkdir(parents=True,exist_ok=False)
    DriverParentTests.setUpClass();warmup=[latency.sample(i)for i in range(2)];before=sources()
    baseline=[latency.sample(i)for i in range(5)]
    profiled=[profile_sample(i,args.output_dir)for i in range(3)];after=sources()
    changes=[path for path,sha in before.items()if after.get(path)!=sha]
    report=dict(command=[sys.executable,*sys.argv],python=sys.version,
        scope='真实Skills/Entry/DungeonRuntime的道生172/首段；合成请求与地形、临时持久Store；未启动客户端。cProfile自身开销不等于正常延迟。',
        warmup=warmup,baseline=baseline,profiled=profiled,source_before=before,source_after=after,
        changed_sources=changes,newly_loaded_sources=[p for p in after if p not in before],
        baseline_summary={field:dict(min=min(row[field]for row in baseline),median=statistics.median(row[field]for row in baseline),max=max(row[field]for row in baseline))for field in ('route_ms','poll_ms','hit_ms','total_ms')},
        baseline_outcomes_consistent=all(row['outcome']==baseline[0]['outcome']for row in baseline),
        profiled_outcomes_consistent=all(row['outcome']==profiled[0]['outcome']for row in profiled))
    (args.output_dir/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:report[k]for k in ('baseline_summary','changed_sources','newly_loaded_sources','baseline_outcomes_consistent','profiled_outcomes_consistent')},ensure_ascii=False))


if __name__=='__main__':main()
