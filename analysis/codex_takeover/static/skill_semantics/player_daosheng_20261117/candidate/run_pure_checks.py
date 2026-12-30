"""只跑本道生候选纯测试；保留每次结果与直接来源校验。"""
from pathlib import Path
import hashlib,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT));OUT=Path(__file__).resolve().parent


def main():
    label=sys.argv[1];report=OUT/(label+'.json');log=OUT/(label+'.log')
    if report.exists()or log.exists():raise FileExistsError(label)
    watched=[*OUT.glob('*.py'),*(ROOT/p for p in('native_shenbing_passives.py','native_shenbing_passive_damage.py',
        'native_dungeon_damage.py','native_career_damage_modifiers.py','shenbing_state.py',
        'fashion_youyu_effects.py','native_player_combat_incoming.py','static/shenbing/passive_catalog.json'))]
    def sources():return{p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in watched}
    def roles():return{p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in(*ROOT.glob('role_inventory_*.mall.json'),ROOT/'offline_inventory.mall.json')}
    before=sources();role_before=roles();start=time.perf_counter()
    suite=unittest.TestLoader().loadTestsFromName('static.skill_semantics.player_daosheng_20261117.candidate.test_drinking_projection.DrinkingProjectionTests')
    with log.open('x',encoding='utf8')as stream:result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    after=sources();role_after=roles()
    data=dict(tests=result.testsRun,successful=result.wasSuccessful(),seconds=time.perf_counter()-start,
        failures=[dict(test=t.id(),traceback=e)for t,e in result.failures],errors=[dict(test=t.id(),traceback=e)for t,e in result.errors],
        source_before=before,source_after=after,changed_sources=[p for p in before if before[p]!=after[p]],
        role_before=role_before,role_after=role_after,real_character_unchanged=role_before==role_after,
        scope='显式合成progress与已签名Snapshot；真实原条件解释器/技能目录/typed modifier；无Coordinator/socket/Store/客户端',
        production_changed=False,client_validated=False)
    report.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    summary={k:data[k]for k in('tests','successful','seconds','changed_sources','real_character_unchanged')}
    summary.update(failures=len(result.failures),errors=len(result.errors),log=str(log))
    print(json.dumps(summary,ensure_ascii=False),flush=True)
    raise SystemExit(0 if result.wasSuccessful()and not data['changed_sources']and role_before==role_after else 1)


if __name__=='__main__':main()
