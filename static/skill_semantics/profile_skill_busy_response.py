"""Measure one real skill acknowledgement during idle, active phase, or PvP wait."""
import argparse
import cProfile
import io
import json
import pstats
import socket
import statistics
import struct
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from profile_real_172_first_response_20261122 import (
    Bridge, CORE, FrameReader, LocalServer, NO_TARGET, PlayerCombatSessionTests,
    TARGET_ATTACK, receive_frame, skill_request, wire,
)

PHASE_CAST = 18106001
NOW = time.perf_counter_ns


def request_key(inner):
    if len(inner) >= 39 and inner[4:8] == b'\0\0\x01\x72':
        return struct.unpack_from('>IH', inner, 32)


def acknowledgement(packet, spell, actor, flow):
    if len(packet) < 37 or packet[4:8] != b'\0\0\x01\x5f':
        return False
    if struct.unpack_from('>IQ', packet, 12) != (spell, actor):
        return False
    return struct.unpack_from('>HH', packet, 33 + 8 * packet[32]) == (flow, 1)


class PollingBridge(Bridge):
    def __init__(self, owner):
        super().__init__(owner, {})

    def send_owned_response(self, connection, packet):
        return self.owner.call(lambda: self.owner.replay.send_owned_response(self.owner.server, packet))

    def next_skill_poll_delay(self):
        return self.owner.call(self.owner.c.next_skill_poll_delay)

    def iter_replies(self):
        iterator = self.owner.call(self.owner.replay.iter_replies)
        done = object()
        while True:
            packet = self.owner.call(lambda: next(iterator, done))
            if packet is done:
                return
            yield packet


def wait_ack(client, spell, actor, flow):
    while True:
        packet = receive_frame(client)[4:]
        if acknowledgement(packet, spell, actor, flow):
            return NOW()
        if packet[4:8] == b'\0\0\x01\x7d':
            raise AssertionError(f'Cast refused: {spell}/{flow}, {packet.hex()}')


