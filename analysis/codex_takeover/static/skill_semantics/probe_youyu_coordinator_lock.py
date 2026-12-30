"""真实双 Coordinator 普通真武技能的全局锁事件探针及单次热身后采样。"""
from pathlib import Path
import cProfile,concurrent.futures,hashlib,json,pstats,sys,threading,time,traceback
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests,skill_request,LocalServer

OUT=CORE/'static/skill_semantics/youyu_coordinator_lock_20261116'
SOURCES=('career_session.py','fashion_youyu_cast.py','fashion_youyu_transaction.py',
         'fashion_youyu_effects.py','native_entry_world.py','native_gameplay.py',
         'static/skill_semantics/test_player_combat_session.py')


def hashes():return {name:hashlib.sha256((CORE/name).read_bytes()).hexdigest()for name in SOURCES}


def summarize(owner):
    return owner.call(lambda:dict(last_result=owner.e.last_result,entry_generation=owner.e.generation,
        active_statuses=owner.e.state.get('career_semantics',{}).get('0',{}).get('statuses',{}),
        cooldowns=owner.c.world_mobs.cooldowns,store_sha256=hashlib.sha256(owner.store.path.read_bytes()).hexdigest(),
        powers={str(k):list(v)for k,v in owner.effect.powers.items()},
        cost_commits=[v for name,v in owner.events if name=='career_world_entry_cost_committed']))


