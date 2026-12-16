"""从本地原包恢复灵势唤灵与文心创作的商城消费表。"""

from hashlib import sha256
import json
from math import prod
from pathlib import Path
import re
import struct
import sys

from Crypto.Cipher import AES
from compression import zstd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'mall'))
from decode_common_reward_ptt_20261112 import Reader, SOURCE, path_hash

TABLES = {
    'lucky_draw': ('SSR', 'LuckyDrawTable', 'lucky', 37, True),
    'configs': ('SSR', 'SSRCfgTable', 'cfg', 74, False),
    'groups': ('SSR', 'SSRGroupTable', 'group', 1062, False),
    'rewards': ('Condition', 'ConditionRewardTable', 'condition', 1089, True),
}
FIELD_TYPES = {
    '0x70bf50': ('i32', 61),
    '0x70c600': ('i32', 612),
    '0x70c440': ('qstring', 97),
    '0x70c1c0': ('bool', 613),
    '0x76bac0': ('vector', 61),
    '0x73afd0': ('strings', 97),
}
COSTS = {3333041: 10660, 3333042: 10661, 33350021: 24001, 33350022: 24002}
PUBLISHED_RATES = re.compile(r'([^：<>\r\n]+)：<Font[^>]*>([\d.]+)%</Font>', re.I)


def decode(stream, index, folder, name, field_source, expected_rows, encrypted):
    virtual_path = f'Cache/Data/Table/{folder}/{name}.bin'
    offset = index[path_hash(virtual_path)]
    stream.seek(offset)
    size, = struct.unpack('<I', stream.read(4))
    header = bytes([len(name)])+name.encode()
    encoded = zstd.ZstdDecompressor().decompress(stream.read(size), max_length=1024**2)
    assert encoded.startswith(header)
    fields = {}
    for field in json.loads(field_source.read_bytes())['fields']:
        key, call = field['name'], field['call']
        if call in FIELD_TYPES and key not in ('int', 'string', 'String'):
            fields.setdefault(key, FIELD_TYPES[call])
    if name == 'ConditionRewardTable':
        fields['eRewardTypeArray'] = ('vector', 612)
    schema_hash = prod(tag for _, tag in fields.values()) & 0x3fffffff
    plain = encoded
    if encrypted:
        # The existing package reader established the signed envelope and CBC format.
        key = bytes.fromhex('ff1225f177f19236f266af72abf355bf')
        iv = (str(schema_hash)+name).encode()[:16]
        padded = AES.new(key, AES.MODE_CBC, iv).decrypt(encoded[len(header)+384:])
        padding = padded[-1]
        assert 1 <= padding <= 16 and padded.endswith(bytes([padding])*padding)
        plain = padded[:-padding]
    reader = Reader(plain)
    assert reader.qname() == reader.qname() == name and reader.number('<H') == 1
    count = reader.number('<I')
    assert count == expected_rows
    rows = {}
    for _ in range(count):
        assert reader.number('<H') == len(fields)
        row = {}
        for field, (kind, _) in fields.items():
            row[field] = ([reader.field('qstring') for _ in range(reader.number('<I'))]
                          if kind == 'strings' else reader.field(kind))
        rows[str(row['nId'])] = row
    end = reader.pos
    assert reader.qname() == 'QSSplitTableBase'
    assert reader.number('<H') == 1 and reader.number('<I') == 0
    assert reader.qname() == 'GameObj' and reader.number('<H') == 2
    assert reader.field('qstring') == f'Data.Table.{folder}.{name}'.replace('Data.Table', 'DATA.TABLE')
    assert reader.number('<I') == 0x400 and reader.pos == len(plain) and len(rows) == count
    proof = dict(archive_offset=offset, internal_path=virtual_path, rows=count, fields=len(fields),
                 encoded_sha256=sha256(encoded).hexdigest(), decoded_sha256=sha256(plain).hexdigest(),
                 schema_hash=schema_hash, record_end=end, complete=True)
    return rows, proof


def main():
    catalogs, sources = {}, {}
    with SOURCE.open('rb') as stream:
        assert stream.read(4) == b'SFC\x1a'
        version, count = struct.unpack('<II', stream.read(8))
        assert version == 4
        index = dict(struct.iter_unpack('<QI',stream.read(12*count)))
        for kind, (folder, name, fields, size, encrypted) in TABLES.items():
            catalogs[kind], sources[kind] = decode(stream, index, folder, name,
                HERE/(fields+'_row_fields.json'), size, encrypted)

    captured = json.loads(next(HERE.glob('*_full_resources.json')).read_bytes())
    comparisons = 0
    for kind, recovered in catalogs.items():
        for key, row in captured[kind].items():
            for field in recovered[key].keys() & row.keys():
                assert row[field] == recovered[key][field], (kind, key, field)
                comparisons += 1

    activities = {}
    configs = {}
    groups = {}
    rewards = {}
    for activity in catalogs['lucky_draw'].values():
        single = catalogs['configs'][str(activity['nOneSSRId'])]
        if single['nItemId'] not in COSTS:
            continue
        assert activity['eLuckyDrawType'] in (3, 5) and not activity['nAnySSRId']
        assert not activity['nMilestoneRewardArray']
        rates = [(name.strip(), value) for name, value in PUBLISHED_RATES.findall(activity['sDesc'])]
        activities[str(activity['nId'])] = {
            **{k: activity[k] for k in ('nId','sName','sStartTime','sEndTime','nOneSSRId','nTenSSRId',
                'nAnySSRId','nLevelLimit','eLuckyDrawType','eScoreType','bResultBinding','bNormal')},
            'published_rates_percent': dict(rates),
        }
        for cid, amount in ((activity['nOneSSRId'],1), (activity['nTenSSRId'],5)):
            row = catalogs['configs'][str(cid)]
            assert row['nItemId'] == single['nItemId'] and row['nItemShopId'] == COSTS[row['nItemId']]
            assert row['nItemNum'] == row['nOutputNum'] == amount and row['eLimitType'] == 2
            assert row['nFirstDrawGroupArray'] == row['nOutputGroupArray']
            assert row['nInitDrawGroupArray'] in ([], row['nOutputGroupArray'])
            configs[str(cid)] = row
            for gid in row['nOutputGroupArray']:
                group = catalogs['groups'][str(gid)]
                assert all(not group[f] for f in ('eOutputType','nCondition','bNoPutBack',
                    'nWeightAdjustCondtion','nAdjustWeight','iLimitNum','nOutputGroupArray'))
                groups[str(gid)] = group
                rid = str(group['nRewardId'])
                reward = catalogs['rewards'][rid]
                assert reward['nConditionArray'] == reward['eRewardTypeArray'] == [0]
                assert reward['nRewardParam3Array'] == [int(activity['bResultBinding'])]
                rewards[rid] = reward
    assert (len(activities),len(configs),len(groups),len(rewards)) == (12,24,158,158)
    assert all(row['nWeight']==0 for row in groups.values())
    doc = dict(schema='mall-market-draw-resources-v1', runtime_enabled=False, sources=sources,
        captured_field_comparisons=comparisons, activities=activities, configs=configs,
        groups=groups, rewards=rewards)
    path = HERE/'market_draw_original_20261118.json'
    path.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('12 activities, 24 configurations, 158 reward groups;',comparisons,'archived field comparisons')


if __name__ == '__main__':
    main()
