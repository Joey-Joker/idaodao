"""只解析指定源码；不导入 runner、验证器或任何被审查测试。"""
import ast
from collections import Counter
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).with_suffix('')
RUNNER = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase10_joint_runner.py'
VERIFY = ROOT / 'verify_mall_purchase_repair_20261126.py'
CHILD = ROOT / 'static/mall/career_shared_delta_review_phase7_20261127.py'
CAREER = ROOT / 'career_session.py'
BASELINE = ROOT / 'backups/official_five_20261126/child_combined/round2/career_session.py'
sources = {}


def read(path):
    path = path.resolve()
    if path not in sources:
        sources[path] = path.read_bytes()
    return ast.parse(sources[path].decode('utf-8-sig'), filename=str(path))


def assigned(tree, name):
    return next(n.value for n in tree.body if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == name for t in n.targets))


def method(tree, name):
    found = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name]
    assert len(found) == 1, (name, len(found))
    return found[0]


def import_body(nodes):
    for node in nodes:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(node, ast.If) and ast.unparse(node.test) == "__name__ == '__main__'":
            yield from import_body(node.orelse)
            continue
        yield node
        if isinstance(node, ast.If):
            yield from import_body(node.body)
            yield from import_body(node.orelse)


runner, verify, child, career, baseline = [read(p) for p in (RUNNER, VERIFY, CHILD, CAREER, BASELINE)]
names = ast.literal_eval(assigned(runner, 'MODULES'))
main = method(verify, 'main')
base_aliases = [n.id for n in assigned(main, 'modules').left.elts]
aliases = {}
for node in verify.body:
    if isinstance(node, ast.Import):
        aliases.update({a.asname or a.name: a.name for a in node.names})
    elif isinstance(node, ast.ImportFrom):
        aliases.update({a.asname or a.name: node.module + '.' + a.name for a in node.names})
base_names = [aliases[a] for a in base_aliases]
assert len(names) == len(set(names)) == 8
assert not set(names) & set(base_names)

