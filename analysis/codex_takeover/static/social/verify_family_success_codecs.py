"""用历史客户端指令的有界解释器核对成功回包，不执行原生代码。"""
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'static/mall'), str(ROOT / 'static/longzhu')]
import family_protocol as protocol
from emulate_empty_actor import CPU, OUTPUT, m
from select_codec import select


family = dict(
    id=123456789, name='测试帮派', leader=281475032260659, alliance=5,
    logo=3, word='刀', created_at=1794800000, level=1, exp=123,
    money=4567, jade=75, health=89, member_max=150,
    members=[dict(id=281475032260659, name='测试角色', level=150, school=5,
                  sex=0, joined_at=1794800000, duty=1, online=True)],
)
packets = {
    'create': protocol.build_create_success(family),
    'leave': protocol.build_leave_result(family),
    'leave_no_family': protocol.build_leave_result(None, protocol.LOCAL_REJECT),
    'list': protocol.build_family_list([family], 1, 0),
    'list_empty_page': protocol.build_family_list([family], 2, 0),
    'search': protocol.build_family_search(family, 0),
    'fuzzy': protocol.build_family_fuzzy([family], 0),
    'members': protocol.build_family_members(family),
    'simple': protocol.build_family_simple(family),
    'info': protocol.build_family_info(family),
    'feitian_set_open': protocol.build_feitian_result(True),
    'feitian_set_rejected': protocol.build_feitian_result(True, protocol.LOCAL_REJECT),
    'feitian_open_notify': protocol.build_feitian_state(True, notify=True),
    'feitian_pause_notify': protocol.build_feitian_state(False, notify=True),
}
for mid in protocol.FOLLOWUP_REQUEST_IDS:
    if mid == protocol.XIULUOCHENG_REQ:
        packets['followup_' + hex(mid)] = protocol.build_feitian_state(True)
        packets['followup_no_family_' + hex(mid)] = protocol.build_feitian_state(False)
    else:
        packets['followup_' + hex(mid)] = protocol.build_family_followup(mid, family, family['leader'])
        packets['followup_no_family_' + hex(mid)] = protocol.build_family_followup(mid, None, family['leader'])
    request_wire = (struct.pack('>Q', family['id']) if mid in (protocol.ELITES_REQ, protocol.CHANCELLOR_REQ)
                    else bytes(4) if mid in (protocol.ACTIVITY_REQ, protocol.QUEST_INFO_REQ) else bytes(1))
    request = struct.pack('>IIIIQI', 28 + len(request_wire), mid, 0, 0, family['leader'], mid) + request_wire
    decoded = protocol.decode_request(mid, request, family['leader'])
    assert decoded == ({'family': family['id']} if len(request_wire) == 8 else {'reserved': 0})
    for malformed in (request[:-1], struct.pack('>I', len(request) + 1) + request[4:] + b'\0'):
        try:
            protocol.decode_request(mid, malformed, family['leader'])
        except ValueError:
            pass
        else:
            raise AssertionError(('followup request trailing/truncated bytes accepted', mid))
results = {}
for name, packet in packets.items():
    mid = struct.unpack_from('>I', packet, 4)[0]
    decoder = select(mid, 0x39fe5c0)[1]
    body = packet[12:]
    cpu = CPU(bytearray(body))
    returned, consumed = cpu.run(decoder)
    assert (returned, consumed) == (0, len(body)), (name, returned, consumed, len(body))
    if mid == protocol.INFO_NFY:
        # 原decoder输出布局：成员列表+2de，第一成员+2e2，职务+e。
        assert cpu.read(OUTPUT, 8) == family['id']
        assert cpu.read(OUTPUT + 8, 4) == family['level']
        assert cpu.read(OUTPUT + 0x65, 8) == family['money']
        assert cpu.read(OUTPUT + 0x71, 4) == family['created_at']
        assert cpu.read(OUTPUT + 0x2d6, 8) == family['leader']
        assert cpu.read(OUTPUT + 0x20260, 4) == family['jade']
        assert cpu.read(OUTPUT + 0x20297, 1) == family['alliance']
        assert cpu.read(OUTPUT + 0x2de, 4) == 1
        assert cpu.read(OUTPUT + 0x2e2, 8) == family['leader']
        assert cpu.read(OUTPUT + 0x2e2 + 14, 1) == 1
        assert cpu.read(OUTPUT + 0x2e2 + 27, 1) == 1
        assert cpu.read(OUTPUT + 0x2e2 + 710, 4) == family['created_at']
        assert cpu.bytes(OUTPUT + 0x10, 7).split(b'\0')[0] == family['word'].encode()
        assert cpu.bytes(OUTPUT + 0x21, 32).split(b'\0')[0] == family['name'].encode()
    results[name] = dict(mid=hex(mid), decoder=hex(decoder), returned=returned,
                         consumed=consumed, length=len(body), steps=cpu.steps)

report = dict(
    method='Offline bounded instruction interpreter; no live native execution',
    source_dump_sha256=hashlib.sha256(m.DUMP).hexdigest(),
    results=results,
)
Path(__file__).with_name('family_success_codec_validation.json').write_text(
    json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
print('Family success codecs:', len(results), 'passed; full snapshot identity and leader fields verified')
