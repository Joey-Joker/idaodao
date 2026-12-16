"""Create an independent candidate using native player's RID type bits.

Only schema-declared actor ID fields are updated. Never installs replay files.
"""
from pathlib import Path
from types import SimpleNamespace
import argparse
import hashlib
import json
import struct
from build_create_role_probe import Reader, records_from_file, grouping, validate_info
from build_scene_probe import decode_scene

HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--actor-id', type=lambda x:int(x,0), default=0x00010000034fa031)
    args = ap.parse_args()
    actor = args.actor_id
    old = 55550001
    assert actor & 0x000f000000000000 == 0x0001000000000000
    assert actor & 0x0000ffffffffffff == old
    source = HERE/'speed_candidate.dat'
    before = records_from_file(source)
    expected = [(0x2e4,1),(0x2ef,0),(0x2f8,1),(0x303,0),(0x320,1),
                (0x32b,0),(0x3fd,0),(0x515,0),(0x349,0),(0xdad,0),(0x320,1)]
    assert [(m,d) for m,d,_ in before] == expected
    # Fixed offsets are all in validated existing inner schemas, never byte-search replacements.
    offsets = {3:(16,'303 ActorInfo.ullActor_id'),4:(32,'320 body.ullActor_id'),
               5:(16,'32b body.ullActor_id'),6:(24,'3fd Base.ullActor_id'),
               9:(12,'dad body.ullRid'),10:(32,'320 EOF boundary body.ullActor_id')}
    after, changes = [], []
    for index,(mid,direction,data) in enumerate(before):
        assert struct.unpack_from('>I',data)[0] == len(data)
        assert struct.unpack_from('>I',data,4)[0] == mid
        changed = bytearray(data)
        if index in offsets:
            offset,field = offsets[index]
            assert struct.unpack_from('>Q',data,offset)[0] == old
            struct.pack_into('>Q',changed,offset,actor)
            delta = [i for i,(a,b) in enumerate(zip(data,changed)) if a != b]
            assert delta and all(offset <= i < offset+8 for i in delta)
            changes.append(dict(record=index,opcode=hex(mid),field=field,inner_offset=offset,
                                before=old,after=actor,changed_byte_offsets=delta))
        after.append((mid,direction,bytes(changed)))
    assert len(changes) == 6
    scene_before = decode_scene(before[6][2])
    scene_after = decode_scene(after[6][2])
    assert scene_after == dict(scene_before,actor=actor)
    # Full existing303 actor-info schema validation using captured create model.
    rq = Reader(before[2][2][24:])
    assert rq.number('I') == 0x2f8
    uid, name = rq.number('I'), rq.string()
    model, count = rq.model()
    equipment, career = rq.number('i'), rq.number('i')
    assert len(rq.take(8)) == 8
    rq.end()
    c = dict(uid=uid,name=name,model=model,model_count=count,career=career)
    experiment = json.loads((HERE/'create_role_candidate.manifest.json').read_text(encoding='utf-8'))['experimental']
    validate_info(before[3][2][16:-8],c,SimpleNamespace(**experiment))
    validate_info(after[3][2][16:-8],c,SimpleNamespace(**dict(experiment,actor_id=actor)))
    # Both synthetic320 template bodies are fully parsed; header is preserved verbatim.
    for index in (4,10):
        b = after[index][2]
        r = Reader(b[24:])
        assert r.number('I') == 0x320 and r.number('I') == uid
        assert r.number('Q') == actor
        assert r.string() == b''
        assert len(r.take(8)) == 8
        r.end()
        assert b[:24] == before[index][2][:24]
    assert struct.unpack_from('>IQi',after[5][2],12) == (uid,actor,0)
    r = Reader(after[9][2])
    assert r.number('I') == 43 and r.number('I') == r.number('I') == 0xdad
    assert r.number('Q') == actor
    assert [r.number('B') for _ in range(3)] == [1,0,6]
    assert [r.number('i') for _ in range(4)] == [500,500,500,0]
    assert [r.number('H') for _ in range(2)] == [0,0]
    r.end()
    groups = grouping(after+[(0,0,b'')])
    assert [m for m,_,_ in groups[0x320][0]] == [0x32b,0x3fd,0x515,0x349,0xdad]
    assert groups[0x320][1] == [(0,0,b'')]
    encoded = b''.join(struct.pack('<hiB',m,len(b),d)+b for m,d,b in after)
    out = HERE/'typed_rid_candidate.dat'
    out.write_bytes(encoded)
    assert records_from_file(out) == after
    manifest = dict(candidate_sha256=hashlib.sha256(encoded).hexdigest(),candidate_bytes=len(encoded),
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),actor_id=actor,actor_hex=hex(actor),
        changes=changes,scene_decoded=scene_after,
        evidence={'visual_lookup':'265d780 masks RID with000f000000000000; type1 or8 ->265da19 world+130 player lookup',
                  'zero_type':'Type0 skips all manager lookup branches and returnsnull unless preexisting6edcf70 cache happens to match',
                  'dad':'1d17d20 typed actor-data lookup then type6 calls265d780; no visual entity means no speed setter',
                  'integer_schema':'303/320/32b/3fd/dad use complete64-bit actor ID without low32-bit truncation'},
        assumptions=['High-bit classification is proved; complete production RID generation and server/shard allocation are not recovered',
                     'Low48-bit synthetic55550001 retained; this probe solely selects the native player lookup route',
                     '320 replay request bodies become synthetic schema templates, not untouched captures; native replay matches opcode',
                     'Message timing is unchanged to isolate RID correction; runtime must confirm lookups and actual movement'],
        checks=['six explicit schema fields only; all changed bytes whitelist checked','full303 and3fd schema validation',
                '320/32b/dad identity consistency','original320 header preserved','SavedPacket roundtrip and EOF grouping'])
    (HERE/'typed_rid_candidate.manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:manifest[k] for k in ('candidate_sha256','candidate_bytes','actor_id','actor_hex','changes')},ensure_ascii=False))


if __name__ == '__main__':
    main()
