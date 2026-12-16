"""只读恢复原首购配置；尚不接入角色领取状态或购买交付。"""
from pathlib import Path
import hashlib
import json
import struct

from compression import zstd
from decode_common_reward_ptt_20261112 import Reader, path_hash

HERE = Path(__file__).resolve().parent/'sale_resources'
SOURCE = Path(r'D:\天涯明月刀\SFC\TableBin.sfc')
NAME = 'Cache\\Data\\Table\\Store\\CommodityFirstBuy.bin'
FIELDS = [('iFirstBuyId', 'i32'), ('iCommodityId', 'i32'), ('enumPriceType', 'i32'),
          ('iPrice', 'i32'), ('bIsFree', 'bool')]


def main():
    with SOURCE.open('rb') as stream:
        header = stream.read(12)
        assert header[:4] == b'SFC\x1a' and struct.unpack_from('<I', header, 4)[0] == 4
        index = struct.iter_unpack('<QI', stream.read(struct.unpack_from('<I', header, 8)[0]*12))
        matches = [offset for name, offset in index if name == path_hash(NAME)]
        assert len(matches) == 1
        stream.seek(matches[0])
        compressed = stream.read(struct.unpack('<I', stream.read(4))[0])
    encoded = zstd.ZstdDecompressor().decompress(compressed, max_length=1024*1024)
    reader = Reader(encoded)
    assert reader.qname() == 'CommodityFirstBuy' and reader.qname() == 'CommodityFirstBuy'
    assert reader.number('<H') == 1
    count = reader.number('<I')
    rows = []
    for _ in range(count):
        assert reader.number('<H') == len(FIELDS)
        rows.append({name: reader.field(kind) for name, kind in FIELDS})
    assert reader.qname() == 'GameObj' and reader.number('<H') == 2
    assert reader.field('qstring') == 'Data.Table.Store.CommodityFirstBuy'
    assert reader.number('<I') == 0x400 and reader.pos == len(encoded)
    assert len({row['iFirstBuyId'] for row in rows}) == count == 31
    assert len({row['iCommodityId'] for row in rows}) == count
    commodity = json.loads((HERE/'CommodityTable_rows_20261112.json').read_bytes())
    assert {row['iCommodityId'] for row in rows} == {row['id'] for row in commodity if row['firstBuybonusItemId']}
    assert all(0 <= row['enumPriceType'] <= 2 and row['iPrice'] >= 0 for row in rows)
    output = HERE/'CommodityFirstBuy_rows_20261112.json'
    output.write_text(json.dumps(rows, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    evidence = ['first_buy_schema_native_20261112.txt', 'first_buy_table_bindings_native_20261112.txt',
                'first_buy_store_manager_native_20261112.txt', 'first_buy_handler_native_20261112.txt']
    proof = dict(schema='original-commodity-first-buy-recovery-v1', source=str(SOURCE),
        logical_path=NAME, name_hash=hex(path_hash(NAME)), offset=matches[0], records=count,
        compressed_sha256=hashlib.sha256(compressed).hexdigest(),
        encoded_sha256=hashlib.sha256(encoded).hexdigest(), decoded_rows_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
        first_bonus_commodity_ids_equal=True, runtime_enabled=False,
        native_findings=['World+CA8原配置；StoreMgr343C190从+88的512位状态筛选首购ID并建立+C8商品映射',
                         '343C260读取原iPrice和enumPriceType；尚未核实交易入口、状态协议和首购附赠绑定'],
        source_hashes={str(path.relative_to(HERE.parents[2])): hashlib.sha256(path.read_bytes()).hexdigest()
                       for path in [Path(__file__), *(HERE/name for name in evidence)]})
    (HERE/'commodity_first_buy_recovery_20261112.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(records=count, runtime_enabled=False, matching_first_bonus_products=count)))


if __name__ == '__main__':
    main()
