"""Mirror the existing3FD values into the separate515 display caches.

This initializes cached attributes without claiming official character balance.
No files are installed and the game is not launched by this builder.
"""
from pathlib import Path
import hashlib,json,struct
from build_create_role_probe import Reader,records_from_file
from build_scene_probe import decode_scene

HERE=Path(__file__).resolve().parent

def read_scene_attributes(scene):
    decoded=decode_scene(scene)
    r=Reader(scene)
    r.take(20)
    r.number('I');r.number('Q');r.string();r.model();r.number('i')
    primary=[r.number('i') for _ in range(6)]
    fight=list(struct.unpack_from('>169i',scene,len(scene)-684))
    assert {i:v for i,v in enumerate(fight) if v}==decoded['nonzero_fight']
    return primary,fight

def build_cache_sync(primary,fight):
    if not 0<=len(primary)<=8 or not 0<=len(fight)<=169:
        raise ValueError('attribute array exceeds native bounds')
    body=b''
    for values in (primary,fight):
        body+=struct.pack('>h',len(values))
        body+=b''.join(struct.pack('>Biii',i,value,value,0) for i,value in enumerate(values))
    body+=struct.pack('>I',0)
    packet=struct.pack('>III',12+len(body),0x515,0x515)+body
    r=Reader(packet);r.take(12)
    for values in (primary,fight):
        assert r.number('h')==len(values)
        for i,value in enumerate(values):
            assert (r.number('B'),r.number('i'),r.number('i'),r.number('i'))==(i,value,value,0)
    assert r.number('I')==0;r.end()
    return packet


def build_fight_cache_update(rows):
    """Encode sparse absolute (basic, merged, transformable) fight values."""
    if len(rows)>169 or any(not 0<=index<169 for index in rows):
        raise ValueError('fight attribute index exceeds native bounds')
    body=struct.pack('>hh',0,len(rows))
    body+=b''.join(struct.pack('>Biii',index,*rows[index]) for index in sorted(rows))
    body+=struct.pack('>I',0)
    return struct.pack('>III',12+len(body),0x515,0x515)+body


if __name__=='__main__':
    source=HERE/'player_speed_candidate.dat'
    records=records_from_file(source)
    scene=next(b for m,d,b in records if m==0x3fd and d==0)
    primary,fight=read_scene_attributes(scene)
    packet=build_cache_sync(primary,fight)
    out=HERE/'full_attr_cache_candidate.dat'
    modified=[(m,d,packet if m==0x515 and d==0 else b) for m,d,b in records]
    assert sum(m==0x515 and d==0 for m,d,b in records)==1
    raw=b''.join(struct.pack('<hiB',m,len(b),d)+b for m,d,b in modified)
    out.write_bytes(raw)
    assert records_from_file(out)==modified
    out.with_suffix('.515.bin').write_bytes(packet)
    manifest=dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                  candidate_sha256=hashlib.sha256(raw).hexdigest(),packet_length=len(packet),
                  primary=primary,fight=fight,
                  evidence=['3acfa40: first i16 count<=8 then13B records; second i16 count<=169 then13B records; finalu32',
                            '3acf310: u8type,i32basic,i32merged,i32transformable',
                            '2f919d0..19f6 copies primary to actor+8e0+type*13',
                            '2f91a70..1a94 copies fight to actor+948+type*13',
                            '1d196a0 obtains current category1 actor and calls2f91990'],
                  limitation='Mirrors previous3FD fixture, not verified official balance. Runtime cache/UI acceptance pending. Does not repair school/career display separately.')
    out.with_suffix('.manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:manifest[k] for k in ('candidate_sha256','packet_length','primary')}))
