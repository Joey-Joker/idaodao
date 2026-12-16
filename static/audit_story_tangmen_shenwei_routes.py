"""只读核对唐门、神威原表路线；仅 --write 时生成本专项审计 JSON。"""
import argparse
from datetime import datetime
import hashlib
import json
import mmap
from pathlib import Path

from static.audit_story_career_modern_bridge import OriginalQuests, HEADER, attrs


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent / 'server_build/out/tablebin_decomp.bin'
OUTPUT = ROOT / 'static/story_tangmen_shenwei_route_source_audit.json'
# 本轮从原始 mQuests 表头定位；不是由 SCHOOL_PATHS 反推的期望序列。
ANCHORS = {10: 183349, 27001: 1420919517, 27055: 1421031226,
           27120: 1421156158, 1901: 2328253259, 1909: 1666593674,
           1942: 1666842026, 5414: 1663895792}
ROUTES = {
    4: dict(name='唐门', enum='TANGMEN', entry=14, groups=(901, 902, 903),
            departure=27160, reunion=5413),
    2: dict(name='神威', enum='BADAO', entry=12, groups=(71, 72, 73),
            departure=1929, reunion=5412),
}
INPUTS = ('story_opening.py', 'story_tangmen.py', 'story_shenwei.py',
          'static/story_school_openings.json', 'static/story_hangzhou.json',
          'static/story_tangmen_shenwei_fresh_chain_audit.json',
          'static/test_story_school_tangmen_shenwei.py')
QUEST_FIELDS = ('dwQuestID', 'szStepName', 'nStep', 'dwGroupID', 'enCareer',
                'nLevel', 'nMinLevel', 'otherCondition', 'bAutoAccept',
                'bAutoCommit', 'acceptEvent', 'finishEvent', 'commitEvent')
GROUP_FIELDS = ('dwQuestGroupId', 'dwQuestGroupIDName', 'szQuestGroupName',
                'enumGroupType', 'enumGroupStoryType')


def read_source():
    before = SOURCE.stat()
    with SOURCE.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
        original = OriginalQuests(mapped, {'source_evidence': {'quests':
            {str(q): dict(offset=offset) for q, offset in ANCHORS.items()}}})
        for qid, offset in ANCHORS.items():
            assert int(attrs(HEADER.match(mapped, offset)[0])['dwQuestID']) == qid
            original.quest(qid)
        groups = {gid for route in ROUTES.values() for gid in route['groups']}
        selected = {qid: row for qid, row in original.rows.items()
                    if row['group_id'] in groups or qid in (10, 12, 14, 5414, 5415, 5412, 5413, 5402)}
        quests = {}
        for qid, row in selected.items():
            quests[str(qid)] = {k: row[k] for k in
                ('quest', 'name', 'group_id', 'group_name', 'offset', 'end_offset', 'sha256', 'prerequisites')}
            quests[str(qid)]['attributes'] = {k: row['attributes'][k] for k in QUEST_FIELDS}
            quests[str(qid)]['children'] = [{k: child[k] for k in
                ('quest', 'attributes', 'request_indices', 'offset', 'end_offset', 'sha256')}
                for child in row['children']]
            quests[str(qid)]['requests'] = [dict(attributes=request['attributes'], arrays=request['arrays'],
                offset=request['offset'], end_offset=request['end_offset'],
                sha256=hashlib.sha256(mapped[request['offset']:request['end_offset']]).hexdigest())
                for request in row['requests']]
        evidence_groups = {}
        for gid, row in original.groups.items():
            evidence_groups[str(gid)] = {k: row[k] for k in
                ('offset', 'end_offset', 'sha256', 'header_offset', 'header_end_offset', 'header_sha256')}
            evidence_groups[str(gid)]['attributes'] = {k: row['attributes'][k] for k in GROUP_FIELDS}
    after = SOURCE.stat()
    assert (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns)
    return dict(table=str(SOURCE), size=before.st_size, mtime_ns=before.st_mtime_ns,
                offset_convention='zero-based raw bytes; exclusive end_offset',
                groups=evidence_groups, quests=quests)


def source_parent_order(source, career):
    route = ROUTES[career]
    candidates = {int(q): row for q, row in source['quests'].items()
                  if row['group_id'] in route['groups']}
    order = [10, route['entry']]
    while order[-1] != route['departure']:
        following = [q for q, row in candidates.items() if
            dict(field='dwForwardQuestsIdArray', quest=order[-1]) in row['prerequisites']]
        assert len(following) == 1, (career, order[-1], following)
        assert following[0] not in order
        order.append(following[0])
    assert set(order[2:]) == set(candidates), (career, 'unreachable original parent')
    return order + [5414, 5415, route['reunion'], 5402]


def expand(source, parents):
    return [stage for parent in parents
            for stage in (*[c['quest'] for c in source['quests'][str(parent)]['children']], parent)]


def original_targets(row, indices):
    return sorted([int(a['requestIndex']), a['enumGoal'], int(a['dwGoalParam1']), int(a['nGoalParam2'])]
                  for request in row['requests'] for a in (request['attributes'],)
                  if int(a['requestIndex']) in indices)


def runtime_targets(targets):
    return sorted([t['index'], t['kind'], t['target'], t['second']] for t in targets)


