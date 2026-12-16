"""Measure the first paid skill acknowledgement on the real TCP loopback route."""
from pathlib import Path
import argparse
from contextlib import nullcontext
import hashlib
import json
import pickle
import socket
import statistics
import struct
import sys
import tempfile
import threading
import time
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from native_local_server import LocalServer, ReplaySession, wire
from native_entry_skills import EntrySkills
from static.combat.audit_normal_skill_routes import ACTOR, RouteCase, fixture, load_profiles
from static.skill_semantics.measure_skill_deadline_latency import percentile
from static.skill_semantics.test_skill_deadline_latency import receive

ROOT = 18108001
FLOW = 2
REQUEST = 0x172
ACK = 0x15F
FAILURE = 0x17D


def is_confirmation(packet, spell=ROOT, flow=FLOW):
    if len(packet) < 33 or struct.unpack_from('>I', packet, 4)[0] != ACK:
        return False
    if struct.unpack_from('>IQ', packet, 12) != (spell, ACTOR):
        return False
    return struct.unpack_from('>HH', packet, 33 + 8 * packet[32]) == (flow, 1)


class CastOwner:
    def __init__(self, profile, spell, flow):
        self.case = RouteCase(profile)
        self.spell = spell
        self.flow = flow
        self.finished = threading.Event()
        self.request = fixture.request(spell, flow, self.case.r.boss['actor'])
        self.first_poll = threading.Event()
        self.request_queued = threading.Event()
        self.poll_load_ms = None
        self.frame_received = None
        self.route_started = None
        self.route_finished = None
        self.send_started = None
        self.send_finished = None

    def poll_replies(self):
        if self.poll_load_ms is not None and not self.first_poll.is_set():
            self.first_poll.set()
            if not self.request_queued.wait(5):
                raise AssertionError('benchmark request was not queued during the first poll')
            if self.poll_load_ms:
                time.sleep(self.poll_load_ms / 1000)
        return []

    def handle_request(self, mid, inner):
        if mid != REQUEST or inner != self.request:
            raise AssertionError('unexpected benchmark request')
        preflight = self.case.r.preflight(mid, inner)
        if preflight is not None:
            return preflight
        return self.case.r.accepted(self.case.skills.handle_request(mid, inner) or [])

    def close(self):
        self.case.close()
        self.finished.set()

    def response_sent(self, connection, packet):
        if is_confirmation(packet, self.spell, self.flow):
            self.send_finished = time.perf_counter()


class CastServer(LocalServer):
    def __init__(self, profile, spell, flow, log_path):
        self.profile = profile
        self.spell = spell
        self.flow = flow
        self.error = None
        self.poll_load_ms = None
        super().__init__(CORE / 'player_speed_candidate.dat', log_path, self.make_handlers)

    def make_handlers(self, emit):
        self.owner = CastOwner(self.profile, self.spell, self.flow)
        self.owner.poll_load_ms = self.poll_load_ms
        return [self.owner]

    def emit(self, kind, **fields):
        if kind == 'request' and fields['mid'] == REQUEST:
            self.owner.frame_received = time.perf_counter()
        elif kind in ('connection_error', 'handler_close_error'):
            self.error = fields
        super().emit(kind, **fields)

    def _send_response(self, connection, response, session=None, reader=None):
        owner = session.handlers[0]
        if owner.send_started is None and is_confirmation(response, self.spell, self.flow):
            owner.send_started = time.perf_counter()
        super()._send_response(connection, response, session, reader)


def observe_route(original):
    def respond_received(session, inner, boundary):
        owner = session.handlers[0]
        owner.route_started = time.perf_counter()
        try:
            return original(session, inner, boundary)
        finally:
            owner.route_finished = time.perf_counter()
    return respond_received


def baseline_row(self, sid):
    return self._project_row(sid, pickle.dumps(self.profile, protocol=5))


