"""Transport tests use real retained packets and a local test socket only."""
from collections import deque
import json
from pathlib import Path
import socket
import struct
import sys
import tempfile
import threading
import unittest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from native_local_server import FrameReader, LocalServer, ReplaySession, wire
from build_create_role_probe import records_from_file
from knack_protocol import decode_info, info

CANDIDATE = HERE/'player_speed_candidate.dat'
RECORDS = records_from_file(CANDIDATE)
REQUESTS = [b for _,d,b in RECORDS if d==1][:-1]
#CompleteOUTGOING1BD from strict98cf6199497f43a08d6b3972d53dbbdb logs.
#Only its first16B were retained in the incoming framing failure; this fixture
#does not claim that the full32B client echo has already been observed.
ATTRIBUTE_RESPONSE=bytes.fromhex('00000020000001bd000001bd0000000000010000034fa0330000903e0000005b')
INSTANCE_ENTRY_RESPONSE=bytes.fromhex('0000007800003a6a00003a6a00000000000000000000000b000000010000000100000818000000010000081a0000000100000dab000000000000225e00000001000024ac00000001000025fd00000001000026be000000010000290200000000000029600000000100002add000000000000000000000000')
INSTANCE_ENTRY_RESPONSE_SHORT=bytes.fromhex('0000004000003a6a00003a6a0000000000000000000000040000225e00000001000024ac00000001000025fd0000000100002902000000000000000000000000')
# Complete outgoing and bare incoming response retained in 40455ef's error.
CALENDAR_INFO_RESPONSE=bytes.fromhex('0000001000006b0a00006b0a00000000')
# b633会话仅保留裸输入的前16字节；此值为4473行完整服务端响应，不能当作完整客户端回显证据。
STATISTICS_RESPONSE=bytes.fromhex('0000001800001d6c00001d6c00001bb50000000000000000')
# Complete outgoing259B1966 from db87c6041ad246d8aedfa87aab29476a,
# server.jsonl line7273. The incoming failure retained only its first16B;
# this fixture does not claim a complete received echo was observed.
KNACK_INFO_RESPONSE=bytes.fromhex('00000103000019660000196601050000000de8af9de69cace9858de7bdae0001060000c41b0000c4e30000c5ab0000c6730000c73b0000c3530000000de8aebae58991e9858de7bdae0001060000c41a0000c4e20000c5aa0000c6720000c73a0000c3520000000de59ba2e68898e9858de7bdae0001060000c41c0000c4e40000c5ac0000c6740000c73c0000c3540000000ee8af80e8a681e9858de7bdae310000060000c41a0000c4e40000c5ab0000c6720000c73c0000c3520000000ee8af80e8a681e9858de7bdae32000006000000000000000000000000000000000000000000000000000000060121ef0c0121f2f40121f6dc0121fac40121feac01051455')
# 真实错误仅保留前16B；追加8B只用于诊断截断测试，不是完整客户端回显证据。
BARE_1B6D_CANDIDATE=bytes.fromhex('0000001800001b6d00001b6d00002a94')+bytes.fromhex('0102030405060708')
# The live error retained the 16-byte header. The fixture tail is synthetic.
LOGIN_3FA_RESPONSE=struct.pack('>IIII',280,0x3fa,0x3fa,11)+bytes(range(256))+bytes(8)
# 5ee1da87保留完整102字节出站72CF；入站错误只保留相同的前16字节。
VILLA_INFO_RESPONSE=bytes.fromhex('00000066000072cf000072cf0000000000010000034fa031000000000000000000000001730000000000000100010000034fa03100000001000000960000000000000000000000010000000000000001000000010000000001006b0a908b0000000000000000')
# f8fed935切图失败入站保留的完整16B，与断线前发出的空7304权限清理包相同。
VILLA_ACCESS_CLEAR_RESPONSE=bytes.fromhex('00000010000073040000730400000000')
# f4bdcba6出站完整61B；入站错误仅保留相同前16B，不声称已捕获完整回显。
VILLA_WAREHOUSE_RESPONSE=bytes.fromhex('0000003d000072c0000072c0000000000403210000000003000000000bcd0000000003000000000bce0000000003000000000d65000000000300000000')
# e4452141出站完整36B；裸入站错误只保留相同前16B。
VILLA_PROPERTY_RESPONSE=bytes.fromhex('0000002400000da300000da300010000034fa03101001a0000001001000002c4000003e8')



class NativeTransportTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == 'win32', 'Windows offline launcher')
    def test_launcher_freezes_before_allocating_session_callbacks(self):
        import gc
        from types import ModuleType
        from unittest.mock import patch
        from weakref import ref
        import offline_prototype as launcher
        from npc_terrain import TerrainBridge

        if gc.get_freeze_count():
            self.skipTest('requires a fresh startup heap')
        bridges = []

        def start_session(*_):
            self.assertGreater(gc.get_freeze_count(), 0)
            bridge = TerrainBridge()
            bridge.bind(lambda _message: bridge.context)
            bridges.append(ref(bridge))

        try:
            with (patch.object(launcher, 'powershell'),
                  patch.object(launcher, 'sha', return_value=launcher.EXPECTED_EXE),
                  patch('native_autoselect_selection.read_selection', return_value=None),
                  patch.dict(sys.modules, {'frida': ModuleType('frida')}),
                  patch.object(launcher, 'prepare_native_server_catalogs', side_effect=gc.freeze),
                  patch.object(launcher, '_run_session', side_effect=start_session)):
                launcher.run(CANDIDATE, supervisor_pid=1, native_server=True)
            gc.collect(2)
            bridge, = bridges
            self.assertIsNone(bridge())
        finally:
            gc.unfreeze()

    def test_handler_close_is_idempotent_and_one_error_does_not_skip_other_handlers(self):
        calls=[]
        class Bad:
            def close(self):calls.append('bad');raise ValueError('fixture close failure')
        class Good:
            def close(self):calls.append('good')
        session=ReplaySession(CANDIDATE,[Bad(),Good()])
        errors=session.close();self.assertEqual(calls,['bad','good']);self.assertEqual(len(errors),1)
        self.assertEqual(session.close(),[]);self.assertEqual(calls,['bad','good'])

    def test_socket_disconnect_and_bad_frame_close_handlers_on_socket_thread(self):
        for invalid in (False,True):
            with tempfile.TemporaryDirectory(dir=HERE/'static') as folder:
                finished=threading.Event();threads=[];created=[]
                class Handler:
                    def __init__(self):created.append(threading.get_ident())
                    def handle_request(self,*args):return None
                    def close(self):threads.append(threading.get_ident());finished.set()
                server=LocalServer(CANDIDATE,Path(folder)/'server.jsonl',lambda emit:[Handler()]).start()
                try:
                    with socket.create_connection(('127.0.0.1',server.port),timeout=3) as client:
                        self.assertTrue(server.connected.wait(1))
                        if invalid:client.sendall(struct.pack('<I',0))
                    self.assertTrue(finished.wait(2));self.assertEqual(threads,created)
                    self.assertNotEqual(threads,[server.thread.ident])
                finally:server.close()
                self.assertEqual(len(threads),1)
                if invalid:
                    rows=[json.loads(line) for line in (Path(folder)/'server.jsonl').read_text(encoding='utf8').splitlines()]
                    error=next(r for r in rows if r['kind']=='connection_error')
                    self.assertIn('ValueError',error['error']);self.assertIn('in feed',error['traceback'])
                    self.assertIn('native_local_server.py',error['traceback']);self.assertLessEqual(len(error['traceback']),4096)
                    self.assertTrue({'errno','winerror','filename'}<=set(error))

    def test_production_connection_dispatches_fragmented_and_coalesced_frames(self):
        with tempfile.TemporaryDirectory(dir=HERE/'static') as folder:
            dispatched=[];finished=threading.Event()
            class Handler:
                def handle_request(self,mid,inner):
                    dispatched.append(mid)
                    return [struct.pack('>II',8,mid+0x1000)]
                def close(self):finished.set()

            server=LocalServer(CANDIDATE,Path(folder)/'server.jsonl',lambda emit:[Handler()])
            server_end,client=socket.socketpair()
            stream=b''.join(wire(struct.pack('>II',8,mid)) for mid in (0x7a01,0x7a02))
            class ControlledRecv:
                def __init__(self,sock):self.sock=sock;self.calls=0
                def fileno(self):return self.sock.fileno()
                def settimeout(self,value):self.sock.settimeout(value)
                def sendall(self,data):self.sock.sendall(data)
                def recv(self,size):
                    self.calls+=1
                    if self.calls==1:return self.sock.recv(min(size,2))
                    if self.calls==2:
                        remaining=len(stream)-2;chunks=bytearray()
                        while remaining:
                            chunk=self.sock.recv(min(size,remaining))
                            if not chunk:break
                            chunks.extend(chunk);remaining-=len(chunk)
                        return bytes(chunks)
                    return self.sock.recv(size)
                def shutdown(self,how):self.sock.shutdown(how)
                def close(self):self.sock.close()

            connection=ControlledRecv(server_end)
            with server.connections_lock:
                server.connections[1]=connection
                server.control_queues[1]=deque()
            try:
                client.settimeout(3)
                client.sendall(stream)
                client.shutdown(socket.SHUT_WR)
                server._serve_connection(1,connection,('127.0.0.1',1))
                expected=b''.join(wire(struct.pack('>II',8,mid+0x1000)) for mid in (0x7a01,0x7a02))
                received=bytearray()
                while chunk:=client.recv(65536):received.extend(chunk)
                self.assertEqual(bytes(received),expected)
                self.assertEqual(dispatched,[0x7a01,0x7a02])
                self.assertEqual(connection.calls,3)
                self.assertNotIn(1,server.connections)
                self.assertNotIn(1,server.control_queues)
            finally:
                client.close();server.close()
            self.assertTrue(finished.wait(2))

    def test_every_split_of_real_login_create_enter_stream(self):
        data = b''.join(wire(b) for b in REQUESTS)
        for split in range(len(data)+1):
            reader = FrameReader()
            self.assertEqual(reader.feed(data[:split])+reader.feed(data[split:]), REQUESTS)
            self.assertFalse(reader.pending)

    def test_invalid_lengths_do_not_accumulate_unbounded(self):
        for size in (0,7,1024*1024+1,0xffffffff):
            with self.assertRaises(ValueError):
                FrameReader().feed(struct.pack('<I',size))
        with self.assertRaises(ValueError):
            FrameReader().feed(struct.pack('<I',8)+struct.pack('>II',7,0x320))

    def test_1b6d_diagnostic_retains_at_most_24_received_bytes_and_rejects(self):
        for options in ({},dict(allow_npc_stop_echo=True,allow_attribute_echo=True,allow_instance_entry_echo=True,
                               allow_calendar_info_echo=True,allow_knack_info_echo=True,allow_statistics_echo=True)):
            for raw in (BARE_1B6D_CANDIDATE[:16],BARE_1B6D_CANDIDATE[:20],BARE_1B6D_CANDIDATE,
                        BARE_1B6D_CANDIDATE+wire(REQUESTS[0])):
                with self.subTest(options=options,length=len(raw)):
                    echoes=[];reader=FrameReader(on_echo=echoes.append,**options)
                    reader.note_response(BARE_1B6D_CANDIDATE)
                    with self.assertRaises(ValueError) as raised:reader.feed(raw)
                    self.assertEqual(str(raised.exception),'Native raw frame length outside bounds: 402653184 prefix='+raw[:24].hex())
                    self.assertEqual(reader.pending,raw);self.assertEqual(echoes,[])

    def test_1b6d_diagnostic_requires_exact_fixed_header_and_preserves_other_limits(self):
        for offset in (3,7,11):
            raw=bytearray(BARE_1B6D_CANDIDATE);raw[offset]^=1
            with self.subTest(offset=offset):
                with self.assertRaises(ValueError) as raised:FrameReader().feed(raw)
                self.assertEqual(str(raised.exception).split(' prefix=')[1],raw[:16].hex())
        for candidate,limit in ((ATTRIBUTE_RESPONSE,32),(STATISTICS_RESPONSE,24)):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError) as raised:FrameReader().feed(candidate+wire(REQUESTS[0]))
                self.assertEqual(str(raised.exception).split(' prefix=')[1],candidate[:limit].hex())

    def test_1b6d_wrapped_candidate_keeps_strict_le_outer_and_matching_inner_lengths(self):
        stream=wire(BARE_1B6D_CANDIDATE)
        for split in range(len(stream)+1):
            reader=FrameReader()
            self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]),[BARE_1B6D_CANDIDATE])
            self.assertFalse(reader.pending)
        with self.assertRaisesRegex(ValueError,'^Native raw frame length outside bounds: 402653184 prefix='):
            FrameReader().feed(struct.pack('>I',24)+BARE_1B6D_CANDIDATE)
        with self.assertRaisesRegex(ValueError,'^Native inner length mismatch$'):
            FrameReader().feed(struct.pack('<I',24)+struct.pack('>I',23)+BARE_1B6D_CANDIDATE[4:])

    def test_exact_observed_npc_stop_echo_does_not_eat_next_request(self):
        stop=bytes.fromhex('000000180000000b0000000b00027df56fd4f52f3fa40166')
        request=REQUESTS[0];stream=stop+wire(request)
        for split in range(len(stream)+1):
            echoed=[];reader=FrameReader(allow_npc_stop_echo=True,on_echo=echoed.append)
            reader.note_response(stop)
            self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]),[request])
            self.assertEqual(echoed,[stop]);self.assertFalse(reader.pending)
        for reader in (FrameReader(),FrameReader(allow_npc_stop_echo=True)):
            with self.assertRaises(ValueError):reader.feed(stop)
        reader=FrameReader(allow_npc_stop_echo=True);reader.note_response(stop)
        with self.assertRaises(ValueError):reader.feed(stop[:-1]+bytes([stop[-1]^1]))
        reader=FrameReader(allow_npc_stop_echo=True);reader.note_response(stop)
        self.assertEqual(reader.feed(stop),[])
        with self.assertRaises(ValueError):reader.feed(stop)

    def test_login_3fa_echo_is_exact_connection_local_and_consumed_once(self):
        request=REQUESTS[0]
        stream=LOGIN_3FA_RESPONSE+wire(request)
        for split in range(len(stream)+1):
            echoes=[]
            reader=FrameReader(allow_login_3fa_echo=True,on_echo=echoes.append)
            reader.note_response(LOGIN_3FA_RESPONSE)
            self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]),[request])
            self.assertEqual(echoes,[LOGIN_3FA_RESPONSE])
            self.assertFalse(reader.pending)
        with self.assertRaises(ValueError):reader.feed(LOGIN_3FA_RESPONSE)

        reader=FrameReader(allow_login_3fa_echo=True)
        reader.note_response(LOGIN_3FA_RESPONSE)
        with self.assertRaises(ValueError):FrameReader(allow_login_3fa_echo=True).feed(LOGIN_3FA_RESPONSE)
        self.assertEqual(reader.feed(wire(LOGIN_3FA_RESPONSE)),[LOGIN_3FA_RESPONSE])
        self.assertEqual(reader.feed(LOGIN_3FA_RESPONSE[:16]),[])
        self.assertEqual(reader.pending,LOGIN_3FA_RESPONSE[:16])
        with self.assertRaises(ValueError):reader.feed(LOGIN_3FA_RESPONSE[16:-1]+b'\x01')

    def test_real_socket_login_3fa_echo_keeps_login_requests_routable(self):
        seen=[]
        request=struct.pack('>II',8,0x3f9)
        next_request=struct.pack('>II',8,0x2222)
        next_reply=struct.pack('>III',12,0x2223,0x2223)

        class Handler:
            def handle_request(self,mid,inner):
                seen.append(mid)
                return [LOGIN_3FA_RESPONSE] if mid==0x3f9 else [next_reply]

        with tempfile.TemporaryDirectory(dir=HERE/'static') as folder:
            log=Path(folder)/'login-3fa.server.jsonl'
            server=LocalServer(CANDIDATE,log,lambda emit:[Handler()]).start()
            try:
                with socket.create_connection(('127.0.0.1',server.port),timeout=3) as client:
                    reader=FrameReader()
                    for data,expected in ((wire(request),LOGIN_3FA_RESPONSE),
                            (LOGIN_3FA_RESPONSE+wire(next_request),next_reply)):
                        client.sendall(data)
                        frames=[]
                        while not frames:
                            chunk=client.recv(4096)
                            self.assertTrue(chunk)
                            frames.extend(reader.feed(chunk))
                        self.assertEqual(frames,[expected])
            finally:
                server.close()
            self.assertEqual(seen,[0x3f9,0x2222])
            events=[json.loads(line) for line in log.read_text(encoding='utf8').splitlines()]
            echoes=[(row['mid'],row['length']) for row in events if row['kind']=='native_login_3fa_echo_ignored']
            self.assertEqual(echoes,[(0x3fa,280)])
            self.assertFalse([row for row in events if row['kind']=='connection_error'])

    def test_empty_rank_echo_on_scene_change_requires_one_matching_send(self):
        from native_ranking_effigy import build_info_response
        reply = build_info_response()
        req = REQUESTS[0]
        for split in range(1,len(reply)+1):
            seen = []
            reader = FrameReader(allow_rank_info_echo=True,on_echo=seen.append)
            reader.note_response(reply)
            self.assertEqual(reader.feed(reply[:split]),[])
            self.assertEqual(reader.feed(reply[split:]+wire(req)),[req])
            self.assertEqual(seen,[reply])
            with self.assertRaises(ValueError):
                reader.feed(reply)
        error = build_info_response(result=1)
        for enabled,sent,received in ((False,reply,reply),(True,None,reply),
                                      (True,reply,error),(True,error,error)):
            reader = FrameReader(allow_rank_info_echo=enabled)
            if sent:
                reader.note_response(sent)
            with self.assertRaises(ValueError):
                reader.feed(received)

    def test_manor_info_echo_is_exact_and_keeps_following_requests(self):
        manor=struct.pack('>IIII',186,0x5018,0x5018,0)+bytes(range(170))
        stream=manor+wire(REQUESTS[0])
        for split in range(len(stream)+1):
            echoes=[];reader=FrameReader(allow_manor_info_echo=True,on_echo=echoes.append)
            reader.note_response(manor)
            self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]),[REQUESTS[0]])
            self.assertEqual(echoes,[manor])
            self.assertFalse(reader.pending)
        with self.assertRaises(ValueError):reader.feed(manor)

        reader=FrameReader(allow_manor_info_echo=True);reader.note_response(manor)
        self.assertEqual(reader.feed(wire(manor)),[manor])
        self.assertEqual(reader.feed(manor[:16]),[])
        with self.assertRaises(ValueError):reader.feed(manor[16:-1]+b'\x00')
        with self.assertRaises(ValueError):FrameReader(allow_manor_info_echo=True).feed(manor)

    def test_villa_info_echo_requires_full_same_connection_response_and_is_one_shot(self):
        self.assertEqual(len(VILLA_INFO_RESPONSE),102)
        request=REQUESTS[0]
        stream=VILLA_INFO_RESPONSE+wire(request)
        for split in range(len(stream)+1):
            echoes=[];reader=FrameReader(allow_instance_entry_echo=True,on_echo=echoes.append)
            reader.note_response(VILLA_INFO_RESPONSE)
            self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]),[request])
            self.assertEqual(echoes,[VILLA_INFO_RESPONSE]);self.assertFalse(reader.pending)
        with self.assertRaises(ValueError):reader.feed(VILLA_INFO_RESPONSE)
        for reader in (FrameReader(),FrameReader(allow_instance_entry_echo=True)):
            with self.assertRaises(ValueError):reader.feed(VILLA_INFO_RESPONSE)
        for offset in (3,7,11,16,101):
            raw=bytearray(VILLA_INFO_RESPONSE);raw[offset]^=1
            reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(VILLA_INFO_RESPONSE)
            with self.subTest(offset=offset),self.assertRaises(ValueError):reader.feed(raw)
        reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(VILLA_INFO_RESPONSE)
        self.assertEqual(reader.feed(VILLA_INFO_RESPONSE[:16]),[])
        self.assertEqual(reader.pending,VILLA_INFO_RESPONSE[:16])
        self.assertEqual(reader.feed(VILLA_INFO_RESPONSE[16:]),[])
        self.assertFalse(reader.pending)
        for cutoff in (16,51,101):
            reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(VILLA_INFO_RESPONSE)
            with self.subTest(cutoff=cutoff),self.assertRaises(ValueError):
                reader.feed(VILLA_INFO_RESPONSE[:cutoff]+wire(request))
        reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(VILLA_INFO_RESPONSE)
        self.assertEqual(reader.feed(wire(VILLA_INFO_RESPONSE)),[VILLA_INFO_RESPONSE])

    def test_real_socket_villa_info_echo_preserves_entry_request_dispatch(self):
        seen=[]
        request=struct.pack('>II',8,0x72ce)
        next_request=struct.pack('>II',8,0x72c6)
        next_reply=struct.pack('>III',12,0x72c7,0x72c7)

        class Handler:
            def handle_request(self,mid,inner):
                seen.append(mid)
                return [VILLA_INFO_RESPONSE] if mid==0x72ce else [next_reply]

        with tempfile.TemporaryDirectory(dir=HERE/'static') as folder:
            log=Path(folder)/'villa-info.server.jsonl'
            server=LocalServer(CANDIDATE,log,lambda emit:[Handler()]).start()
            try:
                with socket.create_connection(('127.0.0.1',server.port),timeout=3) as client:
                    reader=FrameReader()
                    for data,expected in ((wire(request),VILLA_INFO_RESPONSE),
                            (VILLA_INFO_RESPONSE+wire(next_request),next_reply)):
                        client.sendall(data);frames=[]
                        while not frames:
                            chunk=client.recv(4096);self.assertTrue(chunk)
                            frames.extend(reader.feed(chunk))
                        self.assertEqual(frames,[expected])
            finally:server.close()
            self.assertEqual(seen,[0x72ce,0x72c6])
            events=[json.loads(line) for line in log.read_text(encoding='utf8').splitlines()]
            echoes=[(row['mid'],row['length']) for row in events if row['kind']=='native_instance_entry_echo_ignored']
            self.assertEqual(echoes,[(0x72cf,102)])
            self.assertFalse([row for row in events if row['kind']=='connection_error'])

    def test_villa_access_clear_echo_requires_sent_exact_empty_response_once(self):
        request=REQUESTS[0];response=VILLA_ACCESS_CLEAR_RESPONSE
        for split in range(len(response)+len(wire(request))+1):
            echoes=[];reader=FrameReader(allow_instance_entry_echo=True,on_echo=echoes.append)
            reader.note_response(response);stream=response+wire(request)
            self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]),[request])
            self.assertEqual(echoes,[response]);self.assertFalse(reader.pending)
        with self.assertRaises(ValueError):reader.feed(response)
        for reader in (FrameReader(),FrameReader(allow_instance_entry_echo=True)):
            with self.assertRaises(ValueError):reader.feed(response)
        first=FrameReader(allow_instance_entry_echo=True);first.note_response(response)
        with self.assertRaises(ValueError):FrameReader(allow_instance_entry_echo=True).feed(response)
        for offset in range(len(response)):
            mutated=bytearray(response);mutated[offset]^=1
            reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(response)
            with self.subTest(offset=offset),self.assertRaises(ValueError):reader.feed(mutated)
        for cutoff in range(4,len(response)):
            reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(response)
            self.assertEqual(reader.feed(response[:cutoff]),[])
            with self.subTest(cutoff=cutoff),self.assertRaises(ValueError):reader.feed(wire(request))
        nonempty=struct.pack('>IIII',16,0x7304,0x7304,1)
        reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(nonempty)
        with self.assertRaises(ValueError):reader.feed(nonempty)
        reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(response)
        self.assertEqual(reader.feed(wire(response)),[response])
        self.assertEqual(reader.feed(response),[])
        with self.assertRaises(ValueError):reader.feed(response)

    def test_real_socket_villa_access_clear_echo_preserves_return_dispatch(self):
        seen=[];request=struct.pack('>II',8,0x72ce);next_request=struct.pack('>II',8,0x537c)
        next_reply=struct.pack('>III',12,0x537d,0x537d)
        class Handler:
            def handle_request(self,mid,inner):
                seen.append(mid)
                return [VILLA_ACCESS_CLEAR_RESPONSE] if mid==0x72ce else [next_reply]
        with tempfile.TemporaryDirectory(dir=HERE/'static') as folder:
            log=Path(folder)/'villa-access-clear.server.jsonl'
            server=LocalServer(CANDIDATE,log,lambda emit:[Handler()]).start()
            try:
                with socket.create_connection(('127.0.0.1',server.port),timeout=3) as client:
                    reader=FrameReader()
                    for data,expected in ((wire(request),VILLA_ACCESS_CLEAR_RESPONSE),
                            (VILLA_ACCESS_CLEAR_RESPONSE+wire(next_request),next_reply)):
                        client.sendall(data);frames=[]
                        while not frames:
                            chunk=client.recv(4096);self.assertTrue(chunk)
                            frames.extend(reader.feed(chunk))
                        self.assertEqual(frames,[expected])
            finally:server.close()
            self.assertEqual(seen,[0x72ce,0x537c])
            events=[json.loads(line) for line in log.read_text(encoding='utf8').splitlines()]
            self.assertEqual([(row['mid'],row['length']) for row in events
                if row['kind']=='native_instance_entry_echo_ignored'],[(0x7304,16)])
            self.assertFalse([row for row in events if row['kind']=='connection_error'])

    def test_villa_warehouse_echo_requires_sent_exact_61_byte_response_once(self):
        request=REQUESTS[0];response=VILLA_WAREHOUSE_RESPONSE
        self.assertEqual(len(response),61)
        for split in range(len(response)+len(wire(request))+1):
            echoes=[];reader=FrameReader(allow_instance_entry_echo=True,on_echo=echoes.append)
            reader.note_response(response);stream=response+wire(request)
            self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]),[request])
            self.assertEqual(echoes,[response]);self.assertFalse(reader.pending)
        with self.assertRaises(ValueError):reader.feed(response)
        for reader in (FrameReader(),FrameReader(allow_instance_entry_echo=True)):
            with self.assertRaises(ValueError):reader.feed(response)
        first=FrameReader(allow_instance_entry_echo=True);first.note_response(response)
        with self.assertRaises(ValueError):FrameReader(allow_instance_entry_echo=True).feed(response)
        for offset in range(len(response)):
            mutated=bytearray(response);mutated[offset]^=1
            reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(response)
            with self.subTest(offset=offset),self.assertRaises(ValueError):reader.feed(mutated)
        for cutoff in range(4,len(response)):
            reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(response)
            self.assertEqual(reader.feed(response[:cutoff]),[])
            with self.subTest(cutoff=cutoff),self.assertRaises(ValueError):reader.feed(wire(request))
        short=struct.pack('>III',13,0x72c0,0x72c0)+bytes(1)
        reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(short)
        with self.assertRaises(ValueError):reader.feed(short)
        reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(response)
        self.assertEqual(reader.feed(wire(response)),[response])
        self.assertEqual(reader.feed(response),[])
        with self.assertRaises(ValueError):reader.feed(response)

    def test_real_socket_villa_warehouse_echo_preserves_entry_dispatch(self):
        seen=[];request=struct.pack('>II',8,0x72bf);next_request=struct.pack('>II',8,0x72ce)
        class Handler:
            def handle_request(self,mid,inner):
                seen.append(mid)
                return [VILLA_WAREHOUSE_RESPONSE] if mid==0x72bf else [VILLA_INFO_RESPONSE]
        with tempfile.TemporaryDirectory(dir=HERE/'static') as folder:
            log=Path(folder)/'villa-warehouse.server.jsonl'
            server=LocalServer(CANDIDATE,log,lambda emit:[Handler()]).start()
            try:
                with socket.create_connection(('127.0.0.1',server.port),timeout=3) as client:
                    reader=FrameReader()
                    for data,expected in ((wire(request),VILLA_WAREHOUSE_RESPONSE),
                            (VILLA_WAREHOUSE_RESPONSE+wire(next_request),VILLA_INFO_RESPONSE)):
                        client.sendall(data);frames=[]
                        while not frames:
                            chunk=client.recv(4096);self.assertTrue(chunk)
                            frames.extend(reader.feed(chunk))
                        self.assertEqual(frames,[expected])
            finally:server.close()
            self.assertEqual(seen,[0x72bf,0x72ce])
            events=[json.loads(line) for line in log.read_text(encoding='utf8').splitlines()]
            self.assertEqual([(row['mid'],row['length']) for row in events
                if row['kind']=='native_instance_entry_echo_ignored'],[(0x72c0,61)])
            self.assertFalse([row for row in events if row['kind']=='connection_error'])

    def test_villa_property_echo_requires_sent_exact_36_byte_response_once(self):
        request=REQUESTS[0];response=VILLA_PROPERTY_RESPONSE
        self.assertEqual(len(response),36)
        for split in range(len(response)+len(wire(request))+1):
            echoes=[];reader=FrameReader(allow_instance_entry_echo=True,on_echo=echoes.append)
            reader.note_response(response);stream=response+wire(request)
            self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]),[request])
            self.assertEqual(echoes,[response]);self.assertFalse(reader.pending)
        with self.assertRaises(ValueError):reader.feed(response)
        disabled=FrameReader();disabled.note_response(response)
        for reader in (disabled,FrameReader(allow_instance_entry_echo=True)):
            with self.assertRaises(ValueError):reader.feed(response)
        first=FrameReader(allow_instance_entry_echo=True);first.note_response(response)
        with self.assertRaises(ValueError):FrameReader(allow_instance_entry_echo=True).feed(response)
        for offset in range(len(response)):
            mutated=bytearray(response);mutated[offset]^=1
            reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(response)
            with self.subTest(offset=offset),self.assertRaises(ValueError):reader.feed(mutated)
        for cutoff in range(4,len(response)):
            reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(response)
            self.assertEqual(reader.feed(response[:cutoff]),[])
            with self.subTest(cutoff=cutoff),self.assertRaises(ValueError):reader.feed(wire(request))
        short=struct.pack('>III',32,0xda3,0xda3)+bytes(20)
        reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(short)
        with self.assertRaises(ValueError):reader.feed(short)
        reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(response)
        self.assertEqual(reader.feed(wire(response)),[response])
        self.assertEqual(reader.feed(response),[])
        with self.assertRaises(ValueError):reader.feed(response)
        reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(response)
        for index in range(32):reader.note_response(response[:-4]+struct.pack('>I',index))
        self.assertEqual(len(reader.recent_sent_echoes),32)
        with self.assertRaises(ValueError):reader.feed(response)

    def test_real_socket_villa_property_echo_preserves_next_request(self):
        seen=[];request=struct.pack('>II',8,0x72bf);next_request=struct.pack('>II',8,0x72ce)
        class Handler:
            def handle_request(self,mid,inner):
                seen.append(mid)
                return [VILLA_PROPERTY_RESPONSE] if mid==0x72bf else [VILLA_INFO_RESPONSE]
        with tempfile.TemporaryDirectory(dir=HERE/'static') as folder:
            log=Path(folder)/'villa-property.server.jsonl'
            server=LocalServer(CANDIDATE,log,lambda emit:[Handler()]).start()
            try:
                with socket.create_connection(('127.0.0.1',server.port),timeout=3) as client:
                    reader=FrameReader()
                    for data,expected in ((wire(request),VILLA_PROPERTY_RESPONSE),
                            (VILLA_PROPERTY_RESPONSE+wire(next_request),VILLA_INFO_RESPONSE)):
                        client.sendall(data);frames=[]
                        while not frames:
                            chunk=client.recv(4096);self.assertTrue(chunk)
                            frames.extend(reader.feed(chunk))
                        self.assertEqual(frames,[expected])
            finally:server.close()
            self.assertEqual(seen,[0x72bf,0x72ce])
            events=[json.loads(line) for line in log.read_text(encoding='utf8').splitlines()]
            self.assertEqual([(row['mid'],row['length']) for row in events
                if row['kind']=='native_property_update_echo_ignored'],[(0xda3,36)])
            self.assertFalse([row for row in events if row['kind']=='connection_error'])

    def test_prospective_exact_attribute_echo_all_splits_coalesced_request_and_once(self):
        self.assertEqual(len(ATTRIBUTE_RESPONSE),32)
        self.assertEqual(ATTRIBUTE_RESPONSE[:16].hex(),'00000020000001bd000001bd00000000')
        request=REQUESTS[0];stream=ATTRIBUTE_RESPONSE+wire(request)
        for split in range(len(stream)+1):
            echoes=[];reader=FrameReader(allow_attribute_echo=True,on_echo=echoes.append)
            reader.note_response(ATTRIBUTE_RESPONSE)
            self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]),[request])
            self.assertEqual(echoes,[ATTRIBUTE_RESPONSE]);self.assertFalse(reader.pending)
        reader=FrameReader(allow_attribute_echo=True);reader.note_response(ATTRIBUTE_RESPONSE)
        self.assertEqual(reader.feed(ATTRIBUTE_RESPONSE),[])
        with self.assertRaises(ValueError):reader.feed(ATTRIBUTE_RESPONSE)
        reader=FrameReader(allow_attribute_echo=True);reader.note_response(ATTRIBUTE_RESPONSE)
        out=[]
        for byte in ATTRIBUTE_RESPONSE+wire(request):out.extend(reader.feed(bytes([byte])))
        self.assertEqual(out,[request]);self.assertFalse(reader.pending)

    def test_instance_entry_echo_requires_full_same_connection_response_and_is_one_shot(self):
        request=REQUESTS[0]
        self.assertEqual((len(INSTANCE_ENTRY_RESPONSE),len(INSTANCE_ENTRY_RESPONSE_SHORT)),(120,64))
        villa_loaded=struct.pack('>IIII',16,0x5fb,0x5fb,0)
        for response in (INSTANCE_ENTRY_RESPONSE,INSTANCE_ENTRY_RESPONSE_SHORT,villa_loaded):
            stream=response+wire(request)
            for split in range(len(stream)+1):
                echoes=[];reader=FrameReader(allow_instance_entry_echo=True,on_echo=echoes.append)
                reader.note_response(response)
                self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]),[request])
                self.assertEqual(echoes,[response]);self.assertFalse(reader.pending)
            reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(response)
            self.assertEqual(reader.feed(response),[])
            with self.assertRaises(ValueError):reader.feed(response)
            reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(response)
            self.assertEqual(reader.feed(wire(response)),[response])
        for reader in (FrameReader(),FrameReader(allow_instance_entry_echo=True)):
            with self.assertRaises(ValueError):reader.feed(INSTANCE_ENTRY_RESPONSE)
        first=FrameReader(allow_instance_entry_echo=True);second=FrameReader(allow_instance_entry_echo=True)
        first.note_response(INSTANCE_ENTRY_RESPONSE)
        with self.assertRaises(ValueError):second.feed(INSTANCE_ENTRY_RESPONSE)
        for offset in (3,7,11,119):
            raw=bytearray(INSTANCE_ENTRY_RESPONSE);raw[offset]^=1
            reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(INSTANCE_ENTRY_RESPONSE)
            with self.subTest(offset=offset),self.assertRaises(ValueError):reader.feed(raw)
        for offset in (3,7,11,15):
            raw=bytearray(villa_loaded);raw[offset]^=1
            reader=FrameReader(allow_instance_entry_echo=True);reader.note_response(villa_loaded)
            with self.subTest(offset=offset),self.assertRaises(ValueError):reader.feed(raw)
        for reader in (FrameReader(),FrameReader(allow_instance_entry_echo=True)):
            with self.assertRaises(ValueError):reader.feed(villa_loaded)

    def test_attribute_echo_requires_optin_same_connection_exact_header_selector_and_body(self):
        for reader in (FrameReader(),FrameReader(allow_npc_stop_echo=True),FrameReader(allow_attribute_echo=True)):
            if not reader.allow_attribute_echo:reader.note_response(ATTRIBUTE_RESPONSE)
            with self.assertRaises(ValueError):reader.feed(ATTRIBUTE_RESPONSE)
        first=FrameReader(allow_attribute_echo=True);second=FrameReader(allow_attribute_echo=True)
        first.note_response(ATTRIBUTE_RESPONSE)
        with self.assertRaises(ValueError):second.feed(ATTRIBUTE_RESPONSE)
        for offset,value in ((3,31),(7,0xbe),(11,0xbe),(31,ATTRIBUTE_RESPONSE[-1]^1)):
            raw=bytearray(ATTRIBUTE_RESPONSE);raw[offset]=value
            reader=FrameReader(allow_attribute_echo=True);reader.note_response(ATTRIBUTE_RESPONSE)
            with self.subTest(offset=offset),self.assertRaises(ValueError):reader.feed(raw)
        for offset,value in ((3,31),(7,0xbe),(11,0xbe)):
            raw=bytearray(ATTRIBUTE_RESPONSE);raw[offset]=value
            reader=FrameReader(allow_attribute_echo=True);reader.note_response(raw)
            self.assertFalse(reader.recent_attribute_echoes)
            with self.assertRaises(ValueError):reader.feed(raw)
        reader=FrameReader(allow_attribute_echo=True);reader.note_response(ATTRIBUTE_RESPONSE)
        with self.assertRaises(ValueError):reader.feed(b'junk'+ATTRIBUTE_RESPONSE+wire(REQUESTS[0]))
        reader=FrameReader(allow_attribute_echo=True);reader.note_response(ATTRIBUTE_RESPONSE)
        self.assertEqual(reader.feed(wire(ATTRIBUTE_RESPONSE)),[ATTRIBUTE_RESPONSE]) #Wrapped frames retain the original contract.

    def test_observed_calendar_info_echo_all_splits_coalesced_request_and_once(self):
        request=REQUESTS[0];stream=CALENDAR_INFO_RESPONSE+wire(request)
        for split in range(len(stream)+1):
            echoes=[];reader=FrameReader(allow_calendar_info_echo=True,on_echo=echoes.append)
            reader.note_response(CALENDAR_INFO_RESPONSE)
            self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]),[request])
            self.assertEqual(echoes,[CALENDAR_INFO_RESPONSE]);self.assertFalse(reader.pending)
        reader=FrameReader(allow_calendar_info_echo=True);reader.note_response(CALENDAR_INFO_RESPONSE)
        self.assertEqual(reader.feed(CALENDAR_INFO_RESPONSE),[])
        with self.assertRaises(ValueError):reader.feed(CALENDAR_INFO_RESPONSE)
        reader=FrameReader(allow_calendar_info_echo=True);reader.note_response(CALENDAR_INFO_RESPONSE)
        out=[]
        for byte in stream:out.extend(reader.feed(bytes([byte])))
        self.assertEqual(out,[request]);self.assertFalse(reader.pending)
        reader=FrameReader(allow_calendar_info_echo=True);reader.note_response(CALENDAR_INFO_RESPONSE)
        self.assertEqual(reader.feed(wire(CALENDAR_INFO_RESPONSE)),[CALENDAR_INFO_RESPONSE])
        self.assertEqual(list(reader.recent_calendar_info_echoes),[CALENDAR_INFO_RESPONSE])

    def test_calendar_info_echo_requires_optin_exact_empty_response_and_same_connection(self):
        for reader in (FrameReader(),FrameReader(allow_calendar_info_echo=True),
                       FrameReader(allow_npc_stop_echo=True,allow_attribute_echo=True,allow_instance_entry_echo=True)):
            if not reader.allow_calendar_info_echo:reader.note_response(CALENDAR_INFO_RESPONSE)
            with self.assertRaises(ValueError):reader.feed(CALENDAR_INFO_RESPONSE)
        first=FrameReader(allow_calendar_info_echo=True);second=FrameReader(allow_calendar_info_echo=True)
        first.note_response(CALENDAR_INFO_RESPONSE)
        with self.assertRaises(ValueError):second.feed(CALENDAR_INFO_RESPONSE)
        for offset in (3,7,11,15):
            raw=bytearray(CALENDAR_INFO_RESPONSE);raw[offset]^=1
            reader=FrameReader(allow_calendar_info_echo=True);reader.note_response(CALENDAR_INFO_RESPONSE)
            with self.subTest(offset=offset),self.assertRaises(ValueError):reader.feed(raw)
            reader=FrameReader(allow_calendar_info_echo=True);reader.note_response(raw)
            self.assertFalse(reader.recent_calendar_info_echoes)
        reader=FrameReader(allow_calendar_info_echo=True);reader.note_response(CALENDAR_INFO_RESPONSE)
        with self.assertRaises(ValueError):reader.feed(b'junk'+CALENDAR_INFO_RESPONSE+wire(REQUESTS[0]))

    def test_prospective_knack_info_echo_all_splits_coalesced_request_and_once(self):
        self.assertEqual(len(KNACK_INFO_RESPONSE),259)
        self.assertEqual(KNACK_INFO_RESPONSE[:16].hex(),'00000103000019660000196601050000')
        request=REQUESTS[0];stream=KNACK_INFO_RESPONSE+wire(request)
        for split in range(len(stream)+1):
            echoes=[];reader=FrameReader(allow_knack_info_echo=True,on_echo=echoes.append)
            reader.note_response(KNACK_INFO_RESPONSE)
            self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]),[request])
            self.assertEqual(echoes,[KNACK_INFO_RESPONSE]);self.assertFalse(reader.pending)
        echoes=[];reader=FrameReader(allow_knack_info_echo=True,on_echo=echoes.append)
        reader.note_response(KNACK_INFO_RESPONSE)
        self.assertEqual(reader.feed(KNACK_INFO_RESPONSE[:16]),[])
        self.assertEqual(reader.pending,KNACK_INFO_RESPONSE[:16]);self.assertEqual(echoes,[])
        self.assertEqual(reader.feed(KNACK_INFO_RESPONSE[16:]),[])
        self.assertEqual(echoes,[KNACK_INFO_RESPONSE]);self.assertFalse(reader.pending)
        with self.assertRaises(ValueError):reader.feed(KNACK_INFO_RESPONSE)
        reader=FrameReader(allow_knack_info_echo=True);reader.note_response(KNACK_INFO_RESPONSE)
        out=[]
        for byte in stream:out.extend(reader.feed(bytes([byte])))
        self.assertEqual(out,[request]);self.assertFalse(reader.pending)
        reader=FrameReader(allow_knack_info_echo=True);reader.note_response(KNACK_INFO_RESPONSE)
        self.assertEqual(reader.feed(wire(KNACK_INFO_RESPONSE)),[KNACK_INFO_RESPONSE])
        self.assertEqual(list(reader.recent_knack_info_echoes),[KNACK_INFO_RESPONSE])

    def test_knack_info_echo_with_valid_outer_length_precedes_frame_decode(self):
        state=decode_info(KNACK_INFO_RESPONSE)
        state['pages'][0]['name']=state['pages'][0]['name'][1:] # Rename removes one3B Chinese character.
        response=info(state['active'],state['pages'],state['deco_group_ids'])
        self.assertEqual(len(response),256);self.assertEqual(decode_info(response),state)
        self.assertEqual(struct.unpack_from('<I',response)[0],65536)
        request=REQUESTS[0]
        for stream,expected,ignored in ((response+wire(request),[request],[response]),
                                        (wire(request)+response,[request],[response]),
                                        (wire(response)+wire(request),[response,request],[]),
                                        (wire(request)+wire(response),[request,response],[])):
            for split in range(len(stream)+1):
                echoes=[];reader=FrameReader(allow_knack_info_echo=True,on_echo=echoes.append)
                reader.note_response(response)
                self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]),expected)
                self.assertEqual(echoes,ignored);self.assertFalse(reader.pending)
                self.assertEqual(list(reader.recent_knack_info_echoes),[] if ignored else [response])
        # A normal65536B frame shares the bare256B response's first4B only.
        wide=struct.pack('>II',65536,0x2222)+bytes(65536-8)
        self.assertEqual(wire(wide)[:4],response[:4])
        stream=wire(wide)
        for split in (0,4,5,6,7,8,16,len(stream)):
            echoes=[];reader=FrameReader(allow_knack_info_echo=True,on_echo=echoes.append)
            reader.note_response(response)
            self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]),[wide])
            self.assertEqual(echoes,[]);self.assertEqual(list(reader.recent_knack_info_echoes),[response])
            self.assertEqual(reader.feed(response+wire(request)),[request])
            self.assertEqual(echoes,[response]);self.assertFalse(reader.pending)
        reader=FrameReader(allow_knack_info_echo=True);reader.note_response(response)
        out=[]
        for byte in response+wire(request):out.extend(reader.feed(bytes([byte])))
        self.assertEqual(out,[request]);self.assertFalse(reader.pending)

    def test_knack_info_echo_aligned_length_mismatch_and_replay_are_rejected(self):
        state=decode_info(KNACK_INFO_RESPONSE);state['pages'][0]['name']=state['pages'][0]['name'][1:]
        response=info(state['active'],state['pages'],state['deco_group_ids'])
        self.assertEqual(len(response),256)
        reader=FrameReader(allow_knack_info_echo=True)
        with self.assertRaisesRegex(ValueError,'Unmatched native KNACK INFO'):reader.feed(response)
        first=FrameReader(allow_knack_info_echo=True);second=FrameReader(allow_knack_info_echo=True)
        first.note_response(response)
        with self.assertRaisesRegex(ValueError,'Unmatched native KNACK INFO'):second.feed(response)
        self.assertEqual(first.feed(response),[])
        with self.assertRaisesRegex(ValueError,'Unmatched native KNACK INFO'):first.feed(response)
        for offset in (*range(4),*range(12,len(response))):
            raw=bytearray(response);raw[offset]^=1
            reader=FrameReader(allow_knack_info_echo=True);reader.note_response(response)
            with self.subTest(offset=offset),self.assertRaisesRegex(ValueError,'Unmatched native KNACK INFO'):reader.feed(raw)
        reader=FrameReader(allow_knack_info_echo=True);reader.note_response(response)
        self.assertEqual(reader.feed(response[:16]),[])
        with self.assertRaisesRegex(ValueError,'Unmatched native KNACK INFO'):reader.feed(bytes([response[16]^1]))
        # A wrapped6502B transport frame legitimately starts with this1966 pair.
        wrapped_inner=struct.pack('>III',0x1966,0x1966,0x1966)+bytes(0x1966-12)
        stream=wire(wrapped_inner)
        for split in (4,8,12,16,len(stream)):
            echoes=[];reader=FrameReader(allow_knack_info_echo=True,on_echo=echoes.append)
            reader.note_response(response)
            self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]),[wrapped_inner])
            self.assertEqual(echoes,[]);self.assertEqual(list(reader.recent_knack_info_echoes),[response])

    def test_knack_info_echo_requires_optin_same_connection_and_full_equality(self):
        for reader in (FrameReader(),FrameReader(allow_knack_info_echo=True),
                       FrameReader(allow_npc_stop_echo=True,allow_attribute_echo=True,allow_instance_entry_echo=True,allow_calendar_info_echo=True)):
            if not reader.allow_knack_info_echo:reader.note_response(KNACK_INFO_RESPONSE)
            with self.assertRaises(ValueError):reader.feed(KNACK_INFO_RESPONSE)
        first=FrameReader(allow_knack_info_echo=True);second=FrameReader(allow_knack_info_echo=True)
        first.note_response(KNACK_INFO_RESPONSE)
        with self.assertRaises(ValueError):second.feed(KNACK_INFO_RESPONSE)
        for offset in range(len(KNACK_INFO_RESPONSE)):
            raw=bytearray(KNACK_INFO_RESPONSE);raw[offset]^=1
            reader=FrameReader(allow_knack_info_echo=True);reader.note_response(KNACK_INFO_RESPONSE)
            with self.subTest(offset=offset),self.assertRaises(ValueError):reader.feed(raw)
        for offset in (3,7,11):
            raw=bytearray(KNACK_INFO_RESPONSE);raw[offset]^=1
            reader=FrameReader(allow_knack_info_echo=True);reader.note_response(raw)
            self.assertFalse(reader.recent_knack_info_echoes)
        reader=FrameReader(allow_knack_info_echo=True);reader.note_response(KNACK_INFO_RESPONSE)
        with self.assertRaises(ValueError):reader.feed(b'junk'+KNACK_INFO_RESPONSE+wire(REQUESTS[0]))
        reader=FrameReader(allow_knack_info_echo=True)
        unknown=struct.pack('>III',12,0x7777,0x7777);reader.note_response(unknown)
        self.assertFalse(reader.recent_knack_info_echoes)
        with self.assertRaises(ValueError):reader.feed(unknown)

    def test_knack_info_echo_queue_is_bounded_and_one_credit_per_recorded_response(self):
        reader=FrameReader(allow_knack_info_echo=True)
        reader.note_response(KNACK_INFO_RESPONSE);reader.note_response(KNACK_INFO_RESPONSE)
        self.assertEqual(reader.feed(KNACK_INFO_RESPONSE*2+wire(REQUESTS[0])),[REQUESTS[0]])
        with self.assertRaises(ValueError):reader.feed(KNACK_INFO_RESPONSE)
        reader=FrameReader(allow_knack_info_echo=True)
        for index in range(33):
            raw=bytearray(KNACK_INFO_RESPONSE);raw[-1]=(raw[-1]+index)%256
            reader.note_response(raw)
        self.assertEqual(reader.recent_knack_info_echoes.maxlen,32)
        self.assertEqual(len(reader.recent_knack_info_echoes),32)
        self.assertNotIn(KNACK_INFO_RESPONSE,reader.recent_knack_info_echoes)
        with self.assertRaises(ValueError):reader.feed(KNACK_INFO_RESPONSE)

    def test_real_test_socket_knack_info_echo_never_invokes_handler_and_logs_typed_event(self):
        seen=[];reply=struct.pack('>III',12,0x2223,0x2223)
        class Handler:
            def handle_request(self,mid,inner):seen.append(mid);return [KNACK_INFO_RESPONSE] if mid==0x1965 else [reply]
        with tempfile.TemporaryDirectory(dir=HERE/'static') as folder:
            log=Path(folder)/'knack-echo.server.jsonl';server=LocalServer(CANDIDATE,log,lambda emit:[Handler()]).start()
            try:
                with socket.create_connection(('127.0.0.1',server.port),timeout=3) as client:
                    client.settimeout(3);client.sendall(wire(struct.pack('>II',8,0x1965)))
                    reader=FrameReader();frames=[]
                    while not frames:frames.extend(reader.feed(client.recv(4096)))
                    self.assertEqual(frames,[KNACK_INFO_RESPONSE])
                    client.sendall(KNACK_INFO_RESPONSE[:16]);client.sendall(KNACK_INFO_RESPONSE[16:]+wire(struct.pack('>II',8,0x2222)))
                    frames=[]
                    while not frames:frames.extend(reader.feed(client.recv(4096)))
                    self.assertEqual(frames,[reply])
            finally:server.close()
            self.assertEqual(seen,[0x1965,0x2222])
            events=[json.loads(line) for line in log.read_text(encoding='utf8').splitlines()]
            echoed=[r for r in events if r['kind']=='native_knack_info_echo_ignored'];self.assertEqual(len(echoed),1)
            self.assertEqual((echoed[0]['mid'],echoed[0]['length']),(0x1966,259))
            self.assertFalse([r for r in events if r['kind']=='connection_error'])

    def test_statistics_echo_credit_requires_completed_send_and_not_consumed_owner_packet(self):
        class Connection:
            def sendall(self,payload):
                self.payload=payload
                if self.fail:raise OSError('fixture send failed')
        class Session:
            def send_owned_response(self,connection,response):return self.owned
            def response_sent(self,connection,response):
                self.notified=True;self.credit_on_notification=list(reader.recent_statistics_echoes)
        for owned,fail in((False,False),(False,True),(True,False)):
            with self.subTest(owned=owned,fail=fail):
                reader=FrameReader(allow_statistics_echo=True)
                connection=Connection();connection.fail=fail
                session=Session();session.owned=owned;session.notified=False
                if fail:
                    with self.assertRaises(OSError):LocalServer._send_response(None,connection,STATISTICS_RESPONSE,session,reader)
                else:LocalServer._send_response(None,connection,STATISTICS_RESPONSE,session,reader)
                self.assertEqual(list(reader.recent_statistics_echoes),[STATISTICS_RESPONSE]if not owned and not fail else[])
                self.assertEqual(session.notified,not fail)
                if not fail:self.assertEqual(session.credit_on_notification,[]if owned else[STATISTICS_RESPONSE])
                if not owned:self.assertEqual(connection.payload,wire(STATISTICS_RESPONSE))
        for fail in(False,True):
            with self.subTest(session=None,fail=fail):
                reader=FrameReader(allow_statistics_echo=True);connection=Connection();connection.fail=fail
                if fail:
                    with self.assertRaises(OSError):LocalServer._send_response(None,connection,STATISTICS_RESPONSE,reader=reader)
                else:LocalServer._send_response(None,connection,STATISTICS_RESPONSE,reader=reader)
                self.assertEqual(list(reader.recent_statistics_echoes),[]if fail else[STATISTICS_RESPONSE])

    def test_statistics_echo_all_splits_partial_wait_and_following_wrapped_request(self):
        stream=STATISTICS_RESPONSE+wire(REQUESTS[0])
        for split in range(len(stream)+1):
            echoes=[];reader=FrameReader(allow_statistics_echo=True,on_echo=echoes.append)
            reader.note_response(STATISTICS_RESPONSE)
            self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]),[REQUESTS[0]])
            self.assertEqual(echoes,[STATISTICS_RESPONSE]);self.assertFalse(reader.pending)
        echoes=[];reader=FrameReader(allow_statistics_echo=True,on_echo=echoes.append)
        reader.note_response(STATISTICS_RESPONSE)
        self.assertEqual(reader.feed(STATISTICS_RESPONSE[:16]),[])
        self.assertEqual(reader.pending,STATISTICS_RESPONSE[:16]);self.assertEqual(echoes,[])
        self.assertEqual(reader.feed(STATISTICS_RESPONSE[16:]),[])
        self.assertEqual(echoes,[STATISTICS_RESPONSE]);self.assertFalse(reader.pending)
        with self.assertRaises(ValueError):reader.feed(STATISTICS_RESPONSE)

    def test_statistics_echo_requires_same_connection_optin_and_exact_complete_response(self):
        for reader in(FrameReader(),FrameReader(allow_statistics_echo=True),FrameReader(allow_knack_info_echo=True)):
            if not reader.allow_statistics_echo:reader.note_response(STATISTICS_RESPONSE)
            with self.assertRaises(ValueError):reader.feed(STATISTICS_RESPONSE)
        first=FrameReader(allow_statistics_echo=True);second=FrameReader(allow_statistics_echo=True)
        first.note_response(STATISTICS_RESPONSE)
        with self.assertRaises(ValueError):second.feed(STATISTICS_RESPONSE)
        for offset in range(len(STATISTICS_RESPONSE)):
            changed=bytearray(STATISTICS_RESPONSE);changed[offset]^=1
            reader=FrameReader(allow_statistics_echo=True);reader.note_response(STATISTICS_RESPONSE)
            with self.subTest(offset=offset),self.assertRaises(ValueError):reader.feed(changed)
        for changed in(STATISTICS_RESPONSE[:16],STATISTICS_RESPONSE+b'\0',struct.pack('>III',24,0x1d6c,0x1d6d)+STATISTICS_RESPONSE[12:]):
            reader=FrameReader(allow_statistics_echo=True);reader.note_response(changed)
            self.assertFalse(reader.recent_statistics_echoes)
        reader=FrameReader(allow_statistics_echo=True);reader.note_response(STATISTICS_RESPONSE)
        with self.assertRaises(ValueError):reader.feed(b'junk'+STATISTICS_RESPONSE+wire(REQUESTS[0]))
        self.assertEqual(list(reader.recent_statistics_echoes),[STATISTICS_RESPONSE])
        reader=FrameReader(allow_statistics_echo=True);reader.note_response(STATISTICS_RESPONSE)
        self.assertEqual(reader.feed(wire(STATISTICS_RESPONSE)),[STATISTICS_RESPONSE])
        self.assertEqual(list(reader.recent_statistics_echoes),[STATISTICS_RESPONSE])
        self.assertEqual(reader.feed(STATISTICS_RESPONSE),[]);self.assertFalse(reader.recent_statistics_echoes)

    def test_statistics_echo_bounded_queue_and_one_credit_per_sent_response(self):
        reader=FrameReader(allow_statistics_echo=True)
        reader.note_response(STATISTICS_RESPONSE);reader.note_response(STATISTICS_RESPONSE)
        self.assertEqual(reader.feed(STATISTICS_RESPONSE*2+wire(REQUESTS[0])),[REQUESTS[0]])
        with self.assertRaises(ValueError):reader.feed(STATISTICS_RESPONSE)
        reader=FrameReader(allow_statistics_echo=True)
        for i in range(33):reader.note_response(STATISTICS_RESPONSE[:20]+struct.pack('>I',i))
        self.assertEqual(reader.recent_statistics_echoes.maxlen,32);self.assertEqual(len(reader.recent_statistics_echoes),32)
        self.assertNotIn(STATISTICS_RESPONSE,reader.recent_statistics_echoes)
        with self.assertRaises(ValueError):reader.feed(STATISTICS_RESPONSE)

    def test_real_socket_statistics_echo_is_not_a_command_and_has_typed_log(self):
        seen=[];reply=struct.pack('>III',12,0x2223,0x2223)
        class Handler:
            def handle_request(self,mid,inner):seen.append(mid);return [STATISTICS_RESPONSE] if mid==0x1d6b else [reply]
        with tempfile.TemporaryDirectory(dir=HERE/'static')as folder:
            log=Path(folder)/'statistics-echo.server.jsonl';server=LocalServer(CANDIDATE,log,lambda emit:[Handler()]).start()
            try:
                with socket.create_connection(('127.0.0.1',server.port),timeout=3)as client:
                    client.sendall(wire(struct.pack('>II',8,0x1d6b)));reader=FrameReader();frames=[]
                    while not frames:frames.extend(reader.feed(client.recv(4096)))
                    self.assertEqual(frames,[STATISTICS_RESPONSE])
                    client.sendall(STATISTICS_RESPONSE[:16]);client.sendall(STATISTICS_RESPONSE[16:]+wire(struct.pack('>II',8,0x2222)))
                    frames=[]
                    while not frames:frames.extend(reader.feed(client.recv(4096)))
                    self.assertEqual(frames,[reply])
            finally:server.close()
            self.assertEqual(seen,[0x1d6b,0x2222])
            events=[json.loads(line)for line in log.read_text(encoding='utf8').splitlines()]
            echoes=[r for r in events if r['kind']=='native_statistics_echo_ignored']
            self.assertEqual(len(echoes),1);self.assertEqual((echoes[0]['mid'],echoes[0]['length']),(0x1d6c,24))
            self.assertFalse([r for r in events if r['kind']=='connection_error'])

    def test_both_echo_whitelists_keep_original_npc_stop_property_and_independent_flags(self):
        stop=bytes.fromhex('000000180000000b0000000b00027df56fd4f52f3fa40166')
        echoes=[];reader=FrameReader(allow_npc_stop_echo=True,allow_attribute_echo=True,on_echo=echoes.append)
        reader.note_response(stop);reader.note_response(ATTRIBUTE_RESPONSE)
        self.assertEqual(list(reader.recent_npc_stops),[stop])
        self.assertEqual(reader.feed(stop+ATTRIBUTE_RESPONSE+wire(REQUESTS[0])),[REQUESTS[0]])
        self.assertEqual(echoes,[stop,ATTRIBUTE_RESPONSE]);self.assertFalse(reader.recent_npc_stops);self.assertFalse(reader.recent_attribute_echoes)
        reader=FrameReader(allow_attribute_echo=True);reader.note_response(stop)
        with self.assertRaises(ValueError):reader.feed(stop)

    def test_real_test_socket_attribute_echo_never_invokes_handler_and_logs_typed_event(self):
        seen=[];reply=struct.pack('>III',12,0x2223,0x2223)
        class Handler:
            def handle_request(self,mid,inner):seen.append(mid);return [ATTRIBUTE_RESPONSE] if mid==0x1111 else [reply]
        with tempfile.TemporaryDirectory(dir=HERE/'static') as folder:
            log=Path(folder)/'echo.server.jsonl';server=LocalServer(CANDIDATE,log,lambda emit:[Handler()]).start()
            try:
                with socket.create_connection(('127.0.0.1',server.port),timeout=3) as client:
                    client.settimeout(3);client.sendall(wire(struct.pack('>II',8,0x1111)))
                    reader=FrameReader();frames=[]
                    while not frames:frames.extend(reader.feed(client.recv(4096)))
                    self.assertEqual(frames,[ATTRIBUTE_RESPONSE])
                    client.sendall(ATTRIBUTE_RESPONSE[:9]);client.sendall(ATTRIBUTE_RESPONSE[9:]+wire(struct.pack('>II',8,0x2222)))
                    frames=[]
                    while not frames:frames.extend(reader.feed(client.recv(4096)))
                    self.assertEqual(frames,[reply])
            finally:server.close()
            self.assertEqual(seen,[0x1111,0x2222])
            events=[json.loads(line) for line in log.read_text(encoding='utf8').splitlines()]
            echoed=[r for r in events if r['kind']=='native_attribute_echo_ignored'];self.assertEqual(len(echoed),1)
            self.assertEqual((echoed[0]['mid'],echoed[0]['length']),(0x1bd,32));self.assertNotIn('actor',echoed[0])
            self.assertFalse([r for r in events if r['kind']=='connection_error'])

    def test_real_test_socket_instance_entry_echo_never_invokes_handler_and_logs_typed_event(self):
        seen=[];reply=struct.pack('>III',12,0x2223,0x2223)
        class Handler:
            def handle_request(self,mid,inner):seen.append(mid);return [INSTANCE_ENTRY_RESPONSE] if mid==0x1111 else [reply]
        with tempfile.TemporaryDirectory(dir=HERE/'static') as folder:
            log=Path(folder)/'entry-echo.server.jsonl';server=LocalServer(CANDIDATE,log,lambda emit:[Handler()]).start()
            try:
                with socket.create_connection(('127.0.0.1',server.port),timeout=3) as client:
                    client.settimeout(3);client.sendall(wire(struct.pack('>II',8,0x1111)))
                    reader=FrameReader();frames=[]
                    while not frames:frames.extend(reader.feed(client.recv(4096)))
                    self.assertEqual(frames,[INSTANCE_ENTRY_RESPONSE])
                    client.sendall(INSTANCE_ENTRY_RESPONSE+wire(struct.pack('>II',8,0x2222)))
                    frames=[]
                    while not frames:frames.extend(reader.feed(client.recv(4096)))
                    self.assertEqual(frames,[reply])
            finally:server.close()
            self.assertEqual(seen,[0x1111,0x2222])
            events=[json.loads(line) for line in log.read_text(encoding='utf8').splitlines()]
            echoed=[r for r in events if r['kind']=='native_instance_entry_echo_ignored'];self.assertEqual(len(echoed),1)
            self.assertEqual((echoed[0]['mid'],echoed[0]['length']),(0x3a6a,120))
            self.assertFalse([r for r in events if r['kind']=='connection_error'])

    def test_real_test_socket_calendar_info_echo_never_invokes_handler_and_logs_typed_event(self):
        seen=[];reply=struct.pack('>III',12,0x2223,0x2223)
        class Handler:
            def handle_request(self,mid,inner):seen.append(mid);return [CALENDAR_INFO_RESPONSE] if mid==0x1111 else [reply]
        with tempfile.TemporaryDirectory(dir=HERE/'static') as folder:
            log=Path(folder)/'calendar-echo.server.jsonl';server=LocalServer(CANDIDATE,log,lambda emit:[Handler()]).start()
            try:
                with socket.create_connection(('127.0.0.1',server.port),timeout=3) as client:
                    client.settimeout(3);client.sendall(wire(struct.pack('>II',8,0x1111)))
                    reader=FrameReader();frames=[]
                    while not frames:frames.extend(reader.feed(client.recv(4096)))
                    self.assertEqual(frames,[CALENDAR_INFO_RESPONSE])
                    client.sendall(CALENDAR_INFO_RESPONSE[:9]);client.sendall(CALENDAR_INFO_RESPONSE[9:]+wire(struct.pack('>II',8,0x2222)))
                    frames=[]
                    while not frames:frames.extend(reader.feed(client.recv(4096)))
                    self.assertEqual(frames,[reply])
            finally:server.close()
            self.assertEqual(seen,[0x1111,0x2222])
            events=[json.loads(line) for line in log.read_text(encoding='utf8').splitlines()]
            echoed=[r for r in events if r['kind']=='native_calendar_info_echo_ignored'];self.assertEqual(len(echoed),1)
            self.assertEqual((echoed[0]['mid'],echoed[0]['length']),(0x6b0a,16))
            self.assertFalse([r for r in events if r['kind']=='connection_error'])

    def test_reconnect_has_fresh_replay_cursor(self):
        first = ReplaySession(CANDIDATE)
        expected = first.respond(REQUESTS[0])
        self.assertEqual(len(expected),1)
        self.assertFalse(first.respond(REQUESTS[0]))
        self.assertEqual(ReplaySession(CANDIDATE).respond(REQUESTS[0]),expected)

    def test_repeated_stateful_request_is_not_consumed_by_replay(self):
        class Handler:
            count=0
            def handle_request(self,mid,inner):
                if mid != 0x1234:return None
                self.count+=1
                return [struct.pack('>III',12,mid,self.count)]
        session=ReplaySession(CANDIDATE,[Handler()])
        request=struct.pack('>II',8,0x1234)
        self.assertEqual([struct.unpack('>III',session.respond(request)[0])[2] for _ in range(3)],[1,2,3])

    def test_real_socket_handshake_fragmented_and_stopped(self):
        with tempfile.TemporaryDirectory(dir=HERE/'static') as folder:
            log=Path(folder)/'server.jsonl'
            server=LocalServer(CANDIDATE,log).start()
            try:
                with socket.create_connection(('127.0.0.1',server.port),timeout=3) as client:
                    client.settimeout(3)
                    expected=ReplaySession(CANDIDATE)
                    reader=FrameReader()
                    for request in REQUESTS:
                        encoded=wire(request)
                        for i in range(0,len(encoded),7):client.sendall(encoded[i:i+7])
                        wanted=expected.respond(request)
                        replies=[]
                        while len(replies)<len(wanted):replies.extend(reader.feed(client.recv(4096)))
                        self.assertEqual(replies,wanted)
                self.assertTrue(server.connected.wait(1))
            finally:server.close()
            self.assertFalse(server.thread.is_alive())
            rows=[json.loads(x) for x in log.read_text(encoding='utf-8').splitlines()]
            self.assertFalse([r for r in rows if r['kind']=='connection_error'])


if __name__=='__main__':unittest.main()
