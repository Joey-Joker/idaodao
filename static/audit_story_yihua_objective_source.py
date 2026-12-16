"""只读重用移花78节点既有原字节范围，核对非奖励目标与接取条件。"""
from collections import Counter
from datetime import datetime
import ast
import hashlib
import inspect
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
ROUTE = ROOT / 'static/story_yihua_route_source_audit.json'
OUTPUT = ROOT / 'static/story_yihua_objective_source_audit.json'
NPC = re.compile(r'\[PathNpc(Layer)?,([^,\]]+),(\d+),(\d+)(?:,(\d+))?\]', re.I)
ENTITY = re.compile(r'\[PathEnt,([^,\]]+),(\d+),(\d+)\]', re.I)
ZERO_CONDITIONS = (
    'nMinLevel', 'nLevel', 'nMaxLevel', 'dwAcceptNpcID', 'dwCommitNpcID',
    'dwMapIdConditon', 'dwAreaIdCondition', 'nCountdown', 'nWithinMap',
    'nWithinArea', 'nSealTriggerLevel', 'nBeginDay', 'nEndDay',
)
INPUTS = (
    'story_opening.py', 'story_yihua.py', 'story_places.py', 'story_gathering.py',
    'static/story_school_openings.json', 'static/story_hangzhou.json',
    'static/identity/fishing_geometry_catalog.json',
)


