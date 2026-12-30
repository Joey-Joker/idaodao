"""别业返回时已观察到的5369响应形状：完整同连接回显才可消费。"""
import json
from pathlib import Path
import socket
import struct
import tempfile
import unittest

from native_local_server import FrameReader, LocalServer, wire

HERE = Path(__file__).resolve().parents[1]
RESPONSE = bytes.fromhex('0000001c000053690000536900000000000000080d00000000000000')
REQUEST = struct.pack('>II', 8, 0x537c)


class ActorInfoEchoTests(unittest.TestCase):
    def test_all_splits_partial_wait_and_following_wrapped_request(self):
        stream = RESPONSE + wire(REQUEST)
        for split in range(len(stream)+1):
            echoes = []
            reader = FrameReader(allow_actor_info_echo=True, on_echo=echoes.append)
            reader.note_response(RESPONSE)
            self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]), [REQUEST])
            self.assertEqual(echoes, [RESPONSE])
            self.assertFalse(reader.pending)
            with self.assertRaises(ValueError):
                reader.feed(RESPONSE)
        reader = FrameReader(allow_actor_info_echo=True)
        reader.note_response(RESPONSE)
        self.assertEqual(reader.feed(RESPONSE[:16]), [])
        self.assertEqual(reader.pending, RESPONSE[:16])
        with self.assertRaises(ValueError):
            reader.feed(wire(REQUEST))

    def test_optin_same_connection_full_equality_shape_and_wrapped_frame(self):
        for reader in (FrameReader(), FrameReader(allow_actor_info_echo=True)):
            if not reader.allow_actor_info_echo:
                reader.note_response(RESPONSE)
            with self.assertRaises(ValueError):
                reader.feed(RESPONSE)
        first = FrameReader(allow_actor_info_echo=True)
        first.note_response(RESPONSE)
        with self.assertRaises(ValueError):
            FrameReader(allow_actor_info_echo=True).feed(RESPONSE)
        for offset in range(len(RESPONSE)):
            changed = bytearray(RESPONSE)
            changed[offset] ^= 1
            reader = FrameReader(allow_actor_info_echo=True)
            reader.note_response(RESPONSE)
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                reader.feed(changed)
        for response in (struct.pack('>III', 24, 0x5369, 0x5369)+bytes(12),
                         struct.pack('>III', 28, 0x5369, 0x536a)+bytes(16)):
            reader = FrameReader(allow_actor_info_echo=True)
            reader.note_response(response)
            self.assertFalse(reader.recent_sent_echoes)
        reader = FrameReader(allow_actor_info_echo=True)
        reader.note_response(RESPONSE)
        self.assertEqual(reader.feed(wire(RESPONSE)), [RESPONSE])
        self.assertEqual(reader.feed(RESPONSE), [])

    def test_bounded_queue_and_one_credit_per_completed_send(self):
        reader = FrameReader(allow_actor_info_echo=True)
        for i in range(40):
            reader.note_response(RESPONSE[:-1]+bytes((i,)))
        self.assertEqual(reader.recent_sent_echoes.maxlen, 32)
        self.assertEqual(len(reader.recent_sent_echoes), 32)
        self.assertNotIn(RESPONSE, reader.recent_sent_echoes)

        class Connection:
            def sendall(self, payload):
                self.payload = payload
                if self.fail:
                    raise OSError('fixture send failed')

        class Session:
            def send_owned_response(self, connection, response):
                return self.owned

            def response_sent(self, connection, response):
                self.notified = True
                self.credits = list(reader.recent_sent_echoes)

        for owned, fail in ((False, False), (False, True), (True, False)):
            reader = FrameReader(allow_actor_info_echo=True)
            connection = Connection()
            connection.fail = fail
            session = Session()
            session.owned, session.notified = owned, False
            if fail:
                with self.assertRaises(OSError):
                    LocalServer._send_response(None, connection, RESPONSE, session, reader)
            else:
                LocalServer._send_response(None, connection, RESPONSE, session, reader)
            expected = [RESPONSE] if not owned and not fail else []
            self.assertEqual(list(reader.recent_sent_echoes), expected)
            self.assertEqual(session.notified, not fail)
            if not fail:
                self.assertEqual(session.credits, expected)
        reader = FrameReader(allow_actor_info_echo=True)
        reader.note_response(RESPONSE)
        reader.note_response(RESPONSE)
        self.assertEqual(reader.feed(RESPONSE+RESPONSE), [])
        with self.assertRaises(ValueError):
            reader.feed(RESPONSE)

    def test_real_socket_echo_is_not_a_command_and_keeps_next_request(self):
        seen = []
        query = struct.pack('>II', 8, 0x5368)
        reply = struct.pack('>III', 12, 0x537d, 0x537d)

        class Handler:
            def handle_request(self, mid, inner):
                seen.append(mid)
                return [RESPONSE] if mid == 0x5368 else [reply]

        with tempfile.TemporaryDirectory(dir=HERE/'static') as folder:
            log = Path(folder)/'actor-info.server.jsonl'
            server = LocalServer(HERE/'player_speed_candidate.dat', log, lambda emit: [Handler()]).start()
            try:
                with socket.create_connection(('127.0.0.1', server.port), timeout=3) as client:
                    reader = FrameReader()
                    for data, expected in ((wire(query), RESPONSE), (RESPONSE+wire(REQUEST), reply)):
                        client.sendall(data)
                        frames = []
                        while not frames:
                            chunk = client.recv(4096)
                            self.assertTrue(chunk)
                            frames.extend(reader.feed(chunk))
                        self.assertEqual(frames, [expected])
            finally:
                server.close()
            self.assertEqual(seen, [0x5368, 0x537c])
            events = [json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()]
            echoes = [r for r in events if r['kind'] == 'native_actor_info_echo_ignored']
            self.assertEqual([(r['mid'], r['length']) for r in echoes], [(0x5369, 28)])
            self.assertFalse([r for r in events if r['kind'] == 'connection_error'])
