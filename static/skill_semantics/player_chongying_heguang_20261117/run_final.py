"""本轮受影响模块分进程验证，保留每批报告和准确测试ID。"""
from pathlib import Path
import hashlib,json,subprocess,sys,time

ROOT=Path(__file__).resolve().parents[3];OUT=Path(__file__).resolve().parent


def main():
    label=sys.argv[1]
    names=sys.argv[2:]
    report=OUT/(label+'.json')
    if report.exists():raise FileExistsError(report)
    def sources():return{p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('*.py')}
    def roles():return{p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in(*ROOT.glob('role_inventory_*.mall.json'),ROOT/'offline_inventory.mall.json')}
    before=sources();saves=roles();start=time.perf_counter();results=[];ids=set()
    for index,name in enumerate(names,1):
        batch=label+f'_{index:02}'
        print(f'{index}/{len(names)} {name}',flush=True)
        with(OUT/(batch+'.stdout.log')).open('x',encoding='utf8')as stream:
            process=subprocess.run([sys.executable,'-B',str(OUT/'run_checks.py'),batch,name],cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT)
        path=OUT/(batch+'.json')
        item=json.loads(path.read_text(encoding='utf8'))if path.exists()else None
        row=dict(module=name,returncode=process.returncode,report=path.name,successful=bool(item and item['successful']),
            tests=item['tests']if item else 0,changed_sources=item['changed_sources']if item else None)
        results.append(row)
        if item:ids.update(item['test_ids'])
        print(json.dumps(row,ensure_ascii=False),flush=True)
    after=sources();after_saves=roles()
    data=dict(results=results,successful=all(r['successful']and r['returncode']==0 for r in results),
        tests_run=sum(r['tests']for r in results),distinct_tests=len(ids),test_ids=sorted(ids),
        seconds=time.perf_counter()-start,source_before=before,source_after=after,
        changed_sources=[p for p in before if before[p]!=after.get(p)],
        real_character_before=saves,real_character_after=after_saves,real_character_unchanged=saves==after_saves,
        client_validated=False,scope='指定受影响模块逐模块独立进程；保留失败；非全职业或客户端验收')
    with report.open('x',encoding='utf8')as stream:json.dump(data,stream,ensure_ascii=False,indent=2)
    print(json.dumps({k:data[k]for k in('successful','tests_run','distinct_tests','seconds','changed_sources','real_character_unchanged')},ensure_ascii=False),flush=True)
    raise SystemExit(0 if data['successful']and not data['changed_sources']and data['real_character_unchanged']else 1)


if __name__=='__main__':main()
