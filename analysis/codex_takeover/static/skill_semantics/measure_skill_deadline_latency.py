"""Alternate two resident processes; preserve real Entry/loopback wall-clock samples."""
from pathlib import Path
import argparse,contextlib,hashlib,json,os,socket,statistics,subprocess,sys,tempfile,threading,time
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.combat import audit_normal_skill_routes as fixture
from native_local_server import LocalServer,ReplaySession,wire
from static.skill_semantics.test_skill_deadline_latency import packet,receive,ARM

ROOT=11160401;CHILD=11160402;WINDOWS=(1,5,15,25,201)
FILES=('native_entry_skills.py','career_session.py','native_local_server.py',
       'static/skill_semantics/measure_skill_deadline_latency.py')


class ObservationClock:
    def __init__(self,now):self.now=now;self.started=None
    def __call__(self):return self.now if self.started is None else self.now+time.perf_counter()-self.started
    def start(self,at):self.now=at;self.started=time.perf_counter();return self.started


class EntryOwner:
    def __init__(self,created,profile,window):
        self.case=fixture.RouteCase(profile);self.e=self.case.skills.entry_skills
        self.case.route(ROOT,2)
        if self.e.last_result.get('accepted')is not True:raise AssertionError(self.e.last_result)
        self.case.r.accepted(self.e.poll())
        p=self.e.pending
        if (p['index'],p['mode'],p['plan']['stages'][0]['delay'])!=(0,'default',1000.):raise AssertionError('original CastLength changed')
        self.planned=p['next_at'];self.clock=ObservationClock(self.case.clock())
        for obj in(self.e,self.case.skills,self.case.r,self.case.effect):obj.clock=self.clock
        self.window=window;self.started=None;self.polls=[];self.phase_poll=None;self.phase_ready=None
        self.received=None;self.route_started=None;self.route_finished=None;self.first_send=None
        self.sent=None;self.finished=threading.Event();self.done=False;self.cpu_start=None
        created.append(self)
    def handle_request(self,mid,raw):
        if mid!=ARM:raise AssertionError('unexpected benchmark request')
        self.started=self.clock.start(self.planned-self.window/1000)
        self.deadline=self.started+self.window/1000;self.cpu_start=time.thread_time();self.process_cpu_start=time.process_time()
        return [packet(ARM)]
    def next_skill_poll_delay(self):return self.e.next_paid_phase_delay()if self.started is not None and not self.done else None
    def poll_replies(self):
        if self.started is None or self.done:return []
        at=time.perf_counter();self.polls.append(at);raw=self.e.poll()
        if not raw:return []
        self.phase_poll=at;self.phase_ready=time.perf_counter()
        result=self.case.r.accepted(raw);self.done=True;self.cpu_end=time.thread_time();self.process_cpu_end=time.process_time()
        return result
    def response_sent(self,connection,raw):
        if self.done and len(raw)>=16 and raw[4:8]==b'\0\0\x01\x5f'and int.from_bytes(raw[12:16],'big')==CHILD:
            self.sent=time.perf_counter()
    def close(self):self.case.close();self.finished.set()


class TimedServer(LocalServer):
    def __init__(self,*args,owners,**kwargs):
        self.owners=owners
        super().__init__(*args,**kwargs)
    def emit(self,kind,**fields):
        if kind=='request'and fields.get('mid')==ARM:
            self.owners[-1].received=time.perf_counter()
        super().emit(kind,**fields)
    def _send_response(self,connection,response,session=None,reader=None):
        owner=session.handlers[0]
        if int.from_bytes(response[4:8],'big')==ARM and owner.first_send is None:
            owner.first_send=time.perf_counter()
        is_phase=owner.done and len(response)>=16 and response[4:8]==b'\0\0\x01\x5f'and int.from_bytes(response[12:16],'big')==CHILD
        if is_phase:owner.send_start=time.perf_counter();owner.send_timeout=connection.gettimeout()
        super()._send_response(connection,response,session,reader)
        if is_phase:owner.send_end=time.perf_counter()


def worker(mode):
    fixture.fixture.RuntimeTests.setUpClass();profile=fixture.load_profiles(130)[13]
    profile['_description_semantics_enabled']=True
    created=[];current={}
    contexts=[patch.object(ReplaySession,'respond_received',new=timed_respond(ReplaySession.respond_received))]
    if mode=='baseline':
        contexts.append(patch.object(ReplaySession,'next_skill_poll_delay',side_effect=lambda *,maximum=.02:maximum))
    context=contextlib.ExitStack()
    with tempfile.TemporaryDirectory()as folder,context:
        for item in contexts:context.enter_context(item)
        server=TimedServer(CORE/'player_speed_candidate.dat',Path(folder)/'server.jsonl',
            lambda emit:[EntryOwner(created,profile,current['window_ms'])],owners=created).start()
        try:
            print(json.dumps(dict(ready=True,pid=os.getpid())),flush=True)
            for line in sys.stdin:
                command=json.loads(line)
                if command.get('stop'):break
                current.update(command)
                with socket.create_connection(('127.0.0.1',server.port),timeout=5)as client:
                    client.settimeout(5);client.sendall(wire(packet(ARM)))
                    if receive(client)!=packet(ARM):raise AssertionError('missing immediate root response')
                    ack_received=time.perf_counter()
                    while True:
                        raw=receive(client);client_received=time.perf_counter()
                        if len(raw)>=16 and raw[4:8]==b'\0\0\x01\x5f'and int.from_bytes(raw[12:16],'big')==CHILD:break
                owner=created[-1]
                if not owner.finished.wait(5):raise AssertionError('socket owner did not close')
                if not owner.received<=owner.route_started<=owner.route_finished<=owner.first_send<=ack_received:
                    raise AssertionError('Request receive/route/send timestamps are out of order')
                row=dict(mode=mode,pid=os.getpid(),**command,start=owner.started,deadline=owner.deadline,
                    received=owner.received,route_started=owner.route_started,
                    route_finished=owner.route_finished,first_send=owner.first_send,
                    receive_to_route_ms=(owner.route_started-owner.received)*1000,
                    route_ms=(owner.route_finished-owner.route_started)*1000,
                    route_to_send_ms=(owner.first_send-owner.route_finished)*1000,
                    request_to_first_send_ms=(owner.first_send-owner.received)*1000,
                    first_ack_received=ack_received,polls=owner.polls,phase_poll=owner.phase_poll,
                    phase_ready=owner.phase_ready,send_start=owner.send_start,send_end=owner.send_end,
                    response_sent=owner.sent,client_received=client_received,send_timeout=owner.send_timeout,
                    owner_cpu_ms=(owner.cpu_end-owner.cpu_start)*1000,
                    process_cpu_ms=(owner.process_cpu_end-owner.process_cpu_start)*1000,
                    phase_poll_lateness_ms=(owner.phase_poll-owner.deadline)*1000,
                    received_lateness_ms=(client_received-owner.deadline)*1000,
                    phase_work_ms=(owner.send_start-owner.phase_poll)*1000,
                    phase_poll_work_ms=(owner.phase_ready-owner.phase_poll)*1000,
                    delivery_ms=(client_received-owner.send_start)*1000,
                    poll_count=len(owner.polls),hp=owner.case.r.boss['hp'],powers=owner.case.store.state.powers)
                print(json.dumps(row),flush=True)
        finally:server.close()


