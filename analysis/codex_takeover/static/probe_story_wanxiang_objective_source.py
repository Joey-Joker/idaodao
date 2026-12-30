"""万象初次回门目标的定点原件审计；不导入生产服务，不访问Store。"""
import ast
import csv
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET

from compression import zstd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from static import test_story_modern_careers_route_source as modern_source

OUTPUT = ROOT / 'static/story_wanxiang_objective_source_audit.json'
PARENTS = (29, 3485, 3486)
CHILDREN = (27000, 17170, 17171)
ACCEPT_FIELDS = ('nMinLevel','nLevel','nMaxLevel','dwAcceptNpcID','dwCommitNpcID',
                 'dwIdentityCondition','bCheckNoPVE','dwMapIdConditon','dwAreaIdCondition',
                 'nSealTriggerLevel','nBeginDay','nEndDay','bIsMentorMaster',
                 'nGongliCond','nZhanliCond','bValidOr','acceptEvent','q_acceptEvent')
PUBLIC = r'Data\Server\level_026WX\026WX_001\AreaCfg.xml'
SPECS = (
    (PUBLIC, 300502786, 'f867f526720eca8b93349c56ae7a44790b74c1c445bdac7f3d5887ae33f6441e'),
    (r'Data\Server\level_026WX\planes_521720\AreaCfg.xml', 93331177,
     '389f4092071a70d93b8e0788295ff956b6e43af74310018e11a1b4f74965e352'),
    (r'Data\Server\level_026WX\planes_521720\DesignerStats.xml', 130357107,
     '25ad03ea4a33a16e3318811d440600ceba741879c582665d3faba7404025d036'),
    (r'Data\Server\level_026WX\planes_521720\MonsterPointConfig.xml', 187900073,
     'afab1e3ce71c8e3cc600765656c4750aadca0cb17bfade9f6a9a386c9a582f85'),
    (r'Data\Server\level_026WX\planes_521721\AreaCfg.xml', 284606170,
     '8ed022bc83c1289e3680ba01b67b4b128ba673c980cf83b7099015a0684b5e2e'),
    (r'Data\Server\level_026WX\planes_521721\DesignerStats.xml', 212985255,
     'b7a849a88361924b9dc4c5a4bd70cb6263aa66e5d61c8f19496900fbce07836a'),
    (r'Data\Server\level_026WX\planes_521721\MonsterPointConfig.xml', 282838501,
     '8d57a44075d589d0f941f952afc891a5030f1c1a6628cf2887bf6db0efcf5056'),
)
BASELINE = {
    'story_opening.py': '0b3e0af8bc0ac327a41a3241ef0556f2c88a02e952a22c05580a8ea710ad311e',
    'story_reports.py': '429b8302bc5e117c646a15ef724c9eb39fb9676ed473d008abae8e6a463025bd',
    'story_lingyun.py': '98adcdbddad9154e35e0ab2319c991a5e86c81a87fcc85d993f9096e7623b882',
    'story_places.py': '5739541eaf28fc23585e08da09cc615fe02603fb49cfbf151676ea9be0b8d464',
    'native_instances.py': '099ff04563555bb82a9dd1fac487924b84cf5ccfba475fdad8aca8a56e916a2d',
    'story_dungeon.py': '857ea190ac9939b56aa90572e716629849a41958786ead2c5ae2b0122c8225e9',
    'identity_fishing_regions.py': '5f501b64e9b70a5f9afb8cd143c7bee487e10951dfb3058e8ddedbc9a06dd81b',
    'static/story_school_openings.json': 'c8e27b041d417c906222fcb0dc23f3827df76a24cf8b52784cbb0cdd9a6ce316',
    'static/story_modern_careers_route_source_audit.json': 'd965acc99c4de445fe0f1891824973189c49ed5ddc126a489c6b1704ac1e4e2e',
    'static/story_wanxiang_fresh_chain_audit.json': '7096ef26a76598bdbcacb10804788fba7764be188e468ac8cc1dea7726d3d65b',
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(relative):
    return json.loads((ROOT / relative).read_text('utf8'))


def tree(relative):
    return ast.parse((ROOT / relative).read_text('utf8'))


def assigned(node, name):
    return isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == name


def method(relative, cls, name):
    owner = next(n for n in tree(relative).body if isinstance(n, ast.ClassDef) and n.name == cls)
    return next(n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == name)


def location(relative, node):
    return dict(file=(ROOT / relative).as_posix(), line=node.lineno,
                source=ast.unparse(node))


def xml(raw):
    return ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))


