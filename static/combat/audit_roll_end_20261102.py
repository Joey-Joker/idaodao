"""Read-only production audit; synthetic packets and temporary Stores only."""
from pathlib import Path
import copy,hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path[:0]=[str(CORE),str(HERE),str(CORE/'static/learning')]
import audit_normal_skill_routes as audit
from native_offline_learning import decorate_profile
import native_entry_motion as motion

FILES=('native_entry_skills.py','native_entry_runtime.py','native_entry_world.py','native_entry_motion.py',
       'native_common_skills.py','skill_cast_routines.py','skill_behavior_protocol.py','common_motion_protocol.py')
def stamps():return {p:hashlib.sha256((CORE/p).read_bytes()).hexdigest()for p in FILES}
def main():
    before=stamps();audit.fixture.RuntimeTests.setUpClass();profiles=audit.load_profiles(130)
    cases=[]
    for elapsed,second in((.2,1107005),(.6,1107005),(.799,1107005),(.801,1107005),(.6,1107006)):
        c=audit.RouteCase(decorate_profile(profiles[5]))
        try:
            e=c.skills.entry_skills;c.f.terrain.wire_z=500;sample=c.f.terrain.player_sample
            c.f.terrain.player_sample=lambda *a:dict(sample(*a),z_factor=2)
            first=c.route(1107005,101)
            first+=c.r.accepted(c.skills.poll_replies())
            for job in list(getattr(c.r,'_entry_motion_jobs',{}).values()):
                c.f.terrain.results[job['ticket']]=dict(scene=job['scope'][2],points=[dict(**p,ok=True,wire_z=500,physical_z=1000)for p in job['points']])
            first+=motion.poll(c.r)
            first_result=copy.deepcopy(e.last_result);first_hold=e.pending['next_at']-c.clock()
            mp=c.store.state.powers[1][0];disk=c.store.path.read_bytes();c.clock.advance(elapsed)
            c.route(second,102);result=copy.deepcopy(e.last_result)
            routines=[struct.unpack_from('>H',p,35)[0]for p in first if int.from_bytes(p[4:8],'big')==0x15f]
            cases.append(dict(elapsed=elapsed,first_spell=1107005,second_spell=second,first_result=first_result,
                second_result=result,first_hold_seconds=first_hold,first_routines=routines,
                first_finish_packets=sum(bool(r&0x400)for r in routines),
                second_mp_change=c.store.state.powers[1][0]-mp,
                second_store_changed=c.store.path.read_bytes()!=disk,
                events=[dict(event=k,**v)for k,v in c.events if k in('career_entry_rejected','career_motion_issued')]))
        finally:c.close()
    if before!=stamps():raise ValueError('Frozen production sources changed while auditing')
    result=dict(schema='roll-end-independent-audit-v1',date='2026-11-02',no_live_operations=True,
        no_real_store_writes=True,source_sha256=before,cases=cases,
        observations=[
            'Every captured roll FullSkill has no cast delay; Entry applies its explicit FALLBACK_HOLD=0.8.',
            'The normal route emits START=1 then START|DEFAULT=257 and no FINISH=1024.',
            'Same-direction new flow before 0.8s is rejected by offline_action_hold, while opposite-direction roll at 0.6s is accepted.',
            'The original protocol has a FINISH mask, but protocol existence alone does not establish the required native clip completion time.'
        ],
        narrow_fix=[
            'Separate completed single-stage roll scheduling from generic entry family FALLBACK_HOLD; remove the arbitrary same-root hold after a successfully committed roll path, retaining original resource/CD gates and flow dedup.',
            'Do not broadcast FINISH for all skill roots. If a bounded roll-only finish is required, tie its single issuance to the same actor/scene/generation/flow and accepted DEFAULT; cancel on a new cast, death or scene change.',
            'Do not append movement/resource/Logic/cost/damage to FINISH. Await native behavior timeline/end evidence before claiming timing restored.'
        ],
        unknowns=['No UI/rendering or physical-arrival test was run in this independent audit.','No recovered original roll animation end time; 0.8s is explicitly an offline fallback, not native evidence.'])
    path=HERE/'roll_end_audit_20261102.json';path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(report=str(path),cases=[dict(elapsed=r['elapsed'],second=r['second_spell'],accepted=r['second_result']['accepted'],reason=r['second_result'].get('reason'),routines=r['first_routines'])for r in cases]),ensure_ascii=False))
if __name__=='__main__':main()
