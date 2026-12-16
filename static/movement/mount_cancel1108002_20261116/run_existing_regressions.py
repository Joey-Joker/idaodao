"""Run selected existing suites against the unchanged seven-module overlay."""
from pathlib import Path
import argparse
import datetime
import hashlib
import importlib
import importlib.util
import json
import os
import sys
import time
import unittest

sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
CORE = Path('D:/天涯明月刀/analysis/codex_takeover')
parser = argparse.ArgumentParser()
parser.add_argument('--label', required=True)
parser.add_argument('--updated-common', action='store_true')
parser.add_argument('--production', action='store_true')
parser.add_argument('--only-class')
parser.add_argument('--only-test')
args = parser.parse_args()
report_dir = OUT / 'existing_regressions'
report_dir.mkdir(exist_ok=True)

blocked_writes = []
production_root = os.path.normcase(os.path.abspath(CORE))
def audit_readonly(event, values):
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
        if resolved == production_root or resolved.startswith(production_root + os.sep):
            blocked_writes.append(dict(event=event, path=resolved))
            raise PermissionError('Production read-only regression boundary: ' + resolved)
sys.addaudithook(audit_readonly)

manifest = json.loads((OUT / 'candidate_manifest.json').read_text(encoding='utf8'))
inputs = {str(OUT / 'staged' / row['path']) for row in manifest['files']}
inputs.update(str(CORE / row['path']) for row in manifest['files'] if row['production_before_sha256'])
selection = [
    ('static.movement.test_mount_speed', 'MountSpeedTests'),
    ('static.movement.test_mount_flight', 'MountFlightTests'),
    ('static.learning.test_common_skills', 'CommonTests'),
    ('static.combat.test_entry_families', 'EntryFamiliesTests'),
    ('static.combat.test_entry_world', 'WorldEntryTests'),
    ('static.combat.test_entry_owned_authority', 'OwnedEntryTests'),
    ('static.combat.test_common_transaction_hooks', 'CommonTransactionTests'),
]
inputs.update(str(CORE / (name.replace('.', '/') + '.py')) for name, _ in selection)
if args.updated_common:
    inputs.add(str(OUT / 'staged/static/learning/test_common_skills.py'))
if args.only_class:
    selection = [(module, cls) for module, cls in selection if cls == args.only_class]
before = {path: hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in sorted(inputs)}
if args.production:
    sys.path.insert(0, str(CORE))
else:
    import test_native_mount_cancel  # Installs overlay; does not run its new tests.

suite = unittest.TestSuite()
test_ids = []
for module_name, class_name in selection:
    if args.updated_common and module_name == 'static.learning.test_common_skills':
        path = OUT / 'staged/static/learning/test_common_skills.py'
        sys.path.insert(0, str(CORE / 'static/combat'))
        spec = importlib.util.spec_from_file_location('staged_existing_common', path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        module.CORE = CORE
    else:
        module = importlib.import_module(module_name)
    if module_name == 'static.combat.test_entry_families':
        module.HERE = report_dir  # Redirect this suite's existing JSON report only.
    cls = getattr(module, class_name)
    selected = unittest.TestSuite([cls(args.only_test)]) if args.only_test else unittest.defaultTestLoader.loadTestsFromTestCase(cls)
    test_ids.extend(test.id() for test in selected)
    suite.addTests(selected)

started = datetime.datetime.now(datetime.timezone.utc).isoformat()
clock = time.perf_counter()
result = unittest.TextTestRunner(verbosity=2).run(suite)
elapsed = time.perf_counter() - clock
after = {path: hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in sorted(inputs)}
summary = dict(
    schema='existing-regressions-staged-overlay-v1',
    label=args.label, started_utc=started, elapsed_seconds=elapsed,
    python=sys.executable, argv=sys.argv, updated_common=args.updated_common, production=args.production,
    selection=selection, tests=test_ids, tests_run=result.testsRun,
    failures=[dict(test=test.id(), traceback=detail) for test, detail in result.failures],
    errors=[dict(test=test.id(), traceback=detail) for test, detail in result.errors],
    skipped=[dict(test=test.id(), reason=reason) for test, reason in result.skipped],
    successful=result.wasSuccessful(), production_write_attempts=blocked_writes,
    files_before=before, files_after=after, all_inputs_unchanged=before == after,
    notes=['Original EntryFamiliesTests report path redirected to workspace.',
           'New 12 tests and independent 9 tests excluded.'],
)
(report_dir / (args.label + '.json')).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf8')
raise SystemExit(0 if result.wasSuccessful() and before == after and not blocked_writes else 1)
