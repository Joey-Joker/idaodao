"""Paid Entry deadlines and the real loopback transport, using temporary stores."""
from pathlib import Path
from types import SimpleNamespace as NS
import contextlib,copy,json,socket,struct,sys,tempfile,threading,time,unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.combat import audit_normal_skill_routes as private
from static.combat import test_entry_world as public
from static import test_career_session_integration as career
from native_local_server import LocalServer,ReplaySession,wire

CANDIDATE=CORE/'player_speed_candidate.dat'
PING=0x710011;ARM=0x710012;DUE=0x710013
def packet(mid):return struct.pack('>II',8,mid)
def receive(client):
    def take(size):
        data=b''
        while len(data)<size:
            part=client.recv(size-len(data))
            if not part:raise AssertionError('peer closed before complete response')
            data+=part
        return data
    return take(struct.unpack('<I',take(4))[0])


class PaidDeadlineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        private.fixture.RuntimeTests.setUpClass();public.WorldEntryTests.setUpClass()
        cls.profiles=private.load_profiles(130)
    def private_case(self):
        profile=copy.deepcopy(self.profiles[13]);profile['_description_semantics_enabled']=True
        c=private.RouteCase(profile);self.addCleanup(c.close)
        c.route(11160401,2);self.assertTrue(c.skills.entry_skills.last_result['accepted'])
        return c
    def public_case(self):
        c=public.WorldEntryTests();c.setUp();self.addCleanup(c.doCleanups)
        c.c.npcs.scene='a'*32;c.f.spawn()
        c.c.profile=copy.deepcopy(self.profiles[13]);c.c.profile['_description_semantics_enabled']=True
        c.skills.update_profile(c.c.profile)
        c.effect.powers.update({i:(v,v)for i,v in enumerate(c.c.profile['powers'])if v>0 or i in(0,1,4)})
        for mob in c.w.state['mobs'].values():
            mob['hp']=c.w.entries[mob['point_id']]['hp']=(700000,700000)
            mob['original_definition']=copy.deepcopy(mob['original_definition'])
            mob['original_definition']['attributes']['nMAX_HP']=700000
        c.route(11160401,2);self.assertTrue(c.skills.entry_skills.last_result['accepted'])
        return c
    def snapshot(self,e,owner,store):
        return (copy.deepcopy(e.pending),copy.deepcopy(e.issued),copy.deepcopy(e.state),
                copy.deepcopy(owner.casts),copy.deepcopy(owner.cooldowns),owner.rng.getstate(),
                copy.deepcopy(store.state),store.path.read_bytes())
    def test_private_paid_future_stage_is_read_only_and_preserves_existing_interval(self):
        c=self.private_case();e=c.skills.entry_skills
        self.assertEqual(e.pending['index'],0);self.assertIsNone(e.next_paid_phase_delay())
        c.r.accepted(e.poll())
        self.assertEqual((e.pending['index'],e.pending['mode']),(0,'default'))
        self.assertAlmostEqual(e.pending['next_at']-c.clock(),1.)
        before=self.snapshot(e,c.r,c.store)
        for _ in range(8):self.assertAlmostEqual(e.next_paid_phase_delay(),1.)
        self.assertEqual(self.snapshot(e,c.r,c.store),before)
        c.clock.advance(.999);self.assertAlmostEqual(e.next_paid_phase_delay(),.001)
        c.clock.advance(.001);self.assertIsNone(e.next_paid_phase_delay())
        c.clock.advance(.001);self.assertIsNone(e.next_paid_phase_delay())
    def test_public_charged_without_accepted_flag_is_included(self):
        c=self.public_case();e=c.skills.entry_skills;cast=c.w.casts[(11160401,2)]
        self.assertTrue(cast['charged']);self.assertNotIn('accepted',cast)
        c.w.accepted(e.poll());self.assertEqual((e.pending['index'],e.pending['mode']),(0,'default'))
        before=self.snapshot(e,c.w,c.f.store)
        self.assertAlmostEqual(e.next_paid_phase_delay(),1.)
        self.assertEqual(self.snapshot(e,c.w,c.f.store),before)
    def test_no_hint_for_wrong_payment_controller_generation_or_owned_channel(self):
        c=self.private_case();e=c.skills.entry_skills;c.r.accepted(e.poll())
        cast=c.r.casts[(11160401,2)]
        for field,value in(('charged',False),('entry_controller',id(e)+1),('entry_generation',e.generation+1)):
            with self.subTest(field=field),patch.dict(cast,{field:value}):self.assertIsNone(e.next_paid_phase_delay())
        with patch.dict(e.pending,{'valid':False}):self.assertIsNone(e.next_paid_phase_delay())
        with patch.dict(e.pending,{'_tangmen_owned':True}):self.assertIsNone(e.next_paid_phase_delay())
        with patch.dict(e.pending,{'index':len(e.pending['plan']['stages'])}):self.assertIsNone(e.next_paid_phase_delay())
        with patch.object(e,'_career_cast_owner',None):self.assertIsNone(e.next_paid_phase_delay())
        e.cancel('test_scene_leave');self.assertIsNone(e.next_paid_phase_delay())
    def test_failed_durable_payment_has_no_hint(self):
        c=public.WorldEntryTests();c.setUp();self.addCleanup(c.doCleanups)
        sid=17102001;row=next(r for r in c.c.profile['resources']['rows']if r['id']==sid);row['costMP']=3
        before=c.f.store.path.read_bytes()
        with patch.object(c.f.store,'_commit',side_effect=OSError('temporary disk failure')):c.route(sid,9)
        self.assertFalse(c.w.casts[(sid,9)]['charged'])
        self.assertIsNone(c.skills.entry_skills.next_paid_phase_delay())
        self.assertEqual(c.f.store.path.read_bytes(),before)
    def test_first_open_with_real_delayed_skill_book_is_included(self):
        from static.learning import test_fashion_delayed_skills as fashion
        fashion.FashionDelayedTests.setUpClass();f=fashion.FashionDelayedTests()
        c,e=f.start();self.addCleanup(f.doCleanups)
        c.profile=copy.deepcopy(c.profile);c.profile['_description_semantics_enabled']=True
        c.c.profile=c.profile;c.skills.update_profile(c.profile)
        c.route(20201837,2)
        self.assertTrue(e.last_result['accepted']);self.assertTrue(c.r.casts[(20201837,2)]['charged'])
        self.assertEqual((e.pending['index'],e.pending['mode']),(0,'open'))
        self.assertEqual(e.pending['plan']['literal_cast_delay_ms'],100)
        before=self.snapshot(e,c.r,c.store)
        self.assertAlmostEqual(e.next_paid_phase_delay(),.1)
        self.assertEqual(self.snapshot(e,c.r,c.store),before)
    def test_fallback_hold_starts_after_first_effective_phase(self):
        c=public.WorldEntryTests();c.setUp();self.addCleanup(c.doCleanups)
        # Keep the target alive so target-defeat cancellation cannot erase the hold.
        for mob in c.w.state['mobs'].values():
            mob['hp']=c.w.entries[mob['point_id']]['hp']=(700000,700000)
            mob['original_definition']=copy.deepcopy(mob['original_definition'])
            mob['original_definition']['attributes']['nMAX_HP']=700000
        e=c.skills.entry_skills;started=c.f.clock.now
        c.route(17101001,90);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(e.pending['next_at'],started)
        c.w.accepted(e.poll())
        self.assertTrue(any(kind=='world_mob_hit'and data['resolved']==17101101
                            for kind,data in c.events))
        self.assertEqual(c.f.clock.now,started)
        self.assertAlmostEqual(e.pending['next_at'],started+.8)
    def test_query_does_not_change_packets_cost_or_damage(self):
        outcomes=[]
        for query in(False,True):
            c=self.private_case();e=c.skills.entry_skills
            for _ in range(6):
                if e.pending is None:break
                if query:e.next_paid_phase_delay()
                c.clock.advance(max(0.,e.pending['next_at']-c.clock())+.00001)
                c.outputs.extend(c.r.accepted(c.skills.poll_replies()))
            outcomes.append((c.outputs,c.store.state.powers,c.r.boss['hp'],c.r.cooldowns))
        self.assertEqual(outcomes[0],outcomes[1])
    def test_coordinator_scene_and_youyu_barriers(self):
        c=self.private_case();e=c.skills.entry_skills;c.r.accepted(e.poll())
        f=career.CareerSessionTests();f.setUp();self.addCleanup(f.tearDown)
        session=f.session;session.scene_ready=True;session.active=[c.skills]
        self.assertAlmostEqual(session.next_skill_poll_delay(),1.)
        session.scene_ready=False;self.assertIsNone(session.next_skill_poll_delay());session.scene_ready=True
        session.fashion_youyu=NS(blocked=True,_reply_iterator=None)
        self.assertIsNone(session.next_skill_poll_delay())
        session.fashion_youyu=NS(blocked=False,_reply_iterator=iter(()))
        self.assertIsNone(session.next_skill_poll_delay())
        session.fashion_youyu=NS(blocked=False,_reply_iterator=None,next_child_poll_delay=lambda:None)
        self.assertAlmostEqual(session.next_skill_poll_delay(),1.)
        session.fashion_youyu.next_child_poll_delay=lambda:.1
        self.assertAlmostEqual(session.next_skill_poll_delay(),.1)
        session.active=[];self.assertIsNone(session.next_skill_poll_delay())


