"""缩锁后真实双 Coordinator：常用无目标与伤害技能的单次 request/poll CPU采样。"""
from pathlib import Path
import cProfile,hashlib,json,pstats,sys,time
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.skill_semantics import probe_career_coordinator_smoke as smoke
from static.skill_semantics import test_player_combat_session as session

OUT=CORE/'static/skill_semantics/coordinator_common_damage_20261116';OUT.mkdir(exist_ok=True)
SOURCES=('career_session.py','fashion_youyu_cast.py','fashion_youyu_transaction.py','fashion_youyu_delivery.py',
         'native_gameplay.py','native_entry_world.py','native_world_mob_runtime.py',
         'static/skill_semantics/probe_career_coordinator_smoke.py',__file__)


def hashes():
    return {name:hashlib.sha256((CORE/name).read_bytes()).hexdigest() for name in SOURCES}


def rows(prof):
    stats=pstats.Stats(prof);data=[]
    for (path,line,name),(primitive,calls,self_time,cumulative,callers) in stats.stats.items():
        path=str(path)
        if path.startswith(str(CORE)):path=str(Path(path).relative_to(CORE)).replace('\\','/')
        data.append(dict(function=f'{path}:{line}:{name}',primitive_calls=primitive,calls=calls,
            self_ms=self_time*1000,cumulative_ms=cumulative*1000))
    return dict(total_calls=stats.total_calls,primitive_calls=stats.prim_calls,total_ms=stats.total_tt*1000,
        cumulative=sorted(data,key=lambda r:r['cumulative_ms'],reverse=True)[:45],
        self_time=sorted(data,key=lambda r:r['self_ms'],reverse=True)[:35],
        repeated=[r for r in data if any(k in r['function']for k in('deepcopy','pickle','profile','catalog_from_profile','publish_current','capture','_commit','_iter_replies','accepted'))])


def profile_request(owner,raw):
    profiler=cProfile.Profile()
    def invoke():return profiler.runcall(lambda:owner.replay.respond(raw))
    start=time.perf_counter_ns();packets=owner.call(invoke);elapsed=(time.perf_counter_ns()-start)/1e6
    return profiler,packets,elapsed


def profile_poll(owner):
    done=object();profiler=cProfile.Profile();packets=[];start=time.perf_counter_ns()
    iterator=owner.call(lambda:iter(owner.c.iter_replies()))
    while True:
        holder={}
        def invoke():holder['packet']=profiler.runcall(lambda:next(iterator,done))
        owner.call(invoke);packet=holder['packet']
        if packet is done:break
        owner.send(packet);packets.append(packet)
    return profiler,packets,(time.perf_counter_ns()-start)/1e6


def state(owner):
    return owner.call(lambda:dict(last_result=dict(owner.e.last_result),entry_state_hash=hashlib.sha256(repr(owner.e.state).encode()).hexdigest(),
        store_sha256=hashlib.sha256(owner.store.path.read_bytes()).hexdigest(),
        powers={str(k):list(v)for k,v in owner.effect.powers.items()},
        world_receipts=sorted(owner.c.world_mobs.state.get('receipts',{})) if isinstance(owner.c.world_mobs.state.get('receipts',{}),dict) else len(owner.c.world_mobs.state.get('receipts',[]))))


def sample(case,root,name,targeted,flow):
    owner=case.b if targeted else case.a
    target=owner.call(lambda:next((actor for actor,mob in owner.c.world_mobs.state['mobs'].items()if mob['point_id']=='888'),0)) if targeted else 0
    before=state(owner);target_hp_before=owner.call(lambda:owner.c.world_mobs.state['mobs'][target]['hp'][0])if target else None
    raw=session.skill_request(root,flow,target,actor=owner.role['actor_id'],direction=0.)
    request_prof,opening,request_ms=profile_request(owner,raw)
    sent_opening=[]
    for packet in opening:sent_opening.append(owner.send(packet))
    poll_prof,poll_packets,poll_ms=profile_poll(owner)
    after=state(owner)
    packets=list(opening)+poll_packets
    target_hp_after=owner.call(lambda:owner.c.world_mobs.state['mobs'][target]['hp'][0])if target else None
    if not after['last_result'].get('accepted'):raise AssertionError(after['last_result'])
    if target and not target_hp_after<target_hp_before:raise AssertionError(('真实首个poll尚未伤害目标',target_hp_before,target_hp_after))
    request_prof.dump_stats(OUT/(name+'_request.pstats'));poll_prof.dump_stats(OUT/(name+'_poll.pstats'))
    outcome=dict(accepted=after['last_result'].get('accepted'),last_result=after['last_result'],
        opening_mids=[int.from_bytes(p[4:8],'big')for p in opening],poll_mids=[int.from_bytes(p[4:8],'big')for p in poll_packets],
        packet_sha256=hashlib.sha256(b''.join(bytes(p)for p in packets)).hexdigest(),state_before=before,state_after=after,
        target_hp_before=target_hp_before,target_hp_after=target_hp_after)
    return dict(root=root,name=name,targeted=targeted,flow=flow,actor=owner.role['actor_id'],target=target,
        request_ms=request_ms,poll_ms=poll_ms,total_ms=request_ms+poll_ms,request_profile=rows(request_prof),poll_profile=rows(poll_prof),outcome=outcome)


def main():
    before=hashes();case=smoke.Case()
    report=dict(scope='career0真实双Coordinator/ReplaySession/socketpair/临时Store；原始公开地图 point888、正式172入口；先在独立临时角色完整热身两个技能，再新建干净临时角色，各取一次完整request与iter_replies。cProfile在owner线程执行，含采样开销；并行其他回归，不代表客户端自然延迟。',source_before=before)
    try:
        case.ready(0)
        report['warmup']=[case.one(18110001,'上善',False,700),case.one(18108001,'和光同尘',True,710)]
        if not all(v['accepted']['accepted']for v in report['warmup']):raise AssertionError('热身技能被拒绝')
        case.doCleanups();case=smoke.Case();case.ready(0)
        no_target=sample(case,18110001,'上善',False,701)
        damage=sample(case,18108001,'和光同尘',True,711)
        report.update(samples=[no_target,damage],ok=True)
    except BaseException as error:
        report.update(ok=False,error=repr(error));raise
    finally:
        try:case.doCleanups()
        finally:
            report['source_after']=hashes();report['changed_sources']=[n for n in before if before[n]!=report['source_after'][n]]
            (OUT/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf8')
    print(json.dumps({'ok':report['ok'],'changed_sources':report['changed_sources'],'samples':[(s['name'],s['request_ms'],s['poll_ms'],s['outcome']['accepted'])for s in report['samples']]},ensure_ascii=False))


if __name__=='__main__':main()
