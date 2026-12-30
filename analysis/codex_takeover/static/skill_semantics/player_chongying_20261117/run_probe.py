"""仅运行冲盈实际入口缺口复现，保留源码、存档和失败日志。"""
from pathlib import Path
import argparse,hashlib,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT))
OUT=Path(__file__).resolve().parent


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--label',default='red_entry');args=parser.parse_args()
    report=OUT/(args.label+'.json');log=report.with_suffix('.log')
    if report.exists()or log.exists():raise FileExistsError('保留原失败证据')
    paths=[*ROOT.glob('*.py'),*OUT.glob('*.py')]
    def sources():return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    def roles():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
    suite=unittest.defaultTestLoader.loadTestsFromName('static.skill_semantics.player_chongying_20261117.test_player_chongying')
    before=sources();role_before=roles();start=time.perf_counter()
    with log.open('x',encoding='utf8')as stream:result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    after=sources();role_after=roles()
    data=dict(tests=result.testsRun,successful=result.wasSuccessful(),seconds=time.perf_counter()-start,
        failures=[dict(test=t.id(),traceback=e)for t,e in result.failures],errors=[dict(test=t.id(),traceback=e)for t,e in result.errors],
        source_before=before,source_after=after,changed_sources=[p for p in before if before[p]!=after[p]],
        role_before=role_before,role_after=role_after,real_character_unchanged=role_before==role_after,
        client_validated=False,scope='实际Coordinator/socket/Store，临时角色与受控时钟/合成地形；不代表客户端验收')
    report.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:data[k]for k in('tests','successful','seconds','changed_sources','real_character_unchanged')},ensure_ascii=False),flush=True)
    raise SystemExit(0 if result.wasSuccessful()else 1)


if __name__=='__main__':main()
