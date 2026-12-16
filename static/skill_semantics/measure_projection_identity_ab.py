"""Isolate source-row projection identity in the paid first-cast loopback."""
import argparse
from contextlib import nullcontext
from datetime import datetime
import hashlib
import inspect
import json
from pathlib import Path
import socket
import statistics
import struct
import sys
import tempfile
import textwrap
import time
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from static.skill_semantics import measure_first_skill_confirmation as bench

# Ordered candidates are ordinary learned entries. Failed preconditions are
# recorded and do not contribute latency samples.
CASES = {
    0: (18108001, 18101001), 1: (16101001,), 2: (15301001,), 3: (13101001,),
    4: (14101001,), 5: (17100001,), 6: (11001001,), 7: (12101001,),
    8: (19107001,), 9: (20001001,), 10: (11112000,), 11: (11141018,),
    12: (11150001,), 13: (11160001,),
}
MODES = ('baseline', 'candidate')


def derive_baseline(current):
    source = textwrap.dedent(inspect.getsource(current))
    replacements = {
        'saved=rows.get(sid)': 'source_identity=pickle.dumps(source,protocol=5)\n    saved=rows.get(sid)',
        'saved[0]==source:': 'saved[0]==source_identity:',
        'source_snapshot=copy.deepcopy(source)\n    out=copy.deepcopy(source_snapshot)': 'out=copy.deepcopy(source)',
        'rows[sid]=(source_snapshot,': 'rows[sid]=(source_identity,',
    }
    for old, new in replacements.items():
        if source.count(old) != 1:
            raise ValueError(f'Projection source changed; review benchmark baseline transform: {old!r}')
        source = source.replace(old, new)
    namespace = current.__globals__.copy()
    exec(compile(source, '<serialized-source-projection>', 'exec'), namespace)
    return namespace[current.__name__]


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Owner(bench.CastOwner):
    def handle_request(self, mid, inner):
        self.response = super().handle_request(mid, inner)
        return self.response

    def close(self):
        try:
            if self.send_started is not None:
                case = self.case
                rounds = case.drain()
                events = []
                for kind, fields in case.events:
                    if kind == 'career_entry_phase_committed':
                        # Phase timing varies between trials with identical gameplay results.
                        fields = {key: value for key, value in fields.items()
                                  if key not in ('elapsed_ms', 'store_ms')}
                    events.append((kind, fields))
                self.outcome = dict(
                    entry=case.skills.entry_skills.last_result,
                    accepted=case.r.casts[(self.spell, self.flow)]['accepted'],
                    charged=case.r.casts[(self.spell, self.flow)]['charged'],
                    hp=case.r.boss['hp'], native_powers=case.effect.powers,
                    powers=case.store.state.powers, cooldowns=case.r.cooldowns,
                    active_cd_bindings=case.r.active_cd_bindings,
                    store_sha256=case.store.persisted_sha256,
                    events_sha256=digest(json.dumps(events, sort_keys=True).encode()),
                    response_sha256=[digest(packet) for packet in self.response],
                    settlement_sha256=[digest(packet) for packet in case.outputs],
                    drain_rounds=rounds,
                )
        finally:
            super().close()


class Server(bench.CastServer):
    def make_handlers(self, emit):
        self.owner = Owner(self.profile, self.spell, self.flow)
        return [self.owner]


class UnsupportedCast(Exception):
    pass


def trial(server, index, warmup, mode, baseline):
    projector = (patch.object(bench.EntrySkills, '_project_row', new=baseline)
                 if mode == 'baseline' else nullcontext())
    with projector:
        server.connected.clear()
        with socket.create_connection(('127.0.0.1', server.port), timeout=5) as client:
            if not server.connected.wait(5):
                raise AssertionError(f'Cast owner did not start: {server.error}')
            owner = server.owner
            request = bench.wire(owner.request)
            started = time.perf_counter()
            client.sendall(request)
            preceding = []
            failure = None
            while True:
                packet = bench.receive(client)
                received = time.perf_counter()
                opcode = struct.unpack_from('>I', packet, 4)[0]
                if opcode == bench.FAILURE:
                    failure = packet.hex()
                    break
                if bench.is_confirmation(packet, owner.spell, owner.flow):
                    break
                preceding.append(digest(packet))
        if not owner.finished.wait(5):
            raise AssertionError(f'Cast owner did not close: {server.error}')
        if failure is not None:
            reasons = [fields for kind, fields in owner.case.events if 'reject' in kind or 'restricted' in kind]
            raise UnsupportedCast(f'{failure}: {reasons}')
        outcome = owner.outcome
        entry = outcome['entry']
        if (entry['spell'], entry['flow'], entry['accepted'], outcome['accepted'], outcome['charged']) != (
                owner.spell, owner.flow, True, True, True):
            raise AssertionError(f'Confirmation did not result from an accepted, charged cast: {outcome}')
        if not started <= owner.frame_received <= owner.route_started <= owner.route_finished <= owner.send_started <= received:
            raise AssertionError('Receive, route and confirmation timestamps are out of order')
        outcome.update(confirmation_sha256=digest(packet), packets_before_confirmation=preceding)
        return dict(index=index, mode=mode, warmup=warmup, outcome=outcome,
                    client_roundtrip_ms=(received - started) * 1000,
                    route_ms=(owner.route_finished - owner.route_started) * 1000,
                    receive_to_send_ms=(owner.send_started - owner.frame_received) * 1000,
                    receive_to_client_ms=(received - owner.frame_received) * 1000)


