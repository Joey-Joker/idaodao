"""从原归档的明确羽林宫分表读取技能行，不访问运行客户端。"""
from pathlib import Path
from compression import zstd
from Crypto.Cipher import AES
import hashlib
import json
import re
import struct

from static.mall.fashion_resources.parse_skill_logical_source import Reader, schema
from static.world_mobs.probe_original_sources import path_hash

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / 'static/yulingong/wood_skill_source_20261126'
OBJECT = 'Data.Table.SkillLogical.SkillLogical_YLG_S4'
INDEX_SHA = '73ca232accb38b7e6e9f6315e62572e3480043d60d13cbb48a3ac40c1b646c21'


def main():
    archive = ROOT.parents[1] / 'SFC/TableBin.sfc'
    DEST.mkdir(exist_ok=True)
    provenance = []
    with archive.open('rb') as source:
        assert struct.unpack('<III', source.read(12)) == (0x1a434653, 4, 11011)
        raw_index = source.read(11011 * 12)
        assert hashlib.sha256(raw_index).hexdigest() == INDEX_SHA
        index = dict(struct.iter_unpack('<QI', raw_index))
        for path, filename in (
                ('Data\\Table\\SkillLogical.xml', 'SkillLogical.root.xml'),
                ('Cache\\' + OBJECT.replace('.', '\\') + '.bin', 'SkillLogical_YLG_S4.original.bin')):
            offset = index[path_hash(path)]
            source.seek(offset)
            size = struct.unpack('<I', source.read(4))[0]
            assert 0 < size <= 8 * 1024 * 1024
            compressed = source.read(size)
            assert len(compressed) == size
            raw = zstd.ZstdDecompressor().decompress(compressed, max_length=32 * 1024 * 1024)
            output = DEST / filename
            if output.exists():
                assert output.read_bytes() == raw, str(output)
            else:
                output.write_bytes(raw)
            provenance.append(dict(path=path, path_hash=hex(path_hash(path)), offset=offset,
                frame_offset=offset + 4, compressed_size=size,
                compressed_sha256=hashlib.sha256(compressed).hexdigest(),
                size=len(raw), sha256=hashlib.sha256(raw).hexdigest(), file=filename))
            if filename.endswith('.xml'):
                assert OBJECT.encode() in re.findall(rb'\[RefObj\]="([^"]+)"', raw)
    prefix = raw[:raw[0] + 1]
    assert prefix == b'\x13stSkillLogicalTable'
    body = raw[len(prefix):]
    assert (len(body) - 384) % 16 == 0
    key = struct.pack('<4I', 0xf12512ff, 0x3692f177, 0x72af66f2, 0xbf55f3ab)
    iv = (b'0' + prefix[1:]).ljust(16, b'\0')[:16]
    plain = AES.new(key, AES.MODE_CBC, iv=iv).decrypt(body[384:])
    padding = plain[-1]
    assert 1 <= padding <= 16 and plain[-padding:] == bytes([padding]) * padding
    plain = plain[:-padding]
    assert plain.startswith(prefix + prefix)
    (DEST / 'SkillLogical_YLG_S4.decrypted.bin').write_bytes(plain)
    reader = Reader(plain)
    reader.prefix('stSkillLogicalTable')
    reader.prefix('stSkillLogicalTable')
    reader.count(1)
    count = reader.scalar('I')
    assert 0 < count < 100000
    fields = schema()
    selected, ids = [], []
    for _ in range(count):
        row = reader.record(fields)
        skill = row['fields']['m_nSkillID']
        ids.append(skill)
        if 341000 <= skill < 341100:
            selected.append(row)
    footer = reader.offset
    reader.prefix('QSSplitTableBase')
    reader.count(1)
    assert reader.scalar('I') == 0
    reader.prefix('GameObj')
    reader.count(2)
    assert reader.string() == OBJECT
    assert reader.scalar('I') == 0x400 and reader.offset == len(plain)
    assert len(ids) == len(set(ids))
    assert {341009, 341015, 341016, 341017, 341018, 341019, 341020} <= set(ids)
    result = dict(schema='original-yulingong-s4-wood-skills-v1',
        source=dict(archive=str(archive), index_sha256=INDEX_SHA, records=provenance,
            decrypted_size=len(plain), decrypted_sha256=hashlib.sha256(plain).hexdigest()),
        row_count=count, field_count=len(fields), footer_offset=footer,
        complete_table_decoded=True, selected_rows=selected)
    output = DEST / 'wood_skill_contract.json'
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps(dict(file=str(output), row_count=count, field_count=len(fields),
        selected_ids=[r['fields']['m_nSkillID'] for r in selected],
        complete_table_decoded=True), ensure_ascii=False))


if __name__ == '__main__':
    main()
