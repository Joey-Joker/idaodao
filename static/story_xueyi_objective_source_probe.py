"""雪衣16819至2666非奖励目标定点审计；只写本专项产物。"""
import argparse
import ast
import copy
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT.parents[1]
sys.path.insert(0, str(ROOT))
from static import cloud_mechanism1753_resource_resolution as resource

OUT = ROOT / 'static/story_xueyi_objective_source_audit.json'
DRAFT = ROOT / 'static/story_xueyi_objective_source.patch'
TABLE = GAME / 'analysis/server_build/out/tablebin_decomp.bin'
INPUTS = ('story_opening.py', 'story_places.py', 'story_lingyun.py',
          'native_world_npcs.py', 'world_experience_state.py', 'native_fashion.py',
          'static/story_xueyi_fresh_chain_audit.json', 'static/story_xueyi_region_source_audit.json',
          'static/story_xueyi_fresh_skill_probe.json', 'static/story_xueyi_fresh_sister_probe.json',
          'static/test_story_opening.py', 'static/test_story_xueyi_fresh_chain.py',
          'static/mall/fashion_resources/fashion_catalog.json')
QUEST_SPANS = {2664: (609507296, 14279), 2665: (609536975, 13074),
               2666: (609550056, 13080), 3302: (609677260, 13073)}
LUA = {18913: (163889943, '89d5a18bae562210b32156cfa83c16a48a4d92807a3a4ad342b7b5a11224b742'),
       18914: (150797916, '99964cb6f00833a8933ca6d3a2e921c0ea80fbb27ad5eaaca979006e0afe0128')}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def snapshots():
    return {p: sha((ROOT / p).read_bytes()) for p in INPUTS}


def span(raw, offset):
    return dict(offset=offset, length=len(raw), sha256=sha(raw))


def xml(raw):
    return ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))


def leaves(raw, tag, key):
    pattern = rb'<' + tag + rb' ' + key + rb'="[^\r\n>]*?(/>|>)'
    for match in re.finditer(pattern, raw):
        end = match.end() if match[1] == b'/>' else raw.index(b'</' + tag + b'>', match.end()) + len(tag) + 3
        part = raw[match.start():end]
        yield dict(**span(part, match.start()), attributes=xml(part).attrib)


def literal(tree, name):
    node = next(n.value for n in tree.body if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == name for t in n.targets))
    return eval(compile(ast.Expression(node), '<source projection>', 'eval'), {'__builtins__': {}, 'dict': dict})


def source_fragment(relative, node):
    raw = (ROOT / relative).read_bytes()
    lines = raw.splitlines(keepends=True)
    first, last = node.lineno, node.end_lineno
    selected = b''.join(lines[first - 1:last])
    return dict(file=relative, first_line=first, last_line=last,
                **span(selected, sum(map(len, lines[:first - 1]))), text=selected.decode('utf8'))