def path_hash(path):
    value = 0x1712e27f4d2960db
    for byte in path.upper().encode('ascii'):
        value = (value * 0x43 + byte) & 0xffffffffffffffff
    return value


def frame(archive, offset, expected):
    with archive.open('rb') as file:
        file.seek(offset)
        size, = struct.unpack('<I', file.read(4))
        raw = zstd.decompress(file.read(size))
    assert sha(raw) == expected, (archive, offset)
    return raw, dict(archive=archive.as_posix(), archive_offset=offset, frame=offset + 4,
                     compressed_bytes=size, raw_bytes=len(raw), sha256=sha(raw))


def original_resources():
    archive = ROOT.parents[1] / 'Cache/otherbin.sfc'
    wanted = {path_hash(p): offset for p, offset, _ in SPECS}
    with archive.open('rb') as file:
        magic, kind, count = struct.unpack('<III', file.read(12))
        assert (magic, kind) == (0x1a434653, 4)
        index = {key: offset for key, offset in struct.iter_unpack('<QI', file.read(count * 12))
                 if key in wanted}
    assert index == wanted
    sources, docs = [], {}
    for path, offset, expected in SPECS:
        raw, info = frame(archive, offset, expected)
        sources.append(dict(original_path=path, path_hash=f'{path_hash(path):016x}', **info))
        docs[path] = xml(raw)
    cache = 'static/feature_resources/runtime_20261101_031908/items.jsonl'
    with (ROOT / cache).open(encoding='utf8') as file:
        entry = json.loads(next(line for number, line in enumerate(file, 1) if number == 16))
    assert entry['payload']['kind'] == 'world_mob_mapconfig_batch'
    maps = []
    for row in entry['payload']['rows']:
        if row['map_id'] not in (10097, 521720, 521721):
            continue
        raw = bytes.fromhex(row['raw_hex'])
        assert struct.unpack_from('<I', raw)[0] == row['map_id']
        assert row['root_dir'].encode() in raw and row['config_subdir'].encode() in raw
        maps.append(dict(map_id=row['map_id'], root_dir=row['root_dir'],
                         config_subdir=row['config_subdir'], raw_sha256=sha(raw),
                         source=(ROOT / cache).as_posix(), line=16))
    assert len(maps) == 3
    return sources, docs, maps


def original_quests():
    previous = load('static/story_modern_careers_route_source_audit.json')
    selected = {}
    source = Path(previous['source']['path'])
    with source.open('rb') as file:
        for qid in PARENTS:
            old = previous['quests'][str(qid)]
            file.seek(old['offset'])
            raw = file.read(old['end_offset'] - old['offset'])
            assert sha(raw) == old['sha256'], qid
            row = xml(raw)
            for child in (*old['requests'], *old['children']):
                file.seek(child['offset'])
                part = file.read(child['end_offset'] - child['offset'])
                assert sha(part) == child['sha256']
            selected[str(qid)] = dict(
                quest=int(row.attrib['dwQuestID']), career=row.attrib['enCareer'],
                auto_accept=row.attrib['bAutoAccept'], auto_commit=row.attrib['bAutoCommit'],
                other_condition=row.attrib['otherCondition'],
                accept_attributes={k:row.attrib[k] for k in ACCEPT_FIELDS},
                prerequisites={k:[int(n.attrib['v']) for n in row.findall('./' + k + '/' + k)]
                               for k in old['prerequisites']},
                requests=[dict(attributes=n.attrib, offset=r['offset'], end_offset=r['end_offset'], sha256=r['sha256'])
                          for n, r in zip(row.findall('./request/request'), old['requests'], strict=True)],
                children=[int(n.attrib['nID']) for n in row.findall('./vecQiaoduan/vecQiaoduan')],
                child_source_spans=old['children'], offset=old['offset'],
                end_offset=old['end_offset'], sha256=old['sha256'])
    return source.as_posix(), selected


