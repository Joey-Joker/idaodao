"""四职业初始剧情原表逐项审计；仅静态资源与AST投影，不导入生产模块。"""
import ast
from collections import Counter
from copy import deepcopy
import hashlib
import json
import mmap
from pathlib import Path
import re
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'static/story_modern_careers_route_source_audit.json'
SOURCE = Path('D:/天涯明月刀/analysis/server_build/out/tablebin_decomp.bin')
CAREERS = {6: ('SHAOLIN', 25093), 10: ('CONGLONG', 25093),
           12: ('CHANGSHENG', 25093), 13: ('WANXIANG', 5402)}
# 已定位的QuestTable内锚点；只解析这十张表，不重新扫描资源包。
ANCHORS = {1:331033, 818:606853145, 819:606951737, 820:607019589,
           900:607077989, 920:607417323, 957:611789389, 986:613152552,
           361:1663895792, 987:613184397}
FORWARD_FIELDS = ('dwForwardQuestsIdArray', 'dwAnyForwardQuestsIdArray',
                  'dwForwardAcceptQuestsIdArray', 'dwForwardUnAcceptQuestsIdArray',
                  'dwForwardAcceptNoCommitQuestsIdArray')
INPUTS = ('story_opening.py', 'story_places.py', 'story_dungeon.py',
          'story_shaolin_doubt.py', 'story_shaolin_abbot.py', 'story_wanxiang_main.py',
          'static/story_school_openings.json', 'static/story_hangzhou.json',
          'static/story_shaolin.json', 'static/story_jiangnan.json',
          'static/story_career_modern_bridge_evidence.json')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def load(relative):
    return json.loads((ROOT / relative).read_text('utf8'))


def link(relative, line):
    return dict(file=(ROOT / relative).as_posix(), line=line,
                markdown=f'[{relative}]({(ROOT / relative).as_posix()}:{line})')


def line_with(relative, text):
    return next(i for i, line in enumerate((ROOT / relative).read_text('utf8').splitlines(), 1)
                if text in line)


def fragments(raw, tag, identity):
    pattern = re.compile(rb'<' + tag + rb' ' + identity + rb'=(?:"[^"]*"|\x27[^\x27]*\x27|[^\x27">])*?>', re.S)
    for match in pattern.finditer(raw):
        end = match.end() if match.group().endswith(b'/>') else raw.index(b'</' + tag + b'>', match.end()) + len(tag) + 3
        yield match.start(), end, raw[match.start():end]


def parse_element(raw):
    return ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))


def span(raw, offset):
    return dict(offset=offset, end_offset=offset + len(raw), sha256=digest(raw))


def original_tables(mapped):
    rows, groups = {}, {}
    for expected, anchor in ANCHORS.items():
        start = mapped.rfind(b'<QuestTable>', 0, anchor + len(b'<QuestTable>'))
        end = mapped.find(b'</QuestTable>', anchor) + len(b'</QuestTable>')
        raw = mapped[start:end]
        group = parse_element(raw).find('./mQuestGroups/mQuestGroups')
        assert int(group.attrib['dwQuestGroupId']) == expected
        ids = []
        for local, _, row_raw in fragments(raw, b'mQuests', b'dwQuestID'):
            row = parse_element(row_raw)
            qid = int(row.attrib['dwQuestID'])
            assert qid not in rows, qid
            requests = []
            for request_start, _, request_raw in fragments(row_raw, b'request', b'requestIndex'):
                request = parse_element(request_raw)
                requests.append(dict(**span(request_raw, start + local + request_start),
                                     attributes=request.attrib))
            children = []
            for child_start, _, child_raw in fragments(row_raw, b'vecQiaoduan', b'nID'):
                child = parse_element(child_raw)
                children.append(dict(quest=int(child.attrib['nID']), name=child.attrib['szName'],
                                     request_indices=[int(v.attrib['v']) for v in child.findall('./vecRequestIndex/vecRequestIndex')],
                                     **span(child_raw, start + local + child_start)))
            rows[qid] = dict(quest=qid, name=row.attrib['szStepName'], group=expected,
                             career=row.attrib['enCareer'], step=int(row.attrib['nStep']),
                             auto_accept=row.attrib['bAutoAccept'], auto_commit=row.attrib['bAutoCommit'],
                             other_condition=row.attrib['otherCondition'],
                             prerequisites={field:[int(x.attrib['v']) for x in row.findall('./' + field + '/' + field)]
                                            for field in FORWARD_FIELDS},
                             skill_rewards=[x.attrib for x in row.findall('./regularItemReward/regularItemReward')
                                            if x.attrib['enumItemType'] == 'QUEST_REWARD_ITEM_SKILL'],
                             requests=requests, children=children, **span(row_raw, start + local))
            ids.append(qid)
        groups[str(expected)] = dict(name=group.attrib['szQuestGroupName'], parents_in_resource_order=ids,
                                     attributes=group.attrib, **span(raw, start))
    return rows, groups


