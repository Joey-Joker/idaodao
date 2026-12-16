"""Real blocked Entry owners on LocalServer; wall-clock poll/CPU samples."""
from pathlib import Path
import contextlib,copy,json,socket,sys,tempfile,threading,time
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.combat import audit_normal_skill_routes as routes
from static.skill_semantics.test_career_sister_image import SisterImageTests
from static.skill_semantics.test_career_team_effects import TeamEffectTests
from static.skill_semantics.test_skill_deadline_latency import packet,receive,PING
from native_local_server import LocalServer,ReplaySession,wire


class BlockedOwner:
    def __init__(self,kind,created):
        self.kind=kind;self.clock=time.perf_counter;self.started=None;self.times=[];self.delays=[]
        self.finished=threading.Event();self.cleanup=None;self.entry=None;self.owner=None;self.source=None
        if kind in('ack','ground'):
            f=SisterImageTests();f.summon();self.cleanup=f.doCleanups;case,self.owner,self.entry=f.target;self.source=f.source[1]
            if kind=='ack':f.inverse_pending(1193)
            else:
                self.owner.accepted(f.start_cast(11141045,1194)or[])
                for _ in range(20):
                    if self.entry.__dict__.get('_xueyi_sister_command_jobs'):break
                    TeamEffectTests.advance(f,.05);self.owner.accepted(case.skills.poll_replies())
                if not self.entry._xueyi_sister_command_jobs:raise AssertionError('no actual ground wait')
            if self.entry.pending:TeamEffectTests.advance(f,max(0,self.entry.pending['next_at']-self.entry.clock())+.001)
        elif kind=='unconsumed':
            p=routes.load_profiles(130)[13];p['_description_semantics_enabled']=True
            f=routes.RouteCase(p);self.cleanup=f.close;self.entry=f.skills.entry_skills;self.owner=f.r
            f.route(11160001,2);raw=self.entry.poll()
            if not raw:raise AssertionError('no actual unconsumed phase')
            f.clock.advance(max(0,self.entry.pending['next_at']-f.clock())+.001)
        self.before=self.snapshot();created.append(self)
    def snapshot(self):
        if self.entry is None:return None
        return(copy.deepcopy(self.entry.state),copy.deepcopy(self.owner.store.state),self.owner.store.path.read_bytes(),
               self.owner.rng.getstate(),None if self.source is None else copy.deepcopy(self.source.boss['hp']))
    def handle_request(self,mid,raw):
        self.started=self.clock();self.cpu_start=time.thread_time();self.process_start=time.process_time()
        return[packet(PING)]
    def poll_replies(self):
        if self.started is None:return[]
        self.times.append(self.clock())
        result=[]if self.entry is None else self.entry.poll()
        if result:raise AssertionError('blocked Entry unexpectedly published a packet')
        return[]
    def next_skill_poll_delay(self):
        value=None if self.entry is None else self.entry.next_paid_phase_delay();self.delays.append(value);return value
    def close(self):
        self.ended=self.clock();self.cpu_end=time.thread_time();self.process_end=time.process_time()
        self.unchanged=self.snapshot()==self.before
        if self.cleanup:self.cleanup()
        self.finished.set()


def main():
    SisterImageTests.setUpClass();routes.fixture.RuntimeTests.setUpClass();rows=[]
    for kind in('idle','ground','ack','unconsumed'):
        for mode in('baseline','candidate'):
            created=[]
            context=(patch.object(ReplaySession,'next_skill_poll_delay',side_effect=lambda *,maximum=.02:maximum)
                     if mode=='baseline'else contextlib.nullcontext())
            with tempfile.TemporaryDirectory()as folder,context:
                server=LocalServer(CORE/'player_speed_candidate.dat',Path(folder)/'server.jsonl',lambda emit:[BlockedOwner(kind,created)]).start()
                try:
                    with socket.create_connection(('127.0.0.1',server.port),timeout=5)as client:
                        client.settimeout(5);client.sendall(wire(packet(PING)))
                        if receive(client)!=packet(PING):raise AssertionError('missing start response')
                        threading.Event().wait(.25)
                    owner=created[-1]
                    if not owner.finished.wait(5):raise AssertionError('owner did not close')
                    if not owner.unchanged:raise AssertionError(kind+' state changed')
                    if any(d is not None for d in owner.delays):raise AssertionError(kind+' gave a positive deadline')
                    if len(owner.times)>30:raise AssertionError('busy polling')
                    rows.append(dict(kind=kind,mode=mode,polls=owner.times,poll_count=len(owner.times),
                        duration_ms=(owner.ended-owner.started)*1000,owner_cpu_ms=(owner.cpu_end-owner.cpu_start)*1000,
                        process_cpu_ms=(owner.process_end-owner.process_start)*1000,unchanged=owner.unchanged,delays=owner.delays))
                finally:server.close()
    report=dict(schema='actual-entry-blocked-loopback-v1',rows=rows,
        clock='Entry fixture clocks frozen after actual deadline; transport and CPU use wall-clock clocks.',
        cpu_limit='Windows CPU counters quantize sub-frame work; zero is timer resolution, not zero work.')
    out=Path(__file__).with_name('skill_deadline_blocked_measurement_20261116.json')
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(output=str(out),rows=[{k:r[k]for k in('kind','mode','poll_count','duration_ms','owner_cpu_ms','unchanged')}for r in rows])))


if __name__=='__main__':main()
