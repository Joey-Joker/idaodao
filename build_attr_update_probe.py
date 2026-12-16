"""Build an uninstalled515 sparse-attribute notification experiment.

Only two speed-related cache entries are added after accepted3fd. No claim
that this necessarily releases the independent keyboard/input gate.
"""
from pathlib import Path
import struct,json,hashlib
from build_create_role_probe import Reader,records_from_file,grouping
from build_scene_probe import decode_scene

HERE=Path(__file__).resolve().parent


def main():
    source=HERE/'scene_candidate.dat'
    records=records_from_file(source)
    assert [(m,d) for m,d,_ in records]==[(0x2e4,1),(0x2ef,0),(0x2f8,1),(0x303,0),
                                        (0x320,1),(0x32b,0),(0x3fd,0),(0x320,1)]
    scene=decode_scene(records[-2][2])
    assert scene['nonzero_fight'][57]==scene['nonzero_fight'][58]==500
    entries=[(57,500,500,0),(58,500,500,0)]
    body=struct.pack('>hh',0,len(entries))+b''.join(struct.pack('>Biii',*e) for e in entries)+struct.pack('>I',0)
    response=struct.pack('>III',12+len(body),0x515,0x515)+body
    r=Reader(response)
    assert r.number('I')==len(response)==46
    assert r.number('I')==r.number('I')==0x515
    assert r.number('h')==0
    count=r.number('h')
    assert count==2
    read_entries=[(r.number('B'),r.number('i'),r.number('i'),r.number('i')) for _ in range(count)]
    assert read_entries==entries and r.number('I')==0
    r.end()
    records=records[:-1]+[(0x515,0,response),records[-1]]
    groups=grouping(records+[(0,0,b'')])
    assert [mid for mid,_,_ in groups[0x320][0]]==[0x32b,0x3fd,0x515]
    assert groups[0x320][1]==[(0,0,b'')]
    encoded=b''.join(struct.pack('<hiB',mid,len(b),direction)+b for mid,direction,b in records)
    out=HERE/'scene_attrs_candidate.dat'
    out.write_bytes(encoded)
    assert records_from_file(out)==records
    manifest=dict(scope='Sparse speed attribute cache initialization; not proven keyboard unlock',
                  candidate_sha256=hashlib.sha256(encoded).hexdigest(),candidate_bytes=len(encoded),
                  source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                  notification_inner_bytes=len(response),notification_inner_hex=response.hex(),
                  entries=[dict(type=e[0],iBasic_value=e[1],iMerged_value=e[2],iCan_transform_value=e[3]) for e in entries],
                  evidence=dict(opcode_name='3d1f505 cmp515 ->3d1f72f ACTOR_ATTR_UPDATE',
                                registration='1d5400b ->1d196a0',codec='3acfa40',entry_codec='3acf310',
                                entry_debug='3acf440',consumer='2f91990',
                                consumer_destination='actor+948+type*13, merged offset+5',
                                wire_indexes='attr_definition_original.xml Id-1, checked resource layout',
                                values='attr_career2_level1.json precision1 values500'),
                  assumptions=['dwCli_op_seq0 because this is an unsolicited initialization experiment',
                               'Send immediately after3fd in first320 group; no claim of authentic server ordering',
                               'Movement/input consumer of populated cache still requires runtime confirmation'],
                  checks=['46-byte exact schema consumption','two entries bounded to0..168',
                          'speeds equal prior scene profile','replay roundtrip','EOF phantom isolated'])
    (HERE/'scene_attrs_candidate.manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(manifest,ensure_ascii=False))


if __name__=='__main__':
    main()
