"""Replace inapplicable DAD state update with native DA3/player speed state11.

Only writes standalone candidate/manifest files; never installs or runs client.
"""
from pathlib import Path
import hashlib
import json
import struct
from build_create_role_probe import Reader, records_from_file, grouping
from build_scene_probe import decode_scene

HERE = Path(__file__).resolve().parent


def main():
    source = HERE/'typed_rid_candidate.dat'
    records = records_from_file(source)
    assert [(m,d) for m,d,_ in records] == [(0x2e4,1),(0x2ef,0),(0x2f8,1),(0x303,0),
        (0x320,1),(0x32b,0),(0x3fd,0),(0x515,0),(0x349,0),(0xdad,0),(0x320,1)]
    scene = decode_scene(records[6][2])
    actor = scene['actor']
    assert actor == 0x10000034fa031
    assert struct.unpack_from('>Q',records[9][2],12)[0] == actor
    profile = json.loads((HERE/'static/attr_career2_level1.json').read_text(encoding='utf-8'))
    speed = int(profile['attr_speed_walk'])
    fields = dict(ullRid=actor,bNum=1,bApp=0,bType=11,wWalk_speed=speed,
                  wBack_walk_speed=0,wAcceleration=0,wAcceleration_down=0,bSync_type=0)
    body = struct.pack('>QBBBHHHHB',*fields.values())
    response = struct.pack('>III',12+len(body),0xda3,0xda3)+body
    r = Reader(response)
    assert r.number('I') == len(response) == 32
    assert r.number('I') == r.number('I') == 0xda3
    actual = {k:r.number(fmt) for k,fmt in zip(fields,('Q','B','B','B','H','H','H','H','B'))}
    assert actual == fields and 0 <= actual['bNum'] <= 16
    r.end()
    result = records[:9]+[(0xda3,0,response)]+records[10:]
    assert all(result[i] == records[i] for i in range(len(records)) if i != 9)
    groups = grouping(result+[(0,0,b'')])
    assert [m for m,_,_ in groups[0x320][0]] == [0x32b,0x3fd,0x515,0x349,0xda3]
    assert groups[0x320][1] == [(0,0,b'')]
    encoded = b''.join(struct.pack('<hiB',m,len(b),d)+b for m,d,b in result)
    out = HERE/'player_speed_candidate.dat'
    out.write_bytes(encoded)
    assert records_from_file(out) == result
    manifest = dict(candidate_sha256=hashlib.sha256(encoded).hexdigest(),candidate_bytes=len(encoded),
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),fields=fields,
        response_inner_bytes=32,response_wire_bytes=36,response_inner_hex=response.hex(),
        replacement='Only record9 DAD replaced withDA3; all preceding and boundary bytes unchanged',
        evidence=dict(registration='1d53aa7/1d53aae: opcodeDA3 ->1d15dd0',
            group='3c33e16 calls3ade570; scene envelope no login trailer',
            base_codec='3ade570 readsBEu64 RID,u8 count<=16,u8 app,then selector+union records',
            union='3adcbf0 table3add33c index10 ->3adcda8 ->3ac2d10 for selector11',
            speed_codec='3ac2d10 fourBEu16 plusu8;3ac2e00 debug names confirm walk/back/acceleration/down/sync_type',
            handler='1d15e0f needs category1;1d15e6b visual lookup265d780; no category4 prerequisite',
            case='1d17b58 index10 ->1d1747f; walk into xmm1/xmm2,back into xmm3,vtable+308 at1d174c5',
            setter='1a1ad20; normal write1a1af85 sets encryptedfloatC64; does not branch on sync_type before write',
            runtime_gap='015252 read-only lookup found category1 existing and category4 null, explaining prior DAD early return'),
        assumptions=['wWalk_speed500 from actual career2level1 resource',
                     'back speed, accelerations, sync_type0 are explicit minimal ordinary-W probe values; full movement profile not recovered',
                     'No synthetic NPC/category4 object is created; player route used',
                     'Timing unchanged; runtime must confirm handler/setter and persistent coordinate change'],
        checks=['complete32-byte decoder roundtrip','native record-count bound','RID equals decoded3fd',
                'exactlyone replay record changed','all saved records roundtrip','EOF phantom stillisolated'])
    (HERE/'player_speed_candidate.manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(manifest,ensure_ascii=False))


if __name__ == '__main__':
    main()
