"""核对枭野拍卖预览、原拍品价格和道具筛选字段。"""
from compression import zstd
from hashlib import sha256
import json
import mmap
from pathlib import Path
import re
import struct

from Crypto.Cipher import AES
from static.mall.decode_common_reward_ptt_20261112 import Reader


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TABLEBIN = ROOT.parents[1] / 'SFC/TableBin.sfc'
TABLES = ROOT.parent / 'server_build/out/tablebin_decomp.bin'
COMMON_REWARDS = ROOT / 'static/mall/medal_resources/common_reward_ptt_decoded_20261112.json'
ITEMS = ROOT / 'static/mall/general_item_resources_20261112'
ITEM_FIELDS = ROOT / 'static/equipment/timed_weapon_resources_20261112/item233_candidate_fields.json'
BID_OFFSET, CFG_OFFSET = 46137780, 13752707
PRIOR_PREVIEW, FINAL_PREVIEW = 1252009732, 1791003909
PRIOR_HELP, FINAL_HELP = 1798057211, 1798059770
MOON_REWARD, OCCUPY_REWARD = 1901208, 1901209
BID_SHA = '3876fb8b6b06c8c9f3a19a2d3b32b89536a6750fd514353880bed2e2711a26a2'


def frame(stream, offset):
    stream.seek(offset)
    size, = struct.unpack('<I', stream.read(4))
    return zstd.decompress(stream.read(size))


def preview(data, offset, ids):
    closing = b'</XiaoYeBattleRewardCfgClientTable>'
    end = data.find(closing, offset, offset + 80000)
    if end < 0:
        raise ValueError('缺少枭野原拍卖预览表')
    raw = data[offset:end + len(closing)]
    entries = {}
    for match in re.finditer(rb'<m_Items id="(\d+)"[^<>]*\blevel_reward="([^"]+)"[^<>]*\blevel_stage="([^"]+)"', raw):
        index = int(match[1])
        if index in ids:
            stages = dict(zip(map(int, match[3].split(b';')), map(int, match[2].split(b';')), strict=True))
            first, later = stages[5], stages[16]
            if stages != {stage: first if stage < 16 else later for stage in range(5, 23)}:
                raise ValueError(f'枭野原等级阶段不一致 {offset}:{index}')
            entries[index] = [first, later]
    return [entries[index] for index in ids], dict(offset=offset, sha256=sha256(raw).hexdigest())


def prices():
    name = b'BidAuctionItemTable'
    prefix = bytes((len(name),)) + name
    with TABLEBIN.open('rb') as stream:
        bid = frame(stream, BID_OFFSET)
        cfg = frame(stream, CFG_OFFSET)
    if not bid.startswith(prefix) or not cfg.startswith(b'\x0fAuctionCfgTable'):
        raise ValueError('枭野拍卖原表帧不符')
    iv = (b'343831940' + name)[:16]
    raw = AES.new(bytes.fromhex('ff1225f177f19236f266af72abf355bf'), AES.MODE_CBC,
                  iv=iv).decrypt(bid[len(prefix) + 384:])
    plain = raw[:-raw[-1]]
    if sha256(plain).hexdigest() != BID_SHA:
        raise ValueError('枭野拍卖原拍品表明文改变')
    rows = Reader(plain)
    assert rows.qname() == rows.qname() == name.decode()
    assert rows.number('<H') == 1
    count = rows.number('<I')
    bid_percent, _, extra_seconds = struct.unpack_from('<iii', cfg, 1939)
    values = {}
    for i in range(count):
        offset = rows.pos
        size, tid, currency, start, family_start, _, hours, _, _, top, _, _, _, _ = struct.unpack(
            '<Hiiiiii?ii?ii?', rows.take(45))
        assert size == 13 and tid not in values
        values[tid] = dict(offset=offset, template=tid, start_price=family_start or start, top_price=top,
                           hours=hours, bid_percent=bid_percent, extra_seconds=extra_seconds, currency=currency)
    assert rows.qname() == 'GameObj' and rows.number('<H') == 2
    assert rows.field('qstring') == 'Data.Table.BidAuction.BidAuctionItemTable'
    assert rows.number('<I') == 0x400 and rows.pos == len(plain)
    return values, dict(offset=BID_OFFSET, sha256=BID_SHA, config_offset=CFG_OFFSET,
                        config_sha256=sha256(cfg).hexdigest())


