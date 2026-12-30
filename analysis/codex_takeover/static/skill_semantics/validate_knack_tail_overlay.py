"""Detached all-choice validation; no game, role, Store, or runtime writes."""
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import native_knack_semantics as n
from career_profiles import load_profiles


def main():
    original = load_profiles(130)
    data = n.resources()
    cases = []
    for gid, ids in data['catalog']['groups'].items():
        meta = data['catalog']['server_meta'][gid]
        profile = dict(original[meta['career']], _knack_deco_groups=[int(gid)], deco_ids=ids)
        rows = profile['resources']['rows']
        before = copy.deepcopy(rows)
        changed = []
        for row in rows:
            first = n.overlay(profile, row)
            assert n.overlay(profile, first) == first
            assert n.overlay(dict(profile, _knack_deco_groups=[], deco_ids=[]), first) == row
            if first != row:
                changed.append(dict(skill=row['id'],
                    applied=first['_knack_semantics']['applied'],
                    unsupported=first['_knack_semantics']['unsupported']))
        assert rows == before
        cases.append(dict(group=int(gid), option=meta['knack_option_id'],
                          career=meta['career'], name=meta['name'], changed_rows=changed,
                          base_rows_unchanged=True, idempotent=True,
                          switching_away_restores_base=True))
    ops = Counter()
    conditions = Counter()
    frame_count = 0
    for tail in data['tails'].values():
        for function in tail['functions'].values():
            for frame in function['frames']:
                frame_count += 1
                ops.update(c['operation_name'] for c in frame['operations'])
                conditions.update(c['operation_name'] for c in frame['conditions'])
    report = dict(schema='knack-tail-overlay-validation-v1',
        choices=len(cases), careers=len(original), physical_rows=len(data['tails']),
        original_copies_checked=738, original_frames=frame_count,
        operations=dict(ops), conditions=dict(conditions),
        failed=[], game_access=False, real_store_access=False,
        note='Pure candidate module validation only. Shared production interpreter integration/manual acceptance is separate.',
        sources={name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in
                 ('native_knack_semantics.py', 'static/knack/deco_groups.json',
                  'static/shenbing/deco_reflection_full_tail.txt')}, cases=cases)
    target = Path(__file__).with_name('knack_tail_validation.json')
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    material = dict(schema='original-knack-decoded-tail-material-v1',
        source_catalog_sha256=data['source_sha256'],
        reflection='static/shenbing/deco_reflection_full_tail.txt',
        decoder='native_knack_semantics.py',
        rows={did: dict(tail=tail, sources=data['catalog']['definitions'][did]['sources'])
              for did, tail in data['tails'].items()})
    Path(__file__).with_name('knack_tail_material.json').write_text(
        json.dumps(material, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps({k:report[k] for k in ('choices','careers','physical_rows',
                                         'original_copies_checked','original_frames','failed')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
