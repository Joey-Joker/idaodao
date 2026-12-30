"""未注册的32位请求不得借用羽林宫低16位操作码的录制回复。"""
import struct
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from native_local_server import FrameReader, ReplaySession, wire as frame
from native_yulingong import Yulingong
import yulingong_protocol as wire


ACTOR = 0x1000000012345


def request(mid):
    return struct.pack('>IIIIQI', 28, mid, 0, 1, ACTOR, mid)


class YulingongReplayOpcodeTests(unittest.TestCase):
    def test_unknown_full_opcodes_do_not_consume_recorded_yulingong_replies(self):
        service = Yulingong(SimpleNamespace(role={'actor_id': ACTOR}), lambda *_a, **_k: None)
        for opcode in sorted(wire.REQUESTS):
            with self.subTest(opcode=hex(opcode)):
                replay = ReplaySession(CORE / 'player_speed_candidate.dat', [service])
                recorded = wire.packet(opcode + 1, b'recorded response')
                replay.groups[opcode] = [[(0, 0, recorded)]]
                for prefix in (1, 0x8000, 0xffff):
                    raw = request((prefix << 16) | opcode)
                    parsed, = FrameReader().feed(frame(raw))
                    self.assertEqual(replay.respond(parsed), [])
                    self.assertEqual(replay.cursors[opcode], 0)

    def test_full_opcode_handlers_and_exact_recorded_requests_still_work(self):
        opcode = wire.IMPRINT_GET
        full_opcode = 0x10000 | opcode
        native_response = wire.packet(opcode + 1, b'native response')
        recorded = wire.packet(opcode + 1, b'recorded response')

        class Handler:
            def handle_request(self, mid, inner):
                return [native_response] if mid == full_opcode else None

        replay = ReplaySession(CORE / 'player_speed_candidate.dat', [Handler()])
        replay.groups[opcode] = [[(0, 0, recorded)]]
        self.assertEqual(replay.respond(request(full_opcode)), [native_response])
        self.assertEqual(replay.cursors[opcode], 0)
        self.assertEqual(replay.respond(request(opcode)), [recorded])
        self.assertEqual(replay.cursors[opcode], 1)


if __name__ == '__main__':
    unittest.main()
