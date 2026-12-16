"""单个或小批实际路径验证，保留失败证据及全局源/真实存档核对。"""
from pathlib import Path
import argparse,hashlib,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT))
OUT=Path(__file__).resolve().parent

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--label',required=True);parser.add_argument('--test',action='append');args=parser.parse_args()
    report=OUT/(args.label+'.json');log=report.with_suffix('.log')
    if report.exists()or log.exists():raise FileExistsError('保留已有验证')
    names=args.test or['static.skill_semantics.player_chongying_weiming_20261117.test_chongying_weiming']
    def sources():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('*.py')}
    def roles():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
    before=sources();role_before=roles();start=time.perf_counter()
    suite=unittest.defaultTestLoader.loadTestsFromNames(names)
    with log.open('x',encoding='utf8')as stream:result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    after=sources();role_after=roles();data=dict(names=names,tests=result.testsRun,successful=result.wasSuccessful(),seconds=time.perf_counter()-start,
        failures=[dict(test=t.id(),traceback=e)for t,e in result.failures],errors=[dict(test=t.id(),traceback=e)for t,e in result.errors],
        source_before=before,source_after=after,changed_sources=[p for p in before if before[p]!=after[p]],
        real_character_unchanged=role_before==role_after,role_before=role_before,role_after=role_after,client_validated=False)
    report.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:data[k]for k in('tests','successful','seconds','changed_sources','real_character_unchanged')},ensure_ascii=False),flush=True)
    raise SystemExit(0 if result.wasSuccessful()else 1)

if __name__=='__main__':main()
