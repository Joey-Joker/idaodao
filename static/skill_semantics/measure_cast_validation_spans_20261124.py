"""Measure warm accepted-cast validation spans in the real dual-Entry fixture."""
import contextvars
import json
import statistics
import time
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'static')]

import fashion_youyu_effects
import native_player_combat_relation
import native_entry_skills
from measure_warm_cast_latency_20261124 import (
    accepted, advance_cooldown, instrument, settle, source_manifest, transfer_for,
)
from native_player_combat_skills import HEGUANG
from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests
from static.world_mobs.test_world_mob_runtime import request as skill_request

SAMPLES = 10
current_sample = contextvars.ContextVar('cast_measurement_sample', default=None)
observations = {name: [] for name in ('snapshot_signature', 'profile_signature', 'relation_validation', 'entry_plan')}


def timed(category, function):
    def call(*args, **kwargs):
        sample = current_sample.get()
        start = time.perf_counter_ns()
        try:
            return function(*args, **kwargs)
        finally:
            if sample is not None:
                observations[category].append((sample, time.perf_counter_ns() - start))
    return call


def summary(samples):
    values = sorted(samples)
    return dict(count=len(values), p50_ms=round(statistics.median(values), 4),
                p95_ms=round(values[min(len(values)-1, int(len(values)*.95))], 4),
                max_ms=round(values[-1], 4))


def main():
    test = PlayerCombatSessionTests(
        'test_original_duel_real_default_commits_receiver_hp_and_source_yin_dingli_once')
    test.setUp(careers=(0, 0))
    try:
        test.duel()
        source, target = test.a, test.b
        instrument(source)
        instrument(target)
        original_signature = fashion_youyu_effects._snapshot_hash
        original_profile_signature = fashion_youyu_effects._profile_hash
        original_relation_validate = native_player_combat_relation.Relations.validate
        original_entry_plan = native_entry_skills.EntrySkills.plan
        fashion_youyu_effects._snapshot_hash = timed('snapshot_signature', original_signature)
        fashion_youyu_effects._profile_hash = timed('profile_signature', original_profile_signature)
        native_player_combat_relation.Relations.validate = timed('relation_validation', original_relation_validate)
        native_entry_skills.EntrySkills.plan = timed('entry_plan', original_entry_plan)

        raw = skill_request(HEGUANG, 7100, target.e.actor, actor=source.e.actor, direction=0.0)
        source.dispatch(raw)
        accepted(source, HEGUANG, 7100)
        initial = target.call(lambda: target.store.state.powers[0][0])
        settle(test, HEGUANG, 7100, initial)
        advance_cooldown(test, HEGUANG)

        manifest_before = source_manifest()
        routes = []
        for index in range(SAMPLES):
            flow = 7101 + index
            sample = dict(index=index, flow=flow, spans={name: [] for name in observations})
            for values in observations.values():
                values.clear()

            respond = source.replay.respond

            def measured_respond(packet):
                token = current_sample.set(index)
                start = time.perf_counter_ns()
                try:
                    return respond(packet)
                finally:
                    sample['route_ms'] = round((time.perf_counter_ns() - start) / 1e6, 4)
                    current_sample.reset(token)

            source.replay.respond = measured_respond
            hp_before = target.call(lambda: target.store.state.powers[0][0])
            started = time.perf_counter_ns()
            try:
                replies = source.dispatch(skill_request(
                    HEGUANG, flow, target.e.actor, actor=source.e.actor, direction=0.0))
                sample['dispatch_ms'] = round((time.perf_counter_ns() - started) / 1e6, 4)
                accepted(source, HEGUANG, flow)
            finally:
                source.replay.respond = respond

            before_settle = time.perf_counter_ns()
            settle(test, HEGUANG, flow, hp_before)
            sample['settle_ms'] = round((time.perf_counter_ns() - before_settle) / 1e6, 4)
            job = transfer_for(test, flow)
            sample['immediate_responses'] = len(replies)
            sample['ack_accepted'] = bool(job and job.ack and job.ack.accepted)
            sample['target_hp_before'] = hp_before
            sample['target_hp_after'] = target.call(lambda: target.store.state.powers[0][0])
            for name, values in observations.items():
                sample['spans'][name] = [round(elapsed / 1e6, 4)
                                         for sample_id, elapsed in values if sample_id == index]
            routes.append(sample)
            if index + 1 < SAMPLES:
                advance_cooldown(test, HEGUANG)

        manifest_after = source_manifest()
        changed = sorted(path for path in manifest_before.keys() | manifest_after.keys()
                         if manifest_before.get(path) != manifest_after.get(path))
        categories = {}
        for name in observations:
            totals = [sum(sample['spans'][name]) for sample in routes]
            categories[name] = dict(total_calls=sum(len(sample['spans'][name]) for sample in routes),
                                    calls_per_sample=[len(sample['spans'][name]) for sample in routes],
                                    milliseconds_per_sample=[round(value, 4) for value in totals],
                                    **summary(totals))

        report = dict(
            schema='warm-cast-validation-spans-v1',
            date='2026-11-24',
            career='真武', skill=HEGUANG,
            fixture='PlayerCombatSessionTests dual socket-owner connections, real EntrySkills and player-combat route/Store',
            samples_requested=SAMPLES, samples=routes,
            route_ms=summary([sample['route_ms'] for sample in routes]),
            dispatch_ms=summary([sample['dispatch_ms'] for sample in routes]),
            measured_inclusive_categories=categories,
            categories_overlap=True,
            timing_note='Perf-counter wrappers run only inside source replay.respond. _profile_hash is nested within snapshot signatures and relation validation; snapshot signatures are nested within relation validation. Categories are inclusive and must not be summed. Plan is measured separately.',
            all_samples_accepted=all(row['ack_accepted'] and row['target_hp_after'] < row['target_hp_before'] for row in routes),
            manifest_files=len(manifest_before),
            manifest_sha256_before=__import__('hashlib').sha256(
                json.dumps(manifest_before, sort_keys=True, separators=(',', ':')).encode()).hexdigest(),
            manifest_sha256_after=__import__('hashlib').sha256(
                json.dumps(manifest_after, sort_keys=True, separators=(',', ':')).encode()).hexdigest(),
            manifest_changed_files=changed,
            manifest_stable=not changed,
            scope='Successful warm offline route timing only. Settle and mock-clock cooldown advancement are recorded separately, not included as input response. No keyboard, external RTT, game client render or animation measured.',
        )
        output = Path(__file__).with_name('cast_validation_spans_20261124.json')
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
        print(json.dumps({key: report[key] for key in
                          ('samples_requested', 'all_samples_accepted', 'route_ms',
                           'measured_inclusive_categories', 'manifest_stable', 'manifest_changed_files')},
                         ensure_ascii=False))
        if len(routes) != SAMPLES or not report['all_samples_accepted'] or changed:
            raise SystemExit('Measurement acceptance or source stability check failed')
    finally:
        test.doCleanups()


if __name__ == '__main__':
    main()
