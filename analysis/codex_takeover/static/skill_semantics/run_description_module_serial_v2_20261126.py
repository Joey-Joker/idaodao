"""冻结副本内按模块串行验证；同模块复用 import，每项独立加载和 Result。"""

import argparse
import contextlib
import datetime
import hashlib
import json
import subprocess
import sys
import time
import traceback
import unittest
from pathlib import Path


def sha256(path):
    digest = hashlib.sha256()
    buffer = bytearray(16 * 1024)
    view = memoryview(buffer)
    with path.open("rb") as stream:
        while count := stream.readinto(buffer):
            digest.update(view[:count])
    return digest.hexdigest()


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def check_sources(context):
    root = Path(context["root"])
    actual = {}
    read_errors = {}
    for name in context["files"]:
        try:
            path = (root / name).resolve()
            path.relative_to(root)
            actual[name] = sha256(path)
        except (OSError, ValueError) as exc:
            actual[name] = None
            read_errors[name] = str(exc)
    changed = [name for name in context["files"]
               if actual[name] != context["copied_sha256"][name]]
    extra = {}
    for key, path, expected in (
        ("manifest", root / "validation_snapshot_manifest.json", context["manifest_sha256"]),
        ("runner", Path(context["runner"]["path"]), context["runner"]["sha256"]),
    ):
        try:
            value = sha256(path)
            error = None
        except OSError as exc:
            value, error = None, str(exc)
        extra[key] = dict(sha256=value, expected_sha256=expected,
                          changed=value != expected, read_error=error)
    return dict(checked_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                sha256=actual, changed_files=changed, read_errors=read_errors,
                manifest=extra["manifest"], runner=extra["runner"],
                successful=not changed and not read_errors
                and not any(row["changed"] for row in extra.values()))


def item_passed(item):
    return (item["loaded_count"] == 1 and item["loaded_test_id"] == item["test_id"]
            and item["testsRun"] == 1
            and item["unittest_successful"] and not item["loader_errors"]
            and not item["exception"]
            and not any(item[key] for key in ("failures", "errors", "skipped",
                                             "expected_failures", "unexpected_successes"))
            and item["source_before"] is not None and item["source_before"]["successful"]
            and item["source_after"]["successful"])


