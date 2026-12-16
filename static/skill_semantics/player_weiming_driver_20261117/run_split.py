"""原关联清单逐模块独立进程复验，避免大型资料及测试类累计驻留。"""
from pathlib import Path
import hashlib,json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[3];OUT=Path(__file__).resolve().parent


def main():
    report=OUT/'associated_split.json'
    if report.exists()or list(OUT.glob('associated_split_*.json')):raise FileExistsError('保留已有分批结果')
    names=json.loads((OUT/'associated.json').read_text(encoding='utf8'))['names']
    def sources():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('*.py')}
    def roles():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
    before=sources();role_before=roles();start=time.perf_counter();results=[];ids=set()
    for index,name in enumerate(names,1):
        label=f'associated_split_{index:02}'
        print(f'{index}/{len(names)} {name}',flush=True)
        with (OUT/(label+'.stdout.log')).open('x',encoding='utf8')as stream:
            result=subprocess.run([sys.executable,'-B','static/skill_semantics/run_player_weiming_driver_20261117.py',
                '--label',label,'--test',name],cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT)
        path=OUT/(label+'.json')
        item=json.loads(path.read_text(encoding='utf8'))if path.exists()else None
        results.append(dict(module=name,returncode=result.returncode,report=path.name,
            tests=item['tests']if item else None,successful=item['successful']if item else False,
            failures=len(item['failures'])if item else None,errors=len(item['errors'])if item else None,
            changed_sources=item['changed_sources']if item else None))
        if item:ids.update(item['test_ids'])
        print(json.dumps(results[-1],ensure_ascii=False),flush=True)
    after=sources();role_after=roles()
    data=dict(results=results,successful=all(r['successful']for r in results),
        tests_run=sum(r['tests']or 0 for r in results),unique_planned_tests=len(ids),test_ids=sorted(ids),
        seconds=time.perf_counter()-start,source_before=before,source_after=after,
        changed_sources=[p for p in before if before[p]!=after.get(p)],role_before=role_before,role_after=role_after,
        real_character_unchanged=role_before==role_after,client_validated=False,
        scope='原associated27模块逐模块独立进程，原历史失败不覆盖；每模块完整来源及临时角色Store/socket验证见对应报告。')
    report.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:data[k]for k in('successful','tests_run','unique_planned_tests','seconds','changed_sources','real_character_unchanged')},ensure_ascii=False),flush=True)
    raise SystemExit(0 if data['successful']else 1)


if __name__=='__main__':main()
