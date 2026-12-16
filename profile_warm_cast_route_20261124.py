"""Profile only repeated accepted cast routes in the dual-owner offline fixture."""
import cProfile
import json
import pstats
from pathlib import Path

from measure_warm_cast_latency_20261124 import (
    CORE, HEGUANG, TANGMEN_XINGYU, PlayerCombatSessionTests,
    advance_cooldown, cast, instrument, source_manifest,
)


def measure(name, careers, skill, base_flow, delay=0):
    test = PlayerCombatSessionTests()
    test.setUp(careers=careers)
    try:
        test.duel()
        for owner in (test.a, test.b):
            instrument(owner)
        warmup = cast(test, skill, base_flow, warmup=True, simulated_delay=delay)
        advance_cooldown(test, skill)
        original = test.a.replay.respond
        profile = cProfile.Profile()

        def profiled(raw):
            return profile.runcall(original, raw)

        test.a.replay.respond = profiled
        before = source_manifest()
        samples = []
        for flow in range(base_flow + 1, base_flow + 4):
            samples.append(cast(test, skill, flow, simulated_delay=delay))
            if flow < base_flow + 3:
                advance_cooldown(test, skill)
        after = source_manifest()
        stats = pstats.Stats(profile)
        rows = []
        for (filename, line, function), (primitive, calls, own, cumulative, callers) in stats.stats.items():
            path = Path(filename)
            if path.is_absolute():
                try:
                    filename = str(path.relative_to(CORE))
                except ValueError:
                    pass
            rows.append(dict(file=filename, line=line, function=function,
                             primitive_calls=primitive, calls=calls,
                             self_ms=round(own * 1000, 3),
                             cumulative_ms=round(cumulative * 1000, 3)))
        changed = sorted(path for path in before if before[path] != after.get(path))
        return dict(career=name, skill=skill, warmup=warmup, samples=samples,
                    source_stable=not changed, changed_sources=changed,
                    source_manifest_before=before, source_manifest_after=after,
                    top_cumulative=sorted(rows, key=lambda row: -row['cumulative_ms'])[:45],
                    top_self=sorted(rows, key=lambda row: -row['self_ms'])[:25])
    finally:
        test.doCleanups()


if __name__ == '__main__':
    data = dict(date='2026-11-24',
                scope='cProfile in the source owner thread around replay.respond only; offline fixture, no client input or network RTT.',
                careers=[measure('真武', (0, 0), HEGUANG, 4100),
                         measure('唐门', (4, 0), TANGMEN_XINGYU, 4200, 0.65)])
    target = CORE / 'static/skill_semantics/warm_cast_route_profile_20261124.json'
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', 'utf8')
    print(json.dumps(dict(path=str(target), careers=[
        {key: row[key] for key in ('career', 'source_stable', 'changed_sources', 'samples', 'top_cumulative', 'top_self')}
        for row in data['careers']]), ensure_ascii=False))
