"""从原包解码商城完整字段，与既有独立资源快照交叉核对。"""
from datetime import datetime
from pathlib import Path
import hashlib
import json
import math
import struct
import sys

from Crypto.Cipher import AES
from compression import zstd
from decode_common_reward_ptt_20261112 import Reader, path_hash

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from mall_period_policy import LOCAL_TIME

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE/'sale_resources'
SOURCE = Path(r'D:\天涯明月刀\SFC\TableBin.sfc')
CLASS = 'CommodityTable'
ENUMS = {'itemType', 'priceType', 'sellTimeType', 'serverLimitPeriod',
         'personalLimitPeriod', 'fashionType', 'businessType', 'eBanGenderArray'}
OLD = dict(id='id', price='price', currency_id='priceType', is_free='isFree',
           use_discount='use_discount', discount='discount', bound='bound',
           sell_duration='sellDuration', sell_time_type='sellTimeType',
           server_limit_period='serverLimitPeriod', server_limit_count='serverLimitCount',
           personal_limit_period='personalLimitPeriod', personal_limit_count='personalLimitCount',
           combine_limit='isCombineLimit', combine_limit_cfg='combineLimitCfg',
           buy_condition='buyCondition', buy_exec='buyExec', off_sell='offSell',
           step_price_id='stepPriceID', show_in_store='showInStore', show_in_store_client='showInStoreClient',
           max_accumulate_count='nMaxAccumulateNum', buy_from_daojucheng='buyFromDaojucheng',
           accumulate_limit='bAccumulateLimit', item_name='itemName')
STRINGS = dict(sellStartTime=0x80, itemName=0xb8, itemTips=0xc8,
               combineGroupLabel=0xe0, buyCondition=0x108, buyConditionTips=0x118,
               buyExec=0x128, onSaleLabelText=0x168, starttime=0x188)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def property_hash(name):
    value = 0xdada5151
    for byte in name.upper().encode('ascii'):
        value = (value*71 + byte) & 0xffffffff
    return value


def decode(index, stream, suffix, fields, iv):
    logical = f'Cache\\Data\\Table\\Store\\CommodityTable_{suffix}.bin'
    matches = [offset for hashed, offset in index if hashed == path_hash(logical)]
    assert len(matches) == 1, logical
    stream.seek(matches[0])
    compressed = stream.read(struct.unpack('<I', stream.read(4))[0])
    encoded = zstd.ZstdDecompressor().decompress(compressed, max_length=32*1024*1024)
    prefix = bytes([len(CLASS)]) + CLASS.encode()
    assert encoded.startswith(prefix)
    ciphertext = encoded[len(prefix)+384:]
    key = bytes.fromhex('ff1225f177f19236f266af72abf355bf')
    padded = AES.new(key, AES.MODE_CBC, iv).decrypt(ciphertext)
    padding = padded[-1]
    assert 1 <= padding <= 16 and padded[-padding:] == bytes([padding])*padding
    plain = padded[:-padding]
    assert AES.new(key, AES.MODE_CBC, iv).encrypt(padded) == ciphertext
    reader = Reader(plain)
    assert reader.qname() == CLASS and reader.qname() == CLASS
    assert reader.number('<H') == 1
    count = reader.number('<I')
    rows = []
    for _ in range(count):
        offset = reader.pos
        assert reader.number('<H') == len(fields)
        row = {field['name']: reader.field(field['kind']) for field in fields}
        row.update(_offset=offset, _size=reader.pos-offset)
        rows.append(row)
    end = reader.pos
    assert reader.qname() == 'QSSplitTableBase'
    assert reader.number('<H') == 1 and reader.number('<I') == 0
    assert reader.qname() == 'GameObj' and reader.number('<H') == 2
    assert reader.field('qstring') == f'Data.Table.Store.CommodityTable_{suffix}'
    flags = reader.number('<I')
    assert reader.pos == len(plain)
    assert len({row['id'] for row in rows}) == count
    return rows, plain[:end], dict(logical_path=logical, name_hash=hex(path_hash(logical)),
        offset=matches[0], compressed_sha256=digest(compressed), encoded_sha256=digest(encoded),
        plain_sha256=digest(plain), records=count, records_end=end, object_flags=flags)