def area(row):
    a = row.attrib
    return dict(instance=int(a['InstanceID']), area_id=int(a['AreaID']), shape=a['AreaType'],
                x=int(a['PosX']), y=int(a['PosY']), z=int(a['PosZ']), radius=int(a['LRange']),
                layer=int(a['AlignedLayer']), enable_height=a['EnableRH'])


def literal_dict(node):
    assert isinstance(node, ast.Call) and ast.unparse(node.func) == 'dict'
    return {kw.arg:ast.literal_eval(kw.value) for kw in node.keywords}


def runtime_projection():
    schools, paths, _, projection = modern_source.runtime_projection()
    school = schools[13]
    report_tree = tree('story_reports.py')
    lines = next(n for n in report_tree.body if assigned(n, 'WANXIANG_LINES'))
    report_lines = ast.literal_eval(lines.value)
    init = method('story_reports.py', 'HallReport', '__init__')
    stages = next(n for n in ast.walk(init) if assigned(n, 'self.stages'))
    report_stages = [dict(text=ast.literal_eval(row.elts[0]), region=literal_dict(row.elts[1]),
                          slot=int(ast.literal_eval(row.elts[2]))) for row in stages.value.elts]
    intro = next(n for n in tree('story_lingyun.py').body if assigned(n, 'LINGYUN_INTRO_AREA'))
    poll = method('story_lingyun.py', 'LingyunLesson', '_poll_stage')
    flight_lines = min((n for n in ast.walk(poll) if assigned(n, 'lines')), key=lambda n:n.lineno)
    dialogue = {18748:report_lines, 18749:(ast.literal_eval(flight_lines.value),)}
    places = tree('story_places.py')
    event_cls = next(n for n in places.body if isinstance(n, ast.ClassDef) and n.name == 'SchoolEvent')
    fields = [n.target.id for n in event_cls.body if isinstance(n, ast.AnnAssign)]
    scenes = {}
    for name in ('WANXIANG', 'LINGYUN'):
        node = next(n for n in places.body if assigned(n, name))
        scenes[name] = dict(zip(fields, map(ast.literal_eval, node.value.args), strict=True),
                            source=location('story_places.py', node))
    handle = method('story_opening.py', 'StoryOpening', 'handle')
    def guard(message):
        return next(n for n in ast.walk(handle) if isinstance(n, ast.If)
                    and any(isinstance(r, ast.Raise) and isinstance(r.exc, ast.Call)
                            and r.exc.args and isinstance(r.exc.args[0], ast.Constant)
                            and r.exc.args[0].value == message for r in n.body))
    current_gate = guard('请先完成当前主线桥段')
    completion_gate = guard('尚未收到本段剧情场景的完成事件')
    automatic = next(n for n in ast.walk(handle) if isinstance(n, ast.Raise)
                     and isinstance(n.exc, ast.Call) and n.exc.args
                     and isinstance(n.exc.args[0], ast.Constant)
                     and n.exc.args[0].value == '当前开场任务已自动接取')
    window = list(paths[13])[list(paths[13]).index(10):list(paths[13]).index(3486)+1]
    return dict(school=school, path=window, report_stages=report_stages,
                intro=literal_dict(intro.value), scenes=scenes,
                dialogue=dialogue, source_projection=projection,
                gates=dict(current=location('story_opening.py', current_gate),
                           completion=location('story_opening.py', completion_gate),
                           auto_accept=location('story_opening.py', automatic)),
                source_nodes=dict(report_regions=location('story_reports.py', stages),
                                  report_durations=location('story_reports.py', lines),
                                  intro=location('story_lingyun.py', intro),
                                  flight_durations=location('story_lingyun.py', flight_lines)))