def run_batch(request):
    context = request["context"]
    root = Path(context["root"])
    output = Path(request["output"])
    # 子进程使用 -I；只在隔离的解释器搜索路径前加入明确副本。
    sys.path[:0] = [str(root), str(root / "static")]
    for entry in request["entries"]:
        started = time.monotonic()
        stem = f'item-{entry["execution_index"]:04d}'
        item = dict(entry, started_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    loaded_count=None, loaded_test_id=None, loader_errors=[],
                    testsRun=0, unittest_successful=False,
                    failures=[], errors=[], skipped=[], expected_failures=[],
                    unexpected_successes=[], exception=None, source_before=None, source_after=None,
                    successful=False, status="not_started", log=stem + ".log")
        loader = suite = case = result = None
        with (output / (stem + ".log")).open("x", encoding="utf-8") as log:
            with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                print(entry["test_id"], flush=True)
                item["source_before"] = check_sources(context)
                try:
                    if not item["source_before"]["successful"]:
                        item["status"] = "source_change_before"
                    else:
                        loader = unittest.TestLoader()
                        suite = loader.loadTestsFromName(entry["test_id"])
                        item["loader_errors"] = list(loader.errors)
                        item["loaded_count"] = suite.countTestCases()
                        if loader.errors or item["loaded_count"] != 1:
                            item["status"] = "load_rejected"
                        else:
                            case, = suite
                            item["loaded_test_id"] = case.id()
                            if item["loaded_test_id"] != entry["test_id"]:
                                raise ValueError(f"加载的测试身份不匹配: {item['loaded_test_id']}")
                            module_path = Path(sys.modules[entry["module"]].__file__).resolve()
                            if module_path != (root / entry["module_file"]).resolve():
                                raise ValueError(f"测试模块未从冻结副本加载: {module_path}")
                            # 每项创建新 Result；suite.run 保留独立的 setUp/tearDown 和清理流程。
                            result = unittest.TestResult()
                            result.failfast = True
                            item["status"] = "running"
                            result.startTestRun()
                            try:
                                suite.run(result)
                            finally:
                                result.stopTestRun()
                            item["status"] = "test_finished"
                except BaseException as exc:
                    item["status"] = "exception"
                    item["exception"] = dict(type=type(exc).__name__, traceback=traceback.format_exc())
                    print(item["exception"]["traceback"], file=log, flush=True)
                finally:
                    item["source_after"] = check_sources(context)
                if result is not None:
                    item.update(testsRun=result.testsRun, unittest_successful=result.wasSuccessful(),
                                failures=[dict(test=test.id(), traceback=detail)
                                          for test, detail in result.failures],
                                errors=[dict(test=test.id(), traceback=detail)
                                        for test, detail in result.errors],
                                skipped=[dict(test=test.id(), reason=reason)
                                         for test, reason in result.skipped],
                                expected_failures=[dict(test=test.id(), traceback=detail)
                                                   for test, detail in result.expectedFailures],
                                unexpected_successes=[test.id() for test in result.unexpectedSuccesses])
                item["seconds"] = time.monotonic() - started
                item["successful"] = bool(item_passed(item))
                if item["successful"]:
                    item["status"] = "passed"
                elif item["status"] == "test_finished":
                    item["status"] = ("source_change_after" if not item["source_after"]["successful"]
                                      else "test_not_passed")
                json.dump(item, log, ensure_ascii=False, indent=2)
                log.write("\n")
                log.flush()
        write_json(output / (stem + ".json"), item)
        print(json.dumps(dict(test_id=entry["test_id"], status=item["status"],
                              successful=item["successful"]), ensure_ascii=False), flush=True)
        successful = item["successful"]
        del item, loader, suite, case, result
        if not successful:
            return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label", help="新输出目录标签；已有目录不可复用")
    parser.add_argument("--root", required=True, type=Path, help="明确的冻结副本根目录")
    parser.add_argument("--ids-file", required=True, type=Path)
    parser.add_argument("--ids-key", default="test_ids", help="JSON键路径，用点分隔")
    args = parser.parse_args()
    if (args.label in ("", ".", "..")
            or not all(char.isalnum() or char in "._-" for char in args.label)):
        parser.error("label只能包含文字、数字、点、短横线与下划线")
    root = args.root.resolve(strict=True)
    manifest_path = root / "validation_snapshot_manifest.json"
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    if (manifest["schema"] != "description-validation-source-snapshot-v1"
            or manifest["source_copy_stable"] is not True
            or manifest["fixture_only"] is not True
            or Path(manifest["snapshot_root"]).resolve() != root):
        parser.error("root须为manifest标明的稳定、仅夹具冻结副本")
    files = manifest["files"]
    if (not isinstance(files, list) or not files or not all(isinstance(name, str) for name in files)
            or len(files) != len(set(files)) or set(files) != set(manifest["copied_sha256"])):
        parser.error("manifest files须非空、无重复且与copied_sha256键完全对应")
    for name in files:
        relative = Path(name)
        if relative.anchor or ".." in relative.parts:
            parser.error(f"manifest路径须位于副本内: {name}")
        (root / relative).resolve().relative_to(root)
    ids_path = args.ids_file.resolve(strict=True)
    ids_bytes = ids_path.read_bytes()
    ids = json.loads(ids_bytes)
    for key in args.ids_key.split("."):
        ids = ids[key]
    if (not isinstance(ids, list) or not ids or not all(isinstance(tid, str) for tid in ids)
            or len(ids) != len(set(ids))):
        parser.error("精确ID清单须为非空、无重复字符串列表")
    grouped = {}
    for selected_index, tid in enumerate(ids, 1):
        parts = tid.split(".")
        if len(parts) < 3 or not all(part.isidentifier() for part in parts):
            parser.error(f"须使用模块.类.方法精确ID: {tid}")
        module = ".".join(parts[:-2])
        module_file = "/".join(parts[:-2]) + ".py"
        if module_file not in files:
            parser.error(f"测试模块未列入冻结manifest: {module_file}")
        grouped.setdefault(module, []).append(dict(test_id=tid, selected_index=selected_index,
                                                  module=module, module_file=module_file))
    batches = []
    execution_ids = []
    for module, entries in grouped.items():
        for entry in entries:
            execution_ids.append(entry["test_id"])
            entry["execution_index"] = len(execution_ids)
        batches.append(dict(module=module, entries=entries))
    runner_path = Path(__file__).resolve()
    context = dict(root=str(root), files=files, copied_sha256=manifest["copied_sha256"],
                   manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
                   runner=dict(path=str(runner_path), sha256=sha256(runner_path)))
    output_parent = (root / "static" / "skill_semantics").resolve(strict=True)
    output_parent.relative_to(root)
    output = output_parent / (args.label + ".module_serial")
    output.mkdir()
    started = time.monotonic()
    plan = dict(schema="description-module-serial-v1",
                started_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                command=[sys.executable, *sys.orig_argv[1:]], root=str(root), output=str(output),
                ids_source=dict(path=str(ids_path), key=args.ids_key,
                                sha256=hashlib.sha256(ids_bytes).hexdigest()),
                sources=context, selected_test_ids=ids, selected_tests=len(ids),
                execution_test_ids=execution_ids, batches=batches,
                isolation="One fresh -I -B -X utf8 subprocess per module; imports and module globals are shared "
                          "within that module batch. Every exact ID gets a fresh suite and TestResult, "
                          "including independent setUp/tearDown and unittest fixture cleanup.")
    write_json(output / "plan.json", plan)
    results = []
    batch_results = []
    stopped = None
    try:
        for batch_index, batch in enumerate(batches, 1):
            batch_stem = f"batch-{batch_index:04d}"
            request = dict(context=context, output=str(output), entries=batch["entries"])
            command = [sys.executable, "-I", "-B", "-X", "utf8",
                       str(runner_path), "--_worker"]
            print(f'[{batch_index}/{len(batches)}] {batch["module"]} ({len(batch["entries"])} IDs)',
                  flush=True)
            with (output / (batch_stem + ".log")).open("x", encoding="utf-8") as log:
                run = subprocess.run(command, input=json.dumps(request, ensure_ascii=False),
                                     encoding="utf-8", cwd=root, stdout=log, stderr=subprocess.STDOUT)
            items = []
            missing_result = None
            for entry in batch["entries"]:
                item_path = output / f'item-{entry["execution_index"]:04d}.json'
                if not item_path.is_file():
                    missing_result = entry["test_id"]
                    break
                with item_path.open(encoding="utf-8") as stream:
                    item = json.load(stream)
                if (item["test_id"] != entry["test_id"]
                        or item["execution_index"] != entry["execution_index"]):
                    raise ValueError(f"逐项结果身份不匹配: {item_path}")
                # 完整证据只留在逐项JSON；内存仅累计已核验的计数和门禁结果。
                items.append(dict(test_id=item["test_id"], execution_index=item["execution_index"],
                                  testsRun=item["testsRun"],
                                  successful=bool(item_passed(item) and item["successful"])))
                del item
                if not items[-1]["successful"]:
                    break
            results.extend(items)
            batch_successful = (run.returncode == 0 and len(items) == len(batch["entries"])
                                and all(item["successful"] for item in items))
            batch_result = dict(module=batch["module"], command=command, returncode=run.returncode,
                                selected_test_ids=[entry["test_id"] for entry in batch["entries"]],
                                result_test_ids=[item["test_id"] for item in items],
                                missing_result=missing_result, successful=batch_successful,
                                log=batch_stem + ".log")
            batch_results.append(batch_result)
            write_json(output / (batch_stem + ".json"), batch_result)
            if not batch_successful:
                stopped = dict(reason="batch_not_complete_or_not_passed",
                               batch_index=batch_index, module=batch["module"],
                               last_result=items[-1]["test_id"] if items else None,
                               missing_result=missing_result, returncode=run.returncode)
                break
    except BaseException as exc:
        stopped = dict(reason="parent_exception", type=type(exc).__name__, traceback=traceback.format_exc())
    final_sources = check_sources(context)
    if stopped is None and not final_sources["successful"]:
        stopped = dict(reason="source_change_final")
    completed_ids = [item["test_id"] for item in results]
    executed_ids = [item["test_id"] for item in results if item["testsRun"] > 0]
    successful = (stopped is None and completed_ids == execution_ids
                  and len(batch_results) == len(batches)
                  and all(batch["successful"] for batch in batch_results)
                  and all(item["successful"] for item in results)
                  and final_sources["successful"])
    summary = dict(schema=plan["schema"], root=str(root), output=str(output),
                   seconds=time.monotonic() - started, selected_tests=len(ids),
                   selected_test_ids=ids, execution_test_ids=execution_ids,
                   result_test_ids=completed_ids,
                   uncompleted_test_ids=[tid for tid in execution_ids if tid not in completed_ids],
                   executed_test_ids=executed_ids,
                   not_run_test_ids=[tid for tid in execution_ids if tid not in executed_ids],
                   testsRun=sum(item["testsRun"] for item in results),
                   passed_tests=sum(item["successful"] for item in results),
                   successful=successful, goal_complete=False, selection_complete=successful, stopped=stopped,
                   runner=context["runner"], manifest_sha256=context["manifest_sha256"],
                   final_sources=final_sources, batches=batch_results,
                   item_results=[f'item-{item["execution_index"]:04d}.json' for item in results])
    write_json(output / "summary.json", summary)
    print(json.dumps(dict(output=str(output), testsRun=summary["testsRun"],
                          selected_tests=len(ids), successful=successful), ensure_ascii=False), flush=True)
    return 0 if successful else 1


if __name__ == "__main__":
    if sys.argv[1:] == ["--_worker"]:
        raise SystemExit(run_batch(json.load(sys.stdin)))
    raise SystemExit(main())