def item_details(tids):
    index = json.loads((ITEMS / 'normal_item_policy_rows.json').read_bytes())
    fields = json.loads(ITEM_FIELDS.read_bytes())
    raw = (ITEMS / 'ItemTable_Retail_plain.bin').read_bytes()
    for tid in sorted(tids):
        info = index[str(tid)]
        rd = Reader(raw)
        rd.pos = info['source_offset']
        assert rd.number('<H') == len(fields)
        row = {}
        for entry in fields:
            name, kind = entry['name'], entry['kind']
            if name in ('ExpireCronArray', 'ExpireCron2Array'):
                row[name] = [rd.field('qstring') for _ in range(rd.number('<I'))]
            elif kind == 'f32':
                row[name] = rd.number('<f')
            elif kind == 'fvector':
                row[name] = [rd.number('<f') for _ in range(rd.number('<I'))]
            else:
                row[name] = rd.field(kind)
        assert rd.pos == info['source_offset'] + info['source_size'] and row['dwStringID'] == tid
        yield tid, dict(name=row['szName'], auction_category=row['enumAuctionType'], quality=row['enumQuality'],
                        level_min=row['nLimitLVMin'], gender_mask=sum(1 << (v - 1) for v in row['enumSexDemandArray']),
                        item_offset=info['source_offset'])


def main():
    with TABLES.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        prior, prior_source = preview(data, PRIOR_PREVIEW, (9, 10))
        final_boss, boss_source = preview(data, FINAL_PREVIEW, (2, 3, 4, 5, 6))
        faction, _ = preview(data, FINAL_PREVIEW, (8, 9, 10, 11, 12))
        help_sources = []
        limits = set()
        for offset in (PRIOR_HELP, FINAL_HELP):
            end = data.find(b'/>', offset, offset + 8000)
            assert end >= 0
            text = data[offset:end + 2].decode()
            limit, = re.findall(r'每个参与玩家最多拿到帮派拍卖分红总金额的(\d+)%', text)
            limits.add(int(limit))
            help_sources.append(dict(offset=offset, sha256=sha256(data[offset:end + 2]).hexdigest()))
        share_percent, = limits
    rank_lua = (ROOT / 'static/dungeons/event_chain/common_logic/Common_89324071.lua').read_bytes()
    bounds = [[int(value) for value in match.groups()] for match in re.finditer(
        rb'iRankLeft = (\d+), iRankRight = (\d+), [^\r\n]+iRewardId = (\d+)', rank_lua)]
    assert [row[2] for row in bounds] == [lo for lo, hi in faction if lo == hi]
    wanted = {MOON_REWARD, OCCUPY_REWARD} | {reward for team in (prior, final_boss, faction) for pair in team for reward in pair}
    raw = COMMON_REWARDS.read_bytes()
    packages = {}
    for record in json.loads(raw):
        reward = record['m_nId']
        if reward in wanted:
            items = list(zip(record['m_nItemIdArray'], record['m_nItemNumArray'], strict=True))
            assert items and all(tid > 0 and count > 0 for tid, count in items)
            assert len({tid for tid, _ in items}) == len(items)
            if reward == MOON_REWARD:
                assert '枭野争锋---帮派拍卖奖励---血月' in record['RemarkForArt']
            if reward == OCCUPY_REWARD:
                assert '枭野决战---首领归属---帮派拍卖奖励' in record['RemarkForArt']
            packages[reward] = dict(items=items, offset=record['_offset'])
    assert packages.keys() == wanted
    configs, bid_source = prices()
    tids = {tid for record in packages.values() for tid, _ in record['items']}
    items = {}
    for tid, detail in item_details(tids):
        config = configs[tid]
        assert config.pop('currency') == 0 and 0 < config['start_price'] <= config['top_price'] and config['hours'] > 0
        items[tid] = dict(config, **detail)
    result = dict(sources=dict(prior=prior_source, final=boss_source, help=help_sources,
                               rank_lua_sha256=sha256(rank_lua).hexdigest(),
                               auction=bid_source, reward_sha256=sha256(raw).hexdigest()), prior=prior,
                  final_boss=final_boss, final_faction=bounds, moon=MOON_REWARD, occupy=OCCUPY_REWARD, share_percent=share_percent,
                  packages=packages, items=items)
    (HERE / 'family_xiaoye_sales.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
