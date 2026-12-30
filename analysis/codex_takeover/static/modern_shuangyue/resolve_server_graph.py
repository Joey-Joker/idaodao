"""只读核对12011资源引用和相关SFC索引；仅写server_graph_resolution.json。"""
import argparse
from collections import Counter
from compression import zstd
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
GAME = ROOT.parents[1]
OUTPUT = HERE/'server_graph_resolution.json'
ARCHIVES = (
    'Cache/otherbin.sfc',
    'SFC/Common.sfc',
    'SFC/World_LEVEL_005BS_RemainingFiles.sfc',
    'Cache/data/world/level_005bs/level_005bs.sfc',
)
SCENE_FILES = ('DesignerStats', 'MonsterPointConfig', 'AreaCfg', 'SeqPathPoint')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def file_record(path):
    with path.open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=path.as_posix(), bytes=path.stat().st_size, sha256=sha)


def path_hash(path):
    value = 0x1712e27f4d2960db
    for byte in path.upper().encode('ascii'):
        value = (value*0x43+byte) & ((1 << 64)-1)
    return value


def xml(raw):
    return ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))


def read_index(path):
    with path.open('rb') as stream:
        header = stream.read(12)
        magic, version, count = struct.unpack('<III', header)
        assert (magic, version) == (0x1a434653, 4), path
        raw = stream.read(count*12)
    rows = list(struct.iter_unpack('<QI', raw))
    assert len(rows) == count
    assert all(a[0] < b[0] for a, b in zip(rows, rows[1:])), path
    assert all(12+len(raw) <= offset < path.stat().st_size for _, offset in rows), path
    record = dict(file_record(path), version=version, header_hex=header.hex(),
                  index_offset=12, index_bytes=len(raw), entries=count,
                  index_sha256=digest(raw), strictly_sorted_unique_keys=True)
    return record, {key:(i, offset) for i, (key, offset) in enumerate(rows)}


def read_frame(path, index, offset):
    matches = [(key, i) for key, (i, off) in index.items() if off == offset]
    assert len(matches) == 1, (path, offset, matches)
    key, ordinal = matches[0]
    with path.open('rb') as stream:
        stream.seek(offset)
        size, = struct.unpack('<I', stream.read(4))
        compressed = stream.read(size)
    assert len(compressed) == size
    raw = zstd.decompress(compressed)
    return raw, dict(archive=path.as_posix(), index_ordinal=ordinal,
                     index_record_offset=12+ordinal*12, path_hash=f'{key:016x}',
                     archive_offset=offset, frame=offset+4, compressed_length=size,
                     compressed_sha256=digest(compressed), bytes=len(raw), sha256=digest(raw))


def resource_summary(raw):
    node = xml(raw)
    refs = [dict(tag=n.tag, attribute=k, value=v)
            for n in node.iter() for k, v in n.attrib.items()
            if re.search(r'\.(?:xml|lua|qs|dat|bin)(?:$|[;\s])', v, re.I)]
    return dict(root=node.tag, root_attributes=node.attrib,
                tag_counts=dict(Counter(n.tag for n in node.iter())),
                external_file_attributes=refs)


def table_references(path):
    """精确ID扫描，排除同号姓名、问答、砭石等无关命名空间。"""
    result = []
    fields = {'EventID':'12011', 'MapID':'12314', 'MapId':'12314',
              'dwMapId':'12314', 'dwPlaneId':'515314', 'dwGoalParam1':'12011'}
    with path.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for term in (b'bs12011', b'planes_515314', b'"12314"', b'"515314"', b'"12011"'):
            cursor, count, relevant = 0, 0, []
            while True:
                at = data.find(term, cursor)
                if at < 0:
                    break
                cursor, count = at+len(term), count+1
                start = data.rfind(b'<', max(0, at-5000), at)
                end = data.find(b'>', at, at+5000)+1
                assert start >= 0 and end > at
                raw = data[start:end]
                tag = xml(raw if raw.endswith(b'/>') else raw[:-1]+b'/>')
                if not any(tag.get(k) == v for k, v in fields.items()):
                    continue
                parent = data.rfind(b'<NewObj', 0, at)
                parent_end = data.find(b'>', parent, parent+1500)+1
                obj = xml(data[parent:parent_end-1]+b'/>')
                relevant.append(dict(offset=start, bytes=len(raw), sha256=digest(raw),
                                     tag=tag.tag, attributes=tag.attrib,
                                     object_offset=parent, object_attributes=obj.attrib))
            result.append(dict(term=term.decode(), exact_matches=count,
                               unrelated_namespace_matches=count-len(relevant), relevant_rows=relevant))
    return result


