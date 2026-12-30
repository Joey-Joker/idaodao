"""Build a bounded native 0xdad/type6 movement-speed initialization probe.

Only creates candidate/report files. It does not install or run the game.
"""
from pathlib import Path
import hashlib
import json
import struct
from build_create_role_probe import Reader, records_from_file, grouping

HERE = Path(__file__).resolve().parent


def main():
    source = HERE / 'keyboard_candidate.dat'
    records = records_from_file(source)
    assert [m for m,d,_ in records if d == 0] == [0x2ef,0x303,0x32b,0x3fd,0x515,0x349]
    assert records[-1][0:2] == (0x320,1)
    profile = json.loads((HERE/'static/attr_career2_level1.json').read_text(encoding='utf-8'))
    speed = int(profile['attr_speed_walk'])
    assert speed == 500
    # Existing scene candidate's explicit local actor ID, checked against enter request.
    enter = records[4][2]
    assert struct.unpack_from('>I',enter,4)[0] == 0x320
    actor = 55550001
    assert struct.pack('>Q',actor) in enter
    fields = dict(ullRid=actor,bNum=1,bApp=0,bType=6,iBase_speed=speed,
                  iSpeed=speed,iBattle_speed=speed,iBack_speed=0,
                  wAcceleration=0,wAcceleration_down=0)
    body = struct.pack('>QBBBiiiiHH',actor,1,0,6,speed,speed,speed,0,0,0)
    response = struct.pack('>III',12+len(body),0xdad,0xdad)+body
    r = Reader(response)
    assert r.number('I') == len(response) == 43
    assert r.number('I') == r.number('I') == 0xdad
    actual = {k:r.number(fmt) for k,fmt in zip(fields,('Q','B','B','B','i','i','i','i','H','H'))}
    assert actual == fields
    assert 0 <= actual['bNum'] <= 16
    r.end()
    records = records[:-1]+[(0xdad,0,response),records[-1]]
    groups = grouping(records+[(0,0,b'')])
    assert [m for m,_,_ in groups[0x320][0]] == [0x32b,0x3fd,0x515,0x349,0xdad]
    assert groups[0x320][1] == [(0,0,b'')]
    encoded = b''.join(struct.pack('<hiB',m,len(b),d)+b for m,d,b in records)
    out = HERE/'speed_candidate.dat'
    out.write_bytes(encoded)
    assert records_from_file(out) == records
    manifest = dict(candidate_sha256=hashlib.sha256(encoded).hexdigest(),candidate_bytes=len(encoded),
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),fields=fields,
        response_inner_bytes=len(response),response_wire_bytes=len(response)+4,response_inner_hex=response.hex(),
        evidence=dict(registration='1d53acf/1d53ad6: opcode0xdad ->1d17d20',
            group='3c32070; case3c33e9a ->3af2960; scene group has no login trailer',
            body='3af2960: BEu64 ullRid,u8 bNum<=16,u8 bApp; count records of u8 selector+union',
            variant='3af1ce0 table3af1f9c: selector6 ->3af1d93 ->3aed310',
            speed_record='3aed310/3aed4a0: four BEi32 base/speed/battle/back and two BEu16 accelerations',
            consumer='1d17f50 table1d19028 selector6 ->1d1828f; normal path1d18327 calls visual vtable+308',
            setter='ManPlayer vtable54aee18+308 points1a1ad20; writes encryptedfloat+C64',
            resource='static/attr_career2_level1.json AC_BADAO level1 attr_speed_walk=500'),
        assumptions=['iSpeed and iBattle_speed use unmodified resource base500 for this isolated probe; no real server capture available',
                     'iBack_speed=0 and accelerations=0 explicitly untested; ordinary walking branch ignores back and passes zero acceleration',
                     'bApp=0; type6 path does not read bApp',
                     'Requires existing actor; runtime must confirm handler, speed setter, and actual coordinate displacement'],
        checks=['43-byte full decoder consumption','field roundtrip and native count bound',
                'all replay records roundtrip','postscene order and isolated EOF phantom'])
    (HERE/'speed_candidate.manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(manifest,ensure_ascii=False))


if __name__ == '__main__':
    main()