class CoordinatorPollTimingTests(unittest.TestCase):
    def test_slow_poll_emits_through_original_callback_and_preserves_packets(self):
        f=career.CareerSessionTests();f.setUp();self.addCleanup(f.tearDown)
        f.events.clear();packets=[packet(PING)]
        with (patch('career_session.perf_counter',side_effect=(10.,10.125)),
              patch('career_session.thread_time',side_effect=(4.,4.031))):
            actual=f.session._timed_poll('test.skill_poll',lambda:packets)
        self.assertIs(actual,packets)
        self.assertEqual(f.events,[(('career_subpoll_slow',),dict(
            component='test.skill_poll',elapsed_ms=125.,cpu_ms=31.))])


class BlockedDeadlineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.skill_semantics.test_career_sister_image import SisterImageTests
        SisterImageTests.setUpClass()
    def sister(self):
        from static.skill_semantics.test_career_sister_image import SisterImageTests
        f=SisterImageTests();self.addCleanup(f.doCleanups);f.summon();return f
    def unchanged_queries(self,f,e):
        from static.skill_semantics.test_career_team_effects import TeamEffectTests
        _,owner,_=f.target
        if e.pending:TeamEffectTests.advance(f,max(0,e.pending['next_at']-e.clock())+.001)
        before=(copy.deepcopy(e.state),copy.deepcopy(owner.store.state),owner.store.path.read_bytes(),
                owner.rng.getstate(),copy.deepcopy(f.source[1].boss['hp']))
        for _ in range(16):self.assertIsNone(e.next_paid_phase_delay())
        self.assertEqual((e.state,owner.store.state,owner.store.path.read_bytes(),owner.rng.getstate(),f.source[1].boss['hp']),before)
    def test_actual_remote_ack_wait_keeps_expired_deadline_and_state(self):
        import native_career_image_transfer as transfer
        f=self.sister();pending=f.inverse_pending(1191);_,owner,e=f.target
        self.assertTrue(transfer.blocked(e));self.assertIsNone(transfer._ack(pending))
        self.unchanged_queries(f,e)
    def test_actual_inverse_ground_wait_keeps_expired_deadline_and_state(self):
        from static.skill_semantics.test_career_team_effects import TeamEffectTests
        f=self.sister();case,owner,e=f.target;owner.accepted(f.start_cast(11141045,1192)or[])
        for _ in range(20):
            if e.__dict__.get('_xueyi_sister_command_jobs'):break
            TeamEffectTests.advance(f,.05);owner.accepted(case.skills.poll_replies())
        self.assertTrue(e._xueyi_sister_command_jobs)
        self.assertIsNone(next(iter(e._xueyi_sister_command_jobs.values()))['ready'])
        self.unchanged_queries(f,e)


