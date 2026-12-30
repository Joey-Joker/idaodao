"""1753 资源解析的离线提取和定点验证；仅写同名审计 JSON。"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import unittest

from compression import zstd
from Crypto.Cipher import AES

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import cloud_mechanism1753_extract as proof
sys.path.insert(0, str(HERE / 'mall'))
from decode_common_reward_ptt_20261112 import Reader

OUT = HERE / 'cloud_mechanism1753_resource_resolution.json'
STEM = 'level_51DXY_planes_521520_Quest_wuzhongguiying_1'
LOGICAL = 'Data.BluePrintArea.level_51DXY.planes_521520.BluePrintRuntimeTable'
ARCHIVES = ('Cache/otherbin.sfc', 'SFC/Common.sfc', 'SFC/TableBin.sfc',
            'Cache/data/world/level_51DXY/level_51dxy.sfc',
            'SFC/World_LEVEL_51DXY_RemainingFiles.sfc',
            'data_org_dyn.sfc', 'data_org_dyn_base.sfc', 'data_net.sfc')
PROTECTED = {
    'story_cloud_wake.py': '7d6e5afb27fc09ba9c1e3ab981ec9ff38b15badb01d3e15fe97693957aa046f0',
    'static/test_story_cloud_mechanism.py': 'f8ef6515a659bcca4c02ea77656a7574836453b736ea67ed248e26bd39d4258c',
    'static/test_story_school_xueyi.py': 'e190f86f3263ce8dc79d1e7eb1aadc5e2e1a06ac4ea5d6a8c662c7419e4c9e93',
    'static/story_xueyi_1753_audit.json': '5577b0d946a85f474a3a8eb8293b4c4b37441841ec31d6134d754ec6aaaa237d',
}
VECTOR_HASH = 11 ** 3
POINT_HASH = math.prod([61, 612, 613, VECTOR_HASH, VECTOR_HASH, 61, 61, 61]) & 0x3fffffff
SCHEMAS = {
    'BluePrintRuntimeTable': math.prod([97, 61, 613, VECTOR_HASH, POINT_HASH]) & 0x3fffffff,
    'BluePrintRuntimeConfig': math.prod([11, 11, 97, 97, 97, 613, 613]) & 0x3fffffff,
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def path_key(path):
    value = 0x1712e27f4d2960db
    for byte in path.replace('/', chr(92)).upper().encode('ascii'):
        value = (value * 0x43 + byte) & 0xffffffffffffffff
    return value


def resolve(logical, cached):
    # 仅模拟已证实的默认类型、无冒号逻辑名分支。
    if ':' in logical:
        raise ValueError('冒号挂载名不在本次已验证解析分支内')
    parts = logical.replace(chr(92), '.').replace('/', '.').split('.')
    if not all(parts):
        raise ValueError('逻辑名含空分段')
    return ('Cache' + chr(92) if cached else '') + chr(92).join(parts) + ('.bin' if cached else '.xml')


def read_index(relative):
    path = ROOT / relative
    with path.open('rb') as stream:
        header = stream.read(12)
        if len(header) != 12 or header[:8] != b'SFC\x1a\x04\0\0\0':
            raise ValueError(f'SFC 头不符：{relative}')
        count = struct.unpack_from('<I', header, 8)[0]
        if count == 0 or count * 12 > path.stat().st_size - 12:
            raise ValueError(f'SFC 索引长度不符：{relative}')
        raw = stream.read(count * 12)
        if len(raw) != count * 12:
            raise ValueError(f'SFC 索引截断：{relative}')
        rows = list(struct.iter_unpack('<QI', raw))
        if not all(a[0] < b[0] for a, b in zip(rows, rows[1:])):
            raise ValueError(f'SFC 键未严格递增：{relative}')
        samples = []
        for ordinal in sorted({0, count // 2, count - 1}):
            key, offset = rows[ordinal]
            if offset < 12 + count * 12 or offset + 8 > path.stat().st_size:
                raise ValueError(f'SFC 数据偏移越界：{relative}/{ordinal}')
            stream.seek(offset)
            first = stream.read(12)
            if first[4:8] != b'\x28\xb5\x2f\xfd':
                raise ValueError(f'抽样偏移未指向长度＋zstd：{relative}/{ordinal}')
            samples.append(dict(ordinal=ordinal, index_offset=12 + ordinal * 12,
                                key=hex(key), data_offset=offset, data_prefix_hex=first.hex()))
    return dict(rows), dict(path=path.as_posix(), size=path.stat().st_size,
        header_hex=header.hex(), index_start=12, record_format='<QI', count=count,
        index_size=len(raw), index_sha256=digest(raw), keys_strictly_increasing=True,
        samples=samples, hash_scope='完整头和索引及所列载体；未计算整包摘要')


def resource(relative, index, name):
    key = path_key(name)
    offset = index.get(key)
    result = dict(path=name, path_key=hex(key), archive=relative, archive_offset=offset)
    if offset is None:
        return result, None
    path = ROOT / relative
    with path.open('rb') as stream:
        stream.seek(offset)
        length_raw = stream.read(4)
        if len(length_raw) != 4:
            raise ValueError('资源长度字段截断')
        size = struct.unpack('<I', length_raw)[0]
        if size > path.stat().st_size - offset - 4:
            raise ValueError('资源载体越界')
        compressed = stream.read(size)
    decoder = zstd.ZstdDecompressor()
    encoded = decoder.decompress(compressed, max_length=8 * 1024 * 1024)
    if not decoder.eof or decoder.unused_data:
        raise ValueError('zstd 载体未完整闭合或超过本次资源上限')
    result.update(compressed_size=size, compressed_sha256=digest(compressed),
                  encoded_size=len(encoded), encoded_sha256=digest(encoded),
                  encoded_prefix_hex=encoded[:80].hex(), frame_offset=offset + 4)
    return result, encoded


def unwrap(encoded, name):
    prefix = bytes([len(name)]) + name.encode('ascii')
    if not encoded.startswith(prefix):
        raise ValueError('资源类名前缀不符')
    ciphertext = encoded[len(prefix) + 384:]
    if not ciphertext or len(ciphertext) % 16:
        raise ValueError('CBC 载体长度不符')
    iv = (str(SCHEMAS[name]) + name).encode('ascii')[:16]
    key = bytes.fromhex('ff1225f177f19236f266af72abf355bf')
    padded = AES.new(key, AES.MODE_CBC, iv).decrypt(ciphertext)
    padding = padded[-1]
    if not 1 <= padding <= 16 or padded[-padding:] != bytes([padding]) * padding:
        raise ValueError('CBC 填充不符')
    if AES.new(key, AES.MODE_CBC, iv).encrypt(padded) != ciphertext:
        raise ValueError('CBC 重编码不符')
    plain = padded[:-padding]
    return plain, dict(schema_hash=SCHEMAS[name], iv=iv.decode('ascii'),
        signature_envelope_size=384, signature_envelope_sha256=digest(encoded[len(prefix):len(prefix) + 384]),
        signature_verified=False, cipher_offset=len(prefix) + 384,
        cipher_size=len(ciphertext), padding=padding, reencrypt_equal=True,
        plain_size=len(plain), plain_sha256=digest(plain),
        authority='原生字段类型摘要和IV规则＋CBC重编码＋整对象消费；没有独立公钥验签')


def vector(reader):
    if reader.number('<H') != 3:
        raise ValueError('Vector3 字段数不符')
    return [reader.number('<f') for _ in range(3)]


def parse_blueprint(plain):
    reader = Reader(plain)
    if reader.qname() != 'BluePrintRuntimeTable' or reader.qname() != 'BluePrintRuntimeTable' or reader.number('<H') != 1:
        raise ValueError('蓝图表头不符')
    rows = []
    for ordinal in range(reader.number('<I')):
        start = reader.pos
        if reader.number('<H') != 5:
            raise ValueError(f'蓝图字段数不符：{ordinal}')
        row = dict(ordinal=ordinal, plain_offset=start, szName=reader.field('qstring'),
                   iCenterInstId=reader.number('<i'), bMapBluePrint=reader.field('bool'),
                   stLocation=vector(reader))
        points = []
        for point_index in range(reader.number('<I')):
            offset = reader.pos
            if reader.number('<H') != 8:
                raise ValueError(f'蓝图子点字段数不符：{ordinal}/{point_index}')
            points.append(dict(ordinal=point_index, plain_offset=offset,
                iInstId=reader.number('<i'), eQSRuntimeBPItemType=reader.number('<i'),
                bServerCfg=reader.field('bool'), stLocation=vector(reader), stRotation=vector(reader),
                iEntityId=reader.number('<i'), iRadius=reader.number('<i'),
                iAreaTolerateHeight=reader.number('<i'), plain_size=reader.pos - offset))
        row.update(points=points, plain_size=reader.pos - start)
        rows.append(row)
    end = reader.pos
    if reader.qname() != 'GameObj' or reader.number('<H') != 2:
        raise ValueError('蓝图 GameObj 尾不符')
    logical, flags = reader.field('qstring'), reader.number('<I')
    if logical != 'DATA.BLUEPRINTAREA.level_51DXY.planes_521520.BluePrintRuntimeTable' or flags != 0x400 or reader.pos != len(plain):
        raise ValueError('蓝图逻辑名、标志或完整消费不符')
    if len({row['iCenterInstId'] for row in rows}) != len(rows):
        raise ValueError('蓝图中心编号不唯一')
    return rows, dict(row_count=len(rows), point_count=sum(len(row['points']) for row in rows),
                     records_end=end, logical_name=logical, flags=hex(flags), fully_consumed=True,
                     parsed_rows_sha256=digest(json.dumps(rows, sort_keys=True, separators=(',', ':')).encode()))


def parse_config(plain):
    reader = Reader(plain)
    if reader.qname() != 'BluePrintRuntimeConfig' or reader.qname() != 'BluePrintRuntimeConfig' or reader.number('<H') != 7:
        raise ValueError('蓝图配置头不符')
    row = dict(m_fMinShowDistance=reader.number('<f'), m_fMaxShowDistance=reader.number('<f'),
               szRootFxName=reader.field('qstring'), szDebugAreaFxName=reader.field('qstring'),
               szDebugPointFxName=reader.field('qstring'), m_bDebugSceneItem=reader.field('bool'),
               m_bOutputDebugLog=reader.field('bool'))
    if reader.qname() != 'GameObj' or reader.number('<H') != 2:
        raise ValueError('配置 GameObj 尾不符')
    logical, flags = reader.field('qstring'), reader.number('<I')
    if logical != 'DATA.BLUEPRINT.BLUEPRINTRUNTIMETABLE.BluePrintConfig.BluePrintRuntimeConfig' or reader.pos != len(plain):
        raise ValueError('配置逻辑名或完整消费不符')
    return dict(fields=row, logical_name=logical, flags=hex(flags), fully_consumed=True)


def native_evidence():
    ranges = [
        ('map_loader', 0x27425f0, 0x15e), ('cache_load', 0x6fe7a0, 0x299),
        ('reader_load', 0x6ffbf0, 0x100), ('reader_constructor', 0x6ffcf0, 0x64),
        ('handler_dispatch', 0x716340, 0x72), ('open_resolved_path', 0x716570, 0x7a),
        ('handler_registration', 0x716c60, 0x24c), ('cache_preference', 0x715640, 0x1cc),
        ('logical_path_resolver', 0x715ac0, 0x70f), ('extension_selector', 0x715860, 0x14),
        ('split_helper', 0x742550, 0x17b), ('default_mount_branch', 0x6cc182, 0xd4),
        ('archive_key_lookup', 0x6cc370, 0x9d), ('table_fields', 0x48b5cf0, 0x200),
        ('area_fields', 0x48b5fa0, 0x5eb), ('point_fields', 0x48b65a0, 0x881),
        ('config_fields', 0x48b73a0, 0x5f2), ('schema_hash', 0x6ddc40, 0x270),
        ('schema_iv', 0x6ddeb0, 0xe5), ('cbc_key_and_reader', 0x6ddfa0, 0x3a1),
        ('envelope_reader', 0x6df480, 0x538), ('generic_finish_name', 0x2745300, 0x1a3),
    ]
    result = []
    string_vas = {0x5612110, 0x5611cf0, 0x535cc84, 0x535ccd4, 0x535cce0,
                  0x535ccdc, 0x5352978, 0x53575ec}
    for name, va, size in ranges:
        row = proof.evidence_range(name, va, size, name)
        if sum(len(bytes.fromhex(ins['bytes'])) for ins in row['instructions']) != size:
            raise ValueError(f'指令边界未闭合：{name}')
        result.append(row)
        if name in ('table_fields', 'area_fields', 'point_fields', 'config_fields'):
            for ins in proof.native.MD.disasm(bytes.fromhex(row['bytes']), va):
                for operand in ins.operands:
                    if operand.type == proof.native.X86_OP_MEM and operand.mem.base == proof.native.X86_REG_RIP:
                        target = ins.address + ins.size + operand.mem.disp
                        if proof.native.string(target):
                            string_vas.add(target)
    for name, va, size in [('reader_vtable', 0x535d368, 80), ('default_handler_vtable', 0x535d4b0, 32)]:
        result.append(proof.evidence_range(name, va, size, name, False))
    for va in sorted(string_vas):
        value = proof.native.rd(va, 180).split(b'\0')[0]
        result.append(proof.evidence_range('literal_' + hex(va), va, len(value) + 1, value.decode('ascii'), False))
    return result


def build_evidence():
    prior = json.loads((HERE / 'cloud_mechanism_protocol_evidence.json').read_text('utf-8'))
    sources = {}
    for name, path in [('current_disk_client', proof.native.EXE_PATH),
                       ('historical_client_text', proof.native.DUMP_PATH),
                       ('historical_client_map', proof.native.MAP_PATH)]:
        with path.open('rb') as stream:
            actual = hashlib.file_digest(stream, 'sha256').hexdigest()
        if actual != prior['sources'][name]['sha256']:
            raise ValueError(f'原件身份与既有证据不符：{name}')
        sources[name] = dict(path=path.as_posix(), size=path.stat().st_size, sha256=actual)
    sources['historical_client_text']['address_mapping'] = proof.native.MAP
    for name in ['story_xueyi_1753_audit.json', 'cloud_mechanism_runtime_evidence.json',
                 'cloud_mechanism_protocol_evidence.json', 'cloud_mechanism1753_client_evidence.json',
                 'cloud_mechanism1753_extract.py', 'current_listen_static.py',
                 'mall/decode_common_reward_ptt_20261112.py', 'mall/decode_commodity_table_20261112.py']:
        path = HERE / name
        sources[name] = dict(path=path.as_posix(), sha256=digest(path.read_bytes()))
    sources['extractor'] = dict(path=Path(__file__).as_posix(), sha256=digest(Path(__file__).read_bytes()))
    candidates = [dict(role='blueprint_cached', path=resolve(LOGICAL, True), binding='原包实际命中；map10046直接绑定仍待核实'),
        dict(role='uncached_comparison', path=resolve(LOGICAL, False), binding='解析器普通模式对照'),
        *[dict(role='conditional_directory', path=resolve(f'Data.BluePrintArea.level_51DXY.{sub}.BluePrintRuntimeTable', True),
               binding='10039历史目录或既有候选；不是10046已知目录') for sub in ('51DXY_001', '51DXY_002')],
        dict(role='global_blueprint_config', path=resolve('Data.BluePrint.BluePrintRuntimeTable.BluePrintConfig.BluePrintRuntimeConfig', True), binding='原生明确配置逻辑名'),
        dict(role='map_config', path=resolve('Data.Table.MapConfig', True), binding='原生MapConfig逻辑名；本轮不解析其对象行'),
        *[dict(role='conditional_script_path', path=path, binding='实际脚本stem＋目录线索；磁盘根路径尚未核实') for path in
          (f'GamePlay/BluePrint/BluePrintLua/{STEM}.lua', f'GamePlay/BluePrint/{STEM}.lua')]]
    audits, payloads = [], {}
    control = 'Data/Server/level_51DXY/planes_521520/DesignerStats.xml'
    for archive in ARCHIVES:
        index, metadata = read_index(archive)
        checks = []
        for candidate in candidates:
            item, encoded = resource(archive, index, candidate['path'])
            item.update(role=candidate['role'], binding=candidate['binding'])
            checks.append(item)
            if encoded is not None:
                payloads[(archive, candidate['role'])] = (item, encoded)
        if archive == 'Cache/otherbin.sfc':
            item, encoded = resource(archive, index, control)
            if item['archive_offset'] != 98050447 or digest(encoded) != 'bbd165f569f29585351b4c9b1438b94d31bdfd6080d324a94ca7ff58fa9dc0e8':
                raise ValueError('已知路径正向对照未复现')
            metadata['positive_control'] = item
        audits.append(dict(**metadata, checks=checks))
    table_item, table_encoded = payloads[('SFC/TableBin.sfc', 'blueprint_cached')]
    plain, envelope = unwrap(table_encoded, 'BluePrintRuntimeTable')
    rows, parsed = parse_blueprint(plain)
    targets = [row for row in rows if row['iCenterInstId'] == 1753]
    if len(targets) != 1 or targets[0]['szName'] != STEM:
        raise ValueError('1753对象行不是唯一预期脚本')
    target = dict(targets[0])
    start, length = target['plain_offset'], target['plain_size']
    target.update(raw_hex=plain[start:start + length].hex(), sha256=digest(plain[start:start + length]))
    config_item, config_encoded = payloads[('SFC/TableBin.sfc', 'global_blueprint_config')]
    config_plain, config_envelope = unwrap(config_encoded, 'BluePrintRuntimeConfig')
    config = parse_config(config_plain)
    protected = {}
    for path, expected in PROTECTED.items():
        actual = digest((HERE.parent / path).read_bytes())
        if actual != expected:
            raise ValueError(f'完成锁/既有审计基线发生变化：{path}')
        protected[path] = actual
    return dict(schema_version=1, date='2026-11-25', subject=dict(mechanism_id=1753, map_id=10046, opening_checkpoint=16502),
        scope='仅离线原件、历史代码与专项JSON/脚本；未执行目标、读写进程、创建角色或接触存档。',
        conclusion=dict(status='specific_1753_blueprint_object_recovered_callback_and_map_binding_unresolved',
            object_row_recovered=True, map10046_direct_binding_verified=False, actual_1753_success_callback=None,
            can_complete_16502=False, production_modified=False, completion_lock_preserved=True),
        sources=sources, native_evidence=native_evidence(),
        resolver=dict(logical_name=LOGICAL, default_type=0, separators='反斜杠、正斜杠、点',
            normal=resolve(LOGICAL, False), cached=resolve(LOGICAL, True),
            cache_choice='0x715640先验证缓存存在再置0x67ed200=1；0x6ffbf0读取、使用并恢复此格式值。本轮未观察运行值。',
            path_rule='0x715ac0拆分逻辑名；格式1前加Cache\\并由0x715860选bin，否则选xml；无冒号分支保留完整内部路径。',
            finish_template='GamePlay.BluePrint.%s.OnGBPFinish_%d',
            inferred_symbol_only=f'GamePlay.BluePrint.{STEM}.OnGBPFinish_1753',
            inferred_symbol_is_function_body_evidence=False,
            path_hash='ASCII路径正斜杠转反斜杠并大写；seed=0x1712e27f4d2960db，h=(h*0x43+byte) mod 2^64。已知原路径＋命中类名/逻辑名/全结构构成正向校验。'),
        archive_layout_correction=dict(index_start=12, record_size=12, record_format='<QI',
            observation='八个指定归档的键严格递增，抽样偏移指向u32长度＋zstd。已知DesignerStats路径正向命中；TableBin两条蓝图载体经解码回读其逻辑名。',
            supersedes='既有pendant审计和sfc_unpack.py把+0x18视为索引起点、把三个u32视作独立字段的解释；不修改这些共享文件。',
            limitation='没有据此推断所有SFC或VFS格式；Archive类名不是磁盘Archive目录。'),
        archive_queries=audits,
        recovered_blueprint=dict(resource=table_item, envelope=envelope, parsed=parsed, mechanism_1753=target,
            schema=dict(vector3_type_hash=VECTOR_HASH, point_type_hash=POINT_HASH, field_order='原生0x48b5cf0/0x48b5fa0/0x48b65a0注册顺序；不是按属性名猜测',
                area=['szName', 'iCenterInstId', 'bMapBluePrint', 'stLocation', 'm_vBluePrintPoint'],
                point=['iInstId', 'eQSRuntimeBPItemType', 'bServerCfg', 'stLocation', 'stRotation', 'iEntityId', 'iRadius', 'iAreaTolerateHeight'])),
        global_config=dict(resource=config_item, envelope=config_envelope, parsed=config),
        unresolved_map_config_resource=payloads[('SFC/TableBin.sfc', 'map_config')][0],
        unchanged_files_sha256=protected,
        exact_remaining_gaps=[
            '1753原始对象、脚本名和14个子点已恢复；尚缺地图10046的MapConfig行对level_51DXY/planes_521520的直接绑定。MapConfig.bin已定位到160573603，未解析其行。',
            f'缺{STEM}实际Lua正文、交互/注册条件及OnGBPFinish_1753函数体。两个条件脚本路径在所列8包中未命中，不证明脚本在其他路径或VFS不存在。',
            '缺由该脚本成功回调触发的请求实参、成功响应和任务结算确认；不得把子点区域、中心坐标、倒计时或通用登记协议当完成。',
            '384字节签名包尚未独立公钥验签；当前解码由原生schema/IV、CBC重编码和整对象消费交叉核实。'],
        stopped_search_scope=dict(archive_count=len(audits), candidate_count=len(candidates),
            no_full_package_scan=True, no_generic_protocol_rescan=True,
            no_runtime_or_vfs_directory_acquisition=True,
            reason='已取得可区分的新目录项及1753具体对象；回调路径缺根目录绑定，不继续无依据扩展后缀或重复通用协议搜索。'))


def map_config_fields():
    start, end = proof.containing(0x4b3d582)
    segment = proof.evidence_range('map_config_registration', start, end - start,
        'MapConfigTable/MapConfig的70字段原生注册顺序', False)
    instructions = list(proof.native.MD.disasm(bytes.fromhex(segment['bytes']), start))
    constructors = {0x70bf50: ('i32', 61), 0x70c440: ('qstring', 97),
                    0x70c1c0: ('bool', 613), 0x70c600: ('i32', 612),
                    0x76bac0: ('vector', 61)}
    fields = []
    for index, instruction in enumerate(instructions):
        if instruction.mnemonic != 'lea' or not instruction.op_str.startswith('rdx, [rip'):
            continue
        address = instruction.address + instruction.size + instruction.operands[1].mem.disp
        name = proof.native.string(address)
        if not name or not name.startswith('m') or name == 'm_vecMapConfig':
            continue
        if name in {field['name'] for field in fields}:
            continue
        calls = [item.operands[0].imm for item in instructions[index + 1:index + 30]
                 if item.mnemonic == 'call' and item.op_str.startswith('0x')]
        constructor = next(item for item in calls if item in constructors)
        kind, type_hash = constructors[constructor]
        # 0x4b3fb9e注册TransportLimitTypeTemplate，再以0x76bac0建立枚举数组。
        if name == 'm_transportLimitTypeArray':
            if constructor != 0x76bac0:
                raise ValueError('transport枚举数组注册入口不符')
            type_hash = 612
        fields.append(dict(name=name, kind=kind, type_hash=type_hash,
                           name_va=hex(address), registration_va=hex(instruction.address),
                           constructor_va=hex(constructor)))
    if len(fields) != 70:
        raise ValueError(f'MapConfig原生字段数不符：{len(fields)}')
    return fields, segment


def parse_map_config(plain, fields):
    reader = Reader(plain)
    if (reader.qname(), reader.qname(), reader.number('<H')) != ('MapConfigTable', 'MapConfigTable', 1):
        raise ValueError('MapConfig表头不符')
    count = reader.number('<I')
    rows, selected = [], []
    for ordinal in range(count):
        start = reader.pos
        if reader.number('<H') != len(fields):
            raise ValueError(f'MapConfig字段数不符：{ordinal}/{start}')
        row, spans = {}, []
        for field in fields:
            offset = reader.pos
            row[field['name']] = reader.field(field['kind'])
            if row['m_dwMapId'] in (10039, 10046):
                spans.append(dict(name=field['name'], plain_offset=offset,
                                  length=reader.pos - offset,
                                  bytes=plain[offset:reader.pos].hex()))
        rows.append(row)
        if row['m_dwMapId'] in (10039, 10046):
            selected.append(dict(fields=row, ordinal=ordinal, plain_offset=start,
                plain_size=reader.pos - start, raw_hex=plain[start:reader.pos].hex(),
                sha256=digest(plain[start:reader.pos]), field_ranges=spans))
    records_end = reader.pos
    if (reader.qname(), reader.number('<H')) != ('GameObj', 2):
        raise ValueError('MapConfig GameObj尾不符')
    logical_name, flags = reader.field('qstring'), reader.number('<I')
    if logical_name != 'Data.Table.MapConfig' or flags != 0x200400 or reader.pos != len(plain):
        raise ValueError('MapConfig逻辑名、标志或完整消费不符')
    if len({row['m_dwMapId'] for row in rows}) != count:
        raise ValueError('MapConfig地图编号不唯一')
    return dict(row_count=count, field_count=len(fields), records_end=records_end,
        logical_name=logical_name, flags=hex(flags), fully_consumed=True,
        parsed_rows_sha256=digest(json.dumps(rows, sort_keys=True, separators=(',', ':')).encode()),
        selected_rows=selected)


def map_binding_evidence():
    # 本分支只读已定位的TableBin两条资源；不调用八归档历史搜索。
    snapshot = json.loads(OUT.read_text('utf8'))
    sources = {}
    for name, path in [('current_disk_client', proof.native.EXE_PATH),
                       ('historical_client_text', proof.native.DUMP_PATH),
                       ('historical_client_map', proof.native.MAP_PATH)]:
        with path.open('rb') as stream:
            actual = hashlib.file_digest(stream, 'sha256').hexdigest()
        if actual != snapshot['sources'][name]['sha256']:
            raise ValueError(f'MapConfig原件身份与历史证据不符：{name}')
        sources[name] = dict(path=path.as_posix(), sha256=actual)
    fields, native = map_config_fields()
    schema_hash = math.prod(field['type_hash'] for field in fields) & 0x3fffffff
    SCHEMAS['MapConfigTable'] = schema_hash
    index, metadata = read_index('SFC/TableBin.sfc')
    item, encoded = resource('SFC/TableBin.sfc', index, resolve('Data.Table.MapConfig', True))
    if item != {key: value for key, value in snapshot['unresolved_map_config_resource'].items()
                if key not in ('role', 'binding')}:
        raise ValueError('已定位MapConfig载体身份发生变化')
    plain, envelope = unwrap(encoded, 'MapConfigTable')
    parsed = parse_map_config(plain, fields)
    selected = [row for row in parsed['selected_rows'] if row['fields']['m_dwMapId'] == 10046]
    if len(selected) != 1:
        raise ValueError('MapConfig 10046行不唯一或缺失')
    row = selected[0]
    logical = ('Data.BluePrintArea.' + row['fields']['m_strRootDir'] + '.'
               + row['fields']['m_strConfigSubDir'] + '.BluePrintRuntimeTable')
    blueprint_item, blueprint_encoded = resource('SFC/TableBin.sfc', index, resolve(logical, True))
    blueprint_plain, blueprint_envelope = unwrap(blueprint_encoded, 'BluePrintRuntimeTable')
    blueprint_rows, blueprint_parsed = parse_blueprint(blueprint_plain)
    targets = [target for target in blueprint_rows if target['iCenterInstId'] == 1753]
    if len(targets) != 1:
        raise ValueError('10046蓝图表中1753对象不唯一或缺失')
    target = targets[0]
    start, size = target['plain_offset'], target['plain_size']
    target.update(raw_hex=blueprint_plain[start:start + size].hex(),
                  sha256=digest(blueprint_plain[start:start + size]))
    if target != snapshot['recovered_blueprint']['mechanism_1753']:
        raise ValueError('1753对象与已恢复历史原件不一致')
    return dict(status='map10046_direct_static_blueprint_binding_verified_callback_unresolved',
        sources=sources, archive=metadata, resource=item, envelope=envelope,
        schema=dict(fields=fields, hash=schema_hash, native_registration=native,
                    hash_and_iv_evidence='static/cloud_mechanism1753_resource_resolution.json#/native_evidence'),
        parsed=parsed, map10046=row,
        binding=dict(map_id=10046, logical_name=logical, cached_path=resolve(logical, True),
            blueprint_resource=blueprint_item, blueprint_envelope=blueprint_envelope,
            blueprint_parsed=blueprint_parsed, mechanism_id=1753, object_sha256=target['sha256'],
            object_name=target['szName'], child_ids=[point['iInstId'] for point in target['points']],
            map10046_direct_binding_verified=True, runtime_entity_rid=None,
            native_loader='static/cloud_mechanism1753_resource_resolution.json#/native_evidence/0'),
        actual_1753_success_callback=None, can_complete_16502=False,
        search_scope=dict(archive_count=1, archive='SFC/TableBin.sfc', exact_resource_count=2,
                          other_archive_queries=0, process_access=False, save_access=False))


class ResourceResolutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = build_evidence()

    def test_actual_cached_entry_and_complete_table(self):
        table = self.evidence['recovered_blueprint']
        self.assertEqual(table['resource']['archive_offset'], 800766)
        self.assertEqual(table['envelope']['plain_sha256'], '523363745d41e10aeaca077243e56784d187e9b6725a47cee60efeccc2cda1e9')
        self.assertEqual((table['parsed']['row_count'], table['parsed']['point_count']), (294, 1850))
        self.assertTrue(table['parsed']['fully_consumed'])
        row = table['mechanism_1753']
        self.assertEqual((row['ordinal'], row['plain_offset'], row['iCenterInstId'], row['szName']), (197, 71756, 1753, STEM))
        self.assertEqual(len(row['points']), 14)
        self.assertNotIn(1753, [point['iInstId'] for point in row['points']])
        self.assertEqual(row['points'][5]['iInstId'], 1826)

    def test_archive_positive_control_and_missing_paths(self):
        control = self.evidence['archive_queries'][0]['positive_control']
        self.assertEqual((control['path_key'], control['archive_offset']), ('0x4adf4e2733079c64', 98050447))
        rejected = [check for archive in self.evidence['archive_queries'] for check in archive['checks']
                    if check['role'] in ('uncached_comparison', 'conditional_directory', 'conditional_script_path')]
        self.assertEqual(len(rejected), 40)
        self.assertTrue(all(check['archive_offset'] is None for check in rejected))

    def test_parser_rejects_truncation_and_wrong_row_schema(self):
        table = self.evidence['recovered_blueprint']
        index, _ = read_index('SFC/TableBin.sfc')
        _, encoded = resource('SFC/TableBin.sfc', index, table['resource']['path'])
        with self.assertRaisesRegex(ValueError, 'CBC'):
            unwrap(encoded[:-1], 'BluePrintRuntimeTable')
        plain, _ = unwrap(encoded, 'BluePrintRuntimeTable')
        damaged = bytearray(plain)
        struct.pack_into('<H', damaged, table['mechanism_1753']['plain_offset'], 4)
        with self.assertRaisesRegex(ValueError, '蓝图字段数'):
            parse_blueprint(damaged)
        with self.assertRaises(ValueError):
            parse_blueprint(plain[:-1])

    def test_native_guards_and_file_baselines(self):
        for row in self.evidence['native_evidence']:
            self.assertEqual(digest(bytes.fromhex(row['bytes'])), row['sha256'])
        self.assertEqual(self.evidence['unchanged_files_sha256'], PROTECTED)
        for name, expected in [('BluePrintRuntimeTable', 234268540), ('BluePrintRuntimeConfig', 560412849)]:
            self.assertEqual(SCHEMAS[name], expected)

    def test_only_proven_resolver_branch_is_accepted(self):
        self.assertEqual(path_key(resolve(LOGICAL, True)), 0x34181323ca2bbee)
        self.assertEqual(path_key(resolve(LOGICAL, True).replace(chr(92), '/').lower()), 0x34181323ca2bbee)
        with self.assertRaisesRegex(ValueError, '冒号'):
            resolve('unknown:' + LOGICAL, True)
        with self.assertRaisesRegex(ValueError, '空分段'):
            resolve('Data..BluePrintRuntimeTable', True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('write', 'verify', 'map-binding'))
    args = parser.parse_args()
    if args.mode == 'map-binding':
        print(json.dumps(map_binding_evidence(), ensure_ascii=False, indent=2))
        return
    result = build_evidence()
    if args.mode == 'write':
        with OUT.open('x', encoding='utf-8') as stream:
            stream.write(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    elif json.loads(OUT.read_text('utf-8')) != result:
        raise ValueError('保存的审计与原件重建结果不一致')
    print(json.dumps(dict(mode=args.mode, path=OUT.as_posix(),
        recovered_object=1753, points=14, callback_verified=False,
        can_complete_16502=False, archive_count=len(result['archive_queries'])), ensure_ascii=False))


if __name__ == '__main__':
    main()