def build_report():
    assert ROOT == Path('D:/天涯明月刀/analysis/codex_takeover')
    source_path = HERE/'source.json'
    source = json.loads(source_path.read_text('utf8'))
    assert tuple(source[k] for k in ('quest','event','map','plane')) == (27203,12011,12314,515314)
    resources = source['resources']
    archives, indices = {}, {}
    for relative in ARCHIVES:
        archives[relative], indices[relative] = read_index(GAME/relative)
    verified_tables = {}
    table = Path(source['source']['table'])
    with table.open('rb') as stream:
        for name in ('quest','event','plane','transfer'):
            row = resources[name]
            stream.seek(row['offset'])
            raw = stream.read(row['length'])
            assert digest(raw) == row['sha256'], name
            assert raw.decode('utf8') == row['xml'], name
            parsed = xml(raw)
            verified_tables[name] = dict(offset=row['offset'], bytes=len(raw), sha256=digest(raw),
                tag=parsed.tag, attributes=parsed.attrib,
                request_rows=[n.attrib for n in parsed.iter('request') if n.get('requestIndex') is not None])
    verified_scene = {}
    for name in SCENE_FILES:
        row = resources[name]
        key = path_hash(row['original_path'])
        ordinal, offset = indices[ARCHIVES[0]][key]
        assert offset == row['archive_offset'], name
        raw, evidence = read_frame(GAME/ARCHIVES[0], indices[ARCHIVES[0]], offset)
        assert evidence['sha256'] == row['sha256'], name
        assert evidence['compressed_length'] == row['compressed_length'], name
        assert raw == (HERE/(name+'.xml')).read_bytes() == row['xml'].encode('utf8'), name
        verified_scene[name] = dict(evidence, original_path=row['original_path'],
                                    summary=resource_summary(raw))
    common = resources['Common']
    raw, evidence = read_frame(GAME/ARCHIVES[1], indices[ARCHIVES[1]], common['archive_offset'])
    assert evidence['sha256'] == common['sha256']
    assert raw == (HERE/'Common_68082537.lua').read_bytes() == common['xml'].encode('utf8')
    text = raw.decode('utf8')
    common_evidence = dict(evidence, original_path=None,
        path_binding_status='index_key_known_original_filename_not_resolved',
        declarations=[dict(line=i, text=line.strip()) for i, line in enumerate(text.splitlines(),1)
                      if 'DEventInstance(' in line or line.startswith('__eventId=')],
        imports=re.findall(r'(?:require|dofile|loadfile)\s*\(?\s*[\x22\x27]([^\x22\x27]+)',text),
        file_references=re.findall(r'[^\s\x22\x27]+\.(?:lua|xml|qs|dat|bin)\b',text),
        role='客户端事件实例及回调；不能作为服务端状态迁移图')
    assert common_evidence['declarations'][0]['text'] == 'DEventInstance("INSTANCE.12011")'
    assert not common_evidence['imports'] and not common_evidence['file_references']
    # 候选名不是资源引用；负结果只证明这些键缺项，不证明所有服务器图均缺失。
    bs = chr(92)
    candidates = [bs.join(('Data','Server','level_005BS','planes_515314',name))
                  for name in ('Designer.xml','DesignerConfig.xml','EventConfig.xml','Event.xml',
                               'EventGraph.xml','DesignerGraph.xml','MapConfig.xml',
                               'Common.lua','Server.lua','Logic.lua')]
    candidates += [bs.join(('Data','MapScripts','bs12011_stage01',name))
                   for name in ('Common.lua','Server.lua','Logic.lua','Designer.xml')]
    candidates += [bs.join(('Data','Script',*part.split('/'),'Common.lua'))
                   for part in ('bs12011','bs12011_stage01','Designer/bs12011_stage01',
                                'Event/bs12011_stage01','DgnEvent/bs12011_stage01')]
    probes = []
    for path, provenance in ([(resources[n]['original_path'],'verified_scene_path') for n in SCENE_FILES]
                             + [(p,'unverified_candidate_filename') for p in candidates]):
        key = path_hash(path)
        hits = [dict(archive=relative, index_record_offset=12+index[key][0]*12,
                     archive_offset=index[key][1])
                for relative,index in indices.items() if key in index]
        probes.append(dict(path=path, path_hash=f'{key:016x}', provenance=provenance, hits=hits))
    opaque = GAME/'SFC/level_005bs_DeCompressedSfc.sfc'
    with opaque.open('rb') as stream:
        opaque_header = stream.read(24)
    assert struct.unpack('<II',opaque_header[:8]) == (0x1a434653,2)
    loose = ('Data/Server/level_005BS/planes_515314',
             'Cache/data/Server/level_005BS/planes_515314',
             'Data/MapScripts/bs12011_stage01', 'Cache/data/MapScripts/bs12011_stage01')
    return dict(
        schema='modern_12011_server_graph_resolution_v1', date='2026-11-25',
        canonical=ROOT.as_posix(), target=dict(quest=27203,event=12011,map=12314,plane=515314),
        status='server_graph_carrier_unresolved_bounded_missing_evidence',
        completion_decision='keep_completion_locked',
        evidence_mode='离线原文件及归档索引；未启动/附加客户端，未操作角色或Store',
        script=file_record(Path(__file__).resolve()), source_manifest=file_record(source_path),
        table_source=dict(path=table.as_posix(),bytes=table.stat().st_size),
        verified_table_links=verified_tables, scene_resources=verified_scene,
        client_event_resource=common_evidence, archive_indices=archives, path_probes=probes,
        exact_table_references=table_references(table),
        loose_target_directories=[dict(path=(GAME/p).as_posix(),exists=(GAME/p).exists()) for p in loose],
        unparsed_related_container=dict(file_record(opaque),header_hex=opaque_header.hex(),
            reason='type2容器；本脚本不把其头部套用type4路径索引，也不据此声明没有目标图'),
        findings=[
            dict(id='F1',kind='observed',text='任务27203仅指定QRT_COMPLETE_EVENT12011；事件12011指定Map12314，Plane515314指定母图10005。表行没有服务器图文件名或成功迁移定义。',
                 evidence=['verified_table_links','exact_table_references']),
            dict(id='F2',kind='observed',text='四份planes_515314资源精确命中otherbin路径键，解压字节与已保存原资源及source.json一致；其结构为对象索引、生成点、区域和路径点，无外部文件引用属性。',
                 evidence=['scene_resources','path_probes']),
            dict(id='F3',kind='observed',text='Common.sfc索引键6b033f200084ff9d在68082533承载已知12011客户端Lua；声明INSTANCE.12011，但未给出导入路径。原始文件名仍未知。',
                 evidence=['client_event_resource']),
            dict(id='F4',kind='bounded_negative',text='19个明确列出的候选服务器文件路径均未命中四个type4归档索引。候选名未经引用证明，不能由其缺项推导整个安装包不存在服务器图。',
                 evidence=['archive_indices','path_probes']),
        ],
        missing_evidence=[
            '服务端Designer/事件图的原始资源名、路径或命名哈希与12011的绑定。',
            '该资源的可核验字节，以及节点、条件、转换边、成功状态和QRT_COMPLETE_EVENT通知的对应关系。',
            'type2巴蜀容器未完成路径索引解析；未知文件名/其他归档或服务器部署包不在本次负结论内。',
        ],
        next_steps=[
            dict(priority=1,action='取得12011/bs12011_stage01的服务器Designer导出或服务器部署资源清单。',
                 required='含原始路径/命名哈希、图文件字节与版本；绑定事件12011、Map12314或Plane515314。'),
            dict(priority=2,action='若只能继续现有客户端包，先恢复type2容器的文件路径/键映射或取得Common索引键的文件名清单，再做精确引用追踪。',
                 required='优先定位6b033f200084ff9d的名称与同目录文件；不能假定客户端同目录一定带服务器图。'),
            dict(priority=3,action='拿到目标图后核对输入条件至成功状态的转换边及通知；当前维持12011完成锁。',
                 required='不以踩区、倒计时、路径终点消息或通用协议替代原服务器成功条件。'),
        ],
        reproducible_command='E:/Python315/python.exe -B static/modern_shuangyue/resolve_server_graph.py --check',
        limits=['四个type4索引是本次完整键查询边界；没有解包或枚举其他场景。',
                '表内同号但语义无关的字段已单独计数，不当作目标事件关联。',
                '服务器状态图尚未定位；不能声称已证明它在所有本地文件或服务器包中不存在。'])


