"""分批验证自身入口，保存每轮源码、角色存档与真实结果。"""
from pathlib import Path
import argparse,hashlib,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT))
OUT=Path(__file__).resolve().parent

def main():
    parser=argparse.ArgumentParser();parser.add_argument('label');parser.add_argument('tests',nargs='+');args=parser.parse_args()
    report=OUT/(args.label+'.json');log=report.with_suffix('.log')
    if report.exists()or log.exists():raise FileExistsError('保留已有验证')
    paths=[*ROOT.glob('*.py'),*OUT.glob('*.py')]
    def sources():return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    def roles():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
    before=sources();role_before=roles();start=time.perf_counter()
    suite=unittest.defaultTestLoader.loadTestsFromNames(args.tests)
    with log.open('x',encoding='utf8')as stream:result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    after=sources();data=dict(tests=result.testsRun,successful=result.wasSuccessful(),seconds=time.perf_counter()-start,
        failures=[dict(test=t.id(),traceback=e)for t,e in result.failures],errors=[dict(test=t.id(),traceback=e)for t,e in result.errors],
        before=before,after=after,changed_sources=[k for k in before if before[k]!=after[k]],
        real_character_unchanged=role_before==roles(),client_validated=False)
    report.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:data[k]for k in('tests','successful','seconds','changed_sources','real_character_unchanged')},ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful()else 1)

if __name__=='__main__':main()
