"""保留原关注按钮、分页发包和编解码指令证据，不运行客户端。"""
import json
from pathlib import Path
import struct

from inspect_villa_union_20261128 import panel, window
from emulate_empty_actor import CPU, STREAM


if __name__ == '__main__':
    samples = []
    for mid, raw in ((0x7299, struct.pack('>i', 1)), (0x729A, struct.pack('>3i', 0, 1, 0)),
                     (0x729B, struct.pack('>Q', 8286623314361712641)),
                     (0x729C, struct.pack('>Qi', 8286623314361712641, 0)),
                     (0x729D, struct.pack('>Q', 8286623314361712641)),
                     (0x729E, struct.pack('>Qi', 8286623314361712641, 0))):
        cpu = CPU(raw)
        cpu.reg.update(rdx=mid, r8=STREAM, r9=1)
        status, consumed = cpu.run(0x3BAC610)
        assert (status, consumed) == (0, len(raw))
        samples.append(dict(mid=hex(mid), body=raw.hex(), status=status, consumed=consumed, calls=cpu.calls))
    report = dict(schema='villa-attention-contract-20261128-v1',
        scope='Shipped UI and historical native capture; no live UI or runtime observation.',
        observed=dict(query='7299 page:i32', query_reply='729A total:i32,page:i32,count:i32,auction_rows',
            add='729B land:u64', add_reply='729C land:u64,result:i32',
            remove='729D land:u64', remove_reply='729E land:u64,result:i32',
            response_array_limit=15, initial_page=1,
            ui='SetBookmark receives uid and !data.bookmark; true selects729B and false selects729D.'),
        local_policy=['Persist each actor’s ordered unique land list in the atomic villa world ledger.',
            'Return at most15 rows per page, preserving addition order. Stored attention has no extra cap beyond the128 local catalogue lands; original server total cap and ordering remain unknown.'],
        panels=[panel('Data/UI/HomeAuction.swf', 683918389, (44, 47, 52))],
        native=[window(0x36A6AF4, 0xF1), window(0x391CE10, 0x2DC), window(0x391D0F0, 0x90)],
        decoder_samples=samples)
    out = Path(__file__).with_name('villa_attention_contract_20261128.json')
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(out)
