"""Real loopback sessions: independent owners, framing, controls and teardown."""
from pathlib import Path
from unittest.mock import patch
import json,socket,struct,sys,tempfile,threading,time,unittest

CORE=Path(__file__).resolve().parents[1];sys.path.insert(0,str(CORE))
from native_local_server import LocalServer,ReplaySession,FrameReader,wire
from build_create_role_probe import records_from_file
from native_dungeon_packets import append_damage_feedback,build_unit_powers
from skill_protocol import build_cast_visual_probe

CANDIDATE=CORE/'player_speed_candidate.dat'
REQUEST=next(body for _,direction,body in records_from_file(CANDIDATE)if direction==1)
ATTRIBUTE=bytes.fromhex('00000020000001bd000001bd0000000000010000034fa0330000903e0000005b')
PING=0x710001;BLOCK=0x710002;ATTR=0x710003;OWNED=0x710004


def packet(mid,value=0):return struct.pack('>III',12,mid,value)


class Owner:
    def __init__(self,created):
        self.thread=threading.get_ident();self.calls=[];self.count=0;self.closed=threading.Event()
        self.blocked=threading.Event();self.release=threading.Event();self.scheduled=[];self.connection=None
        created.append(self)
    def note(self,kind):
        current=threading.get_ident()
        if current!=self.thread:raise AssertionError('handler left its socket-owner thread')
        self.calls.append((kind,current))
    def bind_connection(self,connection):self.note('bind');self.connection=connection
    def handle_request(self,mid,inner):
        self.note('request')
        if mid not in(PING,BLOCK,ATTR,OWNED):return None
        self.count+=1
        if mid==BLOCK:self.blocked.set();self.release.wait(2)
        return [ATTRIBUTE]if mid==ATTR else[packet(mid,self.count)]
    def poll_replies(self):
        self.note('poll');result=self.scheduled[:];self.scheduled.clear();return result
    def send_owned_response(self,connection,response):
        self.note('send')
        if connection is not self.connection:raise AssertionError('foreign response socket')
        if int.from_bytes(response[4:8],'big')!=OWNED:return False
        connection.sendall(wire(response));return True
    def close(self):self.note('close');self.closed.set()


class ConcurrentTransportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.created=[];self.log=Path(self.tmp.name)/'server.jsonl'
        self.server=LocalServer(CANDIDATE,self.log,lambda emit:[Owner(self.created)]).start()
        self.addCleanup(self.server.close)
    def connect(self):
        client=socket.create_connection(('127.0.0.1',self.server.port),timeout=2);client.settimeout(2)
        self.addCleanup(client.close);return client
    def receive(self,client):
        def take(size):
            data=bytearray()
            while len(data)<size:
                part=client.recv(size-len(data))
                if not part:raise AssertionError('connection closed before complete response')
                data.extend(part)
            return bytes(data)
        size=struct.unpack('<I',take(4))[0];return take(size)
    def ping(self,client,mid=PING):
        client.sendall(wire(packet(mid)));return self.receive(client)
    def two(self):
        first=self.connect();self.assertEqual(self.ping(first),packet(PING,1))
        second=self.connect();self.assertEqual(self.ping(second),packet(PING,1))
        self.assertEqual(len(self.created),2)
        self.assertNotEqual(self.created[0].thread,self.created[1].thread)
        return first,second
    def connection_id(self,client):
        peer=client.getsockname()
        with self.server.connections_lock:
            return next(key for key,connection in self.server.connections.items()if connection.getpeername()==peer)
    def events(self):return [json.loads(line)for line in self.log.read_text(encoding='utf8').splitlines()]
    def test_blocked_first_client_does_not_block_second_and_all_handler_calls_keep_owner(self):
        first,second=self.two();a,b=self.created
        first.sendall(wire(packet(BLOCK)));self.assertTrue(a.blocked.wait(1))
        self.assertEqual(self.ping(second,OWNED),packet(OWNED,2))
        self.assertFalse(a.release.is_set());a.release.set()
        self.assertEqual(self.receive(first),packet(BLOCK,2));self.assertEqual(self.ping(first),packet(PING,3))
        self.server.close()
        for owner in(a,b):
            self.assertTrue(owner.closed.is_set());self.assertEqual({tid for _,tid in owner.calls},{owner.thread})
            self.assertNotEqual(owner.thread,self.server.thread.ident)
        self.assertFalse([row for row in self.events()if row['kind']=='connection_error'])
    def test_paused_combat_reader_receives_all_hit_stages_and_keeps_connection(self):
        first=socket.socket();self.addCleanup(first.close);first.settimeout(3)
        first.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,512)
        first.connect(('127.0.0.1',self.server.port))
        self.assertEqual(self.ping(first),packet(PING,1))
        self.created[0].connection.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,1024)
        second=self.connect();self.assertEqual(self.ping(second),packet(PING,1))
        caster=(1<<48)|500;targets=[(2<<48)|i for i in range(100,130)]
        expected=[]
        for phase in range(5):
            hp=1000-(phase+1)*50
            cast=build_cast_visual_probe(18112201,caster,15+phase,routine=0x101,caster_direction=0)
            expected.append(append_damage_feedback(cast,[(actor,50,hp,0)for actor in targets],caster=caster))
            expected.extend(build_unit_powers(actor,hp=(hp,1000))for actor in targets)
        self.created[0].scheduled.extend(expected)
        time.sleep(.85)
        self.assertEqual(self.ping(second),packet(PING,2))
        self.assertEqual([self.receive(first)for _ in expected],expected)
        self.assertEqual(self.ping(first),packet(PING,2))
        self.server.close()
        self.assertFalse([row for row in self.events()if row['kind']=='connection_error'])
    def test_concurrent_replay_cursors_are_independent(self):
        first,second=self.two();expected=ReplaySession(CANDIDATE).respond(REQUEST)
        self.assertTrue(expected)
        for client in(first,second):
            client.sendall(wire(REQUEST));self.assertEqual([self.receive(client)for _ in expected],expected)
        first.sendall(wire(REQUEST));self.assertEqual(self.ping(first),packet(PING,2))
        self.assertEqual(self.ping(second),packet(PING,2))
    def test_exact_echo_permit_from_first_connection_never_authorizes_second(self):
        first,second=self.two();a,b=self.created
        self.assertEqual(self.ping(first,ATTR),ATTRIBUTE)
        second.sendall(ATTRIBUTE);self.assertEqual(second.recv(1024),b'');self.assertTrue(b.closed.wait(1))
        first.sendall(ATTRIBUTE+wire(packet(PING)))
        self.assertEqual(self.receive(first),packet(PING,3));self.assertFalse(a.closed.is_set())
        self.server.close()
        errors=[row for row in self.events()if row['kind']=='connection_error']
        self.assertEqual(len(errors),1);self.assertNotEqual(errors[0]['connection_id'],1)
        echoes=[row for row in self.events()if row['kind']=='native_attribute_echo_ignored']
        self.assertEqual([row['connection_id']for row in echoes],[1])
    def test_close_shuts_every_live_tcp_socket_and_joins_workers_after_owner_close(self):
        first,second=self.two();first.sendall(wire(packet(PING))[:5])
        with self.server.connections_lock:workers=list(self.server.workers.values())
        self.assertEqual(len(workers),2);self.server.close()
        self.assertFalse(self.server.thread.is_alive());self.assertFalse(any(worker.is_alive()for worker in workers))
        self.assertFalse(self.server.connections);self.assertFalse(self.server.control_queues)
        try:self.assertEqual(first.recv(1024),b'')
        except ConnectionResetError as error:
            self.assertEqual(error.winerror,10054)
        self.assertEqual(second.recv(1024),b'')
        self.assertTrue(all(owner.closed.is_set()for owner in self.created))
        rows=self.events();stopped=next(i for i,row in enumerate(rows)if row['kind']=='stopped')
        self.assertEqual(sum(row['kind']=='disconnected'for row in rows[:stopped]),2)
    def test_targeted_controls_execute_once_on_target_owner_and_ambiguous_controls_are_rejected(self):
        first,second=self.two();ids=[self.connection_id(client)for client in(first,second)];seen=[];ready=threading.Event()
        def dispatch(server,session,command):
            owner=session.handlers[0];owner.note('control');seen.append((owner,dict(command)))
            if len(seen)==2:ready.set()
            return [packet(OWNED,int(command['request_id']))]
        with patch('native_skill_test_control.dispatch',side_effect=dispatch):
            commands=[dict(action='send_native',inner_hex=packet(OWNED,99).hex())]
            commands.extend(dict(action='skill_autotest',connection_id=key,request_id=str(i),session='fixture')for i,key in enumerate(ids,1))
            self.server.control_path.write_text(''.join(json.dumps(command)+'\n'for command in commands),encoding='utf8')
            self.assertTrue(ready.wait(1))
            self.assertEqual(self.receive(first),packet(OWNED,1));self.assertEqual(self.receive(second),packet(OWNED,2))
            self.assertTrue(all('connection_id'not in command for _,command in seen))
            self.assertEqual({owner.thread for owner,_ in seen},{owner.thread for owner in self.created})
        self.assertEqual(self.ping(first),packet(PING,2));self.assertEqual(self.ping(second),packet(PING,2))
        self.server.close();rows=self.events()
        self.assertEqual(len([row for row in rows if row['kind']=='control_error']),1)
        self.assertEqual({row['connection_id']for row in rows if row['kind']=='control_response'},set(ids))
    def test_slow_control_does_not_block_another_connections_requests(self):
        first, second = self.two()
        entered = threading.Event()
        release = threading.Event()
        second_control_check = threading.Event()
        first_id = self.connection_id(first)
        second_id = self.connection_id(second)
        take_controls = self.server._take_controls

        def observe_controls(connection_id):
            if connection_id == second_id and entered.is_set():
                second_control_check.set()
            return take_controls(connection_id)

        def dispatch(server, session, command):
            session.handlers[0].note('control')
            entered.set()
            if not release.wait(4):
                raise AssertionError('test did not release control')
            return [packet(OWNED, 42)]

        with patch.object(self.server, '_take_controls', side_effect=observe_controls), patch(
            'native_skill_test_control.dispatch', side_effect=dispatch
        ):
            command = dict(action='skill_autotest', connection_id=first_id, request_id='fixture', session='fixture')
            self.server.control_path.write_text(json.dumps(command) + '\n', encoding='utf8')
            try:
                self.assertTrue(entered.wait(1))
                self.assertTrue(second_control_check.wait(1))
                self.assertEqual(self.ping(second), packet(PING, 2))
            finally:
                release.set()
            self.assertEqual(self.receive(first), packet(OWNED, 42))
        self.assertEqual([kind for kind, _ in self.created[1].calls if kind == 'control'], [])

    def test_slow_first_frame_exposes_second_frames_batch_wait(self):
        client = self.connect()
        self.assertEqual(self.ping(client), packet(PING, 1))
        owner = self.created[0]
        client.sendall(wire(packet(BLOCK)) + wire(packet(PING)))
        try:
            self.assertTrue(owner.blocked.wait(1))
            time.sleep(.11)
        finally:
            owner.release.set()
        self.assertEqual(self.receive(client), packet(BLOCK, 2))
        self.assertEqual(self.receive(client), packet(PING, 3))
        self.server.close()
        slow = [row for row in self.events() if row['kind'] == 'native_request_slow']
        self.assertEqual([row['mid'] for row in slow], [BLOCK, PING])
        self.assertGreaterEqual(slow[1]['batch_queue_ms'], 100)
        self.assertGreaterEqual(slow[1]['decode_to_route_ms'], slow[1]['batch_queue_ms'])
        self.assertGreaterEqual(slow[1]['decode_to_done_ms'], slow[1]['decode_to_route_ms'])

    def test_legacy_single_connection_control_keeps_original_owned_send_and_echo(self):
        client=self.connect();self.ping(client)
        command=dict(action='send_native',inner_hex=ATTRIBUTE.hex())
        self.server.control_path.write_text(json.dumps(command)+'\n',encoding='utf8')
        self.assertEqual(self.receive(client),ATTRIBUTE)
        client.sendall(ATTRIBUTE+wire(packet(PING)));self.assertEqual(self.receive(client),packet(PING,2))
    def test_bad_frame_disconnect_isolated_and_survivor_can_schedule_without_new_input(self):
        first,second=self.two();a,b=self.created
        first.sendall(struct.pack('<I',0));self.assertEqual(first.recv(1024),b'');self.assertTrue(a.closed.wait(1))
        # Queueing mirrors a registry notification; polling/sending remain B-owned.
        b.scheduled.append(packet(OWNED,42));self.assertEqual(self.receive(second),packet(OWNED,42))
        self.assertFalse(b.closed.is_set());self.assertEqual(self.ping(second),packet(PING,2))
    def test_factory_failure_does_not_disconnect_existing_client_or_stop_accepting(self):
        first=self.connect();self.ping(first);factory=self.server.handler_factory
        def fail(emit):raise ValueError('isolated factory failure')
        self.server.handler_factory=fail
        failed=self.connect();self.assertEqual(failed.recv(1024),b'')
        self.assertEqual(self.ping(first),packet(PING,2))
        self.server.handler_factory=factory
        third=self.connect();self.assertEqual(self.ping(third),packet(PING,1))
        self.assertEqual(len(self.created),2);self.assertTrue(self.server.thread.is_alive())
    def test_close_includes_worker_still_initializing_its_handlers(self):
        first=self.connect();self.ping(first);factory=self.server.handler_factory
        initializing=threading.Event();release=threading.Event();errors=[]
        def blocked(emit):
            initializing.set();release.wait(2);return factory(emit)
        self.server.handler_factory=blocked;second=self.connect();self.assertTrue(initializing.wait(1))
        def close():
            try:self.server.close()
            except Exception as error:errors.append(error)
        closer=threading.Thread(target=close);closer.start()
        self.assertTrue(self.server.shutdown.wait(1));self.assertTrue(closer.is_alive())
        release.set();closer.join(2)
        self.assertFalse(closer.is_alive());self.assertEqual(errors,[])
        self.assertEqual(first.recv(1024),b'');self.assertEqual(second.recv(1024),b'')
        self.assertEqual(len(self.created),2);self.assertTrue(all(owner.closed.is_set()for owner in self.created))
        self.assertFalse(any(worker.is_alive()for worker in self.server.workers.values()))


if __name__=='__main__':unittest.main()