def drain(owner,packets):
    out=[]
    for packet in packets or():
        LocalServer._send_response(None,owner.server,packet,owner.replay)
        raw=owner.receive()
        if raw!=bytes(packet):raise AssertionError('actual socket bytes mismatch')
        out.append(dict(mid=int.from_bytes(raw[4:8],'big'),size=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    return out


def main():
    OUT.mkdir(exist_ok=True);before=hashes();result=dict(source_before=before,scope=
        '临时存档，两个真实 Coordinator / ReplaySession / socketpair，各自 owner 线程；原始172请求和正式技能路径。人工等待仅证明锁边界，不代表自然延迟。一次 cProfile 含自身开销，不作正常耗时/提速承诺。')
    case=PlayerCombatSessionTests();events=[];release=threading.Event();entered=threading.Event();b_started=threading.Event();b_callback=threading.Event()
    def mark(name):events.append(dict(name=name,thread=threading.get_ident(),at_ns=time.perf_counter_ns()))
    try:
        case.setUp();a,b=case.a,case.b
        result['threads']=dict(a=a.thread.ident,b=b.thread.ident,main=threading.get_ident())
        # 完整路径热身，不计入采样。上善是真实无选中目标防守技能。
        warm=skill_request(18110001,70,0,actor=a.role['actor_id'],direction=0.)
        a.dispatch(warm);case.flush(2);result['warmup']=summarize(a)
        if not result['warmup']['last_result']['accepted']:raise AssertionError(result['warmup'])
        case.now+=40
        for owner in(a,b):owner.call(owner.sample)
        for owner in(a,b):owner.call(owner.c.fashion_youyu.publish_current)
        case.flush(2)
        original_commit=a.store._commit;original_complete=b.c._complete_request
        def gated_commit(draft):
            mark('a_actual_store_commit_enter');result['a_commit_owns_registry_lock']=case.registry.lock._is_owned();entered.set()
            if not release.wait(15):raise AssertionError('event gate release timeout')
            mark('a_actual_store_commit_release');return original_commit(draft)
        def tracked_complete(*args):
            mark('b_actual_complete_request_enter');b_callback.set();return original_complete(*args)
        def run_a():
            mark('a_request_start')
            packets=a.replay.respond(skill_request(18110001,71,0,actor=a.role['actor_id'],direction=0.))
            mark('a_request_return');return packets
        def run_b():
            mark('b_request_start');b_started.set()
            packets=b.replay.respond(skill_request(18110001,72,0,actor=b.role['actor_id'],direction=0.))
            mark('b_request_return');return packets
        fa=concurrent.futures.Future();fb=concurrent.futures.Future()
        with patch.object(a.store,'_commit',gated_commit),patch.object(b.c,'_complete_request',tracked_complete):
            a.inbox.put((run_a,fa))
            if not entered.wait(15):raise AssertionError(('actual A Store gate not reached',fa.result(timeout=1)))
            b.inbox.put((run_b,fb))
            if not b_started.wait(5):raise AssertionError('B owner request not scheduled')
            result['b_callback_entered_while_a_store_waiting']=b_callback.wait(.25)
            result['b_request_finished_while_a_store_waiting']=fb.done()
            mark('main_releases_store_gate');release.set()
            pa=fa.result(timeout=30);pb=fb.result(timeout=30)
        result['event_probe_packets']=dict(a=a.call(lambda:drain(a,pa)),b=b.call(lambda:drain(b,pb)))
        case.flush(2);result['event_probe_outcomes']=dict(a=summarize(a),b=summarize(b));result['events']=events
        if result['b_callback_entered_while_a_store_waiting']or result['b_request_finished_while_a_store_waiting']:
            raise AssertionError('expected current shared-lock serialization not observed')
        if not all(row['last_result']['accepted']for row in result['event_probe_outcomes'].values()):
            raise AssertionError(result['event_probe_outcomes'])
        # 按正式时钟流逝结束冷却；重采样位置后再采集一次完整请求+轮询。
        case.now+=40
        for owner in(a,b):owner.call(owner.sample)
        for owner in(a,b):owner.call(owner.c.fashion_youyu.publish_current)
        case.flush(2)
        profiler=cProfile.Profile();profile_packets=[]
        def profiled_request():
            return drain(a,a.replay.respond(skill_request(18110001,73,0,actor=a.role['actor_id'],direction=0.)))
        def profiled_poll():return drain(a,a.c.iter_replies())
        def profile_once():
            start=time.perf_counter_ns();profiler.enable()
            try:
                profile_packets.extend(profiled_request());profile_packets.extend(profiled_poll())
            finally:profiler.disable()
            return (time.perf_counter_ns()-start)/1e6
        result['profile_wall_ms']=a.call(profile_once)
        profiler.dump_stats(OUT/'coordinator_request_poll.pstats')
        stats=pstats.Stats(profiler);rows=[]
        for (filename,line,name),(primitive,calls,own,total,callers)in stats.stats.items():
            path=Path(filename)
            if path.is_absolute()and path.is_relative_to(CORE):filename=str(path.relative_to(CORE)).replace('\\','/')
            rows.append(dict(function=f'{filename}:{line}:{name}',primitive_calls=primitive,calls=calls,self_ms=own*1000,cumulative_ms=total*1000))
        result['profile']=dict(total_calls=stats.total_calls,total_ms=stats.total_tt*1000,
            cumulative=sorted(rows,key=lambda v:v['cumulative_ms'],reverse=True)[:45],
            self_time=sorted(rows,key=lambda v:v['self_ms'],reverse=True)[:30],
            youyu=[v for v in rows if 'fashion_youyu_'in v['function']or v['function'].endswith(':profiled_request')or v['function'].endswith(':profiled_poll')])
        result['profile_packets']=profile_packets;result['profile_outcome']=summarize(a)
        if not result['profile_outcome']['last_result']['accepted']:raise AssertionError(result['profile_outcome'])
        result['ok']=True
    except BaseException:
        result['ok']=False;result['error']=traceback.format_exc();raise
    finally:
        release.set();case.doCleanups();result['source_after']=hashes()
        result['changed_sources']=[name for name,sha in before.items()if result['source_after'][name]!=sha]
        (OUT/'probe.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf8')
        print(json.dumps({key:result[key]for key in('ok','changed_sources','error','profile_wall_ms','a_commit_owns_registry_lock','b_callback_entered_while_a_store_waiting','b_request_finished_while_a_store_waiting')if key in result},ensure_ascii=False))


if __name__=='__main__':main()