def build():
    before = snapshots()
    assert ROOT == Path('D:/天涯明月刀/analysis/codex_takeover')
    quests = {}
    with TABLE.open('rb') as stream:
        for qid, (offset, length) in QUEST_SPANS.items():
            stream.seek(offset)
            raw = stream.read(length)
            row = xml(raw)
            assert int(row.get('dwQuestID')) == qid and len(raw) == length
            requests = list(leaves(raw, b'request', b'requestIndex'))
            for request in requests:
                request['offset'] += offset
            children = []
            for child in row.iter('vecQiaoduan'):
                if child.get('nID'):
                    children.append(dict(attributes=child.attrib, request_indices=[int(x.get('v'))
                        for x in child.findall('vecRequestIndex/vecRequestIndex')]))
            quests[str(qid)] = dict(file=TABLE.relative_to(GAME).as_posix(), **span(raw, offset),
                name=row.get('szStepName'), requests=requests, children=children)

    fields, _ = resource.map_config_fields()
    import math
    resource.SCHEMAS['MapConfigTable'] = math.prod(f['type_hash'] for f in fields) & 0x3fffffff
    table_index, table_meta = resource.read_index('SFC/TableBin.sfc')
    carrier, encoded = resource.resource('SFC/TableBin.sfc', table_index, resource.resolve('Data.Table.MapConfig', True))
    plain, envelope = resource.unwrap(encoded, 'MapConfigTable')
    maps = {}
    for mid, offset, length in ((10038, 301607, 253), (13950, 326873, 286), (13952, 327432, 273)):
        rd = resource.Reader(plain)
        rd.pos = offset
        assert rd.number('<H') == len(fields) == 70
        row = {f['name']: rd.field(f['kind']) for f in fields}
        assert row['m_dwMapId'] == mid and rd.pos == offset + length
        maps[str(mid)] = dict(**span(plain[offset:rd.pos], offset),
            root=row['m_strRootDir'], directory=row['m_strConfigSubDir'])
    archive_index, archive_meta = resource.read_index('Cache/otherbin.sfc')
    configs = {}
    for mid, names in ((13950, ('AreaCfg.xml', 'MonsterPointConfig.xml', 'EntityPointConfig.xml', 'DesignerStats.xml')),
                       (13952, ('AreaCfg.xml', 'MonsterPointConfig.xml', 'DesignerStats.xml')),
                       (10038, ('MonsterPointConfig.xml',))):
        binding = maps[str(mid)]
        for name in names:
            path = f"Data/Server/{binding['root']}/{binding['directory']}/{name}"
            ref, raw = resource.resource('Cache/otherbin.sfc', archive_index, path)
            assert raw is not None, path
            if name == 'AreaCfg.xml':
                rows = list(leaves(raw, b'm_vecArea', b'PosX'))
            elif name == 'DesignerStats.xml':
                rows = list(leaves(raw, b'DesignerItem', b'PosX'))
            else:
                rows = list(leaves(raw, b'PointCfg', b'mIsEntity'))
            selected = [r for r in rows if name == 'AreaCfg.xml' or
                r['attributes'].get('InstanceID') in ('22', '23', '30', '40', '40002') and mid == 13950 or
                r['attributes'].get('InstanceID') in ('2', '3', '4', '5', '300002') and mid == 13952 or
                r['attributes'].get('InstanceID') in ('249', '250') and mid == 10038]
            configs[f'{mid}/{name}'] = dict(resource=ref, raw_length=len(raw), sha256=sha(raw),
                row_count=len(rows), rows=selected, row_offset_basis='解压XML零基字节；不是归档物理偏移')

    lua = {}
    for event, (frame, expected) in LUA.items():
        path = ROOT / f'static/dungeons/event_chain/common_logic/Common_{frame}.lua'
        local = path.read_bytes()
        with (GAME / 'SFC/Common.sfc').open('rb') as stream:
            stream.seek(frame - 4)
            length = struct.unpack('<I', stream.read(4))[0]
            compressed = stream.read(length)
        decoder = resource.zstd.ZstdDecompressor()
        raw = decoder.decompress(compressed, max_length=100000)
        assert decoder.eof and not decoder.unused_data and raw == local and sha(raw) == expected
        panels = []
        for match in re.finditer(rb'__self:Reg(?:CloudCityTaskPanel|TaskPanel)\([^\r\n]+', raw):
            panels.append(dict(**span(match[0], match.start()), line=raw[:match.start()].count(b'\n') + 1,
                               text=match[0].decode('utf8')))
        callbacks = {}
        for match in re.finditer(rb'ClientFuncTable\.[^=]+EventFunc_(\d+) = function[^\r\n]*(.*?)\r\nend', raw, re.S):
            cues = re.findall(rb'NPCQuestYell\(param1, (\d+)\)', match[2])
            duration = re.search(rb'AddSelfTalkTime\("[^"\r\n]*", [0-9.]+, ([0-9.]+),', match[2])
            if cues or duration:
                callbacks[match[1].decode()] = dict(**span(match[0], match.start()),
                    chat_ids=[int(x) for x in cues], self_talk_seconds=float(duration[1]) if duration else None)
        lua[str(event)] = dict(file=path.relative_to(ROOT).as_posix(), archive='SFC/Common.sfc',
            frame_offset=frame, compressed_size=length, compressed_sha256=sha(compressed),
            sha256=sha(raw), length=len(raw), panels=panels, callbacks=callbacks,
            boundary='原客户端回调与面板；不是服务器事件图、死亡累计器或成功回调正文。')

    trees = {p: ast.parse((ROOT / p).read_text('utf8')) for p in
             ('story_opening.py', 'story_places.py', 'story_lingyun.py', 'world_experience_state.py', 'native_fashion.py')}
    opening = trees['story_opening.py']
    death_node = next(n for n in ast.walk(trees['world_experience_state.py']) if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == 'required' for t in n.targets)
                      and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute)
                      and isinstance(n.value.func.value, ast.Dict) and '10160019' in ast.unparse(n.value))
    death = ast.literal_eval(death_node.value.func.value)
    flight = next(n for n in trees['story_lingyun.py'].body if isinstance(n, ast.ClassDef) and n.name == 'SnowFlightLesson')
    durations = {}
    for node in ast.walk(flight):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'lines' for t in node.targets):
            for row in node.value.elts:
                durations[str(ast.literal_eval(row.elts[1]))] = ast.literal_eval(row.elts[0])
    event_end = next(n.value for n in opening.body if isinstance(n, ast.Assign)
                     and any(isinstance(t, ast.Name) and t.id == 'EVENT_END' for t in n.targets))
    done = {str(k.value): ast.literal_eval(v) for k, v in zip(event_end.keys, event_end.values)
            if isinstance(k, ast.Constant) and k.value in (16819, 3302)}
    snow_spec = next(n for n in trees['story_places.py'].body if isinstance(n, ast.Assign)
                     and any(isinstance(t, ast.Name) and t.id == 'SNOW_FLIGHT' for t in n.targets))
    projection = dict(master_areas=literal(opening, 'MASTER_AREAS'),
        snow_cemetery=literal(trees['story_lingyun.py'], 'SNOW_CEMETERY'),
        talks2665=literal(opening, 'TALKS')[2665], mobs13950=literal(opening, 'STORY_MOBS')[13950],
        death_required=death, wait=literal(opening, 'WAIT'), event_end=done,
        snow_spec=[ast.literal_eval(x) for x in snow_spec.value.args], flight_dialogue_seconds=durations)
    fragments = {}
    for name in ('master', 'handle'):
        node = next(n for n in ast.walk(opening) if isinstance(n, ast.FunctionDef) and n.name == name)
        if name == 'handle':
            node = next(n for n in ast.walk(node) if isinstance(n, ast.If)
                        and 'qid in EVENT_END' in ast.unparse(n.test))
        fragments[name] = source_fragment('story_opening.py', node)
    fragments['death_required'] = source_fragment('world_experience_state.py', death_node)
    commit = next(n for n in ast.walk(trees['native_fashion.py']) if isinstance(n, ast.FunctionDef) and n.name == 'commit')
    historical_commit = json.loads(OUT.read_text('utf8'))['source_fragments']['fashion_commit']
    fragments['fashion_commit'] = historical_commit
    original = '\n'.join(historical_commit['text'].splitlines())
    old = '''        if proposed.story_opening.get('quest')==3302:
            from fashion_protocol import decode_set_wire
            selected=proposed.fashion_active
            worn=selected and 5092 in decode_set_wire(bytes.fromhex(proposed.fashion_sets[selected]))['fashion_ids']
            if used_fashion==5092 or worn:
                proposed.story_opening['bits']=1'''
    new = '''        if proposed.story_opening.get('quest')==3302 and used_fashion==5092:
            proposed.story_opening['bits']=1'''
    assert old in original, '初始审计的3302修前文本与已审核草稿不符'
    reviewed = original.replace(old, new)
    gates = [node for node in commit.body if isinstance(node, ast.If)
             and 'proposed.story_opening' in ast.unparse(node.test)]
    assert [ast.dump(node) for node in gates] == [ast.dump(ast.parse(new.strip()).body[0])], '3302必须仅由本次正式使用5092推进'
    assert ast.unparse(commit.body[-1].value.func) == 'self.commit_proposal', 'Fashion.commit必须提交本次物品使用提案'
    import difflib
    draft = ''.join(difflib.unified_diff((original + '\n').splitlines(keepends=True),
        (reviewed + '\n').splitlines(keepends=True),
        fromfile='a/native_fashion.py', tofile='b/native_fashion.py'))
    draft = re.sub(r'@@ -(\d+)(,\d+)? \+(\d+)(,\d+)? @@',
        lambda m: f'@@ -{int(m[1]) + historical_commit["first_line"] - 1}{m[2] or ""} +{int(m[3]) + historical_commit["first_line"] - 1}{m[4] or ""} @@', draft)
    return dict(schema='story-xueyi-objective-source-audit-v1', date='2026-11-26', canonical=str(ROOT),
        path_convention='生产/本地提取文件相对canonical；原artifact相对游戏root；offset零基字节，行号一基。',
        scope=dict(quests=[16819, 2664, 3302, 2665, 2666], excluded=['16818已修成功区域', '共享云城2701及以后',
            '奖励/成长/伤害公式', '服务器图与全包搜索'], original_bytes_read=sum(x[1] for x in QUEST_SPANS.values()),
            cache_exact_resources=8, table_exact_resources=1, common_exact_frames=2,
            preliminary_wrong_root='历史由13950根目录推测13952的3个条目未命中；随后改从MapConfig原13952行读取level_019CL绑定，未扩大搜索'),
        source_sha256=before, source_sha256_after=snapshots(), quests=quests,
        map_config=dict(resource=carrier, envelope=envelope, rows=maps, table_index=table_meta['index_sha256']),
        cache_index_sha256=archive_meta['index_sha256'], configs=configs, lua=lua,
        current_projection=projection, source_fragments=fragments, minimal_patch_draft=draft,
        verified_difference=dict(count=1, quest=3302, original_goal='QRT_USE_ITEM(8104001,1)',
            current_extra_success='Fashion.commit的worn分支：仅换装/保存已持有5092也写bits=1',
            proposed_change='只保留本次正式材料使用used_fashion==5092；生产由父级整合'),
        missing_contracts=[
            dict(subject='16819 event18913', missing='原服务器事件图对10160019/23、10160016/22的死亡累计、去重/顺序和结算回调；当前每名一次是重建值。',
                 observed='原出生点与客户端先血玲珑后玉蝴蝶提示一致；Quest2664只给COMPLETE_EVENT18913，不给KILL数量。'),
            dict(subject='16819 step1', missing='ENTITY10160006/40002的原激活请求、交互条件/成功回调；现300球只取客户端导航点。',
                 observed='原实体位置176014/284163/85514；导航176014/284162/85514，1单位Y差不证明应改成功球。'),
            dict(subject='18913/18914 waits', missing='原服务器阶段转换/固定等待秒数、NPCQuestYell聊天行持续时长和服务器成功回调。',
                 observed='9项AddSelfTalkTime原秒数可比；它们是对白呈现时长，不能冒充原事件成功门槛。'),
            dict(subject='success areas', missing='事件18913阶段到80006/80007/80011的服务器条件节点；18914到300002的服务器结束节点。',
                 observed='原AreaCfg与客户端面板引用吻合；只核实几何、layer0及原引用，不声称恢复服务器图。')],
        conclusion=dict(npc_parameter_differences=0, confirmed_kill_count_differences=0,
            confirmed_wait_seconds_differences=0, success_area_geometry_differences=0,
            kill_count_server_contract_recovered=False, whole_event_server_timing_recovered=False,
            production_modified=False, parent_tests_modified=False, shared_json_or_progress_modified=False,
            original_completion_lock_preserved=True, reward_or_combat_patch_supported=False),
        draft_method_source=reviewed)


