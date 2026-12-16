import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PREFIX = ROOT / 'static/mall/phase10_vip_observer_20261127'
SOURCE = ROOT / 'static/learning/status_vip_observer_20261127.js'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


node = shutil.which('node')
if node is None:
    raise RuntimeError('node is required')
initial = json.loads(Path(str(PREFIX) + '.inputs.before.json').read_text('utf-8'))
before = {name: sha(ROOT / name) for name in initial}
runs = []


def run(name, command, data=None):
    result = subprocess.run(command, input=data, cwd=ROOT, capture_output=True, timeout=30)
    stdout = result.stdout.decode('utf-8')
    stderr = result.stderr.decode('utf-8')
    record = dict(name=name, command=command, exit_code=result.returncode,
                  stdin_bytes=0 if data is None else len(data),
                  stdin_sha256=None if data is None else hashlib.sha256(data).hexdigest(),
                  stdout=stdout, stderr=stderr)
    runs.append(record)
    print(json.dumps(dict(name=name, exit_code=result.returncode), ensure_ascii=False), flush=True)
    return record


baseline = run('new_regressions_before_fix', [node, 'static/mall/phase10_vip_observer_20261127.test.js',
               'static/mall/phase10_vip_observer_20261127.source.before.js'])
baseline_report = json.loads(baseline['stdout'])
assert baseline['exit_code'] == 1
assert (baseline_report['cases'], baseline_report['passed'], baseline_report['failed']) == (25, 10, 15)
Path(str(PREFIX) + '.baseline.json').write_text(baseline['stdout'], 'utf-8')

sys.path.insert(0, str(ROOT))
from npc_terrain import build_hook

hook = build_hook().encode('utf-8')
adapter = run('actual_build_hook_terrain_adapter',
              [node, 'static/npc/test_terrain_vip_sampling_phase9_20261127.js', '-'], hook)
adapter_report = json.loads(adapter['stdout'])
assert adapter['exit_code'] == 0, adapter['stderr']
assert (adapter_report['case_count'], adapter_report['passed_count'], adapter_report['failed_count']) == (19, 19, 0)
assert adapter_report['received_hook_sha256'] == hashlib.sha256(hook).hexdigest()

for name, command, data in [
    ('observer_syntax', [node, '--check', str(SOURCE)], None),
    ('phase10_test_syntax', [node, '--check', 'static/mall/phase10_vip_observer_20261127.test.js'], None),
    ('full_hook_syntax', [node, '--check', '-'], hook),
]:
    result = run(name, command, data)
    assert result['exit_code'] == 0, result['stderr']

after = {name: sha(ROOT / name) for name in initial}
assert after['static/learning/status_vip_observer_20261127.js'] == before['static/learning/status_vip_observer_20261127.js']
assert after['static/learning/test_status_vip_observer_20261127.js'] == before['static/learning/test_status_vip_observer_20261127.js']
current = json.loads(Path(str(PREFIX) + '.after.json').read_text('utf-8-sig'))
existing = json.loads(Path(str(PREFIX) + '.existing.json').read_text('utf-8-sig'))
assert current['source_sha256'] == sha(SOURCE)
assert (current['cases'], current['passed'], current['failed']) == (25, 25, 0)
assert existing['cases'] == 127
report = {
    'recorded_at': datetime.now(timezone(timedelta(hours=8))).isoformat(),
    'scope': 'bounded synthetic VIP observer and terrain adapter tests only; no live Frida/game sampling',
    'production_write_set': ['static/learning/status_vip_observer_20261127.js'],
    'existing_test_write_set': ['static/learning/test_status_vip_observer_20261127.js'],
    'observer_sha256': sha(SOURCE),
    'baseline': baseline_report,
    'current_regressions': current,
    'existing_observer_tests': existing,
    'adapter_tests': adapter_report,
    'runs': runs,
    'completed_direct_runs': [
        {'command': ['node', 'static/mall/phase10_vip_observer_20261127.test.js'],
         'exit_code': 0, 'stdout_artifact': str(PREFIX) + '.after.json'},
        {'command': ['node', 'static/learning/test_status_vip_observer_20261127.js'],
         'exit_code': 0, 'stdout_artifact': str(PREFIX) + '.existing.json'},
    ],
    'initial_input_hashes': initial,
    'verification_input_hashes_before': before,
    'verification_input_hashes_after': after,
    'input_changes_during_verification': [name for name in before if before[name] != after[name]],
    'input_changes_since_before_patch': [name for name in initial if initial[name] != after[name]],
    'test_hashes': {str(p.relative_to(ROOT)).replace('\\', '/'): sha(p) for p in [
        Path(__file__).resolve(), Path(str(PREFIX) + '.test.js'),
        ROOT / 'static/learning/test_status_vip_observer_20261127.js',
        ROOT / 'static/npc/test_terrain_vip_sampling_phase9_20261127.js']},
    'not_performed': ['full 282 suite', 'whole catalog audit', 'Python saved-image/disassembly suite',
                      'formal role save verification or modification', 'service restart', 'game launch or attach'],
}
output = Path(str(PREFIX) + '.verification.json')
output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', 'utf-8')
print(json.dumps(dict(report=str(output), baseline_failed=15, current_passed=25,
                      existing_observer_passed=127, adapter_passed=19,
                      source_sha256=sha(SOURCE),
                      concurrent_input_changes=report['input_changes_during_verification']), ensure_ascii=False))