def source_chain(rows, endpoint, career):
    def walk(qid, visiting):
        if qid == 10:
            return [10]
        if qid not in rows or rows[qid]['career'] not in ('ANY_MARTIALART', career):
            return None
        assert qid not in visiting, qid
        pre = rows[qid]['prerequisites']
        required, alternatives = pre[FORWARD_FIELDS[0]], pre[FORWARD_FIELDS[1]]
        assert not any(pre[field] for field in FORWARD_FIELDS[2:]), (qid, pre)
        assert not (required and alternatives), (qid, pre)
        if required:
            assert len(required) == 1, (qid, required)
            candidates = required
        else:
            candidates = alternatives
        paths = [path for previous in candidates
                 if (path := walk(previous, visiting | {qid})) is not None]
        assert len(paths) <= 1, (qid, paths)
        return paths[0] + [qid] if paths else None
    path = walk(endpoint, set())
    assert path is not None, (career, endpoint)
    return path[1:]


def assigned_name(node):
    return node.targets[0].id if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) else None


def runtime_projection():
    source = (ROOT / 'story_opening.py').read_text('utf8')
    tree = ast.parse(source)
    school_loop = next(n for n in tree.body if isinstance(n, ast.For)
                       and any(isinstance(a, ast.Assign) and isinstance(a.targets[0], ast.Subscript)
                               and isinstance(a.targets[0].value, ast.Name)
                               and a.targets[0].value.id == 'SCHOOL_PATHS' for a in n.body))
    projected = deepcopy(school_loop)
    parent_loop = next(n for n in projected.body if isinstance(n, ast.For) and isinstance(n.target, ast.Name) and n.target.id == 'parent')
    stage_loop = next(n for n in parent_loop.body if isinstance(n, ast.For) and isinstance(n.target, ast.Name) and n.target.id == 'stage')
    stage_loop.body = [n for n in stage_loop.body if isinstance(n, ast.Expr)
                       and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute)
                       and isinstance(n.value.func.value, ast.Name)
                       and n.value.func.value.id == 'sequence' and n.value.func.attr == 'append']
    assert len(stage_loop.body) == 1
    parent_loop.body = [n for n in parent_loop.body
                        if assigned_name(n) == 'children' or n is stage_loop
                        or isinstance(n, ast.If) and ast.unparse(n.test) == 'parent in shared_parents']
    projected.body = [n for n in projected.body if assigned_name(n) in ('stages', 'sequence', 'hangzhou', 'shared_parents')
                      or n is parent_loop or isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Subscript)
                      and ast.unparse(n.targets[0].value) == 'SCHOOL_PATHS']
    shared, locations = {}, {}
    for relative in ('static/story_hangzhou.json', 'static/story_shaolin.json', 'static/story_jiangnan.json'):
        table = load(relative)
        shared.update(table)
        locations.update(dict.fromkeys(table, relative))
    jiuhua = next(n for n in tree.body if assigned_name(n) == 'JIUHUA')
    namespace = dict(SCHOOLS={int(k):v for k,v in load('static/story_school_openings.json').items()},
                     SHARED_STAGES=shared, JIUHUA=ast.literal_eval(jiuhua.value), SCHOOL_PATHS={},
                     __builtins__={'tuple':tuple,'str':str})
    # 执行实际循环的路径依赖切片；保留原遍历、共享覆盖、children及append表达式。
    # 移除的仅为GROUPS/战斗/坐标/目标元数据写入，不加载任何生产模块。
    exec(compile(ast.Module(body=[projected], type_ignores=[]), 'story_opening.py:path_projection', 'exec'), namespace)
    projection = dict(method='AST dependency slice of actual SCHOOL_PATHS construction; no production imports',
                      original_loop=link('story_opening.py', school_loop.lineno),
                      projection_code=ast.unparse(projected), projection_sha256=digest(ast.unparse(projected).encode()),
                      path_consumer=link('story_opening.py', line_with('story_opening.py', 'def story_path(')),
                      snapshot_consumer=link('story_opening.py', line_with('story_opening.py', 'def rows(')))
    return namespace['SCHOOLS'], namespace['SCHOOL_PATHS'], locations, projection


