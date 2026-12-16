"""复核原价格表头的排序值及原生发包链，不启动客户端。"""
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inspect_gfx_abc import abc
from dis_gfx_abc import dis
import current_listen_static as client


ROOT = Path(__file__).resolve().parents[4]
ARCHIVE = ROOT / 'SFC/UI.sfc'
OUTPUT = Path(__file__).with_name('villa_browse_sort_contract_20261128.json')


if __name__ == '__main__':
    with ARCHIVE.open('rb') as stream:
        stream.seek(683918393)
        packed = stream.read(55029)
    assert sha256(packed).hexdigest() == 'c01e5f26488a42a0dab65589a0434dcdda5d41b18388146e51b86bc702e46734'
    raw = zstd.decompress(packed)
    assert sha256(raw).hexdigest() == '26cc792971e12f8959b8206a460c39061747b21c37b525ab431a2cf16fb53eaf'
    source = raw[18600:18600+124754]
    assert sha256(source).hexdigest() == 'cbee0c530d4ec13ae4bc42bc838beb4c04baf36d3fb24df3a6da58b31b1917d4'
    decoded = abc(source)
    methods = []
    for mid in (96, 122, 123, 127, 128):
        body = next(row for row in decoded['bodies'] if row['method'] == mid)
        methods.append(dict(method=mid, names=decoded['methods'][mid]['traits'],
            gfx_offset=18600+body['offset'], bytes=body['length'],
            sha256=sha256(bytes.fromhex(body['code'])).hexdigest(),
            code_hex=body['code'], instructions=dis(decoded, mid).splitlines()))
    start, end = 0x36A6540, 0x36A67E4
    native = client.rd(start, end-start)
    report = dict(schema='villa-browse-sort-contract-20261128-v1',
        scope='Exact shipped UI member and saved historical native instructions; no client execution.',
        ui=dict(archive=str(ARCHIVE), member='Data/UI/HomeAuction.swf', offset=683918393,
            compressed_bytes=len(packed), compressed_sha256=sha256(packed).hexdigest(),
            decoded_bytes=len(raw), decoded_sha256=sha256(raw).hexdigest(),
            abc_offset=18600, abc_bytes=len(source), abc_sha256=sha256(source).hexdigest()),
        conclusion=dict(modes=[0, 1, 2], reset=0, click_sequence=[1, 2, 1],
            header_index=5, header_key='HOME_LAND_AUCTION_LIST_HEADER_PRICE',
            sort_key='price', wire_offset=31, wire_type='u8',
            forwarding='UI ReqFilterData passes int(sort); native reads arg7 as an integer into ebx and stores bl unchanged at body+31.',
            unresolved='Original server mapping of 1/2 to ascending/descending and tie-breaking.',
            local_policy='0 keeps directory order; 1 ascending price; 2 descending price. Equal prices retain directory order. Sort before 13-row paging.'),
        methods=methods, native=dict(dump=str(client.DUMP_PATH), map=str(client.MAP_PATH),
            source_identity='Historical capture; not verified as the current running executable.',
            range_va=[hex(start), hex(end)], sha256=sha256(native).hexdigest(),
            instructions=[dict(va=hex(row.address), hex=row.bytes.hex(), asm=row.mnemonic+' '+row.op_str)
                for row in client.MD.disasm(native, start)]))
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(report['conclusion'], ensure_ascii=False, indent=2))