def run_case(case, trials, profile_prepare=False):
    source = case.a
    target = case.b
    actor = source.role['actor_id']
    bridges = {source: PollingBridge(source), target: PollingBridge(target)}
    original_feed = FrameReader.feed
    original_dispatch = source.c._dispatch_request
    original_defer = source.c._defer_player_request
    original_phase = source.e._next_entry_phase
    original_accepted = source.c.accepted_combat
    transfers = case.service.transfers
    original_reply = transfers._reply
    original_target_prepare = target.c.player_combat.tx._prepare_receive
    original_target_store = target.store._commit
    original_source_settle = source.c.player_combat.tx._settle
    current = None

    def feed(reader, chunk):
        frames = original_feed(reader, chunk)
        if current is not None and any(request_key(f) == (NO_TARGET, current['flow']) for f in frames):
            current['decoded_ns'] = NOW()
        return frames

    def dispatch(mid, inner):
        if current is not None and request_key(inner) == (NO_TARGET, current['flow']):
            current['dispatch_ns'] = NOW()
        return original_dispatch(mid, inner)

    def defer(mid, inner):
        result = original_defer(mid, inner)
        if current is not None and request_key(inner) == (NO_TARGET, current['flow']):
            current['queued_ns'] = NOW()
        return result

    def send_probe(probe):
        if 'sent_ns' in probe:
            return
        probe['sent_ns'] = NOW()
        client.sendall(wire(skill_request(NO_TARGET, probe['flow'], 0, actor=actor)))
        probe['sent_end_ns'] = NOW()

    def phase():
        probe = current
        if probe is not None and probe['kind'] == 'idle' and source.e.pending is None:
            send_probe(probe)
        return original_phase()

    def accepted(packets):
        probe = current
        if probe is None or probe['kind'] not in ('phase', 'controlled_ack') or 'sent_ns' in probe:
            return original_accepted(packets)
        root = TARGET_ATTACK if probe['kind'] == 'controlled_ack' else PHASE_CAST
        matching = any((row := source.e.issued.get(p)) and row['root'] == root
                       and row['flow'] == probe['prior_flow'] and row['kind'] == 'default' for p in packets)
        if not matching:
            return original_accepted(packets)
        probe['phase_start_ns'] = NOW()
        send_probe(probe)
        cpu_start = time.thread_time_ns()
        result = original_accepted(packets)
        probe['phase_finish_ns'] = NOW()
        probe['phase_cpu_ms'] = round((time.thread_time_ns() - cpu_start) / 1e6, 3)
        return result

    def target_of_probe(job):
        probe = current
        return (probe is not None and probe['kind'] == 'controlled_ack'
                and job.request.key.startswith(f'player:{TARGET_ATTACK}:{probe["prior_flow"]}:')
                and job.request.target.lease_token == target.c.player_combat.lease.token
                and job.request.source.lease_token == source.c.player_combat.lease.token)

    def target_prepare(job):
        if not target_of_probe(job):
            return original_target_prepare(job)
        current['receiver_start_ns'] = NOW()
        cpu_start = time.thread_time_ns()
        profile = cProfile.Profile() if profile_prepare else None
        if profile is not None:
            profile.enable()
        result = original_target_prepare(job)
        if profile is not None:
            profile.disable()
        current['receiver_prepared_ns'] = NOW()
        current['receiver_prepare_cpu_ms'] = round((time.thread_time_ns() - cpu_start) / 1e6, 3)
        if profile is not None:
            rendered = io.StringIO()
            pstats.Stats(profile, stream=rendered).sort_stats('cumulative').print_stats(15)
            current['prepare_profile'] = rendered.getvalue()
        return result

    def target_store(draft):
        probe = current
        if probe is None or 'receiver_prepared_ns' not in probe or 'receiver_finish_ns' in probe:
            return original_target_store(draft)
        probe['receiver_store_start_ns'] = NOW()
        try:
            return original_target_store(draft)
        finally:
            probe['receiver_store_finish_ns'] = NOW()

    def receiver_reply(job, ack):
        result = original_reply(job, ack)
        if target_of_probe(job):
            current['receiver_finish_ns'] = NOW()
            current['receiver_committed'] = job.target_committed and ack.accepted
        return result

    def source_settle(job):
        if job.status != 'acknowledged' or not target_of_probe(job):
            return original_source_settle(job)
        current['source_settle_start_ns'] = NOW()
        result = original_source_settle(job)
        current['source_settle_finish_ns'] = NOW()
        return result

    with tempfile.TemporaryDirectory(prefix='skill-busy-profile-', dir=CORE / 'static') as folder:
        servers = {
            owner: LocalServer(CORE / 'player_speed_candidate.dat', Path(folder) / f'{owner.role["actor_id"]}.jsonl',
                               lambda emit, bridge=bridge: [bridge]).start()
            for owner, bridge in bridges.items()
        }
        try:
            with socket.create_connection(('127.0.0.1', servers[source].port), timeout=3) as client, \
                    socket.create_connection(('127.0.0.1', servers[target].port), timeout=3), \
                    patch.object(FrameReader, 'feed', feed), \
                    patch.object(source.c, '_dispatch_request', dispatch), \
                    patch.object(source.c, '_defer_player_request', defer), \
                    patch.object(source.e, '_next_entry_phase', phase), \
                    patch.object(source.c, 'accepted_combat', accepted), \
                    patch.object(target.c.player_combat.tx, '_prepare_receive', target_prepare), \
                    patch.object(target.store, '_commit', target_store), \
                    patch.object(source.c.player_combat.tx, '_settle', source_settle), \
                    patch.object(transfers, '_reply', receiver_reply):
                client.settimeout(5)
                for index, kind in enumerate(trials):
                    flow, prior_flow = 9100 + index * 2, 9101 + index * 2
                    current = dict(kind=kind, flow=flow, prior_flow=prior_flow)
                    if kind != 'idle':
                        prior_skill = TARGET_ATTACK if kind == 'controlled_ack' else PHASE_CAST
                        prior_target = target.role['actor_id'] if kind == 'controlled_ack' else 0
                        client.sendall(wire(skill_request(prior_skill, prior_flow, prior_target, actor=actor)))
                        wait_ack(client, prior_skill, actor, prior_flow)
                        if kind == 'phase' and 'sent_ns' not in current:
                            def due():
                                p = source.e.pending
                                if not p or p['plan']['flow'] != prior_flow:
                                    raise AssertionError((source.e.last_result, p))
                                case.now = max(case.now, p['next_at'])
                            source.call(due)
                    try:
                        current['received_ns'] = wait_ack(client, NO_TARGET, actor, flow)
                    except (TimeoutError, AssertionError) as error:
                        raise AssertionError((kind, current, source.call(lambda: dict(
                            blocked=source.c.player_combat.blocked,
                            queued=list(source.c._player_requests),
                            result=source.e.last_result,
                            pending=source.e.pending is not None,
                            recent_events=[event for event in source.events[-10:] if 'reject' in event[0]])),
                            target.call(lambda: dict(blocked=target.c.player_combat.blocked,
                                jobs=[job.status for job in target.c.player_combat.manager.transfers.jobs.values()])))) from error
                    state, queued = source.call(lambda: (dict(source.e.last_result), len(source.c._player_requests)))
                    if not state.get('accepted') or state.get('flow') != flow or queued:
                        raise AssertionError((state, queued))
                    if kind == 'phase' and not (
                            current['phase_start_ns'] <= current['sent_ns'] <= current['sent_end_ns']
                            <= current['phase_finish_ns'] <= current['decoded_ns']):
                        raise AssertionError('Probe missed the settling phase')
                    if kind == 'controlled_ack':
                        if not current.get('receiver_committed'):
                            raise AssertionError('Receiver did not commit the pending transaction')
                        if 'queued_ns' in current:
                            assert current['queued_ns'] <= current['dispatch_ns']
                            current['queue_wait_ms'] = round((current['dispatch_ns'] - current['queued_ns']) / 1e6, 3)
                        for name, first, last in (
                            ('receiver_work_ms', 'receiver_start', 'receiver_finish'),
                            ('receiver_prepare_ms', 'receiver_start', 'receiver_prepared'),
                            ('receiver_store_ms', 'receiver_store_start', 'receiver_store_finish'),
                            ('receiver_commit_install_ms', 'receiver_prepared', 'receiver_finish'),
                            ('source_settle_ms', 'source_settle_start', 'source_settle_finish'),
                            ('ack_to_next_dispatch_ms', 'receiver_finish', 'dispatch'),
                        ):
                            if f'{first}_ns' in current and f'{last}_ns' in current:
                                current[name] = round((current[f'{last}_ns'] - current[f'{first}_ns']) / 1e6, 3)
                    for name, first, last in (
                        ('send_to_decode_ms', 'sent', 'decoded'),
                        ('decode_to_dispatch_ms', 'decoded', 'dispatch'),
                        ('dispatch_to_ack_ms', 'dispatch', 'received'),
                        ('send_to_ack_ms', 'sent', 'received'),
                    ):
                        current[name] = round((current[f'{last}_ns'] - current[f'{first}_ns']) / 1e6, 3)
                    yield current
                    current = None
        finally:
            for server in servers.values():
                server.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pairs', type=int, default=4)
    parser.add_argument('--controlled-ack', action='store_true')
    parser.add_argument('--only', choices=('idle', 'phase', 'controlled_ack'))
    parser.add_argument('--profile-prepare', action='store_true')
    args = parser.parse_args()
    trials = ['idle', 'phase', *(['controlled_ack'] if args.controlled_ack else [])]
    if args.only is not None:
        trials = [args.only]
    rows = []
    for _ in range(args.pairs):
        for kind in trials:
            case = PlayerCombatSessionTests()
            try:
                case.setUp()
                case.duel()
                rows.extend(run_case(case, [kind], profile_prepare=args.profile_prepare))
            finally:
                case.doCleanups()
    fields = sorted({key for row in rows for key in row if key.endswith('_ms')})
    medians = {kind: {key: statistics.median(r[key] for r in rows if r['kind'] == kind and key in r)
                      for key in fields if any(key in row for row in rows if row['kind'] == kind)} for kind in trials}
    print(json.dumps(dict(rows=rows, medians=medians), indent=2))


if __name__ == '__main__':
    main()
