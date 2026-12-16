"""只读六章既有偏移及三份保留AreaCfg；输出五毒/神刀目标参数证据。"""
from collections import Counter
import copy
from datetime import datetime
import difflib
import hashlib
import json
from math import prod, trunc
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import xml.etree.ElementTree as ET

from static.audit_story_career_modern_bridge import FORWARD, HEADER, REQUEST_HEADER, ROW, attrs
from static.audit_story_wudu_shendao_routes import VALUES

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'static/story_wudu_shendao_objective_source_audit.json'
PATCH = ROOT / 'tmp/story_wudu_shendao_objective_source_fix.patch'
SCHOOL = ROOT / 'static/story_school_openings.json'
CHAPTERS = (1241, 1242, 1243, 1361, 1362, 1363)
PRECONDITIONS = ('nMinLevel', 'nLevel', 'nMaxLevel', 'enCareer', 'otherCondition',
                 'dwMapIdConditon', 'dwAreaIdCondition', 'nCountdown', 'nWithinMap', 'nWithinArea')
NPC_TRACE = re.compile(r'\[PathNpc(?:Layer)?,[^,]+,(\d+),(\d+)(?:,(\d+))?\]')


def normalized_area(fields):
    row = dict(shape=fields['AreaType'], x=int(fields['PosX']), y=int(fields['PosY']))
    if row['shape'] == 'AREA_SHAPE_CIRCLE':
        row['radius'] = int(float(fields['LRange']))
    else:
        assert row['shape'] == 'AREA_SHAPE_RECTANGLE'
        row.update(half_x=int(float(fields['LHeight'])), half_y=int(float(fields['LWidth'])))
    return row


