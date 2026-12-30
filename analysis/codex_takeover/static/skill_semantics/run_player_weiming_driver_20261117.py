"""普通微明、原周期恢复和玩家关联回归；保留固定来源及真实存档核对。"""
from pathlib import Path
import argparse,hashlib,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
HERE=Path(__file__).parent;OUT=HERE/'player_weiming_driver_20261117'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label',default='regression');parser.add_argument('--test',action='append')
    args=parser.parse_args();report=OUT/(args.label+'.json');log=report.with_suffix('.log')
    if report.exists()or log.exists():raise FileExistsError('保留已有证据：'+str(report))
    names=args.test or [*sorted('static.skill_semantics.'+p.stem for p in HERE.glob('test_player_combat_*.py')),
        'static.skill_semantics.test_player_motion_target',
        'static.skill_semantics.test_youyu_coordinator_concurrency',
        'static.skill_semantics.test_youyu_ordinary_delivery_race',
        'static.skill_semantics.test_resource_tick_receipt',
        'static.skill_semantics.test_career_motion_owner',
        'static.skill_semantics.test_career_motion_bridge',
        'static.skill_semantics.test_career_motion_rebase',
        'static.skill_semantics.test_motion_bridge_validation_cost',
        'static.skill_semantics.test_original_manual_groups',
        'static.skill_semantics.test_original_manual_chains',
        'static.skill_semantics.test_manual_image_receipt',
        'static.skill_semantics.test_career_incoming',
        'static.skill_semantics.test_career_incoming_runtime',
        'static.combat.test_native_power4',
        'static.combat.test_mana_restore',
        'static.identity.test_power4_poll_isolation',
        'static.identity.test_power4_identity_compat']
    loader=unittest.TestLoader();cases={}
    def collect(suite):
        for case in suite:
            if isinstance(case,unittest.TestSuite):collect(case)
            else:cases[case.id()]=case
    for name in names:collect(loader.loadTestsFromName(name))
    if loader.errors:raise ValueError('\n'.join(loader.errors))
    paths=[*ROOT.glob('*.py'),*HERE.glob('test_*.py'),Path(__file__),
        *[ROOT/Path(*name.split('.')).with_suffix('.py')for name in names if len(name.split('.'))==3]]
    def snapshot():return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    def roles():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
    before=snapshot();role_before=roles();start=time.perf_counter();ids=list(cases)
    class Progress(unittest.TextTestResult):
        def stopTest(self,test):
            super().stopTest(test)
            print(f'{self.testsRun}/{len(ids)} {test.id()} failures={len(self.failures)} errors={len(self.errors)}',flush=True)
    with log.open('x',encoding='utf8')as stream:
        result=unittest.TextTestRunner(stream=stream,verbosity=2,resultclass=Progress).run(unittest.TestSuite(cases.values()))
    after=snapshot();role_after=roles()
    data=dict(names=names,test_ids=ids,tests=result.testsRun,successful=result.wasSuccessful(),seconds=time.perf_counter()-start,
        failures=[dict(test=t.id(),traceback=e)for t,e in result.failures],errors=[dict(test=t.id(),traceback=e)for t,e in result.errors],
        skipped=[dict(test=t.id(),reason=e)for t,e in result.skipped],source_before=before,source_after=after,
        changed_sources=[p for p in before if before[p]!=after[p]],role_before=role_before,role_after=role_after,
        real_character_unchanged=role_before==role_after,client_validated=False,
        scope='临时角色、真实Coordinator/socket/Store，合成地形与时钟；不代表客户端自然延迟测量或全部技能验收')
    report.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:data[k]for k in('tests','successful','seconds','changed_sources','real_character_unchanged')},ensure_ascii=False),flush=True)
    raise SystemExit(0 if result.wasSuccessful()else 1)

if __name__=='__main__':main()

