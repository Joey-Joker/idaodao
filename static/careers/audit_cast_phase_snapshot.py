"""Select explicit staged-cast candidates from a complete native phase capture.

This is an audit report, not an automatic server allowlist. Movement and
target-dependent alternatives still require separate verification.
"""
from pathlib import Path
import argparse
import json
import math

HERE = Path(__file__).resolve().parent

def classify(row):
    if row.get('error'):
        return {'classification': 'read_error', 'error': row['error']}
    phases = row.get('phases', [])
    chant = sum(p['enabledAnimationCount'] for p in phases if p['usage'] & 2)
    default = sum(p['enabledAnimationCount'] for p in phases if p['usage'] & 1)
    duration = row['castLengthMs']
    valid_duration = isinstance(duration, (int, float)) and math.isfinite(duration) and duration > 0
    candidate = row['castType'] == 2 and chant > 0 and default == 0 and valid_duration
    return {
        'classification': 'staged_cast_candidate' if candidate else 'not_candidate',
        'enabledChantAnimations': chant,
        'enabledDefaultAnimations': default,
        'castLengthValid': valid_duration,
        'delaySeconds': duration / 1000 if valid_duration else None,
    }

def audit(path):
    rows, done = [], None
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        record = json.loads(line)
        payload = record.get('payload', record)
        if payload.get('kind') == 'career_cast_phase':
            rows.append(payload)
        elif payload.get('kind') == 'career_cast_phase_scan_done':
            done = payload
    if not done or done.get('error') or done.get('failed') or done.get('missing'):
        raise ValueError(f'incomplete or failed capture: {done}')
    if len(rows) != done.get('total') or len(rows) != done.get('targetCount'):
        raise ValueError('capture count mismatch or repeated scans')
    if len({(r['career'], r['skill']) for r in rows}) != len(rows):
        raise ValueError('duplicate career/skill rows')
    result = []
    for row in rows:
        info = classify(row)
        result.append({**row, **info})
    return {
        'source': str(path), 'coverage': done,
        'policy': 'Candidates only: no core changes; confirm phase movement and native control sequence before enabling.',
        'candidates': [r for r in result if r['classification'] == 'staged_cast_candidate'],
        'other_postpone': [r for r in result if r['castType'] == 2 and r['classification'] != 'staged_cast_candidate'],
        'all_rows': result,
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('--output', type=Path, default=HERE / 'staged_cast_candidates.json')
    args = parser.parse_args()
    report = audit(args.snapshot)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'coverage': report['coverage'], 'candidates': [
        {k: r[k] for k in ('career', 'skill', 'behavior', 'castLengthMs', 'delaySeconds')}
        for r in report['candidates']]}, ensure_ascii=False))

if __name__ == '__main__':
    main()
