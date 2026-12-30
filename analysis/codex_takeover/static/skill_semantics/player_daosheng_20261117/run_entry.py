"""只执行一项道生原入口红测；不覆盖历史报告，记录并行源码变化。"""
from pathlib import Path
from datetime import datetime
import hashlib,json,sys,time,unittest

ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT))
OUT=Path(__file__).resolve().parent


def main():
    report=OUT/'entry_red.json';log=OUT/'entry_red.log'
    if report.exists()or log.exists():raise FileExistsError('保留已有道生入口证据')
    def sources():
        paths=[*ROOT.glob('*.py'),*OUT.glob('*.py'),
            ROOT/'static/skill_semantics/test_player_combat_session.py',
            ROOT/'static/test_career_session_integration.py',
            ROOT/'static/world_mobs/test_world_mob_runtime.py']
        return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    def roles():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
    before=sources();role_before=roles();started_at=datetime.now().astimezone().isoformat();start=time.perf_counter()
    from static.skill_semantics.player_daosheng_20261117.test_entry import DaoshengEntryTests
    case=DaoshengEntryTests('test_original_daosheng_accepts_actual_duel_target')
    with log.open('x',encoding='utf8')as stream:
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.TestSuite([case]))
    after=sources();role_after=roles()
    changed=[p for p in sorted(before.keys()|after.keys())if before.get(p)!=after.get(p)]
    data=dict(tests=result.testsRun,successful=result.wasSuccessful(),seconds=time.perf_counter()-start,
        started_at=started_at,finished_at=datetime.now().astimezone().isoformat(),
        failures=[dict(test=t.id(),traceback=e)for t,e in result.failures],
        errors=[dict(test=t.id(),traceback=e)for t,e in result.errors],observation=case.observation,
        source_before=before,source_after=after,changed_sources=changed,
        role_before=role_before,role_after=role_after,real_character_unchanged=role_before==role_after,
        client_validated=False,scope='临时真实双Coordinator/socket owner/Store；受控时钟及合成地形；单项功能红测，非性能测量')
    report.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:data[k]for k in('tests','successful','seconds','observation','changed_sources','real_character_unchanged')},ensure_ascii=False),flush=True)
    raise SystemExit(0 if result.wasSuccessful()else 1)


if __name__=='__main__':main()