class DeadlineOwner:
    def __init__(self,created,delay):
        self.delay=delay;self.due=None;self.owner=threading.get_ident();self.calls=[]
        self.queried=threading.Event();self.closed=threading.Event();self.sent=[];created.append(self)
    def note(self,kind):
        current=threading.get_ident()
        if current!=self.owner:raise AssertionError('deadline crossed connection owner')
        self.calls.append((kind,current))
    def bind_connection(self,connection):self.note('bind');self.connection=connection
    def handle_request(self,mid,inner):
        self.note('request')
        if mid==ARM:self.due=time.monotonic()+self.delay
        return [packet(mid)]
    def next_skill_poll_delay(self):
        self.note('deadline');self.queried.set()
        if self.due is None:return None
        delay=self.due-time.monotonic();return delay if delay>0 else None
    def poll_replies(self):
        self.note('poll')
        if self.due is not None and time.monotonic()>=self.due:
            self.due=None;return [packet(DUE)]
        return []
    def send_owned_response(self,connection,response):
        self.note('send');self.sent.append((connection,connection.gettimeout(),response));return False
    def close(self):self.note('close');self.closed.set()


class LoopbackDeadlineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.created=[];self.log=Path(self.tmp.name)/'deadline.jsonl'
    def start(self,delay):
        self.server=LocalServer(CANDIDATE,self.log,lambda emit:[DeadlineOwner(self.created,delay)]).start()
        self.addCleanup(self.server.close)
    def connect(self):
        client=socket.create_connection(('127.0.0.1',self.server.port),timeout=2)
        client.settimeout(2);self.addCleanup(client.close);return client
    def ping(self,client,mid=PING):client.sendall(wire(packet(mid)));return receive(client)
    def test_real_future_select_timeout_polls_and_preserves_send_timeout(self):
        self.start(.005)
        import native_local_server as transport
        original=transport.select.select;waits=[]
        def observed(reads,writes,errors,timeout):
            result=original(reads,writes,errors,timeout);waits.append((timeout,bool(result[0])));return result
        with patch.object(transport.select,'select',side_effect=observed):
            client=self.connect();self.assertEqual(self.ping(client,ARM),packet(ARM))
            self.assertEqual(receive(client),packet(DUE))
        self.assertTrue(any(0<delay<.02 and not readable for delay,readable in waits))
        self.assertTrue(all(timeout==transport.RESPONSE_SEND_TIMEOUT for _,timeout,_ in self.created[0].sent))
        client.shutdown(socket.SHUT_WR);self.assertEqual(client.recv(1),b'')
        self.assertTrue(self.created[0].closed.wait(1))
    def test_request_wakes_deadline_wait_and_connection_owners_remain_separate(self):
        self.start(.015)
        import native_local_server as transport
        original=transport.select.select;entered=threading.Event();readable=[]
        def observed(reads,writes,errors,timeout):
            entered.set();result=original(reads,writes,errors,timeout);readable.append(bool(result[0]));return result
        with patch.object(transport.select,'select',side_effect=observed):
            first=self.connect();self.assertEqual(self.ping(first,ARM),packet(ARM))
            self.assertTrue(entered.wait(1));first.sendall(wire(packet(PING)))
            replies=[receive(first),receive(first)]
            self.assertEqual(set(replies),{packet(PING),packet(DUE)})
            second=self.connect();self.assertEqual(self.ping(second),packet(PING))
        self.assertIn(True,readable);self.assertEqual(len(self.created),2)
        self.assertNotEqual(self.created[0].owner,self.created[1].owner)
        self.server.close()
        for owner in self.created:
            self.assertTrue(owner.closed.is_set());self.assertEqual({tid for _,tid in owner.calls},{owner.owner})
            self.assertTrue(all(conn is owner.connection and timeout==transport.RESPONSE_SEND_TIMEOUT
                                for conn,timeout,_ in owner.sent))
    def test_no_or_distant_deadline_keeps_regular_read_wait(self):
        self.start(10.)
        import native_local_server as transport
        original=transport.select.select;waits=[]
        def observed(reads,writes,errors,timeout):
            waits.append(timeout)
            return original(reads,writes,errors,timeout)
        with patch.object(transport.select,'select',side_effect=observed):
            client=self.connect();self.assertEqual(self.ping(client),packet(PING))
            self.assertEqual(self.ping(client,ARM),packet(ARM))
            self.assertEqual(self.ping(client),packet(PING));self.server.close()
        self.assertTrue(waits)
        self.assertTrue(all(timeout==.02 for timeout in waits),waits)
        events=[json.loads(line)for line in self.log.read_text(encoding='utf8').splitlines()]
        self.assertFalse([e for e in events if e['kind']=='connection_error'])

    def test_poll_crossing_future_deadline_wakes_once_without_busy_wait(self):
        import native_local_server as transport

        release = threading.Event()
        two_waits = threading.Event()
        waits = []

        class CrossingOwner(DeadlineOwner):
            crossed = False

            def poll_replies(owner):
                if owner.due is not None and not owner.crossed and time.monotonic() < owner.due:
                    time.sleep(max(0, owner.due - time.monotonic()) + .005)
                    owner.crossed = True
                    return []
                if owner.crossed and not release.is_set():
                    return []
                return super().poll_replies()

        self.server = LocalServer(CANDIDATE, self.log, lambda _emit: [CrossingOwner(self.created, .10)]).start()
        self.addCleanup(self.server.close)
        original_select = transport.select.select

        def observed(reads, writes, errors, timeout):
            owner = self.created[0]
            if owner.crossed and owner.due is not None:
                waits.append(timeout)
                if len(waits) == 2:
                    two_waits.set()
            return original_select(reads, writes, errors, timeout)

        with patch.object(transport.select, 'select', side_effect=observed):
            client = self.connect()
            self.assertEqual(self.ping(client, ARM), packet(ARM))
            self.assertTrue(two_waits.wait(2))
            self.assertEqual(waits[:2], [0., .02])
            self.assertEqual(self.ping(client), packet(PING))
            release.set()
            self.assertEqual(receive(client), packet(DUE))