def manifest_lines():
    locations = {}
    relative = 'static/story_school_openings.json'
    career, in_stages = None, False
    for number, line in enumerate((ROOT / relative).read_text('utf8').splitlines(), 1):
        if match := re.match(r'^  "(\d+)": \{', line):
            career = int(match[1])
        if line == '    "stages": {':
            in_stages = True
        elif in_stages and line.startswith('    }'):
            in_stages = False
        elif in_stages and (match := re.match(r'^      "(\d+)": \{', line)):
            locations[career, int(match[1])] = link(relative, number)
    for relative in ('static/story_hangzhou.json', 'static/story_shaolin.json', 'static/story_jiangnan.json'):
        for number, line in enumerate((ROOT / relative).read_text('utf8').splitlines(), 1):
            if match := re.match(r'^  "(\d+)": \{', line):
                locations[relative, int(match[1])] = link(relative, number)
    return locations


def scene_inventory():
    tree = ast.parse((ROOT / 'story_places.py').read_text('utf8'))
    bindings = {assigned_name(n):n.value for n in tree.body if assigned_name(n)}
    for name in ('Scene', 'Tour', 'SchoolEvent'):
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name)
        assert [n.target.id for n in cls.body if isinstance(n, ast.AnnAssign)][:3] == ['quest','plane','event']
    def resolve(node):
        if isinstance(node, ast.Name):
            return resolve(bindings[node.id])
        if isinstance(node, ast.Call):
            assert isinstance(node.func, ast.Name) and node.func.id in ('Scene','Tour','SchoolEvent')
            # 不在本轮范围的表达式保留原AST文本；目标17个事件的三字段均须是整数常量。
            qid, plane, event = (x.value if isinstance(x, ast.Constant) else ast.unparse(x) for x in node.args[:3])
            return dict(quest=qid, plane=plane, event=event, definition=link('story_places.py', node.lineno))
        assert isinstance(node, ast.Dict), ast.dump(node)
        result = {}
        for key, value in zip(node.keys, node.values, strict=True):
            if key is None:
                result.update(resolve(value))
            else:
                map_id = key.value if isinstance(key, ast.Constant) else ast.unparse(key)
                result[map_id] = dict(resolve(value), map=map_id, registration=link('story_places.py', value.lineno))
        return result
    return list(resolve(bindings['SCENES']).values())


def compare_sequence(expected, actual):
    missing = list((Counter(expected) - Counter(actual)).elements())
    extra = list((Counter(actual) - Counter(expected)).elements())
    return dict(missing=missing, extra=extra,
                common_order_matches=[x for x in expected if x in actual] == [x for x in actual if x in expected])


def signature(target, original=False):
    if original:
        return target['enumGoal'], int(target['dwGoalParam1']), int(target['nGoalParam2'])
    return target['kind'], target['target'], target['second']


