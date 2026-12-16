"""两门初始目标的有界原表核对；仅写本专项审计，不创建Store或调用游戏。"""
import argparse
from collections import Counter
import copy
from datetime import datetime
import hashlib
import json
from math import prod
from pathlib import Path
import re
import time
from types import SimpleNamespace
import unittest

import story_opening as main
from identity_fishing_regions import contains_row
from static.audit_story_career_modern_bridge import FORWARD, HEADER, TAG_END, attrs


ROOT = Path(__file__).resolve().parents[1]
PRIOR = ROOT / 'static/story_tangmen_shenwei_route_source_audit.json'
CATALOG = ROOT / 'static/story_school_openings.json'
GEOMETRY = ROOT / 'static/identity/fishing_geometry_catalog.json'
OUTPUT = ROOT / 'static/story_tangmen_shenwei_objective_source_audit.json'
INITIAL_FACTS_SHA256 = '251a836de3f055ac281ea55885c0b334da8a72aa4d24bf12a822afdf2b74fea5'
RESTORED_TARGET_STAGES = {(27040, 1): 27041, (27040, 0): 27042,
                          (27085, 0): 27086, (27125, 0): 27127}
RESTORED_PARENT_STAGES = {27040: [27041, 27042, 27040],
                          27085: [27086, 27085], 27125: [27127, 27125]}
RUNTIME_FIELDS = ('source', 'areas', 'summaries', 'comparisons', 'prerequisites',
                  'differences', 'evidence_notes', 'excluded')
GROUPS = {4: (901, 902, 903), 2: (71, 72, 73)}
CAREERS = {4: 'TANGMEN', 2: 'BADAO'}
TARGET_FIELDS = ('index', 'kind', 'target', 'second')
GATE_FIELDS = ('enCareer', 'nLevel', 'nMinLevel', 'nMaxLevel', 'otherCondition',
               'szCondDescScript', 'dwIdentityCondition', 'dwMapIdConditon',
               'dwAreaIdCondition', 'dwAcceptNpcID', 'dwCommitNpcID',
               'nBeginDay', 'nEndDay', 'nSealTriggerLevel', 'nCountdown',
               'nWithinMap', 'nWithinArea', 'nPlaneID', 'nGongliCond', 'nZhanliCond',
               'bCheckNoPVE', 'bValidOr', 'bAutoAccept', 'bAutoCommit')
EMPTY_GATES = {key: '0' for key in GATE_FIELDS if key.startswith(('n', 'dw'))}
EMPTY_GATES.update(otherCondition='', szCondDescScript='', dwIdentityCondition='',
                   bCheckNoPVE='false', bValidOr='false', bAutoAccept='true', bAutoCommit='true')
INPUTS = (CATALOG, GEOMETRY, ROOT / 'story_opening.py', ROOT / 'story_places.py',
          ROOT / 'story_tangmen.py', ROOT / 'story_shenwei.py',
          ROOT / 'identity_fishing_regions.py')