def use_item_trial(equip_only, draft=False):
    key = (equip_only, draft)
    if key in TRIALS:
        return TRIALS[key]
    from native_mall import Mall
    from native_fashion import Fashion
    from native_items import EquipmentItem
    from fashion_protocol import build_set_wire
    actor = 0x10000034FA033
    with tempfile.TemporaryDirectory(prefix='xueyi-objective-') as folder:
        effect = SimpleNamespace(powers={0: (280, 280), 1: (500, 500)}, ready_at={}, clock=lambda: 100.)
        material = EquipmentItem(8104001, 5, 17, 0)
        items = SimpleNamespace(actor=actor, save_path=Path(folder) / 'role.json',
            bag=SimpleNamespace(items={} if equip_only else {(2, 17): material}, effect_handler=effect),
            equipment=(), transfers=SimpleNamespace(stack_limits={}))
        events = []
        emit = lambda event, **values: events.append(dict(event=event, **values))
        mall = Mall(items, 'xueyi-objective-isolated', emit)
        fashion = Fashion(mall, dict(career=11, level=1), emit)
        state = copy.deepcopy(mall.store.state)
        state.story_opening = dict(quest=3302, bits=0, since=100000, receipt=[])
        if equip_only:
            ids = [0] * 35
            ids[5] = 5092
            state.fashion_owned = {5092: 0}
            state.fashion_sets[2] = build_set_wire(ids, name='紫刃流萤').hex()
        mall.store._commit(state)
        mall._restore()
        before = copy.deepcopy(mall.store.state.story_opening)
        bag_before = [x.template_id for x in items.bag.items.values()]
        body = b'\3\2' + bytes(4) if equip_only else struct.pack('>BBHi', 1, 2, 17, 0)
        packet = struct.pack('>IIIIQI', 28 + len(body), 0x48a, 0, 1, actor, 0x48a) + body
        if draft:
            evidence = EVIDENCE if EVIDENCE is not None else build()
            module = ast.parse(evidence['draft_method_source'].lstrip())
            namespace = {}
            exec(compile(module, '<unapplied-3302-draft>', 'exec'), {}, namespace)
            with patch.object(Fashion, 'commit', namespace['commit']):
                responses = fashion.handle_request(0x48a, packet)
        else:
            responses = fashion.handle_request(0x48a, packet)
        persisted = json.loads(mall.store.path.read_text('utf8'))
        result = dict(fixture='仅临时Store设置3302检查点与合法既有衣柜；不声称fresh自然前缀已到达此状态',
            career=11, level=1, request_mid='0x48a', action='equip_saved_set' if equip_only else 'use_material',
            before=before, after=mall.store.state.story_opening, bag_before=bag_before,
            bag_after=[x.template_id for x in items.bag.items.values()],
            fashion_collected_events=[x for x in events if x['event'] == 'fashion_collected'],
            response_opcodes=[hex(int.from_bytes(x[4:8], 'big')) for x in responses],
            response_error=struct.unpack_from('>i', next(p for p in responses if int.from_bytes(p[4:8], 'big') == 0x48b), 12)[0],
            persisted_bits=persisted['story_opening']['bits'], draft_in_memory=draft)
        assert result['response_error'] == 0, result
    result['temporary_store_cleaned'] = not Path(folder).exists()
    TRIALS[key] = result
    return result


