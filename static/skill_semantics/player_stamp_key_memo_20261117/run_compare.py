"""待主线程通知后运行：顺序启动两个独立进程，保存未覆盖的完整对照。"""
from pathlib import Path
import argparse,json,subprocess,sys

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--label',required=True);args=parser.parse_args()
    if not args.label or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-'for c in args.label):
        raise ValueError('报告标签只接受字母、数字、下划线或连字符')
    names={variant:args.label+'_'+variant for variant in('before','after')}
    target=OUT/(args.label+'_comparison.json')
    for path in(target,*(OUT/(label+suffix)for label in names.values()for suffix in('.json','.log'))):
        if path.exists():raise FileExistsError(path)
    reports={}
    for variant,label in names.items():
        print('BEGIN '+variant,flush=True)
        with (OUT/(label+'.log')).open('x',encoding='utf8')as stream:
            completed=subprocess.run([sys.executable,'-B',str(OUT/'compare.py'),'--variant',variant,'--label',label],
                cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT)
        if completed.returncode:
            print('FAILED '+str(OUT/(label+'.log')),flush=True)
            raise SystemExit(completed.returncode)
        reports[variant]=json.loads((OUT/(label+'.json')).read_text(encoding='utf8'))
        print(json.dumps(dict(variant=variant,samples=reports[variant]['samples']),ensure_ascii=False),flush=True)
    old=reports['before'];new=reports['after']
    stable=old['source_before']==old['source_after']==new['source_before']==new['source_after']
    same_samples=[row['label']for row in old['samples']]==[row['label']for row in new['samples']]
    if not same_samples:raise AssertionError('旧/候选计时阶段不一致')
    counts=all(a['stamp_calls']==b['stamp_calls']and a['request_signature_calls']==b['request_signature_calls']
        for a,b in zip(old['samples'],new['samples']))
    data=dict(outcome_identical=old['outcome']==new['outcome'],source_stable_and_identical=stable,
        stamp_and_request_counts_identical=counts,real_character_unchanged=all(row['real_character_unchanged']for row in reports.values()),
        request_ack_signature_equivalent=all(row['request_ack_signature_equivalent']for row in reports.values()),
        exact_plain_sha256=old['exact_plain_sha256'],client_validated=False,
        samples=[dict(stage=a['label'],before_ms=a['elapsed_ms'],after_ms=b['elapsed_ms'],
            before_stamp_ms=a['stamp_ms'],after_stamp_ms=b['stamp_ms'],
            before_stamp_calls=a['stamp_calls'],after_stamp_calls=b['stamp_calls'],
            before_request_calls=a['request_signature_calls'],after_request_calls=b['request_signature_calls'])
            for a,b in zip(old['samples'],new['samples'])],
        payload_micro={name:row['payload_micro']for name,row in reports.items()},
        source_changes_between_processes=[name for name in sorted(old['source_after'].keys()|new['source_before'].keys())
            if old['source_after'].get(name)!=new['source_before'].get(name)],
        reports={name:label+'.json'for name,label in names.items()},
        scope='每版本一次真实普通和光owner过程；另各4次实际payload交错重算；签名只在同进程同一真实Request/ACK上比字节，跨进程比较完整socket/Store/付款资源/RNG输出，不比较运行时Entry id')
    data['successful']=all(data[key]for key in('outcome_identical','source_stable_and_identical',
        'stamp_and_request_counts_identical','real_character_unchanged','request_ack_signature_equivalent'))
    with target.open('x',encoding='utf8')as stream:stream.write(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({key:data[key]for key in('successful','samples','source_changes_between_processes')},ensure_ascii=False),flush=True)
    raise SystemExit(0 if data['successful']else 1)


if __name__=='__main__':main()