def main():
    schema_path = EVIDENCE/'CommodityItem_sorted_fields_20261112.json'
    fields = json.loads(schema_path.read_bytes())
    assert len(fields) == 63
    assert all(field['name_hash'] == property_hash(field['name']) for field in fields)
    assert fields == sorted(fields, key=lambda field: (field['name_hash'], field['name']))
    schema_hash = math.prod(612 if field['name'] in ENUMS else
        dict(i32=61, vector=61, qstring=97, bool=613)[field['kind']] for field in fields) & 0x3fffffff
    assert schema_hash == 248053760
    iv = (str(schema_hash)+CLASS).encode()[:16]
    with SOURCE.open('rb') as stream:
        header = stream.read(12)
        assert header[:4] == b'SFC\x1a' and struct.unpack_from('<I', header, 4)[0] == 4
        index = list(struct.iter_unpack('<QI', stream.read(struct.unpack_from('<I', header, 8)[0]*12)))
        rows, payload, default = decode(index, stream, 'Default', fields, iv)
        retail_rows, retail_payload, retail = decode(index, stream, 'Retail', fields, iv)
    assert rows == retail_rows and payload == retail_payload
    by_id = {row['id']: row for row in rows}
    catalog_raw = (HERE/'catalog.json').read_bytes()
    catalog = json.loads(catalog_raw)
    assert {row['id'] for row in catalog['products']} == set(by_id)
    comparisons = 0
    for previous in catalog['products']:
        row = by_id[previous['id']]
        for old, new in OLD.items():
            assert previous[old] == row[new], (row['id'], old)
            comparisons += 1
        assert [item['template_id'] for item in previous['items']] == row['itemIdArray']
        assert [item['count'] for item in previous['items']] == row['itemCountArray']
        comparisons += 2
    snapshots = {}
    snapshot_hashes = {}
    for path in catalog['source']:
        data = Path(path).read_bytes()
        snapshot_hashes[str(Path(path).relative_to(ROOT))] = digest(data)
        for line in data.splitlines():
            payload_row = json.loads(line).get('payload', {})
            if payload_row.get('kind') == 'mall_commodity_batch':
                snapshots.update({row['id']: row for row in payload_row['rows']})
    assert set(snapshots) == set(by_id)
    string_lengths = 0
    for tid, snapshot in snapshots.items():
        raw = struct.pack('<120I', *snapshot['raw_words'])
        for name, offset in STRINGS.items():
            tag = raw[offset+15]
            length = struct.unpack_from('<I', raw, offset+8)[0] if tag & 0x80 else 15-tag
            assert len(by_id[tid][name].encode('utf8')) == length, (tid, name)
            if not tag & 0x80:
                assert raw[offset:offset+length] == by_id[tid][name].encode('utf8'), (tid, name)
            string_lengths += 1
    windows = {}
    for row in rows:
        if not row['sellStartTime']:
            assert row['sellDuration'] == row['sellTimeType'] == 0
            continue
        assert row['sellDuration'] > 0 and row['showtime'] >= 0
        window = dict(start=row['sellStartTime'], duration_hours=row['sellDuration'],
                      time_type=row['sellTimeType'], preview_hours=row['showtime'])
        if row['sellTimeType'] == 0:
            start = datetime.strptime(row['sellStartTime'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=LOCAL_TIME).timestamp()
            window.update(opens_at=int(start), closes_at=int(start+row['sellDuration']*3600))
        else:
            assert row['sellTimeType'] == 1 and row['offSell']
        windows[str(row['id'])] = window
    native_names = ['CommodityInfo_schema_native_20261112.txt', 'property_name_hash_native_20261112.txt',
                    'sale_duration_rule_native_20261112.txt', 'is_in_sell_duration_native_20261112.txt']
    rows_path = EVIDENCE/'CommodityTable_rows_20261112.json'
    rows_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    proof = dict(schema='original-commodity-decoding-v1', source=str(SOURCE), resources=[default, retail],
        schema_hash=schema_hash, iv=iv.decode(), field_comparisons=comparisons,
        decoded_rows_sha256=digest(rows_path.read_bytes()),
        snapshot_string_lengths=string_lengths, original_snapshots=snapshot_hashes,
        business_rows_identical_between_default_and_retail=True,
        signature_status='384字节签名包边界已核对，尚未独立公钥验签',
        source_hashes={str(path.relative_to(ROOT)): digest(path.read_bytes()) for path in
                      [Path(__file__), schema_path, *(EVIDENCE/name for name in native_names)]})
    (EVIDENCE/'commodity_decoding_verification_20261112.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    supplement = dict(schema='original-mall-sale-windows-v1', catalog_sha256=digest(catalog_raw),
        products=len(rows), windows=windows,
        purchase_policy='UTC+08:00固定日期[start,start+duration*3600)，showtime仅展示预告；相对开服时间未恢复',
        native_evidence='343B940小时乘3600；343B93D/343B9A2的showtime为展示预告，不能提前购买',
        decoding_proof_sha256=digest((EVIDENCE/'commodity_decoding_verification_20261112.json').read_bytes()))
    (HERE/'sale_windows_20261112.json').write_text(json.dumps(supplement, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(products=len(rows), field_comparisons=comparisons, string_lengths=string_lengths,
                          windows=len(windows), relative=sum(row['time_type'] == 1 for row in windows.values()))))


if __name__ == '__main__':
    main()
