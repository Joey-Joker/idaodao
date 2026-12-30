"""Build one evidence-based empty-role login replay candidate; never install/run it.

Static reference: codex_takeover/static/protocol/login_response_codec.txt,
login_registration.txt, login_state_handler.txt, additional_receivers.txt.
This checks a Python transcription of the bounded zero-actor decode path,
not execution of the game's native decoder or proof of successful login.
"""
from pathlib import Path
import argparse
import hashlib
import json
import struct
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DEFAULT_TRACE = HERE / 'runs/20261028_233604_dx12_none.jsonl'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def get_request(trace):
    for line_number, line in enumerate(trace.read_text(encoding='utf-8').splitlines(), 1):
        item = json.loads(line)
        p = item.get('message', {}).get('payload', {})
        if p.get('kind') != 'send' or p.get('peer_port') != 5002:
            continue
        wire = bytes.fromhex(p['hex'])
        if len(wire) < 36 or struct.unpack_from('>I', wire, 8)[0] != 0x2e4:
            continue
        request = wire[4:]
        assert struct.unpack_from('<I', wire)[0] == len(request)
        assert struct.unpack_from('>I', request)[0] == len(request)
        assert struct.unpack_from('>I', request, 24)[0] == 0x2e4
        uid = struct.unpack_from('>I', request, 28)[0]
        client_version = struct.unpack_from('>I', request, 32)[0]
        return request, uid, client_version, line_number
    raise ValueError('No complete captured first-login request found')