def trial(server, index, warmup, mode, poll_load_ms=None):
    row_mode = patch.object(EntrySkills, 'row', new=baseline_row) if mode == 'baseline' else nullcontext()
    with row_mode:
        server.connected.clear()
        server.poll_load_ms = poll_load_ms
        before_confirmation = []
        with socket.create_connection(('127.0.0.1', server.port), timeout=5) as client:
            if not server.connected.wait(5):
                raise AssertionError(f'isolated cast owner did not start: {server.error}')
            owner = server.owner
            request = wire(owner.request)
            if poll_load_ms is not None and not owner.first_poll.wait(5):
                raise AssertionError(f'isolated first poll did not start: {server.error}')
            client_send_started = time.perf_counter()
            try:
                client.sendall(request)
            finally:
                owner.request_queued.set()
            while True:
                try:
                    packet = receive(client)
                except (AssertionError, TimeoutError) as error:
                    raise AssertionError(f'no matching cast confirmation: {server.error}') from error
                client_received = time.perf_counter()
                mid = struct.unpack_from('>I', packet, 4)[0]
                if mid == FAILURE:
                    raise AssertionError(f'cast failed: {packet.hex()}')
                if is_confirmation(packet, owner.spell, owner.flow):
                    break
                before_confirmation.append(hex(mid))
        if not owner.finished.wait(5):
            raise AssertionError(f'isolated cast owner did not close: {server.error}')
        entry = owner.case.skills.entry_skills.last_result
        cast = owner.case.r.casts[(owner.spell, owner.flow)]
        if (entry['spell'], entry['flow'], entry['accepted'], cast['accepted'], cast['charged']) != (owner.spell, owner.flow, True, True, True):
            raise AssertionError('confirmation did not come from an accepted, paid cast')
        if not client_send_started <= owner.frame_received <= owner.route_started <= owner.route_finished <= owner.send_started <= client_received:
            raise AssertionError('receive, route and confirmation timestamps are out of order')
        if owner.send_finished < owner.send_started:
            raise AssertionError('receive, route and send timestamps are out of order')
        return dict(index=index, mode=mode, warmup=warmup, accepted=cast['accepted'], charged=cast['charged'],
                    confirmation_sha256=hashlib.sha256(packet).hexdigest(),
                    packets_before_confirmation=before_confirmation,
                    hp=owner.case.r.boss['hp'],
                    powers={str(key): list(value) for key, value in owner.case.store.state.powers.items()},
                    client_send_to_receive_ms=(owner.frame_received - client_send_started) * 1000,
                    client_roundtrip_ms=(client_received - client_send_started) * 1000,
                    receive_to_route_ms=(owner.route_started - owner.frame_received) * 1000,
                    route_ms=(owner.route_finished - owner.route_started) * 1000,
                    route_to_send_ms=(owner.send_started - owner.route_finished) * 1000,
                    receive_to_send_ms=(owner.send_started - owner.frame_received) * 1000,
                    send_ms=(owner.send_finished - owner.send_started) * 1000,
                    send_to_client_ms=(client_received - owner.send_started) * 1000,
                    receive_to_client_ms=(client_received - owner.frame_received) * 1000)


def measure(count, warmups, output, career_id=0, spell=ROOT, flow=FLOW, poll_load_ms=None):
    fixture.RuntimeTests.setUpClass()
    profile = load_profiles(130)[career_id]
    profile['_description_semantics_enabled'] = True
    samples = []
    loads = {'baseline': None, 'candidate': None} if poll_load_ms is None else {'idle': 0, 'poll_load': poll_load_ms}
    modes = tuple(loads)
    with tempfile.TemporaryDirectory() as folder, patch.object(
        ReplaySession, 'respond_received', new=observe_route(ReplaySession.respond_received)
    ):
        server = CastServer(profile, spell, flow, Path(folder) / 'server.jsonl').start()
        try:
            for index in range(count + warmups):
                for mode in modes if index % 2 == 0 else reversed(modes):
                    samples.append(trial(server, index, index < warmups, mode, loads[mode]))
        finally:
            server.close()
    summary = {}
    outcomes = ('confirmation_sha256', 'accepted', 'charged', 'packets_before_confirmation', 'hp', 'powers')
    pairs = {}
    for row in samples:
        pairs.setdefault(row['index'], {})[row['mode']] = row
    for index, pair in pairs.items():
        if any(pair[modes[0]][key] != pair[modes[1]][key] for key in outcomes):
            raise AssertionError(f'Cast results differ at pair {index}')
    for mode in modes:
        summary[mode] = {}
        rows = [row for row in samples if row['mode'] == mode and not row['warmup']]
        for key in (key for key in rows[0] if key.endswith('_ms')):
            values = [row[key] for row in rows]
            summary[mode][key] = dict(min=min(values), p50=statistics.median(values),
                                      p95=percentile(values, .95), max=max(values))
        summary[mode]['samples'] = len(rows)
    report = dict(schema='paid-first-cast-loopback-row-cache-ab-v1' if poll_load_ms is None else 'paid-first-cast-loopback-poll-ab-v1',
                  career=profile['name'], career_id=career_id, skill=spell, flow=flow,
                  confirmation_opcode=hex(ACK), confirmation_routine=1, measured_per_mode=count,
                  warmups_per_mode=warmups, pair_outcomes_equal=True, summary=summary, samples=samples,
                  scope=('Alternating legacy per-row profile serialization and request-scoped cache; fresh temporary character and socket per cast.'
                         if poll_load_ms is None else
                         f'Alternating immediate poll completion and {poll_load_ms:g} ms synthetic poll work after the client queues the request.'),
                  frame_boundary='LocalServer request event entry after decoding a complete frame.',
                  send_boundary='LocalServer response dispatch entry for the first matching confirmation.',
                  limits='Isolated dungeon, fixture clock and position. No live client, keyboard, rendering or scheduled phase timing.')
    if output:
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--samples', type=int, default=20)
    parser.add_argument('--warmups', type=int, default=3)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--career', type=int, default=0)
    parser.add_argument('--skill', type=int, default=ROOT)
    parser.add_argument('--flow', type=int, default=FLOW)
    parser.add_argument('--poll-load-ms', type=float)
    args = parser.parse_args()
    if args.samples < 1 or args.warmups < 0:
        parser.error('samples must be positive and warmups must be nonnegative')
    if args.poll_load_ms is not None and not 0 < args.poll_load_ms <= 1000:
        parser.error('poll load must be above 0 ms and at most 1000 ms')
    report = measure(args.samples, args.warmups, args.output, args.career, args.skill, args.flow, args.poll_load_ms)
    print(json.dumps({key: value for key, value in report.items() if key != 'samples'}))
