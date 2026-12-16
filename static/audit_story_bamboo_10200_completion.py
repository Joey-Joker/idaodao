"""定点核对10200原表、五个原归档帧及当前接线；只写本专属JSON。"""
import argparse
import ast
from collections import Counter
from compression import zstd
import hashlib
import json
from pathlib import Path
import re
import struct
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT.parents[1]
OUTPUT = ROOT / 'static/story_bamboo_10200_completion_audit.json'
TABLE = GAME / 'analysis/server_build/out/tablebin_decomp.bin'
SCENE_BASE = 'Data\\Server\\level_001JH\\planes_10101\\'
SCENE_FILES = ('DesignerStats', 'MonsterPointConfig', 'AreaCfg', 'SeqPathPoint')
ARCHIVES = ('Cache/otherbin.sfc', 'SFC/Common.sfc',
            'SFC/World_LEVEL_001JH_RemainingFiles.sfc',
            'Cache/data/world/level_001jh/level_001jh.sfc')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def file_record(path):
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=path.as_posix(), bytes=path.stat().st_size, sha256=digest)


def xml(raw):
    return ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))


def path_hash(path):
    value = 0x1712e27f4d2960db
    for byte in path.upper().encode('ascii'):
        value = (value * 0x43 + byte) & 0xffffffffffffffff
    return value


def table_row(stream, offset):
    stream.seek(offset)
    block = stream.read(65536)
    head = re.match(rb'<([A-Za-z0-9_]+)(?:[^>"]|"[^"]*")*>', block)
    assert head is not None, offset
    end = head.end()
    if not head[0].endswith(b'/>'):
        close = b'</' + head[1] + b'>'
        at = block.find(close, end)
        assert at >= 0, offset
        end = at + len(close)
    raw = block[:end]
    return xml(raw), dict(offset=offset, bytes=len(raw), sha256=sha(raw))


def read_index(relative):
    path = GAME / relative
    with path.open('rb') as stream:
        head = stream.read(12)
        magic, version, count = struct.unpack('<III', head)
        assert (magic, version) == (0x1a434653, 4), relative
        raw = stream.read(count * 12)
    rows = list(struct.iter_unpack('<QI', raw))
    assert len(rows) == count
    assert all(a[0] < b[0] for a, b in zip(rows, rows[1:]))
    assert all(12 + len(raw) <= off < path.stat().st_size for _, off in rows)
    evidence = dict(path=path.as_posix(), bytes=path.stat().st_size,
                    header_hex=head.hex(), version=version, entries=count,
                    index_bytes=len(raw), index_sha256=sha(raw),
                    sorted_unique_keys=True)
    return {key: (i, off) for i, (key, off) in enumerate(rows)}, evidence


def frame(relative, key, index):
    ordinal, offset = index[key]
    with (GAME / relative).open('rb') as stream:
        stream.seek(offset)
        size, = struct.unpack('<I', stream.read(4))
        compressed = stream.read(size)
    assert len(compressed) == size
    raw = zstd.decompress(compressed)
    return raw, dict(archive=relative, index_ordinal=ordinal,
                     index_record_offset=12 + 12 * ordinal,
                     path_hash=f'{key:016x}', archive_offset=offset,
                     frame=offset + 4, compressed_length=size,
                     compressed_sha256=sha(compressed), bytes=len(raw), sha256=sha(raw))


def code_fragment(relative, first, last):
    raw = (ROOT / relative).read_bytes()
    lines = raw.decode('utf8').splitlines()
    start = next(i for i, line in enumerate(lines) if first in line)
    end = next(i for i in range(start, len(lines)) if last in lines[i])
    return dict(path=relative, file_sha256=sha(raw), first_line=start + 1,
                last_line=end + 1, source='\n'.join(lines[start:end + 1]))


