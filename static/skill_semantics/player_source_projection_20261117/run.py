"""同锁来源投影的小批验证；保留每轮结果、实际测试ID与全部源核对。"""
from pathlib import Path
import argparse,hashlib,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT))
OUT=Path(__file__).resolve().parent

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--label',required=True);parser.add_argument('--test',action='append',required=True);args=parser.parse_args()
    report=OUT/(args.label+'.json');log=report.with_suffix('.log')
    if report.exists()or log.exists():raise FileExistsError('保留已有验证')
    def sources():return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in (*ROOT.glob('*.py'),*OUT.glob('*.py'))}
    def roles():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
    before=sources();role_before=roles();start=time.perf_counter();loader=unittest.TestLoader();cases={}
    def collect(suite):
        for case in suite:
            if isinstance(case,unittest.TestSuite):collect(case)
            else:cases[case.id()]=case
    collect(loader.loadTestsFromNames(args.test))
    if loader.errors:raise ValueError('\n'.join(loader.errors))
    class Progress(unittest.TextTestResult):
        def stopTest(self,test):
            super().stopTest(test)
            print(f'{self.testsRun}/{len(cases)} {test.id()} failures={len(self.failures)} errors={len(self.errors)}',flush=True)
    with log.open('x',encoding='utf8')as stream:result=unittest.TextTestRunner(stream=stream,verbosity=2,resultclass=Progress).run(unittest.TestSuite(cases.values()))
    after=sources();role_after=roles();data=dict(names=args.test,test_ids=list(cases),tests=result.testsRun,successful=result.wasSuccessful(),seconds=time.perf_counter()-start,
        failures=[dict(test=t.id(),traceback=e)for t,e in result.failures],errors=[dict(test=t.id(),traceback=e)for t,e in result.errors],
        source_before=before,source_after=after,changed_sources=[p for p in before if before[p]!=after.get(p)],
        real_character_unchanged=role_before==role_after,role_before=role_before,role_after=role_after,client_validated=False)
    report.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:data[k]for k in('tests','successful','seconds','changed_sources','real_character_unchanged')},ensure_ascii=False),flush=True)
    raise SystemExit(0 if result.wasSuccessful()else 1)

if __name__=='__main__':main()
