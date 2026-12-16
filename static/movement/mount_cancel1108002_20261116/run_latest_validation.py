"""Run the 22 directly affected tests with the latest overlay and read-only production."""
from pathlib import Path
import datetime
import hashlib
import importlib
import json
import os
import sys
import time
import types
import unittest

sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
CORE = Path('D:/天涯明月刀/analysis/codex_takeover')
blocked = []
root = os.path.normcase(os.path.abspath(CORE))
def audit(event, values):
    paths = []
    if event == 'open':
        path, mode, flags = values
        if isinstance(path, (str, bytes)) and ((mode and any(c in mode for c in 'wax+')) or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)):
            paths = [path]
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        paths = [values[0]]
    elif event in ('os.rename', 'os.link', 'os.symlink'):
        paths = values[:2]
    for path in paths:
        resolved = os.path.normcase(os.path.abspath(os.fsdecode(path)))
        if resolved == root or resolved.startswith(root + os.sep):
            blocked.append(dict(event=event, path=resolved))
            raise PermissionError('Production read-only boundary: ' + resolved)
sys.addaudithook(audit)
manifest = json.loads((OUT / 'candidate_manifest_latest.json').read_text(encoding='utf8'))
inputs = [OUT / 'staged_latest' / row['path'] for row in manifest['files']]
inputs += [CORE / row['path'] for row in manifest['files']]
inputs += [OUT / 'staged' / row['path'] for row in manifest['files']]
inputs += [OUT / 'candidate_manifest.json', OUT / 'test_native_mount_cancel.py']
selection = [('static.combat.test_entry_world', 'WorldEntryTests'), ('static.combat.test_common_transaction_hooks', 'CommonTransactionTests')]
inputs += [CORE / (name.replace('.', '/') + '.py') for name, _ in selection]
def hashes():
    return {str(path): hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None for path in inputs}
before = hashes()
for row in manifest['files']:
    assert before[str(CORE / row['path'])] == row['production_before_sha256'], row['path']
    assert before[str(OUT / 'staged_latest' / row['path'])] == row['candidate_sha256'], row['path']
test_path = OUT / 'test_native_mount_cancel.py'
source = test_path.read_text(encoding='utf8')
assert source.count("STAGED=OUT/'staged'") == 1
source = source.replace("STAGED=OUT/'staged'", "STAGED=OUT/'staged_latest'")
module = types.ModuleType('test_latest_mount_cancel')
module.__file__ = str(test_path)
sys.modules[module.__name__] = module
exec(compile(source, str(test_path), 'exec'), module.__dict__)
suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(module.MountCancelTests))
for module_name, class_name in selection:
    existing = importlib.import_module(module_name)
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(getattr(existing, class_name)))
test_ids = [test.id() for test in suite]
started = datetime.datetime.now(datetime.timezone.utc).isoformat()
clock = time.perf_counter()
with (OUT / 'tests_latest.log').open('w', encoding='utf8') as log:
    result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
elapsed = time.perf_counter() - clock
after = hashes()
summary = dict(started_utc=started, elapsed_seconds=elapsed, python=sys.executable, argv=sys.argv,
    tests=test_ids, tests_run=result.testsRun, successful=result.wasSuccessful(),
    failures=[dict(test=test.id(), traceback=detail) for test, detail in result.failures],
    errors=[dict(test=test.id(), traceback=detail) for test, detail in result.errors],
    production_write_attempts=blocked, all_inputs_unchanged=before == after, files_before=before, files_after=after,
    loaded_overlay={name: sys.modules[name].__file__ for name in module.NAMES})
(OUT / 'latest_validation_results.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
passed = result.wasSuccessful() and before == after and not blocked
manifest['tests']['latest'] = dict(status='passed' if passed else 'failed', tests_run=result.testsRun,
    breakdown=dict(MountCancel=12, WorldEntry=7, CommonTransaction=3), log='tests_latest.log', report='latest_validation_results.json')
(OUT / 'candidate_manifest_latest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
report = json.loads((OUT / 'merge_latest_report.json').read_text(encoding='utf8'))
report.update(validation=manifest['tests']['latest'], production_unchanged_after_validation=before == after, production_write_attempts=blocked)
(OUT / 'merge_latest_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
print(json.dumps(dict(passed=passed, tests_run=result.testsRun, elapsed_seconds=elapsed, inputs_unchanged=before == after, production_write_attempts=blocked), indent=2))
if not passed:
    print((OUT / 'tests_latest.log').read_text(encoding='utf8'))
raise SystemExit(0 if passed else 1)
