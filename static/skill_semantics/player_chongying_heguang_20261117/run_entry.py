"""只运行一个真实入口红测；保留失败结果、源码和真实存档核对。"""
from pathlib import Path
import hashlib,json,sys,time,unittest

ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT))
OUT=Path(__file__).resolve().parent


def main():
    report=OUT/'entry_red.json';log=OUT/'entry_red.log'
    if report.exists()or log.exists():raise FileExistsError('保留已有失败证据')
    paths=[*ROOT.glob('*.py'),*OUT.glob('*.py'),
        ROOT/'static/skill_semantics/test_player_combat_session.py',
        ROOT/'static/skill_semantics/player_chongying_20261117/test_player_chongying.py']
    def sources():return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    def roles():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
    before=sources();role_before=roles();start=time.perf_counter()
    from static.skill_semantics.player_chongying_heguang_20261117.test_entry import ChongyingHeguangEntryTests
    case=ChongyingHeguangEntryTests('test_armed_heguang_accepts_actual_duel_target_and_consumes_three_yang')
    with log.open('x',encoding='utf8')as stream:
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.TestSuite([case]))
    after=sources();role_after=roles()
    data=dict(tests=result.testsRun,successful=result.wasSuccessful(),seconds=time.perf_counter()-start,
        failures=[dict(test=t.id(),traceback=e)for t,e in result.failures],
        errors=[dict(test=t.id(),traceback=e)for t,e in result.errors],observation=case.observation,
        source_before=before,source_after=after,changed_sources=[p for p in before if before[p]!=after[p]],
        role_before=role_before,role_after=role_after,real_character_unchanged=role_before==role_after,
        client_validated=False,scope='临时真实双Coordinator/socket owner/Store；受控时钟和合成地形；同期关联回归运行，非性能测试')
    report.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:data[k]for k in('tests','successful','seconds','observation','changed_sources','real_character_unchanged')},ensure_ascii=False),flush=True)
    raise SystemExit(0 if result.wasSuccessful()else 1)


if __name__=='__main__':main()
