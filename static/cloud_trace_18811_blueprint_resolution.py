"""18811 候选在原294行蓝图表中的离线定位；不加载任务或操作游戏。"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import time
import unittest
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
GAME = ROOT.parents[1]
sys.path.insert(0, str(HERE))
import cloud_mechanism1753_resource_resolution as blueprint

OUTPUT = HERE / 'cloud_trace_18811_blueprint_resolution.json'
ENTITY_IDS = (10150034, 10150039, 10150019, 10150016)
NAME_TERMS = ('18811', '2902', '2904', '2905', 'yungui', 'trace',
              'jiaoyin', 'zongji', 'kunju', 'linghou', 'yizhi',
              '脚印', '踪迹', '困局', '2901', '2903')
PLAIN_SHA256 = '523363745d41e10aeaca077243e56784d187e9b6725a47cee60efeccc2cda1e9'
NAMESPACE_RANGES = {
    'NpcTable/10150016': (477585634, 477588316),
    'EntityTable/10150016': (1671921340, 1671921888),
    'EntityTable/10150034': (1671932042, 1671932675),
    'EntityTable/10150039': (1671935105, 1671935741),
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def source_file(path):
    raw = path.read_bytes()
    return dict(path=path.as_posix(), bytes=len(raw), sha256=digest(raw))


def build_evidence():
    if ROOT != Path('D:/天涯明月刀/analysis/codex_takeover'):
        raise ValueError('仅允许canonical目录')
    prior_path = HERE / 'cloud_mechanism1753_resource_resolution.json'
    prior = json.loads(prior_path.read_text('utf8'))['recovered_blueprint']
    branch_path = HERE / 'cloud_trace_18811_branch_resolution.json'
    branch = json.loads(branch_path.read_text('utf8'))
    index, index_evidence = blueprint.read_index('SFC/TableBin.sfc')
    resource, encoded = blueprint.resource('SFC/TableBin.sfc', index,
        blueprint.resolve(blueprint.LOGICAL, True))
    plain, envelope = blueprint.unwrap(encoded, 'BluePrintRuntimeTable')
    rows, parsed = blueprint.parse_blueprint(plain)
    if resource['archive_offset'] != 800766 or envelope['plain_sha256'] != PLAIN_SHA256:
        raise ValueError('蓝图载体与已恢复原件不符')
    if (parsed['row_count'], parsed['point_count']) != (294, 1850):
        raise ValueError('原294行/1850点未完整恢复')
    if parsed != prior['parsed']:
        raise ValueError('复用解析结果与原1753报告不符')

    inventory = []
    for row in rows:
        start, size = row['plain_offset'], row['plain_size']
        inventory.append({k: row[k] for k in ('ordinal', 'szName', 'iCenterInstId',
            'bMapBluePrint', 'stLocation', 'plain_offset', 'plain_size')} |
            dict(point_count=len(row['points']), sha256=digest(plain[start:start+size])))
    name_queries = {term: [row['ordinal'] for row in rows
                          if term.casefold() in row['szName'].casefold()]
                    for term in NAME_TERMS}
    selected = {ordinal for matches in name_queries.values() for ordinal in matches}
    named_rows = []
    for row in rows:
        if row['ordinal'] not in selected:
            continue
        start, size = row['plain_offset'], row['plain_size']
        named_rows.append(dict(row, sha256=digest(plain[start:start+size]),
            raw_hex=plain[start:start+size].hex(), layer=None,
            script_name_from_resource=row['szName'],
            inferred_finish_symbol=f"GamePlay.BluePrint.{row['szName']}.OnGBPFinish_{row['iCenterInstId']}",
            script_body_recovered=False,
            interpretation='szName为实际资源脚本stem；finish符号仅沿用已知格式推导，未取得函数体或任务/18811绑定。'))

    references = {}
    for entity_id in ENTITY_IDS:
        parents = []
        for row in rows:
            points = [point for point in row['points'] if point['iEntityId'] == entity_id]
            if points:
                parents.append(dict(parent_ordinal=row['ordinal'],
                    parent_name=row['szName'], center_id=row['iCenterInstId'],
                    parent_location=row['stLocation'],
                    parent_plain_offset=row['plain_offset'], parent_layer=None,
                    points=[dict(point, layer=None,
                        sha256=digest(plain[point['plain_offset']:point['plain_offset']+point['plain_size']]))
                            for point in points]))
        references[str(entity_id)] = dict(field='iEntityId',
            point_count=sum(len(parent['points']) for parent in parents),
            parent_count=len(parents), parents=parents,
            namespace_binding='未恢复eQSRuntimeBPItemType枚举映射；保持数值引用，不从同号定义推断NPC/Entity。')

    table_path = GAME / 'analysis/server_build/out/tablebin_decomp.bin'
    namespace_candidates = {}
    with table_path.open('rb') as stream:
        for key, (start, end) in NAMESPACE_RANGES.items():
            stream.seek(start)
            raw = stream.read(end-start)
            node = ET.fromstring(raw.rstrip(b'>') + b'/>') if key.startswith('NpcTable/') else ET.fromstring(raw)
            namespace_candidates[key] = dict(offset=start, end_offset=end,
                sha256=digest(raw), attributes=node.attrib)
        quest = branch['quest_contracts']['2903']
        stream.seek(quest['offset'])
        raw = stream.read(quest['end_offset']-quest['offset'])
    if digest(raw) != quest['sha256']:
        raise ValueError('原2903任务行与既有来源不符')
    node = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
    goal, = [goal.attrib for goal in node.iter('request')
             if goal.get('enumGoal') == 'QRT_FINISH_MECHANISM']

    return dict(schema='cloud-trace-18811-blueprint-resolution-v1', date='2026-11-25',
        canonical_root=ROOT.as_posix(),
        decision=dict(status='locked_blueprint_candidates_recovered',
            original_selector_recovered=False, dynamic_2902_spawns_recovered=False,
            event_state_graph_recovered=False, authoritative_success_recovered=False,
            production_modified=False, shared_progress_modified=False),
        sources=dict(reused_parser=source_file(HERE/'cloud_mechanism1753_resource_resolution.py'),
            parser_evidence=source_file(prior_path), prior_branch_report=source_file(branch_path),
            focused_script=source_file(Path(__file__)), table=dict(path=table_path.as_posix(), bytes=table_path.stat().st_size)),
        recovered_blueprint=dict(resource=resource, archive_index=index_evidence,
            envelope=envelope, parsed=parsed, schema=prior['schema']),
        row_inventory=inventory,
        name_queries=dict(field='szName', comparison='对全部294行做casefold子串匹配；空列表仅限本表字段。', matches=name_queries),
        named_rows=named_rows, numeric_reference_queries=references,
        namespace_candidates=namespace_candidates,
        quest_binding_crosscheck=dict(quest=2903,
            source_range={k: quest[k] for k in ('offset', 'end_offset', 'sha256')},
            mechanism_goal=goal,
            observed='Quest_2904_1的实际centerID为1180；原任务2903目标1明确QRT_FINISH_MECHANISM/1180/map10046。',
            conclusion='脚本名里的2904不能单独证明任务2904归属；机制目标号是独立任务契约，不证明该蓝图脚本如何成功。'),
        findings=[
            '实际名称Quest_2902_1命中ordinal144/center1925/5子点；其stLocation和子点坐标已恢复，未见上述脚印ID，缺原事件绑定。',
            '实际名称Quest_2904_1命中ordinal145/center1180/8子点；其中2128的iEntityId为10150008，与2903目标0数字相同，但仍保留原运行时类型和未恢复脚本的限制。',
            'Guide_2903_1命中ordinal162/center10400041；子点10400043的iEntityId为10150016，raw type=6，未证明是Entity脚印或2902动态生成。',
            '10150034/10150039/10150019在本表全部1850点的iEntityId中均为0命中；10150016有52点/32父蓝图，均保留原始类型值。',
            'NpcTable/10150016为“空”，EntityTable/10150016为“奇怪的脚印”；同号引用须有运行时类型映射后才可定命名空间。',
            '本schema没有layer字段；坐标和旋转按原float保留，不将iAreaTolerateHeight、bServerCfg或Z推作layer。',
        ],
        limits=[
            '只读取一个已知TableBin资源及其归档索引、原表几个已知片段；没有重跑三个包的全文扫描。',
            '294行覆盖仅指本planes_521520资源；未命中不代表其他蓝图表、动态脚本、VFS路径或服务端资源缺失。',
            '没有取得新脚本正文、18811调度/selector、2902动态spawn与成功边；名称、坐标、区域、倒计时、通用事件协议均不能作为原成功。',
            '脚本名来自szName字段；OnGBPFinish符号仅按已知命名模板推导，没有执行或定位该函数体。',
            '未补取MapConfig对map10046与该plane蓝图表的直接绑定；沿用资源目录与既有任务线索，不能据此证明运行时加载。',
            'CBC重编码、原schema/IV及完整对象消费已核实，384字节签名包未独立公钥验签。',
        ],
        evidence_gaps=[
            'eQSRuntimeBPItemType值6/7的原枚举/调度映射，以及10150016数值引用的实际命名空间。',
            '实际Quest_2902_1、Quest_2904_1、Guide_2903_1脚本正文与18811/任务条件绑定。',
            '18811原分支selector、2902动态脚印生成/顺序/生命周期，以及权威成功与持久化边。',
        ],
        scope='仅离线原包与保存证据；不连接/启停/注入游戏，不创建角色或读写Store、存档。',
        written_files=['static/cloud_trace_18811_blueprint_resolution.py', 'static/cloud_trace_18811_blueprint_resolution.json']), plain, rows


class BlueprintResolutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence, cls.plain, cls.rows = build_evidence()

    def test_known_archive_entry_and_complete_original_table(self):
        table = self.evidence['recovered_blueprint']
        self.assertEqual(table['resource']['archive_offset'], 800766)
        self.assertEqual(table['resource']['frame_offset'], 800770)
        self.assertEqual(table['envelope']['plain_sha256'], PLAIN_SHA256)
        self.assertEqual((table['parsed']['row_count'], table['parsed']['point_count']), (294,1850))
        self.assertTrue(table['parsed']['fully_consumed'])
        self.assertTrue(table['envelope']['reencrypt_equal'])
        self.assertFalse(table['envelope']['signature_verified'])

    def test_numeric_queries_cover_all_points_and_preserve_namespace_gap(self):
        refs = self.evidence['numeric_reference_queries']
        for identity in ('10150034', '10150039', '10150019'):
            self.assertEqual((refs[identity]['point_count'],refs[identity]['parents']), (0,[]))
        hits = refs['10150016']
        self.assertEqual((hits['point_count'],hits['parent_count']), (52,32))
        actual = [(row['ordinal'], p) for row in self.rows for p in row['points'] if p['iEntityId']==10150016]
        saved = [(row['parent_ordinal'], {k:v for k,v in p.items() if k not in ('layer','sha256')}) for row in hits['parents'] for p in row['points']]
        self.assertEqual(saved,actual)
        self.assertEqual({p['eQSRuntimeBPItemType'] for _,p in actual}, {6})
        defs = self.evidence['namespace_candidates']
        self.assertEqual(defs['NpcTable/10150016']['attributes']['szName'], '空')
        self.assertEqual(defs['EntityTable/10150016']['attributes']['m_szName'], '奇怪的脚印')

    def test_actual_names_and_2902_children_are_not_event_success(self):
        queries = self.evidence['name_queries']['matches']
        self.assertEqual(queries['2902'], [144])
        self.assertEqual(queries['2904'], [145])
        for term in ('18811','2905','yungui','trace','jiaoyin','zongji','kunju','linghou','yizhi'):
            self.assertEqual(queries[term], [])
        row, = [r for r in self.evidence['named_rows'] if r['ordinal']==144]
        self.assertEqual((row['iCenterInstId'],row['szName']), (1925,'level_51DXY_planes_521520_Quest_2902_1'))
        self.assertEqual(row['stLocation'], [219117.71875,139312.984375,37187.0])
        self.assertEqual([p['iInstId'] for p in row['points']], [1933,1984,1985,3412,4904])
        self.assertEqual([p['iEntityId'] for p in row['points']], [7654321,10150014,10150015,10150031,10150051])
        self.assertFalse(row['script_body_recovered'])
        self.assertTrue(all(value is False for key,value in self.evidence['decision'].items() if key!='status'))

    def test_1180_quest_contract_prevents_name_based_branch_assignment(self):
        cross = self.evidence['quest_binding_crosscheck']
        row, = [r for r in self.evidence['named_rows'] if r['iCenterInstId']==1180]
        self.assertEqual(row['szName'], 'level_51DXY_planes_521520_Quest_2904_1')
        self.assertEqual(len(row['points']), 8)
        self.assertEqual(cross['quest'], 2903)
        self.assertEqual([cross['mechanism_goal'][k] for k in ('requestIndex','enumGoal','dwGoalParam1','nGoalParam2')], ['1','QRT_FINISH_MECHANISM','1180','10046'])
        guide, = [r for r in self.evidence['named_rows'] if r['iCenterInstId']==10400041]
        self.assertEqual((guide['points'][1]['iInstId'],guide['points'][1]['iEntityId']), (10400043,10150016))
        self.assertEqual(guide['points'][1]['stLocation'], [222616.65625,117265.046875,37281.0])

    def test_no_layer_or_execution_order_inference(self):
        schema = self.evidence['recovered_blueprint']['schema']
        self.assertFalse(any('layer' in field.lower() for group in ('area','point') for field in schema[group]))
        for row in self.evidence['named_rows']:
            self.assertIsNone(row['layer'])
            self.assertFalse(row['script_body_recovered'])
        for ref in self.evidence['numeric_reference_queries'].values():
            for parent in ref['parents']:
                self.assertIsNone(parent['parent_layer'])
                self.assertTrue(all(point['layer'] is None for point in parent['points']))

    def test_report_ranges_identify_original_rows_and_binary_points(self):
        self.assertEqual(len(self.evidence['row_inventory']), 294)
        for row in self.evidence['row_inventory'] + self.evidence['named_rows']:
            start,size = row['plain_offset'],row['plain_size']
            self.assertEqual(digest(self.plain[start:start+size]), row['sha256'])
        for row in self.evidence['named_rows']:
            self.assertEqual(bytes.fromhex(row['raw_hex']), self.plain[row['plain_offset']:row['plain_offset']+row['plain_size']])
            for point in row['points']:
                offset = point['plain_offset']
                self.assertEqual(struct.unpack_from('<HiiB',self.plain,offset), (8,point['iInstId'],point['eQSRuntimeBPItemType'],int(point['bServerCfg'])))
                self.assertEqual(struct.unpack_from('<fff',self.plain,offset+13), tuple(point['stLocation']))
                self.assertEqual(struct.unpack_from('<iii',self.plain,offset+39), (point['iEntityId'],point['iRadius'],point['iAreaTolerateHeight']))
        for source in self.evidence['sources'].values():
            if 'sha256' in source:
                self.assertEqual(digest(Path(source['path']).read_bytes()), source['sha256'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='仅重建专用JSON并运行唯一TestCase')
    args = parser.parse_args()
    if not args.write:
        parser.error('请用--write；仅验证可指定BlueprintResolutionTests')
    started = time.monotonic()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(BlueprintResolutionTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        return 1
    report = BlueprintResolutionTests.evidence
    report['validation'] = dict(command='E:/Python315/python.exe -B static/cloud_trace_18811_blueprint_resolution.py --write',
        workdir=ROOT.as_posix(), case='BlueprintResolutionTests', tests_run=result.testsRun,
        failures=len(result.failures), errors=len(result.errors), exit_code=0,
        elapsed_seconds=round(time.monotonic()-started,3),
        scope='只运行本专用TestCase；只解码一个已知蓝图资源，没有收集1753测试、重扫三包或运行旧导航/拒交测试。')
    OUTPUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(output=OUTPUT.as_posix(), decision=report['decision'],
        matched_centers=[r['iCenterInstId'] for r in report['named_rows']], validation=report['validation']),ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())


# 本轮仅追加两个已知VFS条目；上方旧证据生成器与六项测试保持原样。
ORIGINAL_LUA_APPENDIX = 'original_lua_payloads_20261207'


def decode_exact_original_lua(candidate, stream, package_size):
    import base64
    import re
    import zlib

    for label in ('name_frame', 'fdt'):
        frame = candidate[label]
        stream.seek(frame['file_offset'])
        raw = stream.read(frame['size'])
        if raw != bytes.fromhex(frame['bytes']) or digest(raw) != frame['sha256']:
            raise ValueError('主控给定的本包精确帧变化：' + label)
    fdt = candidate['fdt']
    plain_fdt = bytes.fromhex(fdt['plaintext_hex'])
    fdt_crc = struct.unpack_from('<I', bytes.fromhex(fdt['bytes']), 2)[0]
    if len(plain_fdt) != 45 or plain_fdt[29:] != bytes(16) or zlib.crc32(plain_fdt) != fdt_crc:
        raise ValueError('主控已解FDT明文布局或原帧CRC不符')
    fields = struct.unpack_from('<4IQBI', plain_fdt)
    index, plain_size, stored_size, flags, block_offset, filter_id, chunk_size = fields
    if index != candidate['name_index'] or not flags & 0x800 or (filter_id, chunk_size) != (1, 0):
        raise ValueError('定点条目不符合已证过滤器1完整流分支')
    if block_offset + 16 > package_size:
        raise ValueError('原data块头越界')
    stream.seek(block_offset)
    block = stream.read(16)
    magic, sectors, next_block = struct.unpack('<4sIQ', block)
    capacity = sectors * 512 - 16
    if magic != b'data' or next_block != 0 or capacity < stored_size or block_offset + sectors * 512 > package_size:
        raise ValueError('定点条目超出本包已证单data块范围')
    packed = stream.read(stored_size)
    if len(packed) != stored_size:
        raise ValueError('原压缩载荷读取不完整')
    inflater = zlib.decompressobj(15)
    body = inflater.decompress(packed, plain_size + 1)
    adler = zlib.adler32(body)
    if not inflater.eof or inflater.unused_data or inflater.unconsumed_tail or len(body) != plain_size or adler != int.from_bytes(packed[-4:], 'big'):
        raise ValueError('原zlib完整流、Adler或plain_size核对失败')
    text = body.decode('utf-8')
    lines = text.splitlines(keepends=True)
    starts = [(i, re.fullmatch(r'function (\w+)\(\)\s*', line).group(1))
              for i, line in enumerate(lines) if re.fullmatch(r'function (\w+)\(\)\s*', line)]
    functions = {}
    for position, (start, name) in enumerate(starts):
        end = starts[position + 1][0] if position + 1 < len(starts) else len(lines)
        while not lines[end - 1].strip():
            end -= 1
        fragment = ''.join(lines[start:end])
        functions[name] = dict(line_start=start + 1, line_end=end, text=fragment,
            sha256=digest(fragment.encode('utf-8')),
            empty=not any(line.strip() for line in lines[start + 1:end - 1]))
    registrations = []
    for number, line in enumerate(lines, 1):
        match = re.fullmatch(r'\s*qs\.(Register\w+)\((\d+)\s*,\s*"([^"]+)"\s*,\s*"([^"]+)"\s*,\s*(\d+)\)\s*', line)
        if match:
            api, root, stem, handler, parameter = match.groups()
            registrations.append(dict(line=number, api=api, root=int(root), stem=stem,
                                      handler=handler, parameter=int(parameter)))
    return dict(directory_entry=candidate,
        fdt_verified=dict(fields=list(fields), crc32=hex(fdt_crc), crc_verified=True,
            plaintext_provenance='主控已解本包精确行；本轮核原帧字节/SHA与明文CRC，不重解目录表'),
        block=dict(file_offset=block_offset, size=16, bytes=block.hex(), sha256=digest(block),
            magic='data', sectors=sectors, sector_size=512, next_block_offset=next_block,
            payload_capacity=capacity, external_fragment_required=False),
        payload=dict(file_offset=block_offset + 16, size=stored_size, sha256=digest(packed),
            header_hex=packed[:2].hex(), adler32=hex(adler), stream_eof=inflater.eof,
            trailing_bytes=len(inflater.unused_data), unconsumed_bytes=len(inflater.unconsumed_tail),
            body_archive=dict(codec='zlib+base64', data=base64.b64encode(packed).decode('ascii'))),
        decoded_body=dict(size=plain_size, sha256=digest(body), format='UTF-8 Lua source',
            module=re.search(r'^module\("([^"]+)"', text).group(1),
            root=int(re.search(r'local the_root = (\d+)', text).group(1)),
            line_count=len(lines), lf=body.count(b'\n'), crlf=body.count(b'\r\n'),
            lua_executed=False, functions=functions, registrations=registrations))


class OriginalLuaPayloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = json.loads(OUTPUT.read_bytes())[ORIGINAL_LUA_APPENDIX]
        package = GAME / 'data_bas_0.vfs'
        cls.actual = []
        with package.open('rb') as stream:
            header = stream.read(64)
            if header != bytes.fromhex(cls.saved['package']['header']['bytes']) or struct.unpack_from('<I', header, 8)[0] != 512:
                raise ValueError('原包头或sector512契约变化')
            for entry in cls.saved['entries']:
                cls.actual.append(decode_exact_original_lua(entry['directory_entry'], stream, package.stat().st_size))

    def test_exact_streams_and_legacy_evidence_preserved(self):
        import base64
        import zlib
        expected = [(3810, 1159, 'e2901f0300a60665d084257bd46011208dbff61b36afcb5691073e75bfe246cc',
                     '3d7b512fb3526a08212c6a097d02a0a8999d7fb83e75c8038ad35fe847677a9b'),
                    (981, 330, '42db1bb67edb48425600cc44c6371a3761673b89efba5e1e01fc49a4af1a08f9',
                     '9b257193d67d6d3fe8d465ae7b8e38601240be7fb9164f6feeb1f9d187287dd2')]
        self.assertEqual([e['directory_entry']['name_index'] for e in self.actual], [330, 354])
        for actual, saved, (plain_size, stored_size, plain_sha, stored_sha) in zip(self.actual, self.saved['entries'], expected):
            self.assertEqual(actual, {k: v for k, v in saved.items() if k != 'prior_blueprint_binding'})
            packed = base64.b64decode(saved['payload']['body_archive']['data'], validate=True)
            body = zlib.decompress(packed)
            self.assertEqual((len(body), len(packed), digest(body), digest(packed)),
                             (plain_size, stored_size, plain_sha, stored_sha))
            self.assertEqual(actual['decoded_body']['root'], saved['prior_blueprint_binding']['center_id'])
        self.assertEqual(digest(Path(__file__).read_bytes()[:17178]),
                         '640b1c7ea3e8579a2a40d5f398635a56e2a3af830be80cfb7509aa742200e34a')
        raw = OUTPUT.read_bytes()
        start = raw.index(b',\r\n  "' + ORIGINAL_LUA_APPENDIX.encode('ascii') + b'":')
        legacy = raw[:start] + raw[raw.rfind(b'\r\n}'):]
        self.assertEqual(digest(legacy), 'ac38354b0d613b98ab02152a7841dc114f2203f4f969ae1e36de67cf4c057c85')

    def test_1925_client_generation_is_not_18811_success(self):
        functions = self.actual[0]['decoded_body']['functions']
        for entity in (1984, 1985):
            self.assertIn(f'qs.PrepareEntity({entity})', functions['OnGBPPrepare_1925']['text'])
        area = functions['OnBPTriggerAreaEnter_1933']['text']
        ordered = ['qs.BPCheckQuestStatus(16616, 1)', 'iTemp1 == 0', 'qs.CreateDynamicEntity(3412)', 'iTemp1 = 1']
        positions = [area.index(statement) for statement in ordered]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('qs.ShowReadText(1040010)', functions['OnGBPEntityPick_3412']['text'])
        self.assertIn('qs.CreateDynamicEntity(4904)', functions['OnGBPReadTextClose_1040010']['text'])
        pick = functions['OnGBPEntityPick_4904']['text']
        for statement in ('qs.SetPlotStatus(2928,2)', 'qs.OpenCloudCityMailPanel(8)',
                          'qs.BeginTimeTick(the_root, 7, 21)', 'qs.BeginTimeTick(the_root, 8, 1)', 'qs.BeginTimeTick(the_root, 9, 12)'):
            self.assertIn(statement, pick)
        text = ''.join(row['text'] for row in functions.values())
        for absent in ('18811', 'qs.SetFinish(', '10150034', '10150039', '10150019'):
            self.assertNotIn(absent, text)
        self.assertTrue(functions['OnGBPFinish_1925']['empty'])
        self.assertTrue(functions['OnGBPInit_1925']['empty'])
        self.assertEqual(len(self.actual[0]['decoded_body']['registrations']), 10)
        self.assertFalse(self.saved['binding_crosscheck']['authoritative_success_recovered'])

    def test_guide_16617_event_finishes_only_client_root(self):
        functions = self.actual[1]['decoded_body']['functions']
        self.assertIn('qs.PrepareActor(10400043)', functions['OnGBPPrepare_10400041']['text'])
        self.assertIn('qs.BeginTimeTick(the_root, 1, 1)', functions['OnGBPQuestFinish_16617']['text'])
        timer = functions['OnGBPTimeTickEnd_1']['text']
        self.assertLess(timer.index('qs.ManPlayerCastSkill(10400043,202100048)'), timer.index('qs.SetFinish(the_root)'))
        self.assertEqual([(r['api'], r['root'], r['parameter']) for r in self.actual[1]['decoded_body']['registrations']],
                         [('RegisterBPQuestFinish', 10400041, 16617), ('RegisterBPTimeTickEnd', 10400041, 1)])
        self.assertTrue(functions['OnGBPFinish_10400041']['empty'])
        self.assertTrue(functions['OnGBPInit_10400041']['empty'])
        point, = [p for p in self.saved['entries'][1]['prior_blueprint_binding']['points'] if p['iInstId'] == 10400043]
        self.assertEqual((point['eQSRuntimeBPItemType'], point['iEntityId']), (6, 10150016))
        self.assertFalse(self.saved['binding_crosscheck']['original_selector_recovered'])
