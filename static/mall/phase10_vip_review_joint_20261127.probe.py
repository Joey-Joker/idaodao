"""只导入和收集，不运行 setup/用例；不安装真实 audit hook。"""
import ast
import builtins
from collections import Counter
from contextlib import ExitStack
import hashlib
import importlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).with_suffix('').with_suffix('')
sys.path.insert(0, str(ROOT))
tempfile.tempdir = os.environ.get('TMPDIR') or os.environ.get('TEMP') or os.environ['TMP']
review = json.loads(Path(str(PREFIX) + '.json').read_text('utf-8'))
source_before = {path: hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in review['source_hashes']}
changed_since_ast_review = [path for path in source_before if source_before[path] != review['source_hashes'][path]]
print(json.dumps(dict(stage='import_and_collection_start', changed_since_ast_review=changed_since_ast_review), ensure_ascii=False), flush=True)
attempts = []
write_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


def denied(operation, arguments):
    row = dict(operation=operation, arguments=[str(value) for value in arguments])
    attempts.append(row)
    raise PermissionError('read-only import probe blocked: ' + json.dumps(row, ensure_ascii=False))


def guard_open(original):
    def guarded(file, mode='r', *args, **kwargs):
        if any(c in mode for c in 'wax+'):
            denied('open', (file, mode))
        return original(file, mode, *args, **kwargs)
    return guarded


original_os_open = os.open


def os_open(path, flags, *args, **kwargs):
    if flags & write_flags:
        denied('os.open', (path, flags))
    return original_os_open(path, flags, *args, **kwargs)


def reject_operation(name):
    def reject(*args, **kwargs):
        denied(name, args)
    return reject


def ids(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from ids(item)
        else:
            yield item.id()


with ExitStack() as scope:
    scope.enter_context(patch.object(builtins, 'open', guard_open(builtins.open)))
    scope.enter_context(patch.object(io, 'open', guard_open(io.open)))
    scope.enter_context(patch.object(os, 'open', os_open))
    scope.enter_context(patch.object(sys, 'addaudithook', reject_operation('sys.addaudithook')))
    for name in ('mkdir', 'remove', 'unlink', 'rmdir', 'rename', 'replace', 'chmod', 'utime'):
        scope.enter_context(patch.object(os, name, reject_operation('os.' + name)))
    verification = importlib.import_module('verify_mall_purchase_repair_20261126')
    modules = [importlib.import_module(row['module']) for row in review['modules']]
    verify_tree = ast.parse(Path(verification.__file__).read_text('utf-8-sig'))
    main = next(n for n in verify_tree.body if isinstance(n, ast.FunctionDef) and n.name == 'main')
    expression = next(n.value for n in main.body if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == 'modules' for t in n.targets))
    base_modules = [getattr(verification, node.id) for node in expression.left.elts]
    base_ids = [test for module in base_modules
                for test in ids(unittest.defaultTestLoader.loadTestsFromModule(module))]
    collected = {module.__name__: list(ids(unittest.defaultTestLoader.loadTestsFromModule(module)))
                 for module in modules}
    new_ids = [test for tests in collected.values() for test in tests]
    child_ids = list(ids(unittest.defaultTestLoader.loadTestsFromTestCase(verification.child_delta_tests.ChildGenderDeltaTests)))
    compatibility = verification.CareerSessionTests('test_gender_change_unavailable_preserves_the_role_and_paid_orders').id()
    all_ids = base_ids + [compatibility] + child_ids + new_ids

assert attempts == [], attempts
duplicates = {name: count for name, count in Counter(all_ids).items() if count > 1}
source_after = {path: hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in source_before}
result = dict(scope='actual imports and unittest collection only; no runner/main/setUpClass/setUp/test execution',
              command='E:/Python315/python.exe -B -X utf8 static/mall/phase10_vip_review_joint_20261127.probe.py',
              sys_dont_write_bytecode=sys.dont_write_bytecode,
              tempdir_preinitialized_from_environment=tempfile.tempdir,
              attempted_writes_or_audit_registrations=attempts,
              module_counts={name:len(tests) for name, tests in collected.items()},
              base_module_counts={module.__name__:unittest.defaultTestLoader.loadTestsFromModule(module).countTestCases() for module in base_modules},
              base_count=len(base_ids) + 1 + len(child_ids), additional_count=len(new_ids), total_collected=len(all_ids),
              historical_base_count=282, historical_count_applied=False,
              base_additional_id_overlap=sorted(set(base_ids + [compatibility] + child_ids) & set(new_ids)),
              duplicate_ids=duplicates, child_count=len(child_ids),
              source_hashes_before=source_before, source_hashes_after=source_after,
              changed_since_ast_review=changed_since_ast_review,
              changed_during_probe=[p for p in source_before if source_before[p] != source_after[p]],
              all_test_ids=all_ids)
Path(str(PREFIX) + '.import_probe.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', 'utf-8')
print(json.dumps({k:result[k] for k in ('scope', 'attempted_writes_or_audit_registrations', 'base_count',
                 'base_module_counts', 'additional_count', 'total_collected', 'duplicate_ids', 'child_count', 'changed_during_probe')}, ensure_ascii=False, indent=2))
assert len(new_ids) == 45
assert not result['base_additional_id_overlap'] and not duplicates
