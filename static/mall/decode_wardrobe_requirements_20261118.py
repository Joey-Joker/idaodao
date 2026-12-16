"""Resolve original wardrobe achievement requirements from the two SFC tables."""
import hashlib
import json
import struct
from pathlib import Path

from compression import zstd

from decode_common_reward_ptt_20261112 import Reader, SOURCE, path_hash

HERE = Path(__file__).resolve().parent
TABLE = 'AchievementRequestTable'
FIELDS = (
    'dwAchvReqId', 'eTimeType', 'eCountType', 'eAchvReqType',
    'iAchvReqParam1', 'iAchvReqParam2', 'iAchvReqParam3', 'iAchvReqParam4',
    'iAchvReqParam5', 'iAchvReqParam6', 'strDesc', 'bShowPrompt',
    'iAchiMapPosX', 'iAchiMapPosY', 'szAchiTips', 'achvReqCondition',
)


def read_table(stream, index, suffix, flags):
    path = f'Cache\\Data\\Table\\Achievement\\{TABLE}_{suffix}.bin'
    offset = index[path_hash(path)]
    stream.seek(offset)
    size = struct.unpack('<I', stream.read(4))[0]
    data = zstd.ZstdDecompressor().decompress(stream.read(size), max_length=2**22)
    reader = Reader(data)
    assert reader.qname() == reader.qname() == TABLE and reader.number('<H') == 1
    count = reader.number('<I')
    rows = {}
    for _ in range(count):
        assert reader.number('<H') == len(FIELDS)
        row = {}
        for name in FIELDS:
            kind = 'qstring' if name in ('strDesc', 'szAchiTips', 'achvReqCondition') else 'bool' if name == 'bShowPrompt' else 'i32'
            row[name] = reader.field(kind)
        rows[row['dwAchvReqId']] = row
    assert len(rows) == count
    assert reader.qname() == 'QSSplitTableBase' and reader.number('<H') == 1 and reader.number('<I') == 0
    assert reader.qname() == 'GameObj' and reader.number('<H') == 2
    assert reader.field('qstring') == f'Data.Table.Achievement.{TABLE}_{suffix}'
    assert reader.number('<I') == flags and reader.pos == len(data)
    return rows, dict(path=path, offset=offset, rows=count, sha256=hashlib.sha256(data).hexdigest())


def main():
    with SOURCE.open('rb') as stream:
        magic, version, count = struct.unpack('<4sII', stream.read(12))
        assert magic == b'SFC\x1a' and version == 4
        index = dict(struct.iter_unpack('<QI', stream.read(count * 12)))
        glamour, glamour_source = read_table(stream, index, 'glamour', 0x400)
        retail, retail_source = read_table(stream, index, 'Retail', 0x1400800)
    achievement_source = HERE / 'achievement_purchase_source_definitions_20261118.json'
    charm_source = HERE / 'seasonal_wardrobe_charm_sources_20261118.json'
    shop = json.loads(achievement_source.read_bytes())
    charm = json.loads(charm_source.read_bytes())
    requirement_ids = {
        row[f'dwAchvReqId{i}'] for row in shop['source_rows'].values() for i in range(1, 17)
    } | {req['id'] for row in charm['achievements'].values() for req in row['requirements']}
    requirements = {}
    for rid in sorted(requirement_ids - {0}):
        row = glamour[rid]
        assert row == retail[rid], rid
        requirements[rid] = row

    purchase_fashions = {}
    for product, achievement in shop['requested_product_to_achievement'].items():
        row = shop['source_rows'][str(achievement)]
        assert row['eAchvCondType'] == 0 and row['eAchvItemRewardType'] == 0
        fashion_ids = []
        for i in range(1, 17):
            rid = row[f'dwAchvReqId{i}']
            if not rid:
                continue
            req = requirements[rid]
            assert row[f'iAchvReqParam{i}'] == 1
            assert (req['eTimeType'], req['eCountType'], req['eAchvReqType']) == (0, 2, 187)
            assert not any(req[f'iAchvReqParam{j}'] for j in range(2, 7)) and not req['achvReqCondition']
            fashion_ids.append(req['iAchvReqParam1'])
        purchase_fashions[product] = fashion_ids

    report = dict(
        schema='mall-wardrobe-requirement-source-v1', tables=[glamour_source, retail_source],
        metadata_registration='0x1fa8130..0x1fa862e', fashion_collection_enum='0x1fa52f7 = 187',
        inputs={path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                for path in (achievement_source, charm_source)},
        purchases=purchase_fashions, requirements=requirements,
    )
    (HERE / 'wardrobe_requirement_source_20261118.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')


if __name__ == '__main__':
    main()
