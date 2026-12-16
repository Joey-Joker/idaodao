"""核对五门派完整模块证据；失败模块保持失败，不接收其局部通过。"""
import argparse
from collections import Counter
import datetime
import json
from pathlib import Path

from summarize_zhenwu_revalidation_20261126 import (
    exact_ids, read_json, require, sha256, source_check, verify_report,
)


def completed_batches(directory, root, manifest, manifest_hash, inputs):
    summary = read_json(directory / 'summary.json', inputs)
    if summary['successful']:
        result = verify_report(directory / 'summary.json', root, manifest, manifest_hash, inputs)
        return result['verified_test_ids'], []
    plan = read_json(directory / 'plan.json', inputs)
    for value in (plan, summary):
        require(value['schema'] == 'description-module-serial-v1'
                and Path(value['root']).resolve() == root
                and Path(value['output']).resolve() == directory, '运行身份不匹配')
    context = plan['sources']
    require(context['files'] == manifest['files']
            and context['copied_sha256'] == manifest['copied_sha256']
            and context['manifest_sha256'] == summary['manifest_sha256'] == manifest_hash
            and Path(context['root']).resolve() == root, '运行来源不匹配')
    runner = context['runner']
    require(summary['runner'] == runner
            and sha256(Path(runner['path'])) == runner['sha256'], 'runner身份变化')
    inputs.append(dict(path=str(Path(runner['path']).resolve()), sha256=runner['sha256']))
    selected = exact_ids(plan['selected_test_ids'])
    require(summary['selected_test_ids'] == selected
            and plan['selected_tests'] == summary['selected_tests'] == len(selected), '选择清单变化')
    source = plan['ids_source']
    source_ids = read_json(Path(source['path']), inputs)
    require(inputs[-1]['sha256'] == source['sha256'], 'ID来源变化')
    for key in source['key'].split('.'):
        source_ids = source_ids[key]
    require(source_ids == selected, 'ID来源与运行计划不一致')
    expected, flat = {}, []
    for index, tid in enumerate(selected, 1):
        module = '.'.join(tid.split('.')[:-2])
        expected.setdefault(module, []).append(dict(test_id=tid, selected_index=index,
            module=module, module_file=module.replace('.', '/') + '.py'))
    batches = []
    for module, entries in expected.items():
        for entry in entries:
            flat.append(entry)
            entry['execution_index'] = len(flat)
        batches.append(dict(module=module, entries=entries))
    require(plan['batches'] == batches
            and plan['execution_test_ids'] == summary['execution_test_ids']
            == [entry['test_id'] for entry in flat], '执行批次/顺序不一致')
    source_check(summary['final_sources'], manifest['copied_sha256'], manifest_hash, runner['sha256'])
    accepted, rejected = [], []
    require(len(summary['batches']) <= len(batches), '额外批次结果')
    for index, actual in enumerate(summary['batches'], 1):
        require(read_json(directory / f'batch-{index:04d}.json', inputs) == actual, '批次结果变化')
        entries = batches[index - 1]['entries']
        ids = [entry['test_id'] for entry in entries]
        require(actual['module'] == batches[index - 1]['module']
                and actual['selected_test_ids'] == ids, '批次选择身份错误')
        if not actual['successful']:
            rejected.append(dict(module=actual['module'], returncode=actual['returncode'],
                                 result_test_ids=actual['result_test_ids']))
            continue
        require(type(actual['returncode']) is int and actual['returncode'] == 0
                and actual['result_test_ids'] == ids and actual['missing_result'] is None,
                '只接收完整且exit0的批次')
        for entry in entries:
            item = read_json(directory / f"item-{entry['execution_index']:04d}.json", inputs)
            require(all(item[key] == value for key, value in entry.items())
                    and item['loaded_count'] == item['testsRun'] == 1
                    and item['loaded_test_id'] == entry['test_id']
                    and item['status'] == 'passed' and item['successful'] is True
                    and item['unittest_successful'] is True and item['exception'] is None
                    and all(item[key] == [] for key in ('loader_errors', 'failures', 'errors',
                        'skipped', 'expected_failures', 'unexpected_successes')), '逐项结果未通过')
            for phase in ('source_before', 'source_after'):
                source_check(item[phase], manifest['copied_sha256'], manifest_hash, runner['sha256'])
            accepted.append(entry['test_id'])
    return accepted, rejected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference-root', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--run', type=Path, action='append', required=True)
    parser.add_argument('--allow-fixture-change', action='append', default=[])
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    inputs, roots, runs, verified = [], {}, [], []
    reference = args.reference_root.resolve(strict=True)
    allowed = set(args.allow_fixture_change)
    require(all(name.startswith('static/skill_semantics/test_') and name.endswith('.py')
                and '..' not in Path(name).parts for name in allowed),
            '只允许明确的专项测试夹具差异，不能豁免生产来源')

    def snapshot(root):
        if root not in roots:
            manifest = read_json(root / 'validation_snapshot_manifest.json', inputs)
            manifest_hash = inputs[-1]['sha256']
            require(manifest['schema'] == 'description-validation-source-snapshot-v1'
                    and manifest['fixture_only'] is True and manifest['source_copy_stable'] is True
                    and manifest['changed_during_copy'] == []
                    and Path(manifest['snapshot_root']).resolve() == root, '快照来源不稳定')
            files = manifest['files']
            require(len(files) == len(set(files))
                    and set(files) == set(manifest['copied_sha256']), '快照来源缺失/重复')
            for name in files:
                relative = Path(name)
                require(not relative.anchor and '..' not in relative.parts, '来源路径越界')
                (root / relative).resolve().relative_to(root)
            require({name: sha256(root / name) for name in files}
                    == manifest['copied_sha256'], '快照已发生变化')
            roots[root] = (manifest, manifest_hash)
        return roots[root]

    ref, _ = snapshot(reference)
    planned = exact_ids(read_json(args.plan, inputs)['test_ids'])
    directories = [path.resolve(strict=True) for path in args.run]
    require(len(directories) == len(set(directories)), '重复运行目录')
    for directory in directories:
        root = directory.parents[2]
        directory.relative_to(root / 'static/skill_semantics')
        manifest, manifest_hash = snapshot(root)
        missing_production = [name for name in set(ref['files']) - set(manifest['files'])
                              if not name.startswith('static/skill_semantics/')]
        require(not missing_production, f'旧运行缺少当前生产输入: {missing_production}')
        common = set(ref['files']) & set(manifest['files'])
        differences = sorted(name for name in common
            if ref['copied_sha256'][name] != manifest['copied_sha256'][name])
        require(set(differences) <= allowed, f'存在未允许的来源差异: {differences}')
        ids, rejected = completed_batches(directory, root, manifest, manifest_hash, inputs)
        require(not any(tid.rsplit('.', 2)[0].replace('.', '/') + '.py' in differences
                        for tid in ids), '不接受测试模块已修改的旧批次')
        verified.extend(ids)
        runs.append(dict(path=str(directory), snapshot_root=str(root), manifest_sha256=manifest_hash,
            verified_test_ids=ids, verified_count=len(ids), rejected_batches=rejected,
            allowed_fixture_differences=differences))
    counts = Counter(verified)
    missing = sorted(set(planned) - counts.keys())
    unexpected = sorted(counts.keys() - set(planned))
    duplicates = sorted(tid for tid, count in counts.items() if count != 1)
    for root, (manifest, _) in roots.items():
        require({name: sha256(root / name) for name in manifest['files']}
                == manifest['copied_sha256'], '汇总时快照发生变化')
    require(all(sha256(Path(row['path'])) == row['sha256'] for row in inputs), '证据输入读取时变化')
    successful = not missing and not unexpected and not duplicates
    result = dict(schema='five-school-targeted-validation-evidence-v1',
        created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        reference_root=str(reference), scope='frozen_targeted_selection_only',
        current_workspace_full_validation=False, live_validated=False, goal_complete=False,
        behavior_tests_executed_by_summarizer=0, planned_test_ids=planned,
        planned_tests=len(planned), verified_testsRun=len(verified), runs=runs,
        missing_test_ids=missing, unexpected_test_ids=unexpected, duplicate_test_ids=duplicates,
        selection_complete=successful, successful=successful, input_evidence=inputs)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps(dict(output=str(args.output.resolve()), successful=successful,
        verified=len(verified), missing=len(missing), duplicates=len(duplicates)), ensure_ascii=False))
    return 0 if successful else 1


if __name__ == '__main__':
    raise SystemExit(main())
