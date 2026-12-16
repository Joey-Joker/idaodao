"""道生同根行复用前后对照；临时Store，保留全部样本和已加载源码指纹。"""
from pathlib import Path
import argparse,ast,hashlib,json,math,statistics,sys
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))

def sources(extra_paths=()):
    paths={Path(__file__).resolve(),*(Path(p).resolve()for p in extra_paths)}
    for module in tuple(sys.modules.values()):
        file=getattr(module,'__file__',None)
        if file:
            p=Path(file).resolve()
            if p.suffix in('.py','.txt')and p.is_relative_to(CORE):paths.add(p)
    return {p.relative_to(CORE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in sorted(paths)}

def row_stamp_from(path,sequence):
    raw=path.read_bytes();tree=ast.parse(raw)
    node=next(item for item in tree.body if isinstance(item,ast.FunctionDef)and item.name=='_row_stamp')
    definition=ast.get_source_segment(raw.decode('utf8'),node)
    namespace=dict(sequence.__dict__)
    exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),namespace)
    function=namespace['_row_stamp']
    return function,dict(container=str(path),container_sha256=hashlib.sha256(raw).hexdigest(),
        function_sha256=hashlib.sha256(definition.encode()).hexdigest())

def result_fingerprint(row):
    return hashlib.sha256(json.dumps(dict(outcome=row['outcome'],after_store_sha256=row['after_store_sha256']),
        sort_keys=True,separators=(',',':')).encode()).hexdigest()

def validate_pair(pair):
    before=pair['before'];current=pair['current']
    if before['outcome']!=current['outcome']:
        raise AssertionError(f"Outcome differs in _row_stamp pair {pair['pair']}")
    if before['after_store_sha256']!=current['after_store_sha256']:
        raise AssertionError(f"Persisted Store differs in _row_stamp pair {pair['pair']}")
    pair['before_result_sha256']=result_fingerprint(before)
    pair['current_result_sha256']=result_fingerprint(current)
    if pair['before_result_sha256']!=pair['current_result_sha256']:
        raise AssertionError(f"Result fingerprint differs in _row_stamp pair {pair['pair']}")
    return pair

def run_paired(sequence,before,current,sample,count,warmups,start_pair=0):
    def run_batch(total):
        pairs=[]
        for index in range(total):
            pair_number=start_pair+index
            order=('before','current')if pair_number%2==0 else('current','before')
            rows={}
            for mode in order:
                sequence._row_stamp=before if mode=='before'else current
                rows[mode]=sample(index)
            pairs.append(validate_pair(dict(pair=pair_number,order=list(order),**rows)))
        return pairs
    try:
        warmup_pairs=run_batch(warmups)
        measured_pairs=run_batch(count)
    finally:
        sequence._row_stamp=current
    return warmup_pairs,measured_pairs

def summary(rows):
    return {key:dict(p50=statistics.median(row[key]for row in rows),
        p95=sorted(row[key]for row in rows)[math.ceil(.95*len(rows))-1])
        for key in('route_ms','poll_ms','hit_ms','total_ms')}

