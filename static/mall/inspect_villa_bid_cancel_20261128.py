"""保留原退出竞拍按钮、确认回调和费用表，不运行客户端。"""
from hashlib import sha256
import json
from pathlib import Path
import struct

from inspect_villa_union_20261128 import ROOT, panel, window
from emulate_empty_actor import CPU, STREAM


if __name__ == '__main__':
    source = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
    with source.open('rb') as stream:
        stream.seek(460854136)
        table = stream.read(2959)
        stream.seek(13410000)
        descriptions = stream.read(55000)
    assert sha256(table).hexdigest() == 'dac1678ff919c6da159634dcf81bd8519e5e1ea3f8716e5372369b9f40041313'
    rules = []
    for key in (b'HOME_LAND_AUCTION_DESC', b'HOME_LAND_COWORK_DETAIL',
                b'VILLA_AUCTION_QUIT_COMFIRM', b'VILLA_AUCTION_QUIT_BTN_TIPS'):
        at = descriptions.index(key)
        raw = descriptions[at:descriptions.index(b'\x02\x00', at)]
        rules.append(dict(key=key.decode(), offset=13410000+at, bytes=len(raw),
            sha256=sha256(raw).hexdigest(), hex=raw.hex(), decoded=raw.decode('utf8', 'replace')))
    samples = []
    for mid, body in ((0x72FA, struct.pack('>Q', 8286623314361712641)),
                      (0x72FB, struct.pack('>Qi', 8286623314361712641, 0))):
        cpu = CPU(body)
        cpu.reg.update(rdx=mid, r8=STREAM, r9=1)
        status, consumed = cpu.run(0x3bac610)
        assert (status, consumed) == (0, len(body))
        samples.append(dict(mid=hex(mid), body=body.hex(), status=status, consumed=consumed, calls=cpu.calls))
    report = dict(schema='villa-bid-cancel-contract-20261128-v1',
        scope='Original UI/table and saved historical native capture; native bytes not established as current runtime bytes.',
        observed=['The original rule text allows pre-union members to withdraw their highest bid, subject to a price-dependent fee.',
            'HomeLandDetail.onOfferBtnClick calls QuitBid(uid) only for highest_price and IsCowork.',
            'Native QuitBid builds VILLA_AUCTION_QUIT_COMFIRM with price/rate/fee. Its functor at5793da0 points to37020b0, which sends72FA with8 bytes of captured land RID.',
            'Original decoder consumes8 bytes for72FA and12 bytes for72FB.',
            'VillaBidTable contains seven fee bands20/25/30/35/40/45/50 and iCancelBidResellRate=80.'],
        local_policy=['Withdrawn escrow minus the percentage fee is sent by the existing atomic refund ledger. Percentage fractions below one copper round down.',
            'Interpret iCancelBidResellRate as the withdrawn price times80 percent, rounded down, used as the next displayed base price within the same auction round; the standard minimum increment is then applied. Exact original resell pricing remains unverified.',
            'Preserve the round start and its extended deadline, and the pre-union district/round anchor. Cancelled extensions also delay district and first-release rebate closure.',
            'Repeated cancellation while no newer bid exists does not create another refund.'],
        source=dict(path=str(source), table_offset=460854136, table_bytes=len(table),
            table_sha256=sha256(table).hexdigest(), table=table.decode('utf8'), descriptions=rules),
        panels=[panel('Data/UI/HomeAuction.swf', 683918389, (53,))],
        native=[window(va, size) for va, size in ((0x36A73EF, 0x36), (0x36ACE80, 0x280),
            (0x36AD11F, 0x42), (0x36ADA14, 0x31), (0x37020B0, 0x2E), (0x38F6BB0, 0x74))],
        decoder_samples=samples)
    out = Path(__file__).with_name('villa_bid_cancel_contract_20261128.json')
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(out)
