"""真实临时 Coordinator 从完整172解析后至首次15F写完的同步CPU采样。"""
from pathlib import Path
import cProfile,hashlib,json,pstats,sys,time

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.skill_semantics import probe_career_coordinator_smoke as smoke
from static.skill_semantics import test_player_combat_session as session

OUT=CORE/'static/skill_semantics/first_ack_profile_20261116'


def label(key):
    path,line,name=key
    if str(path).startswith(str(CORE)):path=Path(path).relative_to(CORE).as_posix()
    return f'{path}:{line}:{name}'


def stats(profiler):
    source=pstats.Stats(profiler)
    rows=[]
    for key,(primitive,calls,self_time,cumulative,callers) in source.stats.items():
        rows.append(dict(function=label(key),calls=calls,primitive_calls=primitive,self_ms=self_time*1000,
            cumulative_ms=cumulative*1000,callers=[dict(function=label(k),calls=v[1],self_ms=v[2]*1000,cumulative_ms=v[3]*1000)
                for k,v in sorted(callers.items(),key=lambda item:item[1][3],reverse=True)]))
    return dict(total_ms=source.total_tt*1000,total_calls=source.total_calls,
        rows=sorted(rows,key=lambda row:row['cumulative_ms'],reverse=True))


def sample(case,root,name,targeted,flow,record):
    owner=case.b if targeted else case.a
    target=owner.call(lambda:next(a for a,m in owner.c.world_mobs.state['mobs'].items()if m['point_id']=='888'))if targeted else 0
    raw=session.skill_request(root,flow,target,actor=owner.role['actor_id'],direction=0.)
    profiler=cProfile.Profile();timing={}
    def invoke():
        start=time.perf_counter_ns()
        if record:profiler.enable()
        try:
            packets=list(owner.replay.respond(raw)or())
            timing['respond_ms']=(time.perf_counter_ns()-start)/1e6
            for packet in packets:
                session.LocalServer._send_response(None,owner.server,packet,owner.replay)
                if int.from_bytes(packet[4:8],'big')==0x15f and 'first_15f_ms'not in timing:
                    timing['first_15f_ms']=(time.perf_counter_ns()-start)/1e6
                    if record:profiler.disable()
            return packets
        finally:
            if record:profiler.disable()
    opening=owner.call(invoke)
    for packet in opening:
        received=owner.receive()
        if received!=bytes(packet):raise AssertionError('原socket输出与handler返回不同')
    accepted=owner.call(lambda:dict(owner.e.last_result))
    if not accepted.get('accepted')or'first_15f_ms'not in timing:raise AssertionError((accepted,timing))
    row=dict(root=root,name=name,targeted=targeted,actor=owner.role['actor_id'],flow=flow,target=target,
        timing=timing,accepted=accepted,opening_mids=[int.from_bytes(p[4:8],'big')for p in opening],
        packet_sha256=hashlib.sha256(b''.join(bytes(p)for p in opening)).hexdigest())
    if record:
        profiler.dump_stats(OUT/(name+'.pstats'));row['profile']=stats(profiler)
    return row


def main():
    OUT.mkdir(exist_ok=True);before=smoke.hashes();case=smoke.Case()
    report=dict(scope='完整172已解析；真实双Coordinator、ReplaySession、各自owner线程、临时Store、原公开地图10011 point888与socketpair；合成地形。采样包含respond与首个15F之前的全部真实发送/response_sent，不包含recv、FrameReader、服务日志和物理按键/渲染。cProfile有额外开销，非自然延迟。',source_before=before)
    try:
        case.ready(0)
        report['warmup']=[sample(case,18110001,'上善',False,820,False),sample(case,18108001,'和光同尘',True,821,False)]
        case.doCleanups();case=smoke.Case();case.ready(0)
        report['samples']=[sample(case,18110001,'上善',False,830,True),sample(case,18108001,'和光同尘',True,831,True)]
        report['ok']=True
    except BaseException as error:
        report.update(ok=False,error=repr(error));raise
    finally:
        try:case.doCleanups()
        finally:
            report['source_after']=smoke.hashes()
            report['changed_sources']=[n for n in before if before[n]!=report['source_after'].get(n)]
            (OUT/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf8')
    print(json.dumps(dict(ok=report['ok'],changed_sources=report['changed_sources'],samples=[dict(name=s['name'],timing=s['timing'],total_ms=s['profile']['total_ms'])for s in report['samples']]),ensure_ascii=False))


if __name__=='__main__':main()
