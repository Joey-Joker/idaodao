"""五线统一回归：默认仅收集，--run 才逐文件串行执行，输出使用独立前缀。"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
WORKSPACE = CORE.parents[1]
STEM = HERE / 'companion_isolated_suite_official_five_20261126'
EXTRA_TESTS = ('test_partner_official_ai_20261126.py',
               'test_child_official_combined_20261126.py')
OPTIONAL_TEST = 'test_companion_official_session_20261126.py'


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def stamp(path):
    if not path.is_file():
        return {'missing': True}
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(bytes=path.stat().st_size, sha256=digest)


def key(path):
    return path.relative_to(WORKSPACE).as_posix()


def sources():
    paths = sorted(HERE.glob('test*.py'))
    for name in EXTRA_TESTS:
        path = CORE / name
        if not path.is_file():
            raise FileNotFoundError(path)
        paths.append(path)
    if (CORE / OPTIONAL_TEST).is_file():
        paths.append(CORE / OPTIONAL_TEST)
    return paths


def audit_inputs():
    observed, busy = {}, set()

    def audit(event, args):
        if event != 'open' or not isinstance(args[0], (str, bytes)):
            return
        identity = threading.get_ident()
        if identity in busy:
            return
        filename, mode, flags = args
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            return
        path = Path(os.fsdecode(filename)).resolve()
        if (not path.is_relative_to(WORKSPACE) or path.is_relative_to(STEM)
                or path.name.startswith(STEM.name) or not path.is_file()):
            return
        name = key(path)
        if name not in observed:
            busy.add(identity)
            try:
                observed[name] = stamp(path)
            finally:
                busy.remove(identity)

    sys.addaudithook(audit)
    return observed


def flatten(suite):
    for entry in suite:
        if isinstance(entry, unittest.TestSuite):
            yield from flatten(entry)
        else:
            yield entry


def load_cases(path=None):
    sys.path[:0] = [str(CORE), str(HERE), str(CORE / 'static'), str(CORE / 'static/mall')]
    loader = unittest.TestLoader()
    if path is not None:
        suite = loader.loadTestsFromName(path.stem)
    else:
        suite = loader.discover(str(HERE), pattern='test*.py')
        for extra in sources():
            if extra.parent == CORE:
                suite.addTests(loader.loadTestsFromName(extra.stem))
    if loader.errors:
        raise RuntimeError('\n'.join(loader.errors))
    return list(flatten(suite))


class RecordingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.executed_ids, self.success_ids = [], []

    def startTest(self, test):
        self.executed_ids.append(test.id())
        super().startTest(test)

    def addSuccess(self, test):
        self.success_ids.append(test.id())
        super().addSuccess(test)


def worker(args):
    observed = audit_inputs()
    path = Path(args.file) if args.file else None
    cases = load_cases(path)
    payload = dict(test_ids=[case.id() for case in cases], tests_executed=False)
    status = 0
    if args.worker == 'run':
        manifest = json.loads(Path(args.manifest).read_bytes())
        plan = next(row for row in manifest['modules'] if row['source'] == key(path))
        if sorted(payload['test_ids']) != sorted(plan['test_ids']):
            raise ValueError('test collection changed since preflight: ' + str(path))
        by_id = {case.id(): case for case in cases}
        suite = unittest.TestSuite(by_id[identity] for identity in plan['selected_ids'])
        result = unittest.TextTestRunner(verbosity=2, resultclass=RecordingResult).run(suite)
        payload.update(tests_executed=True, tests_run=result.testsRun,
                       executed_ids=result.executed_ids, success_ids=result.success_ids,
                       failures=[test.id() for test, _ in result.failures],
                       errors=[test.id() for test, _ in result.errors],
                       skipped=[dict(id=test.id(), reason=reason) for test, reason in result.skipped],
                       expected_failures=[test.id() for test, _ in result.expectedFailures],
                       unexpected_successes=[test.id() for test in result.unexpectedSuccesses],
                       successful=result.wasSuccessful())
        status = 0 if result.wasSuccessful() else 1
    payload['observed_inputs'] = observed
    write_json(Path(args.output), payload)
    return status


def invoke(mode, folder, label, path=None, manifest=None):
    output, log = folder / (label + '.json'), folder / (label + '.log')
    command = [sys.executable, '-B', str(Path(__file__).resolve()),
               '--worker', mode, '--output', str(output)]
    if path is not None:
        command.extend(('--file', str(path)))
    if manifest is not None:
        command.extend(('--manifest', str(manifest)))
    started = time.monotonic()
    with log.open('w', encoding='utf-8') as stream:
        completed = subprocess.run(command, cwd=CORE, stdout=stream, stderr=subprocess.STDOUT,
                                   check=False)
    if not output.is_file():
        raise RuntimeError(f'{mode} child exited {completed.returncode}; see {log}')
    payload = json.loads(output.read_bytes())
    payload.update(exit_code=completed.returncode, log=str(log), result=str(output),
                   seconds=round(time.monotonic() - started, 3))
    if mode != 'run' and completed.returncode:
        raise RuntimeError(f'collection child failed; see {log}')
    return payload


def merge_inputs(before, observations):
    changed = set()
    for row in observations:
        for name, value in row['observed_inputs'].items():
            if name in before and before[name] != value:
                changed.add(name)
            else:
                before[name] = value
    after = {name: stamp(WORKSPACE / name) for name in before}
    changed.update(name for name in before if before[name] != after[name])
    return after, sorted(changed)


def collect(folder):
    paths = sources()
    watched = set(CORE.glob('*.py')) | set(HERE.glob('*.py')) | set(paths)
    before = {key(path): stamp(path) for path in sorted(watched)}
    print('DISCOVER full scope (collect only)', flush=True)
    discovered = invoke('discover', folder, 'full_discovery')
    modules, observations, raw_ids, seen = [], [discovered], [], set()
    for index, path in enumerate(paths, 1):
        print(f'COLLECT {index}/{len(paths)} {key(path)}', flush=True)
        label = ('core__' if path.parent == CORE else 'companions__') + path.stem
        row = invoke('collect', folder, 'collect__' + label, path)
        observations.append(row)
        selected = list(dict.fromkeys(identity for identity in row['test_ids'] if identity not in seen))
        seen.update(selected)
        raw_ids.extend(row['test_ids'])
        modules.append(dict(source=key(path), test_ids=row['test_ids'], selected_ids=selected,
                            collection_log=row['log'], collection_result=row['result']))
    after, changed = merge_inputs(before, observations)
    discovery_ids = set(discovered['test_ids'])
    file_changes = sorted(set(map(key, paths)) ^ set(map(key, sources())))
    result = dict(mode='collect', tests_executed=False, modules=modules,
                  python=dict(executable=sys.executable, version=sys.version, sha256=stamp(Path(sys.executable))),
                  discovered_test_ids=sorted(discovery_ids), test_ids=sorted(seen),
                  discovered_total=len(discovered['test_ids']), total=len(raw_ids), unique=len(seen),
                  duplicates={identity: count for identity, count in Counter(raw_ids).items() if count > 1},
                  discovered_duplicates={identity: count for identity, count in
                                         Counter(discovered['test_ids']).items() if count > 1},
                  missing_from_isolated=sorted(discovery_ids - seen),
                  missing_from_discover=sorted(seen - discovery_ids),
                  matches_full_discovery=seen == discovery_ids and not file_changes,
                  inputs_before=before, inputs_after=after, changed_inputs=changed,
                  changed_test_files=file_changes, single_input_snapshot=not changed and not file_changes,
                  optional_session_present=(CORE / OPTIONAL_TEST).is_file(),
                  full_discovery_log=discovered['log'])
    write_json(folder / 'discovered.json', result)
    write_json(STEM.with_name(STEM.name + '_discovered.json'), result)
    print('COLLECTED', json.dumps({name: result[name] for name in (
        'total', 'unique', 'matches_full_discovery', 'single_input_snapshot',
        'optional_session_present', 'changed_test_files')}, ensure_ascii=False), flush=True)
    return result


def run_collected(folder, collected):
    if not collected['matches_full_discovery'] or not collected['single_input_snapshot']:
        raise ValueError('preflight input/discovery changed; freeze code and collect again')
    manifest = folder / 'discovered.json'
    modules, executed = [], []
    before = dict(collected['inputs_after'])
    for row in collected['modules']:
        if not row['selected_ids']:
            continue
        path = WORKSPACE / row['source']
        label = ('core__' if path.parent == CORE else 'companions__') + path.stem
        print('RUN', row['source'], 'selected=', len(row['selected_ids']), flush=True)
        outcome = invoke('run', folder, 'run__' + label, path, manifest)
        executed.extend(outcome['executed_ids'])
        outcome['source'] = row['source']
        outcome['matches_collection'] = sorted(outcome['executed_ids']) == sorted(row['selected_ids'])
        modules.append(outcome)
        print('DONE', row['source'], 'exit=', outcome['exit_code'], flush=True)
    after, changed = merge_inputs(before, modules)
    test_file_changes = sorted(set(row['source'] for row in collected['modules']) ^ set(map(key, sources())))
    result = dict(mode='run', modules=modules,
                  total_tests=len(executed), unique_test_count=len(set(executed)),
                  successful_tests=sum(len(row['success_ids']) for row in modules),
                  skipped_tests=sum(len(row['skipped']) for row in modules),
                  all_tests_passed=all(row['exit_code'] == 0 and row['successful'] and
                                       row['matches_collection'] for row in modules),
                  matches_full_discovery=sorted(executed) == collected['test_ids'],
                  inputs_before=before, inputs_after=after, changed_inputs=changed,
                  changed_test_files=test_file_changes,
                  single_input_snapshot=not changed and not test_file_changes,
                  collection_manifest=str(manifest), test_ids=executed)
    result['passed'] = (result['all_tests_passed'] and result['matches_full_discovery']
                        and result['single_input_snapshot'])
    write_json(folder / 'results.json', result)
    write_json(STEM.with_suffix('.json'), result)
    print('RESULT', json.dumps({name: result[name] for name in (
        'total_tests', 'unique_test_count', 'successful_tests', 'skipped_tests',
        'matches_full_discovery', 'single_input_snapshot', 'passed')}), flush=True)
    return 0 if result['passed'] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--collect', action='store_true', help='only collect IDs and input hashes (default)')
    actions.add_argument('--run', action='store_true', help='collect then run sequential isolated children')
    parser.add_argument('--worker', choices=('discover', 'collect', 'run'), help=argparse.SUPPRESS)
    parser.add_argument('--file', help=argparse.SUPPRESS)
    parser.add_argument('--output', help=argparse.SUPPRESS)
    parser.add_argument('--manifest', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        return worker(args)
    sys.stdout.reconfigure(line_buffering=True)
    STEM.mkdir(exist_ok=True)
    lock = STEM / 'runner.lock'
    with lock.open('x', encoding='utf-8') as stream:
        stream.write(str(os.getpid()))
    try:
        folder = STEM / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        folder.mkdir()
        print('OUTPUT', folder, flush=True)
        collected = collect(folder)
        if args.run:
            return run_collected(folder, collected)
        return 0 if collected['matches_full_discovery'] else 1
    finally:
        lock.unlink()


if __name__ == '__main__':
    raise SystemExit(main())
