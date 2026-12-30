"""日历提醒的角色隔离、原子保存和原生解码验证；只用临时存档。"""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / 'mall')]
import calendar_protocol as protocol
from native_activity_calendar import ActivityCalendar
from emulate_empty_actor import CPU, OUTPUT

ACTOR = 281475032260659


def request(mid, rows=(), actor=ACTOR):
    body = (struct.pack('>i', len(rows)) + b''.join(struct.pack('>5i', *row) for row in rows)
            if mid == protocol.SET_SETTINGS_REQ else b'\0')
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, 1, actor, mid) + body


class Settings(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.events = []
        self.service = ActivityCalendar(self.temp.name, ACTOR, lambda kind, **fields: self.events.append((kind, fields)))

    def test_native_decoder_and_saved_reload(self):
        rows = ((0, 226, 15, 1, 0), (1, 1001, 5, 0, -123))
        reply, = self.service.handle_request(protocol.SET_SETTINGS_REQ, request(protocol.SET_SETTINGS_REQ, rows))
        cpu = CPU(reply[12:])
        self.assertEqual(cpu.run(0x3ab0bd0), (0, len(reply) - 12))
        self.assertEqual(cpu.read(OUTPUT, 4), 0)
        self.assertEqual(cpu.read(OUTPUT + 4, 4), 2)
        restored = ActivityCalendar(self.temp.name, ACTOR, lambda *a, **k: None)
        self.assertEqual(restored.settings, rows)
        reply, = restored.handle_request(protocol.GET_SETTINGS_REQ, request(protocol.GET_SETTINGS_REQ))
        cpu = CPU(reply[12:])
        self.assertEqual(cpu.run(0x3ab0980), (0, len(reply) - 12))
        self.assertEqual(cpu.read(OUTPUT, 4), 2)
        for index, row in enumerate(rows):
            self.assertEqual([cpu.read(OUTPUT + 4 + index * 20 + i * 4, 4) for i in range(5)],
                             [value & 0xffffffff for value in row])
        self.assertEqual(ActivityCalendar(self.temp.name, ACTOR + 1, lambda *a, **k: None).settings, ())

    def test_full_list_replacement_and_failed_save(self):
        first = ((0, 226, 15, 1, 0), (1, 1001, 5, 0, 0))
        self.service.handle_request(protocol.SET_SETTINGS_REQ, request(protocol.SET_SETTINGS_REQ, first))
        before = self.service.path.read_bytes()
        with patch('native_activity_calendar.atomic_replace', side_effect=OSError('disk failed')):
            reply, = self.service.handle_request(protocol.SET_SETTINGS_REQ, request(protocol.SET_SETTINGS_REQ, first[:1]))
        self.assertEqual(struct.unpack_from('>i', reply, 12)[0], -1)
        self.assertEqual(self.service.settings, first)
        self.assertEqual(self.service.path.read_bytes(), before)
        self.service.handle_request(protocol.SET_SETTINGS_REQ, request(protocol.SET_SETTINGS_REQ, first[:1]))
        self.assertEqual(self.service.settings, first[:1])
        self.service.handle_request(protocol.SET_SETTINGS_REQ, request(protocol.SET_SETTINGS_REQ))
        self.assertEqual(ActivityCalendar(self.temp.name, ACTOR, lambda *a, **k: None).settings, ())

    def test_foreign_and_malformed_requests_do_not_save(self):
        self.assertEqual(self.service.handle_request(protocol.SET_SETTINGS_REQ,
                         request(protocol.SET_SETTINGS_REQ, actor=ACTOR + 1)), [])
        self.assertEqual(self.service.handle_request(protocol.GET_SETTINGS_REQ,
                         request(protocol.GET_SETTINGS_REQ) + b'\0'), [])
        self.assertFalse(self.service.path.exists())

    def test_corrupt_save_is_not_replaced(self):
        self.service.path.write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError, '版本或角色'):
            ActivityCalendar(self.temp.name, ACTOR, lambda *a, **k: None)
        self.assertEqual(self.service.path.read_bytes(), b'{}')


if __name__ == '__main__':
    unittest.main()
