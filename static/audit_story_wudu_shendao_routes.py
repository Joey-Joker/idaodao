"""定向核对五毒、神刀九华返门到杭州合流的原父子任务；只读原表。"""
from datetime import datetime
import hashlib
import json
import mmap
from pathlib import Path
import re

from static.audit_story_career_modern_bridge import (
    CHILD, FORWARD, GROUP, HEADER, REQUEST_HEADER, ROW, TAG_END, attrs,
)


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent / 'server_build/out/tablebin_decomp.bin'
OUTPUT = ROOT / 'static/story_wudu_shendao_route_source_audit.json'
GROUP_SEEDS = {1: 10, 1241: 36001, 1242: 36011, 1243: 36019,
               1361: 39601, 1362: 39611, 1363: 39621, 361: 5414}
CAREERS = {5: ('五毒', 'WUDU', 23, (1241, 1242, 1243), 5419),
           8: ('神刀', 'SHENDAO', 24, (1361, 1362, 1363), 5470)}
VALUES = re.compile(rb"""\bv=["']([0-9]+)["']""")
INDICES = re.compile(rb"""<vecRequestIndex v=["']([0-9]+)["']""")
EXCLUSIVE = ('story_wudu.py', 'story_wudu_finale.py', 'story_shendao.py',
             'story_shendao_blade_yard.py', 'story_shendao_cottage.py',
             'story_shendao_departure.py', 'story_shendao_fengyu.py',
             'story_shendao_xunying.py')


def read_group(mapped, seed):
    anchor = mapped.find(f'<mQuests dwQuestID="{seed}"'.encode())
    if anchor < 0:
        raise LookupError(f'原表缺少精确任务表头 {seed}')
    start = mapped.rfind(b'<NewObj ', 0, anchor)
    closing = mapped.find(b'</NewObj>', anchor)
    if start < 0 or closing < 0:
        raise ValueError(f'原任务 {seed} 的对象边界未闭合')
    end = closing + len(b'</NewObj>')
    raw = mapped[start:end]
    group = attrs(GROUP.search(raw)[0])
    rows = {}
    for match in ROW.finditer(raw):
        row = match[0]
        header = attrs(HEADER.match(row)[0])
        qid = int(header['dwQuestID'])
        children = []
        for child in CHILD.finditer(row):
            fields = attrs(re.match(rb'<vecQiaoduan\s+' + TAG_END, child[0])[0])
            children.append(dict(quest=int(fields['nID']), attributes=fields,
                request_indices=[int(v[1]) for v in INDICES.finditer(child[0])],
                offset=start + match.start() + child.start(),
                end_offset=start + match.start() + child.end(),
                sha256=hashlib.sha256(child[0]).hexdigest()))
        rows[qid] = dict(quest=qid, name=header['szStepName'], attributes=header,
            group_id=int(group['dwQuestGroupId']),
            offset=start + match.start(), end_offset=start + match.end(),
            sha256=hashlib.sha256(row).hexdigest(),
            prerequisites=[dict(field=f[1].decode(), quest=int(v[1]))
                for f in FORWARD.finditer(row) for v in VALUES.finditer(f[2]) if int(v[1])],
            requests=[dict(attributes=attrs(r[0]), offset=start + match.start() + r.start(),
                           end_offset=start + match.start() + r.end())
                      for r in REQUEST_HEADER.finditer(row)], children=children)
    return dict(offset=start, end_offset=end, attributes=group,
                sha256=hashlib.sha256(raw).hexdigest(), parents=list(rows)), rows


def parent_chain(rows, parents, entry):
    remaining = set(parents)
    chain = [10, entry]
    while remaining:
        following = [qid for qid in remaining if rows[qid]['prerequisites'] ==
                     [dict(field='dwForwardQuestsIdArray', quest=chain[-1])]]
        if len(following) != 1:
            raise ValueError(f'原父任务 {chain[-1]} 之后不能唯一接续：{following}')
        chain.extend(following)
        remaining.remove(following[0])
    return chain