def compare_report(report,path):
    baseline=json.loads(path.read_bytes())
    baseline_samples=baseline['samples']
    report.update(baseline=str(path),baseline_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        baseline_outcomes_equal=all(row['outcome']==baseline_samples[0]['outcome']
            for row in report['samples']))
    prior=baseline.get('median_ms')
    if prior is not None:
        measured=report.get('median_ms')or{field:report['statistics_ms'][field]['p50']for field in report['statistics_ms']}
        report['median_reduction']={field:1-measured[field]/prior[field]for field in measured}
    prior_stats=baseline.get('statistics_ms')
    if prior_stats is not None:
        report['statistics_reduction']={field:1-report['statistics_ms'][field]['p50']/prior_stats[field]['p50']
            for field in report['statistics_ms']}

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--samples',type=int,default=12);parser.add_argument('--warmups',type=int,default=2)
    parser.add_argument('--before',action='store_true');parser.add_argument('--paired',action='store_true')
    parser.add_argument('--compare',type=Path);args=parser.parse_args()
    if args.output.exists():raise FileExistsError(args.output)
    if args.samples<1 or args.warmups<0:parser.error('samples must be positive and warmups must be nonnegative')
    if args.before and args.paired:parser.error('--before and --paired select different measurement modes')
    import native_career_sequence as sequence
    before_path=Path(__file__).with_name('skill_sequence_before_same_row_20261116.txt')
    current_path=Path(sequence.__file__)
    old,old_info=row_stamp_from(before_path,sequence)
    current,current_info=row_stamp_from(current_path,sequence)
    selected=old if args.before else current
    implementation=dict(mode='paired_alternating'if args.paired else'before'if args.before else'current',
        before=dict(path=str(before_path),**old_info),current=dict(path=str(current_path),**current_info))
    sequence._row_stamp=selected
    from static.skill_semantics.measure_skill_latency import sample
    from static.skill_semantics.test_career_driver_parent import DriverParentTests
    DriverParentTests.setUpClass()
    if args.paired:
        warmup_pairs,_=run_paired(sequence,old,current,sample,0,args.warmups)
        before_sources=sources((before_path,current_path))
        _,pairs=run_paired(sequence,old,current,sample,args.samples,0,args.warmups)
        after_sources=sources((before_path,current_path))
        current_samples=[pair['current']for pair in pairs]
        before_samples=[pair['before']for pair in pairs]
        mode_statistics={mode:summary([pair[mode]for pair in pairs])for mode in('before','current')}
        report=dict(command=[sys.executable,*sys.argv],implementation=implementation,
            scope='真实Skills/Entry/DungeonRuntime道生172+首段；临时持久Store；非客户端按键或动画测量',
            concurrent_work='同进程、每样本独立临时Store；配对正反顺序交替，未采集系统后台负载',
            source_before=before_sources,source_after=after_sources,source_stable=before_sources==after_sources,
            warmup_pairs=warmup_pairs,pairs=pairs,samples=current_samples,before_samples=before_samples,
            statistics_ms=mode_statistics,outcomes_consistent=True,paired_result_fingerprints_equal=True,
            measured_samples_per_mode=args.samples,warmups_per_mode=args.warmups)
        report['median_ms']={field:mode_statistics['current'][field]['p50']for field in mode_statistics['current']}
    else:
        warmup=[sample(i)for i in range(args.warmups)]
        before_sources=sources((before_path,current_path))
        rows=[sample(i)for i in range(args.samples)]
        after_sources=sources((before_path,current_path))
        stats=summary(rows)
        report=dict(command=[sys.executable,*sys.argv],implementation=dict(mode=implementation['mode'],
                container=implementation['before']['path']if args.before else implementation['current']['path'],
                container_sha256=implementation['before']['container_sha256']if args.before else implementation['current']['container_sha256'],
                function_sha256=implementation['before']['function_sha256']if args.before else implementation['current']['function_sha256']),
            source_before=before_sources,source_after=after_sources,source_stable=before_sources==after_sources,
            scope='真实Skills/Entry/DungeonRuntime道生172+首段；临时持久Store；非客户端按键或动画测量',
            concurrent_work='未采集系统后台负载；样本串行执行',warmup=warmup,samples=rows,
            statistics_ms=stats,outcomes_consistent=all(row['outcome']==rows[0]['outcome']for row in rows))
        report['median_ms']={field:stats[field]['p50']for field in stats}
    if args.compare:compare_report(report,args.compare)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({key:report[key]for key in('source_stable','statistics_ms','outcomes_consistent',
        'paired_result_fingerprints_equal','baseline_outcomes_equal','median_reduction','statistics_reduction')if key in report},ensure_ascii=False))
    if not report['source_stable']:raise SystemExit('Source changed during same-row measurement')

if __name__=='__main__':main()
