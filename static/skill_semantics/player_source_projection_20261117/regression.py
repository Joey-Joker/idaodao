"""每模块独立Python进程，避免共享大型角色缓存累积；保留每轮独立报告。"""
from pathlib import Path
import json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[3];OUT=Path(__file__).resolve().parent
MODULES=('incoming','receiver','requote_contract','requote_lifetime','transfer','store_concurrency','weiming_driver')

def main():
    target=OUT/'regression.json'
    if target.exists():raise FileExistsError(target)
    start=time.perf_counter();rows=[]
    for name in MODULES:
        label='regression_'+name;report=OUT/(label+'.json')
        if report.exists()or report.with_suffix('.log').exists():raise FileExistsError(report)
        module='static.skill_semantics.test_player_combat_'+name
        print('BEGIN '+module,flush=True)
        result=subprocess.run([sys.executable,'-B',str(OUT/'run.py'),'--label',label,'--test',module],cwd=ROOT)
        data=json.loads(report.read_text(encoding='utf8'))
        rows.append(dict(module=module,report=str(report.relative_to(ROOT)),returncode=result.returncode,
            **{k:data[k]for k in('tests','test_ids','successful','seconds','changed_sources','real_character_unchanged')}))
    ids=sorted({test for row in rows for test in row['test_ids']})
    summary=dict(rows=rows,distinct_tests=len(ids),test_ids=ids,successful=all(row['successful']for row in rows),
        seconds=time.perf_counter()-start,real_character_unchanged=all(row['real_character_unchanged']for row in rows))
    target.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:summary[k]for k in('distinct_tests','successful','seconds','real_character_unchanged')},ensure_ascii=False),flush=True)
    raise SystemExit(0 if summary['successful']else 1)

if __name__=='__main__':main()
