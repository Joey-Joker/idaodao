"""Derive a fixed behavior-only sibling of the audited basic motion reader.

Source-to-source generation only;never imports/runs process or game code.
Each replacement is exact/once,so a changed upstream implementation fails.
"""
from pathlib import Path
import hashlib
CORE=Path(__file__).resolve().parents[2]


def build():
    source=CORE/'static/combat/basic_attack_motion_reader.py';raw=source.read_bytes();text=raw.decode('utf-8')
    body=text[text.index('def read_basic_motion('):]
    def swap(before,after):
        nonlocal body
        if body.count(before)!=1:raise ValueError('Audited reader source changed:'+before[:55])
        body=body.replace(before,after,1)
    swap('def read_basic_motion(rd,base,batch,*,max_seconds=10,clock=time.monotonic):\n if type(batch)is not str or batch not in BATCHES:raise ValueError(\'Fixed basic motion batch required\')',
         'def read_roll_motion(rd,base,*,max_seconds=10,clock=time.monotonic):')
    swap(' sm=q(world+0x190);bm=q(world+0x1a0)\n if not sm or not bm:raise ValueError(\'Cached resource managers unavailable\')\n sb,sc=q(sm+0x98),u(sm+0xa0);bb,bc=q(bm+0xa0),u(bm+0xa8)\n if not sb or not bb or not 1<=sc<=1000000 or not 1<=bc<=1000000:raise ValueError(\'Exact resource hash bounds\')',
         ' bm=q(world+0x1a0)\n if not bm:raise ValueError(\'Cached behavior manager unavailable\')\n bb,bc=q(bm+0xa0),u(bm+0xa8)\n if not bb or not 1<=bc<=1000000:raise ValueError(\'Exact behavior hash bounds\')')
    start=body.index(' rows=[];missing_skills=[];missing_behaviors=[]');end=body.index("  if not bp:missing_behaviors.append",start)
    body=body[:start]+''' rows=[];missing_behaviors=[]
 for bid in BEHAVIORS:
  row=dict(behavior=bid,elements=[]);rows.append(row)
  bp=lookup(bb,bc,bid,'behavior')
'''+body[end:]
    swap("        typed=((0x537f990,28)if typ==2 and batch==BUFF_BATCH else\n               (0x537f840,16)if typ==49 and batch in KEYFRAME_BATCHES else TYPED.get(typ))",'        typed=TYPED.get(typ)')
    swap(" return dict(schema='original-fixed-basic-motion-resources-v1',batch=batch,read_only=True,stable=True,truncated=False,\n  requested_skills=[s for s,b in PAIRS[batch]],requested_behaviors=[b for s,b in PAIRS[batch]],rows=rows,\n  missing_skills=missing_skills,missing_behaviors=missing_behaviors,events=total_events,\n  context=dict(world=hex(world),skill_manager=hex(sm),behavior_manager=hex(bm),skill_buckets=hex(sb),skill_bucket_count=sc,behavior_buckets=hex(bb),behavior_bucket_count=bc),",
         " return dict(schema='original-fixed-roll-motion-resources-v1',read_only=True,stable=True,truncated=False,\n  requested_behaviors=list(BEHAVIORS),rows=rows,missing_behaviors=missing_behaviors,events=total_events,\n  context=dict(world=hex(world),behavior_manager=hex(bm),behavior_buckets=hex(bb),behavior_bucket_count=bc),")
    swap("   'Unknown event body fields remain unknown; no adjacent-stage dispatch or original server timing inferred.'])",
         "   'Unknown event body fields remain unknown; no adjacent-stage dispatch or original server timing inferred.',\n   'An empty cached movement-group vector may be unmaterialized;never infer zero movement or call its lazy getter.',\n   'All usage/signature/group/strike/case records are retained,including usage32 and1,strike0 and1;no default-only filter.'])")
    header='''"""Fixed8 behavior-only supplied-reader capture;no process APIs/native calls.

Derived from audited basic_attack_motion_reader:exact buckets,typed layouts,
RTTI,vector/byte/time limits and all-observed-memory stability rereads retained.
No fake FullSkill->fastbehavior relation is constructed.
"""
import hashlib,math,struct,time
from static.combat.basic_attack_motion_reader import TYPED,READ_LIMIT
BEHAVIORS=(11060,11061,11062,11063,171191,171192,171193,171194)
AUDITED_READER_SHA='''+repr(hashlib.sha256(raw).hexdigest())+'\n\n'
    output=Path(__file__).with_name('roll_motion_reader_20261103.py')
    output.write_text(header+body,encoding='utf-8')
    return output


if __name__=='__main__':print(build())
