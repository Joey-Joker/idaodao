"""Profile only the accepted(raw) interval of the existing Daosheng fixture."""
from pathlib import Path
import cProfile, gc, hashlib, json, pstats, statistics, sys, time

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from static.skill_semantics.measure_skill_latency import digest, stamps
from static.skill_semantics.test_career_driver_parent import DriverParentTests


def run(number, profiled=False):
    case = DriverParentTests('test_daosheng_real_positive_parent_gives_one_append_hit_knockup_and_yang')
    f, r, e = case.ready()
    stage = 'route'
    commits = []
    commit = f.store._commit
    def measured_commit(state):
        start = time.perf_counter_ns()
        result = commit(state)
        commits.append(dict(stage=stage, ms=(time.perf_counter_ns()-start)/1e6))
        return result
    f.store._commit = measured_commit
    profiler = cProfile.Profile() if profiled else None
    gc.collect()
    try:
        start = time.perf_counter_ns()
        reply = f.route(18105001, 123)
        route = (time.perf_counter_ns()-start)/1e6
        stage = 'poll'
        start = time.perf_counter_ns()
        raw = f.skills.poll_replies()
        poll = (time.perf_counter_ns()-start)/1e6
        stage = 'accepted'
        start = time.perf_counter_ns()
        if profiler: profiler.enable()
        accepted = r.accepted(raw)
        if profiler: profiler.disable()
        hit = (time.perf_counter_ns()-start)/1e6
        reply.extend(accepted)
        hits = [v for name, v in f.events if name == 'dungeon_player_hit']
        assert e.last_result['accepted'] and len(hits) == 1, (e.last_result, hits)
        outcome = dict(hp=list(r.boss['hp']), dingli=list(r.boss['dingli']),
            powers={str(i):list(v) for i,v in f.effect.powers.items()},
            cooldowns={str(i):v for i,v in r.cooldowns.items()}, rng_sha256=digest(r.rng.getstate()),
            damage=[v['damage'] for v in hits], packet_sha256=hashlib.sha256(b''.join(reply)).hexdigest(),
            persisted_hp_matches=f.store.state.travel['instance']['hp'][str(r.boss['actor'])] == list(r.boss['hp']))
        result = dict(number=number, profiled=profiled, route_ms=route, poll_ms=poll, hit_ms=hit,
            commit_ms=commits, outcome=outcome, store_sha256=hashlib.sha256(f.store.path.read_bytes()).hexdigest())
        if profiler:
            stats = pstats.Stats(profiler)
            def label(key):
                filename, line, name = key
                try: filename = Path(filename).relative_to(CORE).as_posix()
                except ValueError: pass
                return f'{filename}:{line}({name})'
            result['profile'] = [dict(function=label(key), primitive_calls=value[0], calls=value[1],
                self_ms=value[2]*1000, cumulative_ms=value[3]*1000,
                callers=[dict(function=label(caller), calls=data[1], self_ms=data[2]*1000, cumulative_ms=data[3]*1000)
                    for caller,data in sorted(value[4].items(), key=lambda item:item[1][3], reverse=True)[:4]])
                for key,value in sorted(stats.stats.items(), key=lambda item:item[1][3], reverse=True)[:65]]
        return result
    finally:
        case.doCleanups()


if __name__ == '__main__':
    output = Path(sys.argv[1])
    if output.exists(): raise FileExistsError(output)
    DriverParentTests.setUpClass()
    before = stamps()
    for i in range(2): run(i)
    samples = [run(i) for i in range(8)]
    profiles = [run(i, True) for i in range(3)]
    current_path = CORE/'static/skill_semantics/skill_latency_current_20261123.json'
    current = json.loads(current_path.read_text(encoding='utf8'))
    baseline = current['samples'][0]['outcome']
    report = dict(scope='Same Daosheng 18105001 flow123 fixture as measure_skill_latency.sample; cProfile only accepted(raw)',
        source_before=before, source_after=stamps(), samples=samples, profiles=profiles,
        median_ms={key:statistics.median(s[key] for s in samples) for key in ('route_ms','poll_ms','hit_ms')},
        outcomes_equal_current=all(s['outcome']==baseline for s in samples+profiles),
        store_outcomes_equal=all(s['store_sha256']==samples[0]['store_sha256'] for s in samples+profiles))
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps({key:report[key] for key in ('median_ms','outcomes_equal_current','store_outcomes_equal')}, ensure_ascii=False))
    for row in profiles[1]['profile'][:30]:
        print(f"{row['cumulative_ms']:9.3f} cum {row['self_ms']:9.3f} self {row['calls']:6d} calls {row['function']}")
