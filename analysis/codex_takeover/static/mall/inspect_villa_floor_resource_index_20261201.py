"""按已知底板对象名核对客户端SFC索引；只读取命中成员，不扫描包内容。"""
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.decode_common_reward_ptt_20261112 import path_hash


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[4]
    stems = ('Data/Layout/Home2/411002_buchong_002',
             'Cache/Data/Layout/Home2/411002_buchong_002',
             'data.layout.Home2.411002_buchong_002')
    candidates = [stem+extension for stem in stems for extension in ('', '.xml', '.bin', '.lay')]
    candidates += ['Data/Table/Home2/FurnitureItemTable.xml']
    wanted = {path_hash(name): name for name in candidates}
    if len(wanted) != len(candidates):
        raise ValueError('候选名哈希冲突')
    archives = []
    hits = []
    for path in sorted((root/'SFC').glob('*.sfc')):
        with path.open('rb') as stream:
            header = stream.read(12)
            if len(header) != 12 or header[:4] != b'SFC\x1a':
                raise ValueError(f'SFC头错误: {path}')
            version, count = struct.unpack_from('<II', header, 4)
            total = path.stat().st_size
            if version == 4:
                if 12+count*12 > total:
                    raise ValueError(f'SFC索引边界错误: {path}')
                index = stream.read(count*12)
                if len(index) != count*12:
                    raise ValueError(f'SFC索引截断: {path}')
                entries = [(key, offset, None, None) for key, offset in struct.iter_unpack('<QI', index)]
                index_digest = sha256(index).hexdigest()
            elif version == 2:
                offset = 8
                entries = []
                digest = sha256()
                while offset < total:
                    stream.seek(offset)
                    record = stream.read(16)
                    if len(record) != 16:
                        raise ValueError(f'V2记录头截断: {path}:{offset}')
                    key, size, metadata = struct.unpack('<QII', record)
                    if size > total-offset-16:
                        raise ValueError(f'V2记录越界: {path}:{offset}')
                    digest.update(record)
                    entries.append((key, offset, size, metadata))
                    offset += 16+size
                count = len(entries)
                index_digest = digest.hexdigest()
            else:
                raise ValueError(f'未识别SFC版本: {path}: {version}')
            archives.append(dict(archive=path.name, version=version, index_count=count,
                                 index_sha256=index_digest, sequential_to_eof=version == 2))
            for ordinal, (hashed, offset, size, metadata) in enumerate(entries):
                if hashed not in wanted:
                    continue
                if version == 4:
                    stream.seek(offset)
                    size, = struct.unpack('<I', stream.read(4))
                else:
                    stream.seek(offset+16)
                packed = stream.read(size)
                if len(packed) != size:
                    raise ValueError(f'SFC成员截断: {path}:{offset}')
                decoded = zstd.ZstdDecompressor().decompress(packed, max_length=32*1024*1024) if version == 4 else packed
                hits.append(dict(archive=path.name, version=version, metadata_word=metadata,
                    candidate=wanted[hashed], index_ordinal=ordinal,
                    offset=offset, path_hash=hex(hashed), compressed_bytes=size,
                    compressed_sha256=sha256(packed).hexdigest(), decoded_bytes=len(decoded),
                    decoded_sha256=sha256(decoded).hexdigest(), decoded_prefix_hex=decoded[:128].hex()))
    if not archives or not any(hit['candidate']=='Data/Table/Home2/FurnitureItemTable.xml'
                               and hit['archive']=='TableBin.sfc' for hit in hits):
        raise ValueError('原家具描述表阳性对照缺失')
    output = Path(__file__).with_name('villa_floor_resource_index_contract_20261201.json')
    report = dict(schema='villa-original-floor-resource-index-probe-v1', as_of='2026-12-01',
        root=str(root), candidates=candidates, archives=archives, hits=hits,
        archive_count=len(archives), index_records=sum(row['index_count'] for row in archives),
        payloads_read=len(hits),
        scope=dict(index_only_except_hits=True, game_started=False, character_saves_modified=False),
        limits=['A path hash match alone is not collision-proof; decoded identity is retained for inspection.',
                'This finite candidate set does not exclude a different filename, aggregate resource, or external/server layout.',
                'V2 sequential headers are walked to exact EOF; their fourth word is retained without assigning semantics. Equality of the V2 and V4 path-hash algorithms has not been independently established.',
                'A render/model asset, if found, does not establish an EntityCreate root RID or scene-space pose.'],
        producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), archives=len(archives), records=report['index_records'],
                          hits=[dict(archive=row['archive'],candidate=row['candidate'],bytes=row['decoded_bytes'])
                                for row in hits]), ensure_ascii=False))
