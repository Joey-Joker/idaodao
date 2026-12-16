"""保留原时钟和双连接入口，观察第二次微明输入停在哪个阶段。"""
from pathlib import Path
import copy,json,sys,time
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.skill_semantics.test_player_combat_weiming import PlayerWeimingTests


def describe(test,label):
    def state():
        e=test.a.e;p=e.pending;bridge=getattr(e,'_career_motion_bridge',None)
        return dict(label=label,now=test.now,wall=time.monotonic(),
            pending={k:v for k,v in (p or {}).items()if k not in('plan','context','target','cast')},
            issued=[{k:v for k,v in row.items()if k in('skill','root','flow','generation','ordinal','kind','done','expires','player_motion_relation')}
                    for row in e.issued.values()],
            motion_rows=[]if bridge is None else[dict(key=str(k),notified=r['notified'],prepared=r['prepared']is not None,
                 job=repr(r['pending'].job))for k,r in bridge.rows.items()],
            motion_failures=[]if bridge is None else bridge.failures,
            tx=test.a.c.player_combat.tx.active,blocked=test.a.c.player_combat.blocked,
            jobs=[dict(status=j.status,committed=j.target_committed,ack=repr(j.ack))for j in test.service.transfers.jobs.values()],
            events=test.a.events[-4:])
    return copy.deepcopy(test.a.call(state))


def main():
    out=Path(__file__).parent/'player_weiming_20261117'/'second_wait_after_tick_fix.json'
    if out.exists():raise FileExistsError(out)
    t=PlayerWeimingTests();rows=[]
    from native_career_motion_owner import CareerMotionOwner
    original=CareerMotionOwner.refresh
    def traced(service,job):
        try:return original(service,job)
        except (ValueError,OSError)as error:
            cause=[];cursor=error
            while cursor is not None:cause.append(str(cursor));cursor=cursor.__cause__
            rows.append(dict(label='refresh_failure',cause=cause,
                before_state=copy.deepcopy(job.before_state),state=copy.deepcopy(service.controller.state),
                before_store=vars(job.before_store),store=vars(service.owner.store.state),
                before_powers=job.before_powers,powers=service._actual_powers()))
            raise
    try:
        t.setUp()
        for owner in(t.a,t.b):
            def bind(owner=owner):
                owner.c.active[1].power4.clock=lambda:t.now
                owner.c.active[1].power4.reset()
            owner.call(bind)
        t.duel();t.cast(880);t.settle();rows.append(describe(t,'first_settled'))
        t.cast(881);rows.append(describe(t,'second_cast'))
        with patch.object(CareerMotionOwner,'refresh',traced):
            t.a.pump();t.advance(1.01)
            for i in range(5):
                t.ground();t.flush();rows.append(describe(t,'pump_'+str(i)))
                t.advance(.1)
    finally:
        out.write_text(json.dumps(rows,ensure_ascii=False,indent=2,default=repr)+'\n',encoding='utf8')
        t.doCleanups()
    print(str(out),flush=True)


if __name__=='__main__':main()
