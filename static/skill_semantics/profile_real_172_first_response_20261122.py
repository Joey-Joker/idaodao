"""Profile real 172 first responses through a loopback FrameReader and Entry path."""
from pathlib import Path
import argparse
from contextlib import ExitStack
from functools import wraps
import json
import statistics
import struct
import sys
import tempfile
import threading
import time
import socket
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from native_entry_skills import EntrySkills
from native_local_server import FrameReader, LocalServer, ReplaySession, wire
import native_purchase_store as purchase_store
import fashion_youyu_effects as youyu_effects
import native_player_combat_service as player_combat
from native_player_combat_relation import Relations
from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests
from static.world_mobs.test_world_mob_runtime import request as skill_request

NO_TARGET = 18110001
TARGET_ATTACK = 18108001
ROOT_DIR = CORE / "static" / "skill_semantics"


class Bridge:
    """Pass a loopback request to a real temporary Coordinator owner."""
    def __init__(self, owner, sample):
        self.owner = owner
        self.sample = sample
        self.closed = threading.Event()

    def handle_request(self, mid, inner):
        if mid != 0x172:
            return None
        self.sample["bridge_request_ns"] = time.perf_counter_ns()
        return self.owner.call(lambda: self.owner.replay.respond(inner))

    def response_sent(self, connection, packet):
        self.owner.call(lambda: self.owner.replay.response_sent(self.owner.server, packet))

    def next_skill_poll_delay(self):
        return None

    def iter_replies(self):
        return iter(())

    def close(self):
        self.closed.set()


def percentiles(rows, field):
    values = sorted(row[field] for row in rows)
    return dict(min=values[0], p50=statistics.median(values), max=values[-1])


def receive_frame(client):
    def take(size):
        data = bytearray()
        while len(data) < size:
            part = client.recv(size-len(data))
            if not part:
                raise AssertionError("connection ended before a complete response")
            data.extend(part)
        return data
    prefix = take(4)
    size = struct.unpack("<I", prefix)[0]
    return bytes(prefix + take(size))


