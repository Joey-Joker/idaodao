"""Build (never install) a bounded login/create-character replay experiment.

0x2f8 -> 0x303 is established by the generated union decoder and handler.
User/name/model/career are copied from one COMPLETE captured request.
Server-side identity/spawn/progression values are explicit experimental inputs.
Decoder validation here is a Python transcription of the static codecs.
"""
from pathlib import Path
import argparse
import hashlib
import json
import struct
import time

# 当前角色协议明确没有帮派/盟会身份；真实系统接入时统一调整此来源与reader契约。
OFFLINE_FAMILY_RID = 0
OFFLINE_ALLIANCE_ID = 0

HERE = Path(__file__).resolve().parent


def sha(b):
    return hashlib.sha256(b).hexdigest()


class Reader:
    def __init__(self, data):
        self.data, self.pos = data, 0

    def take(self, n):
        if n < 0 or self.pos + n > len(self.data):
            raise ValueError('truncated/invalid field at %d length %d' % (self.pos, n))
        out = self.data[self.pos:self.pos+n]
        self.pos += n
        return out

    def number(self, fmt):
        return struct.unpack('>' + fmt, self.take(struct.calcsize('>' + fmt)))[0]

    def string(self):
        n = self.number('I')
        if not 1 <= n <= 32:
            raise ValueError('string length outside native 1..32 bound')
        data = self.take(n)
        if data[-1:] != b'\0' or b'\0' in data[:-1]:
            raise ValueError('native requires one final terminator and exact strlen+1')
        return data[:-1]

    def model(self):
        start = self.pos
        # 0x3931930: base 0x39300d0 (48 bytes), shape 0x3930a00.
        # Shape has 88-byte prefix, i32 count <=30, 40-byte items,124-byte suffix.
        self.take(48 + 88)
        count = self.number('i')
        if not 0 <= count <= 30:
            raise ValueError('model item count outside native 0..30 bound')
        self.take(count * 40 + 124)
        return self.data[start:self.pos], count

    def end(self):
        if self.pos != len(self.data):
            raise ValueError('unconsumed bytes: %d' % (len(self.data) - self.pos))


def cs(data):
    assert b'\0' not in data and len(data) <= 31
    return struct.pack('>I', len(data) + 1) + data + b'\0'


def records_from_file(path):
    data = path.read_bytes()
    pos, records = 0, []
    while pos < len(data):
        if pos + 7 > len(data):
            raise ValueError('truncated replay record header')
        mid, n, direction = struct.unpack_from('<hiB', data, pos)
        pos += 7
        if n < 0 or pos+n > len(data) or direction not in (0, 1):
            raise ValueError('invalid replay record')
        records.append((mid, direction, data[pos:pos+n]))
        pos += n
    return records


def read_capture(path):
    for line_number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        p = json.loads(line).get('message', {}).get('payload', {})
        if p.get('kind') != 'send' or p.get('peer_port') != 5002:
            continue
        wire = bytes.fromhex(p.get('hex', ''))
        if len(wire) < 12 or struct.unpack_from('>I', wire, 8)[0] != 0x2f8:
            continue
        if p['length'] != len(wire) or struct.unpack_from('<I', wire)[0] != len(wire)-4:
            raise ValueError('create request is truncated; use a complete 4096-cap capture')
        inner = wire[4:]
        if struct.unpack_from('>I', inner)[0] != len(inner):
            raise ValueError('captured inner length mismatch')
        r = Reader(inner[24:])
        if r.number('I') != 0x2f8:
            raise ValueError('wrong create selector')
        uid, name = r.number('I'), r.string()
        model, count = r.model()
        equipment, career = r.number('i'), r.number('i')
        tail = r.take(8)
        r.end()
        rebuilt = (inner[:24] + struct.pack('>II', 0x2f8, uid) + cs(name) + model +
                   struct.pack('>ii', equipment, career) + tail)
        assert rebuilt == inner
        return inner, dict(uid=uid, name=name, model=model, model_count=count,
                           equipment=equipment, career=career, tail=tail, line=line_number)
    raise ValueError('no captured create request')


