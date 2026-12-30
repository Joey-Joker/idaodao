"""Measure achievement recomputation during repeated warm real-owner PvP hits."""
from pathlib import Path
import json
import sys
import time

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from achievement_progress import Conditions
from measure_warm_cast_latency_20261124 import (
    HEGUANG, PlayerCombatSessionTests, advance_cooldown, cast, instrument,
    source_manifest,
)
from native_achievements import Achievements


def timed_method(original, rows, label, actor_id):
    def call(self, *args, **kwargs):
        start = time.perf_counter_ns()
        cpu = time.thread_time_ns()
        try:
            return original(self, *args, **kwargs)
        finally:
            rows.append(dict(owner=actor_id(self), method=label,
                             wall_ms=round((time.perf_counter_ns() - start) / 1e6, 3),
                             thread_cpu_ms=round((time.thread_time_ns() - cpu) / 1e6, 3)))
    return call


def main():
    test = PlayerCombatSessionTests()
    test.setUp()
    rows = []
    old_sync, old_values, old_ready = Achievements.sync, Conditions.values, Conditions.ready
    Achievements.sync = timed_method(old_sync, rows, 'Achievements.sync',
                                     lambda self: self.c.role['actor_id'])
    Conditions.values = timed_method(old_values, rows, 'Conditions.values',
                                     lambda self: self.role['actor_id'])
    Conditions.ready = timed_method(old_ready, rows, 'Conditions.ready',
                                    lambda self: self.role['actor_id'])
    try:
        test.duel()
        for owner in (test.a, test.b):
            instrument(owner)
        warmup = cast(test, HEGUANG, 3900, warmup=True)
        advance_cooldown(test, HEGUANG)
        before_sources = source_manifest()
        samples = []
        for flow, sync_due in ((3901, True), (3902, False), (3903, True),
                               (3904, False), (3905, True)):
            for owner in (test.a, test.b):
                next_sync = 0 if sync_due else time.monotonic() + 3600
                owner.call(lambda owner=owner, next_sync=next_sync:
                           setattr(owner.c.achievements, 'next_sync', next_sync))
            rows.clear()
            outcome = cast(test, HEGUANG, flow)
            samples.append(dict(sync_due=sync_due, **outcome, achievement_calls=list(rows)))
            if flow != 3905:
                advance_cooldown(test, HEGUANG)
        after_sources = source_manifest()
        changed_sources = sorted(path for path in before_sources
                                 if before_sources[path] != after_sources.get(path))
        newly_loaded_sources = sorted(after_sources.keys() - before_sources.keys())
        data = dict(date='2026-11-24',
                    scope='Successful offline dual-connection Entry/receiver-Store hit; no keyboard, external RTT or client animation.',
                    sync_policy='Force the next achievement sync due for both owners before every warm sample; preserves all sync computation.',
                    warmup=warmup, samples=samples,
                    source_stable=not changed_sources,
                    changed_sources=changed_sources, newly_loaded_sources=newly_loaded_sources,
                    source_manifest_before=before_sources, source_manifest_after=after_sources,
                    source_manifest_sha256=__import__('hashlib').sha256(
                        json.dumps(before_sources, sort_keys=True, separators=(',', ':')).encode()).hexdigest())
        target = CORE / 'static/skill_semantics/achievement_poll_cost_warm_20261124.json'
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', 'utf8')
        print(json.dumps(dict(path=str(target), samples=samples,
                             changed_sources=changed_sources, newly_loaded_sources=newly_loaded_sources,
                             source_stable=data['source_stable']), ensure_ascii=False))
    finally:
        Achievements.sync, Conditions.values, Conditions.ready = old_sync, old_values, old_ready
        test.doCleanups()


if __name__ == '__main__':
    main()