def validate_response(packet, expected_uid):
    if len(packet) != 50:
        raise ValueError('Expected exactly 50 bytes for the zero-actor response')
    size, msgid, selector = struct.unpack_from('>III', packet)
    if (size, msgid, selector) != (len(packet), 0x2ef, 0x2ef):
        raise ValueError('Invalid short inbound header or union selector')
    fields = struct.unpack_from('>iiiiiBiiB', packet, 12)
    ret, uid, count, svrtime, flag, extra, prereg, launch, whitelist = fields
    if ret != 0 or uid != expected_uid or count != 0:
        raise ValueError('This bounded probe supports only success with zero actors')
    tail_uid, connect_id = struct.unpack_from('>Ii', packet, 42)
    return dict(iRet=ret, iUser_id=uid, iActor_count=count, iSvrtime=svrtime,
                iFlag=flag, bExtra_active_role_num=extra,
                iPre_register_on=prereg, iSvr_launch_time=launch,
                bHaobangzhu_whitelist=whitelist, dwUid=tail_uid,
                iConnect_id=connect_id)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--trace', type=Path, default=DEFAULT_TRACE)
    ap.add_argument('--server-time', type=int, default=None)
    args = ap.parse_args()
    request, uid, client_version, line = get_request(args.trace)
    dump_path = ROOT / 'analysis/protect/out/client_text_nr2.bin'
    dump = dump_path.read_bytes()
    def rd(va, size):
        return dump[va - 0x401000:va - 0x401000 + size]
    # Confirm the historical code's selector-table mapping and decoder call.
    idx = rd(0x3969f78 + 0x2ef - 0x2c6, 1)[0]
    target = 0x400000 + struct.unpack('<I', rd(0x3969ef8 + 4 * idx, 4))[0]
    assert target == 0x3969aaf
    block = rd(target, 27)
    call_at = block.index(b'\xe8')
    callee = target + call_at + 5 + struct.unpack_from('<i', block, call_at + 1)[0]
    assert callee == 0x3964660
    # Version supplied by native receive decoder; not an on-wire version field.
    assert rd(0x38e2ae3, 6) == bytes.fromhex('41b958030000')
    now = int(time.time()) if args.server_time is None else args.server_time
    body = struct.pack('>iiiiiBiiB', 0, uid, 0, now, 0, 0, 0, 0, 0)
    assert len(body) == 30
    # Client receive loop uses an 8-byte inbound header, unlike 24-byte outgoing.
    # Its decoder then consumes selector, body, dwUid, iConnect_id.
    response = struct.pack('>III', 50, 0x2ef, 0x2ef) + body + bytes(8)
    fields = validate_response(response, uid)
    rejected = 0
    for bad in (response[:-1], response + b'\0',
                response[:20] + struct.pack('>i', -1) + response[24:],
                response[:20] + struct.pack('>i', 11) + response[24:]):
        try:
            validate_response(bad, uid)
        except ValueError:
            rejected += 1
    assert rejected == 4
    # SavedPacket stores inner packets. Its playback transport prepends LE length.
    candidate = (struct.pack('<hiB', 0x2e4, len(request), 1) + request +
                 struct.pack('<hiB', 0x2ef, len(response), 0) + response)
    offset = 0
    roundtrip = []
    while offset < len(candidate):
        msgid, length, direction = struct.unpack_from('<hiB', candidate, offset)
        offset += 7
        payload = candidate[offset:offset + length]
        assert len(payload) == length
        roundtrip.append((msgid, direction, payload))
        offset += length
    assert offset == len(candidate)
    assert roundtrip == [(0x2e4, 1, request), (0x2ef, 0, response)]
    output = HERE / 'empty_login_candidate.dat'
    output.write_bytes(candidate)
    manifest = {
        'scope': 'Single synthetic empty-role login probe; not a playable server',
        'installed': False,
        'source_trace': str(args.trace.resolve()), 'source_trace_line': line,
        'source_trace_sha256': digest(args.trace.read_bytes()),
        'historical_code_dump_sha256': digest(dump),
        'request_inner_length': len(request), 'request_sha256': digest(request),
        'request_uid': uid, 'request_client_version': client_version,
        'native_decode_version': '0x358', 'response_fields': fields,
        'response_inner_length': len(response), 'response_inner_hex': response.hex(),
        'response_wire_hex': (struct.pack('<I', len(response)) + response).hex(),
        'candidate_path': str(output), 'candidate_length': len(candidate),
        'candidate_sha256': digest(candidate),
        'sources': {
            'request_uid': 'Current trace inner+28; request selector inner+24; codec 0x39636c0',
            'response_id': '0x3969a10 selector table: only 0x2ef maps to 0x3964660',
            'body_types': '0x3964660: three i32, actor vector(count=0), two i32, u8, two i32, u8',
            'success_path': '0x1d531e7 registers 0x1d46360; 0x1d457a0 tests ret==0 and accepts count==0, publishes EventLoginDataChanged',
            'inbound_header': '0x38e2a45..0x38e2af5 consumes 8 bytes before union decode; 0x1d4ef90 uses same short header',
            'group_tail': '0x396b200 reads selector, body, BE u32 dwUid then BE i32 iConnect_id',
            'raw_transport': '0x3d366a0 prepends LE u32 inner length',
            'replay_format': '0x38df890/0x38dfe30: LE int16 msgId,int32 length,u8 direction,payload',
        },
        'assumptions': [
            'Synthetic return=0 and count=0 exercise a statically present success path.',
            'Server time is current Unix seconds; other optional policy/time flags are zero defaults, not captured server values.',
            'dwUid/iConnect_id tail are zero, matching captured request tail; no real server sample establishes their response values.',
            'Historical dump has not been byte-compared against live memory in this script.',
            'Validation transcribes static decode fields; no native decoder or game execution was performed.',
        ],
        'checks': ['captured outer and inner lengths match', 'selector and uid parsed at evidenced offsets',
                   'response selector dispatch and native version instructions match dump',
                   '30-byte body and 50-byte inner response exact', 'response fields round trip',
                   'four malformed candidates rejected', 'both SavedPacket records round trip'],
    }
    (HERE / 'empty_login_candidate.manifest.json').write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: manifest[k] for k in ('candidate_path', 'candidate_length',
          'candidate_sha256', 'request_uid', 'response_inner_length', 'checks')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
