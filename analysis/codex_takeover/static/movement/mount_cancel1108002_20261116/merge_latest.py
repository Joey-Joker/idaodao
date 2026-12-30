"""Rebase the reviewed mount candidate onto production without production writes."""
from pathlib import Path
import datetime
import difflib
import hashlib
import json

OUT = Path(__file__).resolve().parent
CORE = Path('D:/天涯明月刀/analysis/codex_takeover')
manifest = json.loads((OUT / 'candidate_manifest.json').read_text(encoding='utf8'))
latest = OUT / 'staged_latest'
latest.mkdir(exist_ok=True)
sha = lambda raw: hashlib.sha256(raw).hexdigest()
report = dict(started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), files=[], production_writes=0)
diff = []
parallel_diff = []
for row in manifest['files']:
    rel = row['path']
    old = (OUT / 'staged' / rel).read_bytes()
    assert sha(old) == row['candidate_sha256'], rel + ': original candidate SHA changed'
    current_path = CORE / rel
    current = current_path.read_bytes() if current_path.exists() else None
    current_hash = sha(current) if current is not None else None
    original_hash = row['production_before_sha256']
    merged = old
    if rel in ('native_entry_runtime.py', 'native_entry_world.py'):
        def transformations(raw):
            nl = b'\r\n' if b'\r\n' in raw else b'\n'
            commit = b'    from native_common_skills import validate_mount_replacement_commit' + nl + b'    validate_mount_replacement_commit(e,proposal,context)' + nl
            before = b"        observe_only=bool(phase.get('literal_book_anchor')and e.data['entries'][key[0]].get('literal_temporary_sources'))))"
            after = b"        observe_only=bool(phase.get('literal_book_anchor')and e.data['entries'][key[0]].get('literal_temporary_sources')" + nl + b"            or phase.get('mount_replacement_serial')and e.data['entries'][key[0]].get('mount_replacement'))))"
            return nl, commit, before, after
        nl, commit, before, after = transformations(old)
        assert old.count(commit) == 1 and old.count(after) == 1
        base = old.replace(commit, b'').replace(after, before)
        assert sha(base) == original_hash, rel + ': reconstructed base mismatch'
        nl, commit, before, after = transformations(current)
        scope = (b"    if context['scope']!=proposal['scope']:raise ValueError('Entry scope changed before commit')" if rel == 'native_entry_runtime.py' else b"    if context['scope']!=proposal['scope']:raise ValueError('Entry public scope changed before commit')") + nl
        assert current.count(scope) == 1 and current.count(before) == 1 and commit not in current
        merged = current.replace(scope, scope + commit).replace(before, after)
        assert merged.replace(commit, b'').replace(after, before) == current
        parallel_diff.extend(difflib.unified_diff(base.decode().replace('\r\n', '\n').splitlines(True), current.decode().replace('\r\n', '\n').splitlines(True), fromfile='original-production/' + rel, tofile='current-production/' + rel))
        strategy = 'reapply exactly two reviewed hunks to current production; reverse application equals production byte-for-byte'
    else:
        assert current_hash == original_hash, rel + ': unexpected parallel change requires merge'
        strategy = 'candidate retained; production still matches reviewed baseline'
    target = latest / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(merged)
    report['files'].append(dict(path=rel, original_production_sha256=original_hash, current_production_sha256=current_hash,
        original_candidate_sha256=sha(old), latest_candidate_sha256=sha(merged), parallel_change=current_hash != original_hash, strategy=strategy))
    row.update(production_before_sha256=current_hash, candidate_sha256=sha(merged), candidate_bytes=len(merged))
    if current is not None:
        diff.extend(difflib.unified_diff(current.decode().splitlines(True), merged.decode().splitlines(True), fromfile='production/' + rel, tofile='staged_latest/' + rel))
for row in report['files']:
    path = CORE / row['path']
    assert (sha(path.read_bytes()) if path.exists() else None) == row['current_production_sha256'], row['path'] + ': production changed during merge'
manifest.update(schema='staged-original1108002-candidate-latest-v1', staged_directory='staged_latest',
    rebased_from='candidate_manifest.json', merge_report='merge_latest_report.json', tests={'latest': {'status': 'pending'}, 'historical': manifest['tests']})
(OUT / 'candidate_manifest_latest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
(OUT / 'merge_latest_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
(OUT / 'candidate_latest.diff').write_text(''.join(diff), encoding='utf8', newline='')
(OUT / 'production_parallel_latest.diff').write_text(''.join(parallel_diff), encoding='utf8', newline='')
print(json.dumps(report, ensure_ascii=False, indent=2))