def compare_parent(qid, original, school, shared_locations, lines, window, career):
    current = school['stages'][str(qid)]
    shared_ids = (*school.get('hangzhou', ()), *school.get('jiangnan', ()), *school.get('shaolin', ()))
    manifest_key = shared_locations[str(qid)] if qid in shared_ids else career
    def runtime_link(stage):
        return lines[manifest_key, stage]
    target_rows = [dict(stage=stage, target=t, definition=runtime_link(stage))
                   for stage in (*current['children'], qid)
                   for t in school['stages'][str(stage)]['targets']]
    unused = list(original['requests'])
    carriers, extra_targets = [], []
    for actual in target_rows:
        matched = next((r for r in unused if signature(r['attributes'], True) == signature(actual['target'])), None)
        if matched is None:
            extra_targets.append(actual)
            continue
        unused.remove(matched)
        carriers.append(dict(original_index=int(matched['attributes']['requestIndex']),
                             runtime_stage=actual['stage'], runtime_index=actual['target']['index'],
                             after=actual['target'].get('after', []), definition=actual['definition']))
    child_ids = [c['quest'] for c in original['children']]
    absent = [c for c in child_ids if c not in window]
    compressed = bool(absent) and not current['children']
    order = [c['original_index'] for c in carriers]
    expected_order = [index for child in original['children'] for index in child['request_indices']]
    # 空vecRequestIndex保留为原表事实；不臆造其隐含规则。
    explicit_order = [i for i in order if i in expected_order]
    checks = dict(missing_original_requests=[int(r['attributes']['requestIndex']) for r in unused],
                  extra_runtime_targets=extra_targets,
                  explicit_child_request_order_matches=explicit_order == expected_order,
                  original_request_field_order=[int(r['attributes']['requestIndex']) for r in original['requests']],
                  runtime_original_request_order=order,
                  original_requests_without_explicit_child_assignment=[int(r['attributes']['requestIndex'])
                      for r in original['requests'] if int(r['attributes']['requestIndex']) not in expected_order])
    return dict(quest=qid, name=original['name'], original_reference=str(qid),
                original_children=child_ids, runtime_children=current['children'],
                missing_independent_children=absent,
                child_representation='folded_into_parent_targets' if compressed else 'independent_stages' if child_ids else 'parent_only',
                runtime_definition=runtime_link(qid), runtime_path_index=window.index(qid),
                target_carriers=carriers, objective_comparison=checks)


