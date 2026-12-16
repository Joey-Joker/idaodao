"""只读既有精确原行，核对从龙本门及首次公共合流前的目标。"""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import story_opening as story

OUTPUT = ROOT / 'static/story_conglong_objective_source_audit.json'
ROUTE = 'static/story_modern_careers_route_source_audit.json'
SCHOOL = 'static/story_school_openings.json'
GEOMETRY = 'static/identity/fishing_geometry_catalog.json'
INPUTS = (ROUTE, SCHOOL, GEOMETRY, 'story_opening.py', 'story_places.py',
          'identity_fishing_regions.py', 'identity_fishing_waters.py')
FORWARD = ('dwForwardQuestsIdArray', 'dwAnyForwardQuestsIdArray',
           'dwForwardAcceptQuestsIdArray', 'dwForwardUnAcceptQuestsIdArray',
           'dwForwardAcceptNoCommitQuestsIdArray')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def span(raw, offset):
    return dict(offset=offset, end_offset=offset + len(raw), sha256=digest(raw))


def element(raw):
    return ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))


def link(relative, needle, inputs):
    return dict(path=(ROOT / relative).as_posix(),
                line=next(i for i, line in enumerate(inputs[relative].decode('utf8').splitlines(), 1)
                          if needle in line))


def build_audit():
    inputs = {name: (ROOT / name).read_bytes() for name in INPUTS}
    prior = json.loads(inputs[ROUTE])
    school = json.loads(inputs[SCHOOL])['10']
    geometry = json.loads(inputs[GEOMETRY])
    parents = [school['quest'], school['first'], *school['following']]
    assert parents == [27, 2601, 25109]
    assert prior['careers']['10']['source_parent_order'][:3] == parents
    source_path = Path(prior['source']['path'])
    assert source_path.resolve() == (ROOT.parent / 'server_build/out/tablebin_decomp.bin').resolve()
    path = story.SCHOOL_PATHS[10]
    window = list(path[path.index(10) + 1:path.index(25109) + 1])
    rows, targets, differences, expected_path = {}, [], [], []
    byte_count = 0
    area_sources = {}
    with source_path.open('rb') as source:
        for parent in parents:
            old = prior['quests'][str(parent)]
            source.seek(old['offset'])
            raw = source.read(old['end_offset'] - old['offset'])
            byte_count += len(raw)
            assert digest(raw) == old['sha256']
            node = element(raw)
            assert int(node.attrib['dwQuestID']) == parent
            original_children = node.findall('./vecQiaoduan/vecQiaoduan')
            children = [int(child.attrib['nID']) for child in original_children]
            expected_path.extend((*children, parent))
            if children != list(story.STAGES[parent]):
                differences.append(dict(parent=parent, field='children', source=children,
                                        current=list(story.STAGES[parent])))
            requests = node.findall('./request/request')
            assert [r.attrib for r in requests] == [r['attributes'] for r in old['requests']]
            for fragment in (*old['requests'], *old['children']):
                start, end = fragment['offset'] - old['offset'], fragment['end_offset'] - old['offset']
                assert digest(raw[start:end]) == fragment['sha256']
            carriers = {int(index.attrib['v']): int(child.attrib['nID'])
                        for child in original_children
                        for index in child.findall('./vecRequestIndex/vecRequestIndex')}
            assert set(carriers) == {int(r.attrib['requestIndex']) for r in requests}
            first = children[0]
            progress = dict(quest=first, since=1, bits=0, receipt=[])
            held, finished = story.rows(progress, 1, 1)
            accepted = {entry.quest_id for entry in held}
            prerequisites = {name: [int(v.attrib['v']) for v in node.findall('./' + name + '/' + name)]
                             for name in FORWARD}
            assert prerequisites == old['prerequisites']
            mandatory = prerequisites[FORWARD[0]]
            assert not any(prerequisites[name] for name in FORWARD[1:])
            conditions = []
            condition = node.attrib['otherCondition']
            if condition:
                for clause in condition.removeprefix('return ').strip().split(' and '):
                    match = re.fullmatch(r'\s*(not\s+)?(IsQuestCommitted|IsQuestNotAccepted)\((\d+)\)\s*', clause)
                    assert match, clause
                    negated, function, qid = match.groups()
                    qid = int(qid)
                    value = qid in finished if function == 'IsQuestCommitted' else qid not in accepted and qid not in finished
                    conditions.append(dict(clause=clause.strip(), quest=qid,
                                           satisfied=not value if negated else value))
            gate = dict(prerequisites=prerequisites, other_condition=condition,
                conditions_at_normal_entry=conditions, parent_auto_accepted_in_snapshot=parent in accepted,
                mandatory_completed_at_entry=all(qid in finished for qid in mandatory),
                career=node.attrib['enCareer'], auto_accept=node.attrib['bAutoAccept'],
                auto_commit=node.attrib['bAutoCommit'], accept_npc=int(node.attrib['dwAcceptNpcID']),
                commit_npc=int(node.attrib['dwCommitNpcID']), accept_event=node.attrib['acceptEvent'])
            assert gate['mandatory_completed_at_entry'] and gate['parent_auto_accepted_in_snapshot']
            assert all(c['satisfied'] for c in conditions)
            assert gate['auto_accept'] == gate['auto_commit'] == 'true'
            assert gate['accept_npc'] == gate['commit_npc'] == 0
            gate['zero_restrictions'] = {name: node.attrib[name] for name in
                ('nMinLevel', 'nLevel', 'nMaxLevel', 'dwMapIdConditon', 'dwAreaIdCondition')}
            assert set(gate['zero_restrictions'].values()) == {'0'}
            rows[str(parent)] = dict(name=node.attrib['szStepName'], source_row=span(raw, old['offset']),
                children=old['children'], acceptance=gate)
            for request, saved in zip(requests, old['requests'], strict=True):
                attrs = request.attrib
                index = int(attrs['requestIndex'])
                stage = carriers[index]
                actual, = story.SCHOOL_TARGETS[stage]
                assert actual == school['stages'][str(stage)]['targets'][0]
                assert [attrs['nGoalParam3'], attrs['nGoalParam4'], attrs['nGoalParam5']] == ['0', '0', '']
                expected = dict(index=index, kind=attrs['enumGoal'], target=int(attrs['dwGoalParam1']),
                                second=int(attrs['nGoalParam2']))
                trace = re.fullmatch(r'.*\[Path(Npc|Area),([^,]+),(\d+),(\d+)\].*', attrs['szTraceText'])
                details = {}
                if trace:
                    kind, name, mid, instance = trace.groups()
                    mid, instance = int(mid), int(instance)
                    details['trace'] = dict(kind=kind, name=name, map_id=mid, instance=instance)
                    if expected['kind'] in ('QRT_NPC_TALK', 'QRT_ENTER_AREA'):
                        expected['instance'] = instance
                        expected['map_id'] = mid
                    if expected['kind'] == 'QRT_NPC_TALK':
                        expected['name'] = name
                        details['formal_talk_pair'] = list(story.TALKS[stage][index])
                        assert details['formal_talk_pair'] == [expected['target'], instance]
                    elif expected['kind'] == 'QRT_ENTER_AREA':
                        rows_for_area = [r for r in geometry['maps'][str(mid)]['rows']
                                         if r['area_id'] == expected['second']]
                        area, = rows_for_area
                        entry = next(s for s in geometry['sources'] if s['map_id'] == mid)
                        relative = (Path('static/identity') / entry['file']).as_posix()
                        if mid not in area_sources:
                            inputs[relative] = (ROOT / relative).read_bytes()
                            area_raw = inputs[relative]
                            assert digest(area_raw) == entry['sha256']
                            area_sources[mid] = dict(path=(ROOT / relative).as_posix(),
                                sha256=digest(area_raw), resource=entry)
                        area_raw = inputs[relative]
                        fragment, = [m for m in re.finditer(rb'<m_vecArea\b[^<>]*/>', area_raw)
                                     if element(m.group()).attrib == area['raw']]
                        assert area['instance_id'] == instance
                        expected.update(x=area['x'], y=area['y'], layer=int(area['raw']['AlignedLayer']))
                        details['original_area'] = dict(**area, evidence=span(fragment.group(), fragment.start()),
                                                        file=(ROOT / relative).as_posix())
                actual_fields = dict(actual, map_id=actual.get('map_id', story.SCHOOL_MAPS[stage]))
                changes = [dict(field=key, source=value, current=actual_fields.get(key))
                           for key, value in expected.items() if actual_fields.get(key) != value]
                differences.extend(dict(parent=parent, stage=stage, **change) for change in changes)
                targets.append(dict(parent=parent, stage=stage, original=attrs,
                    source_request={key: saved[key] for key in ('offset', 'end_offset', 'sha256')},
                    expected=expected, current=dict(actual_fields), comparison=changes, **details))
    assert expected_path == window
    assert len(targets) == 10 and len(set(t['stage'] for t in targets)) == 10
    assert not any(t['expected']['kind'] in story.KILL_TARGETS for t in targets)
    scene_map, scene = story.BY_QUEST[26005]
    assert scene.event == 18586
    links = {
        'talk_identity': link('story_opening.py', "target != (point['template_id'], point['instance_id'])", inputs),
        'area_membership': link('story_opening.py', "area_catalog().contains(t['target'], t['second'], sample['physical_position'])", inputs),
        'wait_threshold': link('story_opening.py', "reached = self.quick.clock() >= row['since']+t['target']", inputs),
        'only_current_stage': link('story_opening.py', "or qid != row['quest']):", inputs),
        'path_transition': link('story_opening.py', "following = qid if terminal else path[path.index(qid)+1]", inputs),
        'career_handoff': link('story_opening.py', "path = SCHOOL_PATHS[quick.role['career']]", inputs),
        'original_event_lock': link('story_opening.py', "if qid in EVENT_END and row['bits'] != EVENT_END[qid]", inputs),
        'explicit_accept_cancel_refusal': link('story_opening.py', "raise ValueError('当前开场任务已自动接取')", inputs),
        'event_owner': link('story_places.py', 'Tour(26005,517286,18586', inputs),
    }
    after = {name: digest((ROOT / name).read_bytes()) for name in inputs}
    assert all(after[name] == digest(raw) for name, raw in inputs.items()), '输入并发更新；保留历史后重验'
    return dict(schema='story-conglong-objective-source-audit-v1', canonical=ROOT.as_posix(),
        audited_at=datetime.now().astimezone().isoformat(), career=10,
        scope=dict(parent_order=parents, stages=window, excluded_public_entry=25093,
            excluded=['九华共同前缀', '条件补技2622', '25093起公共后续', '18586内部战斗/成功图的再次复原']),
        source=dict(path=source_path.as_posix(), reused_audit=(ROOT / ROUTE).as_posix(),
            exact_row_reads=3, total_bytes_read=byte_count, full_pack_scan=False,
            range_end_semantics='exclusive byte offset', area_sources=area_sources),
        rows=rows, targets=targets, runtime_links=links,
        summary=dict(parent_rows=3, child_objectives=10,
            goal_counts=dict(Counter(t['expected']['kind'] for t in targets)),
            kill_objectives=0, differences=differences, difference_count=len(differences),
            acceptance_conditions_satisfied_on_formal_path=True,
            conclusion='本次目标字段及正常路径接取前置0差异。' if not differences else '存在字段差异；须结合定点失败证据交父级。'),
        event_boundary=dict(stage=26005, event=18586, map_id=scene_map, plane=scene.plane,
            completion=story.EVENT_END[26005], success_not_replayed=True,
            observation='原事件目标与已登记事件拥有者一致；保留完成锁，不以进区、等待或通用协议替代原事件成功。'),
        integration_draft=dict(needed=bool(differences), patches=[], applied=False),
        input_snapshots={name: dict(size_bytes=len(raw), sha256=digest(raw)) for name, raw in inputs.items()},
        validation=dict(input_hashes_unchanged=True, source_row_hashes_verified=3,
            request_hashes_verified=10, child_hashes_verified=10, area_source_hashes_verified=2,
            gameplay_prefix_replayed=False, production_files_written=[], shared_catalog_written=False,
            shared_progress_written=False, real_save_access=False, game_started=False,
            game_restarted=False, game_injected=False, subagents_used=False,
            evidence_type='原资源定点读取+正式运行表/路径；运行边界另由专属TestCase实测'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write-audit', action='store_true')
    args = parser.parse_args()
    report = build_audit()
    if args.write_audit:
        with OUTPUT.open('x', encoding='utf8', newline='\n') as output:
            output.write(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report['summary'], ensure_ascii=False, indent=2))
    raise SystemExit(bool(report['summary']['differences']))
