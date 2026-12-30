"""18811 分支与足迹来源的只读定点审计；只写同名独占报告。"""
import argparse
import hashlib
import importlib.util
import json
import mmap
from pathlib import Path
import re
import struct
import sys
import time
import unittest
import xml.etree.ElementTree as ET

from compression.zstd import decompress, ZstdError


ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT.parents[1]
TABLE = GAME / 'analysis/server_build/out/tablebin_decomp.bin'
OUTPUT = ROOT / 'static/cloud_trace_18811_branch_resolution.json'
TERMS = (b'yc_xs_18811', b'10150019', b'20210049', b'762236',
         b'ENTITY_YC_C_JY3', b'ENTITY_YC_C_XZJY', b'yc_jiaoyin_01')
ENTITY_ROWS = {10150016: (1671921340, 1671921888),
               10150034: (1671932042, 1671932675),
               10150039: (1671935105, 1671935741),
               10150052: (1671943417, 1671944046)}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def xml(raw):
    return ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))


def file_source(path):
    with path.open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=path.as_posix(), bytes=path.stat().st_size, sha256=sha)


def table_range(stream, start, end):
    stream.seek(start)
    raw = stream.read(end - start)
    if len(raw) != end - start:
        raise ValueError(f'原表区间不完整：{start}:{end}')
    return raw, dict(offset=start, end_offset=end, sha256=digest(raw))


def frame(stream, position):
    stream.seek(position - 4)
    size, = struct.unpack('<I', stream.read(4))
    return decompress(stream.read(size))


def positions(raw, term):
    found, start = [], 0
    while (at := raw.find(term, start)) >= 0:
        start = at + len(term)
        if term.isdigit() and (raw[at-1:at].isdigit() or raw[start:start+1].isdigit()):
            continue
        found.append(at)
    return found


def scan_archive(path):
    hits, empty, errors = [], [], []
    decoded = total = 0
    with path.open('rb') as stream:
        magic, version, count = struct.unpack('<III', stream.read(12))
        if (magic, version) != (0x1a434653, 4):
            raise ValueError(f'SFC头不符：{path}')
        index_raw = stream.read(count * 12)
        if len(index_raw) != count * 12:
            raise ValueError(f'SFC索引不完整：{path}')
        for key, offset in sorted(struct.iter_unpack('<QI', index_raw), key=lambda row: row[1]):
            stream.seek(offset)
            size, = struct.unpack('<I', stream.read(4))
            if not size:
                empty.append(dict(frame=offset+4, key=f'{key:#x}', compressed_bytes=0))
                continue
            compressed = stream.read(size)
            if len(compressed) != size:
                raise ValueError(f'SFC负载不完整：{path}:{offset}')
            try:
                raw = decompress(compressed)
            except ZstdError as error:
                errors.append(dict(frame=offset+4, error=str(error)))
                continue
            decoded += 1
            total += len(raw)
            matches = []
            for term in TERMS:
                found = positions(raw, term)
                if found:
                    matches.append(dict(term=term.decode(), count=len(found), offsets=found,
                                        first_context=raw[max(0, found[0]-100):found[0]+220].decode('utf8', 'replace')))
            if matches:
                hits.append(dict(frame=offset+4, key=f'{key:#x}', bytes=len(raw),
                                 sha256=digest(raw), head=raw[:100].decode('utf8', 'replace'), matches=matches))
    result = dict(archive=path.as_posix(), bytes=path.stat().st_size, index_count=count,
                  index_sha256=digest(index_raw), decoded=decoded, decoded_bytes=total,
                  empty_entries=empty, errors=errors, hits=hits,
                  scope='逐索引解压后的UTF-8/ASCII字面检索；数字限制独立数字边界。未覆盖其他SFC、UTF-16、二进制ID或服务端资源。')
    print(f'{path.name}: decoded={decoded}, empty={len(empty)}, errors={len(errors)}, hit_frames={len(hits)}', flush=True)
    return result