def build_audit():
    with SOURCE.open('rb') as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
        rows, groups = original_tables(mapped)
        old = load('static/story_career_modern_bridge_evidence.json')
        reused = {}
        for qid in (25091, 25109, 25111, 25112, 25093):
            record = old['source_evidence']['quests'][str(qid)]
            assert digest(mapped[record['offset']:record['end_offset']]) == record['sha256'] == rows[qid]['sha256']
            reused[str(qid)] = {k:record[k] for k in ('offset','end_offset','sha256')}
    schools, paths, shared_locations, projection = runtime_projection()
    lines, scenes = manifest_lines(), scene_inventory()
    careers, selected = {}, {10, 2622, 3490, 3491, 3492, 3493, 25112}
    for career, (enum, endpoint) in CAREERS.items():
        parents = source_chain(rows, endpoint, enum)
        path = paths[career]
        window = list(path[path.index(10) + 1:path.index(endpoint) + 1])
        expected = [stage for parent in parents for stage in (*[c['quest'] for c in rows[parent]['children']], parent)]
        current_parents = [q for q in window if q in rows]
        comparisons = [compare_parent(q, rows[q], schools[career], shared_locations, lines, window, career) for q in parents]
        event_links = []
        for comparison in comparisons:
            original = rows[comparison['quest']]
            for request in original['requests']:
                attributes = request['attributes']
                if attributes['enumGoal'] != 'QRT_COMPLETE_EVENT':
                    continue
                index, event = int(attributes['requestIndex']), int(attributes['dwGoalParam1'])
                carrier = [c for c in comparison['target_carriers'] if c['original_index'] == index]
                matches = [s for s in scenes if carrier and s['event'] == event and s['quest'] == carrier[0]['runtime_stage']]
                event_links.append(dict(parent=comparison['quest'], original_request_index=index, event=event,
                                        request_evidence={k:request[k] for k in ('offset','end_offset','sha256')},
                                        runtime_carriers=carrier, scenes=matches,
                                        status='matched_source_event_to_runtime_stage' if len(matches) == 1 else 'mismatch'))
        gates = []
        for parent in parents:
            pre = rows[parent]['prerequisites']
            if pre[FORWARD_FIELDS[1]]:
                index = parents.index(parent)
                chosen = parents[index - 1]
                gates.append(dict(quest=parent, field=FORWARD_FIELDS[1], alternatives=pre[FORWARD_FIELDS[1]], selected=chosen,
                                  selected_in_original_alternatives=chosen in pre[FORWARD_FIELDS[1]]))
                selected.update(q for q in pre[FORWARD_FIELDS[1]] if q in rows)
        careers[str(career)] = dict(career_enum=enum, handoff_after=10, first_merge=5414 if career == 13 else 25093,
            audited_through=endpoint,
            scope_note='含5414首次合流后5415→5472→5402的原职业选择尾段' if career == 13 else '至25093首次公共合流（含合流任务）',
            source_parent_order=parents, runtime_parent_order=current_parents,
            parent_comparison=compare_sequence(parents, current_parents),
            source_flattened_order=expected, runtime_path_window=window,
            stage_comparison=compare_sequence(expected, window), parents=comparisons,
            any_completed_gates=gates, event_scene_links=event_links,
            counts=dict(parents=len(parents), source_children=sum(len(rows[q]['children']) for q in parents),
                        runtime_independent_children=sum(len(c['runtime_children']) for c in comparisons),
                        folded_child_ids=sum(len(c['missing_independent_children']) for c in comparisons),
                        source_event_goals=len(event_links)))
        selected.update(parents)
    folded = [p for route in careers.values() for p in route['parents'] if p['child_representation'] == 'folded_into_parent_targets']
    folded_notes = []
    for parent in folded:
        qid = parent['quest']
        references = [link('story_opening.py', line_with('story_opening.py', 'def school_poll(')),
                      link('story_opening.py', line_with('story_opening.py', 'def objective_ready('))]
        if qid in (25082,25084):
            references.append(link('story_opening.py', line_with('story_opening.py', 'def school_counts(')))
            relative = 'story_shaolin_doubt.py' if qid == 25082 else 'story_shaolin_abbot.py'
            class_name = 'ShaolinDoubt' if qid == 25082 else 'AbbotReturns'
            references.append(link(relative, line_with(relative, 'class ' + class_name)))
            references.append(link('story_dungeon.py', line_with('story_dungeon.py', 'self.school_event = event = ' + class_name)))
        folded_notes.append(dict(parent=qid, child_ids=parent['missing_independent_children'],
                                 objectives_retained=not parent['objective_comparison']['missing_original_requests']
                                     and not parent['objective_comparison']['extra_runtime_targets'],
                                 after_dependencies=[dict(index=c['runtime_index'], after=c['after']) for c in parent['target_carriers']],
                                 runtime_links=references,
                                 conclusion='原子桥段ID未作为独立SCHOOL_PATHS阶段；原目标仍由父任务承载。此处未验证桥段独立接取/提交协议等价，也不据此声称事件成功。'))
    hidden = rows[2622]
    snapshots = {relative:dict(size_bytes=(ROOT / relative).stat().st_size,
                              sha256=digest((ROOT / relative).read_bytes())) for relative in INPUTS}
    return dict(schema_version=1, workspace=ROOT.as_posix(),
        scope=dict(careers=list(CAREERS), boundary='九华10完成后的返门任务至原公共合流；万象另核职业选择尾段',
                   source_only=True, production_files_written=[], shared_progress_written=False),
        source=dict(path=SOURCE.as_posix(), size_bytes=SOURCE.stat().st_size,
                    hash_scope='逐表/逐父行/逐子片段/逐目标原始字节SHA256；未计算2.5GB整体哈希',
                    range_end_semantics='exclusive byte offset',
                    groups=groups, total_selected_table_bytes=sum(g['end_offset']-g['offset'] for g in groups.values())),
        reused_evidence=dict(file=(ROOT / 'static/story_career_modern_bridge_evidence.json').as_posix(),
                             revalidated_original_rows=reused,
                             note='只复用并重新验哈希的原表证据；未沿用旧runtime_status。现有通用career测试不替代本次原路线比较。'),
        runtime_projection=projection, input_snapshots=snapshots,
        prerequisite_semantics=dict(zip(FORWARD_FIELDS, ('all completed', 'any completed', 'accepted', 'not accepted', 'accepted and not committed'), strict=True)),
        quests={str(q):rows[q] for q in sorted(selected)}, careers=careers,
        findings=dict(
            missing_required_parents={c:r['parent_comparison']['missing'] for c,r in careers.items()},
            parent_order_mismatches=[c for c,r in careers.items() if not r['parent_comparison']['common_order_matches']],
            independent_child_identity_differences=folded_notes,
            source_objective_gaps=[dict(career=c,parent=p['quest'],comparison=p['objective_comparison'])
                for c,r in careers.items() for p in r['parents'] if p['objective_comparison']['missing_original_requests']
                or p['objective_comparison']['extra_runtime_targets'] or not p['objective_comparison']['explicit_child_request_order_matches']],
            scene_event_mismatches=[dict(career=c,link=e) for c,r in careers.items() for e in r['event_scene_links'] if e['status']=='mismatch'],
            conditional_parallel_task=dict(quest=2622, source_reference='2622',
                prerequisite=hidden['prerequisites'], other_condition=hidden['other_condition'],
                auto_accept=hidden['auto_accept'], auto_commit=hidden['auto_commit'], skill_rewards=hidden['skill_rewards'],
                in_school_paths={str(c):2622 in paths[c] for c in CAREERS},
                required_for_25109=2622 in rows[25109]['prerequisites'][FORWARD_FIELDS[0]],
                runtime_link=link('story_opening.py', line_with('story_opening.py', 'SCHOOL_PATHS[career] =')),
                conclusion='2622原条件并行补技行未列入SCHOOL_PATHS；25109只要求2601，不要求2622。属于原条件任务覆盖差异，不是必经父任务遗漏；未检查其他技能学习入口是否已覆盖11117001。'),
            excluded_later_wanxiang=dict(source_parent_chain=[63012,3490,3491,3492,3493], scene_child=17188,
                initial_parent=3486, initial_successor=5414, later_career_bridge=25112,
                later_bridge_requires=rows[25112]['prerequisites'],
                runtime_link=link('story_wanxiang_main.py', line_with('story_wanxiang_main.py', 'PATH =')),
                conclusion='17188属于3493；3490要求63012，现有独立WanxiangMain.PATH由63012开始。不是3486到5414之间应插入的桥段。25112另要求23931，不是初始万象入口。')),
        limits=['本审计比较原父前置、子桥段ID/顺序、目标承载及SCENES事件关联，不验证事件内部成功边、战斗、取消或存档恢复。',
                'SCENES的plane/map来自当前源码记录；本轮未重新解析原Planes表。',
                '空vecRequestIndex按原值保存；只对明确指派索引比较子桥段目标顺序，另记录未显式指派目标的当前载体。'],
        validation=dict(focused_command='E:/Python315/python.exe -B -m unittest static.test_story_modern_careers_route_source.ModernCareersRouteSourceTests -v',
                        production_imports=0, gameplay_runs=0, store_access=False, real_save_access=False,
                        game_started=False, game_restart=False, game_injection=False, subagents_used=False))


class ModernCareersRouteSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = load('static/story_modern_careers_route_source_audit.json')
        cls.actual = build_audit()

    def test_report_matches_current_sources_and_runtime_projection(self):
        self.assertEqual(self.saved, self.actual)
        self.assertEqual(self.actual['scope']['production_files_written'], [])
        self.assertEqual(self.actual['validation']['production_imports'], 0)
        self.assertFalse(self.actual['validation']['store_access'])

    def test_original_byte_ranges_hashes_and_child_order(self):
        with SOURCE.open('rb') as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
            for row in self.actual['quests'].values():
                raw = mapped[row['offset']:row['end_offset']]
                self.assertEqual(digest(raw), row['sha256'])
                self.assertEqual([int(x.attrib['nID']) for x in parse_element(raw).findall('./vecQiaoduan/vecQiaoduan')],
                                 [c['quest'] for c in row['children']])
                for child in (*row['children'], *row['requests']):
                    self.assertEqual(digest(mapped[child['offset']:child['end_offset']]), child['sha256'])
                    self.assertTrue(row['offset'] <= child['offset'] < child['end_offset'] <= row['end_offset'])

    def test_every_required_parent_and_retained_child_preserves_source_order(self):
        for career, route in self.actual['careers'].items():
            with self.subTest(career=career):
                self.assertEqual(route['parent_comparison'], dict(missing=[],extra=[],common_order_matches=True))
                self.assertTrue(route['stage_comparison']['common_order_matches'])
                self.assertEqual(route['stage_comparison']['extra'], [])
                self.assertEqual(route['source_parent_order'][0], {"6":26,"10":27,"12":28,"13":29}[career])
                self.assertEqual(route['source_parent_order'][-1], route['audited_through'])
        self.assertEqual(self.actual['findings']['source_objective_gaps'], [])

    def test_exact_folded_shaolin_children_and_real_order_dependencies(self):
        expected = {25082:[25230,25231],25084:[25232,25233,25234,23235],
                    25089:[25236,25237],25091:[25240,25241,25242]}
        folded = self.actual['findings']['independent_child_identity_differences']
        self.assertEqual({r['parent']:r['child_ids'] for r in folded}, expected)
        self.assertEqual(self.actual['careers']['6']['stage_comparison']['missing'], [c for v in expected.values() for c in v])
        for row in folded:
            self.assertTrue(row['objectives_retained'])
            self.assertEqual(row['after_dependencies'], [dict(index=i,after=[i-1] if i else []) for i in range(len(row['after_dependencies']))])
        for career in ('10','12','13'):
            self.assertEqual(self.actual['careers'][career]['stage_comparison']['missing'], [])

    def test_original_any_completed_gates_select_the_correct_career(self):
        rows = self.actual['quests']
        self.assertEqual(rows['25093']['prerequisites'][FORWARD_FIELDS[1]],
                         [25091,25092,25100,25101,25102,25103,25104,25105,25106,25108,25109,25110,25111,25112])
        self.assertEqual(rows['25093']['prerequisites'][FORWARD_FIELDS[0]], [])
        for career, bridge in (('6',25091),('10',25109),('12',25111)):
            gate, = self.actual['careers'][career]['any_completed_gates']
            self.assertEqual((gate['quest'],gate['selected']), (25093,bridge))
        self.assertEqual([(g['quest'],g['selected']) for g in self.actual['careers']['13']['any_completed_gates']], [(5414,3486),(5402,5472)])
        self.assertEqual(self.actual['careers']['13']['source_parent_order'], [29,3485,3486,5414,5415,5472,5402])

    def test_all_original_event_goals_bind_to_actual_scene_owners(self):
        links = [e for r in self.actual['careers'].values() for e in r['event_scene_links']]
        self.assertEqual(len(links), 17)
        self.assertEqual(self.actual['findings']['scene_event_mismatches'], [])
        self.assertEqual({e['event'] for e in links}, {18534,18509,18510,18511,18512,18513,18514,18515,18516,18536,18518,18519,18586,18941,18942,18748,18749})

    def test_conditional_skill_task_and_later_wanxiang_are_not_required_opening_gaps(self):
        side = self.actual['findings']['conditional_parallel_task']
        self.assertEqual(side['other_condition'], 'return not CheckSpellHasLearn(11117001)')
        self.assertEqual((side['auto_accept'],side['auto_commit']), ('true','true'))
        self.assertEqual([int(x['dwItemReward']) for x in side['skill_rewards']], [11117001])
        self.assertFalse(side['required_for_25109'])
        self.assertFalse(any(side['in_school_paths'].values()))
        self.assertEqual(self.actual['quests']['25109']['prerequisites'][FORWARD_FIELDS[0]], [2601])
        self.assertEqual(self.actual['quests']['3490']['prerequisites'][FORWARD_FIELDS[0]], [63012])
        self.assertIn(17188, [x['quest'] for x in self.actual['quests']['3493']['children']])
        self.assertEqual(self.actual['quests']['25112']['prerequisites'][FORWARD_FIELDS[0]], [23931])

    def test_comparison_exposes_parent_removal_reordering_and_duplicate(self):
        route = self.actual['careers']['10']['source_parent_order']
        self.assertEqual(compare_sequence(route, [27,25109,25093])['missing'], [2601])
        self.assertFalse(compare_sequence(route, [27,25109,2601,25093])['common_order_matches'])
        self.assertEqual(compare_sequence(route, [27,2601,2601,25109,25093])['extra'], [2601])


if __name__ == '__main__':
    if sys.argv[1:] == ['--write-audit']:
        audit = build_audit()
        with OUTPUT.open('x', encoding='utf8', newline='\n') as file:
            file.write(json.dumps(audit, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps({c:r['counts'] for c,r in audit['careers'].items()}, ensure_ascii=False))
        print('findings', json.dumps({k:v for k,v in audit['findings'].items() if k in ('source_objective_gaps','scene_event_mismatches')}, ensure_ascii=False))
    else:
        unittest.main()