def encode_info(c, args):
    fields = []
    def add(label, value):
        fields.append((label, value))
    add('ullActor_id', struct.pack('>Q', args.actor_id))
    add('iExpire_time', bytes(4))
    add('szName', cs(c['name']))
    add('iNewbie_flag', struct.pack('>i', args.newbie_flag))
    add('stActor_full_model', c['model'])
    add('iCareer/iLevel/iMap_id/iMap_x/iMap_y', struct.pack('>iiiii',
        c['career'], args.level, args.map_id, args.map_x, args.map_y))
    add('bAlive', b'\x01')
    # 0x392fad0:44 u32;0x392edc0:two u8 counts;0x392f660:u32 count;
    # 0x392f840:u32 count. All variable arrays empty.
    add('stAvator', bytes(44*4 + 2 + 4 + 4))
    add('ulLastlogin/ullFamily_rid/block_start/block_end/delete_protect', struct.pack('>IQiii', 0, OFFLINE_FAMILY_RID, 0, 0, 0))
    add('bValid_sec_pass', b'\0')
    # 0x3932620: i32 last_change,i32 used_count,used_names,init_name,i32 prereg.
    add('stUsed_name', bytes(8) + cs(c['name']) + bytes(4))
    add('bPuppet_gender_changed', b'\0')
    add('iCreate_time', struct.pack('>i', args.create_time))
    # 0x39620b0 mandates sister model even for non-sister career. Use a
    # canonical zero-count model, copied prefix/suffix from captured main model.
    # This preserves known model scalars and avoids inventing a wire layout.
    empty_sister_model = c['model'][:136] + bytes(4) + c['model'][-124:]
    assert len(empty_sister_model) == 264
    # 0x393b8b0:51 u32+0x392f660(count0); then0x392edc0(two counts0).
    add('stCareer_exclusive_data', empty_sister_model + bytes(51*4+4+2))
    add('iPre_register_status', bytes(4))
    add('szFamily_name', cs(b''))
    add('szFamily_leader_name', cs(b''))
    add('bAlliance_id', bytes([OFFLINE_ALLIANCE_ID]))
    pos, offsets = 0, []
    for label, value in fields:
        offsets.append(dict(field=label, offset=pos, size=len(value)))
        pos += len(value)
    return b''.join(v for _, v in fields), offsets


def validate_info(data, c, args):
    r = Reader(data)
    assert r.number('Q') == args.actor_id
    assert r.number('i') == 0 and r.string() == c['name']
    assert r.number('i') == args.newbie_flag
    model, count = r.model()
    assert model == c['model'] and count == c['model_count']
    assert tuple(r.number('i') for _ in range(5)) == (
        c['career'], args.level, args.map_id, args.map_x, args.map_y)
    assert r.number('B') == 1
    # Bounded empty optional structures only, per native codec sequence.
    assert r.take(176) == bytes(176)
    assert (r.number('B'), r.number('B'), r.number('i'), r.number('i')) == (0,0,0,0)
    assert (r.number('I'), r.number('Q'), r.number('I'),r.number('I'),r.number('I')) == (0,0,0,0,0)
    assert r.number('B') == 0
    assert r.number('i') == 0 and r.number('i') == 0
    assert r.string() == c['name'] and r.number('i') == 0
    assert r.number('B') == 0 and r.number('i') == args.create_time
    _, sister_count = r.model()
    assert sister_count == 0
    assert r.take(204) == bytes(204)
    assert (r.number('i'),r.number('B'),r.number('B')) == (0,0,0)
    assert r.number('i') == 0 and r.string() == b'' and r.string() == b''
    assert r.number('B') == 0
    r.end()