def build_report():
    assert ROOT == Path('D:/天涯明月刀/analysis/codex_takeover')
    table_links = {}
    offsets = dict(quest=65081, event=3977036, plane=599971727,
                   transfer=92010192, ling_muyang=592302464,
                   xue_linglong=592412564, lei_ba=592401402)
    quest_fields = ('dwQuestID', 'dwQuestIDName', 'nStep', 'szStepName',
                    'bAutoAccept', 'bAutoCommit', 'nCountdown', 'finishEvent',
                    'q_finishEvent', 'commitEvent', 'q_commitEvent', 'otherCondition')
    npc_fields = ('dwNpcID', 'dwNpcIDName', 'szName', 'dwFightingAI',
                  'dwClickEvent', 'BornEvent', 'DiedEvent')
    with TABLE.open('rb') as stream:
        for name, offset in offsets.items():
            node, record = table_row(stream, offset)
            fields = quest_fields if name == 'quest' else npc_fields if name in (
                'ling_muyang', 'xue_linglong', 'lei_ba') else tuple(node.attrib)
            record.update(tag=node.tag, attributes={k: node.attrib[k] for k in fields if k in node.attrib})
            if name == 'quest':
                record['requests'] = [n.attrib for n in node.iter('request') if n.get('enumGoal')]
            table_links[name] = record
    assert table_links['quest']['attributes']['dwQuestID'] == '2'
    assert any(n.get('enumGoal') == 'QRT_COMPLETE_EVENT' and n.get('dwGoalParam1') == '10200'
               for n in table_links['quest']['requests'])
    assert table_links['event']['attributes']['EventIDName'] == 'xsc_plane500301_1'
    assert table_links['event']['attributes']['MapID'] == '10042'
    assert table_links['plane']['attributes']['dwPlaneId'] == '10101'
    assert table_links['plane']['attributes']['dwMapId'] == '10042'
    assert table_links['xue_linglong']['attributes']['szName'] == '血玲珑'
    assert table_links['ling_muyang']['attributes']['szName'] == '凌沐阳'

    indices, archives = {}, {}
    for relative in ARCHIVES:
        indices[relative], archives[relative] = read_index(relative)
    scene, nodes = {}, {}
    for name in SCENE_FILES:
        original = SCENE_BASE + name + '.xml'
        raw, evidence = frame(ARCHIVES[0], path_hash(original), indices[ARCHIVES[0]])
        node = xml(raw)
        refs = [dict(tag=n.tag, attribute=k, value=v) for n in node.iter()
                for k, v in n.attrib.items() if re.search(r'\.(?:xml|lua|luac|qs|bin)$', v, re.I)]
        assert not refs, name
        scene[name] = dict(evidence, original_path=original, root=node.tag,
                           tag_counts=dict(Counter(n.tag for n in node.iter())),
                           attribute_names=sorted({k for n in node.iter() for k in n.attrib}),
                           external_file_attributes=refs)
        nodes[name] = node
    monsters = [n.attrib for n in nodes['MonsterPointConfig'].iter() if n.get('TypeId')]
    areas = [n.attrib for n in nodes['AreaCfg'].iter() if n.get('AreaID')]
    paths = [n.attrib for n in nodes['SeqPathPoint'].iter() if n.get('FlockID')]
    assert all(n['PlaneID'] == '10101' for n in monsters + areas + paths)
    actors = [n for n in monsters if n['TypeId'] in ('20101018', '20101015', '20101012')]
    assert {n['InstanceID'] for n in actors} == {'121', '229', '231'}
    path_groups = {actor['PathID']: sorted(
        (n for n in paths if n['FlockID'] == actor['PathID']), key=lambda n: int(n['Number']))
        for actor in actors}
    assert {k: len(v) for k, v in path_groups.items()} == {'90049': 10, '90034': 8, '90022': 5}
    objects = [n.attrib for n in nodes['DesignerStats'].iter()
               if n.get('InstanceID') in ('121', '229', '231', '1011')]
    assert len(objects) == 4

    common_index = indices[ARCHIVES[1]]
    common_keys = [key for key, (_, off) in common_index.items() if off == 20237083]
    assert len(common_keys) == 1
    common_raw, common = frame(ARCHIVES[1], common_keys[0], common_index)
    common_file = ROOT / 'static/dungeons/event_chain/common_logic/Common_20237087.lua'
    assert common_raw == common_file.read_bytes()
    assert sha(common_raw) == 'ae6bfd0b24f7b338cd9115ffb2fbf9aa33503e3571d89b1aa8b69c9b569a7c3e'
    text = common_raw.decode('utf8').replace('\r\n', '\n')
    panels = [dict(line=i, source=line.strip()) for i, line in enumerate(text.splitlines(), 1)
              if '__self:RegTaskPanel(' in line]
    assert len(panels) == 4 and '静观其变' in panels[3]['source']
    callbacks = {}
    for match in re.finditer(r'ClientFuncTable\.(\w+)_EventFunc_(\d+) = function\([^\n]*\)\s*\n(.*?)\nend', text, re.S):
        body = [line.strip() for line in match[3].splitlines() if line.strip() and not line.strip().startswith('print (')]
        callbacks[match[2]] = dict(prefix=match[1], line=text.count('\n', 0, match.start()) + 1, statements=body)
    registered = re.findall(r'\[(\d+)\] = ClientFuncTable\.', text)
    assert set(registered) == set(callbacks)
    assert callbacks['187101']['statements'] == [
        '__self:AddNpcTalkTime(10101027, "这位少侠，请留步！", 3, 3, "voice_zhulin_a-10")']
    assert callbacks['177687']['statements'] == ['qs.DgnEventCountdown(3)']
    assert re.search(r'function SyncFullData\(\)\s*end', text)
    selected_callbacks = {k: callbacks[k] for k in ('186960', '179500', '179508', '179516',
                          '186937', '177653', '177687', '187101', '183034')}
    common.update(saved_file=common_file.relative_to(ROOT).as_posix(), saved_bytes_equal=True,
                  original_path=None, path_binding='known_index_key_original_filename_unresolved',
                  task_panels=panels, callback_count=len(callbacks), registered_ids=registered,
                  selected_callbacks=selected_callbacks, sync_full_data_body_empty=True,
                  order_evidence='函数声明/注册顺序不是实际触发顺序；未提供guard、调用边或成功通知。')

    sources = dict(
        scene_registration=code_fragment('story_places.py', '10042: Scene(', '10042: Scene('),
        encounter=code_fragment('story_dungeon.py', 'def encounter_rows(map_id):', 'if map_id == 10041:'),
        panel=code_fragment('story_dungeon.py', 'if map_id == 10042:', 'section = 2'),
        completion=code_fragment('native_dungeon_units.py', "if node['actor']in context['dead']:raise", '        return'),
        final_selection=code_fragment('native_dungeon_units.py', 'def final_boss(owner):', "and owner.store.wall_clock()-owner.context['created']>1800)"),
        return_after_dialogue=code_fragment('story_dungeon.py',
            "if (self.active() and self.context['map_id'] == 10042 and self.context['phase'] == 'complete'",
            "b'bamboo-story-return:'"))
    source = (ROOT / 'story_dungeon.py').read_text('utf8')
    encounter = next(n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.FunctionDef) and n.name == 'encounter_rows')
    assignments = {n.targets[0].id: n.value for n in encounter.body if isinstance(n, ast.Assign)}
    front, rear = (assignments[k] for k in ('front', 'rear'))
    front_count = len(ast.literal_eval(front.left)) * ast.literal_eval(front.right)
    rear_count = len(ast.literal_eval(rear.left)) * ast.literal_eval(rear.right)
    assert (front_count, rear_count, front_count + rear_count + 3) == (24, 12, 39)
    assert "(10042,10101):(2,0,1)" in sources['completion']['source']
    assert "if proposed.story_opening.get('quest')!=quest or proposed.story_opening['bits']!=prior:" in sources['completion']['source']
    assert "if all(actor_id(owner.instance,row['boss_id']) in context['dead'] for row in owner.rows):" in sources['completion']['source']
    assert "context['phase']='complete'" in sources['completion']['source']
    assert "proposed.story_opening['bits']=done" in sources['completion']['source']
    assert 'section = 4' not in sources['panel']['source']
    assert 'self.return_at = self.clock() + 6' in sources['return_after_dialogue']['source']

    exe = GAME / 'XVersion/WuXia_Client_dx12.exe'
    exe_raw = exe.read_bytes()
    literals = []
    for literal in (b'Data\\Server\\%s\\%s\\DesignerStats.xml',
                    b'Data\\Script\\LogicDesigner\\GamePlay\\Event'):
        at = exe_raw.find(literal)
        assert at >= 0 and exe_raw.find(literal, at + 1) == -1
        literals.append(dict(file_offset=at, bytes=len(literal), value=literal.decode('ascii')))
    manifest = GAME / 'analysis/vfs/out/manifest.jsonl'
    vfs_raw = manifest.read_bytes()
    vfs_hits = [dict(line=i, entry=json.loads(line)) for i, line in enumerate(vfs_raw.splitlines(), 1)
                if b'xsc_plane500301' in line.lower() or b'planes_10101' in line.lower()]
    loose = [dict(path=(GAME / p).as_posix(), exists=(GAME / p).exists()) for p in (
        'Data/Script/LogicDesigner/GamePlay/Event',
        'Cache/data/script/logicdesigner/gameplay/event')]
    selected_keys = {name: path_hash(SCENE_BASE + name + '.xml') for name in SCENE_FILES}
    selected_keys['Common_20237087'] = common_keys[0]
    membership = {name: dict(path_hash=f'{key:016x}', archives={
        relative: indices[relative][key][1] if key in indices[relative] else None
        for relative in ARCHIVES}) for name, key in selected_keys.items()}
    loader_reference = ROOT / 'static/dungeons/all_map_asset_bindings.json'
    map_snapshot = ROOT / 'static/dungeons/drop_rules/runtime_20261101_004223_d80a8e/map_config.json'
    snapshot = json.loads(map_snapshot.read_text('utf8'))
    snapshot_rows = [r for r in snapshot['map_config']['rows'] if r['map_id'] == 10042]
    assert not snapshot_rows
    return dict(
        schema='story-bamboo-10200-original-completion-audit-v1', date='2026-11-26',
        canonical=ROOT.as_posix(), target=dict(quest=2, event=10200, map=10042,
            plane=10101, original_event_name='xsc_plane500301_1',
            original_callback_prefix='xsc_plane500301_1_stage01'),
        status='post_combat_stage_evidence_present_original_completion_edges_unrecovered',
        conclusion='现有39敌真死→bits1→187101→6秒退场是当前离线接线；尚无原图转换边证明它等价于原事件10200成功。原资源另有第4节“初浴血衣/静观其变”及演出动作，不能用杀数、对白或倒计时替代原完成。',
        evidence_mode='offline_original_bytes_and_current_source_only',
        script=file_record(Path(__file__).resolve()),
        table_source=dict(path=TABLE.as_posix(), bytes=TABLE.stat().st_size,
                          fingerprint_policy='以下七个精确原表片段各自记录偏移/长度/SHA256；不打印嵌入XML。'),
        table_links=table_links, archive_indices=archives, exact_key_membership=membership,
        original_scene_resources=scene,
        scene_binding=dict(loader_reference=file_record(loader_reference),
            path_basis='既有原生DesignerStats路径格式+原PlaneTable的10101；四个精确路径hash均命中，配置中的PlaneID均为10101。',
            common_object_cross_links=[dict(callback=179500, object=1011, kind='CameraPoint'),
                                       dict(callback=179516, object=231, kind='MonsterPoint', npc=20101012)],
            prefix_namespace='xsc_plane500301_1_stage01是原Common中的函数前缀，不把500301替换成当前原PlaneTable的10101。',
            map_config_snapshot=file_record(map_snapshot), map10042_in_saved_snapshot=False,
            limit='保存的MapConfig快照未包含10042，未独立复核该MapConfig行；DesignerStats仍保留母图MapID10001，不把它误当10042或事件10200。'),
        original_scene_actions=dict(actors=actors, matching_designer_objects=objects,
            linked_path_points=path_groups, original_areas=areas,
            path_activation_unknown=True,
            interpretation='PathID/动作、StayTime、消失参数是原路径数据。缺少激活/结束边，不能断言它们发生在雷霄死后、第4节期间或触发事件成功。'),
        client_common=common,
        current_runtime=dict(source_fragments=sources, front_enemies=front_count,
            rear_enemies=rear_count, gatekeepers=2, final_enemy=20101012, total_enemies=39,
            last_death_sets_bits=1, last_death_sets_phase='complete',
            panel_sections=[1, 2, 3], panel4_not_entered=True,
            exit_callback=187101, local_exit_delay_seconds=6,
            observation='静态源码核对；本轮没有运行战斗或角色集成测试。'),
        carrier_resolution=dict(client_executable=dict(path=exe.as_posix(), bytes=len(exe_raw),
                sha256=sha(exe_raw), exact_literals=literals,
                limit='这里只核对客户端路径字符串，不把字符串或通用事件分发机制当作10200服务端图。'),
            retained_vfs=dict(file_record(manifest), exact_terms=['xsc_plane500301', 'planes_10101'], hits=vfs_hits,
                limit='已有历史VFS名称索引，非完整当前服务器部署清单；零命中不能推论全部原图不存在。'),
            exact_loose_directories=loose,
            resolved_carriers=['SFC/Common.sfc@20237083：10200客户端函数表',
                'Cache/otherbin.sfc：planes_10101四份空间/动作资源'],
            graph_carrier='未定位：未得到xsc_plane500301_1_stage01的服务端/编辑器图路径、命名hash或导出文件。',
            indexed_scope='仅读取四份type4索引；只解压四个命中场景帧和一个已知Common帧。未全量解包、未扩展候选文件名字典。'),
        findings=[
            dict(id='F1', kind='observed', text='任务2的原request是QRT_COMPLETE_EVENT(10200)，不是杀敌39或播放对白；事件10200→map10042→plane10101的表链成立。'),
            dict(id='F2', kind='observed', text='Common注册第4节“初浴血衣/静观其变”，没有该节数值完成槽；当前面板仅进入1/2/3节。'),
            dict(id='F3', kind='observed', text='187101仅让凌沐阳10101027说“这位少侠，请留步！”。177687仅显示3秒倒计时；本轮已定位资源未给出本地6秒退场或成功边依据。'),
            dict(id='F4', kind='observed', text='原空间资源含血玲珑121/20101018→90049、雷霸229/20101015→90034、雷霄231/20101012→90022和CameraPoint1011；动作数据真实存在。'),
            dict(id='F5', kind='inference', text='当前接线没有复原第4节及其guard/演出/成功转换，存在后战阶段遗漏的直接证据；具体必须动作、等待时长、完成条件仍不可由这些客户端叶节点决定。'),
        ],
        completion_decision=dict(original_success_recovered=False,
            no_kill_dialogue_timer_substitution=True, production_changed=False,
            event12011_completion_lock_preserved=True,
            recommendation='父级应将10200原完成依据列为缺口；补齐原转换边后再决定最小生产修改。本审计不修改共享runtime。'),
        exact_remaining_gap=[
            '雷霄231/20101012死亡到原任务面板第4节的实际guard与转换边。',
            '第4节激活哪些actor/PathID/客户端callback、参数、等待或路径结束回执；现有原路径的阶段归属。',
            '177687与187101的真实调用时机、先后关系，以及事件10200成功通知/任务完成的原节点。',
            '承载xsc_plane500301_1_stage01的原图文件路径/hash或原服务器事件注册表。'],
        next_evidence=dict(target='原服务器/LogicDesigner导出中的xsc_plane500301_1或stage01注册项',
            anchors=['EventID10200', 'map10042/plane10101', 'actor231/20101012',
                     'TaskPanel4', 'callbacks179500/179508/179516/177687/187101', 'path90049/90022'],
            action='先取得该注册项的文件路径/归档key；再定点读取图字节，追死亡→第4节→演出结束→成功通知。若只有客户端Common，不据此补造成功边。'),
        verification=dict(exact_table_fragments=7, archive_indices=4, decoded_frames=5,
            scene_resource_plane_ids_verified=True, common_saved_bytes_verified=True,
            callback_registration_verified=True, current_39_enemy_source_verified=True,
            original_graph_execution_verified=False, production_tests_run=0,
            command='E:/Python315/python.exe -B static/audit_story_bamboo_10200_completion.py --check'),
        scope=dict(writes=['static/audit_story_bamboo_10200_completion.py',
                          'static/story_bamboo_10200_completion_audit.json'],
            production_imported_or_executed=False, game_process_access=False,
            saves_accessed=False, subagents_used=False, shared_progress_changed=False))