EVIDENCE = None
TRIALS = {}


class ObjectiveSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proof = EVIDENCE if EVIDENCE is not None else build()

    def test_original_nonreward_requests_and_npc_binding(self):
        rows = self.proof['quests']
        expected = {2664: ('QRT_COMPLETE_EVENT', 18913, 0), 3302: ('QRT_USE_ITEM', 8104001, 1),
                    2665: ('QRT_NPC_TALK', 10160048, 0), 2666: ('QRT_COMPLETE_EVENT', 18914, 0)}
        for qid, goal in expected.items():
            requests = rows[str(qid)]['requests']
            row = next(r['attributes'] for r in requests if r['attributes']['requestIndex'] == ('1' if qid == 2664 else '0'))
            self.assertEqual((row['enumGoal'], int(row['dwGoalParam1']), int(row['nGoalParam2'])), goal)
        self.assertEqual(self.proof['current_projection']['talks2665'], {0: (10160048, 249)})
        points = self.proof['configs']['10038/MonsterPointConfig.xml']['rows']
        self.assertEqual([(int(r['attributes']['InstanceID']), int(r['attributes']['TypeId'])) for r in points],
                         [(249, 10160048), (250, 10160051)])

    def test_sparring_npcs_and_current_count_not_promoted_to_server_contract(self):
        proof = self.proof
        points = {int(r['attributes']['InstanceID']): r['attributes']
                  for r in proof['configs']['13950/MonsterPointConfig.xml']['rows']}
        for slot, values in proof['current_projection']['mobs13950'].items():
            row = points[slot]
            self.assertEqual(values, tuple(int(row[k]) for k in ('TypeId', 'PosX', 'PosY')))
        self.assertEqual(proof['current_projection']['death_required'], {4: (23, 10160019), 5: (22, 10160016)})
        self.assertFalse(proof['conclusion']['kill_count_server_contract_recovered'])

    def test_original_success_area_geometry_and_layers(self):
        areas = {int(r['attributes']['AreaID']): r['attributes']
                 for r in self.proof['configs']['13950/AreaCfg.xml']['rows']}
        comparisons = [(self.proof['current_projection']['master_areas'][step], areas[aid])
                       for step, aid in ((3, 80006), (6, 80007), (7, 80011))]
        comparisons.append((self.proof['current_projection']['snow_cemetery'],
                            self.proof['configs']['13952/AreaCfg.xml']['rows'][0]['attributes']))
        for projected, original in comparisons:
            self.assertEqual(projected, dict(shape=original['AreaType'], x=int(original['PosX']),
                y=int(original['PosY']), radius=int(original['LRange'])))
            self.assertEqual(original['AlignedLayer'], '0')
            self.assertEqual(original['EnableRH'], 'false')

    def test_known_self_talk_seconds_and_completion_locks(self):
        proof = self.proof
        callbacks = proof['lua']['18914']['callbacks']
        known = {cue: row['self_talk_seconds'] for cue, row in callbacks.items() if row['self_talk_seconds'] is not None}
        self.assertEqual(len(known), 9)
        for cue, seconds in known.items():
            self.assertEqual(proof['current_projection']['flight_dialogue_seconds'][cue], seconds, cue)
        self.assertEqual(proof['current_projection']['event_end'], {'16819': 10, '3302': 1})
        self.assertEqual(proof['current_projection']['snow_spec'], [2666, 521653, 18914, 10038, 1306, 0, 3])
        self.assertIn("row['bits'] != EVENT_END[qid]", proof['source_fragments']['handle']['text'])
        self.assertTrue(proof['conclusion']['original_completion_lock_preserved'])


