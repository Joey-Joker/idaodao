from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
from description_validation_sources import source_file
PLAN = HERE / "zhenwu_complete_revalidation_plan_20261125.json"
label = sys.argv[1]
report_path = HERE / (label + ".json")
log_path = report_path.with_suffix(".log")
if report_path.exists() or log_path.exists():
    raise SystemExit("Use a new label to preserve previous evidence")
plan = json.loads(PLAN.read_bytes())
test_ids = plan["test_ids"]
assert len(test_ids) == len(set(test_ids)) == 249
files = sorted(set(plan["source_baseline"]["files"]) | {
    row["path"] for row in plan["dependency_stabilization_audit"]["confirmed_key_snapshot_files"]
} | {
    str(PLAN.relative_to(ROOT)).replace("\\", "/"),
    str(Path(__file__).resolve().relative_to(ROOT)).replace("\\", "/"),
    "native_player_combat_wudu_soul.py",
    "native_player_combat_wudu.py",
    "native_conglong_team_source.py",
    "native_conglong_targetability.py",
    "native_career_phase_guard.py",
    "native_conglong_fusion.py",
    "native_player_combat_conglong_taotie.py",
    "native_player_combat_conglong_hualong.py",
    "native_career_description_overrides.py",
    "static/skill_semantics/description_override_evidence.json",
})


def local_dependencies(paths):
    """冻结当前选择集实际可达的本地导入及静态数据文件。"""
    found={name for name in paths if source_file(name)};pending=list(found)
    while pending:
        name=pending.pop();path=ROOT/name
        if path.suffix!='.py':continue
        tree=ast.parse(path.read_text(encoding='utf-8-sig'),filename=name)
        modules=[];data=[]
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):modules.extend(alias.name for alias in node.names)
            elif isinstance(node,ast.ImportFrom):
                base=node.module or ''
                if node.level:
                    parent=path.parent
                    for _ in range(node.level-1):parent=parent.parent
                    base='.'.join((*parent.relative_to(ROOT).parts,base)).strip('.')
                if base:modules.append(base)
                modules.extend((base+'.'if base else '')+alias.name for alias in node.names if alias.name!='*')
            elif isinstance(node,ast.Constant)and isinstance(node.value,str)and node.value.endswith(('.json','.lua')):
                for candidate in (ROOT/node.value,path.parent/node.value):
                    if candidate.is_file()and candidate.is_relative_to(ROOT):data.append(candidate)
        for module in modules:
            parts=module.split('.')
            for index in range(1,len(parts)+1):
                base=ROOT.joinpath(*parts[:index])
                for candidate in (base.with_suffix('.py'),base/'__init__.py'):
                    if candidate.is_file():data.append(candidate)
        for candidate in data:
            relative=candidate.relative_to(ROOT).as_posix()
            if source_file(relative) and relative not in found:found.add(relative);pending.append(relative)
    return sorted(found)


files=local_dependencies(files)
files=sorted(set(files)|{'static/skill_semantics/description_validation_sources.py'})


def hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in files}


child = """import json, sys, unittest
from pathlib import Path
tid, output = sys.argv[1:]
loader = unittest.TestLoader()
suite = loader.loadTestsFromName(tid)
assert not loader.errors, loader.errors
assert suite.countTestCases() == 1, (tid, suite.countTestCases())
result = unittest.TextTestRunner(verbosity=2).run(suite)
data = dict(test_id=tid, testsRun=result.testsRun, successful=result.wasSuccessful(),
    failures=[dict(test=t.id(), traceback=trace) for t, trace in result.failures],
    errors=[dict(test=t.id(), traceback=trace) for t, trace in result.errors],
    skipped=[dict(test=t.id(), reason=reason) for t, reason in result.skipped],
    expected_failures=[dict(test=t.id(), traceback=trace) for t, trace in result.expectedFailures],
    unexpected_successes=[t.id() for t in result.unexpectedSuccesses])
Path(output).write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
sys.exit(0 if result.wasSuccessful() else 1)
"""
before = hashes()
old = plan["source_baseline"]["files"]
prior_drift = [name for name in old if source_file(name) and before[name] != old[name]["sha256"]]
started = time.monotonic()
report = dict(
    schema="zhenwu-exact-serial-description-revalidation-v1",
    started_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    command=[sys.executable, "-B", *sys.argv],
    selected_test_ids=test_ids,
    selected_tests=len(test_ids),
    source_sha256_before=before,
    plan_baseline_changed_before_run=prior_drift,
    results=[],
    scope="offline production owners and temporary Stores; no game client or real character saves",
    goal_complete=False,
)
with log_path.open("x", encoding="utf8") as log:
    for index, tid in enumerate(test_ids, 1):
        current = hashes()
        changed = [name for name in files if current[name] != before[name]]
        if changed:
            report["interrupted_by_source_changes"] = changed
            break
        print(f"[{index}/{len(test_ids)}] {tid}", flush=True)
        print(f"[{index}/{len(test_ids)}] {tid}", file=log, flush=True)
        item_path = HERE / (label + ".item.json")
        tick = time.monotonic()
        run = subprocess.run([sys.executable, "-B", "-c", child, tid, str(item_path)],
                             cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        if item_path.exists():
            item = json.loads(item_path.read_bytes())
            item_path.unlink()
        else:
            item = dict(test_id=tid, testsRun=0, successful=False, child_result_missing=True)
        item.update(seconds=time.monotonic() - tick, returncode=run.returncode)
        after_item = hashes()
        item["changed_sources"] = [name for name in files if after_item[name] != before[name]]
        report["results"].append(item)
        report["seconds"] = time.monotonic() - started
        report["source_sha256_after"] = after_item
        report["changed_during_run"] = item["changed_sources"]
        report["testsRun"] = sum(row["testsRun"] for row in report["results"])
        report["successful"] = (len(report["results"]) == len(test_ids) and all(
            row["successful"] and row["returncode"] == 0 and not row.get("skipped")
            and not row.get("expected_failures") and not row["changed_sources"]
            for row in report["results"]))
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
        if not item["successful"] or run.returncode or item.get("skipped") or item.get("expected_failures") or item["changed_sources"]:
            break
report["seconds"] = time.monotonic() - started
report["source_sha256_after"] = hashes()
report["changed_during_run"] = [name for name in files if report["source_sha256_after"][name] != before[name]]
report["successful"] = bool(report.get("successful")) and not report["changed_during_run"]
report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
print(json.dumps({key: report.get(key) for key in ("testsRun", "successful", "seconds", "changed_during_run")}))
raise SystemExit(0 if report["successful"] else 1)
