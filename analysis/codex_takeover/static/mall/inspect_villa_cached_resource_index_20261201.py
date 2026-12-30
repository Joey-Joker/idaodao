"""仅扩展到Cache/data/world下SFC索引，复用既有明确路径候选和原对象阳性对照。"""
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.decode_common_reward_ptt_20261112 import path_hash
from static.mall.villa_default_layout_probe_20261201 import CANDIDATES


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[4]
    prior = Path(__file__).with_name('villa_floor_resource_index_contract_20261201.json')
    control = 'Cache/data/world/level_021JY/TY_object_052_meshac-001.bin'
    names = set(json.loads(prior.read_bytes())['candidates']) | set(CANDIDATES) | {control}
    for directory in ('planes_517315', '021JY_001', ''):
        for prefix, extension in (('', '.xml'), ('Cache/', '.bin')):
            names.add(prefix+'Data/World/level_021jy/'+(directory+'/' if directory else '')
                      +'BluePrintRuntimeTable'+extension)
    wanted = {path_hash(name): name for name in names}
    if len(wanted) != len(names):
        raise ValueError('明确候选路径的哈希冲突')
    archives, hits = [], []
    for path in sorted((root/'Cache/data/world').rglob('*.sfc')):
        with path.open('rb') as stream:
            head = stream.read(12)
            if len(head) != 12 or head[:4] != b'SFC\x1a' or struct.unpack_from('<I', head, 4)[0] != 4:
                raise ValueError(f'缓存包不是已核对的V4索引: {path}')
            count, = struct.unpack_from('<I', head, 8)
            index = stream.read(count*12)
            if len(index) != count*12 or len(index)+12 > path.stat().st_size:
                raise ValueError(f'缓存包索引边界错误: {path}')
            archives.append(dict(path=str(path), entries=count, bytes=path.stat().st_size,
                                 index_sha256=sha256(index).hexdigest()))
            for ordinal, (key, offset) in enumerate(struct.iter_unpack('<QI', index)):
                if key not in wanted:
                    continue
                if not 12+len(index) <= offset <= path.stat().st_size-4:
                    raise ValueError('命中条目偏移越界')
                stream.seek(offset)
                size, = struct.unpack('<I', stream.read(4))
                packed = stream.read(size)
                if len(packed) != size:
                    raise ValueError('命中条目被截断')
                raw = zstd.decompress(packed)
                hits.append(dict(archive=str(path), candidate=wanted[key], key=hex(key),
                    ordinal=ordinal, offset=offset, compressed_bytes=len(packed),
                    compressed_sha256=sha256(packed).hexdigest(), decoded_bytes=len(raw),
                    decoded_sha256=sha256(raw).hexdigest(), decoded_prefix_hex=raw[:96].hex()))
    if not any(row['candidate'] == control and 'level_021jy' in row['archive'].lower() for row in hits):
        raise ValueError('缺少原QEntity路径阳性对照')
    output = Path(__file__).with_name('villa_cached_resource_index_contract_20261201.json')
    report = dict(schema='villa-cached-resource-index-probe-v1', as_of='2026-12-01',
        scope=dict(root=str(root/'Cache/data/world'), game_started=False, character_saves_modified=False,
                   index_only_except_hits=True, prior_root_sfc_archives_not_rescanned=True),
        prior_floor_probe=dict(path=str(prior), sha256=sha256(prior.read_bytes()).hexdigest()),
        candidates=sorted(names), archives=archives, hits=hits,
        archive_count=len(archives), index_records=sum(row['entries'] for row in archives),
        limits=['范围仅为Cache/data/world下的实际SFC文件和列出的明确候选；不排除未知路径、不同扩展名或服务端数据。',
                '名称哈希命中本身不是家具实例或默认模板布局的证明，保留原压缩/解压身份以供后续核对。'],
        producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), archives=len(archives), index_records=report['index_records'],
        candidates=len(names), hits=[dict(archive=Path(row['archive']).name,candidate=row['candidate']) for row in hits]), ensure_ascii=False))
