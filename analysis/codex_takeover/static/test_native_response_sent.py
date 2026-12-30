"""真实socket验证普通/owned回复完成后才释放发送批次。"""
from pathlib import Path
import socket,struct,sys,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
from native_local_server import FrameReader,LocalServer,ReplaySession,wire

PACKET=struct.pack('>III',12,0x710011,1)


class ResponseSentTests(unittest.TestCase):
    def sockets(self):
        server,client=socket.socketpair();client.settimeout(.05)
        self.addCleanup(server.close);self.addCleanup(client.close)
        return server,client

    def receive(self,client):
        expected=wire(PACKET);data=b''
        while len(data)<len(expected):
            part=client.recv(len(expected)-len(data));self.assertTrue(part)
            data+=part
        self.assertEqual(data,expected)

    def send_case(self,mode,*,fail=False):
        server,client=self.sockets();events=[];notifications=[];test=self
        class Handler:
            def send_owned_response(self,connection,packet):
                events.append('owned');test.assertIs(connection,server)
                if mode=='fallback':return False
                if mode=='owned':connection.sendall(wire(packet))
                return True
            def response_sent(self,connection,packet):
                events.append('notified');notifications.append((connection,packet))
                if mode!='consumed':test.receive(client)
        session=ReplaySession(HERE/'player_speed_candidate.dat',[object(),Handler()],connection=server)
        reader=FrameReader();note=reader.note_response
        def noted(packet):events.append('reader');note(packet)
        with patch.object(reader,'note_response',side_effect=noted):
            if fail:
                with patch.object(socket.socket,'sendall',side_effect=OSError('socket write failed')):
                    with self.assertRaises(OSError):LocalServer._send_response(None,server,PACKET,session,reader)
            else:LocalServer._send_response(None,server,PACKET,session,reader)
        if fail:
            self.assertEqual(events,['reader','owned']);self.assertEqual(notifications,[])
        else:
            self.assertEqual(events,['reader','owned','notified'])
            self.assertEqual(notifications,[(server,PACKET)])
        with self.assertRaises(socket.timeout):client.recv(1)

    def test_fallback_notifies_after_actual_socket_write(self):self.send_case('fallback')

    def test_owned_notifies_after_actual_socket_write_without_fallback(self):self.send_case('owned')

    def test_intentionally_consumed_owned_reply_notifies_without_socket_write(self):self.send_case('consumed')

    def test_failed_fallback_or_owned_socket_write_never_notifies(self):
        for mode in('fallback','owned'):
            with self.subTest(mode=mode):self.send_case(mode,fail=True)


if __name__=='__main__':unittest.main()