def compare_route(source, career, main):
    parents = source_parent_order(source, career)
    expected = expand(source, parents)
    path = main.SCHOOL_PATHS[career]
    actual = list(path[path.index(10):path.index(5402) + 1])
    mappings, child_differences, objective_differences = [], [], []
    for parent in parents[1:]:
        row = source['quests'][str(parent)]
        children = [c['quest'] for c in row['children']]
        actual_children = list(main.STAGES.get(parent, ()))
        if children != actual_children:
            child_differences.append(dict(parent=parent, source_children=children,
                runtime_children=actual_children, source_offset=row['offset']))
        used = {index for child in row['children'] for index in child['request_indices']}
        all_indices = {int(r['attributes']['requestIndex']) for r in row['requests']}
        assert not (used - all_indices)
        for stage, indices in [*[(c['quest'], c['request_indices']) for c in row['children']],
                               (parent, all_indices - used)]:
            targets = main.SCHOOL_TARGETS.get(stage)
            original = original_targets(row, indices)
            runtime = runtime_targets(targets) if targets is not None else None
            mappings.append(dict(parent=parent, stage=stage, source_request_indices=sorted(indices),
                source_targets=original, runtime_targets=runtime, exact=original == runtime))
        source_all = original_targets(row, all_indices)
        runtime_all = sorted(t for stage in (*actual_children, parent)
                             for t in runtime_targets(main.SCHOOL_TARGETS[stage]))
        if source_all != runtime_all:
            objective_differences.append(dict(parent=parent, source_targets=source_all, runtime_targets=runtime_all))
    return dict(career=career, name=ROUTES[career]['name'], source_parent_order=parents,
        source_expanded_order=expected, runtime_order=actual,
        parent_order_matches=[q for q in actual if q in parents] == parents,
        full_order_matches=expected == actual,
        missing_source_stages=[q for q in expected if q not in actual],
        extra_runtime_stages=[q for q in actual if q not in expected],
        child_differences=child_differences, objective_differences=objective_differences,
        mappings=mappings, counts=dict(parents=len(parents), source_stages=len(expected),
        runtime_stages=len(actual), source_children=len(expected) - len(parents)))


def build_audit():
    inputs = {name: (ROOT / name).read_bytes() for name in INPUTS}
    source = read_source()
    import story_opening as main
    routes = [compare_route(source, career, main) for career in ROUTES]
    parent = source['quests']['27040']
    first_indices = parent['children'][0]['request_indices']
    premature = [dict(index=t['index'], target=t['target'], instance=t['instance'],
                      ready_at_zero=main.objective_ready(27040, 0, t))
                 for t in main.SCHOOL_TARGETS[27040] if t['index'] not in first_indices]
    held, _ = main.rows(dict(quest=27040, bits=0, since=1, receipt=[]), 1, 1)
    findings = []
    for route in routes:
        if route['child_differences']:
            findings.append(dict(id='tangmen-original-child-route', owner='parent/shared story_opening route and catalog',
                career=route['career'], missing_stages=route['missing_source_stages'],
                evidence=route['child_differences'],
                effect='原子桥段未进入 SCHOOL_PATHS/STAGES；接受快照与逐桥段推进无法保持原顺序。'))
    if any(target['ready_at_zero'] for target in premature):
        findings.append(dict(id='tangmen-27040-order', owner='parent/shared story_opening route and catalog',
            source_parent_offset=parent['offset'], source_children=parent['children'],
            accepted_runtime_ids=[row.quest_id for row in held], premature_targets=premature,
            effect='原27041应先与唐翔交谈，再接27042与唐倪交谈；当前父任务索引0在bits=0已可执行。',
            verification='直接调用 rows/objective_ready；未建立角色、未写Store、未模拟原事件成功。'))
    snapshots = [dict(path=str(ROOT / name), sha256=hashlib.sha256(data).hexdigest(), size=len(data))
                 for name, data in inputs.items()]
    drift = [name for name, data in inputs.items() if (ROOT / name).read_bytes() != data]
    assert not drift, drift
    return dict(schema='tangmen-shenwei-route-source-audit-v1',
        generated_at=datetime.now().astimezone().isoformat(), workspace=str(ROOT),
        scope='九华10之后，原唐门901/902/903、神威71/72/73，至杭州首个共用父任务5402（含5661/5662）。',
        method='从原表强制前置唯一后继建父链；按vecQiaoduan原数组顺序展开；按vecRequestIndex核对目标。',
        source=source, routes=routes, shared_route_findings=findings,
        production_patch=[], input_snapshots=snapshots,
        boundaries=['本次仅原资源与生产映射/纯函数核对，未运行长战斗或实机UI。',
                    '27020/1935原QRT_WAIT保持为原目标；本审计没有执行倒计时或释放完成锁。',
                    '10741/10743为此前已核实的并行打坐支线，未将其插入主线SCHOOL_PATHS。',
                    '父级并行修改story_opening.py的dream/master保存事务，本次不写或还原共享文件。'],
        recorded_lookup_corrections=[dict(quest=5661,
            observation='精确mQuests表头查找未命中；随后确认是5402的vecQiaoduan，而非独立父任务。',
            resolution='以5402子桥段原数组展开，不按任务编号或mQuests物理顺序排序。')],
        validation=dict(status='pending', command=
            'E:/Python315/python.exe -B -m unittest static.test_story_tangmen_shenwei_route_sources.TangmenShenweiRouteSourceTests -v'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    evidence = build_audit()
    if args.write:
        if OUTPUT.exists():
            raise FileExistsError(OUTPUT)
        OUTPUT.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + chr(10), 'utf8')
    print(json.dumps(dict(output=str(OUTPUT) if args.write else None,
        routes=[{k: r[k] for k in ('career', 'name', 'counts', 'parent_order_matches',
            'full_order_matches', 'missing_source_stages', 'objective_differences')} for r in evidence['routes']]),
        ensure_ascii=False, indent=2))
