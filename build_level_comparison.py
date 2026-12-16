"""Change only native303/3fd character level in a separate experimental replay."""
from pathlib import Path
import argparse,hashlib,json,struct
from build_create_role_probe import records_from_file,Reader
from build_scene_probe import decode_scene
HERE=Path(__file__).resolve().parent

def build(source,output,level):
    if not 1<=level<=100:raise ValueError('comparison is bounded to character levels1..100')
    records=records_from_file(source);changed=[];out=[]
    for mid,d,data in records:
        if d==0 and mid in (0x303,0x3fd):
            r=Reader(data);r.take(12)
            if mid==0x303:
                r.take(4+8+4);r.string();r.take(4);r.model();r.take(4)
            else:
                r.take(4+4+4+8);r.string();r.model();r.take(4+6*4+15*4)
            offset=r.pos;old=r.number('i')
            if old!=1:raise ValueError('only level1 baseline accepted')
            data=data[:offset]+struct.pack('>i',level)+data[offset+4:]
            changed.append(dict(mid=hex(mid),offset=offset,old=old,new=level))
            if mid==0x3fd:assert decode_scene(data)['level']==level
        out.append((mid,d,data))
    assert len(changed)==2
    encoded=b''.join(struct.pack('<hiB',mid,len(data),d)+data for mid,d,data in out)
    output.write_bytes(encoded)
    assert records_from_file(output)==out
    report=dict(source=str(source),output=str(output),sha256=hashlib.sha256(encoded).hexdigest(),changed=changed,
      boundary='Only a level-comparison experiment; not a full level100 stat profile or demonstrated feature fix.')
    output.with_suffix('.manifest.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,default=HERE/'player_speed_candidate.dat');p.add_argument('--level',type=int,default=100);p.add_argument('--output',type=Path,default=HERE/'level100_comparison_candidate.dat');a=p.parse_args()
    print(json.dumps(build(a.source,a.output,a.level)))
