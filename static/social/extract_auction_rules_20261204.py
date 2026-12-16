"""从原包明文恢复商品拍卖规则；字段顺序对应客户端注册表496028e..49666ab。"""
import hashlib
import json
from pathlib import Path
import sys
import struct

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from static.mall.decode_common_reward_ptt_20261112 import Reader
from static.social.extract_family_xiaoye_sales import frame, TABLEBIN, CFG_OFFSET, BID_OFFSET, prices
from Crypto.Cipher import AES


def extract():
    with TABLEBIN.open('rb') as stream:
        raw = frame(stream, CFG_OFFSET)
    rd = Reader(raw)
    assert rd.qname() == rd.qname() == 'AuctionCfgTable'
    assert rd.number('<H') == rd.number('<I') == 1
    assert rd.number('<H') == 20
    limits = dict(zip(('onsale', 'history', 'max_total', 'max_unit'),
                      (rd.number('<i'), rd.number('<i'), rd.number('<q'), rd.number('<q'))))
    mail = []
    for fields in (16, 15):
        assert rd.number('<H') == fields
        mail.append([rd.field('qstring') for _ in range(fields)])
    assert rd.number('<H') == 2
    for _ in range(2):
        for _ in range(rd.number('<I')):
            assert rd.number('<H') == 2
            rd.take(8)
    assert rd.number('<H') == 1
    storage = {}
    for _ in range(rd.number('<I')):
        assert rd.number('<H') == 8
        hours, kind, base, percent, *_ = [rd.number('<i') for _ in range(8)]
        storage[kind] = dict(hours=hours, base=base, percent=percent)
    assert rd.number('<H') == 1
    for _ in range(rd.number('<I')):
        assert rd.number('<H') == 1
        rd.take(4)
    assert rd.number('<H') == 1
    delay = []
    for _ in range(rd.number('<I')):
        assert rd.number('<H') == 3
        delay.append([rd.number('<Q'), rd.number('<Q'), rd.number('<i')])
    for _ in range(3):
        assert rd.number('<H') == 6
        rd.take(28)
    assert rd.number('<H') == 3
    rd.take(12)
    assert rd.number('<H') == 2
    tax = dict(base=rd.number('<i'), percent=rd.number('<i'))
    assert rd.number('<H') == 1
    limits['equipment_price'] = rd.number('<i')
    assert rd.number('<H') == 1
    limits['daily'] = rd.number('<i')
    bid, bid_source = prices()
    with TABLEBIN.open('rb') as stream:
        encoded = frame(stream, BID_OFFSET)
    name = b'BidAuctionItemTable'
    plain = AES.new(bytes.fromhex('ff1225f177f19236f266af72abf355bf'),AES.MODE_CBC,
                    iv=(b'343831940'+name)[:16]).decrypt(encoded[1+len(name)+384:])
    bid_reader = Reader(plain[:-plain[-1]])
    assert bid_reader.qname() == bid_reader.qname() == name.decode()
    assert bid_reader.number('<H') == 1
    for _ in range(bid_reader.number('<I')):
        size,tid,currency,start,family_start,maximum,hours,abort,return_item,top,prebuy,upper,num,jump = struct.unpack('<Hiiiiii?ii?ii?',bid_reader.take(45))
        assert size == 13 and currency == 0
        bid[tid].update(start_price=start,max_price=maximum,return_item=return_item,abort_return=abort)
    fields = json.loads((ROOT / 'static/equipment/timed_weapon_resources_20261112/item233_candidate_fields.json').read_bytes())
    item_raw = (ROOT / 'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin').read_bytes()
    items = Reader(item_raw)
    assert items.qname() == items.qname() == 'ItemTable'
    assert items.number('<H') == 1
    entries = {}
    for _ in range(items.number('<I')):
        offset = items.pos
        assert items.number('<H') == len(fields)
        row = {}
        for field in fields:
            name, kind = field['name'], field['kind']
            if name in ('ExpireCronArray', 'ExpireCron2Array'):
                row[name] = [items.field('qstring') for _ in range(items.number('<I'))]
            elif kind == 'f32':
                row[name] = items.number('<f')
            elif kind == 'fvector':
                row[name] = [items.number('<f') for _ in range(items.number('<I'))]
            else:
                row[name] = items.field(kind)
        if row['bSellAuction'] or row['dwStringID'] in bid:
            entries[row['dwStringID']] = dict(name=row['szName'], category=row['enumAuctionType'],
                quality=row['enumQuality'], level=row['nLimitLVMin'], genders=row['enumSexDemandArray'],
                binding=row['enumBinding'], trade_bound=row['bTradeBound'],
                silver=row['bSellAuction'], sell_times=row['nAuctionSellTimes'], offset=offset)
    equipment_raw = (ROOT / 'static/equipment/catalog.json').read_bytes()
    equipment = json.loads(equipment_raw)
    offsets = {f['name']:f['offset'] for f in json.loads((ROOT / 'static/mall/fashion_resources/item_fields.json').read_bytes())}
    for tid, item in equipment['items'].items():
        raw_item = bytes.fromhex(item['raw_hex'])
        if not raw_item[offsets['bSellAuction']]:
            continue
        assert int(tid) not in entries
        entries[int(tid)] = dict(name=item['name'],category=struct.unpack_from('<i',raw_item,offsets['enumAuctionType'])[0],
            quality=struct.unpack_from('<i',raw_item,offsets['enumQuality'])[0], level=item['level_min'],genders=item['sex_demand'],
            binding=item['binding'],trade_bound=bool(item['trade_bound']),silver=True,
            sell_times=struct.unpack_from('<i',raw_item,offsets['nAuctionSellTimes'])[0],address=item['address'])
    result = dict(source=dict(cfg_offset=CFG_OFFSET, cfg_sha256=hashlib.sha256(raw).hexdigest(),
                    item_sha256=hashlib.sha256(item_raw).hexdigest(), equipment_sha256=hashlib.sha256(equipment_raw).hexdigest(), bid=bid_source),
                  limits=limits, storage=storage, tax=tax, delay=delay, mail=mail, items=entries, bids=bid)
    output = ROOT / 'static/social/auction_rules_20261204.json'
    output.write_text(json.dumps(result, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf8')
    print(dict(items=len(entries), limits=limits, storage=storage, tax=tax, output=str(output)))


if __name__ == '__main__':
    extract()
