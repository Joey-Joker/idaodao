"""从已有原始物品快照和TableBin恢复魅力奖励的使用来源。"""
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys

from Crypto.Cipher import AES
from compression import zstd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(HERE.parent / 'mall')]
from decode_common_reward_ptt_20261112 import Reader, path_hash


def main():
    original = HERE.parent / 'gifts/item_gift_rows.json'
    rows = json.loads(original.read_bytes())['items']
    policies_path = HERE.parent / 'mall/general_item_resources_20261112/all_item_policies_39654.json'
    policies = json.loads(policies_path.read_bytes())
    pending = {str(row['nRewardItemId']) for row in json.loads((HERE / 'CharmProgressRewardTable.json').read_bytes())}
    pending.update(str(i) for i in range(2491191, 2491196))
    roots = sorted(pending, key=int)
    selected = {}
    while pending:
        key = pending.pop()
        if key in selected:
            continue
        selected[key] = rows.get(key)
        if selected[key]:
            pending.update(re.findall(r'AddGoods[(] *([0-9]+)', selected[key]['other_effect']))
    meta = json.loads((HERE.parent / 'mall/fashion_set_purchase_achievement_source_20261118.json').read_bytes())
    with (ROOT / 'SFC/TableBin.sfc').open('rb') as f:
        _, version, count = struct.unpack('<4sII', f.read(12))
        assert version == 4
        index = dict(struct.iter_unpack('<QI', f.read(count * 12)))
        tables = {}
        for name, folder in (('FashionSetTable', 'Fashion'), ('HeadPrintStyleTable', 'HeadPrint')):
            f.seek(index[path_hash(f'Cache/Data/Table/{folder}/{name}.bin')])
            tables[name] = zstd.ZstdDecompressor().decompress(f.read(struct.unpack('<I', f.read(4))[0]), max_length=2**22)
    name = 'FashionSetTable'
    schema_hash = math.prod(612 if field in ('nBehaviorTriggerTypeArray', 'set_quality')
                            else {'i32': 61, 'vector': 61, 'qstring': 97, 'bool': 613}[kind]
                            for field, kind in meta['fields']) & 0x3fffffff
    plain = AES.new(bytes.fromhex('ff1225f177f19236f266af72abf355bf'), AES.MODE_CBC,
                    iv=(str(schema_hash) + name).encode()[:16]).decrypt(tables[name][1 + len(name) + 384:])
    padding = plain[-1]
    assert 1 <= padding <= 16 and plain[-padding:] == bytes([padding]) * padding
    plain = plain[:-padding]
    assert hashlib.sha256(plain).hexdigest() == meta['sha256']
    reader = Reader(plain)
    assert reader.qname() == reader.qname() == name and reader.number('<H') == 1
    sets = {}
    for _ in range(reader.number('<I')):
        assert reader.number('<H') == len(meta['fields'])
        row = {field: reader.field(kind) for field, kind in meta['fields']}
        sets[str(row['nFashionSetID'])] = row['szEquipsArray']
    assert reader.qname() == 'QSSplitTableBase' and reader.number('<H') == 1 and reader.number('<I') == 0
    assert reader.qname() == 'GameObj' and reader.number('<H') == 2
    assert reader.field('qstring') == 'Data.Table.Fashion.FashionSetTable'
    assert reader.number('<I') == 1024 and reader.pos == len(plain)
    styles = {}
    raw = tables['HeadPrintStyleTable']
    for style in range(9266, 9271):
        needle = struct.pack('<H5i', 13, style, 1, 0, 0, 0)
        assert raw.count(needle) == 1
        reader = Reader(raw)
        reader.pos = raw.index(needle) + len(needle)
        styles[str(style)] = dict(name=reader.field('qstring'), description=reader.field('qstring'), icon=reader.field('qstring'),
                                  source_type=1, display_position=0)
    used_sets = {match[1] for row in selected.values() if row
                 and (match := re.fullmatch(r'CollectFashionSetOrRetrunMoney[(]([0-9]+),1,[0-9]+[)]', row['other_effect']))}
    doc = dict(roots=roots, items={k: v for k, v in selected.items() if v is not None},
               policies={k: policies[k] for k in selected if k in policies},
               fashion_sets={k: sets[k] for k in used_sets}, head_prints=styles,
               sources={str(original.relative_to(ROOT)): hashlib.sha256(original.read_bytes()).hexdigest(),
                        str(policies_path.relative_to(ROOT)): hashlib.sha256(policies_path.read_bytes()).hexdigest(),
                        'FashionSetTable.plain': hashlib.sha256(plain).hexdigest(),
                        'HeadPrintStyleTable': hashlib.sha256(raw).hexdigest()})
    (HERE / 'reward_uses.json').write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding='utf8')
    print(dict(roots=len(roots), item_rows=len(doc['items']), policies=len(doc['policies']), sets=len(used_sets), head_prints=len(styles)))


if __name__ == '__main__':
    main()
