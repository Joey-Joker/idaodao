"""离线解析12011关联type2容器；只写同目录专属JSON，不执行客户端。"""
import argparse
from collections import Counter
from compression import zstd
import hashlib
import json
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_X86, CS_MODE_64
import pefile


HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
GAME = CORE.parents[1]
OUTPUT = HERE / 'type2_graph_carrier_resolution.json'
CONTAINER = GAME / 'SFC/level_005bs_DeCompressedSfc.sfc'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(path):
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=path.as_posix(), bytes=path.stat().st_size, sha256=digest)


def path_hash(path):
    value = 0x1712e27f4d2960db
    for byte in path.replace('/', '\\').upper().encode('ascii'):
        value = (value * 0x43 + byte) & 0xffffffffffffffff
    return value


def read_type2(data):
    assert data[:8] == bytes.fromhex('5346431a02000000')
    rows = []
    offset = 8
    prior = -1
    while offset < len(data):
        assert offset + 12 <= len(data), ('truncated record', offset)
        key, size = struct.unpack_from('<QI', data, offset)
        assert key > prior, ('duplicate or unordered key', offset)
        # Native 020120 skips size+4 after the size field; 021420 reads the
        # trailing u32 as the original length. This container has no tombstones.
        assert size != 0xffffffff, ('unexpected deleted record', offset)
        end = offset + 12 + size
        assert end + 4 <= len(data), ('truncated payload', offset, size)
        original_size, = struct.unpack_from('<I', data, end)
        rows.append(dict(ordinal=len(rows), path_hash=f'{key:016x}',
                         record_offset=offset, size_field_offset=offset + 8,
                         payload_offset=offset + 12, compressed_bytes=size,
                         original_size_offset=end, original_bytes=original_size,
                         next_record_offset=end + 4))
        prior = key
        offset = end + 4
    assert offset == len(data)
    return rows


