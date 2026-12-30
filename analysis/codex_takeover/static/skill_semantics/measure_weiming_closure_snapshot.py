"""微明共享只读闭包快照的交替A/B；复用真实付款/首击临时Store夹具。"""
from pathlib import Path
import ast,gc,hashlib,json,math,statistics,sys,time
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))


def main():
    import native_career_driver_parent as driver
    import native_career_cast_bridge as bridge
    import native_career_sequence as sequence
    from static.skill_semantics.measure_weiming_closure_latency import sample,sources
    from static.skill_semantics.test_career_driver_parent import DriverParentTests
    output=Path(sys.argv[1]);count=int(sys.argv[2])if len(sys.argv)>2 else 8
    if output.exists():raise FileExistsError(output)
    saved=Path(__file__).with_name('weiming_remaining_before_closure_snapshot_20261121.txt')
    raw=saved.read_text(encoding='utf8');namespace=dict(driver.__dict__)
    exec(compile(ast.parse(raw),str(saved),'exec'),namespace)
    implementations={'before':namespace['_remaining'],'after':driver._remaining}
    DriverParentTests.setUpClass()
    case=DriverParentTests('test_weiming_only_completes_remaining_original_segments')
    f,r,e=case.ready();f.route(18103001,123);paid=driver._service(e).paid
    try:
        cast=paid.source.cast;seq=paid.plan['_career_sequence']
        signatures=(cast.payload_sha256,seq.payload_sha256)
        rng=r.rng.getstate();profile=bridge._hash(e.profile)
        direct=[]
        for ordinal in(0,1):
            expected=implementations['before'](paid,ordinal);actual=implementations['after'](paid,ordinal)
            assert expected==actual
            for pair in range(4):
                gc.collect();was_enabled=gc.isenabled();gc.disable()
                try:
                    for mode in(('before','after')if pair%2==0 else('after','before')):
                        start=time.perf_counter_ns();result=implementations[mode](paid,ordinal)
                        elapsed=(time.perf_counter_ns()-start)/1e6
                        direct.append(dict(mode=mode,ordinal=ordinal,pair=pair,ms=elapsed))
                        assert result==expected
                finally:
                    if was_enabled:gc.enable()
        assert signatures==(cast.payload_sha256,seq.payload_sha256)
        assert cast.payload_sha256==bridge._payload(cast)and seq.payload_sha256==sequence._payload(seq)
        assert rng==r.rng.getstate()and profile==bridge._hash(e.profile)
    finally:case.doCleanups()

    def run(mode,number):
        spans=[];records=[];recorded=[];remaining=implementations[mode];record=driver.record_paid
        def timed_remaining(paid,ordinal):
            start=time.perf_counter_ns();result=remaining(paid,ordinal)
            spans.append(dict(ordinal=ordinal,ms=(time.perf_counter_ns()-start)/1e6));return result
        def timed_record(*args):
            cast=args[0].cast;sequence_payload=args[1].get('_career_sequence')
            signatures_before=(cast.payload_sha256,sequence_payload.payload_sha256)
            start=time.perf_counter_ns();result=record(*args)
            records.append((time.perf_counter_ns()-start)/1e6)
            recorded.append((cast,sequence_payload,signatures_before));return result
        with patch.object(driver,'_remaining',side_effect=timed_remaining),patch.object(driver,'record_paid',side_effect=timed_record):
            result=sample(number)
        signatures=[dict(cast=cast.payload_sha256,cast_valid=cast.payload_sha256==bridge._payload(cast),
            sequence=seq.payload_sha256,sequence_valid=seq.payload_sha256==sequence._payload(seq),
            unchanged=signature==(cast.payload_sha256,seq.payload_sha256))for cast,seq,signature in recorded]
        result.update(mode=mode,remaining=spans,record_paid_ms=records,signatures=signatures)
        return result

    warmup=[run(mode,-1)for mode in('before','after')];before=sources();rows=[]
    for pair in range(count):
        for mode in(('before','after')if pair%2==0 else('after','before')):rows.append(run(mode,pair))
    after=sources()
    def summary(mode):
        selected=[r for r in rows if r['mode']==mode]
        fields={key:[r[key]for r in selected]for key in('route_ms','poll_ms','hit_ms','total_ms')}
        fields['record_paid_ms']=[r['record_paid_ms'][0]for r in selected]
        for ordinal in(0,1):fields['remaining_'+str(ordinal)+'_ms']=[next(s['ms']for s in r['remaining']if s['ordinal']==ordinal)for r in selected]
        return {key:dict(p50=statistics.median(values),p95=sorted(values)[math.ceil(.95*len(values))-1])for key,values in fields.items()}
    stats={mode:summary(mode)for mode in implementations}
    changes={key:dict(before=before.get(key),after=after.get(key))for key in before.keys()|after.keys()if before.get(key)!=after.get(key)}
    normalize=lambda outcome:{k:v for k,v in outcome.items()if k!='remaining_specs_sha256'}
    baseline=normalize(rows[0]['outcome']);outcomes=all(normalize(row['outcome'])==baseline for row in rows)
    signatures_equal=all(all(s['cast_valid']and s['sequence_valid']and s['unchanged']for s in row['signatures'])for row in rows)
    report=dict(scope='实际Skills/Entry/DungeonRuntime微明付款和首击；临时持久Store；非客户端按键/动画测量',
        change='闭包遍历阶段复用本次调用的只读捕获行；逐段阶段继续独立deepcopy，每次调用仍重新捕获当前行',
        command=[sys.executable,*sys.argv],python=sys.version,pairs=count,order='交替before/after与after/before；单进程串行',
        baseline_function_sha256=hashlib.sha256(raw.encode()).hexdigest(),
        source_stable=not changes,changed_loaded_sources=changes,
        signatures_valid_and_unchanged=signatures_equal,direct_specs_equal=True,full_outcomes_equal=outcomes,
        comparison_note='直接Coefficient规格相等；pickle规格指纹因缓存前后对象别名布局不同，不用于语义结果比较',
        direct_control=dict(scope='同一个已付款夹具；每对采样前收集GC，计时内暂停GC；非完整生产路径',samples=direct,
            medians_ms={str(ordinal):{mode:statistics.median(s['ms']for s in direct if s['ordinal']==ordinal and s['mode']==mode)for mode in implementations}for ordinal in(0,1)}),
        tail_note='少量样本的p95等于或接近样本最大值，不能据此估计稳定尾延迟；完整路径保留正常GC。',
        statistics_ms=stats,reduction_p50={key:1-stats['after'][key]['p50']/stats['before'][key]['p50']for key in stats['before']},
        samples=[{k:v for k,v in row.items()if k not in('outcome','before')}for row in rows],outcome=baseline)
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:report[k]for k in('source_stable','changed_loaded_sources','signatures_valid_and_unchanged','direct_specs_equal','full_outcomes_equal','statistics_ms','reduction_p50')},ensure_ascii=False))


if __name__=='__main__':main()
