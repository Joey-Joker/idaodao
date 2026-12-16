"""Build an independent skill-init replay candidate from a READ-ONLY live resource snapshot.

Never installs or launches. Refuses absent IDs and preserves all baseline records.
"""
from pathlib import Path
import argparse,json,hashlib,struct
from skill_protocol import SkillEntry,build_learn_all,decode_learn_all
from build_create_role_probe import records_from_file,grouping
from build_scene_probe import decode_scene
HERE=Path(__file__).resolve().parent

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--resources',type=Path,required=True,help='JSON from readSkillResourceSnapshot')
    p.add_argument('--skill-ids',default='15301001,15304001,15308001,15309001')
    p.add_argument('--source',type=Path,default=HERE/'player_speed_candidate.dat')
    p.add_argument('--output',type=Path,default=HERE/'skills_candidate.dat')
    a=p.parse_args()
    snap=json.loads(a.resources.read_text(encoding='utf-8-sig'))
    rows={r['id']:r for r in snap['rows']}
    requested=[int(x,0) for x in a.skill_ids.split(',')]
    if len(set(requested))!=len(requested):raise ValueError('duplicate requested skill')
    records=records_from_file(a.source)
    scene=decode_scene(next(b for m,d,b in records if m==0x3fd and d==0))
    assert scene['career']==2 and scene['actor']==0x10000034fa031
    entries=[];evidence=[]
    for sid in requested:
        r=rows[sid]
        # Raw firstword must match hashkey and requestedID. No guessed fallback.
        assert r['words'][0]==sid and r['words'][2]==r['group_at8'] and r['group_at8']>0
        assert r['byte_at28']==1,'minimal level1 candidate refuses unverified higherlevel row'
        entries.append(SkillEntry(r['group_at8'],1,sid,0))
        evidence.append(r)
    response=build_learn_all(scene['actor'],entries)
    assert records[-1][0:2]==(0x320,1),'expected isolated EOF boundary'
    assert not any(m==0x187 and d==0 for m,d,b in records),'source alreadyhas187'
    out=records[:-1]+[(0x187,0,response)]+records[-1:]
    assert grouping(out+[(0,0,b'')])[0x320][0][-1]==(0x187,0,response)
    encoded=b''.join(struct.pack('<hiB',m,len(b),d)+b for m,d,b in out)
    a.output.write_bytes(encoded)
    assert records_from_file(a.output)==out
    a.output.with_suffix('.187.bin').write_bytes(response)
    manifest=dict(candidate_sha256=hashlib.sha256(encoded).hexdigest(),candidate_bytes=len(encoded),
        source_sha256=hashlib.sha256(a.source.read_bytes()).hexdigest(),
        resource_snapshot=str(a.resources.resolve()),resource_sha256=hashlib.sha256(a.resources.read_bytes()).hexdigest(),
        actor=scene['actor'],career=scene['career'],entries=[s.__dict__ for s in entries],resource_evidence=evidence,
        inner_hex=response.hex(),limits=['Native codec verified; runtime handler acceptance not yet tested.',
        'type0 explicit minimalprobe; no skillbar slot invention.',
        'Resource presence doesnot establish authenticnewcharacter learnedlist.',
        'No damage, targets, NPCs, cooldown policy or persistence synthesized.'])
    a.output.with_suffix('.manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in manifest.items() if k!='resource_evidence'},ensure_ascii=False))

if __name__=='__main__':main()
