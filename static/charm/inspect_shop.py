"""从原包恢复4081魅力商店；校验整表、已留存货架和文件尾。"""
import hashlib
import json
from pathlib import Path
import struct
import sys
import xml.etree.ElementTree as ET

from Crypto.Cipher import AES
from compression import zstd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE.parent / 'mall'))
from decode_common_reward_ptt_20261112 import Reader, path_hash

STRINGS = {'showCondition', 'buyCondition', 'mBuyConditionTips', 'szRefreshStartTime',
           'szRefreshEndTime', 'szRefreshParameter', 'mInventoryStartTime', 'confirmCondition',
           'confirmDesc', 'szName', 'discountTip', 'levelupTip', 'szSaleEndTime'}
BOOLS = {'bBound', 'bLimit', 'isCombineLimit', 'bReferencePrice', 'timeLimitCondition'}


def main():
    previous = json.loads((HERE.parent / 'mall/voucher_shopitem_original_rows_20261118.json').read_bytes())
    logical = 'Cache/Data/Table/ShopItem/ShopItem_Retail.bin'
    with (ROOT / 'SFC/TableBin.sfc').open('rb') as f:
        magic, version, count = struct.unpack('<4sII', f.read(12))
        assert magic == b'SFC\x1a' and version == 4
        index = dict(struct.iter_unpack('<QI', f.read(count * 12)))
        offset = index[path_hash(logical)]
        f.seek(offset)
        encoded = zstd.ZstdDecompressor().decompress(f.read(struct.unpack('<I', f.read(4))[0]), max_length=2**25)
    padded = AES.new(bytes.fromhex('ff1225f177f19236f266af72abf355bf'), AES.MODE_CBC,
                     iv=b'760291328ShopIte').decrypt(encoded[393:])
    padding = padded[-1]
    assert 1 <= padding <= 16 and padded[-padding:] == bytes([padding]) * padding
    plain = padded[:-padding]
    assert hashlib.sha256(plain).hexdigest() == previous['plain_sha256']
    r = Reader(plain)
    assert r.qname() == r.qname() == 'ShopItem' and r.number('<H') == 1
    count = r.number('<I')
    rows = {}
    for _ in range(count):
        assert r.number('<H') == len(previous['field_order'])
        row = {}
        for name in previous['field_order']:
            if name == 'fRandomWeight':
                value = r.number('<f')
            elif name == 'szBondPriceArray':
                value = [r.number('<f') for _ in range(r.number('<I'))]
            else:
                kind = 'qstring' if name in STRINGS else 'bool' if name in BOOLS else 'vector' if name.endswith('Array') else 'i32'
                value = r.field(kind)
            row[name] = value
        assert row['dwID'] not in rows
        rows[row['dwID']] = row
    assert r.qname() == 'QSSplitTableBase' and r.number('<H') == 1 and r.number('<I') == 0
    assert r.qname() == 'GameObj' and r.number('<H') == 2
    assert r.field('qstring') == 'Data.Table.ShopItem.ShopItem_Retail'
    assert r.number('<I') == previous['flags'] and r.pos == len(plain)
    for old in previous['matched']:
        assert all(old[k] == rows[old['dwID']][k] for k in previous['field_order'])
    selected = sorted((row for row in rows.values() if 4081 in row['dwShopIDArray']), key=lambda row: (row['nSortOrder'], row['dwID']))
    metadata = HERE.parent / 'mall/Data_Table_ShopTable_ShopTable.xml'
    root = ET.fromstring(metadata.read_bytes().replace(b'[XlsProp]', b'XlsProp'))
    shop, = [dict(e.attrib) for e in root.iter('mShops') if e.attrib.get('dwShopID') == '4081']
    doc = dict(shop=shop, rows=selected, source=dict(path=logical, offset=offset, total_rows=count,
        plain_sha256=hashlib.sha256(plain).hexdigest(), metadata_sha256=hashlib.sha256(metadata.read_bytes()).hexdigest()))
    (HERE / 'shop_catalog.json').write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding='utf8')
    print(dict(shop=4081, shelves=len(selected), total_rows=count, voucher_rows_checked=len(previous['matched'])))


if __name__ == '__main__':
    main()
