"""长生四父非奖励目标原行审计；不导入剧情控制器或接触Store。"""
import argparse
import ast
from collections import Counter
from copy import deepcopy
import difflib
import hashlib
import json
from pathlib import Path
import re
from types import SimpleNamespace
import xml.etree.ElementTree as ET

from identity_fishing_regions import RegionCatalog, contains_row

ROOT = Path(__file__).resolve().parents[1]
ROUTE = 'static/story_modern_careers_route_source_audit.json'
PRIOR = 'static/story_modern_careers_reward_source_audit.json'
CATALOG = 'static/story_school_openings.json'
GEOMETRY = 'static/identity/fishing_geometry_catalog.json'
WORLD_INDEX = 'static/world_mobs/source_inventory.json'
OUTPUT = ROOT / 'static/story_changsheng_objective_source_audit.json'
DRAFT = ROOT / 'static/story_changsheng_objective_source.patch'
PARENTS = (28, 3420, 3421, 25111)
AREA_FILES = {
    10091: 'static/identity/fishing_regions/map10091_AreaCfg.xml_204772401.bin',
    10034: 'static/identity/fishing_regions/map10034_AreaCfg.xml_270782636.bin',
}
NPC_FILE = 'static/world_mobs/map10034_MonsterPointConfig_257589536.bin'
FORWARD = ('dwForwardQuestsIdArray', 'dwAnyForwardQuestsIdArray',
           'dwForwardAcceptQuestsIdArray', 'dwForwardUnAcceptQuestsIdArray',
           'dwForwardAcceptNoCommitQuestsIdArray')
ACCEPT_FIELDS = ('enCareer', 'nMinLevel', 'nLevel', 'nMaxLevel', 'dwAcceptNpcID',
                 'dwCommitNpcID', 'dwMapIdConditon', 'dwAreaIdCondition',
                 'bAutoAccept', 'bAutoCommit', 'bValidOr', 'otherCondition', 'acceptEvent')
INPUTS = (ROUTE, PRIOR, CATALOG, GEOMETRY, WORLD_INDEX, 'story_opening.py',
          'story_places.py', 'story_dungeon.py', 'identity_fishing_regions.py',
          *AREA_FILES.values(), NPC_FILE)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def element(raw):
    return ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))


def original_area_gate(target, area, layer, *, position=None):
    """执行当前school_poll原ENTER_AREA分支；样本仅在内存，无协议或提交。"""
    text = (ROOT / 'story_opening.py').read_text(encoding='utf-8')
    tree = ast.parse(text)
    method, = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'school_poll']
    branch, = [n for n in ast.walk(method) if isinstance(n, ast.If)
               and ast.unparse(n.test) == "t['kind'] == 'QRT_ENTER_AREA'"]
    physical = position or (int(area['PosX']), int(area['PosY']), int(area['PosZ']))
    sample = dict(position=(*physical, layer), physical_position=physical)
    world = SimpleNamespace(map_id=target['target'], position=sample['position'],
                            _refresh_native_position=lambda: sample)
    region = dict(shape=area['AreaType'], x=int(area['PosX']), y=int(area['PosY']),
                  radius=float(area['LRange']), half_x=float(area['LWidth']),
                  half_y=float(area['LHeight']), raw=area)
    regions = RegionCatalog.__new__(RegionCatalog)
    regions._by_id = {(target['target'], int(area['AreaID'])): [region]}
    body = [ast.Assign(targets=[ast.Name(id='reached', ctx=ast.Store())], value=ast.Constant(False)),
            ast.For(target=ast.Name(id='_', ctx=ast.Store()),
                    iter=ast.Tuple(elts=[ast.Constant(0)], ctx=ast.Load()),
                    body=deepcopy(branch.body), orelse=[])]
    program = ast.fix_missing_locations(ast.Module(body=body, type_ignores=[]))
    ns = dict(t=target, c=SimpleNamespace(npcs=world), area_catalog=lambda: regions,
              contains_row=contains_row)
    exec(compile(program, 'story_opening.py:original-enter-area-branch', 'exec'), ns)
    return bool(ns['reached'])


