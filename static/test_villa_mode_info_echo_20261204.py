"""0492完整出站样本；原失败仅保留入站前16字节。"""
import json
from pathlib import Path
import socket
import struct
import tempfile
import unittest

from native_local_server import FrameReader, LocalServer, wire

HERE = Path(__file__).resolve().parents[1]
RESPONSE = bytes.fromhex('0000001d00000492000004920000000450564500000000045056500001')
REQUEST = struct.pack('>II', 8, 0x537c)


class ModeInfoEchoTests(unittest.TestCase):
    def test_fragmentation_exact_credit_and_next_request(self):
        stream = RESPONSE+wire(REQUEST)
        for split in range(len(stream)+1):
            echoes = []
            reader = FrameReader(allow_mode_info_echo=True, on_echo=echoes.append)
            reader.note_response(RESPONSE)
            self.assertEqual(reader.feed(stream[:split])+reader.feed(stream[split:]), [REQUEST])
            self.assertEqual(echoes, [RESPONSE])
            self.assertFalse(reader.pending)
            with self.assertRaises(ValueError):
                reader.feed(RESPONSE)
        reader = FrameReader(allow_mode_info_echo=True)
        reader.note_response(RESPONSE)
        self.assertEqual(reader.feed(RESPONSE[:16]), [])
        with self.assertRaises(ValueError):
            reader.feed(wire(REQUEST))

    def test_optin_connection_equality_shape_and_bounded_credits(self):
        for reader in (FrameReader(), FrameReader(allow_mode_info_echo=True)):
            if not reader.allow_mode_info_echo:
                reader.note_response(RESPONSE)
            with self.assertRaises(ValueError):
                reader.feed(RESPONSE)
        for offset in range(len(RESPONSE)):
            changed = bytearray(RESPONSE)
            changed[offset] ^= 1
            reader = FrameReader(allow_mode_info_echo=True)
            reader.note_response(RESPONSE)
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                reader.feed(changed)
        reader = FrameReader(allow_mode_info_echo=True)
        reader.note_response(RESPONSE)
        self.assertEqual(reader.feed(wire(RESPONSE)), [RESPONSE])
        self.assertEqual(reader.feed(RESPONSE), [])
        for packet in (struct.pack('>III', 28, 0x492, 0x492)+bytes(16),
                       struct.pack('>III', 29, 0x492, 0x493)+bytes(17)):
            reader.note_response(packet)
            self.assertFalse(reader.recent_sent_echoes)
        for i in range(40):
            reader.note_response(RESPONSE[:-1]+bytes((i,)))
        self.assertEqual(len(reader.recent_sent_echoes), 32)
        self.assertNotIn(RESPONSE, reader.recent_sent_echoes)

    def test_failed_and_handler_owned_sends_do_not_earn_echo_credit(self):
        class Connection:
            def sendall(self, data):
                if self.fail:
                    raise OSError('isolated send failure')

        class Session:
            def send_owned_response(self, connection, response):
                return self.owned

            def response_sent(self, connection, response):
                self.notified = True

        for owned, fail in ((False, False), (False, True), (True, False)):
            reader = FrameReader(allow_mode_info_echo=True)
            connection, session = Connection(), Session()
            connection.fail = fail
            session.owned, session.notified = owned, False
            if fail:
                with self.assertRaises(OSError):
                    LocalServer._send_response(None, connection, RESPONSE, session, reader)
            else:
                LocalServer._send_response(None, connection, RESPONSE, session, reader)
            self.assertEqual(list(reader.recent_sent_echoes), [RESPONSE] if not fail and not owned else [])
            self.assertEqual(session.notified, not fail)

    def test_real_socket_echo_does_not_dispatch_and_preserves_next_request(self):
        seen = []
        query = struct.pack('>II', 8, 0x491)
        reply = struct.pack('>III', 12, 0x537d, 0x537d)

        class Handler:
            def handle_request(self, mid, inner):
                seen.append(mid)
                return [RESPONSE] if mid == 0x491 else [reply]

        with tempfile.TemporaryDirectory(dir=HERE/'static') as folder:
            log = Path(folder)/'mode.server.jsonl'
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
            self.assertEqual(seen, [0x491, 0x537c])
            events = [json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()]
            self.assertEqual([(r['mid'], r['length']) for r in events if r['kind'] == 'native_mode_info_echo_ignored'],
                             [(0x492, 29)])
            self.assertFalse([r for r in events if r['kind'] == 'connection_error'])