def native_notification():
    spec = importlib.util.spec_from_file_location('trace18811_native', ROOT/'static/current_listen_static.py')
    native = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(native)
    sources = {key: file_source(path) for key, path in
               (('disk_pe', native.EXE_PATH), ('historical_text', native.DUMP_PATH), ('historical_map', native.MAP_PATH))}
    ranges = []
    for name, address, size in (('lua_name', 0x558e6f8, 21), ('lua_registration', 0x5327460, 16),
                                ('quest_notification', 0x21756f0, 0xd1),
                                ('quest_display_refresh', 0x3378a60, 0x341),
                                ('task_title', 0x54e2fb0, 10), ('task_description', 0x54e2fc0, 9)):
        raw = native.rd(address, size)
        if len(raw) != size:
            raise ValueError(f'原客户端区间不完整：{address:#x}')
        for region in native.MAP['regions']:
            if region['va'] <= address and address+size <= region['va']+region['size']:
                source, offset = 'historical_text', region['off']+address-region['va']
                break
        else:
            source, offset = 'disk_pe', native.PE.get_offset_from_rva(address-native.IB)
        record = dict(name=name, va=f'{address:#x}', source=source, offset=offset,
                      bytes=len(raw), sha256=digest(raw), raw_hex=raw.hex())
        if name in ('quest_notification', 'quest_display_refresh'):
            record['instructions'] = [dict(va=f'{ins.address:#x}', bytes=ins.bytes.hex(),
                                           instruction=ins.mnemonic+' '+ins.op_str)
                                      for ins in native.MD.disasm(raw, address)]
        ranges.append(record)
    return dict(authority='离线历史代码转储与当前磁盘PE静态数据；未执行客户端代码', sources=sources, ranges=ranges,
                observed=['CloudCitySetNewQuest注册到0x21756f0。',
                          '绑定将单个任务ID写入对象+0x114，更新时间字段+0x128后调用0x3378a60。',
                          '0x3378a60读取+0x114，构造taskDesc/taskTitle字段。'],
                inference='任务接取回调具有客户端显示通知用途；该调用不能证明18811的服务端分支或完成动作。',
                limits='没有恢复服务端实现；不能从客户端UI路径排除独立服务端状态机。',
                rea=dict(operation='get_evidence_bundle(detail=summary)', procedure='0x21756f0',
                         matching_retained_records=0, native_claims_are_manual_static_analysis=True))