def run(output, samples_per_kind, paired_signature_ab=False):
    candidate = CORE / "player_speed_candidate.dat"
    active = {"owner": None, "bridge": None, "sample": None}
    original_feed = FrameReader.feed
    original_respond = ReplaySession.respond
    original_entry = EntrySkills._handle_entry
    original_plan = EntrySkills.plan
    original_install = EntrySkills.install_entry
    original_send = LocalServer._send_response
    original_store_commit = purchase_store.PurchaseStore._commit
    original_replace_bytes = purchase_store._replace_purchase_bytes
    measurements = []
    send_recorded = threading.Event()

    def measure_call(original, label):
        @wraps(original)
        def timed(*args, **kwargs):
            sample = active["sample"]
            if sample is None or "entry_handle_start_ns" in sample:
                return original(*args, **kwargs)
            if label == "authorize" and sample.get("signature_mode") == "full_recheck":
                kwargs.pop("published_source_snapshot", None)
            before = time.perf_counter_ns()
            try:
                return original(*args, **kwargs)
            finally:
                sample.setdefault("pre_entry_calls", {}).setdefault(label, []).append(
                    (time.perf_counter_ns()-before)/1e6)
        return timed

    def feed(reader, chunk):
        sample = active["sample"]
        before = time.perf_counter_ns()
        frames = original_feed(reader, chunk)
        after = time.perf_counter_ns()
        if sample is not None:
            sample.setdefault("frame_feed", []).append(dict(start_ns=before, end_ns=after,
                elapsed_ms=(after-before)/1e6, frame_count=len(frames), bytes=len(chunk)))
        return frames

    def respond(session, inner):
        owner = active["owner"]
        sample = active["sample"]
        kind = "outer" if session.handlers and isinstance(session.handlers[0], Bridge) else "inner"
        if sample is not None and (kind == "outer" or owner is not None and session is owner.replay):
            before = time.perf_counter_ns()
            sample.setdefault(kind + "_respond", []).append(dict(start_ns=before))
            try:
                return original_respond(session, inner)
            finally:
                after = time.perf_counter_ns()
                sample[kind + "_respond"][-1].update(end_ns=after, elapsed_ms=(after-before)/1e6)
        return original_respond(session, inner)

    def entry_handle(entry, *args, **kwargs):
        sample = active["sample"]
        if sample is not None and entry is active["owner"].e:
            before = time.perf_counter_ns()
            cpu_before = time.thread_time_ns()
            sample["entry_handle_start_ns"] = before
            try:
                return original_entry(entry, *args, **kwargs)
            finally:
                after = time.perf_counter_ns()
                sample.update(entry_handle_end_ns=after,
                    entry_handle_ms=(after-before)/1e6,
                    entry_handle_thread_cpu_ms=(time.thread_time_ns()-cpu_before)/1e6)
        return original_entry(entry, *args, **kwargs)

    def plan(entry, *args, **kwargs):
        sample = active["sample"]
        if sample is not None and entry is active["owner"].e:
            before = time.perf_counter_ns()
            try:
                return original_plan(entry, *args, **kwargs)
            finally:
                after = time.perf_counter_ns()
                sample["plan_ms"] = (after-before)/1e6
        return original_plan(entry, *args, **kwargs)

    def install_entry(entry, *args, **kwargs):
        sample = active["sample"]
        if sample is not None and entry is active["owner"].e:
            before = time.perf_counter_ns()
            try:
                return original_install(entry, *args, **kwargs)
            finally:
                after = time.perf_counter_ns()
                sample["install_ms"] = (after-before)/1e6
        return original_install(entry, *args, **kwargs)

    def send(server, connection, response, session=None, reader=None):
        sample = active["sample"]
        before = time.perf_counter_ns()
        result = original_send(server, connection, response, session, reader)
        after = time.perf_counter_ns()
        if sample is not None:
            sample.setdefault("server_sends", []).append(dict(mid=int.from_bytes(response[4:8], "big"),
                start_ns=before, end_ns=after, elapsed_ms=(after-before)/1e6))
            send_recorded.set()
        return result

    def store_commit(store, proposed):
        sample = active["sample"]
        before = time.perf_counter_ns()
        try:
            return original_store_commit(store, proposed)
        finally:
            after = time.perf_counter_ns()
            if sample is not None:
                sample.setdefault("store_commits", []).append(dict(elapsed_ms=(after-before)/1e6))

    def replace_bytes(path, data):
        sample = active["sample"]
        before = time.perf_counter_ns()
        try:
            return original_replace_bytes(path, data)
        finally:
            after = time.perf_counter_ns()
            if sample is not None:
                sample.setdefault("durable_replaces", []).append(dict(elapsed_ms=(after-before)/1e6,
                    bytes=len(data)))

    def factory(emit):
        bridge = Bridge(active["owner"], active["sample"])
        active["bridge"] = bridge
        return [bridge]

    with tempfile.TemporaryDirectory(prefix="real172-latency-") as folder:
        server = LocalServer(candidate, Path(folder) / "server.jsonl", factory).start()
        try:
            with patch.object(FrameReader, "feed", feed), patch.object(ReplaySession, "respond", respond), \
                 patch.object(EntrySkills, "_handle_entry", entry_handle), \
                 patch.object(EntrySkills, "plan", plan), patch.object(EntrySkills, "install_entry", install_entry), \
                 patch.object(LocalServer, "_send_response", send), \
                 patch.object(purchase_store.PurchaseStore, "_commit", store_commit), \
                 patch.object(purchase_store, "_replace_purchase_bytes", replace_bytes), ExitStack() as timing:
                for module, name in (
                    (player_combat.Owner, "preflight"),
                    (Relations, "authorize"),
                    (Relations, "validate"),
                    (player_combat, "preflight_snapshot"),
                    (player_combat, "preflight_source"),
                    (youyu_effects, "_snapshot_hash"),
                    (youyu_effects, "_view_buffs"),
                ):
                    timing.enter_context(patch.object(module, name, measure_call(getattr(module, name), name)))
                for kind, spell in (("no_target", NO_TARGET), ("target_attack", TARGET_ATTACK)):
                    for index in range(samples_per_kind):
                        case = PlayerCombatSessionTests()
                        try:
                            case.setUp()
                            owner = case.a
                            if kind == "target_attack":
                                case.duel()
                                target = case.b.role["actor_id"]
                            else:
                                target = 0
                            signature_mode = ("full_recheck" if index % 2 else "reuse") if paired_signature_ab else "reuse"
                            sample = dict(kind=kind, spell=spell, index=index,
                                pair=index // 2 if paired_signature_ab else None,
                                signature_mode=signature_mode,
                                target_class="selected player" if target else "no selected target",
                                start_ns=time.perf_counter_ns())
                            send_recorded.clear()
                            active.update(owner=owner, sample=sample, bridge=None)

                            def wrap_handlers():
                                wrapped = []
                                for handler in owner.replay.handlers:
                                    original_handler = handler.handle_request
                                    handler_type = type(handler).__name__
                                    def measured_handler(mid, inner, *, _original=original_handler, _type=handler_type):
                                        before = time.perf_counter_ns()
                                        try:
                                            return _original(mid, inner)
                                        finally:
                                            sample.setdefault("handler_calls", []).append(dict(
                                                handler=_type, mid=mid,
                                                elapsed_ms=(time.perf_counter_ns()-before)/1e6))
                                    handler.handle_request = measured_handler
                                    wrapped.append((handler, original_handler))
                                sample["handler_names"] = [type(handler).__name__ for handler in owner.replay.handlers]
                                return wrapped
                            wrapped_handlers = owner.call(wrap_handlers)

                            def wrap_authority():
                                original_authority = owner.e.authority
                                def authority(action, *args, **kwargs):
                                    if action != "commit":
                                        return original_authority(action, *args, **kwargs)
                                    before = time.perf_counter_ns()
                                    try:
                                        return original_authority(action, *args, **kwargs)
                                    finally:
                                        sample["payment_commit_ms"] = (time.perf_counter_ns()-before)/1e6
                                owner.e.authority = authority
                            owner.call(wrap_authority)

                            request = skill_request(spell, 9000 + index, target,
                                actor=owner.role["actor_id"], direction=0.)
                            with socket.create_connection(("127.0.0.1", server.port), timeout=3) as client:
                                client.settimeout(3)
                                send_start = time.perf_counter_ns()
                                client.sendall(wire(request))
                                send_end = time.perf_counter_ns()
                                response = receive_frame(client)
                                receive_end = time.perf_counter_ns()
                            if not send_recorded.wait(3):
                                raise AssertionError("loopback send timing was not recorded")
                            if len(response) < 12:
                                raise AssertionError("short first response")
                            outer_size = struct.unpack_from("<I", response)[0]
                            inner_size = struct.unpack_from(">I", response, 4)[0]
                            first_response_mid = struct.unpack_from(">I", response, 8)[0]
                            if outer_size != len(response)-4 or inner_size != outer_size:
                                raise AssertionError("first response frame length mismatch")
                            if not sample["server_sends"] or first_response_mid != sample["server_sends"][0]["mid"]:
                                raise AssertionError("first response opcode does not match the first server send")
                            sample.update(send_start_ns=send_start, send_end_ns=send_end,
                                first_response_end_ns=receive_end,
                                first_response_mid=first_response_mid,
                                first_response_ms=(receive_end-send_start)/1e6,
                                last_result=owner.call(lambda: dict(owner.e.last_result)))
                            sample["frame_decode_ms"] = sample["frame_feed"][0]["elapsed_ms"]
                            sample["inner_respond_ms"] = sample["inner_respond"][0]["elapsed_ms"]
                            sample["inner_before_entry_ms"] = (
                                sample["entry_handle_start_ns"]-sample["inner_respond"][0]["start_ns"])/1e6
                            sample["outer_respond_ms"] = sample["outer_respond"][0]["elapsed_ms"]
                            sample["server_dispatch_ms"] = sample["server_sends"][0]["elapsed_ms"]
                            sample["store_commit_ms"] = sum(item["elapsed_ms"] for item in sample["store_commits"])
                            sample["durable_replace_ms"] = sum(item["elapsed_ms"] for item in sample.get("durable_replaces", ()))
                            if sample["last_result"].get("accepted") is not True:
                                raise AssertionError(sample)
                            measurements.append(sample)
                        finally:
                            for handler, original_handler in locals().get("wrapped_handlers", ()):
                                handler.handle_request = original_handler
                            if "wrapped_handlers" in locals():
                                del wrapped_handlers
                            bridge = active["bridge"]
                            if bridge is not None and not bridge.closed.wait(3):
                                raise AssertionError("loopback session did not close")
                            active.update(owner=None, sample=None, bridge=None)
                            case.doCleanups()
        finally:
            server.close()

    summaries = {}
    for kind in ("no_target", "target_attack"):
        rows = [row for row in measurements if row["kind"] == kind]
        summaries[kind] = {field: percentiles(rows, field) for field in
            ("frame_decode_ms", "outer_respond_ms", "inner_respond_ms", "inner_before_entry_ms", "entry_handle_ms",
             "entry_handle_thread_cpu_ms", "plan_ms", "payment_commit_ms", "install_ms",
             "store_commit_ms", "durable_replace_ms", "server_dispatch_ms", "first_response_ms")}
    target_rows = [row for row in measurements if row["kind"] == "target_attack"]
    pre_entry_summary = {}
    for name in target_rows[0]["pre_entry_calls"]:
        calls = [row["pre_entry_calls"][name] for row in target_rows]
        pre_entry_summary[name] = dict(
            calls_per_request_p50=statistics.median(map(len, calls)),
            total_ms_p50=statistics.median(map(sum, calls)))
    report = dict(schema="real-172-first-response-segments-v1", samples_per_kind=samples_per_kind,
        signature_ab=paired_signature_ab,
        samples=measurements, summary=summaries, target_pre_entry_summary=pre_entry_summary,
        scope="Actual temporary Coordinator/EntrySkills/ReplaySession; LocalServer loopback TCP and FrameReader; no live client. Measures first server response after real 172 input; excludes physical key, client input queue and rendering. Each sample uses a fresh temporary role/session; target cases have an authorized duel opponent.",
        interpretation="First response measures request acknowledgement/start path. It does not include delayed DEFAULT or first rendered hit. Pre-entry subcalls are nested and their totals are not additive.")
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(dict(samples_per_kind=samples_per_kind, summary=summaries, output=str(output)), ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=8)
    parser.add_argument("--signature-ab", action="store_true",
        help="alternate fresh-source signature reuse and full source snapshot revalidation")
    parser.add_argument("--output", type=Path, default=ROOT_DIR / "real_172_first_response_segments_20261122.json")
    args = parser.parse_args()
    if args.samples < 1:
        raise ValueError("samples must be positive")
    if args.output.exists():
        raise FileExistsError(args.output)
    run(args.output, args.samples, paired_signature_ab=args.signature_ab)


if __name__ == "__main__":
    main()