def build_audit():
    import story_opening as main
    from identity_fishing_waters import catalog
    from story_places import BY_QUEST

    route = json.loads(ROUTE.read_text('utf8'))
    source_path = Path(route['source']['table'])
    parents = route['route']['source_parent_order']
    nodes, conditions, spans, differences, events = [], [], [], [], []
    counts = Counter()
    gift_source = ast.parse(inspect.getsource(main.riddle_gift))
    gifts = {values[0]: values[1:] for tree in ast.walk(gift_source) if isinstance(tree, ast.Dict)
             for values in ast.literal_eval(tree).values()}
    previous_parent = 9
    with source_path.open('rb') as stream:
        for parent in parents:
            recorded = route['source']['quests'][str(parent)]
            start, end = recorded['offset'], recorded['end_offset']
            stream.seek(start)
            raw = stream.read(end - start)
            digest = hashlib.sha256(raw).hexdigest()
            if digest != recorded['sha256']:
                raise ValueError(f'原任务{parent}精确范围hash变化')
            root = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
            spans.append(dict(quest=parent, offset=start, end_offset=end, sha256=digest))
            requests = {int(r.attrib['requestIndex']): r.attrib for r in root.findall('request/request')}
            children = [(int(c.attrib['nID']),
                         [int(v.attrib['v']) for v in c.findall('vecRequestIndex/vecRequestIndex')], c.attrib)
                        for c in root.findall('vecQiaoduan/vecQiaoduan')]
            expected_prerequisites = []
            for field in ('dwForwardQuestsIdArray', 'dwAnyForwardQuestsIdArray',
                          'dwForwardAcceptQuestsIdArray', 'dwForwardUnAcceptQuestsIdArray',
                          'dwForwardAcceptNoCommitQuestsIdArray'):
                expected_prerequisites.extend(
                    dict(field=field, quest=int(v.attrib['v']))
                    for v in root.findall(f'{field}/{field}') if int(v.attrib['v']))
            prior_field = 'dwAnyForwardQuestsIdArray' if parent in (5414, 5402) else 'dwForwardQuestsIdArray'
            predecessor_matches = dict(field=prior_field, quest=previous_parent) in expected_prerequisites
            if parent not in (5414, 5402):
                predecessor_matches &= expected_prerequisites == [dict(field=prior_field, quest=previous_parent)]
            active_carry = {
                'items': [c.attrib for c in root.findall('carryItems/carryItems') if int(c.attrib['dwItemReward'])],
                'buffs': [c.attrib for c in root.findall('carryBuffs/carryBuffs') if int(c.attrib['m_nBuffID'])],
                'identities': [c.attrib for c in root.findall('dwIdentityConditionArray/dwIdentityConditionArray')
                               if int(c.attrib['v'])],
            }
            expected_career = 'ANY_MARTIALART' if parent in (10, 5414, 5415, 5402) else 'YIHUA'
            flags = {k: root.attrib[k] for k in (*ZERO_CONDITIONS, 'enCareer', 'bAutoAccept',
                                                'bAutoCommit', 'bValidOr', 'otherCondition')}
            condition_matches = (predecessor_matches and all(flags[k] == '0' for k in ZERO_CONDITIONS)
                                 and flags['enCareer'] == expected_career
                                 and flags['bAutoAccept'] == flags['bAutoCommit'] == 'true'
                                 and flags['bValidOr'] == 'false' and not any(active_carry.values())
                                 and flags['otherCondition'] == ('return (GetActorCareer()~=11)' if parent == 10 else ''))
            conditions.append(dict(parent=parent, source=flags, prerequisites=expected_prerequisites,
                                   route_predecessor=previous_parent, active_carry=active_carry,
                                   matches=condition_matches))
            if not condition_matches:
                differences.append(dict(category='acceptance', parent=parent))
            segments = [*children, (parent, [] if children else list(requests), root.attrib)]
            for stage, indices, attributes in segments:
                targets = []
                runtime = main.SCHOOL_TARGETS.get(stage, [])
                for local, index in enumerate(indices):
                    original = requests[index]
                    counts[original['enumGoal']] += 1
                    expected = dict(index=index, kind=original['enumGoal'],
                                    target=int(original['dwGoalParam1']), second=int(original['nGoalParam2']))
                    actual = ({k: runtime[local][k] for k in expected} if local < len(runtime) else None)
                    event = None
                    if stage == 10:
                        event = BY_QUEST[10][1].event
                        actual = dict(expected, target=event)
                    tail_matches = [original[k] for k in ('nGoalParam3', 'nGoalParam4', 'nGoalParam5')] == ['0', '0', '']
                    binding = dict(source_span=recorded['requests'][index], source=expected,
                                   runtime=actual, unused_tail_zero=tail_matches, matches=expected == actual and tail_matches)
                    navigation = [dict(name=m[1], map_id=int(m[2]), instance=int(m[3]),
                                       layer=int(m[4]) if m[4] else None) for m in NPC.findall(original['szTraceText'])]
                    if expected['kind'] == 'QRT_NPC_TALK':
                        # 5402[0]先找信使再见黄金生，最后一个导航才是交谈目标。
                        destination = navigation[-1]
                        current = runtime[local]
                        current_location = dict(map_id=current.get('map_id', main.SCHOOL_MAPS[stage]),
                                                instance=current['instance'], layer=current.get('layer'))
                        location_matches = (current_location['map_id'] == destination['map_id']
                                            and current_location['instance'] == destination['instance']
                                            and (destination['layer'] is None or current_location['layer'] == destination['layer']))
                        binding['npc_navigation'] = dict(source=navigation, runtime=current_location, matches=location_matches)
                        binding['matches'] &= location_matches
                    elif expected['kind'] in ('QRT_GET_ITEM', 'QRT_USE_ITEM'):
                        destination = navigation[-1]
                        if expected['kind'] == 'QRT_GET_ITEM':
                            mid, template, instance, item = gifts[stage]
                            actual_entry = dict(map_id=mid, template=template, instance=instance, item=item, count=1)
                            entry_matches = (mid == destination['map_id'] and instance == destination['instance']
                                             and template == int(original['highlightNpcTypeId'])
                                             and item == expected['target'] and expected['second'] == 1)
                        else:
                            target = runtime[local]['use_on']
                            actual_entry = dict(map_id=main.SCHOOL_MAPS[stage], instance=target['instance'])
                            entry_matches = (actual_entry['map_id'] == destination['map_id']
                                             and actual_entry['instance'] == destination['instance']
                                             and expected['second'] == 1)
                        binding['item_entry_navigation'] = dict(source=navigation, runtime=actual_entry, matches=entry_matches)
                        binding['matches'] &= entry_matches
                    elif expected['kind'] == 'QRT_TRIG_ENTITY':
                        anchors = [dict(name=n, map_id=int(m), instance=int(i))
                                   for n, m, i in ENTITY.findall(original['szTraceText'])]
                        points = [point[0] for point in runtime[local]['points']]
                        entry_matches = all(a['map_id'] == main.SCHOOL_MAPS[stage] and a['instance'] in points for a in anchors)
                        binding['entity_navigation'] = dict(source=anchors, runtime_points=points, matches=entry_matches)
                        binding['matches'] &= entry_matches
                    if expected['kind'] == 'QRT_COMPLETE_EVENT':
                        scene, spec = BY_QUEST[stage]
                        event_matches = spec.event == expected['target'] and main.EVENT_END[stage] == spec.done
                        events.append(dict(stage=stage, source_event=expected['target'],
                                           runtime_event=spec.event, scene_map=scene, completion_lock=spec.done,
                                           matches=event_matches))
                        binding['matches'] &= event_matches
                    if not binding['matches']:
                        differences.append(dict(category='objective', stage=stage, index=index, binding=binding))
                    targets.append(binding)
                if stage != 10 and len(runtime) != len(indices):
                    differences.append(dict(category='objective_count', stage=stage, expected=len(indices), actual=len(runtime)))
                nodes.append(dict(stage=stage, parent=parent, request_indices=indices, targets=targets,
                                  accept_event=attributes['acceptEvent'], q_accept_event=attributes['q_acceptEvent']))
            previous_parent = parent

    source_order = [n['stage'] for n in nodes]
    path = main.SCHOOL_PATHS[9]
    runtime_order = list(path[path.index(10):path.index(5402) + 1])
    if source_order != runtime_order:
        differences.append(dict(category='prerequisite_order', source=source_order, runtime=runtime_order))
    groups = []
    with source_path.open('rb') as stream:
        for identity, recorded in route['source']['groups'].items():
            stream.seek(recorded['offset'])
            raw = stream.read(recorded['end_offset'] - recorded['offset'])
            if hashlib.sha256(raw).hexdigest() != recorded['sha256']:
                raise ValueError(f'原章节{identity}精确范围hash变化')
            group = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp')).find('QuestTable/mQuestGroups/mQuestGroups')
            values = {k: group.attrib[k] for k in ('nMinLevel', 'nMaxLevel', 'dwAcceptNpcID',
                      'nSealTriggerLevel', 'nBeginDay', 'nEndDay', 'dwMutexQuestGroupID')}
            groups.append(dict(group=int(identity), conditions=values, matches=all(v == '0' for v in values.values())))
            if not groups[-1]['matches']:
                differences.append(dict(category='group_acceptance', group=identity))

    areas = [dict(stage=qid, map_id=mid, area_id=area,
                  catalog_rows=list(catalog().regions(mid, area)))
             for qid, mid, area in ((35010, 10031, 80020), (35029, 10010, 80122))]
    consumers = []
    for member, meaning in (
        ('school_poll', 'ENTER_AREA消费原map/area并检查目标layer；普通WAIT消费原秒数。'),
        ('meditated', '35010需buff1102持续有效、存活、静止、第0层且在80020，连续计满5秒。'),
        ('handle', '只允许当前任务请求；原NPC模板/实例；提交后沿本门原顺序进入下节点。'),
    ):
        function = getattr(main.StoryOpening, member)
        lines, start = inspect.getsourcelines(function)
        consumers.append(dict(file='story_opening.py', symbol=member, start_line=start,
                              end_line=start + len(lines) - 1, observation=meaning))
    return dict(
        schema='yihua-objective-source-audit-v1', audited_at=datetime.now().astimezone().isoformat(),
        workspace=str(ROOT), python='E:/Python315/python.exe -B',
        scope='既有78节点、35父任务精确范围；非奖励目标及接取前置；不重读10200。',
        evidence_boundary=[
            '只seek/read旧route审计已记录的35父任务、5章节范围；没有全包搜索。',
            '64条原request参数和35个NPC导航位置静态对照，不等同fresh连续剧情成功。',
            '原表12条COMPLETE_EVENT仅证明事件ID；事件内敌人模板、波次数和成功图不在这些任务行中，本轮不声称已核验。',
            '80020/80122几何来自现有AreaCfg提取catalog；本轮未另读区域原包。10200原成功图缺口原样保留。',
        ],
        source=dict(table=str(source_path), route_audit=str(ROUTE),
                    route_audit_sha256=hashlib.sha256(ROUTE.read_bytes()).hexdigest(),
                    spans=spans, groups=groups),
        summary=dict(node_count=len(nodes), parent_count=len(parents), request_count=sum(counts.values()),
                     request_kinds=dict(counts), direct_kill_request_count=sum(counts[k] for k in main.KILL_TARGETS),
                     source_order=source_order, runtime_order=runtime_order, difference_count=len(differences)),
        nodes=nodes, acceptance=conditions, event_id_and_existing_locks=events, area_consumption=areas,
        wait_consumption=[dict(stage=35010, seconds=5, mode='continuous_meditation'),
                          dict(stage=35090, seconds=main.WAIT[35090], mode='elapsed_since_acceptance'),
                          dict(stage=35085, seconds=main.SCHOOL_TARGETS[35085][0]['target'], mode='elapsed_since_acceptance')],
        consumers=consumers, differences=differences,
        input_sha256={name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in INPUTS},
        written_production_files=[], verification=None,
    )


if __name__ == '__main__':
    audit = build_audit()
    OUTPUT.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps(audit['summary'], ensure_ascii=False))