def package_event_path_resolution(report, package_path='/DATA/SCRIPT/LOGICDESIGNER/GAMEPLAY/EVENT/BS12011_C.LUA'):
    legacy = {k:v for k,v in report.items() if k != 'package_event_path_resolution'}
    assert digest(json.dumps(legacy,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf8')) == \
        'b6c745720b0c876159e72332d3cedcedfef65ca1ee1788d816187194ea3d7474', '既有审计字段发生变化'
    common = legacy['client_event_resource']
    sfc_path = package_path.lstrip('/').replace('/',chr(92))
    key = path_hash(sfc_path)
    assert key == int(common['path_hash'],16), '包路径与既有SFC键不匹配，拒绝绑定'
    archive = Path(common['archive'])
    assert common['index_record_offset'] == 12+12*common['index_ordinal']
    with archive.open('rb') as stream:
        stream.seek(common['index_record_offset'])
        index_record = stream.read(12)
    actual_key, offset = struct.unpack('<QI',index_record)
    assert actual_key == key and offset == common['archive_offset'] == 68082533
    raw, frame = read_frame(archive,{key:(common['index_ordinal'],offset)},offset)
    assert all(common[k] == v for k,v in frame.items())
    lua_path = HERE/'Common_68082537.lua'
    assert raw == lua_path.read_bytes()
    text = raw.decode('utf8')
    lines = text.splitlines()
    assert lines[0].strip() == 'DEventInstance("INSTANCE.12011")'
    assert lines[1].strip() == '__eventId=12011'
    assert '__self:RegTaskPanel(1,' in lines[46]
    assert '[PathNPCLayer,双月桥,12314,2515,1]' in lines[46]
    assert lines[49].strip() == 'function SyncFullData()' and lines[50].strip() == 'end'
    assert lines[210].strip() == 'qs.DgnEventCountdown(4)'
    assert lines[215].strip() == 'EventFunc = {'
    imports = re.findall(r'(?:require|dofile|loadfile)\s*\(?\s*[\x22\x27]([^\x22\x27]+)',text)
    references = re.findall(r'[^\s\x22\x27]+\.(?:lua|xml|qs|dat|bin)\b',text)
    layer_lines = [i for i,line in enumerate(lines,1) if re.search('layer',line,re.I)]
    assert not imports and not references and layer_lines == [47]
    calls = list(dict.fromkeys(re.findall(r'\b(?:qs\.\w+|__self:\w+)(?=\s*\()',text)))
    registrations = re.findall(r'\[(\d+)\] = ClientFuncTable\.bs12011_stage01_EventFunc_(\d+)',text)
    assert all(a == b for a,b in registrations)
    assert lines[241].strip() == '[187163] = ClientFuncTable.bs12011_stage01_EventFunc_187163,'
    return dict(
        schema='modern_12011_package_event_path_resolution_v1',date='2026-12-07',
        status='exact_package_path_matches_existing_sfc_lua',
        legacy_report=dict(bytes=30776,sha256='32a626d09a9eb97795db164c8635a08cb540a5c8f4906b78a6c1d7244efe2063',
            fields_sha256='b6c745720b0c876159e72332d3cedcedfef65ca1ee1788d816187194ea3d7474',
            preservation='原字段及原script记录保留为历史基线；本节记录新增核验与当前验证脚本'),
        verifier=file_record(Path(__file__).resolve()),
        package_directory_evidence=dict(
            provenance='主控在本次用户消息提供的包0单查询结果；本轮未重扫目录或重新解码这些帧',
            query='BS12011',reported_exit_code=0,reported_elapsed_seconds=1.125,
            original_path=package_path,name_index=103010,
            name_frame=dict(offset=351471523,length=67,
                sha256='e314d17dc5aa6f3cc68f928d7e437a35b6fe49ccdee402b1856d63894d1b4624'),
            fdt_frame=dict(offset=340822065,length=55,
                sha256='04e7a9911f59f2effd048783d7d33a337ea17a9ba2b530da7a45add6f293d9c3'),
            reported_fdt_plain_hex='629201000000000000000000000800000000000000000000010000000000000000000000000000000000000000',
            reported_fields=dict(plain=0,stored=0,block=0),
            interpretation='零值仅描述本包记录；本轮没有原loader证据，不推定overlay、回退、删除标记或资源全局不存在',
            package_payload_read=False),
        sfc_binding=dict(normalization='去掉包路径前导/，把/转为反斜杠；沿用path_hash的大写ASCII及64位多项式',
            normalized_path=sfc_path,path_hash=f'{key:016x}',
            index_record_hex=index_record.hex(),frame=frame,
            existing_lua=lua_path.as_posix(),decoded_bytes_equal=True),
        lua_static_review=dict(
            executed=False,imports=imports,external_file_references=references,
            followed_script_reference_depth=0,
            initialization_source_order=[
                dict(lines=[1,2],action='DEventInstance声明INSTANCE.12011，然后写__eventId=12011'),
                dict(lines=[6,48],action='构造局部回调表及顶层__self配置；第47行注册含layer1目标标记的任务面板'),
                dict(lines=[50,51],action='定义空SyncFullData'),
                dict(lines=[53,213],action='定义各客户端回调，定义本身不执行回调体'),
                dict(lines=[216,243],action='写全局EventFunc事件ID到回调的映射')],
            layer_mentions=[dict(line=47,marker='[PathNPCLayer,双月桥,12314,2515,1]',
                consumer='__self:RegTaskPanel')],
            direct_namespace_calls=calls,
            explicit_layer_switch_call_observed=False,
            layer_boundary='正文仅见任务面板目标层声明，未恢复真实切层调用或顺序；DEventInstance、RegTaskPanel及标记的原生实现不在本轮证据内',
            event_ids_in_registration_source_order=[int(a) for a,b in registrations],
            runtime_callback_order_recovered=False,
            countdown=dict(event_id=187163,body_line=211,registration_line=242,call='qs.DgnEventCountdown(4)'),
            completion_boundary='回调注册顺序不是运行触发顺序；倒计时不证明12011服务端成功转换或提交'),
        completion_decision='keep_completion_locked',
        limits=['仅定点读取Common.sfc一条12字节索引记录和一个已知Lua帧，未枚举归档目录',
                '原Lua无显式脚本导入或外部文件路径，故没有一层可继续跟随的确证脚本引用',
                '当前节仅关闭客户端原Lua文件名绑定缺口，不关闭真实layer1观测或服务端成功图缺口'],
        reproducible_command='E:/Python315/python.exe -B static/modern_shuangyue/resolve_server_graph.py --package-event-path --check')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true',help='仅复核已保存报告，不写文件')
    parser.add_argument('--package-event-path',action='store_true',help='仅追加或复核包路径与已知SFC帧绑定，不重扫目录')
    args = parser.parse_args()
    if args.package_event_path:
        original = OUTPUT.read_bytes()
        saved = json.loads(original.decode('utf8'))
        section = package_event_path_resolution(saved)
        if args.check:
            assert saved['package_event_path_resolution'] == section, '包路径新节与定点证据不一致'
        else:
            assert 'package_event_path_resolution' not in saved, '新节已存在；请使用--check'
            assert digest(original) == section['legacy_report']['sha256']
            assert original.endswith(b'\r\n}\r\n')
            addition = json.dumps(dict(package_event_path_resolution=section),ensure_ascii=False,indent=2)
            addition = addition.replace('\n','\r\n').encode('utf8')
            updated = original[:-5]+b',\r\n'+addition[3:]+b'\r\n'
            assert {k:v for k,v in json.loads(updated).items() if k != 'package_event_path_resolution'} == saved
            OUTPUT.write_bytes(updated)
        print(json.dumps(dict(mode='check' if args.check else 'append',
            section='package_event_path_resolution',path_hash=section['sfc_binding']['path_hash'],
            decoded_bytes=section['sfc_binding']['frame']['bytes'],
            imports=section['lua_static_review']['imports'],
            completion_decision=section['completion_decision']),ensure_ascii=False))
        return
    report = build_report()
    saved = json.loads(OUTPUT.read_text('utf8')) if OUTPUT.exists() else {}
    if 'package_event_path_resolution' in saved:
        report['script'] = saved['script']
        report['package_event_path_resolution'] = package_event_path_resolution(saved)
    if args.check:
        assert json.loads(OUTPUT.read_text('utf8')) == report, '报告与当前证据不一致'
    else:
        OUTPUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf8')
    print(json.dumps(dict(output=OUTPUT.as_posix(),mode='check' if args.check else 'write',
        status=report['status'],scene_frames_verified=len(report['scene_resources']),
        archive_indices=len(report['archive_indices']),
        unverified_candidate_hits=sum(bool(p['hits']) for p in report['path_probes']
                                      if p['provenance']=='unverified_candidate_filename'),
        client_event_path_hash=report['client_event_resource']['path_hash'],
        completion_decision=report['completion_decision']),ensure_ascii=False))


if __name__ == '__main__':
    main()