def lua_evidence():
    index = load('static/dungeons/event_chain/common_logic/index.json')
    events = {}
    for name in ('Common_14019259.lua', 'Common_162569678.lua'):
        item = next(row for row in index['lua_sources'] if row['file'] == name)
        archive = ROOT.parents[1] / Path(item['archive'].replace('\\', '/'))
        raw, source = frame(archive, item['frame'] - 4, item['sha256'])
        local = ROOT / 'static/dungeons/event_chain/common_logic' / name
        assert local.read_bytes() == raw
        text = raw.decode('utf8')
        event = int(re.search(r'__eventId=(\d+)', text)[1])
        direct, chat = [], []
        for match in re.finditer(r'ClientFuncTable\.\w+_EventFunc_(\d+) = function[^\n]*\n(.*?)^end\s*$', text, re.M | re.S):
            cue, body = int(match[1]), match[2]
            for call in re.finditer(r'__self:Add(Self|Npc)TalkTime\(([^\n]*)\)', body):
                args = next(csv.reader([call[2]], skipinitialspace=True))
                npc = call[1] == 'Npc'
                direct.append(dict(cue=cue, seconds=float(args[3 if npc else 2]),
                                   npc_template=int(args[0]) if npc else None,
                                   line=text[:match.start()].count('\n')+1, call=call[0]))
            for call in re.finditer(r'qs\.NPCQuestYell\(param1, (\d+)\)', body):
                chat.append(dict(cue=cue, chat_id=int(call[1]),
                                 line=text[:match.start()].count('\n')+1))
        panels = []
        for match in re.finditer(r'__self:RegTaskPanel\(([^\n]*)\)', text):
            args = next(csv.reader([match[1]], skipinitialspace=True))
            panels.append(dict(section=int(args[0]), title=args[1], description=args[2],
                               trace=args[4], slot=int(args[5]),
                               line=text[:match.start()].count('\n')+1))
        events[str(event)] = dict(source=dict(local_file=local.as_posix(), **source),
                                  direct_seconds=direct, chat_references=chat, panels=panels)
    return events


