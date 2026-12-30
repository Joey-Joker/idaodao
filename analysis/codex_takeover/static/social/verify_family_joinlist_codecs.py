"""仅校验帮派申请/审批的历史原生decoder；不接入服务、不执行原生代码。"""
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'static/mall'), str(ROOT / 'static/longzhu')]
from emulate_empty_actor import CPU, OUTPUT, STREAM, m
from select_codec import select


actor = 0x102030405060708
reason = '申请'.encode('utf8') + b'\0'
record = struct.pack('>QiiiiiI', actor, 60, 1, 1700000000, 12345, 23456, len(reason)) + reason
auto_enter_disabled = bytes(52)
cases = [
    ('get_joinlist', 0x2549, bytes(4), 0),
    ('empty_joinlist', 0x254a, bytes(8) + auto_enter_disabled, 0),
    ('one_application', 0x254a, struct.pack('>ii', 0, 1) + record + auto_enter_disabled, 0),
    ('max_joinlist', 0x254a, struct.pack('>ii', 0, 32) + record * 32 + auto_enter_disabled, 0),
    ('application_notification', 0x2525, record, 0),
    ('agree_two', 0x254d, struct.pack('>BiQQ', 1, 2, actor, actor + 1), 0),
    ('reject_one', 0x254d, struct.pack('>BiQ', 0, 1, actor), 0),
    ('empty_deal', 0x254d, struct.pack('>Bi', 0, 0), 0),
    ('max_deal', 0x254d, struct.pack('>Bi', 1, 32) + struct.pack('>Q', actor) * 32, 0),
    ('deal_success', 0x254e, bytes(4), 0),
    ('negative_deal_count', 0x254d, struct.pack('>Bi', 1, -1), -6),
    ('excess_deal_count', 0x254d, struct.pack('>Bi', 1, 33), -7),
    ('missing_auto_enter_set', 0x254a, bytes(8), -2),
]
results = {}
for name, mid, body, expected in cases:
    decoder = select(mid, 0x39fe5c0)[1]
    cpu = CPU(body)
    if decoder == 0x38e83d0:
        cpu.reg['rcx'], cpu.reg['rdx'] = STREAM, OUTPUT
    returned, consumed = cpu.run(decoder)
    assert returned == expected & 0xffffffff, (name, returned, expected)
    if expected == 0:
        assert consumed == len(body), (name, consumed, len(body))
    if name == 'one_application':
        assert cpu.read(OUTPUT + 4, 4) == 1
        assert cpu.read(OUTPUT + 8, 8) == actor
        assert [cpu.read(OUTPUT + offset, 4) for offset in (16, 20, 24, 28, 32)] == [60, 1, 1700000000, 12345, 23456]
        assert cpu.bytes(OUTPUT + 36, len(reason)) == reason
        assert cpu.bytes(OUTPUT + 0xb88, 52) == auto_enter_disabled
    results[name] = dict(mid=hex(mid), decoder=hex(decoder), returned=returned,
                         consumed=consumed, length=len(body), steps=cpu.steps)

report = dict(method='Offline bounded instruction interpreter; no live native execution',
              source_dump_sha256=hashlib.sha256(m.DUMP).hexdigest(), results=results)
Path(__file__).with_name('family_joinlist_codec_validation.json').write_text(
    json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
print('Family application codecs:', len(results), 'passed; no production routing changed')