def measure_case(profile, spell, flow, count, warmups, baseline):
    rows = []
    with tempfile.TemporaryDirectory() as folder:
        server = Server(profile, spell, flow, Path(folder) / 'server.jsonl').start()
        try:
            for index in range(count + warmups):
                pair = []
                for mode in MODES if index % 2 == 0 else reversed(MODES):
                    pair.append(trial(server, index, index < warmups, mode, baseline))
                unequal = [key for key in pair[0]['outcome']
                           if pair[0]['outcome'][key] != pair[1]['outcome'][key]]
                if unequal:
                    raise AssertionError(f'{profile["name"]} {spell}, pair {index}: outcomes differ: {unequal}')
                rows.extend(pair)
        finally:
            server.close()
    summary = {}
    for mode in MODES:
        selected = [row for row in rows if row['mode'] == mode and not row['warmup']]
        summary[mode] = {'samples': len(selected)}
        for key in selected[0]:
            if key.endswith('_ms'):
                values = [row[key] for row in selected]
                summary[mode][key] = dict(min=min(values), p50=statistics.median(values),
                                          p95=bench.percentile(values, .95), max=max(values))
    return dict(skill=spell, flow=flow, pair_outcomes_equal=True, summary=summary, samples=rows)


def source_hashes():
    from static.skill_semantics.audit_description_forms import source_snapshot
    values = source_snapshot()
    paths = {Path(__file__), Path(bench.__file__), *CORE.glob('*.py')}
    values.update({path.relative_to(CORE).as_posix(): digest(path.read_bytes()) for path in paths})
    return dict(sorted(values.items()))


def measure(careers, flow, count, warmups, window_note):
    bench.fixture.RuntimeTests.setUpClass()
    profiles = bench.load_profiles(130)
    baseline = derive_baseline(bench.EntrySkills._project_row)
    source_start = source_hashes()
    started = datetime.now().astimezone().isoformat(timespec='seconds')
    results = []
    with patch.object(bench.ReplaySession, 'respond_received',
                      new=bench.observe_route(bench.ReplaySession.respond_received)):
        for career in careers:
            profile = profiles[career]
            profile['_description_semantics_enabled'] = True
            failed_casts = []
            candidates = CASES[career]
            result = dict(career_id=career, career=profile['name'], unsupported_casts=failed_casts,
                          source_start=source_hashes())
            for spell in candidates:
                try:
                    result.update(measure_case(profile, spell, flow, count, warmups, baseline))
                except UnsupportedCast as error:
                    failed_casts.append(dict(skill=spell, reason=str(error)))
                else:
                    break
            result['source_end'] = source_hashes()
            if result['source_start'] != source_start or result['source_end'] != source_start:
                raise RuntimeError('Benchmark source changed during measurement')
            results.append(result)
            print(f'{profile["name"]}: {result.get("skill", "no paid cast")}', flush=True)
    return dict(schema='paid-cast-row-projection-isolated-source-identity-ab-v2',
                started=started, finished=datetime.now().astimezone().isoformat(timespec='seconds'),
                source_sha256=source_start, process_window_observation=window_note,
                measured_per_mode=count, warmups_per_mode=warmups, results=results,
                scope='Alternating paired trials. Both modes keep the production row() and profile-key scope. '
                      'Baseline derives projection from current source and keys source identity on pickle protocol 5; '
                      'candidate is unchanged. Each trial creates a fresh temporary store and TCP connection.',
                limits='Local loopback with synthetic position and fixture clock. Drain checks up to 5 fixture seconds '
                       'after the first confirmation; drain is outside timing. This is not live-client input or rendering latency.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--careers', type=int, choices=CASES, nargs='+', default=list(CASES))
    parser.add_argument('--samples', type=int, default=8)
    parser.add_argument('--warmups', type=int, default=2)
    parser.add_argument('--flow', type=int, default=bench.FLOW)
    parser.add_argument('--window-note', default='No host activity observation supplied.')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.samples < 1 or args.warmups < 0:
        parser.error('samples must be positive and warmups must be nonnegative')
    report = measure(args.careers, args.flow, args.samples, args.warmups, args.window_note)
    temporary = args.output.with_suffix('.tmp')
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    temporary.replace(args.output)
    if any('skill' not in row for row in report['results']):
        raise SystemExit(1)