def build_report():
    source_path = ROOT/'static/cloud_trace_sources.json'
    manifest = json.loads(source_path.read_text('utf8'))
    quests, entities = {}, {}
    with TABLE.open('rb') as stream:
        for qid in (2902, 2903, 2904, 2905):
            ref = manifest['quests'][str(qid)]
            raw, record = table_range(stream, ref['offset'], ref['end_offset'])
            if record['sha256'] != ref['sha256']:
                raise ValueError(f'原任务字节与既有证据不符：{qid}')
            node = xml(raw)
            record.update(name=node.attrib['szStepName'], accept_event=node.attrib['acceptEvent'],
                          finish_event=node.attrib['finishEvent'], commit_event=node.attrib['commitEvent'],
                          goals=[dict(n.attrib) for n in node.iter('request') if 'requestIndex' in n.attrib])
            quests[str(qid)] = record
        for identity, (start, end) in ENTITY_ROWS.items():
            raw, record = table_range(stream, start, end)
            record.update(namespace='EntityTable', attributes=xml(raw).attrib, raw_xml=raw.decode('utf8'))
            entities[str(identity)] = record
    with TABLE.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        event_hits = []
        for at in positions(mapping, b'18811'):
            start = mapping.rfind(b'<', max(0, at-2500), at)
            end = mapping.find(b'>', at, at+2500)+1
            raw = mapping[start:end]
            event_hits.append(dict(match_offset=at, tag_offset=start, end_offset=end,
                                   sha256=digest(raw), raw_tag=raw.decode('utf8')))
    assets, roots = {}, {}
    with (GAME/'Cache/otherbin.sfc').open('rb') as stream:
        for name, position in (('AreaCfg', 299936385), ('SeqPathPoint', 119046555),
                               ('EntityPointConfig', 203179493), ('MonsterPointConfig', 208799643)):
            raw = frame(stream, position)
            assets[name] = dict(archive=(GAME/'Cache/otherbin.sfc').as_posix(), frame=position,
                                bytes=len(raw), sha256=digest(raw))
            roots[name] = xml(raw)
        effect_raw = frame(stream, 38101519)
        effect = dict(archive=(GAME/'Cache/otherbin.sfc').as_posix(), frame=38101519,
                      bytes=len(effect_raw), sha256=digest(effect_raw),
                      observed_format='EffectEditingData',
                      original_resource_string='DATA.SFX.FxUp.Effect.EditorRes.WF6.yc_jiaoyin_01_fx',
                      literal_ranges=[dict(text=term.decode(), offset=effect_raw.index(term), bytes=len(term),
                                           sha256=digest(term)) for term in
                                      (b'EffectEditingData', b'yc_jiaoyin_01', b'Decal[New]',
                                       b'foot_xq_01.dds', b'foot_xs_001_a.dds')],
                      limits='原始效果编辑数据直接含Decal及纹理名；未解码完整效果结构、渲染或证明18811绑定。')
    entity_points = {str(identity): [dict(n.attrib) for n in roots['EntityPointConfig'].iter()
                                   if n.get('TypeId') == str(identity)] for identity in ENTITY_ROWS}
    regions = [dict(n.attrib) for n in roots['AreaCfg'].iter()
               if n.get('AreaID') in ('80016', '80017', '80024', '80071')]
    monkey_path = [dict(n.attrib) for n in roots['SeqPathPoint'].iter() if n.get('FlockID') == '90093']
    monkey_points = [dict(n.attrib) for n in roots['MonsterPointConfig'].iter() if n.get('TypeId') == '10150039']
    client_raw = (ROOT/manifest['event_client']['path']).read_bytes()
    callback_cues = [int(cue) for cue in re.findall(rb'^\s*\[(\d+)\] = ClientFuncTable\.', client_raw, re.M)]
    quest_client = (ROOT/manifest['quest_client']['path']).read_bytes()
    callback = re.search(rb'function DgnEventCloudCityNewQuest\(questID\)(.*?)end', quest_client, re.S)
    scans = [scan_archive(GAME/path) for path in ('SFC/Common.sfc', 'Cache/otherbin.sfc',
                                                'SFC/World_LEVEL_51DXY_RemainingFiles.sfc')]
    return dict(schema='cloud-trace-18811-branch-resolution-v1', date='2026-11-25', canonical_root=ROOT.as_posix(),
                decision=dict(status='locked', production_patch=False, dynamic_footprint_spawns_recovered=False,
                              server_branch_selector_recovered=False, event_state_graph_recovered=False,
                              authoritative_completion_recovered=False),
                sources=dict(table=dict(path=TABLE.as_posix(), bytes=TABLE.stat().st_size),
                             existing_audit=file_source(ROOT/'static/story_cloud_2902_audit.json'),
                             trace_manifest=file_source(source_path), trace_module=file_source(ROOT/'story_cloud_trace.py'),
                             focused_script=file_source(Path(__file__)), scene_assets=assets),
                quest_contracts=quests,
                branch_resolution=dict(
                    observed='2902目标0、2904目标0、2905目标1均为QRT_COMPLETE_EVENT/18811，nGoalParam2/3/4均为0、nGoalParam5为空。目标没有不同分支参数。',
                    quest_accept_callback_body=callback[1].decode('utf8').strip(),
                    client_callback_ids=callback_cues,
                    source_selector_expression=None,
                    inferred_required_context='必须区分当前任务/目标及事件阶段；这是由任务契约推出的必要约束，不是已恢复的原选择器。',
                    unknown='原服务端以任务条件、持久事件阶段还是其他剧情变量选分支，以及取消/重登后如何恢复，均未见原始条件与边。',
                    callback_limit='同一s_stage01客户端回调表覆盖脚印、秦逸之、灵猴；注册顺序不等于执行边或完成顺序。'),
                footprint_candidates=dict(
                    existing_npc=manifest['definitions']['10150019'],
                    entities=entities, public_entity_points=entity_points, original_effect_asset=effect,
                    event_associations={str(qid): None for qid in (10150016, 10150019, 10150034, 10150039)},
                    conclusion='Entity10150034/10150039明确使用yc_jiaoyin_01；唯一已见10150034固定点不在2902导航附近。三种Entity与NPC脚印均未恢复18811绑定，不能任选替代。',
                    namespace_limit='Entity10150039是雪子脚印2，NPC10150039是灵猴；Entity10150052的导航重合不能忽略其16624任务条件。'),
                spatial_sources=dict(regions=regions, monkey_path_90093=monkey_path, monkey_npc_points=monkey_points,
                    anchors=[dict(quest=2902, goal=0, source='AreaCfg/80024', relationship='导航坐标与半径吻合；不是事件完成证据'),
                             dict(quest=2904, goal=0, source='EntityPointConfig/40894/Entity10150052',
                                  relationship='坐标吻合，但Entity定义的可见与可交互条件均为IsQuestAccepted(16624)，不能归入2904'),
                             dict(quest=2905, goal=0, source='AreaCfg/80071', relationship='原目标明确QRT_ENTER_AREA，仅属于目标0'),
                             dict(quest=2905, goal=1, source='SeqPathPoint/Flock90093/400327',
                                  relationship='路径末点吻合灵猴对话导航；缺18811选择/移动调度和目标1完成绑定')],
                    rejected_substitutions='坐标重合、踩区、客户端倒计时、路径经过或通用事件协议都不能替代原事件成功。'),
                native_quest_notification=native_notification(),
                bounded_search=dict(table_event_number=dict(source=TABLE.as_posix(), searched_bytes=TABLE.stat().st_size,
                                                           exact_integer_hits=event_hits),
                                    terms=[term.decode() for term in TERMS], archive_scans=scans,
                                    absent_scope='仅列出的原表与三个包；不宣称全部游戏/服务端包均不存在。'),
                evidence_gaps=[dict(id='selector', missing='18811原服务端任务/阶段分支判定表达式与各分支入口'),
                               dict(id='spawns', missing='2902所属脚印模板、生成动作、坐标、朝向、层及清理生命周期'),
                               dict(id='transitions', missing='足迹到中断/发现尸体的触发边、目标约束、取消与重登恢复点'),
                               dict(id='completion', missing='分别推进2902/0、2904/0、2905/1的权威成功动作及持久化/幂等约束')],
                parent_handoff=dict(shared_routing_or_progress_changed=False,
                                    production_action='保留原2902锁；当前证据不支持父级接入生产。',
                                    next_evidence='取得yc_xs_18811_s_stage01服务端图/脚本及生成子对象表，或能归因到三个任务的原始事件记录。'),
                scope='仅离线读取资源、历史代码和磁盘PE；无角色Store、真实存档、游戏进程、网络连接或重启。')


class BranchResolutionEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not hasattr(cls, 'report'):
            cls.report = json.loads(OUTPUT.read_text('utf8'))

    def test_shared_event_targets_have_no_branch_parameter(self):
        expected = {2902: 0, 2904: 0, 2905: 1}
        with TABLE.open('rb') as stream:
            for qid, index in expected.items():
                row = self.report['quest_contracts'][str(qid)]
                raw, evidence = table_range(stream, row['offset'], row['end_offset'])
                self.assertEqual(evidence['sha256'], row['sha256'])
                node = xml(raw)
                goals = [n.attrib for n in node.iter('request') if n.get('enumGoal') == 'QRT_COMPLETE_EVENT']
                self.assertEqual(len(goals), 1)
                goal, = goals
                self.assertEqual((goal['requestIndex'], goal['dwGoalParam1']), (str(index), '18811'))
                self.assertEqual([goal[k] for k in ('nGoalParam2', 'nGoalParam3', 'nGoalParam4', 'nGoalParam5')], ['0', '0', '0', ''])
                self.assertEqual(node.get('acceptEvent'), f'DgnEventCloudCityNewQuest({qid})')
        self.assertIsNone(self.report['branch_resolution']['source_selector_expression'])

    def test_original_footprint_entity_namespaces_and_effect(self):
        candidates = self.report['footprint_candidates']
        with TABLE.open('rb') as stream:
            for identity, row in candidates['entities'].items():
                raw, evidence = table_range(stream, row['offset'], row['end_offset'])
                self.assertEqual(evidence['sha256'], row['sha256'])
                self.assertEqual(xml(raw).get('m_nID'), identity)
        self.assertEqual(candidates['entities']['10150039']['attributes']['m_szName'], '雪子脚印2')
        for identity in ('10150034', '10150039'):
            self.assertEqual(candidates['entities'][identity]['attributes']['m_szGatherEffectPath'], 'yc_jiaoyin_01')
        point, = candidates['public_entity_points']['10150034']
        self.assertEqual((point['InstanceID'], point['PosX'], point['PosY'], point['PosZ']), ('40357', '202496', '161286', '39190'))
        self.assertEqual(candidates['public_entity_points']['10150016'], [])
        self.assertEqual(candidates['public_entity_points']['10150039'], [])
        self.assertEqual({n['TypeId'] for n in self.report['spatial_sources']['monkey_npc_points']}, {'10150039'})

    def test_overlapping_branch_anchors_preserve_foreign_quest_constraints(self):
        definition = self.report['footprint_candidates']['entities']['10150052']['attributes']
        self.assertEqual(definition['m_szCondition'], 'return IsQuestAccepted(16624)')
        self.assertEqual(definition['m_szVisibleCondition'], 'return IsQuestAccepted(16624)')
        with (GAME/'Cache/otherbin.sfc').open('rb') as stream:
            for name, ref in self.report['sources']['scene_assets'].items():
                self.assertEqual(digest(frame(stream, ref['frame'])), ref['sha256'], name)
        goals = self.report['quest_contracts']['2905']['goals']
        self.assertEqual((goals[0]['enumGoal'], goals[0]['nGoalParam2']), ('QRT_ENTER_AREA', '80071'))
        last = max(self.report['spatial_sources']['monkey_path_90093'], key=lambda row: int(row['PathIndex']))
        self.assertEqual((last['InstanceID'], last['PosX'], last['PosY'], last['PosZ']), ('400327', '221708', '118550', '37364'))

    def test_footprint_effect_asset_contains_original_decal_and_texture_names(self):
        effect = self.report['footprint_candidates']['original_effect_asset']
        with Path(effect['archive']).open('rb') as stream:
            raw = frame(stream, effect['frame'])
        self.assertEqual(digest(raw), effect['sha256'])
        self.assertEqual(len(raw), 23826)
        for item in effect['literal_ranges']:
            block = raw[item['offset']:item['offset']+item['bytes']]
            self.assertEqual(block.decode(), item['text'])
            self.assertEqual(digest(block), item['sha256'])
        self.assertIn(effect['original_resource_string'].encode(), raw)
        self.assertTrue(all(value is None for value in self.report['footprint_candidates']['event_associations'].values()))

    def test_accept_callback_has_client_display_notification_evidence(self):
        native = self.report['native_quest_notification']
        rows = {row['name']: row for row in native['ranges']}
        for row in rows.values():
            with Path(native['sources'][row['source']]['path']).open('rb') as stream:
                stream.seek(row['offset'])
                raw = stream.read(row['bytes'])
            self.assertEqual(digest(raw), row['sha256'])
            self.assertEqual(raw.hex(), row['raw_hex'])
        self.assertEqual(bytes.fromhex(rows['lua_registration']['raw_hex']), struct.pack('<QQ', 0x558e6f8, 0x21756f0))
        self.assertIn(bytes.fromhex('89b814010000'), bytes.fromhex(rows['quest_notification']['raw_hex']))
        self.assertEqual(bytes.fromhex(rows['task_description']['raw_hex']), b'taskDesc\0')
        self.assertEqual(bytes.fromhex(rows['task_title']['raw_hex']), b'taskTitle\0')
        self.assertEqual(self.report['branch_resolution']['quest_accept_callback_body'], 'qs.CloudCitySetNewQuest(questID)')

    def test_bounded_archive_scan_accounts_for_all_index_entries(self):
        scans = self.report['bounded_search']['archive_scans']
        self.assertEqual([row['index_count'] for row in scans], [19189, 244186, 66153])
        for scan in scans:
            self.assertEqual(scan['decoded']+len(scan['empty_entries'])+len(scan['errors']), scan['index_count'])
            self.assertEqual(scan['errors'], [])
            with Path(scan['archive']).open('rb') as stream:
                stream.seek(12)
                self.assertEqual(digest(stream.read(scan['index_count']*12)), scan['index_sha256'])
                for hit in scan['hits']:
                    self.assertEqual(digest(frame(stream, hit['frame'])), hit['sha256'])
        self.assertEqual(scans[0]['empty_entries'][0]['frame'], 81084927)
        for scan in scans[1:]:
            self.assertFalse(any(match['term'] in ('yc_xs_18811', '10150019', '20210049', '762236')
                                 for hit in scan['hits'] for match in hit['matches']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='重建独占JSON并运行本脚本唯一TestCase')
    args = parser.parse_args()
    if not args.write:
        parser.error('请用--write重建审计；单独验证可指定BranchResolutionEvidenceTests')
    if ROOT != Path('D:/天涯明月刀/analysis/codex_takeover'):
        raise ValueError('仅允许canonical目录')
    report = build_report()
    BranchResolutionEvidenceTests.report = report
    started = time.monotonic()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(BranchResolutionEvidenceTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    report['validation'] = dict(command='E:/Python315/python.exe -B static/audit_cloud_trace_18811_branches.py --write',
                                workdir=ROOT.as_posix(), case='BranchResolutionEvidenceTests',
                                tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
                                test_elapsed_seconds=round(time.monotonic()-started, 3),
                                exit_code=0 if result.wasSuccessful() else 1,
                                scope='只验证本轮原资源与分支来源；未运行旧导航/拒交测试，也未重放原事件成功。')
    report['written_files'] = ['static/audit_cloud_trace_18811_branches.py', 'static/cloud_trace_18811_branch_resolution.json']
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=OUTPUT.as_posix(), decision=report['decision'], validation=report['validation']), ensure_ascii=False))
    return report['validation']['exit_code']


if __name__ == '__main__':
    sys.exit(main())
