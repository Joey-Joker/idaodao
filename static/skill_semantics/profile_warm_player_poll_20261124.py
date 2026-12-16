"""Profile one warm successful cast without changing the owner polling order."""
from pathlib import Path
import cProfile
import io
import json
import pstats
import sys
import time

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from measure_warm_cast_latency_20261124 import (
    HEGUANG, PlayerCombatSessionTests, accepted, advance_cooldown, cast,
    instrument, settle, skill_request, source_manifest,
)


def rendered(profile):
    output = io.StringIO()
    pstats.Stats(profile, stream=output).sort_stats('cumulative').print_stats(35)
    return output.getvalue()


def main():
    test = PlayerCombatSessionTests()
    test.setUp()
    try:
        test.duel()
        for owner in (test.a, test.b):
            instrument(owner)
        cast(test, HEGUANG, 3701, warmup=True)
        advance_cooldown(test, HEGUANG)
        before = source_manifest()
        records = {}
        for label, owner in (('source', test.a), ('target', test.b)):
            profile = cProfile.Profile()
            records[label] = dict(profile=profile, calls=[], cpu=[])
            original = owner.c.iter_replies

            def observed(*, original=original, record=records[label]):
                iterator = original()
                while True:
                    start = time.perf_counter_ns()
                    cpu = time.thread_time_ns()
                    record['profile'].enable()
                    try:
                        packet = next(iterator)
                    except StopIteration:
                        return
                    finally:
                        record['profile'].disable()
                        record['calls'].append((time.perf_counter_ns() - start) / 1e6)
                        record['cpu'].append((time.thread_time_ns() - cpu) / 1e6)
                    yield packet

            owner.call(lambda owner=owner, observed=observed: setattr(owner.c, 'iter_replies', observed))
        hp_before = test.b.call(lambda: test.b.store.state.powers[0][0])
        request = skill_request(HEGUANG, 3702, test.b.e.actor, actor=test.a.e.actor, direction=0.0)
        route_profile = cProfile.Profile()
        responses = test.a.call(lambda: route_profile.runcall(test.a.replay.respond, request))
        for packet in responses or ():
            test.a.send(packet)
        accepted(test.a, HEGUANG, 3702)
        outcome = settle(test, HEGUANG, 3702, hp_before)
        after = source_manifest()
        output = dict(
            date='2026-11-24',
            scope='Warm offline dual socket owner cast; profiling changes wall times. No client input/rendering measured.',
            outcome=outcome,
            route_profile=rendered(route_profile),
            polls={label: dict(calls_ms=value['calls'], thread_cpu_ms=value['cpu'],
                               profile=rendered(value['profile'])) for label, value in records.items()},
            sources_before=before,
            sources_after=after,
            source_stable=before == after,
        )
        target = CORE / 'static/skill_semantics/warm_player_poll_profile_20261124.json'
        target.write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n', 'utf8')
        print(json.dumps(dict(path=str(target), source_stable=output['source_stable'], outcome=outcome,
                             polls={label: dict(total_ms=sum(value['calls']), cpu_ms=sum(value['cpu']),
                                                calls=len(value['calls'])) for label, value in records.items()}), ensure_ascii=False))
    finally:
        test.doCleanups()


if __name__ == '__main__':
    main()
