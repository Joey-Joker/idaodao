"""复用真实双连接对照夹具，单独验证未使用根行投影优化。"""
from pathlib import Path
from unittest.mock import patch
from collections import Counter
import hashlib,json,sys
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.skill_semantics import compare_phase_resolution_bytes_20261116 as harness
from static.skill_semantics.test_sequence_unused_row import original_base_plan
import native_career_sequence as sequence
from native_entry_skills import EntrySkills

OUT=CORE/'static/skill_semantics/sequence_unused_row_20261116'


def run(label,base_plan):
    calls=Counter();samples=[];row=EntrySkills.row;one=harness.smoke.Case.one
    def read(e,sid):calls[(e.actor,sid)]+=1;return row(e,sid)
    def complete(case,root,name,targeted,flow):
        before=calls.copy();result=one(case,root,name,targeted,flow)
        samples.append(dict(name=name,calls={str(k):v for k,v in sorted((calls-before).items())}))
        return result
    with patch.object(harness,'OUT',OUT),patch.object(sequence,'base_plan',base_plan),\
         patch.object(EntrySkills,'row',read),patch.object(harness.smoke.Case,'one',complete):
        result=harness.run(label,harness.sources.resolution)
    for sample,counts in zip(result['samples'],samples):sample['row_calls']=counts['calls']
    (OUT/(label+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    return result


def main():
    before=harness.smoke.hashes()
    baseline=run('baseline',original_base_plan);candidate=run('candidate',sequence.base_plan)
    rows=[]
    for left,right in zip(baseline['samples'],candidate['samples']):
        if left['outcome']!=right['outcome']:raise AssertionError(('完整技能结果不同',left['name']))
        removed={key:left['row_calls'].get(key,0)-right['row_calls'].get(key,0)for key in left['row_calls'].keys()|right['row_calls'].keys()}
        removed={key:value for key,value in removed.items()if value}
        if len(removed)!=1 or list(removed.values())!=[1]:raise AssertionError(('应仅删除一次根行投影',removed))
        rows.append(dict(name=left['name'],outcome_identical=True,removed_row_calls=removed,
            baseline_row_calls=sum(left['row_calls'].values()),candidate_row_calls=sum(right['row_calls'].values())))
    after=harness.smoke.hashes();changed={name:dict(before=before.get(name),after=after.get(name))for name in before.keys()|after.keys()if before.get(name)!=after.get(name)}
    report=dict(ok=True,comparison=rows,source_before=before,source_after=after,changed_sources=changed,
        scope='只在独立测试进程替换sequence.base_plan；双方使用相同当前resolution。正式双Coordinator/respond/完整轮询至pending清空/实际socket包；统一模拟时钟、UUID、Store wall_clock。全部包hash、HP/资源/付款/RNG/阶段结果对照；非自然客户端性能测量。')
    (OUT/'comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(ok=True,comparison=rows,changed_sources=list(changed)),ensure_ascii=False))


if __name__=='__main__':main()