def build_audit():
    source_stat = SOURCE.stat()
    groups, rows = {}, {}
    with SOURCE.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
        for group_id, seed in GROUP_SEEDS.items():
            group, entries = read_group(mapped, seed)
            if int(group['attributes']['dwQuestGroupId']) != group_id:
                raise ValueError(f'原任务 {seed} 不属于预期章节 {group_id}')
            groups[str(group_id)] = group
            rows.update(entries)

    import story_opening as main
    from story_places import BY_QUEST

    careers, findings = {}, []
    selected = {10, 23, 24, 5414, 5415, 5419, 5470, 5402}
    for career, (name, enum, entry, chapters, reunion) in CAREERS.items():
        parents = {qid for chapter in chapters for qid in groups[str(chapter)]['parents']}
        selected.update(parents)
        order = [*parent_chain(rows, parents, entry), 5414, 5415, reunion, 5402]
        expanded = [stage for parent in order
                    for stage in (*[c['quest'] for c in rows[parent]['children']], parent)]
        path = main.SCHOOL_PATHS[career]
        runtime = list(path[path.index(10):path.index(5402) + 1])
        mismatches, target_mismatches, bindings = [], [], []
        for parent in order[1:]:
            source = rows[parent]
            children = [c['quest'] for c in source['children']]
            actual_children = list(main.STAGES.get(parent, ()))
            if actual_children != children:
                mismatches.append(dict(parent=parent, name=source['name'],
                    original_children=children, runtime_children=actual_children,
                    original_request_order=[c['request_indices'] for c in source['children']],
                    runtime_parent_targets=main.SCHOOL_TARGETS[parent]))
            requests = {int(r['attributes']['requestIndex']): r['attributes']
                        for r in source['requests']}
            segments = [(c['quest'], c['request_indices']) for c in source['children']]
            segments.append((parent, [] if children else list(requests)))
            for stage, indices in segments:
                expected = [(i, requests[i]['enumGoal'], int(requests[i]['dwGoalParam1']),
                             int(requests[i]['nGoalParam2'])) for i in indices]
                actual = main.SCHOOL_TARGETS.get(stage)
                projected = ([(t['index'], t['kind'], t['target'], t['second']) for t in actual]
                             if actual is not None else None)
                if projected != expected:
                    target_mismatches.append(dict(stage=stage, parent=parent,
                        source_targets=expected, runtime_targets=projected))
            if parent in parents:
                for request in requests.values():
                    if request['enumGoal'] == 'QRT_COMPLETE_EVENT':
                        scene, spec = BY_QUEST[parent]
                        bindings.append(dict(parent=parent, source_event=int(request['dwGoalParam1']),
                                             runtime_event=spec.event, scene=scene))
        missing = [qid for qid in expanded if qid not in runtime]
        careers[str(career)] = dict(name=name, enum=enum, entry=entry, chapters=list(chapters),
            reunion=reunion, school_parent_count=len(parents),
            school_child_count=sum(len(rows[q]['children']) for q in parents),
            source_parent_order=order, source_expanded_order=expanded,
            runtime_parent_order=[qid for qid in runtime if qid in order],
            runtime_expanded_order=runtime, missing_stages=missing,
            unexpected_stages=[qid for qid in runtime if qid not in expanded],
            parent_order_matches_source=[qid for qid in runtime if qid in order] == order,
            expanded_order_matches_source=runtime == expanded,
            child_order_mismatches=mismatches, target_mismatches=target_mismatches,
            event_bindings=bindings)
        if mismatches:
            findings.append(dict(owner='parent', career=career,
                files=['static/story_school_openings.json', 'story_opening.py:SCHOOL_PATHS'],
                issue='原父任务的子桥段未展入共享路由，目标被合并在父任务；不符合原子段顺序。',
                parents=[r['parent'] for r in mismatches], missing_stages=missing))

    return dict(schema='wudu-shendao-route-source-audit-v1',
        audited_at=datetime.now().astimezone().isoformat(), workspace=str(ROOT),
        scope='九华10交付后，两职业全部三回父/子任务、5414公共入口、5419/5470门派接洽及5402再次合流；静态原资源核对。',
        evidence_boundary='未执行游戏或战斗；不将静态路由核对计为fresh连续回放；10200既有证据缺口不变。',
        source=dict(table=str(SOURCE), size_bytes=source_stat.st_size,
            mtime_ns=source_stat.st_mtime_ns,
            offset_convention='零基原始字节偏移；end_offset为开区间；保留原UTF8/CRLF。',
            groups=groups, quests={str(q): rows[q] for q in sorted(selected)}),
        careers=careers, shared_findings=findings, exclusive_production_findings=[],
        runtime_sha256={name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                        for name in (*EXCLUSIVE, 'story_opening.py',
                                     'static/story_school_openings.json', 'static/story_hangzhou.json')},
        written_runtime_modules=[], verification=None)


if __name__ == '__main__':
    audit = build_audit()
    OUTPUT.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + chr(10), encoding='utf8')
    print(json.dumps({c: dict(parents=v['school_parent_count'], children=v['school_child_count'],
        missing=v['missing_stages'], parent_order_matches=v['parent_order_matches_source'])
        for c, v in audit['careers'].items()}, ensure_ascii=False, indent=2))
