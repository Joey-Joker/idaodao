"""只读核对移花九华返门到杭州合流的原父子顺序，不运行角色或战斗。"""
from datetime import datetime
import hashlib
import json
import mmap
from pathlib import Path

from static.audit_story_wudu_shendao_routes import parent_chain, read_group


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent / 'server_build/out/tablebin_decomp.bin'
OUTPUT = ROOT / 'static/story_yihua_route_source_audit.json'
GROUP_SEEDS = {1: 10, 1501: 35001, 1502: 35011, 1503: 35021, 361: 5414}
RUNTIME_FILES = ('story_opening.py', 'story_yihua.py',
                 'static/story_school_openings.json', 'static/story_hangzhou.json')


def build_audit():
    groups, rows = {}, {}
    with SOURCE.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
        for group_id, seed in GROUP_SEEDS.items():
            group, entries = read_group(mapped, seed)
            if int(group['attributes']['dwQuestGroupId']) != group_id:
                raise ValueError(f'原任务{seed}不属于预期章节{group_id}')
            groups[str(group_id)] = group
            rows.update(entries)

    import story_opening as main

    school_parents = {qid for chapter in (1501, 1502, 1503)
                      for qid in groups[str(chapter)]['parents']}
    order = [*parent_chain(rows, school_parents, 25), 5414, 5415, 5471, 5402]
    expanded = [stage for parent in order
                for stage in (*[c['quest'] for c in rows[parent]['children']], parent)]
    path = main.SCHOOL_PATHS[9]
    actual_path = list(path[path.index(10):path.index(5402) + 1])
    child_mismatches, target_mismatches, bindings, non_natural = [], [], [], []
    for parent in order[1:]:
        source = rows[parent]
        children = source['children']
        expected_children = [c['quest'] for c in children]
        actual_children = list(main.STAGES.get(parent, ()))
        if actual_children != expected_children:
            child_mismatches.append(dict(parent=parent, source=expected_children, runtime=actual_children))
        requests = {int(r['attributes']['requestIndex']): r['attributes'] for r in source['requests']}
        flattened = [i for child in children for i in child['request_indices']]
        if flattened != sorted(flattened):
            non_natural.append(dict(parent=parent, children=expected_children, request_indices=flattened))
        segments = [(c['quest'], c['request_indices']) for c in children]
        segments.append((parent, [] if children else list(requests)))
        for stage, indices in segments:
            expected = [(i, requests[i]['enumGoal'], int(requests[i]['dwGoalParam1']),
                         int(requests[i]['nGoalParam2'])) for i in indices]
            runtime = main.SCHOOL_TARGETS.get(stage)
            actual = ([(t['index'], t['kind'], t['target'], t['second']) for t in runtime]
                      if runtime is not None else None)
            matches = actual == expected
            binding = dict(parent=parent, stage=stage, request_indices=indices,
                           source_targets=expected, runtime_targets=actual, matches=matches)
            bindings.append(binding)
            if not matches:
                target_mismatches.append(binding)
    missing = [qid for qid in expanded if qid not in actual_path]
    unexpected = [qid for qid in actual_path if qid not in expanded]
    matches = actual_path == expanded and not child_mismatches and not target_mismatches
    findings = [] if matches else [dict(owner='parent',
        files=['story_opening.py:SCHOOL_PATHS', 'static/story_school_openings.json'],
        missing_stages=missing, unexpected_stages=unexpected,
        child_mismatches=child_mismatches, target_mismatches=target_mismatches)]
    source_stat = SOURCE.stat()
    return dict(schema='yihua-route-source-audit-v1',
        audited_at=datetime.now().astimezone().isoformat(), workspace=str(ROOT),
        scope='九华10→25→移花三回全部父子任务→5414→5415→5471→5402（含5661/5662）。',
        evidence_boundary='仅静态原表与当前路由核对；不代表fresh动态可达，10200完成证据缺口保持。',
        source=dict(table=str(SOURCE), size_bytes=source_stat.st_size,
                    mtime_ns=source_stat.st_mtime_ns,
                    offset_convention='零基原始字节偏移；end_offset为开区间。',
                    groups=groups, quests={str(q): rows[q] for q in order}),
        route=dict(career=9, school_parent_count=len(school_parents),
                   school_child_count=sum(len(rows[q]['children']) for q in school_parents),
                   source_parent_order=order, source_expanded_order=expanded,
                   runtime_expanded_order=actual_path, expanded_order_matches_source=actual_path == expanded,
                   child_order_mismatches=child_mismatches, target_mismatches=target_mismatches,
                   missing_stages=missing, unexpected_stages=unexpected,
                   non_natural_request_order=non_natural, target_bindings=bindings,
                   complete_source_match=matches),
        shared_findings=findings, written_runtime_modules=[],
        runtime_sha256={name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                        for name in RUNTIME_FILES}, verification=None)


if __name__ == '__main__':
    audit = build_audit()
    OUTPUT.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + chr(10), encoding='utf8')
    print(json.dumps({key: audit['route'][key] for key in (
        'school_parent_count', 'school_child_count', 'complete_source_match',
        'missing_stages', 'unexpected_stages', 'non_natural_request_order')}, ensure_ascii=False))
