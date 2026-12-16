"""封存分批修复证据；保留失败，区分最终版本与历史受影响验证。"""
from pathlib import Path
import hashlib,json,re,shutil

OUT=Path(__file__).resolve().parent;CORE=OUT.parents[2]


def read(name):return json.loads((OUT/name).read_text(encoding='utf8'))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def write(name,value):
    if(OUT/name).exists():
        if read(name)!=value:raise ValueError('保留不同的已有封存证据：'+name)
        return
    with(OUT/name).open('x',encoding='utf8')as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')


def main():
    baseline=OUT/'baseline';saved=OUT/'before_final_delta'/'native_world_mob_runtime.py'
    expected=read('ordinary_guard_v2_before.json')['source_before'][saved.name]
    if sha(saved)!=expected:raise ValueError('公网路由前版与已保存对照SHA不符')
    destination=baseline/saved.name
    if destination.exists():
        if sha(destination)!=expected:raise ValueError('不覆盖已存在的不同基线')
    else:shutil.copyfile(saved,destination)
    files=[dict(file=p.name,before=sha(p),after=sha(CORE/p.name),baseline=str(p.relative_to(CORE)))
           for p in sorted(baseline.glob('*.py'))]
    for name in('native_player_combat_heguang.py','native_player_combat_control.py'):
        files.append(dict(file=name,before=None,after=sha(CORE/name),baseline=None))
    prior=CORE/'static/skill_semantics/player_stamp_key_memo_20261117/native_player_combat_transfer.py.before'
    files.append(dict(file='native_player_combat_transfer.py',before=sha(prior),after=sha(CORE/prior.stem),
                      baseline=str(prior.relative_to(CORE))))
    final=read('final_delta_stable.json')
    if not final['successful']or final['changed_sources']or not final['real_character_unchanged']:
        raise ValueError('最终定向验证尚未稳定通过')
    for item in files:
        if item['after']!=final['source_after'][item['file']]:raise ValueError('最终验证后生产变化：'+item['file'])
    write('final_source_manifest.json',dict(files=files,final_report='final_delta_stable.json',
        final_version_distinct_tests=final['distinct_tests'],full_school_or_client_validated=False))
    batches=[];passed=set();failed=[]
    reports=[r['report']for label in('final_functional.json','final_delta_core.json','final_delta_stable.json')
             for r in read(label)['results']]
    reports+=['committed_view_fix.json','final_authority.json','miss_original_rng.json','follow_route_fix.json']
    for name in reports:
        data=read(name)
        if name=='committed_view_fix.json':
            data['test_ids']=re.findall(r'^test_\w+ \(([^)]+)\) \.\.\. ok$',
                (OUT/'committed_view_fix.log').read_text(encoding='utf8'),re.M)
            if len(data['test_ids'])!=data['tests']:raise ValueError('旧三项日志与测试数量不符')
        errors=data['failures']+data['errors']
        clean=[identity for identity in data['test_ids']if not any(e['test'].startswith(identity)for e in errors)]
        if not data['changed_sources']and data['real_character_unchanged']:passed.update(clean)
        batches.append(dict(report=name,tests=data['tests'],successful=data['successful'],
            seconds=data['seconds'],changed_sources=data['changed_sources'],
            real_character_unchanged=data['real_character_unchanged'],passed_test_ids=clean))
        failed.extend(dict(report=name,test=e['test'])for e in errors)
    old='static.skill_semantics.test_player_combat_phase.PlayerSourceTests.test_preflight_rejects_armed_empowered_and_active_driver_before_mutation'
    new='static.skill_semantics.test_player_combat_phase.PlayerSourceTests.test_preflight_allows_armed_status_without_mutation_but_rejects_active_driver'
    original=set(read('final_functional.json')['test_ids']);original.discard(old);original.add(new)
    missing=sorted(original-passed)
    if missing:raise ValueError('原关联测试尚无通过证据：'+repr(missing))
    write('closure_evidence.json',dict(
        final_version_report='final_delta_stable.json',final_version_distinct_tests=final['distinct_tests'],
        final_version_seconds=final['seconds'],historical_batches=batches,historical_failures_preserved=failed,
        passed_ids_across_versions=sorted(passed),distinct_passed_ids_across_versions=len(passed),
        original_associated_test_ids_resolved=True,renamed_obsolete_contract={old:new},
        single_final_version_full_regression=False,client_validated=False,
        note='跨版本分批通过不能冒称同一最终版本全量通过；最终版本只有49项定向稳定验证。'))
    print(json.dumps(dict(files=len(files),final_tests=final['distinct_tests'],
        distinct_passed_across_versions=len(passed),original_missing=missing),ensure_ascii=False))


if __name__=='__main__':main()
