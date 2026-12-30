"""小批次运行并保留成功/失败证据、源码SHA和真实角色存档核对。"""
from pathlib import Path
import hashlib,json,sys,time,unittest
CORE=Path(__file__).resolve().parents[3];sys.path.insert(0,str(CORE));OUT=Path(__file__).resolve().parent


def main():
    label=sys.argv[1];names=sys.argv[2:]
    report=OUT/(label+'.json');log=OUT/(label+'.log')
    if report.exists()or log.exists():raise FileExistsError('保留已有测试证据：'+label)
    paths=[*CORE.glob('*.py'),*OUT.glob('*.py')]
    def sources():return{p.relative_to(CORE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    def roles():return{p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in (*CORE.glob('role_inventory_*.mall.json'),CORE/'offline_inventory.mall.json')}
    loader=unittest.TestLoader();tests=loader.loadTestsFromNames(names)
    if loader.errors:
        log.write_text('\n'.join(loader.errors),encoding='utf8')
        report.write_text(json.dumps(dict(tests=0,test_ids=[],successful=False,changed_sources=[],
            loader_errors=loader.errors,scope='测试未加载，未执行技能行为'),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        raise SystemExit(2)
    cases=[]
    def collect(suite):
        for item in suite:
            if isinstance(item,unittest.TestSuite):collect(item)
            else:cases.append(item)
    collect(tests)
    test_ids=[case.id()for case in cases]
    paths.extend(Path(sys.modules[case.__class__.__module__].__file__)for case in cases)
    paths.extend(CORE/name for name in('static/skill_semantics/test_player_combat_session.py','static/test_career_session_integration.py'))
    before=sources();role_before=roles();start=time.perf_counter()
    with log.open('x',encoding='utf8')as stream:
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(tests)
    after=sources();role_after=roles()
    data=dict(tests=result.testsRun,test_ids=test_ids,successful=result.wasSuccessful(),seconds=time.perf_counter()-start,
        failures=[dict(test=t.id(),traceback=e)for t,e in result.failures],errors=[dict(test=t.id(),traceback=e)for t,e in result.errors],
        source_before=before,source_after=after,changed_sources=[p for p in before if before[p]!=after[p]],
        role_before=role_before,role_after=role_after,real_character_unchanged=role_before==role_after,
        client_validated=False,scope='指定纯契约或临时owner/socket/Store测试；具体边界见test_ids和测试源码，非客户端验收')
    report.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:data[k]for k in('tests','successful','seconds','failures','errors','changed_sources','real_character_unchanged')},ensure_ascii=False),flush=True)
    raise SystemExit(0 if result.wasSuccessful()and not data['changed_sources']and role_before==role_after else 1)


if __name__=='__main__':main()
