"""临时双 Coordinator 对照优化前后完整技能结果，不更改生产模块文件。"""
from pathlib import Path
from types import SimpleNamespace,ModuleType
from unittest.mock import patch
import copy,cProfile,hashlib,itertools,json,pickle,pstats,sys,time,uuid

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.skill_semantics import probe_career_coordinator_smoke as smoke
import native_career_phase_sources as sources

OUT=CORE/'static/skill_semantics/phase_resolution_bytes_20261116'
BASELINE=OUT/'native_career_phase_sources.before.py'
old=ModuleType('phase_resolution_baseline')
exec(compile(BASELINE.read_bytes(),str(BASELINE),'exec'),old.__dict__)


def run(label,resolve):
    case=smoke.Case();identities=itertools.count(1);observed={};counts={};original=pickle.dumps
    duplicate_active=False;duplicate_profiles=[];build_catalog=old.catalog_from_profile
    def original_catalog(profile):
        nonlocal duplicate_active
        duplicate_active=True
        try:return build_catalog(profile)
        finally:duplicate_active=False
    def dumps(value,*args,**kwargs):
        for actor,profile in observed.items():
            if value is profile:counts[actor]=counts.get(actor,0)+1
        if duplicate_active and any(value is profile for profile in observed.values()):
            measured=cProfile.Profile();raw=measured.runcall(original,value,*args,**kwargs)
            stats=pstats.Stats(measured)
            duplicate_profiles.append(next(dict(calls=v[1],self_ms=v[2]*1000)for k,v in stats.stats.items()if '_pickle.dumps'in k[2]))
            return raw
        return original(value,*args,**kwargs)
    report={}
    try:
        with patch.object(sources,'resolution',resolve),\
             patch.object(old,'catalog_from_profile',side_effect=original_catalog),\
             patch.object(smoke,'time',SimpleNamespace(monotonic=lambda:1000.,perf_counter=time.perf_counter)),\
             patch('uuid.uuid4',side_effect=lambda:uuid.UUID(int=next(identities))),\
             patch('time.time',return_value=1794830400.),\
             patch.object(pickle,'dumps',side_effect=dumps):
            case.ready(0)
            delivered={owner.role['actor_id']:[]for owner in(case.a,case.b)}
            for owner in(case.a,case.b):
                def bind_clock(owner=owner):
                    owner.c.active[1].power4.clock=lambda:case.now;owner.c.active[1].power4.reset()
                    owner.store.wall_clock=lambda:1794830400.
                owner.call(bind_clock)
                observed[owner.role['actor_id']]=owner.e.profile
                send=owner.send
                def track(packet,owner=owner,send=send):
                    raw=send(packet)
                    if raw is not None:delivered[owner.role['actor_id']].append(raw)
                    return raw
                owner.send=track
            samples=[]
            for root,name,targeted,flow in((18110001,'上善',False,701),(18108001,'和光同尘',True,711)):
                owner=case.b if targeted else case.a
                before_counts=dict(counts);before_packets={actor:len(packets)for actor,packets in delivered.items()};duplicate_start=len(duplicate_profiles)
                row=case.one(root,name,targeted,flow)
                if row['state']!='completed'or not row['accepted']['accepted']or any(row['pending'].values()):
                    raise AssertionError((name,row['state'],row.get('error'),row.get('accepted')))
                def result():
                    cast=owner.c.world_mobs.casts[(root,flow)]
                    return dict(accepted=copy.deepcopy(owner.e.last_result),pending=owner.pending(),
                        powers=copy.deepcopy(owner.effect.powers),stored_powers=copy.deepcopy(owner.store.state.powers),
                        rng_sha256=hashlib.sha256(original(owner.c.world_mobs.rng.getstate(),protocol=5)).hexdigest(),
                        target_hp=owner.c.world_mobs.state['mobs'][row['target']]['hp']if targeted else None,
                        cast={k:cast[k]for k in('charged','hit','entry_accepted','landing_scheduled')},
                        cost_commits=sum(event=='career_world_entry_cost_committed'for event,_ in owner.events),
                        issued=[dict(kind=p['kind'],skill=p['skill'],done=p.get('done',False))for p in owner.e.issued.values()])
                outcome=owner.call(result)
                if targeted and outcome['target_hp'][0]!=0:raise AssertionError('和光未完成原怪物伤害')
                outcome['packets']={str(actor):[dict(mid=int.from_bytes(p[4:8],'big'),sha256=hashlib.sha256(p).hexdigest())
                    for p in packets[before_packets[actor]:]]for actor,packets in delivered.items()}
                samples.append(dict(name=name,root=root,outcome=smoke.safe(outcome),
                    profile_dumps={str(actor):counts.get(actor,0)-before_counts.get(actor,0)for actor in observed},
                    redundant_full_profile_dumps=duplicate_profiles[duplicate_start:]))
            report=dict(label=label,ok=True,samples=samples)
    finally:case.doCleanups()
    (OUT/(label+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    return report


def main():
    before=smoke.hashes()
    baseline=run('baseline',old.resolution);candidate=run('candidate',sources.resolution)
    comparison=[]
    for left,right in zip(baseline['samples'],candidate['samples']):
        if left['outcome']!=right['outcome']:raise AssertionError('完整技能结果不一致：'+left['name'])
        removed={actor:left['profile_dumps'][actor]-right['profile_dumps'][actor]for actor in left['profile_dumps']}
        if sum(removed.values())!=1:raise AssertionError(('预期每个技能少一次完整资料序列化',removed))
        comparison.append(dict(name=left['name'],outcome_identical=True,removed_full_profile_dumps=removed))
    after=smoke.hashes();changed={p:dict(before=before.get(p),after=after.get(p))for p in before.keys()|after.keys()if before.get(p)!=after.get(p)}
    report=dict(ok=True,comparison=comparison,source_before=before,source_after=after,changed_sources=changed,
        scope='相同模拟时钟、UUID、原怪物、完整真实respond+后续轮询直到pending清空；双owner线程及socket真实发送接收。对照只在独立测试进程替换resolution函数。包含伤害、技能结果、付款、资源、RNG与全部实际返回包哈希；不测自然客户端延迟。')
    (OUT/'comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(ok=True,comparison=comparison,changed_sources=list(changed)),ensure_ascii=False))


if __name__=='__main__':main()