def percentile(values,p):
    values=sorted(values);position=(len(values)-1)*p;lower=int(position);upper=min(lower+1,len(values)-1)
    return values[lower]+(values[upper]-values[lower])*(position-lower)


def measure(output,rounds):
    before={name:hashlib.sha256((CORE/name).read_bytes()).hexdigest()for name in FILES}
    workers={};samples=[];errors=[]
    try:
        for mode in('baseline','candidate'):
            process=subprocess.Popen([sys.executable,'-B',__file__,'--worker',mode],cwd=CORE,
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf8')
            workers[mode]=process;ready=process.stdout.readline()
            if not ready:raise RuntimeError(process.stderr.read())
            if not json.loads(ready)['ready']:raise AssertionError(ready)
        for round_id in range(rounds+2):
            for window in WINDOWS:
                for mode in(('baseline','candidate')if round_id%2==0 else('candidate','baseline')):
                    process=workers[mode]
                    command=dict(window_ms=window,round=round_id,warmup=round_id<2)
                    process.stdin.write(json.dumps(command)+'\n');process.stdin.flush()
                    line=process.stdout.readline()
                    if not line:raise RuntimeError(mode+': '+process.stderr.read())
                    samples.append(json.loads(line))
            print(json.dumps(dict(round=round_id,completed_samples=len(samples))),flush=True)
    finally:
        for mode,process in workers.items():
            if process.poll()is None:
                process.stdin.write('{"stop":true}\n');process.stdin.flush();process.stdin.close()
            process.wait(timeout=10)
            error=process.stderr.read()
            if error:errors.append(dict(mode=mode,stderr=error))
    after={name:hashlib.sha256((CORE/name).read_bytes()).hexdigest()for name in FILES}
    summary={}
    for mode in workers:
        groups={str(window):[r for r in samples if r['mode']==mode and not r['warmup']and r['window_ms']==window]for window in WINDOWS}
        groups['all']=[r for r in samples if r['mode']==mode and not r['warmup']]
        summary[mode]={}
        for name,rows in groups.items():
            summary[mode][name]={key:dict(p50=statistics.median([r[key]for r in rows]),p95=percentile([r[key]for r in rows],.95))
                for key in('receive_to_route_ms','route_ms','route_to_send_ms','request_to_first_send_ms',
                    'phase_poll_lateness_ms','received_lateness_ms','phase_work_ms','phase_poll_work_ms',
                    'delivery_ms','owner_cpu_ms','process_cpu_ms','poll_count')}
            summary[mode][name]['samples']=len(rows)
    report=dict(schema='real-paid-entry-loopback-deadline-v2',skill=ROOT,phase=CHILD,
        source_cast_length_ms=1000,source_before=before,source_after=after,source_stable=before==after,
        rounds=rounds,warmup_rounds=2,windows_ms=WINDOWS,summary=summary,samples=samples,errors=errors,
        scope='Two resident processes alternate real temporary Store Entry and LocalServer TCP loopback; no live client.',
        baseline='Same sources and real phase work, ReplaySession wait hint fixed at original 20ms.',
        clock='Original CastLength unchanged; receive, route, and send boundaries use perf_counter; frozen fixture advances to observation offset before actual perf_counter sampling.',
        limits=['Server phase scheduling only; no keyboard/render timing.','Fixture terrain samples; not a live native client.'])
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(output=str(output),source_stable=before==after,summary=summary),ensure_ascii=False),flush=True)


def timed_respond(original):
    def observe(session,inner,*boundary):
        if int.from_bytes(inner[4:8],'big')!=ARM:
            return original(session,inner,*boundary)
        owner=session.handlers[0]
        owner.route_started=time.perf_counter()
        try:return original(session,inner,*boundary)
        finally:owner.route_finished=time.perf_counter()
    return observe


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--worker',choices=('baseline','candidate'))
    parser.add_argument('--rounds',type=int,default=30)
    parser.add_argument('--output',type=Path,default=Path(__file__).with_name('skill_deadline_latency_measurement_20261116.json'))
    args=parser.parse_args()
    if args.worker:worker(args.worker)
    else:measure(args.output,args.rounds)
