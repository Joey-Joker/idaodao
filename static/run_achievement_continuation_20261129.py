"""成就续修定向回归：临时存档、文件访问审计及运行版本记录。"""
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import unittest


CORE = Path(__file__).resolve().parents[1]
ROOT = CORE.parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/companions')]


def main():
    label, *targets = sys.argv[1:]
    if not targets or not label.replace('_', '').isalnum():
        raise ValueError('需要日志名称和明确的 unittest 测试目标')
    prefix = CORE / 'static' / ('achievement_continuation_' + label + '_20261129')
    paths = {CORE / name for name in (
        'achievement_progress.py', 'achievement_events.py', 'achievement_state.py',
        'native_achievements.py', 'native_social.py', 'story_opening.py',
        'family_manor_battle.py', 'family_manor_raid.py')}
    for target in targets:
        parts = target.split('.')
        while parts:
            path = CORE.joinpath(*parts).with_suffix('.py')
            if path.is_file():
                paths.add(path)
                break
            parts.pop()
    before = {str(path.relative_to(CORE)): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in sorted(paths)}
    violations = []
    extracted = {'player_speed_candidate.dat', 'skills_candidate.187.bin',
                 'skills_bar_candidate.343.bin'}
    with prefix.with_suffix('.log').open('w', encoding='utf-8') as log, \
            prefix.with_suffix('.json').open('w', encoding='utf-8') as manifest:
        def audit(event, args):
            if event != 'open' or not isinstance(args[0], (str, bytes, os.PathLike)):
                return
            path = Path(os.fsdecode(args[0])).resolve()
            if not path.is_relative_to(ROOT):
                return
            mode, flags = args[1] or '', args[2]
            writing = any(c in mode for c in 'wax+') or flags & (
                os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
            parts = {part.lower() for part in path.parts}
            blocked = (writing or path.suffix.lower() in ('.exe', '.dll')
                       or path.name.lower() in extracted
                       or any(part in ('offline_sessions', 'xversion')
                              or 'backup' in part for part in parts))
            if blocked:
                violations.append({'path': str(path), 'writing': bool(writing)})
                raise PermissionError('ACHIEVEMENT_SCOPE_BLOCKED: ' + str(path))

        sys.addaudithook(audit)
        started = time.monotonic()
        suite = unittest.defaultTestLoader.loadTestsFromNames(targets)
        result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
        after = {str(path.relative_to(CORE)): hashlib.sha256(path.read_bytes()).hexdigest()
                 for path in sorted(paths)}
        summary = dict(targets=targets, tests=result.testsRun, failures=len(result.failures),
                       errors=len(result.errors), skipped=len(result.skipped),
                       seconds=round(time.monotonic() - started, 3),
                       scope_violations=violations,
                       changed_sources=[name for name in before if before[name] != after[name]],
                       source_sha256=after)
        manifest.write(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
        log.write(json.dumps(summary, ensure_ascii=False) + '\n')
        print(json.dumps(summary, ensure_ascii=False))
        return int(not result.wasSuccessful() or bool(violations) or bool(summary['changed_sources']))


if __name__ == '__main__':
    raise SystemExit(main())