def build_current_path_evidence():
    directory_path = r'\DATA\SCRIPT\LOGICDESIGNER\GAMEPLAY\EVENT\XSC_PLANE500301_1_C.LUA'
    relative_path = directory_path.removeprefix('\\')
    package = GAME / 'data_bas_0.vfs'
    supplied_ranges = dict(
        name_frame=(351538496, 83,
                    '8845716e1706c08dfbf1f942146877e55217d099641b32e28d56ec1b52836b2e'),
        fdt=(340874260, 55,
             'c32cfa5b6fb5014eb11613bf40833fff2f702a3ad0818c37b4a8c80235dd06cc'))
    ranges = {}
    with package.open('rb') as stream:
        for name, (offset, size, digest) in supplied_ranges.items():
            stream.seek(offset)
            raw = stream.read(size)
            assert len(raw) == size and sha(raw) == digest, name
            ranges[name] = dict(file_offset=offset, size=size, bytes=raw.hex(), sha256=sha(raw))
    plaintext_hex = ('11960100000000000000000000080000000000000000000001'
                     '0000000000000000000000000000000000000000')
    plain = bytes.fromhex(plaintext_hex)
    assert len(plain) == 45 and struct.unpack_from('<I', plain)[0] == 103953
    plain_fields = dict(at_0x04=struct.unpack_from('<I', plain, 4)[0],
                        at_0x08=struct.unpack_from('<I', plain, 8)[0],
                        at_0x0c=struct.unpack_from('<I', plain, 12)[0],
                        at_0x10=struct.unpack_from('<Q', plain, 16)[0],
                        at_0x18=plain[24], at_0x19=struct.unpack_from('<I', plain, 25)[0])
    assert plain_fields == dict(at_0x04=0, at_0x08=0, at_0x0c=2048,
                                at_0x10=0, at_0x18=1, at_0x19=0)
    ranges['fdt'].update(table_relative_offset=5724180, plaintext_hex=plaintext_hex,
                         name_index=103953, plain_fields=plain_fields)

    key = path_hash(relative_path)
    assert key == 0x1dff15bec0d13b1d
    index, index_evidence = read_index('SFC/Common.sfc')
    assert index[key] == (2234, 20237083)
    common_raw, common = frame('SFC/Common.sfc', key, index)
    saved = ROOT / 'static/dungeons/event_chain/common_logic/Common_20237087.lua'
    assert common_raw == saved.read_bytes()
    assert sha(common_raw) == 'ae6bfd0b24f7b338cd9115ffb2fbf9aa33503e3571d89b1aa8b69c9b569a7c3e'
    text = common_raw.decode('utf8')
    lines = text.splitlines()
    assert len(lines) == 312 and lines[0].strip() == 'DEventInstance("INSTANCE.10200")'
    assert lines[1].strip() == '__eventId=10200'
    assert re.search(r'function SyncFullData\(\)\s*end', text)
    imports = [dict(line=i, source=line) for i, line in enumerate(lines, 1)
               if re.search(r'\b(?:require|dofile|loadfile|import|include|loadstring)\b', line)]
    quoted_paths = re.findall(r'''["']([^"']+\.(?:lua|luac|qs))["']''', text, re.I)
    assert imports == [] and quoted_paths == []
    functions = re.findall(r'^function\s+(\w+)\s*\(', text, re.M)
    callbacks = re.findall(r'^ClientFuncTable\.(\w+)_EventFunc_(\d+) = function', text, re.M)
    registered = re.findall(r'\[(\d+)\] = ClientFuncTable\.', text)
    assert functions == ['SyncFullData']
    assert len(callbacks) == len(registered) == 32
    assert {number for _, number in callbacks} == set(registered)
    global_calls = sorted(set(re.findall(r'(?<![\w.:])([A-Za-z_]\w*)\s*[(]', text))
                          - {'function', 'print', 'SyncFullData'})
    assert global_calls == ['DEventInstance', 'DgnEventGuide']
    return dict(
        schema='story-bamboo-10200-current-path-evidence-v1', date='2026-12-07',
        source_script=file_record(Path(__file__).resolve()),
        historical_report=dict(bytes=77256,
            sha256='9d74b545db27ed2b60a500b8f809815c95e4db6411160d33e2977c9f37a502e4',
            policy='旧字段及其历史源码hash原样保留；本节追加当前路径证据，不重跑旧表解析。'),
        package0=dict(path=package.as_posix(), bytes=package.stat().st_size,
            directory_path=directory_path, name_index=103953,
            source='主控提供NameTable130704/FDT130651解码；本轮仅独立核对两个精确密文范围及所给明文字段，不重复解密或遍历索引。',
            name_frame=ranges['name_frame'], fdt=ranges['fdt'],
            zero_field_scope='plain_size/stored_size/block_offset为本包该目录项的主控解码字段；不证明全局文件为空。'),
        sfc_path_binding=dict(directory_path=directory_path, archive_relative_path=relative_path,
            normalization='仅移除NameTable根目录起始分隔符；原path_hash函数自行upper，不猜文件名或扩展名。',
            raw_directory_path_hash=f'{path_hash(directory_path):016x}',
            archive_relative_path_hash=f'{key:016x}',
            hash_match=True, index=index_evidence, common=common,
            saved_file=saved.relative_to(ROOT).as_posix(), saved_bytes_equal=True,
            limit='确证精确路径hash对应既有SFC正文；未证明当前VFS装载器会选择该SFC载体或其版本。'),
        client_bootstrap=dict(
            complete_source_lines=len(lines), complete_header=dict(first_line=1, last_line=72,
                source='\n'.join(lines[:72])),
            event_instance='INSTANCE.10200', event_id=10200, camera_info_empty=True,
            top_level_configuration=dict(first_line=40, last_line=69,
                reward_config_calls=13, task_panel_sections=[1, 2, 3, 4]),
            named_functions=functions, sync_full_data_body_empty=True,
            callback_definitions=32, registered_callback_ids=registered,
            complete_registration=dict(first_line=278, last_line=312,
                source='\n'.join(lines[277:])),
            explicit_import_statements=imports, quoted_script_paths=quoted_paths,
            direct_global_call_symbols=global_calls,
            reference_scope='完整312行静态读取；qs/__self及DEventInstance/DgnEventGuide只有API符号，无确证脚本路径可跟。',
            max_reference_depth=1, followed_script_references=0, lua_executed=False),
        loader_resolution=dict(overlay_or_fallback_proven=False,
            original_loader_implementation_evidence=None,
            decision='零长度项是否参与overlay/fallback未定；不据此猜其他包、推断加载顺序或补造初始化。'),
        completion_boundary=dict(client_path_identified=True,
            client_top_level_registration_present=True,
            current_vfs_load_binding_recovered=False,
            server_stage4_success_edges_recovered=False,
            original_success_recovered=False, production_changed=False,
            remaining='雷霄231死亡→TaskPanel4→原演出结束→10200成功通知及持久化边仍未恢复。'),
        scope=dict(exact_vfs_ranges=2, sfc_indices=1, decoded_sfc_frames=1,
            table_rows_reparsed=0, binary_scan=False, lua_or_target_executed=False,
            network=False, other_packages_read=False, production_tests_run=0))


class CurrentPathEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = build_current_path_evidence()

    def test_exact_path_resolves_common_frame_and_client_bootstrap(self):
        binding = self.evidence['sfc_path_binding']
        self.assertEqual(binding['archive_relative_path_hash'], '1dff15bec0d13b1d')
        self.assertEqual(binding['common']['frame'], 20237087)
        self.assertTrue(binding['saved_bytes_equal'])
        boot = self.evidence['client_bootstrap']
        self.assertEqual(boot['event_id'], 10200)
        self.assertEqual(boot['callback_definitions'], 32)
        self.assertEqual(boot['explicit_import_statements'], [])
        self.assertEqual(boot['quoted_script_paths'], [])
        self.assertEqual(boot['followed_script_references'], 0)

    def test_package0_zero_fields_do_not_prove_loader_or_success(self):
        self.assertEqual(self.evidence['package0']['name_index'], 103953)
        fields = self.evidence['package0']['fdt']['plain_fields']
        self.assertEqual([fields[k] for k in ('at_0x04', 'at_0x08', 'at_0x10')], [0, 0, 0])
        self.assertFalse(self.evidence['loader_resolution']['overlay_or_fallback_proven'])
        self.assertIsNone(self.evidence['loader_resolution']['original_loader_implementation_evidence'])
        boundary = self.evidence['completion_boundary']
        self.assertFalse(boundary['current_vfs_load_binding_recovered'])
        self.assertFalse(boundary['server_stage4_success_edges_recovered'])
        self.assertFalse(boundary['original_success_recovered'])

    def test_appended_report_preserves_historical_bytes_and_current_evidence(self):
        raw = OUTPUT.read_bytes()
        marker = b',\r\n  "current_path_evidence": '
        self.assertEqual(raw.count(marker), 1)
        historical = raw[:raw.index(marker)] + b'\r\n}\r\n'
        self.assertEqual(len(historical), 77256)
        self.assertEqual(sha(historical), self.evidence['historical_report']['sha256'])
        report = json.loads(raw)
        old = json.loads(historical)
        self.assertEqual({key: report[key] for key in old}, old)
        self.assertEqual(report['current_path_evidence'], self.evidence)
        self.assertEqual(raw.count(b'\n'), raw.count(b'\r\n'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--write', action='store_true')
    mode.add_argument('--check', action='store_true')
    args = parser.parse_args()
    report = build_report()
    if args.write:
        OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', 'utf8')
    else:
        assert json.loads(OUTPUT.read_text('utf8')) == report, '原字节/源码/报告已变化，请核对差异'
    print(('WROTE' if args.write else 'CHECK PASSED') +
          ': 7 exact table rows; 4 archive indices; 5 decoded frames; '
          '10200 original completion edges unresolved; production unchanged')


if __name__ == '__main__':
    main()
