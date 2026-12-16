"""核对同一冻结副本的283项真武证据，不执行测试，不改写原报告。"""

import argparse
from collections import Counter
import datetime
import hashlib
import json
from pathlib import Path


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path, inputs):
    path = path.resolve(strict=True)
    raw = path.read_bytes()
    inputs.append(dict(path=str(path), sha256=hashlib.sha256(raw).hexdigest()))
    return json.loads(raw)


def exact_ids(ids):
    require(isinstance(ids, list) and bool(ids), "精确ID清单必须是非空列表")
    for tid in ids:
        require(isinstance(tid, str) and len(tid.split(".")) >= 3
                and all(part.isidentifier() for part in tid.split(".")),
                f"非精确模块.类.方法ID: {tid!r}")
    require(len(ids) == len(set(ids)), "精确ID清单内有重复")
    return ids


def source_check(check, copied, manifest_hash, runner_hash):
    require(check["successful"] is True and check["sha256"] == copied
            and check["changed_files"] == [] and check["read_errors"] == {},
            "来源核验未通过或未逐文件对应copied_sha256")
    for name, expected in (("manifest", manifest_hash), ("runner", runner_hash)):
        entry = check[name]
        require(entry["sha256"] == entry["expected_sha256"] == expected
                and entry["changed"] is False and entry["read_error"] is None,
                f"{name}身份变化或核验不完整")


def verify_report(path, root, manifest, manifest_hash, inputs):
    path = path.resolve(strict=True)
    path.relative_to(root / "static" / "skill_semantics")
    require(path.name == "summary.json", "reports须指向module runner的summary.json")
    report = read_json(path, inputs)
    plan = read_json(path.parent / "plan.json", inputs)
    for data in (plan, report):
        require(data["schema"] == "description-module-serial-v1",
                "不接受缺少当前manifest身份的旧报告schema")
        require(Path(data["root"]).resolve() == root
                and Path(data["output"]).resolve() == path.parent, "报告属于其他副本或输出目录")
    copied = manifest["copied_sha256"]
    context = plan["sources"]
    require(Path(context["root"]).resolve() == root
            and context["files"] == manifest["files"]
            and context["copied_sha256"] == copied
            and context["manifest_sha256"] == report["manifest_sha256"] == manifest_hash,
            "报告manifest或复制hash清单与显式root不一致")
    runner = context["runner"]
    require(report["runner"] == runner and sha256(Path(runner["path"])) == runner["sha256"],
            "runner身份不一致或当前文件已变化")
    inputs.append(dict(path=str(Path(runner["path"]).resolve()), sha256=runner["sha256"]))
    selected = exact_ids(plan["selected_test_ids"])
    require(report["selected_test_ids"] == selected
            and plan["selected_tests"] == report["selected_tests"] == len(selected),
            "报告与运行计划的选择清单或数量不一致")
    ids_source = plan["ids_source"]
    source_bytes = Path(ids_source["path"]).read_bytes()
    require(hashlib.sha256(source_bytes).hexdigest() == ids_source["sha256"], "运行ID材料已变化")
    source_ids = json.loads(source_bytes)
    for key in ids_source["key"].split("."):
        source_ids = source_ids[key]
    require(source_ids == selected, "运行ID材料与报告选择不一致")
    inputs.append(dict(path=str(Path(ids_source["path"]).resolve()), sha256=ids_source["sha256"]))

    grouped = {}
    for selected_index, tid in enumerate(selected, 1):
        parts = tid.split(".")
        module = ".".join(parts[:-2])
        module_file = "/".join(parts[:-2]) + ".py"
        require(module_file in copied, f"测试模块未在冻结清单内: {module_file}")
        grouped.setdefault(module, []).append(dict(test_id=tid, selected_index=selected_index,
                                                  module=module, module_file=module_file))
    expected_batches = []
    entries = []
    for module, module_entries in grouped.items():
        for entry in module_entries:
            entries.append(entry)
            entry["execution_index"] = len(entries)
        expected_batches.append(dict(module=module, entries=module_entries))
    execution = [entry["test_id"] for entry in entries]
    require(plan["batches"] == expected_batches
            and plan["execution_test_ids"] == report["execution_test_ids"] == execution
            and report["result_test_ids"] == report["executed_test_ids"] == execution
            and report["uncompleted_test_ids"] == report["not_run_test_ids"] == [],
            "执行/结果ID有重复、遗漏或与模块批次不一致")
    require(report["successful"] is True and report["selection_complete"] is True
            and report["goal_complete"] is False and report["stopped"] is None
            and type(report["testsRun"]) is int
            and report["testsRun"] == report["passed_tests"] == len(selected),
            "报告未完整通过当前选择或完成标记不正确")
    source_check(report["final_sources"], copied, manifest_hash, runner["sha256"])
    require(len(report["batches"]) == len(expected_batches), "批次数量不完整")
    for index, (actual, expected) in enumerate(zip(report["batches"], expected_batches), 1):
        batch_file = path.parent / f"batch-{index:04d}.json"
        require(read_json(batch_file, inputs) == actual, "独立批次结果与summary不一致")
        batch_ids = [entry["test_id"] for entry in expected["entries"]]
        require(actual["module"] == expected["module"] and actual["successful"] is True
                and type(actual["returncode"]) is int and actual["returncode"] == 0
                and actual["selected_test_ids"] == actual["result_test_ids"] == batch_ids
                and actual["missing_result"] is None, "批次有非零退出、遗漏或未通过")

    item_paths = [f'item-{entry["execution_index"]:04d}.json' for entry in entries]
    require(report["item_results"] == item_paths, "逐项证据路径有重复或遗漏")
    for entry, item_name in zip(entries, item_paths):
        item = read_json(path.parent / item_name, inputs)
        tid = entry["test_id"]
        require(all(item[key] == value for key, value in entry.items()), f"逐项结果身份错误: {tid}")
        require(type(item["testsRun"]) is int and item["testsRun"] == 1
                and type(item["loaded_count"]) is int and item["loaded_count"] == 1
                and item["loaded_test_id"] == tid
                and item["successful"] is True and item["unittest_successful"] is True
                and item["status"] == "passed" and item["exception"] is None
                and all(item[key] == [] for key in ("loader_errors", "failures", "errors",
                                                   "skipped", "expected_failures", "unexpected_successes")),
                f"测试未精确运行一次并通过: {tid}")
        for phase in ("source_before", "source_after"):
            try:
                source_check(item[phase], copied, manifest_hash, runner["sha256"])
            except ValueError as exc:
                raise ValueError(f"{tid} {phase}: {exc}") from exc
    return dict(path=str(path), selected_test_ids=selected, verified_test_ids=execution,
                testsRun=len(entries), runner=runner, manifest_sha256=manifest_hash, successful=True)