class TimingObserverTests(unittest.TestCase):
    def test_request_event_records_receive_and_route_wrapper_bounds_dispatch(self):
        from static.skill_semantics.measure_skill_deadline_latency import TimedServer,timed_respond
        with tempfile.TemporaryDirectory(dir=CORE/'static') as folder, contextlib.ExitStack() as cleanup:
            owner=NS(received=None,route_started=None,route_finished=None,first_send=None,done=False)
            server=object.__new__(TimedServer);server.owners=[owner]
            server.lock=threading.Lock();server.log_path=Path(folder)/'timing.jsonl'
            server._log_stream=None;server._log_closed=False
            cleanup.callback(lambda:server._log_stream.close())
            server.emit('request',mid=ARM)
            self.assertIsNotNone(owner.received)
            session=NS(handlers=[owner])
            response=timed_respond(lambda current,inner:['handled'])(session,packet(ARM))
            self.assertEqual(response,['handled'])
            class ResponseSession:
                handlers=[owner]
                def send_owned_response(self,connection,response):return False
                def response_sent(self,connection,response):pass
            sending,receiving=socket.socketpair()
            self.addCleanup(sending.close);self.addCleanup(receiving.close)
            server._send_response(sending,packet(ARM),ResponseSession())
            self.assertEqual(receive(receiving),packet(ARM))
            self.assertLessEqual(owner.received,owner.route_started)
            self.assertLessEqual(owner.route_started,owner.route_finished)
            self.assertLessEqual(owner.route_finished,owner.first_send)

    def test_route_observer_leaves_non_measurement_requests_uninstrumented(self):
        from static.skill_semantics.measure_skill_deadline_latency import timed_respond
        owner=NS(route_started=None,route_finished=None)
        session=NS(handlers=[owner])
        response=timed_respond(lambda current,inner:['handled'])(session,packet(PING))
        self.assertEqual(response,['handled'])
        self.assertIsNone(owner.route_started)
        self.assertIsNone(owner.route_finished)


if __name__=='__main__':unittest.main()
