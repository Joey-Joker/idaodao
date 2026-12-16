"""按文件隔离执行完整伙伴/师妹目录，保留每次原输出及输入身份。"""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
STEM = HERE / 'companion_isolated_suite_20261126'


def stamp(path):
    raw = path.read_bytes()
    return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def summarize(result):
    case_ids = []
    for row in result['modules']:
        output = Path(row['log']).read_text(encoding='utf-8', errors='replace')
        count = re.findall(r'Ran ([0-9]+) tests? in ([0-9.]+)s', output)
        row['tests'] = None if not count else int(count[-1][0])
        row['test_ids'] = re.findall(r'(?m)^test.* [(]([^)]+)[)] [.][.][.]', output)
        case_ids.extend(row['test_ids'])
    result['total_tests'] = sum(row['tests'] or 0 for row in result['modules'])
    result['all_tests_passed'] = all(
        row['exit_code'] == 0 and row['tests'] is not None for row in result['modules'])
    discovered = json.loads(STEM.with_name(STEM.name+'_discovered.json').read_bytes())
    result['matches_full_discovery'] = sorted(case_ids) == discovered['test_ids']
    result['unique_test_count'] = len(set(case_ids))
    result['single_input_snapshot'] = not result['changed_inputs']
    result['passed'] = result['all_tests_passed'] and result['matches_full_discovery'] and result['single_input_snapshot']
    STEM.with_suffix('.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k not in ('modules', 'inputs_before')}, ensure_ascii=False))
    return 0 if result['passed'] else 1


def main():
    sys.stdout.reconfigure(line_buffering=True)
    subprocess.run([sys.executable, '-B', str(Path(__file__)), '--collect'], cwd=CORE, check=True)
    modules = sorted(HERE.glob('test*.py'))
    watched = [*CORE.glob('*.py'), *modules]
    before = {str(path): stamp(path) for path in watched}
    results = []
    start = time.monotonic()
    for path in modules:
        log = STEM.with_name(STEM.name+'_'+path.stem+'.log')
        print('START', path.name, flush=True)
        module_start = time.monotonic()
        with log.open('w', encoding='utf-8') as stream:
            status = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover',
                '-s', str(HERE), '-p', path.name, '-v'], cwd=CORE,
                stdout=stream, stderr=subprocess.STDOUT, check=False).returncode
        output = log.read_text(encoding='utf-8', errors='replace')
        count = re.findall(r'Ran ([0-9]+) tests? in ([0-9.]+)s', output)
        results.append(dict(module=path.name, exit_code=status, log=str(log),
            tests=None if not count else int(count[-1][0]),
            seconds=round(time.monotonic()-module_start, 3)))
        print('DONE', json.dumps(results[-1], ensure_ascii=False), flush=True)
    changed = [str(path) for path in watched if stamp(path) != before[str(path)]]
    result = dict(scope='All test*.py files in static/companions, one subprocess per file',
        modules=results, total_tests=sum(row['tests'] or 0 for row in results),
        passed=all(row['exit_code'] == 0 and row['tests'] is not None for row in results),
        seconds=round(time.monotonic()-start, 3),
        inputs_before=before, changed_inputs=changed)
    return summarize(result)


if __name__ == '__main__':
    if sys.argv[1:] == ['--collect']:
        import unittest
        pending = [unittest.defaultTestLoader.discover(str(HERE), pattern='test*.py')]
        case_ids = []
        while pending:
            entry = pending.pop()
            if isinstance(entry, unittest.TestSuite):
                pending.extend(entry)
            else:
                case_ids.append(entry.id())
        discovered = dict(total=len(case_ids), unique=len(set(case_ids)), test_ids=sorted(case_ids))
        STEM.with_name(STEM.name+'_discovered.json').write_text(
            json.dumps(discovered, indent=2), encoding='utf-8')
        print('COLLECTED', discovered['total'], 'UNIQUE', discovered['unique'])
        raise SystemExit(0)
    if sys.argv[1:] == ['--summarize']:
        result = json.loads(STEM.with_suffix('.json').read_bytes())
        raise SystemExit(summarize(result))
    raise SystemExit(main())