def build_audit():
    import story_opening as main
    from identity_fishing_regions import contains_row

    prior = json.loads((ROOT / 'static/story_wudu_shendao_route_source_audit.json').read_text('utf8'))
    schools = json.loads(SCHOOL.read_text('utf8'))
    catalog = json.loads((ROOT / 'static/identity/fishing_geometry_catalog.json').read_text('utf8'))
    groups, parents, requests, findings = {}, [], [], []
    with Path(prior['source']['table']).open('rb') as stream:
        for chapter in CHAPTERS:
            span = prior['source']['groups'][str(chapter)]
            stream.seek(span['offset'])
            raw = stream.read(span['end_offset'] - span['offset'])
            assert hashlib.sha256(raw).hexdigest() == span['sha256'], chapter
            groups[str(chapter)] = {k: span[k] for k in ('offset', 'end_offset', 'sha256')}
            career = 5 if chapter < 1300 else 8
            school = schools[str(career)]
            source_order = prior['careers'][str(career)]['source_parent_order']
            projected_path = [q for q in main.SCHOOL_PATHS[career] if q in source_order]
            for match in ROW.finditer(raw):
                header = attrs(HEADER.match(match[0])[0])
                qid = int(header['dwQuestID'])
                source = prior['source']['quests'][str(qid)]
                assert span['offset'] + match.start() == source['offset']
                assert hashlib.sha256(match[0]).hexdigest() == source['sha256']
                forwards = [dict(field=f[1].decode(), quest=int(v[1]))
                            for f in FORWARD.finditer(match[0]) for v in VALUES.finditer(f[2]) if int(v[1])]
                previous = projected_path[projected_path.index(qid) - 1]
                expected_forward = [dict(field='dwForwardQuestsIdArray', quest=previous)]
                if forwards != expected_forward:
                    findings.append(dict(kind='parent_prerequisite', parent=qid,
                                         source=forwards, runtime_previous_parent=previous))
                parent = dict(career=career, quest=qid, name=header['szStepName'],
                              offset=source['offset'], end_offset=source['end_offset'],
                              sha256=source['sha256'], original_prerequisites=forwards,
                              runtime_previous_parent=previous,
                              original_conditions={k: header[k] for k in PRECONDITIONS})
                parents.append(parent)
                owners = {i: child['quest'] for child in source['children'] for i in child['request_indices']}
                for req in REQUEST_HEADER.finditer(match[0]):
                    fields = attrs(req[0]); index = int(fields['requestIndex'])
                    stage = qid if school['stages'][str(qid)]['targets'] else owners[index]
                    target = next(t for t in school['stages'][str(stage)]['targets'] if t['index'] == index)
                    entry = dict(career=career, parent=qid, stage=stage, index=index,
                                 offset=source['offset'] + req.start(),
                                 end_offset=source['offset'] + req.end(),
                                 sha256=hashlib.sha256(req[0]).hexdigest(), source=fields,
                                 runtime=copy.deepcopy(target))
                    actual = [target['kind'], target['target'], target['second']]
                    expected = [fields['enumGoal'], int(fields['dwGoalParam1']), int(fields['nGoalParam2'])]
                    if actual != expected:
                        findings.append(dict(kind='goal_parameters', parent=qid, index=index,
                                             source=expected, runtime=actual))
                    if fields['enumGoal'] == 'QRT_NPC_TALK':
                        trace = NPC_TRACE.search(fields['szTraceText'])
                        assert trace, (qid, index)
                        entry['npc_trace'] = dict(map=int(trace[1]), instance=int(trace[2]),
                                                  layer=None if trace[3] is None else int(trace[3]))
                        if (target['instance'] != int(trace[2]) or main.SCHOOL_MAPS[stage] != int(trace[1])
                                or trace[3] is not None and target['layer'] != int(trace[3])):
                            findings.append(dict(kind='npc_instance', parent=qid, index=index,
                                                 source=entry['npc_trace'], runtime=target))
                    requests.append(entry)

    area_files, area_rows = {}, {}
    area_requests = [r for r in requests if r['source']['enumGoal'] == 'QRT_ENTER_AREA']
    for map_id in sorted({r['runtime']['target'] for r in area_requests}):
        source = next(s for s in catalog['sources'] if s['map_id'] == map_id)
        path = ROOT / 'static/identity' / source['file']
        raw = path.read_bytes()
        assert len(raw) == source['bytes'] and hashlib.sha256(raw).hexdigest() == source['sha256']
        area_files[str(map_id)] = dict(source, retained_path=str(path))
        for match in re.finditer(rb'<m_vecArea\s+[^<>]*/>', raw):
            fields = ET.fromstring(match[0]).attrib
            if 'AreaID' in fields:
                area_rows.setdefault((map_id, int(fields['AreaID'])), []).append(dict(
                    offset=match.start(), end_offset=match.end(),
                    line=raw.count(b'\n', 0, match.start()) + 1,
                    sha256=hashlib.sha256(match[0]).hexdigest(), raw=fields,
                    normalized=normalized_area(fields)))
    for entry in area_requests:
        target = entry['runtime']; key = (target['target'], target['second'])
        rows = area_rows[key]
        original = [dict(r, layer=int(r['raw']['AlignedLayer'])) for r in rows]
        entry['area_source'] = original
        retained = [r for r in catalog['maps'][str(key[0])]['rows'] if r['area_id'] == key[1]]
        assert len(retained) == len(rows)
        for row, stored in zip(rows, retained, strict=True):
            assert row['raw'] == stored['raw']
            assert all(stored[k] == v for k, v in row['normalized'].items())
        assert all(r['layer'] == target['layer'] for r in original)
        if 'region' in target:
            assert len(rows) == 1
            expected = rows[0]['normalized']
            delta = {k: dict(source=v, runtime=target['region'][k])
                     for k, v in expected.items() if v != target['region'][k]}
            if delta:
                position = ((283918.25, 51538, 15769) if entry['parent'] == 36019
                            else (279574, 24193, 17412))
                findings.append(dict(kind='area_scalar_conversion', parent=entry['parent'],
                                     stage=entry['stage'], index=entry['index'], map=key[0], area=key[1],
                                     fields=delta, source_area=original[0], witness_position=position,
                                     source_contains=contains_row(expected, position),
                                     runtime_contains=contains_row(target['region'], position)))

    counts = dict(Counter(r['source']['enumGoal'] for r in requests))
    assert len(parents) == 50 and len(requests) == 93
    return dict(schema='wudu-shendao-objective-source-audit-v1',
                audited_at=datetime.now().astimezone().isoformat(), workspace=str(ROOT),
                scope='五毒1241/1242/1243、神刀1361/1362/1363；只读既有精确偏移和三份保留AreaCfg。',
                excluded=['已修40项after', '已知54子ID折叠', '50父奖励和39604/39605/39614差异',
                          '事件内部checkpoint/战斗成功条件扩审'],
                evidence_boundary='source与定点目标判定回归；不计fresh或游戏战斗验收。前置仅比较原父链投影，不声称子ID恢复。',
                source=dict(table=prior['source']['table'], groups=groups,
                            table_bytes_read=sum(v['end_offset'] - v['offset'] for v in groups.values()),
                            area_files=area_files, native=catalog['native'], native_scope=catalog['scope']),
                position_sample_contract=dict(receiver='npc_terrain.py:231-245',
                    refresh='native_world_npcs.py:464-473',
                    evidence='physical_position允许有限小数；position必须等于逐轴截断后的原整数wire坐标。定点样本经真实接收/refresh再交school_poll。'),
                coverage=dict(parents=50, wudu_parents=24, shendao_parents=26, requests=93, goals=counts,
                              npc_instances=43, area_targets=13, kill_targets=17, wait_targets=2,
                              original_parent_prerequisites=50),
                parents=parents, requests=requests, findings=findings,
                scalar_or_npc_or_parent_differences=sum(f['kind'] != 'area_scalar_conversion' for f in findings),
                runtime_sha256={name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                                for name in ('story_opening.py', 'static/story_school_openings.json',
                                             'static/test_story_opening.py', 'identity_fishing_regions.py',
                                             'npc_terrain.py', 'native_world_npcs.py')},
                shared_production_written=[], verification=None)