def decode_lz4(source, expected):
    """Native 02A120的raw LZ4规则；完整消费输入并核对声明输出长度。"""
    result = bytearray()
    cursor = 0
    while cursor < len(source):
        token = source[cursor]
        cursor += 1
        literal = token >> 4
        if literal == 15:
            while True:
                assert cursor < len(source), 'truncated literal length'
                extra = source[cursor]
                cursor += 1
                literal += extra
                if extra != 255:
                    break
        assert cursor + literal <= len(source), 'truncated literal'
        assert len(result) + literal <= expected, 'literal exceeds declared length'
        result.extend(source[cursor:cursor + literal])
        cursor += literal
        if cursor == len(source):
            break
        assert cursor + 2 <= len(source), 'truncated match distance'
        distance, = struct.unpack_from('<H', source, cursor)
        cursor += 2
        assert 0 < distance <= len(result), ('invalid match distance', distance)
        length = (token & 15) + 4
        if token & 15 == 15:
            while True:
                assert cursor < len(source), 'truncated match length'
                extra = source[cursor]
                cursor += 1
                length += extra
                if extra != 255:
                    break
        assert len(result) + length <= expected, 'match exceeds declared length'
        pattern = result[-distance:]
        result.extend((pattern * ((length + distance - 1) // distance))[:length])
    assert cursor == len(source) and len(result) == expected
    return result


def native_evidence():
    """当前本地GFS文件及既有历史text快照；不读取任何运行中进程。"""
    gfs_path = GAME / 'GameFileSystem_x64.exe'
    client_path = GAME / 'XVersion/WuXia_Client_dx12.exe'
    dump_path = GAME / 'analysis/protect/out/client_text_nr2.bin'
    map_path = dump_path.with_suffix('.map.json')
    gfs = pefile.PE(str(gfs_path), fast_load=True)
    client = pefile.PE(str(client_path), fast_load=True)
    saved = dump_path.read_bytes()
    mapping = json.loads(map_path.read_text('utf8'))
    md = Cs(CS_ARCH_X86, CS_MODE_64)

    def saved_read(va, length):
        for region in mapping['regions']:
            delta = va - region['va']
            if 0 <= delta and delta + length <= region['size']:
                offset = region['off'] + delta
                return saved[offset:offset + length], dict(
                    path=dump_path.as_posix(), offset=offset,
                    address_space='historical saved client text VA')
        offset = client.get_offset_from_rva(va - client.OPTIONAL_HEADER.ImageBase)
        raw = client.get_data(va - client.OPTIONAL_HEADER.ImageBase, length)
        assert len(raw) == length
        return raw, dict(path=client_path.as_posix(), offset=offset,
                         address_space='local client PE VA')

    ranges = []
    # Instruction ranges begin on verified boundaries. Record full bytes and
    # decoding so each field interpretation can be checked without an engine.
    specs = (
        ('type_dispatch_and_index', 0x140021210, 0x208,
         'SFC magic；version2从+8开始，不读取count；逐条调用020120并按key注册。'),
        ('entry_reader', 0x140020120, 0x1d7,
         '无名称时读取QWORD key；version2记录size字段位置，跳过u32 size、size字节及尾u32。'),
        ('payload_reader', 0x140021420, 0x102,
         '从size字段位置读取长度，复制payload，再读取尾u32 original length。'),
        ('codec_dispatch', 0x1400203b0, 0x1c6,
         '先检测zstd magic；否则调用02A120并检查消费字节数；失败才尝试LZMA。'),
        ('lz4_token_decoder', 0x14002a1d0, 0x91,
         'token高4位literal长度、低4位match长度，16位回溯距离，255扩展长度。'),
        ('normalized_path_hash', 0x140021f7b, 0x6b,
         '斜杠转反斜杠、toupper、seed1712e27f4d2960db、乘43hex再加字节。'),
    )
    for label, va, length, meaning in specs:
        rva = va - gfs.OPTIONAL_HEADER.ImageBase
        raw = gfs.get_data(rva, length)
        assert len(raw) == length
        ranges.append(dict(id=label, va=hex(va), bytes=length, sha256=sha(raw),
                           file=gfs_path.as_posix(), file_offset=gfs.get_offset_from_rva(rva),
                           meaning=meaning, hex=raw.hex(), instructions=[
                               f'{i.address:x} {i.mnemonic} {i.op_str}'
                               for i in md.disasm(raw, va)]))
    for label, va, length, meaning in (
        ('height_suffix_initializer', 0x525ee0, 0x24,
         '5350498的.qshm经714ca0写入全局6862ef8。'),
        ('height_stem_initializer', 0x525f10, 0x24,
         '53504a0的TerrainHeightTile写入全局6862f00。'),
        ('height_path_caller', 0x112e298, 0xaa,
         'world路径附加TerrainHeightTile；X/Y与.qshm交给128a810。'),
        ('height_path_builder', 0x128a810, 0x128,
         '坐标以十进制转换，依次拼接stem、_、X、_、Y和suffix。'),
        ('mega_path_builder', 0x1195440, 0x39,
         '原生/Mega/MegaLayerCollision_%d_%d.mlc格式化X/Y并附加到world路径。'),
    ):
        raw, provenance = saved_read(va, length)
        ranges.append(dict(id=label, va=hex(va), bytes=length, sha256=sha(raw),
                           provenance=provenance, meaning=meaning, hex=raw.hex(),
                           instructions=[f'{i.address:x} {i.mnemonic} {i.op_str}'
                                         for i in md.disasm(raw, va)]))
    strings = []
    for va, expected in (
        (0x5350498, '.qshm'), (0x53504a0, 'TerrainHeightTile'),
        (0x53592e4, '_'), (0x541a638, 'data/world/'),
        (0x541a670, '/Mega/MegaLayerCollision_%d_%d.mlc'),
    ):
        raw, provenance = saved_read(va, len(expected) + 1)
        assert raw == expected.encode('ascii') + b'\0', (hex(va), raw)
        strings.append(dict(va=hex(va), value=expected, hex=raw.hex(), provenance=provenance))
    gfs.close()
    client.close()
    return dict(mode='离线反汇编；历史快照不视为当前运行客户端观测',
                sources=[identity(p) for p in (gfs_path, client_path, dump_path, map_path)],
                strings=strings, ranges=ranges)


def positive_controls(source, prior, type2_keys):
    """只使用已确证的四个场景名称与已知client键，不探测候选名。"""
    controls = []
    for archive, names in (
        ('Cache/otherbin.sfc', ('DesignerStats', 'MonsterPointConfig', 'AreaCfg', 'SeqPathPoint')),
        ('SFC/Common.sfc', ('Common',)),
    ):
        with (GAME / archive).open('rb') as stream:
            magic, version, count = struct.unpack('<III', stream.read(12))
            assert (magic, version) == (0x1a434653, 4)
            raw_index = stream.read(count * 12)
            index = dict(struct.iter_unpack('<QI', raw_index))
            for name in names:
                row = source['resources'][name]
                path = row['original_path']
                key = path_hash(path) if path else int(prior['client_event_resource']['path_hash'], 16)
                offset = index[key]
                assert offset == row['archive_offset']
                stream.seek(offset)
                size, = struct.unpack('<I', stream.read(4))
                raw = zstd.decompress(stream.read(size))
                assert len(raw) == row['length'] and sha(raw) == row['sha256']
                assert key not in type2_keys
                controls.append(dict(resource=name, original_path=path,
                                     path_hash=f'{key:016x}', positive_archive=archive,
                                     archive_offset=offset, decoded_bytes=len(raw),
                                     decoded_sha256=sha(raw), in_target_type2=False))
    return controls


def build_report():
    assert CORE == Path('D:/天涯明月刀/analysis/codex_takeover')
    source_path = HERE / 'source.json'
    prior_path = HERE / 'server_graph_resolution.json'
    source = json.loads(source_path.read_text('utf8'))
    prior = json.loads(prior_path.read_text('utf8'))
    assert tuple(source[k] for k in ('quest', 'event', 'map', 'plane')) == (27203, 12011, 12314, 515314)
    native = native_evidence()
    data = CONTAINER.read_bytes()
    rows = read_type2(data)
    assert len(rows) == 4160
    keyset = {int(r['path_hash'], 16) for r in rows}
    bindings = {}
    for kind, side, template in (
        ('mega_layer_collision', 64, 'Data/World/level_005bs/Mega/MegaLayerCollision_{}_{}.mlc'),
        ('terrain_height_tile', 8, 'Data/World/level_005bs/TerrainHeightTile_{}_{}.qshm'),
    ):
        for x in range(side):
            for y in range(side):
                path = template.format(x, y).replace('/', '\\')
                key = path_hash(path)
                assert key in keyset and key not in bindings, path
                bindings[key] = dict(kind=kind, original_path=path, tile_xy=[x, y])
    assert set(bindings) == keyset
    terms = ('12011', 'bs12011', '515314', '12314', 'Designer', 'INSTANCE.12011')
    text_hits = {term: dict(ascii=[], utf16le=[]) for term in terms}
    layer_counts = Counter()
    index_digest = hashlib.sha256()
    decoded_digest = hashlib.sha256()
    kinds = Counter()
    for row in rows:
        row.update(bindings[int(row['path_hash'], 16)])
        at, size = row['payload_offset'], row['compressed_bytes']
        compressed = data[at:at + size]
        raw = decode_lz4(compressed, row['original_bytes'])
        row.update(codec='raw_lz4', compressed_sha256=sha(compressed),
                   decoded_sha256=sha(raw), decoded_header_hex=raw[:20].hex())
        if row['kind'] == 'mega_layer_collision':
            version, layers, width, height = struct.unpack_from('<4I', raw)
            assert version == 8 and width == height == 64
            assert 1 <= layers <= 10 and len(raw) == 20 + 67648 * layers
            layer_counts[layers] += 1
            row['structure'] = dict(version=version, layers=layers, width=width, height=height,
                                    length_formula='20 + layers * 67648')
        else:
            marker, width, height = struct.unpack_from('<3I', raw)
            assert marker == 0xff000001 and width == height == 257
            assert len(raw) == 12 + width * height * 2 == 132110
            row['structure'] = dict(marker=hex(marker), width=width, height=height,
                                    sample_bytes=2, length_formula='12 + width * height * 2')
        for term in terms:
            for encoding, label in (('ascii', 'ascii'), ('utf-16-le', 'utf16le')):
                at = raw.lower().find(term.lower().encode(encoding))
                if at >= 0:
                    text_hits[term][label].append(dict(ordinal=row['ordinal'], decoded_offset=at))
        index_digest.update(data[row['record_offset']:row['payload_offset']])
        index_digest.update(data[row['original_size_offset']:row['next_record_offset']])
        decoded_digest.update(raw)
        kinds[row['kind']] += 1
    assert kinds == dict(mega_layer_collision=4096, terrain_height_tile=64)
    assert not any(hits for encodings in text_hits.values() for hits in encodings.values())
    controls = positive_controls(source, prior, keyset)
    return dict(
        schema='modern_12011_type2_graph_carrier_resolution_v1', date='2026-11-25',
        canonical=CORE.as_posix(), target=dict(quest=27203, event=12011, map=12314, plane=515314),
        status='type2_index_fully_resolved_spatial_carrier_server_graph_unlocated',
        completion_decision='keep_completion_locked',
        evidence_mode='仅离线文件读取与纯Python解码；未启动/重启/附加/注入游戏，未访问角色或Store',
        script=identity(Path(__file__)),
        received_evidence=[identity(source_path), identity(prior_path)],
        container=dict(identity(CONTAINER), header_hex=data[:8].hex(), version=2,
                       first_record_header_hex=data[8:20].hex(), entries=len(rows),
                       index_start=8, index_layout='连续记录，没有独立count或前置索引表',
                       record_layout='u64le path_hash; u32le compressed_length; payload[length]; u32le original_length',
                       record_step='16 + compressed_length', exact_eof=rows[-1]['next_record_offset'],
                       strictly_sorted_unique_keys=True, tombstones=0, trailing_bytes=0,
                       header_fields_sha256=index_digest.hexdigest(),
                       header_fields_hash_order='依record顺序连接Q+I字段及末尾original_length，排除payload',
                       decoded_entries=len(rows), decoded_bytes=sum(r['original_bytes'] for r in rows),
                       compressed_payload_bytes=sum(r['compressed_bytes'] for r in rows),
                       decoded_concat_sha256=decoded_digest.hexdigest(),
                       decoded_concat_order='原容器record顺序，无分隔符',
                       all_declared_lengths_verified=True, all_paths_bound=True),
        hash_convention=dict(normalization='ASCII / 转为反斜杠后大写',
                             seed='1712e27f4d2960db', multiplier='43', modulus='2^64',
                             evidence='normalized_path_hash'),
        resource_classes=dict(counts=dict(kinds),
                              mega_layer_histogram={str(k): v for k, v in sorted(layer_counts.items())},
                              path_basis='原生字面量/初始化/拼接函数，穷尽实际64x64和8x8坐标后4160键与容器键集合完全相等；未猜Designer文件名',
                              unknown_paths=0, unclassified_entries=0),
        native_evidence=native, known_resource_controls=controls,
        decoded_target_literal_checks=dict(scope='所有4160个完整解压payload，ASCII及UTF-16LE忽略ASCII大小写',
                                            results=text_hits,
                                            limitation='文本阴性只作辅助；主要排除依据是全部键的精确资源路径绑定及结构校验'),
        findings=[
            dict(kind='observed', text='type2已完整解析：4160条记录全量LZ4解码，边界精确对齐124372450字节EOF。'),
            dict(kind='observed', text='4096条均精确绑定原生MegaLayerCollision_X_Y.mlc；64条均精确绑定TerrainHeightTile_X_Y.qshm；没有剩余匿名条目。'),
            dict(kind='observed', text='四份planes_515314资源和已知12011客户端Lua键不在此type2；在原type4归档的正对照字节与source.json一致。'),
            dict(kind='conclusion', text='该type2是巴蜀碰撞/高度资源carrier，未承载独立Designer/12011服务端状态图文件；此前type2索引未解析的缺口在此关闭。'),
            dict(kind='unresolved', text='实际服务端图carrier仍未定位；此结论不扩展为所有归档或服务器部署中不存在该图。未恢复任何成功条件。'),
        ],
        precise_remaining_gap=[
            '事件12011/Map12314/Plane515314到服务器Designer图的原始名称或命名hash绑定仍缺失；type2解包/codec已非阻碍。',
            'Common.sfc键6b033f200084ff9d的原文件名与目录映射仍未知；客户端回调字节已知，但不含服务器成功转换边。',
            '仍缺服务器图节点/guard/状态转换/成功通知的原始字节与版本。',
        ],
        next_steps=[
            dict(priority=1, action='取得bs12011_stage01/12011服务器Designer导出或部署文件清单，沿实际资源条目定位carrier。',
                 required='原路径或命名hash、文件字节和版本，以及12011/12314/515314的引用绑定。'),
            dict(priority=2, action='若仅有现有客户端资料，取得Common.sfc键6b033f200084ff9d的原名称清单或事件资源resolver的静态映射。',
                 required='先证明12011回调的路径/目录，再追真实引用；不扩大候选名称字典。'),
        ],
        verification=dict(records=4160, decoded=4160, bound_paths=4160,
                          exact_eof=True, known_resource_positive_controls=5,
                          command='E:/Python315/python.exe -B static/modern_shuangyue/resolve_type2_graph_carrier.py --check'),
        limits=[
            '属于离线原生payload/文件格式取证，不是实机演出或桥接验收。',
            '未据此实现地形provider；qshm样本物理单位、MLC内部语义与原事件成功条件不在本轮还原范围。',
            '不把碰撞/高度记录、踩区、倒计时、终点或通用协议解释为12011成功；生产完成锁及旧audit均未修改。',
        ],
        entries=rows,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--write', action='store_true')
    mode.add_argument('--check', action='store_true')
    args = parser.parse_args()
    report = build_report()
    if args.check:
        assert json.loads(OUTPUT.read_text('utf8')) == report, '保存报告与当前字节/解析结果不一致'
        print('CHECK PASS', json.dumps(report['verification'], ensure_ascii=False))
    else:
        OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
        print('WROTE', OUTPUT.as_posix())
        print(json.dumps(report['verification'], ensure_ascii=False))


if __name__ == '__main__':
    main()
