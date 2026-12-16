"""只检查已保留原道生条件解释器；合成神兵进度，不连接游戏。"""
from pathlib import Path
import hashlib,json,sys

ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT))
from native_shenbing_passives import original_drinking_quote,resources,PassiveRejected


def main():
    out=Path(__file__).with_name('drinking_gate_probe.json')
    if out.exists():raise FileExistsError(out)
    paths=[ROOT/'native_shenbing_passives.py',ROOT/'shenbing_state.py',ROOT/'static/shenbing/passive_catalog.json']
    before={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    native=resources()['drinking_native'];definition=native['definitions']['18105001']
    assert tuple(definition['functions'])==('PreCastFunc',)
    observations=[]
    operations=[dict(function='ModifyEventSkill',arguments=a)for a in(
        ['CritRatio','Add','999','None','0'],['TotalDamage','Mul','1','None','0'])]
    def quote(progress,hp,groups=(),decorators=()):
        return original_drinking_quote(progress,root_skill=18105001,resolved_skill=18105001,
            learned_skills=(18105001,),target=(1<<48)+802,target_hp=(hp,100000),
            target_buff_groups=groups,owned_decorators=decorators)
    for level,threshold,ordinal in((0,20000,1),(27,20000,1),(28,24000,2),(31,24000,2),(32,30000,3)):
        progress=dict(rows={11:dict(level=level,zhiliao={},zhuhun=0)},qls_enabled=0,last_toggle=0)
        for hp in(19999,20000,20001,24000,24001,30000,30001):
            gate=quote(progress,hp);active=hp<=threshold
            assert gate['precast_operations']==(operations if active else[])
            assert [f['ordinal']for f in gate['selected_frames']['PreCastFunc']]==([ordinal]if active else[])
            assert gate['logic_operations']==[]
            observations.append(dict(god11_level=level,hp=hp,maximum=100000,active=active,
                selected_ordinals=[f['ordinal']for f in gate['selected_frames']['PreCastFunc']]))
        gate=quote(progress,1,(151110,));assert gate['precast_operations']==[]
        observations.append(dict(god11_level=level,hp=1,maximum=100000,group151110=True,active=False))
    actual_absence=dict(rows={},qls_enabled=0,last_toggle=0)
    assert quote(actual_absence,20000)['precast_operations']==operations
    observations.append(dict(explicit_synthetic_absent_god11=True,hp=20000,active=True))
    try:quote(actual_absence,1,decorators=(251023017,251023018))
    except PassiveRejected as error:assert str(error)=='conflicting_original_drinking_decorators'
    else:raise AssertionError('互斥原装饰器不能同时通过')
    observations.append(dict(conflicting_original_decorators_rejected=True))
    after={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    assert before==after
    report=dict(checks=len(observations),successful=True,observations=observations,
        definition_callbacks=list(definition['functions']),source_before=before,source_after=after,
        source_stable=True,scope='直接调用生产原条件解释器；显式合成progress与player RID；无伤害报价/Store/Coordinator/客户端',
        production_changed=False,client_validated=False)
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:report[k]for k in('checks','successful','definition_callbacks','source_stable','scope')},ensure_ascii=False))


if __name__=='__main__':main()
