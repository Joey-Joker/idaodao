"""真实双Coordinator完整技能与全部socket回包对照；统计当次范围快照。"""
from pathlib import Path
from collections import Counter
from unittest.mock import patch
import hashlib,json,sys

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.skill_semantics import compare_phase_resolution_bytes_20261116 as harness
from static.skill_semantics.test_owner_fact_roster import original_augment,old_scope
import native_career_owner_facts as facts

OUT=CORE/'static/skill_semantics/owner_fact_roster_20261117'


def run(label,augment):
    calls=Counter();samples=[];within=facts.within;event=facts.event_ownership;one=harness.smoke.Case.one
    def scan(*args,**kw):
        result=within(*args,**kw);calls['within']+=1;calls['target_copies']+=len(result)
        return result
    def ownership(*args,**kw):
        calls['event_ownership']+=1
        return event(*args,**kw)
    def complete(case,root,name,targeted,flow):
        before=calls.copy();result=one(case,root,name,targeted,flow)
        samples.append(dict(calls-before));return result
    with patch.object(harness,'OUT',OUT),patch.object(facts,'augment',augment),\
         patch.object(facts,'within',scan),patch.object(facts,'event_ownership',ownership),\
         patch.dict(old_scope,within=scan,event_ownership=ownership),patch.object(harness.smoke.Case,'one',complete):
        result=harness.run(label,harness.sources.resolution)
    for row,counts in zip(result['samples'],samples):row['owner_fact_calls']=counts
    (OUT/(label+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    return result


def main():
    if (OUT/'comparison.json').exists():raise FileExistsError('保留已有完整对照')
    before=harness.smoke.hashes()
    roles=lambda:{p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in CORE.glob('role_inventory_*.mall.json')}
    role_before=roles();baseline=run('baseline',original_augment);candidate=run('candidate',facts.augment)
    rows=[]
    for left,right in zip(baseline['samples'],candidate['samples']):
        if left['outcome']!=right['outcome']:raise AssertionError(('完整技能输出不同',left['name']))
        a=left['owner_fact_calls'];b=right['owner_fact_calls']
        if a['within']!=2*b['within']or a['target_copies']!=2*b['target_copies']:
            raise AssertionError(('公共范围快照应2次变1次',a,b))
        rows.append(dict(name=left['name'],outcome_identical=True,before=a,after=b))
    after=harness.smoke.hashes();role_after=roles()
    report=dict(ok=True,comparison=rows,source_before=before,source_after=after,
        changed_sources=[p for p in before if before[p]!=after.get(p)],
        real_character_before=role_before,real_character_after=role_after,real_character_unchanged=role_before==role_after,
        scope='仅测试进程切换owner_facts.augment；实际双Coordinator/ReplaySession/socket/临时Store，固定时钟、UUID和Store wall_clock。完整技能至pending清空，全部包、HP/资源、付款/RNG/阶段结束对照。计数覆盖完整两连接技能窗口，不测物理按键到渲染延迟。')
    (OUT/'comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:report[k]for k in('ok','comparison','changed_sources','real_character_unchanged')},ensure_ascii=False))


if __name__=='__main__':main()
