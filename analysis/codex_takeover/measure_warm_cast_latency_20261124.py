"""Measure warm, successful player casts in the real dual-Entry offline fixture.

Run from any directory with the workspace Python: python measure_warm_cast_latency_20261124.py
The script writes its JSON measurements beside itself; the Markdown report is separate.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

CORE = Path(__file__).resolve().parent
sys.path[:0] = [str(CORE), str(CORE / "static")]

from native_dungeon_damage import skill_metadata
from native_player_combat_skills import HEGUANG, TANGMEN_XINGYU
from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests
from static.world_mobs.test_world_mob_runtime import request as skill_request


def source_manifest():
    files = {}
    for module in tuple(sys.modules.values()):
        filename = getattr(module, "__file__", None)
        if not filename or not filename.endswith(".py"):
            continue
        path = Path(filename).resolve()
        try:
            relative = path.relative_to(CORE)
        except ValueError:
            continue
        if path.is_file():
            files[str(relative)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def instrument(owner):
    owner._latency_routes = []
    owner._latency_polls = []
    respond = owner.replay.respond

    def timed_respond(raw):
        start = time.perf_counter_ns()
        try:
            return respond(raw)
        finally:
            owner._latency_routes.append((time.perf_counter_ns() - start) / 1e6)

    owner.replay.respond = timed_respond
    pump = owner.pump

    def timed_pump():
        start = time.perf_counter_ns()
        try:
            return pump()
        finally:
            owner._latency_polls.append((time.perf_counter_ns() - start) / 1e6)

    owner.pump = timed_pump


def accepted(owner, skill, flow):
    result = owner.call(lambda: owner.e.last_result)
    if (result is None or result.get("accepted") is not True
            or result.get("spell") != skill or result.get("flow") != flow):
        raise AssertionError(f"cast {flow} was not accepted: {result!r}; {owner.events[-8:]!r}")
    return result


def transfer_for(test, flow):
    jobs = [job for job in test.service.transfers.jobs.values()
            if job.request.payload["source"]["facts"].get("flow") == flow]
    return jobs[-1] if jobs else None


def settle(test, skill, flow, target_hp_before, *, simulated_delay=0.0):
    source, target = test.a, test.b
    source._latency_polls.clear()
    target._latency_polls.clear()
    settle_start = time.perf_counter_ns()
    if simulated_delay:
        # Advance only the fixture's mock game clock; this is not a wall-clock wait.
        test.advance(simulated_delay)
    for _ in range(10):
        job = transfer_for(test, flow)
        hp = target.call(lambda: target.store.state.powers[0][0])
        if hp < target_hp_before and job is not None and job.ack is not None and job.ack.accepted:
            break
        test.flush(1)
    job = transfer_for(test, flow)
    hp_after = target.call(lambda: target.store.state.powers[0][0])
    if not (hp_after < target_hp_before and job is not None and job.ack is not None
            and job.ack.accepted):
        raise AssertionError(f"cast {flow} did not settle as a successful hit: "
                             f"hp={target_hp_before}->{hp_after}, job={job!r}")
    return {
        "simulated_action_delay_ms": round(simulated_delay * 1000, 3),
        "settle_elapsed_ms": round((time.perf_counter_ns() - settle_start) / 1e6, 3),
        "poll_source_ms": [round(value, 3) for value in source._latency_polls],
        "poll_target_ms": [round(value, 3) for value in target._latency_polls],
        "poll_source_total_ms": round(sum(source._latency_polls), 3),
        "poll_target_total_ms": round(sum(target._latency_polls), 3),
        "poll_calls": len(source._latency_polls) + len(target._latency_polls),
        "target_hp_before": target_hp_before,
        "target_hp_after": hp_after,
        "transfer_status": job.status,
        "transfer_ack_accepted": job.ack.accepted,
    }


def cast(test, skill, flow, *, warmup=False, simulated_delay=0.0):
    source, target = test.a, test.b
    before_hp = target.call(lambda: target.store.state.powers[0][0])
    request = skill_request(skill, flow, target.e.actor, actor=source.e.actor, direction=0.0)
    source._latency_routes.clear()
    source._latency_polls.clear()
    target._latency_polls.clear()
    start = time.perf_counter_ns()
    replies = source.dispatch(request)
    dispatch_ms = (time.perf_counter_ns() - start) / 1e6
    route_ms = source._latency_routes[-1] if len(source._latency_routes) == 1 else None
    accepted(source, skill, flow)
    settled = settle(test, skill, flow, before_hp, simulated_delay=simulated_delay)
    return {
        "skill": skill,
        "flow": flow,
        "warmup_only": warmup,
        "accepted": True,
        "dispatch_ms": round(dispatch_ms, 3),
        "route_ms": round(route_ms, 3) if route_ms is not None else None,
        "dispatch_response_remainder_ms": round(dispatch_ms - route_ms, 3)
        if route_ms is not None else None,
        "route_count": len(source._latency_routes),
        "immediate_responses": len(replies),
        **settled,
    }


def advance_cooldown(test, skill):
    cooldown_ms = skill_metadata(skill, test.a.c.profile)["cooldown_ms"]
    # Keep each real owner/view fresh while advancing the deterministic mock clock.
    test.advance(max(cooldown_ms / 1000, 0.9) + 0.05)
    test.flush(1)
    return cooldown_ms


def measure_career(name, careers, skill, flows, *, simulated_delay=0.0):
    test = PlayerCombatSessionTests("test_original_duel_real_default_commits_receiver_hp_and_source_yin_dingli_once")
    test.setUp(careers=careers)
    try:
        test.duel()
        for owner in (test.a, test.b):
            instrument(owner)
        warmup = cast(test, skill, flows[0], warmup=True, simulated_delay=simulated_delay)
        cooldown_ms = advance_cooldown(test, skill)
        before = source_manifest()
        samples = []
        for flow in flows[1:]:
            samples.append(cast(test, skill, flow, simulated_delay=simulated_delay))
            if flow != flows[-1]:
                advance_cooldown(test, skill)
        after = source_manifest()
        changed = sorted(path for path in before.keys() | after.keys()
                         if before.get(path) != after.get(path))
        return {
            "career": name,
            "skill": skill,
            "cooldown_ms": cooldown_ms,
            "warmup": warmup,
            "samples": samples,
            "source_manifest_files": len(before),
            "source_manifest_sha256": hashlib.sha256(
                json.dumps(before, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest(),
            "source_fingerprint_unchanged": not changed,
            "changed_or_new_source_files": changed,
        }
    finally:
        test.doCleanups()


def main():
    data = {
        "date": "2026-11-24",
        "fixture": "PlayerCombatSessionTests; actual dual socket-owner threads, EntrySkills, player-combat relation and Store",
        "scope_note": "Local offline route and poll/settle only; no keyboard, game-client animation or external RTT measured.",
        "careers": [
            measure_career("真武", (0, 0), HEGUANG, (801, 802, 803)),
            measure_career("唐门", (4, 0), TANGMEN_XINGYU, (901, 902, 903), simulated_delay=0.65),
        ],
    }
    output = CORE / "skill_latency_warm_cast_measurement_20261124.json"
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(data, ensure_ascii=False, indent=2))
    print(f"saved: {output}")


if __name__ == "__main__":
    main()
