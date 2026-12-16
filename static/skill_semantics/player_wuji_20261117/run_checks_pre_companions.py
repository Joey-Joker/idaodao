"""临时隔离未完成的伙伴功能；只用于诊断，不能作为当前整合版通过证据。"""
from pathlib import Path
import hashlib,importlib.abc,importlib.util,json,sys

CORE=Path(__file__).resolve().parents[3];sys.path.insert(0,str(CORE));OUT=Path(__file__).resolve().parent
BACKUP=CORE/'deployment_backups/companions_20261117_before'
EXPECTED={
    'career_session':'ddb4f3f0acb6ed99336f67d7909a068b6375bc09d46043300935fdbcc94285f5',
    'native_purchase_store':'e938e5c98d37611e5141ba8eb1806c36527ef25ca6aee793ad49bac2b7b0c089',
    'native_social':'dbf72ea4d6d4a2b110a57d6dda2371168180501c1c4d77379410a2a4a042e624',
}


class PriorModules(importlib.abc.MetaPathFinder,importlib.abc.Loader):
    def find_spec(self,fullname,path,target=None):
        if fullname in EXPECTED:return importlib.util.spec_from_loader(fullname,self)

    def create_module(self,spec):return None

    def exec_module(self,module):
        name=module.__name__;raw=(BACKUP/(name+'.py')).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=EXPECTED[name]:raise ValueError('原已验证依赖备份改变：'+name)
        module.__file__=str(CORE/(name+'.py'))
        exec(compile(raw,str(BACKUP/(name+'.py')),'exec'),module.__dict__)


if __name__=='__main__':
    from static.skill_semantics.player_daosheng_20261117 import run_checks
    run_checks.OUT=OUT
    report=OUT/(sys.argv[1]+'.json')
    if report.exists():raise FileExistsError(report)
    sys.meta_path.insert(0,PriorModules())
    try:run_checks.main()
    finally:
        if report.exists():
            data=json.loads(report.read_text(encoding='utf8'))
            data.update(current_integration_validated=False,execution_overrides={
                name+'.py':dict(sha256=digest,source=str(BACKUP/(name+'.py')))for name,digest in EXPECTED.items()},
                dependency_scope='隔离伙伴功能未完成修改；三个模块读取此前完整通过测试的精确备份；其他来源为工作区当前文件')
            report.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