def verify_completed_prefix(directory, root, manifest, manifest_hash, inputs):
    directory = directory.resolve(strict=True)
    directory.relative_to(root / "static" / "skill_semantics")
    require(not (directory / "summary.json").exists(), "已有summary的运行应使用--reports核验")
    plan = read_json(directory / "plan.json", inputs)
    require(plan["schema"] == "description-module-serial-v1"
            and Path(plan["root"]).resolve() == root
            and Path(plan["output"]).resolve() == directory, "中断运行计划身份不一致")
    context = plan["sources"]
    copied = manifest["copied_sha256"]
    require(context["files"] == manifest["files"] and context["copied_sha256"] == copied
            and context["manifest_sha256"] == manifest_hash
            and Path(context["root"]).resolve() == root, "中断运行来源与当前manifest不一致")
    runner = context["runner"]
    require(sha256(Path(runner["path"])) == runner["sha256"], "中断运行runner已变化")
    inputs.append(dict(path=str(Path(runner["path"]).resolve()), sha256=runner["sha256"]))
    ids_source = plan["ids_source"]
    ids = read_json(Path(ids_source["path"]), inputs)
    require(inputs[-1]["sha256"] == ids_source["sha256"], "中断运行ID材料已变化")
    for key in ids_source["key"].split("."):
        ids = ids[key]
    require(exact_ids(ids) == plan["selected_test_ids"]
            and plan["selected_tests"] == len(ids), "中断运行选择清单不一致")
    grouped = {}
    for selected_index, tid in enumerate(ids, 1):
        module = ".".join(tid.split(".")[:-2])
        module_file = module.replace(".", "/") + ".py"
        require(module_file in copied, f"测试模块不在冻结manifest: {module_file}")
        grouped.setdefault(module, []).append(dict(test_id=tid, selected_index=selected_index,
                                                  module=module, module_file=module_file))
    batches, entries = [], []
    for module, rows in grouped.items():
        for entry in rows:
            entries.append(entry)
            entry["execution_index"] = len(entries)
        batches.append(dict(module=module, entries=rows))
    require(plan["batches"] == batches
            and plan["execution_test_ids"] == [entry["test_id"] for entry in entries],
            "中断运行模块批次或执行顺序不一致")
    verified, accepted_batches = [], []
    for index, batch in enumerate(batches, 1):
        path = directory / f"batch-{index:04d}.json"
        if not path.exists():
            break
        result = read_json(path, inputs)
        batch_ids = [entry["test_id"] for entry in batch["entries"]]
        require(result["module"] == batch["module"] and result["successful"] is True
                and type(result["returncode"]) is int and result["returncode"] == 0
                and result["selected_test_ids"] == result["result_test_ids"] == batch_ids
                and result["missing_result"] is None, "只接受完整且exit0的模块子进程")
        for entry in batch["entries"]:
            item = read_json(directory / f'item-{entry["execution_index"]:04d}.json', inputs)
            require(all(item[key] == value for key, value in entry.items())
                    and type(item["loaded_count"]) is int and item["loaded_count"] == 1
                    and item["loaded_test_id"] == entry["test_id"]
                    and type(item["testsRun"]) is int and item["testsRun"] == 1
                    and item["successful"] is True and item["unittest_successful"] is True
                    and item["status"] == "passed" and item["exception"] is None
                    and all(item[key] == [] for key in ("loader_errors", "failures", "errors",
                        "skipped", "expected_failures", "unexpected_successes")),
                    f'中断前逐项证据未通过: {entry["test_id"]}')
            for phase in ("source_before", "source_after"):
                source_check(item[phase], copied, manifest_hash, runner["sha256"])
            verified.append(entry["test_id"])
        accepted_batches.append(str(path))
    require(verified and len(verified) < len(ids), "须有完整模块前缀及尚未完成的后缀")
    return dict(path=str(directory), evidence_kind="completed_module_prefix_of_interrupted_run",
                original_run_complete=False, original_selected_tests=len(ids),
                completed_batch_paths=accepted_batches, verified_test_ids=verified,
                original_unaccepted_test_ids=plan["execution_test_ids"][len(verified):],
                testsRun=len(verified), runner=runner, manifest_sha256=manifest_hash, successful=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--reports", required=True, nargs="+", action="extend", type=Path)
    parser.add_argument("--completed-prefix", action="append", type=Path, default=[],
                        help="仅核验无summary运行中已完整exit0的模块前缀；不接受部分模块")
    parser.add_argument("--plan", required=True, nargs="+", action="extend", type=Path,
                        help="一份283项计划，或两份合计283项且无重复的计划；均读取test_ids")
    parser.add_argument("--output", required=True, type=Path, help="新JSON路径，拒绝覆盖")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output已存在，必须保留原证据并使用新路径")
    if len(args.plan) not in (1, 2):
        parser.error("plan须提供一份或两份计划")
    inputs = []
    errors = []
    plans = []
    reports = []
    planned = []
    verified = []
    manifest = None
    manifest_hash = None
    copied = None
    transformations = []
    current_before = None
    current_after = None
    root = args.root.resolve()
    tool_path = Path(__file__).resolve()
    tool_hash = sha256(tool_path)
    try:
        manifest_path = root / "validation_snapshot_manifest.json"
        manifest = read_json(manifest_path, inputs)
        manifest_hash = inputs[-1]["sha256"]
        require(manifest["schema"] == "description-validation-source-snapshot-v1"
                and manifest["source_copy_stable"] is True and manifest["fixture_only"] is True
                and Path(manifest["snapshot_root"]).resolve() == root, "root不是manifest指定的稳定冻结副本")
        files = manifest["files"]
        copied = manifest["copied_sha256"]
        original = manifest["source_sha256_before"]
        require(isinstance(files, list) and bool(files)
                and all(isinstance(name, str) for name in files)
                and len(files) == len(set(files)) and set(files) == set(copied)
                and set(original) == set(copied) and original == manifest["source_sha256_after"]
                and manifest["changed_during_copy"] == [], "manifest复制来源不完整或不稳定")
        for name in files:
            relative = Path(name)
            require(not relative.anchor and ".." not in relative.parts, f"非法来源路径: {name}")
            (root / relative).resolve().relative_to(root)
        transformations = manifest.get("source_transformations", [])
        require(isinstance(transformations, list) and len(transformations) <= 1,
                "只接受已声明的一条current_listen_static ROOT变换")
        transformed = set()
        for transformation in transformations:
            name = transformation["path"]
            require(name == "static/current_listen_static.py"
                    and transformation["kind"] == "frozen_fixture_native_input_root_relocation"
                    and transformation["old"] == "ROOT = Path(__file__).resolve().parents[3]"
                    and transformation["new"] == "ROOT = Path(__file__).resolve().parents[1] / 'native_fixture_inputs'"
                    and transformation["base_copied_sha256"] == original[name]
                    and transformation["copied_sha256"] == copied[name],
                    "变换类型、语句或原/新hash与声明不一致")
            raw = (root / name).read_bytes()
            old, new = (transformation[key].encode("utf-8") for key in ("old", "new"))
            require(raw.count(new) == 1
                    and hashlib.sha256(raw.replace(new, old, 1)).hexdigest() == original[name],
                    "声明变换超出ROOT重绑定范围")
            transformed.add(name)
        require({name for name in files if original[name] != copied[name]} == transformed,
                "来源与复制hash存在未声明或无效的变换")
        current_before = {name: sha256(root / name) for name in files}
        require(current_before == copied, "当前副本文件已偏离copied_sha256")
        for path in args.plan:
            plan = read_json(path, inputs)
            ids = exact_ids(plan["test_ids"])
            plans.append(dict(path=inputs[-1]["path"], sha256=inputs[-1]["sha256"], test_ids=ids))
            planned.extend(ids)
        exact_ids(planned)
        require(len(planned) == 283, f"计划合计必须为283个精确ID，实际{len(planned)}")
        report_paths = [path.resolve(strict=True) for path in args.reports]
        require(len(report_paths) == len(set(report_paths)), "reports有重复路径")
        for path in report_paths:
            try:
                report = verify_report(path, root, manifest, manifest_hash, inputs)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errors.append(f"{path}: {type(exc).__name__}: {exc}")
                reports.append(dict(path=str(path), successful=False, error=errors[-1]))
            else:
                reports.append(report)
                verified.extend(report["verified_test_ids"])
        prefix_paths = [path.resolve(strict=True) for path in args.completed_prefix]
        require(len(prefix_paths) == len(set(prefix_paths)), "completed-prefix有重复路径")
        for path in prefix_paths:
            try:
                report = verify_completed_prefix(path, root, manifest, manifest_hash, inputs)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errors.append(f"{path}: {type(exc).__name__}: {exc}")
                reports.append(dict(path=str(path), successful=False, error=errors[-1]))
            else:
                reports.append(report)
                verified.extend(report["verified_test_ids"])
        identities = {(str(Path(row["runner"]["path"]).resolve()), row["runner"]["sha256"])
                      for row in reports if row["successful"]}
        require(len(identities) <= 1, "多报告使用的runner版本或路径不一致")
        current_after = {name: sha256(root / name) for name in files}
        require(current_after == copied, "汇总期间副本来源发生变化")
        require(sha256(tool_path) == tool_hash, "汇总器自身在读取期间变化")
        for source in inputs:
            require(sha256(Path(source["path"])) == source["sha256"],
                    f"读取期间证据材料变化: {source['path']}")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        errors.append(f"{type(exc).__name__}: {exc}")
    counts = Counter(verified)
    duplicates = [tid for tid, count in counts.items() if count != 1]
    missing = [tid for tid in planned if tid not in counts]
    planned_set = set(planned)
    unexpected = [tid for tid in counts if tid not in planned_set]
    complete = (not errors and len(planned) == 283 and len(verified) == len(planned)
                and not duplicates and not missing and not unexpected
                and len(reports) == len(args.reports) + len(args.completed_prefix)
                and all(row["successful"] for row in reports))
    summary = dict(schema="zhenwu-revalidation-evidence-summary-v1",
                   created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                   root=str(root), output=str(args.output.resolve()),
                   summarizer=dict(path=str(tool_path), sha256=tool_hash),
                   manifest_sha256=manifest_hash,
                   copied_sha256=copied,
                   source_transformations=transformations,
                   current_source_sha256_before=current_before, current_source_sha256_after=current_after,
                   plans=plans, reports=reports, input_evidence=inputs,
                   planned_test_ids=planned, verified_test_ids=verified,
                   planned_tests=len(planned), verified_testsRun=len(verified),
                   duplicate_test_ids=duplicates, missing_test_ids=missing, unexpected_test_ids=unexpected,
                   validation_errors=errors, successful=complete, selection_complete=complete,
                   goal_complete=False, behavior_tests_executed_by_summarizer=0)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(summary, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps(dict(output=str(args.output.resolve()), selection_complete=complete,
                          goal_complete=False, verified_testsRun=len(verified),
                          missing_tests=len(missing), duplicate_tests=len(duplicates),
                          validation_errors=errors), ensure_ascii=False))
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