def patch_text(catalog_text, school):
    corrected = json.loads(catalog_text)
    old = catalog_text
    for qid in (17953, 17955):
        expected = deepcopy(school['stages'][str(qid)])
        assert expected['targets'][0]['layer'] in (0, 1)
        expected['targets'][0]['layer'] = 0
        corrected['12']['stages'][str(qid)] = expected
        marker = f'      "{qid}": {{'
        assert old.count(marker) == 1
        start = old.index(marker)
        end = old.index('\n      }', start)
        fragment = old[start:end]
        assert fragment.count('"layer": ') == 1
        old = old[:start] + fragment.replace('"layer": 1', '"layer": 0') + old[end:]
    assert json.loads(old) == corrected
    return ''.join(difflib.unified_diff(catalog_text.splitlines(True), old.splitlines(True),
                   fromfile='a/static/story_school_openings.json',
                   tofile='b/static/story_school_openings.json', n=3))


def audit():
    inputs = {name: (ROOT / name).read_bytes() for name in INPUTS}
    route, prior = json.loads(inputs[ROUTE]), json.loads(inputs[PRIOR])
    school = json.loads(inputs[CATALOG])['12']
    assert tuple(prior['careers']['12']['parent_order']) == PARENTS
    assert (school['quest'], school['first'], *school['following']) == PARENTS
    source_path = Path(route['source']['path'])
    geo = json.loads(inputs[GEOMETRY])
    area_sources = {mid: next(x for x in geo['sources'] if x['map_id'] == mid) for mid in AREA_FILES}
    area_rows = {}
    for mid, name in AREA_FILES.items():
        assert digest(inputs[name]) == area_sources[mid]['sha256']
        assert len(inputs[name]) == area_sources[mid]['bytes']
        area_rows[mid] = {int(x.attrib['AreaID']): x.attrib for x in element(inputs[name]).find('m_vecArea')}
    world = json.loads(inputs[WORLD_INDEX])
    npc_source, = [x for x in world['rows'] if x['file'] == Path(NPC_FILE).name]
    assert digest(inputs[NPC_FILE]) == npc_source['sha256']
    npc_points = {int(x.attrib['InstanceID']): x.attrib for x in element(inputs[NPC_FILE]).find('PointCfg')}
    bindings = {mid: next(x for x in world['rows'] if x['map_id'] == mid) for mid in AREA_FILES}
    for mid, binding in bindings.items():
        expected_path = 'Data/Server/' + binding['root_dir'] + '/' + binding['config_subdir'] + '/AreaCfg.xml'
        assert expected_path == area_sources[mid]['path'].replace('\\', '/')
    parents, rows, gates, differences = {}, [], [], []
    read_bytes = 0
    with source_path.open('rb') as stream:
        for qid in PARENTS:
            ref = prior['rows'][str(qid)]['source_row']
            assert all(ref[k] == route['quests'][str(qid)][k] for k in ('offset', 'end_offset', 'sha256'))
            stream.seek(ref['offset'])
            raw = stream.read(ref['end_offset'] - ref['offset'])
            assert digest(raw) == ref['sha256']
            read_bytes += len(raw)
            original = element(raw)
            requests = original.findall('./request/request')
            children = original.findall('./vecQiaoduan/vecQiaoduan')
            child_ids = [int(c.attrib['nID']) for c in children]
            current = school['stages'][str(qid)]
            if current['children'] != child_ids:
                differences.append(dict(parent=qid, field='children', source=child_ids, current=current['children']))
            carriers = [(stage, target) for stage in (*current['children'], qid)
                        for target in school['stages'][str(stage)]['targets']]
            assert len(carriers) == len(requests)
            child_requests = {int(c.attrib['nID']): [int(x.attrib['v']) for x in c.findall('./vecRequestIndex/vecRequestIndex')]
                              for c in children}
            for request, (stage, target) in zip(requests, carriers, strict=True):
                a = request.attrib
                expected = dict(index=int(a['requestIndex']), kind=a['enumGoal'],
                                target=int(a['dwGoalParam1']), second=int(a['nGoalParam2']))
                assert int(a['nGoalParam3']) == int(a['nGoalParam4']) == 0 and not a['nGoalParam5']
                row_diffs = []
                for key, value in expected.items():
                    if target[key] != value:
                        row_diffs.append(dict(parent=qid, stage=stage, field=key, source=value, current=target[key]))
                if expected['index'] not in child_requests[stage]:
                    row_diffs.append(dict(parent=qid, stage=stage, field='child_request_assignment',
                                          source=child_requests[stage], current=expected['index']))
                original_ref = next(x for x in route['quests'][str(qid)]['requests']
                                    if x['attributes']['requestIndex'] == a['requestIndex'])
                request_raw = raw[original_ref['offset']-ref['offset']:original_ref['end_offset']-ref['offset']]
                assert digest(request_raw) == original_ref['sha256'] and element(request_raw).attrib == a
                row = dict(parent=qid, stage=stage, source_request=original_ref, source_target=expected,
                           current_target=target, differences=row_diffs)
                trace = re.fullmatch(r'\[(PathArea|PathNpc),([^,]+),(\d+),(\d+)\]', a['szTraceText'])
                if trace:
                    row['navigation'] = dict(kind=trace[1], map_id=int(trace[3]), instance=int(trace[4]),
                                             name=trace[2], is_success_contract=False)
                if expected['kind'] == 'QRT_ENTER_AREA':
                    mid, aid = expected['target'], expected['second']
                    area = area_rows[mid][aid]
                    row['original_area'] = area
                    row['area_source'] = dict(file=AREA_FILES[mid], **{k:v for k,v in area_sources[mid].items() if k!='file'})
                    for key, value in dict(instance=int(area['InstanceID']), x=int(area['PosX']),
                                           y=int(area['PosY']), layer=int(area['AlignedLayer'])).items():
                        if target[key] != value:
                            row_diffs.append(dict(parent=qid, stage=stage, field=key, source=value, current=target[key]))
                    original_layer = int(area['AlignedLayer'])
                    draft_target = dict(target, layer=original_layer)
                    gates.append(dict(stage=stage, map_id=mid, area_id=aid,
                        original_layer=original_layer, current_layer=target['layer'],
                        current_at_original_center=original_area_gate(target, area, original_layer),
                        draft_at_original_center=original_area_gate(draft_target, area, original_layer),
                        current_at_other_layer=original_area_gate(target, area, original_layer+1),
                        draft_at_other_layer=original_area_gate(draft_target, area, original_layer+1),
                        outside_rejected=not original_area_gate(draft_target, area, original_layer,
                            position=(int(area['PosX'])+float(area['LRange'])+1,int(area['PosY']),int(area['PosZ'])))))
                elif expected['kind'] == 'QRT_NPC_TALK':
                    assert trace[1] == 'PathNpc'
                    point = npc_points[int(trace[4])]
                    row['original_npc'] = point
                    row['npc_source'] = dict(file=NPC_FILE, **{k:v for k,v in npc_source.items() if k!='file'})
                    for key, value in dict(target=int(point['TypeId']), instance=int(point['InstanceID']),
                                           x=int(point['PosX']), y=int(point['PosY']),
                                           layer=int(point['AlignedLayer'])).items():
                        if target[key] != value:
                            row_diffs.append(dict(parent=qid, stage=stage, field=key, source=value, current=target[key]))
                    assert school['stages'][str(stage)]['map_id'] == int(trace[3]) == 10034
                rows.append(row)
                differences.extend(row_diffs)
            prerequisites = {field: [int(x.attrib['v']) for x in original.findall('./'+field+'/'+field)]
                             for field in FORWARD}
            assert prerequisites == route['quests'][str(qid)]['prerequisites']
            attrs = {k: original.attrib[k] for k in ACCEPT_FIELDS}
            parents[str(qid)] = dict(source_row=ref, name=original.attrib['szStepName'], acceptance=attrs,
                prerequisites=prerequisites, source_children=child_ids, child_request_assignment=child_requests,
                blocked_if_committed=[int(x) for x in re.findall(r'not\s+IsQuestCommitted\((\d+)\)', attrs['otherCondition'])],
                blocked_if_accepted=[int(x) for x in re.findall(r'IsQuestNotAccepted\((\d+)\)', attrs['otherCondition'])])
    tree = ast.parse(inputs['story_opening.py'].decode('utf-8'))
    school_poll, = [n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='school_poll']
    area_branch, = [n for n in ast.walk(school_poll) if isinstance(n,ast.If)
                   and ast.unparse(n.test)=="t['kind'] == 'QRT_ENTER_AREA'"]
    wait, = [n for n in ast.walk(school_poll) if isinstance(n,ast.If)
             and ast.unparse(n.test)=="t['kind'] == 'QRT_WAIT'"]
    assert ast.unparse(wait.body[0]) == "reached = self.quick.clock() >= row['since'] + t['target']"
    counts = Counter(r['source_target']['kind'] for r in rows)
    path = [s for q in PARENTS for s in (*school['stages'][str(q)]['children'], q)]
    places = ast.parse(inputs['story_places.py'].decode('utf-8'))
    scenes = {}
    for name in ('CHANGSHENG', 'QINGLIAN'):
        assignment, = [n for n in places.body if isinstance(n,ast.Assign)
                       and isinstance(n.targets[0],ast.Name) and n.targets[0].id==name]
        values = [ast.literal_eval(n) for n in assignment.value.args]
        assert isinstance(assignment.value.func,ast.Name) and assignment.value.func.id=='SchoolEvent'
        scenes[values[2]] = dict(name=name, quest=values[0], plane=values[1], event=values[2],
                                world=values[3], entrance=values[4], area=values[5], done=values[6],
                                file='story_places.py', line=assignment.lineno)
    for row in rows:
        if row['source_target']['kind']=='QRT_COMPLETE_EVENT':
            scene = scenes[row['source_target']['target']]
            assert scene['quest']==row['stage']
            row['current_scene'] = scene
    draft = patch_text(inputs[CATALOG].decode('utf-8').replace('\r\n','\n'), school)
    result = dict(schema='story-changsheng-objective-source-audit-v1', canonical=ROOT.as_posix(),
        scope=dict(career=12, parents=list(PARENTS), children=8, stage_order=path,
                   excluded_public_entry=25093, rewards_audited=False, gameplay_runs=0, store_access=False,
                   story_controller_imports=0, geometry_imports=['identity_fishing_regions'],
                   boundary='复用既有本门四父范围；不追查两个事件内部Common脚本、不扫描原包。'),
        source=dict(path=source_path.as_posix(), reused_route=ROUTE, reused_scope=PRIOR,
                    read_rows=len(PARENTS), read_bytes=read_bytes, map_bindings=bindings),
        parents=parents, objectives=rows, area_gate_probe=gates,
        runtime_contract=dict(wait_seconds=dict(stage=25339, seconds=15, line=wait.lineno, expression=ast.unparse(wait.body[0]),
                            note='原QRT_WAIT唯一15秒目标；不用于推断18941/18942事件成功。'),
            path=dict(file='story_opening.py', order=path, prerequisite_chain=[10,*PARENTS],
                      interpretation='原四父前置均由线性路径保证；25111排斥项不在career12该点的已交/已接集合内。'),
            acceptance_exclusion_limit='不虚构额外外部Quest状态；未执行原服otherCondition解释器。',
            area_branch=dict(file='story_opening.py', line=area_branch.lineno,
                source=ast.get_source_segment(inputs['story_opening.py'].decode('utf-8'),area_branch).split('elif ',1)[0].rstrip(),
                method='AST执行原ENTER_AREA分支；原RegionCatalog.contains及contains_row，内存样本，无Store、无协议、无提交。'),
            event_success_limit='18941/18942仅核原事件ID及既有scene登记；未核内部NPC/击杀/阶段时长，不以区域或等待代替事件完成。',
            scene_links=route['careers']['12']['event_scene_links'], current_scenes=scenes),
        summary=dict(parents=4, children=8, requests=len(rows), request_kinds=dict(counts),
                     direct_kill_objectives=sum(v for k,v in counts.items() if k in ('QRT_KILL_MONSTER','QRT_KILL_MONSTER_ASSOCIATION')),
                     core_target_differences=sum(d['field'] in ('index','kind','target','second','child_request_assignment') for d in differences),
                     npc_parameter_differences=sum(len(r['differences']) for r in rows if r['source_target']['kind']=='QRT_NPC_TALK'),
                     differences=len(differences)), differences=differences,
        integration_draft=dict(file=DRAFT.relative_to(ROOT).as_posix(), baseline_catalog_sha256=digest(inputs[CATALOG]),
                              changes=[dict(stage=q, field='targets[0].layer', source=0,
                                            current=school['stages'][str(q)]['targets'][0]['layer']) for q in (17953,17955)],
                              production_written=False, diff=draft,
                              boundary='仅改两目标layer；不改传送落点、事件完成锁、共享控制器或存档；由父级审阅整合。'),
        input_snapshots={name: dict(bytes=len(raw), sha256=digest(raw)) for name,raw in inputs.items()},
        evidence_limits=['这是原资源与当前门槛的定点源码回归，不是实际游戏穿越区域的连续回放。',
                         'MapConfig目录绑定复用既有source_inventory，未重新扫描或解包归档。'],
        validation=dict(commands=[], results=[]))
    result['input_sha256_after'] = {name:digest((ROOT/name).read_bytes()) for name in INPUTS}
    result['concurrent_input_changes'] = [name for name,raw in inputs.items()
                                         if digest(raw) != result['input_sha256_after'][name]]
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    result = audit()
    if args.write:
        OUTPUT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        DRAFT.write_text(result['integration_draft']['diff'],encoding='utf-8')
    print(json.dumps(result['summary'],ensure_ascii=False))
