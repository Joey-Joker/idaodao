"""仅重读既有审计定位的少林19父任务及一个AreaCfg，不扫描归档。"""
import argparse
from collections import Counter
import contextlib
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import time
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUTPUT = ROOT / 'static/story_shaolin_objective_source_audit.json'


def load(path):
    return json.loads((ROOT / path).read_text('utf8'))


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def build_report():
    import story_opening as main
    old = load('static/story_modern_careers_route_source_audit.json')
    scope = old['careers']['6']
    geometry = load('static/identity/fishing_geometry_catalog.json')
    area_source = next(r for r in geometry['sources'] if r['map_id'] == 10034)
    area_path = ROOT / 'static/identity' / Path(area_source['file'])
    area_bytes = area_path.read_bytes()
    assert digest(area_bytes) == area_source['sha256']
    area_xml = ET.fromstring(area_bytes.replace(b'[XlsProp]', b'XlsProp'))
    source_areas = {int(r.attrib['InstanceID']): r.attrib for r in area_xml.iter('m_vecArea')
                    if 'InstanceID' in r.attrib}
    findings, objectives, parents = [], [], []
    verified = dict(parent_ranges=0, request_ranges=0, child_ranges=0, bytes_read=0)
    with Path(old['source']['path']).open('rb') as stream:
        for parent in scope['source_parent_order']:
            original = old['quests'][str(parent)]
            stream.seek(original['offset'])
            raw = stream.read(original['end_offset'] - original['offset'])
            assert digest(raw) == original['sha256'], parent
            verified['parent_ranges'] += 1
            verified['bytes_read'] += len(raw)
            node = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
            assert int(node.attrib['dwQuestID']) == parent
            for category, counter in (('requests', 'request_ranges'), ('children', 'child_ranges')):
                for record in original[category]:
                    fragment = raw[record['offset'] - original['offset']:record['end_offset'] - original['offset']]
                    assert digest(fragment) == record['sha256']
                    verified[counter] += 1
            children = main.STAGES.get(parent, ())
            actual = [(stage, target) for stage in (*children, parent)
                      for target in main.SCHOOL_TARGETS[stage]]
            used = set()
            for request in original['requests']:
                fields = request['attributes']
                index = int(fields['requestIndex'])
                matches = [(stage, target) for stage, target in actual if target['index'] == index]
                assert len(matches) == 1, (parent, index, matches)
                stage, target = matches[0]
                used.add((stage, index))
                expected = [fields['enumGoal'], int(fields['dwGoalParam1']), int(fields['nGoalParam2'])]
                observed = [target['kind'], target['target'], target['second']]
                difference = []
                if expected != observed:
                    difference.append(dict(field='goal_parameters', expected=expected, actual=observed))
                path_match = re.search(r'\[Path(?:Npc|Mon|Area|Ent),[^,]*,(\d+),(\d+)\]', fields['szTraceText'])
                traced = dict(map=int(path_match[1]), instance=int(path_match[2])) if path_match else None
                if traced and main.SCHOOL_MAPS[stage] != traced['map']:
                    difference.append(dict(field='map', expected=traced['map'], actual=main.SCHOOL_MAPS[stage]))
                if traced and fields['enumGoal'] == 'QRT_NPC_TALK' and target.get('instance') != traced['instance']:
                    difference.append(dict(field='npc_instance', expected=traced['instance'], actual=target.get('instance')))
                region = None
                if fields['enumGoal'] == 'QRT_ENTER_AREA':
                    exact = source_areas[traced['instance']]
                    selected = [r for r in geometry['maps']['10034']['rows']
                                if r['area_id'] == int(fields['nGoalParam2']) and r['instance_id'] == traced['instance']]
                    assert len(selected) == 1 and selected[0]['raw'] == exact
                    row = selected[0]
                    expected_region = dict(shape=exact['AreaType'], x=int(exact['PosX']), y=int(exact['PosY']))
                    if exact['AreaType'] == 'AREA_SHAPE_CIRCLE':
                        expected_region['radius'] = int(float(exact['LRange']))
                    else:
                        expected_region.update(half_x=int(float(exact['LWidth'])), half_y=int(float(exact['LHeight'])))
                    if 'region' in target and target['region'] != expected_region:
                        difference.append(dict(field='region', expected=expected_region, actual=target['region']))
                    layer = int(exact['AlignedLayer'])
                    if target.get('layer') != layer:
                        difference.append(dict(field='layer', expected=layer, actual=target.get('layer')))
                    region = dict(area_id=row['area_id'], instance=row['instance_id'],
                                  geometry=expected_region, layer=layer,
                                  runtime_resolver='target.region' if 'region' in target else 'area_catalog().contains(map, area_id, physical_position)')
                record = dict(parent=parent, source_index=index, runtime_stage=stage,
                              source_range={k: request[k] for k in ('offset', 'end_offset', 'sha256')},
                              original=expected, runtime=observed, trace=traced, region=region,
                              unused_original_parameters={k: fields[k] for k in ('nGoalParam3', 'nGoalParam4', 'nGoalParam5')},
                              after=target.get('after', []), differences=difference)
                objectives.append(record)
                findings.extend(dict(parent=parent, stage=stage, index=index, **d) for d in difference)
            extra = [(stage, target['index']) for stage, target in actual if (stage, target['index']) not in used]
            if extra:
                findings.append(dict(parent=parent, field='extra_runtime_targets', actual=extra))
            first = children[0] if children else parent
            progress = dict(quest=first, bits=0, since=1000, receipt=[], route=6)
            _, completed = main.rows(progress, 1, 1000)
            pre = original['prerequisites']
            required = pre['dwForwardQuestsIdArray']
            alternatives = pre['dwAnyForwardQuestsIdArray']
            prereq_ok = all(q in completed for q in required) and (not alternatives or bool(set(alternatives) & completed))
            if not prereq_ok:
                findings.append(dict(parent=parent, field='accept_prerequisites', original=pre, runtime_completed=sorted(completed)))
            parents.append(dict(quest=parent, first_stage=first, source_range={k: original[k] for k in ('offset', 'end_offset', 'sha256')},
                accept={k: node.attrib[k] for k in ('bAutoAccept', 'dwAcceptNpcID', 'enCareer', 'nMinLevel', 'nMaxLevel', 'dwAreaIdCondition', 'otherCondition', 'acceptEvent')},
                prerequisites=pre, runtime_prerequisites_satisfied=prereq_ok,
                runtime_completion_prerequisites=[q for q in (*required, *alternatives) if q in completed]))
    input_paths = ('static/story_modern_careers_route_source_audit.json', 'static/story_school_openings.json',
                   'static/story_shaolin.json', 'static/identity/fishing_geometry_catalog.json',
                   'story_opening.py', 'story_places.py', 'native_world_npcs.py',
                   'static/probe_story_shaolin_objective_source.py', 'static/test_story_shaolin_objective_source.py')
    return dict(schema='story_shaolin_objective_source/v1', date='2026-11-26', canonical=ROOT.as_posix(),
        conclusion='本轮定点核对19个少林初始父任务、41项目标，NPC ID/实例、击杀对象与20/2次数、原区域/层号、四项等待25/5/15/15秒及当前主线accept前置均无参数错配：实质缺陷0项，未制作生产补丁。',
        scope=dict(career=6, parents=scope['source_parent_order'], endpoint=25093,
                   exact_existing_source_ranges_only=True, archives_scanned=0, reward_audit=False,
                   production_files_written=[], old_audits_written=[], shared_progress_written=False),
        source=dict(table=old['source']['path'], verification=verified,
                    area={k: area_source[k] for k in ('path', 'archive', 'frame', 'bytes', 'sha256', 'file')}),
        objective_count=len(objectives), objective_kinds=dict(Counter(r['original'][0] for r in objectives)),
        parents=parents, objectives=objectives, parameter_differences=findings,
        substantive_defect_count=len(findings), patch_draft=None,
        known_representation_limits=[
            '25082/25084/25089/25091的原子桥段部分折入父目标；沿用既有审计，不把桥段ID表示差异重复报作参数缺陷。',
            'accept为单主线游标、有效门派route与已验证存档前缀，不是原通用多任务accept脚本引擎。25091的排他otherCondition保留原文；本轮不宣称对任意混合任务状态等价。',
            'QRT_COMPLETE_EVENT只核对原事件ID/映射；不证明缺失的Designer成功guard，不用位置、击杀数、等待或通用协议代替原事件成功。',
            '短回归使用正式WorldNpcs与TerrainBridge.receive、临时PurchaseStore；NPC manifest仅取本范围正式目标，地形physical1000/wire500为模拟payload。计数probe调用credit_school_kill边界，不声称本轮执行完整战斗或全NPC实机场景。',
            '本门初始范围止于25093首次公共合流，不延伸后续共享章节。'],
        input_snapshots=[dict(path=p, sha256=digest((ROOT / p).read_bytes())) for p in input_paths])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    report = build_report()
    if args.check:
        saved = json.loads(OUTPUT.read_text('utf8'))
        saved.pop('regression')
        saved.pop('regression_history', None)
        assert saved == report
        print('PASS: exact source ranges and runtime objective parameters match saved audit')
        return
    from static.test_story_shaolin_objective_source import ShaolinObjectiveSourceTests
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ShaolinObjectiveSourceTests)
    log = io.StringIO()
    start = time.perf_counter()
    with contextlib.redirect_stdout(log):
        result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    report['regression'] = dict(command='E:/Python315/python.exe -B static/probe_story_shaolin_objective_source.py --write',
        test_case='static.test_story_shaolin_objective_source.ShaolinObjectiveSourceTests',
        tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
        passed=result.wasSuccessful(), elapsed_seconds=round(time.perf_counter() - start, 3),
        log=log.getvalue(), whole_opening_suite_run=False, fresh_chain_rerun=False,
        game_started=False, injected=False, real_saves_accessed=False)
    if args.write:
        if OUTPUT.exists():
            previous = json.loads(OUTPUT.read_text('utf8'))
            report['regression_history'] = [*previous.get('regression_history', []), previous['regression']]
        OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(log.getvalue(), end='')
    print(json.dumps(dict(defects=report['substantive_defect_count'], objectives=report['objective_count'],
                          tests=result.testsRun, passed=result.wasSuccessful()), ensure_ascii=False))
    if not result.wasSuccessful():
        raise SystemExit(1)


if __name__ == '__main__':
    main()
