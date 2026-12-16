"""临时真实双 Coordinator 上善：热身后少量请求及轮询样本。"""
from pathlib import Path
import argparse,hashlib,json,pickle,statistics,sys,time,types
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--label',required=True)
parser.add_argument('--original',action='store_true');ARGS=parser.parse_args()
SOURCE=CORE/'static/skill_semantics/youyu_profile_copy_20261116/fashion_youyu_effects.before.py'if ARGS.original else CORE/'fashion_youyu_effects.py'
if ARGS.original:
    module=types.ModuleType('fashion_youyu_effects');module.__file__=str(CORE/'fashion_youyu_effects.py')
    sys.modules['fashion_youyu_effects']=module
    exec(compile(SOURCE.read_bytes(),module.__file__,'exec'),module.__dict__)
from static.skill_semantics.probe_youyu_coordinator_lock import PlayerCombatSessionTests,skill_request,drain,hashes


def outcome(a,case,packets):
    def read():
        state=a.e.state['career_semantics']['0']['statuses']['shangshan_guard']
        guard={k:v for k,v in state.items()if k!='until'};guard['lifetime']=round(state['until']-case.now,6)
        phases=[dict(kind=v['kind'],skill=v['skill'],done=v.get('done',False))for v in a.e.issued.values()]
        return dict(last_result=a.e.last_result,generation=a.e.generation,guard=guard,
            powers={str(k):list(v)for k,v in a.effect.powers.items()},
            rng_sha256=hashlib.sha256(pickle.dumps(a.c.world_mobs.rng.getstate(),protocol=5)).hexdigest(),
            phase_count=len(phases),phases=phases,packet_mids=[p['mid']for p in packets],
            packet_sha256=[p['sha256']for p in packets],
            cost_commits=sum(name=='career_world_entry_cost_committed'for name,v in a.events))
    return a.call(read)


def main():
    args=ARGS
    folder=CORE/'static/skill_semantics/youyu_profile_copy_20261116';folder.mkdir(exist_ok=True)
    before=hashes();case=PlayerCombatSessionTests();samples=[];report={}
    try:
        case.setUp();a=case.a;b=case.b
        for owner in(a,b):
            def bind_clock():
                owner.c.active[1].power4.clock=lambda:case.now;owner.c.active[1].power4.reset()
            owner.call(bind_clock)
        a.dispatch(skill_request(18110001,80,0,actor=a.role['actor_id'],direction=0.));case.flush(2)
        if not a.call(lambda:a.e.last_result['accepted']):raise AssertionError('warmup rejected')
        for index in range(3):
            # 时钟跳过完整冷却后，双方按新位置重新发布快照，再正常轮询。
            case.now+=40
            for owner in(a,b):owner.call(owner.sample)
            for owner in(a,b):owner.call(owner.c.fashion_youyu.publish_current)
            case.flush(2)
            def measure():
                raw=skill_request(18110001,81+index,0,actor=a.role['actor_id'],direction=0.)
                start=time.perf_counter_ns();packets=drain(a,a.replay.respond(raw));request_end=time.perf_counter_ns()
                packets.extend(drain(a,a.c.iter_replies()));end=time.perf_counter_ns()
                return dict(request_ms=(request_end-start)/1e6,poll_ms=(end-request_end)/1e6,total_ms=(end-start)/1e6),packets
            measured,packets=a.call(measure);measured['outcome']=outcome(a,case,packets)
            if not measured['outcome']['last_result']['accepted']:raise AssertionError(measured['outcome'])
            samples.append(measured)
        report=dict(ok=True,label=args.label,samples=samples,capture_source=str(SOURCE),
            capture_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
            summary={field:dict(min=min(v[field]for v in samples),median=statistics.median(v[field]for v in samples),max=max(v[field]for v in samples))for field in('request_ms','poll_ms','total_ms')},
            scope='真实Coordinator/ReplaySession/临时Store/socketpair；上善普通172+一次iter_replies，socket实际发送接收；三次热身后样本。包含杀意ticker的模拟时钟一致。--original仅在独立进程导入保存的原capture模块，未改工作区生产文件。全量回归同时运行，样本仅供当前路径对照，不代表客户端体验或稳定总体提速。')
    finally:
        case.doCleanups();report.update(source_before=before,source_after=hashes())
        report['changed_sources']=[name for name,sha in before.items()if report['source_after'][name]!=sha]
        (folder/(args.label+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(label=args.label,summary=report['summary'],changed_sources=report['changed_sources']),ensure_ascii=False))


if __name__=='__main__':main()
