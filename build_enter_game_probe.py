"""Extend a reviewed login/create replay with one captured320 -> synthetic32b.

Does not install files or run the game.32b codec39658c0 is u32 UID,u64 actor,
i32 ret; native handler1d46870 checks ret0 and stores the actor ID.
"""
from pathlib import Path
import argparse
import json
import struct
import hashlib
from build_create_role_probe import Reader, records_from_file, grouping

HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--trace', type=Path, required=True)
    ap.add_argument('--create-candidate', type=Path, default=HERE/'create_role_candidate.dat')
    args = ap.parse_args()
    records = records_from_file(args.create_candidate)
    assert [(m,d) for m,d,_ in records] == [(0x2e4,1),(0x2ef,0),(0x2f8,1),(0x303,0),(0x2f8,1)]
    req = None
    for line_number,line in enumerate(args.trace.read_text(encoding='utf-8').splitlines(),1):
        payload=json.loads(line).get('message',{}).get('payload',{})
        if payload.get('kind')!='send' or payload.get('peer_port')!=5002:
            continue
        wire=bytes.fromhex(payload.get('hex',''))
        if len(wire)<12 or struct.unpack_from('>I',wire,8)[0]!=0x320:
            continue
        assert len(wire)==payload['length'] and struct.unpack_from('<I',wire)[0]==len(wire)-4
        req=wire[4:]
        assert struct.unpack_from('>I',req)[0]==len(req)
        r=Reader(req[24:])
        assert r.number('I')==0x320
        uid,actor,name=r.number('I'),r.number('Q'),r.string()
        tail=r.take(8)
        r.end()
        break
    if req is None:
        raise ValueError('complete0x320 capture not found')
    assert uid==struct.unpack_from('>I',records[2][2],28)[0]
    #303: shortheader8,selector4,ret4,then ActorInfo starts with u64 actor.
    assert actor==struct.unpack_from('>Q',records[3][2],16)[0]
    body=struct.pack('>IQi',uid,actor,0)
    response=struct.pack('>III',36,0x32b,0x32b)+body+tail
    assert len(response)==36 and struct.unpack_from('>IQi',response,12)==(uid,actor,0)
    # Drop prior EOF boundary, then install a complete recorded320 as new boundary.
    records=records[:-1]+[(0x320,1,req),(0x32b,0,response),(0x320,1,req)]
    model=grouping(records+[(0,0,b'')])
    for request_id,response_id in ((0x2e4,0x2ef),(0x2f8,0x303),(0x320,0x32b)):
        assert [m for m,_,_ in model[request_id][0]]==[response_id]
    assert model[0x320][1]==[(0,0,b'')]
    encoded=b''.join(struct.pack('<hiB',m,len(b),d)+b for m,d,b in records)
    out=HERE/'enter_game_candidate.dat'
    out.write_bytes(encoded)
    assert records_from_file(out)==records
    manifest=dict(scope='Single enter-game acknowledgment probe, not scene initialization',
                  source_trace=str(args.trace.resolve()),source_line=line_number,
                  create_candidate_sha256=hashlib.sha256(args.create_candidate.read_bytes()).hexdigest(),
                  candidate_sha256=hashlib.sha256(encoded).hexdigest(),candidate_bytes=len(encoded),
                  request_uid=uid,request_actor_id=actor,request_name=name.decode('utf-8'),
                  response_fields=dict(dwUser_id=uid,ullActor_id=actor,iRet=0),
                  response_inner_hex=response.hex(),response_wire_hex=(struct.pack('<I',36)+response).hex(),
                  evidence=dict(request='0x39656e0',response='0x39658c0',handler='0x1d46870',
                                registration='0x1d53327',concurrent341='0x265f4e0 sends module-list report after320; not answered'),
                  checks=['complete outer/inner request lengths','request schema exact consumption',
                          'UID/actor match prior captured create and synthetic response',
                          'response36-byte schema roundtrip','seven replay records roundtrip',
                          'all three first reply groups isolated from EOF phantom'],
                  assumptions=['ret0 is experimental success; UID/actor copied from live request',
                               'Existing create candidate spawn/progression values retained; check its manifest',
                               'No inference that32b alone initializes world/player state'])
    (HERE/'enter_game_candidate.manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(manifest,ensure_ascii=False))


if __name__=='__main__':
    main()