def build_audit():
    source, quests = original_quests()
    resources, docs, maps = original_resources()
    runtime = runtime_projection()
    events = lua_evidence()
    differences, comparisons = [], []
    def compare(field, original, actual):
        row = dict(field=field, original=original, current=actual, matches=original == actual)
        comparisons.append(row)
        if not row['matches']:
            differences.append(row)

    expected_path = [10]
    for parent in PARENTS:
        expected_path.extend((*quests[str(parent)]['children'], parent))
    compare('accept.current_parent_and_child_order', expected_path, runtime['path'])
    compare('accept.29.original_transfer', quests['29']['accept_attributes']['acceptEvent'],
            f'TranferActor({runtime["school"]["transfer"]})')
    current_parents = [qid for qid in runtime['path'] if qid in (10,*PARENTS)]
    for parent, child in zip(PARENTS, CHILDREN, strict=True):
        row = quests[str(parent)]
        compare(f'accept.{parent}.completed_predecessor', row['prerequisites']['dwForwardQuestsIdArray'],
                current_parents[current_parents.index(parent)-1:current_parents.index(parent)])
        original = [(r['attributes']['enumGoal'], int(r['attributes']['dwGoalParam1']), int(r['attributes']['nGoalParam2']))
                    for r in row['requests']]
        current = [tuple((t['kind'], t['target'], t['second']))
                   for q in (child, parent) for t in runtime['school']['stages'][str(q)]['targets']]
        compare(f'objectives.{parent}', original, current)
    original_areas = {}
    for path, doc in docs.items():
        if not path.endswith('AreaCfg.xml'):
            continue
        map_id = 10097 if path == PUBLIC else int(re.search(r'planes_(\d+)', path)[1])
        original_areas[str(map_id)] = [area(n) for n in doc.findall('./m_vecArea/m_vecArea')
                                       if map_id != 10097 or int(n.attrib['InstanceID']) in (300006,300007,300008)]
    by_instance = {(int(mid), row['instance']):row for mid, rows in original_areas.items() for row in rows}
    target = runtime['school']['stages']['27000']['targets'][0]
    return_area = by_instance[10097,300008]
    compare('return.27000.area_identity_and_center',
            [10097, return_area['area_id'], return_area['instance'], return_area['x'], return_area['y'], return_area['layer']],
            [target['target'], target['second'], target['instance'], target['x'], target['y'], target['layer']])
    geometry_catalog = load('static/identity/fishing_geometry_catalog.json')
    for row in original_areas['10097']:
        actual = next(r for r in geometry_catalog['maps']['10097']['rows'] if r['instance_id'] == row['instance'])
        keys = ('shape','x','y','z','radius')
        compare(f'public_area.{row["instance"]}.geometry', [row[k] for k in keys] + [row['layer']],
                [actual[k] for k in keys] + [int(actual['raw']['AlignedLayer'])])
    roles = [dict(role='return_quest_success', map_id=10097, instance=300008, quest=27000)]
    for name, instance in (('WANXIANG',300006),('LINGYUN',300007)):
        spec = runtime['scenes'][name]
        public = by_instance[10097,instance]
        compare(f'entry.{spec["quest"]}.navigation_area', [10097, public['area_id']], [spec['world'],spec['area']])
        original_event = int(quests[str(3485 if name == 'WANXIANG' else 3486)]['requests'][0]['attributes']['dwGoalParam1'])
        panel_map = int(re.search(r'PathArea,[^,]+,(\d+),', events[str(original_event)]['panels'][0]['trace'])[1])
        compare(f'event.{spec["quest"]}.identity_and_panel_map', [original_event,panel_map], [spec['event'],spec['plane']])
        roles.append(dict(role='scene_entry_navigation', map_id=10097, instance=instance,
                          quest=spec['quest'], event=spec['event'], completes_event=False))
    for mid, instance, actual in ((521720,300004,runtime['report_stages'][0]['region']),
                                   (521720,300005,runtime['report_stages'][1]['region']),
                                   (521721,300004,runtime['intro'])):
        row = by_instance[mid,instance]
        keys = ('shape','x','y','radius')
        compare(f'event_area.{mid}.{instance}.geometry', [row[k] for k in keys], [actual[k] for k in keys])
        roles.append(dict(role='event_internal_area', map_id=mid, instance=instance,
                          graph_success_edge_recovered=False))
    npcs = []
    for mid in (521720,521721):
        base = 'Data\\Server\\level_026WX\\planes_' + str(mid) + '\\'
        original = {int(n.attrib['InstanceID']):n.attrib for n in docs[base+'MonsterPointConfig.xml'].findall('./PointCfg/PointCfg')}
        designer = {int(n.attrib['InstanceID']):n.attrib for n in docs[base+'DesignerStats.xml'].findall('./DesignerItem')
                    if n.attrib['ObjectType']=='MonsterPoint'}
        for actual in runtime['school']['scene_npcs'][str(mid)]['npcs']:
            slot = actual['instance_id']
            row = original[slot]
            fields = ('TypeId','PosX','PosY','AlignedLayer','Direction')
            values = [int(row[k]) for k in fields]
            compare(f'npc.{mid}.{slot}', values,
                    [actual['template_id'],actual['position']['x'],actual['position']['y'],actual['layer'],actual['direction']])
            compare(f'npc.{mid}.{slot}.designer_crosscheck', values[:3],
                    [int(designer[slot][k]) for k in ('NPCID','PosX','PosY')])
            npcs.append(dict(map_id=mid, slot=slot, template_id=int(row['TypeId']),
                             position=[int(row[k]) for k in ('PosX','PosY','PosZ')],
                             layer=int(row['AlignedLayer']), original_attributes=row))
    for event, evidence in events.items():
        durations = {cue:seconds for stage in runtime['dialogue'][int(event)] for seconds,cues in stage for cue in cues}
        for row in evidence['direct_seconds']:
            row['current_seconds'] = durations[row['cue']]
            compare(f'dialogue.{event}.{row["cue"]}.seconds', row['seconds'], row['current_seconds'])
            if row['npc_template'] is not None:
                stage = next(i for i,lines in enumerate(runtime['dialogue'][int(event)])
                             if any(row['cue'] in cues for _,cues in lines))
                slot = runtime['report_stages'][stage]['slot']
                speaker = next(n for n in runtime['school']['scene_npcs']['521720']['npcs'] if n['instance_id']==slot)
                compare(f'dialogue.{event}.{row["cue"]}.npc_template', row['npc_template'],speaker['template_id'])
        for row in evidence['chat_references']:
            row.update(current_seconds=durations[row['cue']], original_seconds=None)
    npc_cache = ROOT.parent / 'server_build/out/npc_table_full.json'
    raw = npc_cache.read_bytes()
    ids = (10140358,10140359,10140360,10140361)
    missing_ids = [tid for tid in ids if str(tid).encode() not in raw]
    original_targets = [r['attributes'] for q in quests.values() for r in q['requests']]
    original_kinds = [r['enumGoal'] for r in original_targets]
    runtime_targets = [t for q in (*PARENTS,*CHILDREN) for t in runtime['school']['stages'][str(q)]['targets']]
    snapshots = {p:dict(start_sha256=old, current_sha256=sha((ROOT/p).read_bytes())) for p,old in BASELINE.items()}
    return dict(schema_version=1, workspace=ROOT.as_posix(),
                scope=dict(career=13, parent_quests=list(PARENTS), child_quests=list(CHILDREN),
                           boundary='从完成10到3486提交；不延伸杭州合流、后期万象或1753。奖励复用已审结论，本次排除。',
                           production_files_written=[], shared_progress_written=False),
                reused_evidence=['static/story_modern_careers_route_source_audit.json',
                                 'static/story_wanxiang_fresh_chain_audit.json'],
                original_quest_source=source, quests=quests, resource_sources=resources,
                cached_map_roots=maps, original_areas=original_areas, original_objective_npcs=npcs,
                area_roles=roles, events=events,
                runtime=dict(path=runtime['path'], report_stages=runtime['report_stages'],
                             intro=runtime['intro'], scenes=runtime['scenes'],
                             gates=runtime['gates'], source_nodes=runtime['source_nodes'],
                             path_projection=runtime['source_projection']),
                kill_and_wait=dict(original_goal_kinds=original_kinds,
                                   runtime_goal_kinds=[t['kind'] for t in runtime_targets],
                                   original_kill_objectives=[r for r in original_targets if 'KILL' in r['enumGoal']],
                                   original_wait_objectives=[r for r in original_targets if r['enumGoal']=='QRT_WAIT'],
                                   meaning='本范围无击杀模板/次数、无QRT_WAIT秒数；事件18749等待panel不含数字秒数，不能转成倒计时成功。'),
                comparisons=comparisons, differences=differences, patch_draft=[],
                conclusion='已核实字段0差异；未恢复字段保留unknown，不据此提出生产修复。' if not differences else '发现差异，见differences；本文件不修改生产。',
                gaps=[dict(kind='chat_seconds_unknown', events=[18748,18749],
                           required_chat_ids=list(range(37062,37086)),
                           excluded_cached_source=npc_cache.as_posix(), excluded_cache_sha256=sha(raw),
                           absent_npc_template_ids=missing_ids,
                           already_excluded=['PopTalkTable_3212785.xml','CommonPopTalkTable_2313757290.xml'],
                           missing='当前NPCQuestYell引用行的Chat时长未恢复；Common只给Chat ID，不能以实现秒数证明原值。'),
                      dict(kind='server_graph_edges_unknown', events=[18748,18749],
                           missing='Common是客户端回调叶；现有定点材料没有原服务端graph边、区域触发到分段完成/退面结算的转换，亦不足以确认全部NPCQuestYell的param1实例。',
                           retained='只确认原任务事件ID、private资源对象与panel导航、直接Lua秒数。不给事件成功等价性背书。')],
                input_snapshots=snapshots,
                parallel_changes=[p for p,r in snapshots.items() if r['start_sha256'] != r['current_sha256']],
                parallel_note='共享文件仅读；父级已告知并行改动story_opening.py，不覆盖或重置。',
                validation=dict(command='E:/Python315/python.exe -B -m unittest static.test_story_wanxiang_objective_source.WanxiangObjectiveSourceTests -v',
                                full_opening_suite_run=False, fresh_chain_rerun=False,
                                production_service_imports=0, store_access=False, real_save_access=False,
                                game_started=False, game_restart=False, game_injection=False, subagents_used=False))


if __name__ == '__main__':
    assert sys.argv[1:] == ['--write-audit']
    audit = build_audit()
    with OUTPUT.open('x', encoding='utf8', newline='\n') as file:
        file.write(json.dumps(audit, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(dict(comparisons=len(audit['comparisons']), differences=audit['differences'],
                          direct_seconds=sum(len(e['direct_seconds']) for e in audit['events'].values())), ensure_ascii=False))
