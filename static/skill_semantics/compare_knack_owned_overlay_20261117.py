"""真实双Coordinator完整技能对照，并计数经脉内部整行复制。"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from collections import Counter
import copy,json,sys

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.skill_semantics import compare_phase_resolution_bytes_20261116 as harness
from static.skill_semantics.test_knack_owned_overlay import original_overlay,original_runtime,old_scope
import native_knack_semantics as knack

OUT=CORE/'static/skill_semantics/knack_owned_overlay_20261117'


def run(label,overlay,runtime):
    calls=Counter();samples=[];one=harness.smoke.Case.one;deepcopy=copy.deepcopy
    def detached(value,*args,**kwargs):
        if type(value)is dict and'id'in value and'group_at8'in value:
            calls[sys._getframe(1).f_code.co_name]+=1
        return deepcopy(value,*args,**kwargs)
    def complete(case,root,name,targeted,flow):
        before=calls.copy();result=one(case,root,name,targeted,flow)
        samples.append(dict(name=name,copies=dict(calls-before)));return result
    with patch.object(harness,'OUT',OUT),patch.object(knack,'overlay',overlay),\
         patch.object(knack,'runtime_row_overlay',runtime),patch.object(knack,'copy',SimpleNamespace(deepcopy=detached)),\
         patch.dict(old_scope,copy=SimpleNamespace(deepcopy=detached)),patch.object(harness.smoke.Case,'one',complete):
        result=harness.run(label,harness.sources.resolution)
    for sample,counts in zip(result['samples'],samples):sample['knack_whole_row_copies']=counts['copies']
    (OUT/(label+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    return result


def main():
    before=harness.smoke.hashes();overlay=knack.overlay;runtime=knack.runtime_row_overlay
    baseline=run('baseline',original_overlay,original_runtime);candidate=run('candidate',overlay,runtime)
    rows=[]
    for left,right in zip(baseline['samples'],candidate['samples']):
        if left['outcome']!=right['outcome']:raise AssertionError(('完整技能结果不同',left['name']))
        a=left['knack_whole_row_copies'];b=right['knack_whole_row_copies']
        removed=sum(a.values())-sum(b.values())
        if removed!=a['runtime_row_overlay']or a['runtime_row_overlay']!=b['runtime_row_overlay']:
            raise AssertionError(('应仅每次runtime省一次副本',a,b))
        rows.append(dict(name=left['name'],outcome_identical=True,baseline_whole_row_copies=sum(a.values()),
            candidate_whole_row_copies=sum(b.values()),removed_whole_row_copies=removed))
    after=harness.smoke.hashes();changed={name:dict(before=before.get(name),after=after.get(name))
        for name in before.keys()|after.keys()if before.get(name)!=after.get(name)}
    report=dict(ok=True,comparison=rows,source_before=before,source_after=after,changed_sources=changed,
        scope='仅独立测试进程替换公开经脉overlay/runtime函数；相同当前其他源码，真实双Coordinator/respond/轮询至pending清空/socket包。固定测试时钟、UUID、Store wall_clock。全部包hash、HP/资源/付款/RNG/阶段结果对照；复制计数是两连接完整技能窗口合计；不测自然客户端延迟。')
    (OUT/'comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(ok=True,comparison=rows,changed_sources=list(changed)),ensure_ascii=False))


if __name__=='__main__':main()