def grouping(records):
    # 0x38e00ae..0x38e024b; includes optional in-memory EOF phantom supplied by caller.
    i, result = 0, {}
    while i < len(records):
        if records[i][1] == 0:
            i += 1
            continue
        while i < len(records) and records[i][1] != 0:
            i += 1
        key = records[i-1][0]
        start = i
        while i < len(records) and records[i][1] != 1:
            i += 1
        if i > start:
            result.setdefault(key, []).append(records[start:i])
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--trace', type=Path, required=True)
    ap.add_argument('--login-candidate', type=Path, default=HERE/'empty_login_candidate.dat')
    ap.add_argument('--map-id', type=int, required=True)
    ap.add_argument('--map-x', type=int, required=True)
    ap.add_argument('--map-y', type=int, required=True)
    ap.add_argument('--actor-id', type=int, required=True, help='Explicit synthetic offline actor ID')
    ap.add_argument('--level', type=int, default=1)
    ap.add_argument('--newbie-flag', type=int, default=0)
    ap.add_argument('--create-time', type=int, default=None)
    args = ap.parse_args()
    if args.actor_id <= 0 or args.level <= 0:
        raise ValueError('actor ID and level must be positive explicit experimental values')
    if args.create_time is None:
        args.create_time = int(time.time())
    request, c = read_capture(args.trace)
    login = records_from_file(args.login_candidate)
    assert len(login) == 2 and [(m,d) for m,d,_ in login] == [(0x2e4,1),(0x2ef,0)]
    assert struct.unpack_from('>I', login[0][2], 28)[0] == c['uid']
    info, offsets = encode_info(c, args)
    validate_info(info, c, args)
    for malformed in (info[:-1],info+b'\0'):
        try:
            validate_info(malformed,c,args)
        except (ValueError,AssertionError):
            pass
        else:
            raise AssertionError('malformed info unexpectedly accepted')
    body = struct.pack('>i', 0) + info
    response = struct.pack('>III', 8+4+len(body)+8, 0x303, 0x303) + body + c['tail']
    assert struct.unpack_from('>I',response)[0] == len(response)
    # EOF reader produced a phantom zero record in a real run. A complete copy
    # of the known request closes the first create reply group. The phantom then
    # belongs to a second (never used in this first-create probe) request group.
    records = login + [(0x2f8,1,request),(0x303,0,response),(0x2f8,1,request)]
    modeled = grouping(records + [(0,0,b'')])
    assert [m for m,_,_ in modeled[0x2e4][0]] == [0x2ef]
    assert [m for m,_,_ in modeled[0x2f8][0]] == [0x303]
    assert [m for m,_,_ in modeled[0x2f8][1]] == [0]
    out = HERE/'create_role_candidate.dat'
    encoded = b''.join(struct.pack('<hiB',m,len(b),d)+b for m,d,b in records)
    out.write_bytes(encoded)
    assert records_from_file(out) == records
    manifest = dict(
        scope='Synthetic first-character probe; never installed by this script',
        source_trace=str(args.trace.resolve()), source_line=c['line'],
        trace_sha256=sha(args.trace.read_bytes()), request_sha256=sha(request),
        login_candidate_sha256=sha(args.login_candidate.read_bytes()),
        candidate_sha256=sha(encoded), candidate_bytes=len(encoded),
        response_inner_bytes=len(response), actor_info_bytes=len(info), fields=offsets,
        captured=dict(uid=c['uid'],name=c['name'].decode('utf-8'),career=c['career'],
                      new_equipment=c['equipment'],model_bytes=len(c['model']),
                      model_items=c['model_count'],model_sha256=sha(c['model'])),
        experimental=dict(actor_id=args.actor_id,level=args.level,newbie_flag=args.newbie_flag,
                          map_id=args.map_id,map_x=args.map_x,map_y=args.map_y,
                          create_time=args.create_time,alive=1),
        optional_values='Empty equipment/cosmetic vectors, guild strings, history names, no block/delete timers. Sister model uses captured scalar prefix/suffix with zero customization items.',
        eof_boundary='Final full captured 0x2f8 request isolates runtime EOF phantom into second create group. Only first create is covered; retries are not a server implementation.',
        evidence=dict(union='0x3969aca -> request0x3964d20;0x3969ae5 -> response0x3965030',
                      actor_info='0x3962570',model='0x3931930,0x39300d0,0x3930a00,0x392fdd0',
                      optional='0x392fad0,0x392edc0,0x392f660,0x392f840,0x3932620,0x39620b0,0x393b8b0',
                      handler='0x1d46b20 checks ret0, appends actor and emits EVENT_TRANS_TO_SELECTCHARACTER'),
        checks=['complete captured outer/inner lengths','native string bounds/terminator',
                'model264+40N and count0..30','request consumed exactly',
                'actor-info schema round trip','truncated and surplus actor-info rejected',
                'replay records round trip','first login/create reply groups isolated from EOF phantom'],
        limitation='Static codec transcription; no native decoder execution or world entry claimed')
    (HERE/'create_role_candidate.manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:manifest[k] for k in ('candidate_sha256','candidate_bytes','response_inner_bytes','actor_info_bytes','captured','experimental')},ensure_ascii=False))


if __name__ == '__main__':
    main()