modules, new_ids = [], []
hair_tree = None
for name in names:
    path = ROOT.joinpath(*name.split('.')).with_suffix('.py')
    tree = read(path)
    calls = [n for node in import_body(tree.body) for n in ast.walk(node)
             if isinstance(n, ast.Call)]
    # Function bodies and __main__ bodies are excluded from the direct import surface.
    audits = [dict(line=n.lineno, expression=ast.unparse(n)) for n in calls
              if ast.unparse(n.func) == 'sys.addaudithook']
    writes = [dict(line=n.lineno, expression=ast.unparse(n)) for n in calls
              if isinstance(n.func, ast.Attribute) and n.func.attr in
              ('write_text', 'write_bytes', 'mkdir', 'unlink', 'rename', 'replace')]
    classes = []
    for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
        assert [ast.unparse(b) for b in cls.bases] == ['unittest.TestCase']
        tests = [n.name for n in cls.body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')]
        new_ids.extend(name + '.' + cls.name + '.' + test for test in tests)
        classes.append(dict(name=cls.name, methods=tests, count=len(tests)))
    modules.append(dict(module=name, path=str(path), classes=classes,
                        count=sum(c['count'] for c in classes),
                        direct_import_audit_registration=audits, direct_import_file_writes=writes,
                        load_tests_override=any(isinstance(n, ast.FunctionDef) and n.name == 'load_tests' for n in tree.body),
                        imports=[ast.unparse(n) for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]))
    if 'hair_activity' in name:
        hair_tree = tree
assert len(new_ids) == len(set(new_ids)) == 45

# Reuse only the extracted hook function; do not register it or open a target file.
hook = method(hair_tree, 'temp_writes_only')
temp_root = Path(os.environ.get('TMPDIR') or os.environ.get('TEMP') or os.environ['TMP']).resolve()
namespace = dict(os=os, Path=Path, TEMP_ROOT=temp_root)
exec(compile(ast.fix_missing_locations(ast.Module(body=[hook], type_ignores=[])),
             'extracted_hair_audit_hook_no_registration', 'exec'), namespace)
targets = [ROOT / 'static/mall/purchase_repair_nine_agents_20261127.phase10.json',
           RUNNER.parent / 'phase10_joint_process_result.json']
dry_run = []
for path in targets:
    try:
        namespace['temp_writes_only']('open', (str(path), 'w', os.O_WRONLY | os.O_CREAT | os.O_TRUNC))
    except PermissionError as error:
        dry_run.append(dict(path=str(path), blocked=True, error=str(error)))
    else:
        dry_run.append(dict(path=str(path), blocked=False))
assert all(r['blocked'] for r in dry_run)

setup = method(child, 'setUpClass')
loop = next(n for n in ast.walk(setup) if isinstance(n, ast.For))
boundaries = ast.literal_eval(loop.iter)
assert len(boundaries) == 10
checks = []
for name in boundaries:
    actual = ast.dump(method(career, name), include_attributes=False)
    expected = ast.dump(method(baseline, name), include_attributes=False)
    checks.append(dict(method=name, unchanged=actual == expected,
                       current_ast_sha256=hashlib.sha256(actual.encode()).hexdigest(),
                       baseline_ast_sha256=hashlib.sha256(expected.encode()).hexdigest()))
child_calls = [ast.unparse(n) for n in ast.walk(main) if isinstance(n, ast.Call)
               and ast.unparse(n.func) == 'patch.object' and any(isinstance(a, ast.Constant) and a.value == 'CURRENT' for a in n.args)]
assert len(child_calls) == 1 and 'child_source_sha256' in child_calls[0]

report = dict(
    reviewed_at=datetime.now().astimezone().isoformat(),
    scope='read-only AST/source review; no target module import, suite execution, hook registration, or attempted report write',
    blocking_findings=[dict(id='import_global_audit_hook', path=row['path'],
        line=call['line'], effect='Import installs process-wide temp-only audit hook; both joint output paths are rejected')
        for row in modules for call in row['direct_import_audit_registration']],
    resolved_findings=[dict(id='hair_import_global_audit_hook',
        observed_initial_sha256='ca69c37fe6221f45cbaa5cb21cb3bdcbb67e0a946014e4a5c842c5f14ac20b85',
        observed_initial_line=35,
        resolution='Collaborator moved registration under __main__; reviewer made no target edits',
        current_has_import_registration=any(row['direct_import_audit_registration'] for row in modules if 'hair_activity' in row['module']))],
    modules=modules, appended_test_method_count=45, appended_test_ids=new_ids,
    duplicate_appended_ids=[name for name, count in Counter(new_ids).items() if count > 1],
    base_module_count=len(base_names), base_module_names=base_names,
    overlap_module_names=sorted(set(names) & set(base_names)),
    collection_scope='static declared TestCase methods only; imported module fixture aliases are not additional suites',
    historical_base_count=282, projected_count_if_collection_unchanged=327, suite_executed=False,
    parameter_names=[arg.arg for arg in main.args.kwonlyargs],
    module_append_expression=ast.unparse(assigned(main, 'modules')),
    child_hash_patch=child_calls[0],
    child_runner_parameter_calls=[ast.unparse(n) for n in ast.walk(runner) if isinstance(n, ast.Call) and ast.unparse(n.func) == 'verification.main'],
    child_source_sha256=hashlib.sha256(sources[CAREER.resolve()]).hexdigest(),
    child_declared_baseline_sha256=ast.literal_eval(assigned(child, 'BASELINE_SHA')),
    child_actual_baseline_sha256=hashlib.sha256(sources[BASELINE.resolve()]).hexdigest(),
    child_boundaries=checks, dry_hook_function_checks=dry_run, dry_hook_temp_root=str(temp_root),
    dry_hook_interpretation='Extracted original hook function rejects both paths if called; current import does not register it',
    source_hashes={str(p):hashlib.sha256(raw).hexdigest() for p, raw in sources.items()},
    changed_during_review=[str(p) for p, raw in sources.items() if p.read_bytes() != raw],
)
Path(str(PREFIX) + '.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', 'utf-8')
print(json.dumps(dict(blocking_findings=report['blocking_findings'], module_test_counts={m['module']:m['count'] for m in modules},
                      appended_count=45, child_ast_matched=sum(c['unchanged'] for c in checks),
                      child_ast_total=10, dry_outputs_blocked=sum(r['blocked'] for r in dry_run),
                      changed_during_review=report['changed_during_review']), ensure_ascii=False, indent=2))