class OriginalUseItemGateTests(unittest.TestCase):
    def test_equipping_without_material_use_keeps_original_use_goal_locked(self):
        result = use_item_trial(True)
        self.assertEqual(result['fashion_collected_events'], [])
        self.assertEqual(result['bag_before'], result['bag_after'])
        self.assertEqual(result['persisted_bits'], 0, result)

    def test_actual_material_use_still_completes(self):
        result = use_item_trial(False)
        self.assertEqual(result['bag_before'], [8104001])
        self.assertEqual(result['bag_after'], [])
        self.assertEqual(len(result['fashion_collected_events']), 1)
        self.assertEqual(result['persisted_bits'], 1)


class DraftUseItemGateTests(unittest.TestCase):
    def test_equipping_without_material_use_keeps_original_use_goal_locked(self):
        self.assertEqual(use_item_trial(True, draft=True)['persisted_bits'], 0)

    def test_actual_material_use_still_completes(self):
        self.assertEqual(use_item_trial(False, draft=True)['persisted_bits'], 1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    if args.write:
        assert not OUT.exists() and not DRAFT.exists(), '保留已有历史，不覆盖既有专项审计/草稿'
    EVIDENCE = build()
    if not args.write:
        saved = json.loads(OUT.read_text('utf8'))
        for key in ('quests', 'map_config', 'configs', 'lua', 'current_projection', 'minimal_patch_draft'):
            assert json.loads(json.dumps(EVIDENCE[key])) == saved[key], key
        assert DRAFT.read_text('utf8') == EVIDENCE['minimal_patch_draft']
        print('Exact source spans, 8 map resources, 2 Lua frames, historical draft and reviewed current Fashion.commit verified; no replay.')
    else:
        validations = []
        for case in (ObjectiveSourceTests, OriginalUseItemGateTests, DraftUseItemGateTests):
            output = io.StringIO()
            started = time.perf_counter()
            result = unittest.TextTestRunner(stream=output, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(case))
            validations.append(dict(case=f'static.story_xueyi_objective_source_probe.{case.__name__}',
                tests=result.testsRun, failures=len(result.failures), errors=len(result.errors),
                seconds=round(time.perf_counter() - started, 3), output=output.getvalue()))
        EVIDENCE['validation'] = validations
        EVIDENCE['isolated_measurements'] = [use_item_trial(equip, draft) for draft in (False, True) for equip in (True, False)]
        EVIDENCE.pop('draft_method_source')
        EVIDENCE['source_sha256_after'] = snapshots()
        EVIDENCE['parallel_source_changes_during_probe'] = [p for p in INPUTS
            if EVIDENCE['source_sha256'][p] != EVIDENCE['source_sha256_after'][p]]
        EVIDENCE['validation_interpretation'] = '修前换装误推进应失败；正式材料使用应通过。草稿只在内存验证，未应用生产。未运行父级大测试或自然长链。'
        DRAFT.write_text(EVIDENCE['minimal_patch_draft'], encoding='utf8', newline='\n')
        OUT.write_text(json.dumps(EVIDENCE, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
        print(json.dumps(dict(file=str(OUT), validation=[{k:v for k,v in x.items() if k != 'output'} for x in validations],
            confirmed_differences=1, production_modified=False), ensure_ascii=False))
