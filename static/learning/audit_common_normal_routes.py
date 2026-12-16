"""Normal typed172 -> real Skills -> original decoder, no live game/Store.

Records actual acceptance/rejections separately from learned/UI visibility.
This is synthetic native-position input,not real terrain/rendering QA.
"""
from pathlib import Path
from collections import Counter
import hashlib,json,struct,sys,tempfile
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/mall')]
from career_profiles import load_profiles
from native_offline_learning import decorate_profile,catalog
from native_gameplay import Skills
from native_skillbar_store import SkillbarStore
from native_movement_state import MovementState
from emulate_empty_actor import CPU

ACTOR=0x10000034fa033
SOURCES=('native_gameplay.py','native_offline_learning.py','skill_protocol.py','native_jump.py',
         'static/learning/learning_resources.json','static/learning/audit_common_normal_routes.py')


def stamps():return {p:hashlib.sha256((CORE/p).read_bytes()).hexdigest()for p in SOURCES}
def request(spell,flow=1):
    body=struct.pack('>IIHB',spell,spell,flow,3)+struct.pack('>ffQB',0.,0.,0,0)
    return struct.pack('>IIIIQI',28+len(body),0x172,0,1,ACTOR,0x172)+body


def audit():
    before=stamps();profiles=load_profiles(130);data=catalog();rows=[]
    with tempfile.TemporaryDirectory()as folder:
        for cid,p in profiles.items():
            p=decorate_profile(p);wanted=set(p['_offline_learning']['added_ids'])|set(p['_offline_learning']['intrinsic_ids'])
            for sid in sorted(wanted):
                events=[];movement=MovementState(ACTOR,(10000,20000,100,0));movement.sampled=True;now=[100.]
                s=Skills(CORE/'player_speed_candidate.dat',lambda e,**v:events.append(dict(event=e,**v)),profile=p,actor=ACTOR,movement=movement,clock=lambda:now[0])
                s.skillbar=SkillbarStore(Path(folder),ACTOR,cid)
                raw=request(sid);packets=list(s.handle_request(0x172,raw)or[])
                for _ in range(20):now[0]+=.8;packets.extend(s.poll_replies())
                visuals=[q for q in packets if int.from_bytes(q[4:8],'big')==0x15f];failures=[q.hex()for q in packets if int.from_bytes(q[4:8],'big')==0x17d]
                decoded=[]
                for q in visuals:
                    cpu=CPU(q[12:]);decoded.append(dict(skill=int.from_bytes(q[12:16],'big'),native_result=list(cpu.run(0x3befef0)),body_bytes=len(q)-12))
                kind='rejected'if failures else'accepted_visual'if visuals else'no_visual_or_state_reply'
                meta=data['rows'][sid]
                rows.append(dict(career=cid,skill=sid,name=meta['name'],kind='intrinsic'if sid in p['_offline_learning']['intrinsic_ids']else'learned_root',
                    classification=kind,original_behavior=meta['behavior_id'],request172_hex=raw.hex(),visuals=decoded,failures=failures,
                    events=events,position_after=list(movement.position),
                    limitation='Native decoder acceptance proves the emitted format;posture/mount/client mode state and live native movement are separate requirements.'))
    if before!=stamps():raise ValueError('Normal common-route source changed during audit')
    return dict(schema='real-normal-common-skill-routes-v1',no_live_operations=True,source_hashes=before,level=130,
        fixture=dict(real_skills=True,typed172=True,original15f_cpu_decoder=True,temporary_skillbar_store=True,
                     synthetic_position=True,real_game_store=False,hand_injected_accepted15f=False),
        summary=dict(careers=14,references=len(rows),classifications=dict(Counter(r['classification']for r in rows))),rows=rows)


if __name__=='__main__':
    out=audit();(CORE/'static/learning/common_normal_routes.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(out['summary'],ensure_ascii=False,indent=2))
