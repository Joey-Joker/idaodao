"""并行会话/入场代码变更后的两组实际会话专项。"""
import json
from pathlib import Path
import re
import subprocess
import sys
import time

from verify_companion_isolated_suite_20261126 import CORE, HERE, stamp

STEM = HERE / 'companion_session_after_parallel_20261126'


def main():
    sys.stdout.reconfigure(line_buffering=True)
    suite = json.loads((HERE / 'companion_isolated_suite_20261126.json').read_bytes())
    before = {str(p): stamp(p) for p in CORE.glob('*.py')}
    prior_drift = [path for path, value in before.items()
                   if path in suite['inputs_before'] and value != suite['inputs_before'][path]]
    results = []
    start = time.monotonic()
    for name in ('test_child_session_delivery.py', 'test_partner_session_delivery.py'):
        log = STEM.with_name(STEM.name+'_'+name.removesuffix('.py')+'.log')
        with log.open('w', encoding='utf-8') as stream:
            code = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover',
                '-s', str(HERE), '-p', name, '-v'], cwd=CORE, stdout=stream,
                stderr=subprocess.STDOUT, check=False).returncode
        counts = re.findall(r'Ran ([0-9]+) tests? in ([0-9.]+)s', log.read_text(encoding='utf-8'))
        results.append(dict(module=name, exit_code=code,
            tests=None if not counts else int(counts[-1][0]), log=str(log)))
        print(json.dumps(results[-1], ensure_ascii=False))
    after = {str(p): stamp(p) for p in CORE.glob('*.py')}
    result = dict(modules=results, tests=sum(row['tests'] or 0 for row in results),
        all_tests_passed=all(row['exit_code'] == 0 and row['tests'] is not None for row in results),
        seconds=round(time.monotonic()-start, 3), changes_since_full_suite_start=prior_drift,
        changed_during_targeted_run=[path for path in before if after[path] != before[path]],
        production_sources_before=before,
        limit='Only these session delivery tests; does not revalidate all 285 cases after concurrent edits.')
    STEM.with_suffix('.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('modules', 'production_sources_before')}, ensure_ascii=False))
    return 0 if result['all_tests_passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
