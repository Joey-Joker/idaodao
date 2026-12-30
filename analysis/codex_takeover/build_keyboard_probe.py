"""Append native349 empty settings to initialize client-owned default bindings.

Does not install files or invoke the game. Native codec39619e0 accepts a zero
length blob. Registered handler1d47700 invokes376c4a0, whose zero-length path
constructs local default settings and initializes the keyboard map.
"""
from pathlib import Path
import json,struct,hashlib
from build_create_role_probe import Reader,records_from_file,grouping

HERE=Path(__file__).resolve().parent


def main():
    source=HERE/'scene_attrs_candidate.dat'
    records=records_from_file(source)
    assert [(m,d) for m,d,_ in records]==[(0x2e4,1),(0x2ef,0),(0x2f8,1),(0x303,0),
        (0x320,1),(0x32b,0),(0x3fd,0),(0x515,0),(0x320,1)]
    # Preserve accepted login-group UID/connect-id trailer from32b.
    trailer=records[5][2][-8:]
    response=struct.pack('>IIIi',24,0x349,0x349,0)+trailer
    r=Reader(response)
    assert r.number('I')==len(response)==24
    assert r.number('I')==r.number('I')==0x349
    used=r.number('i')
    assert 0<=used<=4096 and used==0
    assert r.take(used)==b'' and r.take(8)==trailer
    r.end()
    records=records[:-1]+[(0x349,0,response),records[-1]]
    groups=grouping(records+[(0,0,b'')])
    assert [m for m,_,_ in groups[0x320][0]]==[0x32b,0x3fd,0x515,0x349]
    assert groups[0x320][1]==[(0,0,b'')]
    encoded=b''.join(struct.pack('<hiB',m,len(b),d)+b for m,d,b in records)
    out=HERE/'keyboard_candidate.dat'
    out.write_bytes(encoded)
    assert records_from_file(out)==records
    manifest=dict(scope='Native missing client-settings initialization; use local defaults',
        candidate_sha256=hashlib.sha256(encoded).hexdigest(),candidate_bytes=len(encoded),
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        response_inner_bytes=24,response_wire_bytes=28,response_inner_hex=response.hex(),
        fields=dict(iData_use_num=0,szData_buff='',group_trailer_hex=trailer.hex()),
        evidence=dict(registration='1d54637 handler1d47700 opcode349',
                      decoder='39619e0 validates0..4096 then reads exactlyiData_use_num bytes',
                      login_group='396b200 requires UID/connect-id8-byte trailer',
                      handler='1d47700 passes decoded+4 to376c4a0 with static6423fe0',
                      defaults='376c4fe length0 ->376c280 ->local defaults; key-map init1904000'),
        ordering='After3fd/515 in same320 response group so world and input managers exist',
        assumptions=['Uses empty user settings to request native defaults, not invented key-code records',
                     'Runtime must confirm default-vector nonempty and keyboard map populated',
                     'No assertion of playable movement before user/runtime verification'],
        checks=['24-byte full codec consumption','zero blob length within native bounds',
                'login group trailer preserved','all replay records roundtrip',
                'settings afterscene and EOF phantom isolated'])
    (HERE/'keyboard_candidate.manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(manifest,ensure_ascii=False))


if __name__=='__main__':
    main()