def snapshot(path, raw):
    return dict(path=str(path), size=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def source_rows():
    raw_prior = PRIOR.read_bytes()
    prior = json.loads(raw_prior)
    scopes = {}
    for route in prior['routes']:
        career = route['career']
        parents = [q for q in route['source_parent_order'] if q in (12, 14)
                   or prior['source']['quests'][str(q)]['group_id'] in GROUPS[career]]
        all_group_ids = {int(q) for q, row in prior['source']['quests'].items()
                         if row['group_id'] in GROUPS[career]}
        assert set(parents[1:]) == all_group_ids
        scopes[str(career)] = dict(career=career, name=route['name'], parents=parents)
    source = Path(prior['source']['table'])
    before = source.stat()
    assert (before.st_size, before.st_mtime_ns) == (prior['source']['size'], prior['source']['mtime_ns'])
    rows = {}
    with source.open('rb') as stream:
        for scope in scopes.values():
            for qid in scope['parents']:
                saved = prior['source']['quests'][str(qid)]
                start, end = saved['offset'], saved['end_offset']
                stream.seek(start)
                raw = stream.read(end - start)
                assert hashlib.sha256(raw).hexdigest() == saved['sha256'], qid
                header = attrs(HEADER.match(raw)[0])
                assert int(header['dwQuestID']) == qid
                forward = [dict(field=m[1].decode(), quest=int(v[1])) for m in FORWARD.finditer(raw)
                           for v in re.finditer(rb'\bv=["\']([0-9]+)["\']', m[2]) if int(v[1])]
                assert forward == saved['prerequisites']
                requests = []
                for saved_request in saved['requests']:
                    a, b = saved_request['offset'], saved_request['end_offset']
                    part = raw[a-start:b-start]
                    assert hashlib.sha256(part).hexdigest() == saved_request['sha256']
                    values = attrs(re.match(rb'<request\s+' + TAG_END, part)[0])
                    assert values == saved_request['attributes']
                    requests.append(dict(saved_request, attributes=values))
                actual_indices = [int(attrs(m[0])['requestIndex'])
                                  for m in re.finditer(rb'<request\s+requestIndex=' + TAG_END, raw)]
                assert actual_indices == [int(r['attributes']['requestIndex']) for r in requests]
                rows[str(qid)] = dict(quest=qid, career=scope['career'], name=saved['name'],
                    group_id=saved['group_id'], offset=start, end_offset=end, sha256=saved['sha256'],
                    header_end_offset=start + HEADER.match(raw).end(),
                    gates={key: header[key] for key in GATE_FIELDS if key in header},
                    prerequisites=forward, requests=requests, children=saved['children'])
    after = source.stat()
    assert (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns)
    assert PRIOR.read_bytes() == raw_prior
    return dict(table=str(source), size=before.st_size, mtime_ns=before.st_mtime_ns,
                offset_convention='zero-based bytes; exclusive end_offset',
                method='仅seek/read既有61父任务精确范围；逐request另验原hash和完整属性；无全包查找。',
                bytes_read=sum(r['end_offset']-r['offset'] for r in rows.values()),
                prior=snapshot(PRIOR, raw_prior), scopes=scopes, quests=rows)


def navigation(text):
    points = []
    for match in re.finditer(r'\[(Path[A-Za-z]+),([^\]]+)\]', text):
        numbers = [int(x) for x in match[2].split(',') if x.isdecimal()]
        if len(numbers) >= 2:
            points.append(dict(tag=match[1], map_id=numbers[0], instance=numbers[1],
                               layer=numbers[2] if len(numbers) > 2 else None, text=match[0]))
    return points


def area_sources(document, wanted):
    rows = {}
    sources = []
    for meta in document['sources']:
        mid = meta['map_id']
        if mid not in {key[0] for key in wanted}:
            continue
        path = GEOMETRY.parent / meta['file']
        raw = path.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == meta['sha256'], mid
        sources.append(dict(meta, local_file=str(path)))
        for match in re.finditer(rb'<m_vecArea\s+' + TAG_END, raw):
            a = attrs(match[0])
            if 'IsStaticArray' in a or (mid, int(a['AreaID'])) not in wanted:
                continue
            key = f"{mid}:{a['AreaID']}"
            normalized = dict(area_id=int(a['AreaID']), instance_id=int(a['InstanceID']),
                shape=a['AreaType'], x=int(a['PosX']), y=int(a['PosY']), z=int(a['PosZ']),
                radius=int(float(a['LRange'])), half_x=int(float(a['LHeight'])),
                half_y=int(float(a['LWidth'])), raw=a)
            rows.setdefault(key, []).append(dict(offset=match.start(), end_offset=match.end(),
                sha256=hashlib.sha256(match[0]).hexdigest(), normalized=normalized))
    assert set(rows) == {f'{mid}:{area}' for mid, area in wanted}
    return dict(sources=sources, rows=rows,
                method='仅读已保存AreaCfg的10004/10005/10010三个明确文件；保留局部字节偏移。')


def build_audit():
    inputs = {path: path.read_bytes() for path in INPUTS}
    source = source_rows()
    schools = json.loads(inputs[CATALOG])
    geometry = json.loads(inputs[GEOMETRY])
    wanted = {(int(r['attributes']['dwGoalParam1']), int(r['attributes']['nGoalParam2']))
              for row in source['quests'].values() for r in row['requests']
              if r['attributes']['enumGoal'] == 'QRT_ENTER_AREA'}
    areas = area_sources(geometry, wanted)
    comparisons = []
    prerequisites = []
    differences = []
    notes = []
    for career, scope in source['scopes'].items():
        school = schools[career]
        path = main.SCHOOL_PATHS[int(career)]
        actual_parents = [q for q in path if q in scope['parents']]
        assert actual_parents == scope['parents']
        for parent in scope['parents']:
            row = source['quests'][str(parent)]
            stages = (*school['stages'][str(parent)]['children'], parent)
            targets = [(stage, target) for stage in stages
                       for target in school['stages'][str(stage)]['targets']]
            by_index = {}
            for stage, target in targets:
                by_index.setdefault(target['index'], []).append((stage, target))
            source_indices = {int(r['attributes']['requestIndex']) for r in row['requests']}
            assert set(by_index) == source_indices, parent
            for request in row['requests']:
                a = request['attributes']
                index = int(a['requestIndex'])
                (stage, target), = by_index[index]
                expected = dict(index=index, kind=a['enumGoal'], target=int(a['dwGoalParam1']),
                                second=int(a['nGoalParam2']))
                current = {key: target[key] for key in TARGET_FIELDS}
                checks = dict(goal_parameters=expected == current,
                    unused_source_parameters=all(a[k] in ('0', '') for k in ('nGoalParam3','nGoalParam4','nGoalParam5')),
                    request_arrays_empty=not request['arrays'])
                points = navigation(a['szTraceText'])
                details = {}
                stage_map = school['stages'][str(stage)].get('map_id', school['destination']['map_id'])
                if a['enumGoal'] in ('QRT_NPC_TALK', 'QRT_KILL_MONSTER_ASSOCIATION'):
                    point = points[-1]
                    checks['navigation_map_instance'] = (point['map_id'],point['instance']) == (target.get('map_id',stage_map),target['instance'])
                    details['selected_navigation'] = point
                    if point['layer'] is not None:
                        layer = target.get('layer', school['destination']['layer'])
                        details['navigation_layer_observation'] = dict(trace=point['layer'],current=layer)
                        if point['layer'] != layer:
                            notes.append(dict(parent=parent,index=index,kind='navigation_only_layer_difference',
                                source_offset=request['offset'], trace=point['text'], runtime_layer=layer,
                                conclusion='原request未设层号成功条件；PathNPCLayer为导航字符串。未在既有精确任务范围内取得MonsterPoint层号，不能据此判生产层号硬错。'))
                if a['enumGoal'] == 'QRT_ENTER_AREA':
                    key = f"{expected['target']}:{expected['second']}"
                    original = [entry['normalized'] for entry in areas['rows'][key]]
                    catalog_rows = [r for r in geometry['maps'][str(expected['target'])]['rows'] if r['area_id']==expected['second']]
                    checks['area_geometry_exact'] = original == catalog_rows
                    checks['area_layer'] = {int(r['raw']['AlignedLayer']) for r in original} == {target['layer']}
                    checks['no_replacement_region'] = 'region' not in target
                    if 'instance' in target:
                        chosen = [r for r in original if r['instance_id']==target['instance']]
                        checks['area_instance_position'] = len(chosen)==1 and (target['x'],target['y'])==(chosen[0]['x'],chosen[0]['y'])
                    height = [r for r in original if r['raw']['EnableRH']=='true']
                    if height:
                        r, = height
                        checks['area_height_bounds'] = target.get('height_bounds') == [r['z']-int(r['raw']['RegionHeight2']),r['z']+int(r['raw']['RegionHeight'])]
                    else:
                        checks['no_added_height_bounds'] = 'height_bounds' not in target
                    details['area_source_key'] = key
                if a['enumGoal'] == 'QRT_WAIT':
                    checks['meditation_uses_source_seconds'] = stage in main.MEDITATION_STAGES and target['target']==int(a['dwGoalParam1'])
                if a['enumGoal'] in main.KILL_TARGETS:
                    local = main.SCHOOL_TARGETS[stage].index(target)
                    checks['kill_counter_radix'] = main.SCHOOL_RADICES[stage][local]==expected['second']+1
                item = dict(parent=parent, stage=stage, index=index, kind=a['enumGoal'],
                    source_request=request, expected=expected, current=target,
                    checks=checks, details=details, exact=all(checks.values()))
                comparisons.append(item)
                if not item['exact']:
                    differences.append(dict(type='objective',parent=parent,index=index,failed=[k for k,v in checks.items() if not v]))
            previous = 10 if parent==scope['parents'][0] else scope['parents'][scope['parents'].index(parent)-1]
            gates = row['gates']
            checks = dict(previous_parent=row['prerequisites']==[dict(field='dwForwardQuestsIdArray',quest=previous)],
                no_omitted_extra_gate=all(gates[key]==value for key,value in EMPTY_GATES.items() if key in gates),
                source_career=gates['enCareer'] in ('ANY_MARTIALART',CAREERS[int(career)]),
                runtime_career=all(main.SCHOOL_OF[stage]==int(career) for stage in stages),
                path_parent_order=actual_parents==scope['parents'],
                predecessor_committed_before_first_stage=path.index(previous)<min(path.index(stage) for stage in stages))
            item = dict(parent=parent, previous_parent=previous, runtime_stages=list(stages),
                source_prerequisites=row['prerequisites'], source_gates=gates, checks=checks, exact=all(checks.values()))
            prerequisites.append(item)
            if not item['exact']:
                differences.append(dict(type='prerequisite',parent=parent,failed=[k for k,v in checks.items() if not v]))
    summaries = []
    for career, scope in source['scopes'].items():
        selected = [r for r in comparisons if r['parent'] in scope['parents']]
        summaries.append(dict(career=int(career),name=scope['name'],parents=len(scope['parents']),
            targets=len(selected), kinds=dict(Counter(r['kind'] for r in selected)),
            kill_total=sum(r['expected']['second'] for r in selected if r['kind'] in main.KILL_TARGETS),
            target_differences=sum(not r['exact'] for r in selected)))
    return dict(schema='tangmen-shenwei-objective-source-audit/v1',
        generated_at_local=datetime.now().astimezone().isoformat(timespec='seconds'),workspace=str(ROOT),
        scope='唐门29父/神威32父的非奖励目标参数及接取前置；不扩展杭州共享父任务。',
        source=source,areas=areas,input_snapshots=[snapshot(p,b) for p,b in inputs.items()],
        summaries=summaries, comparisons=comparisons, prerequisites=prerequisites,
        differences=differences, evidence_notes=notes,
        excluded=['已修19父40个after目标的桥段顺序，不重复统计或提交修复。',
                  '已知唐门24child折叠；本次按requestIndex在现有父及已拆子目标中唯一配对，不再报告子ID差异。',
                  '奖励、事件内部checkpoint、fresh长战斗与原生UI不在本次验证范围。'],
        limitations=['NPC模板及实例按原任务目标和明确导航引用核对；未将导航文字或可见名称当成原生成功事件。',
                     '区域按原AreaID/AreaCfg几何、层号及显式高度核对；下列probe只验证纯参数/内存函数，不写真实推进。',
                     '未验证所有NPC的原始世界坐标/层号；唐门14导航层号差异单列证据，不声称0导航差异。'],
        production_patch=[], written_files=[str(OUTPUT),str(Path(__file__).resolve())],
        validation=dict(status='pending'))


def expected_restored_runtime(audit):
    expected = copy.deepcopy({key: audit[key] for key in RUNTIME_FIELDS})
    for row in expected['comparisons']:
        key = row['parent'], row['index']
        if key in RESTORED_TARGET_STAGES:
            row['stage'] = RESTORED_TARGET_STAGES[key]
        if key == (27040, 0):
            # 原父数组的跨桥段依赖由27041→27042路由承担。
            assert row['current']['after'] == [1]
            del row['current']['after']
    for row in expected['prerequisites']:
        if row['parent'] in RESTORED_PARENT_STAGES:
            row['runtime_stages'] = RESTORED_PARENT_STAGES[row['parent']]
    return expected


def runtime_child_status():
    prior = json.loads(PRIOR.read_text('utf8'))
    route = next(row for row in prior['routes'] if row['career'] == 4)
    folded = set(route['missing_source_stages'])
    restored = folded & set(main.SCHOOL_PATHS[4])
    return dict(restored=sorted(restored), remaining=sorted(folded - restored),
                full_source_route_restored=restored == folded)


class TangmenShenweiObjectiveSourceProbe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads(OUTPUT.read_text('utf8'))
        appendices = cls.audit.get('runtime_appendices', [])
        cls.runtime = appendices[-1] if appendices else cls.audit
        cls.current = build_audit()

    def test_exact_source_ranges_and_all_requests_are_current(self):
        initial = {key: value for key, value in self.audit.items() if key != 'runtime_appendices'}
        initial_bytes = (json.dumps(initial, ensure_ascii=False, indent=2) + '\n').encode('utf8')
        self.assertEqual(hashlib.sha256(initial_bytes).hexdigest(), INITIAL_FACTS_SHA256)
        self.assertEqual(self.audit['source'],self.current['source'])
        self.assertEqual(len(self.current['source']['quests']),61)
        self.assertEqual(len(self.current['comparisons']),120)
        self.assertEqual(self.audit['areas'],self.current['areas'])

    def check_targets(self,career,parents):
        scope = self.current['source']['scopes'][str(career)]
        self.assertEqual(len(scope['parents']),parents)
        for row in self.current['comparisons']:
            if row['parent'] in scope['parents']:
                with self.subTest(parent=row['parent'],index=row['index']):
                    self.assertTrue(row['exact'],row)

    def test_tangmen_target_parameters(self):
        self.check_targets(4,29)

    def test_shenwei_target_parameters(self):
        self.check_targets(2,32)

    def test_all_npc_and_fixed_kill_instances(self):
        rows = [r for r in self.current['comparisons'] if r['kind'] in ('QRT_NPC_TALK','QRT_KILL_MONSTER_ASSOCIATION')]
        self.assertEqual(len(rows),67)
        for row in rows:
            self.assertTrue(row['checks']['navigation_map_instance'],row)
        hall = next(r for r in rows if (r['parent'],r['index'])==(27140,1))
        self.assertEqual(hall['details']['selected_navigation']['instance'],21)
        self.assertEqual(len(navigation(hall['source_request']['attributes']['szTraceText'])),2)
        self.assertEqual(self.audit['evidence_notes'],self.current['evidence_notes'])

    def test_area_ids_geometry_and_boundary_parameters(self):
        from identity_fishing_waters import catalog
        rows = [r for r in self.current['comparisons'] if r['kind']=='QRT_ENTER_AREA']
        self.assertEqual(len(rows),12)
        self.assertEqual(len(self.current['areas']['rows']),11)
        for row in rows:
            expected = row['expected']
            for evidence in self.current['areas']['rows'][row['details']['area_source_key']]:
                original = evidence['normalized']
                x,y,z,radius = (original[k] for k in ('x','y','z','radius'))
                self.assertEqual(original['shape'],'AREA_SHAPE_CIRCLE')
                for delta,inside in ((0,True),(radius-1,True),(radius,False),(radius+1,False)):
                    with self.subTest(parent=row['parent'],index=row['index'],delta=delta):
                        self.assertEqual(catalog().contains(expected['target'],expected['second'],(x+delta,y,z),layer=int(original['raw']['AlignedLayer'])),inside)
                        self.assertEqual(contains_row(original,(x+delta,y,z)),inside)
                self.assertFalse(catalog().contains(expected['target'],expected['second'],(x,y,z),layer=1))

    def test_kill_credit_uses_source_quota_template_and_fixed_instance(self):
        rows = [r for r in self.current['comparisons'] if r['kind'] in main.KILL_TARGETS]
        self.assertEqual(len(rows),28)
        for row in rows:
            stage,target = row['stage'],row['current']
            mid = main.SCHOOL_MAPS[stage]
            local = main.SCHOOL_TARGETS[stage].index(target)
            multiplier = prod(main.SCHOOL_RADICES[stage][:local])
            complete = prod(main.SCHOOL_RADICES[stage])-1
            baseline = complete-target['second']*multiplier
            points = main.active_story_groups(dict(quest=stage,bits=baseline),mid)
            point = next(p for p in points if main.STORY_MOBS[mid][p][0]==target['target']
                         and (target['kind']!='QRT_KILL_MONSTER_ASSOCIATION' or p==target['instance']))
            state = dict(quest=stage,bits=baseline)
            with self.subTest(stage=stage,index=target['index']):
                main.credit_school_kill(state,mid,point,-1)
                self.assertEqual(state['bits'],baseline)
                main.credit_school_kill(state,-1,point,target['target'])
                self.assertEqual(state['bits'],baseline)
                for count in range(1,target['second']+1):
                    main.credit_school_kill(state,mid,point,target['target'])
                    self.assertEqual(main.school_counts(stage,state['bits'])[local],count)
                self.assertEqual(state['bits'],complete)
                main.credit_school_kill(state,mid,point,target['target'])
                self.assertEqual(state['bits'],complete)

    def test_wait_seconds_use_active_meditation_and_reject_passive_time(self):
        waits = [r for r in self.current['comparisons'] if r['kind']=='QRT_WAIT']
        self.assertEqual({(r['parent'],r['stage'],r['expected']['target']) for r in waits},
                         {(27020,27170,60),(1935,1854,60)})
        for row in waits:
            now = [100.0]
            entry = SimpleNamespace(actor=7,scope=(7,main.SCHOOL_MAPS[row['stage']],0,0),
                state={'buffs':{}},clock=lambda:now[0])
            controller = main.StoryOpening.__new__(main.StoryOpening)
            controller.meditation = None
            controller.quick = SimpleNamespace(c=SimpleNamespace(active=[SimpleNamespace(entry_skills=entry)],
                npcs=SimpleNamespace(map_id=entry.scope[1],scene=0),movement=SimpleNamespace(moving=False)),
                mall=SimpleNamespace(actor=7,store=SimpleNamespace(state=SimpleNamespace(powers=[(100,100)]))))
            state = dict(quest=row['stage'],bits=0,since=1)
            with self.subTest(parent=row['parent']):
                self.assertFalse(controller.meditated(state,row['current']))
                now[0]+=600
                self.assertFalse(controller.meditated(state,row['current']))
                entry.state['buffs']={'7':{'1102':dict(until=2000,serial=1)}}
                self.assertFalse(controller.meditated(state,row['current']))
                now[0]+=59.999
                self.assertFalse(controller.meditated(state,row['current']))
                now[0]=760.0
                self.assertTrue(controller.meditated(state,row['current']))
                controller.quick.c.movement.moving=True
                self.assertFalse(controller.meditated(state,row['current']))
                self.assertIsNone(controller.meditation)
                self.assertEqual(state,dict(quest=row['stage'],bits=0,since=1))

    def test_all_parent_prerequisites_and_career_gates(self):
        self.assertEqual(len(self.current['prerequisites']),61)
        for row in self.current['prerequisites']:
            with self.subTest(parent=row['parent']):
                self.assertTrue(row['exact'],row)
                stages = row['runtime_stages']
                held,committed = main.rows(dict(quest=stages[0],bits=0,since=1,receipt=[]),1,1)
                self.assertIn(row['previous_parent'],committed)
                self.assertNotIn(row['parent'],committed)
                self.assertIn(stages[0],{q.quest_id for q in held})

    def test_report_is_current_and_has_no_hard_parameter_difference(self):
        self.assertTrue(self.audit.get('runtime_appendices'),
                        '待27127落地通知后用--append-runtime追加当前四子映射')
        expected = expected_restored_runtime(self.audit)
        for key in RUNTIME_FIELDS:
            with self.subTest(field=key):
                self.assertEqual(self.runtime[key],self.current[key],key)
                self.assertEqual(self.runtime[key],expected[key],
                    '仅允许批准的四子stage/runtime_stages与27040跨子after变化：' + key)
        self.assertEqual(self.runtime['restored_parent_stages'],
                         {str(parent): stages for parent, stages in RESTORED_PARENT_STAGES.items()})
        self.assertEqual(self.runtime['production_child_status'], runtime_child_status())
        self.assertEqual(self.runtime['production_child_status']['restored'],
                         sorted(RESTORED_TARGET_STAGES.values()))
        self.assertEqual(len(self.runtime['production_child_status']['remaining']),20)
        self.assertFalse(self.runtime['production_child_status']['full_source_route_restored'])
        self.assertEqual(self.current['differences'],[])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--append-runtime',action='store_true',
                        help='追加当前四子映射及验证；保留初始事实、哈希和原验证记录')
    args = parser.parse_args()
    if args.append_runtime:
        report = json.loads(OUTPUT.read_text('utf8'))
        current = build_audit()
        appendix = {key: current[key] for key in RUNTIME_FIELDS}
        appendix.update(generated_at_local=current['generated_at_local'],
            input_snapshots=current['input_snapshots'],
            restored_parent_stages={str(row['parent']): row['runtime_stages']
                for row in current['prerequisites'] if row['parent'] in RESTORED_PARENT_STAGES},
            production_child_status=runtime_child_status(),
            scope='四子27041/27042/27086/27127的当前映射；其余20子缺口保留。excluded沿用初始审计范围。',
            validation=dict(status='pending'))
        report.setdefault('runtime_appendices', []).append(appendix)
        OUTPUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    started = time.perf_counter()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TangmenShenweiObjectiveSourceProbe)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if args.append_runtime:
        report = json.loads(OUTPUT.read_text('utf8'))
        appendix = report['runtime_appendices'][-1]
        appendix['validation'] = dict(status='passed' if result.wasSuccessful() else 'failed',
            tests_run=result.testsRun,failures=len(result.failures),errors=len(result.errors),
            elapsed_seconds=round(time.perf_counter()-started,6),
            command='E:/Python315/python.exe -B -m static.probe_story_tangmen_shenwei_objective_source --append-runtime',
            failure_details=[dict(test=str(test),traceback=trace) for test,trace in result.failures+result.errors])
        appendix['post_validation_input_checks'] = [dict(path=s['path'],
            unchanged=hashlib.sha256(Path(s['path']).read_bytes()).hexdigest()==s['sha256'])
            for s in appendix['input_snapshots']]
        OUTPUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        print(json.dumps({key:appendix[key] for key in
            ('summaries','differences','evidence_notes','production_child_status','validation')},ensure_ascii=False))
    raise SystemExit(0 if result.wasSuccessful() else 1)
