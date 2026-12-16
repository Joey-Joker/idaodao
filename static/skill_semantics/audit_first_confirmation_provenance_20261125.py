"""Audit the existing row-cache A/B without editing production files."""
from pathlib import Path
import argparse
import hashlib
import inspect
import json
import pickle
import sys
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from static.skill_semantics import measure_first_skill_confirmation as measure
from static.skill_semantics.measure_same_row_latency import sources


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def evidence(owner):
    case = owner.case
    entry = case.skills.entry_skills
    pending = entry.pending
    plan = pending['plan'] if pending is not None else None
    return dict(
        entry_state_sha256=digest(entry.state),
        store_file_sha256=hashlib.sha256(case.store.path.read_bytes()).hexdigest(),
        powers_sha256=digest(case.effect.powers),
        cooldowns_sha256=digest(case.r.cooldowns),
        rng_sha256=hashlib.sha256(pickle.dumps(case.r.rng.getstate(), protocol=5)).hexdigest(),
        outgoing_packets_sha256=hashlib.sha256(b''.join(owner.audit_packets)).hexdigest(),
        outgoing_packet_lengths=[len(packet) for packet in owner.audit_packets],
        pending=None if pending is None else dict(
            index=pending['index'], mode=pending['mode'], next_at=pending['next_at'],
            spell=plan['spell'], flow=plan['flow'], direction=plan['direction'],
            scope=plan['scope'], costs=plan['costs'], expected_powers=plan['expected_powers'],
            stage_skills=[stage['skill'] for stage in plan['stages']]),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--samples', type=int, default=4)
    parser.add_argument('--warmups', type=int, default=2)
    parser.add_argument('--career', type=int, default=4)
    parser.add_argument('--skill', type=int, default=14101001)
    parser.add_argument('--flow', type=int, default=3)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.samples < 1 or args.warmups < 0:
        parser.error('samples must be positive and warmups must be nonnegative')
    if args.output.exists():
        raise FileExistsError(args.output)

    live_row = measure.EntrySkills.row
    captured = []
    original_close = measure.CastOwner.close
    original_handle = measure.CastOwner.handle_request

    def handle(owner, mid, inner):
        result = original_handle(owner, mid, inner)
        owner.audit_packets = tuple(result)
        return result

    def close(owner):
        try:
            captured.append(evidence(owner))
        finally:
            original_close(owner)

    with patch.object(measure.CastOwner, 'handle_request', handle), patch.object(measure.CastOwner, 'close', close):
        # Exercise both modes once before taking the loaded-source manifest.
        measure.measure(1, 0, None, args.career, args.skill, args.flow)
        captured.clear()
        before = sources()
        report = measure.measure(args.samples, args.warmups, None, args.career, args.skill, args.flow)
        after = sources()

    if len(captured) != len(report['samples']):
        raise AssertionError('Missing owner-close result evidence')
    for row, state in zip(report['samples'], captured):
        row['result_evidence'] = state
    paired = {}
    for row in report['samples']:
        paired.setdefault(row['index'], {})[row['mode']] = row['result_evidence']
    if any(pair['baseline'] != pair['candidate'] for pair in paired.values()):
        raise AssertionError('Result evidence differs within an A/B pair')
    if measure.EntrySkills.row is not live_row:
        raise AssertionError('A/B did not restore production row method')
    report.update(
        command=[sys.executable, '-B', *sys.argv],
        attribution='baseline replaces EntrySkills.row in memory with per-call pickle.dumps; '
                    'candidate calls the existing unmodified production row method. '
                    'This is a reconstructed historical baseline, not a proposed production patch.',
        production_row_source=inspect.getsource(live_row),
        baseline_row_source=inspect.getsource(measure.baseline_row),
        source_before=before, source_after=after, source_stable=before == after,
        result_evidence_equal=True, production_row_restored=True,
        result_limits='Checks initial accepted/paid route state, persisted Store, runtime powers, cooldowns, '
                      'RNG, all immediately returned packets and pending stage identities. '
                      'Does not drive scheduled stages or validate live keyboard/render latency.',
    )
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps({key: report[key] for key in (
        'attribution', 'source_stable', 'result_evidence_equal', 'production_row_restored', 'summary'
    )}, ensure_ascii=False))
    if not report['source_stable']:
        raise SystemExit('Source changed during first-confirmation audit')


if __name__ == '__main__':
    main()