def area_poll_probe(stage, index, position, *, region=None, layer=0, map_id=None, route=None):
    """真实school_poll+临时Store的单目标检查点；未回放之前章节。"""
    import story_opening as main
    from native_purchase_store import PurchaseStore
    from npc_terrain import TerrainBridge
    from native_world_npcs import WorldNpcs

    career = route if str(stage) in main.SHARED_STAGES else main.SCHOOL_OF[stage]
    targets = copy.deepcopy(main.SCHOOL_TARGETS[stage])
    slot = next(i for i, t in enumerate(targets) if t['index'] == index)
    target = targets[slot]
    if region is not None:
        target['region'] = region
    bits = sum((main.SCHOOL_RADICES[stage][i] - 1) * prod(main.SCHOOL_RADICES[stage][:i])
               for i in target.get('after', ()))
    path = main.SCHOOL_PATHS[career]
    row = dict(quest=stage, bits=bits, since=1000, receipt=[
        'a' * 32 + '.' + format(q, '064x') for q in path[:path.index(stage)] if q in main.PAID])
    if str(stage) in main.SHARED_STAGES:
        row['route'] = career
    with tempfile.TemporaryDirectory(prefix='wudu_shendao_objective_', dir=ROOT / 'tmp') as directory:
        store = PurchaseStore(Path(directory) / 'isolated_actor.json', 900000000000005 + career, {})
        state = copy.deepcopy(store.state); state.story_opening = row; store._commit(state)
        before = copy.deepcopy(store.state); saved = store.path.read_bytes()
        current_map = target['target'] if map_id is None else map_id
        scene = 'b' * 32
        terrain = TerrainBridge(clock=lambda: 1000)
        terrain.activate(scene, store.actor, current_map)  # 未绑定sender，仅隔离的接收边界。
        sample = dict(kind='npc_player_sample', scene=scene, actor=str(store.actor), map_id=current_map,
                      position=[trunc(position[0]), trunc(position[1]), trunc(position[2] / 2), layer],
                      physical_position=list(position), z_factor=2)
        assert terrain.receive(sample), '定点样本必须通过真实TerrainBridge接收契约'
        npcs = SimpleNamespace(map_id=current_map, terrain=terrain, scene=scene, owner=store.actor,
                               ready=True, position=tuple(sample['position']), physical_position=None)
        npcs._refresh_native_position = lambda: WorldNpcs._refresh_native_position(npcs)
        quick = SimpleNamespace(c=SimpleNamespace(npcs=npcs), mall=SimpleNamespace(store=store, actor=store.actor),
                                clock=lambda: 1000)
        story = main.StoryOpening(quick)
        with patch.dict(main.SCHOOL_TARGETS, {stage: targets}):
            packets = story.school_poll(store.state.story_opening)
            advanced = main.school_counts(stage, store.state.story_opening['bits'])[slot]
            duplicate = story.school_poll(store.state.story_opening)
        restored = PurchaseStore(store.path, store.actor, store.policies).state
        return dict(stage=stage, index=index, position=position, before_bits=bits,
                    after_bits=store.state.story_opening['bits'], advanced=advanced,
                    opcodes=[int.from_bytes(p[4:8], 'big') for p in packets],
                    duplicate_opcodes=[int.from_bytes(p[4:8], 'big') for p in duplicate],
                    persisted=restored.story_opening == store.state.story_opening,
                    save_unchanged=store.path.read_bytes() == saved,
                    sample_boundary_accepted=True,
                    rewards_unchanged=(restored.wallets == before.wallets and
                                       restored.actor_experience == before.actor_experience and
                                       restored.story_opening['receipt'] == before.story_opening['receipt']))


def patch_text(audit):
    before = SCHOOL.read_text('utf8')
    after = before
    for finding in audit['findings']:
        if finding['kind'] != 'area_scalar_conversion':
            continue
        for field, values in finding['fields'].items():
            old = json.dumps(field) + ': ' + str(values['runtime'])
            new = json.dumps(field) + ': ' + str(values['source'])
            # 此次三个小数只出现于各自目标；数量不符时拒绝生成不确定补丁。
            assert after.count(old) == 1, old
            after = after.replace(old, new, 1)
    return ''.join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                      fromfile='a/static/story_school_openings.json',
                                      tofile='b/static/story_school_openings.json'))


if __name__ == '__main__':
    import sys
    audit = build_audit()
    if '--write' in sys.argv:
        assert not OUTPUT.exists() and not PATCH.exists(), '保留已有审计历史，禁止覆盖'
        PATCH.write_text(patch_text(audit), encoding='utf8')
        OUTPUT.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps(dict(coverage=audit['coverage'], new_findings=[
        {k: f[k] for k in ('kind', 'parent', 'index', 'area', 'fields') if k in f}
        for f in audit['findings']]), ensure_ascii=False, indent=2))
